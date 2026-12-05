#!/usr/bin/env python3
"""
Local Coding AI - FastAPI Backend
Main entry point for the system
"""

import os
import re
import sys
import json
import logging
import tempfile
from pathlib import Path
import subprocess
import webbrowser
from urllib.parse import quote, urlparse
from fastapi import FastAPI, WebSocket, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import asyncio
import time
import uuid

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

# Import services
try:
    from services.llm_service import LLMService
    from services.skills_manager import SkillsManager
    from services.code_executor import get_code_executor, check_autorun_safe
    from services import web_tools, chat_store, attachments
    from services.local_name import LocalName, lan_ip
    from services import tls_gateway, image_gen, code_index, tts, auth
    from services import butler_agent, butler_tools
    from services.llama_brain import LlamaCppBrain
except ImportError as e:
    print(f"Warning: Could not import services: {e}")

# Import butler configuration
try:
    from butler_config import get_butler_config, MEMORY_EXTRACTION_PROMPT, MEMORY_CUES, guard_memory_ops
except ImportError as e:
    print(f"Warning: Could not import butler config: {e}")

HISTORY_TURNS = 10  # user/assistant pairs kept per session
HISTORY_CHAR_BUDGET = 12000  # keeps history + system prompt + skills inside num_ctx
FIX_IT_PREFIX = "That code failed when I ran it."  # sent by the UI's "Fix it" button


FILE_SKILLS = {"docx", "pdf", "xlsx", "pptx"}  # replies for these are executed automatically
MAX_AUTO_FIXES = 2
PYTHON_BLOCK = re.compile(r"```(?:python|py)[ \t]*\n(.*?)```", re.DOTALL)


def download_urls(files: list) -> list:
    return [f"/api/files/download/{quote(name)}" for name in files]


smart_brain = LlamaCppBrain()
_brain_switch = asyncio.Lock()


def brain_labels() -> dict:
    """Human names of the two chat brains (from data/brains.json, with the built-in defaults)."""
    out = {"smart": "Qwen3.6-35B-A3B (smart)", "fast": "Qwen2.5-Coder-14B (fast)"}
    try:
        cfg = json.loads((Path(__file__).parent.parent / "data" / "brains.json").read_text(encoding="utf-8"))
        for k in out:
            if isinstance(cfg.get(k), dict) and cfg[k].get("label"):
                out[k] = cfg[k]["label"]
    except Exception:
        pass
    return out


def brain_label(brain) -> str:
    """Which model actually answered (the smart brain can fall back to the fast one)."""
    return brain_labels()["smart" if brain is smart_brain else "fast"]


async def get_brain(choice: str):
    """The brain for this turn. Only one big model is resident: switching to the smart (MoE) brain first
    clears the 14B off the GPU and the parked image model out of RAM; falls back to fast on any failure."""
    async with _brain_switch:
        if choice != "fast" and smart_brain.available():
            if not await asyncio.to_thread(smart_brain.healthy):
                await asyncio.to_thread(image_gen.release_worker)
                await asyncio.to_thread(image_gen.free_ollama_vram)
                try:
                    await asyncio.to_thread(smart_brain.start)
                except Exception as e:
                    logger.error(f"❌ Smart brain failed, using fast brain: {e}")
                    return llm_service
            return smart_brain
        if await asyncio.to_thread(smart_brain.healthy):
            await asyncio.to_thread(smart_brain.stop)
        return llm_service


_rewarm_task = None
REWARM_AFTER_IMAGE_SECONDS = 120


async def warm_brain(delay: float = 0):
    """Load the smart brain in the background (and prime the router's cached prompt) so the next message
    doesn't pay the ~15 s cold start. Skipped if a picture is being made or one was made very recently."""
    try:
        await asyncio.sleep(delay)
        if GPU.drawing or not smart_brain.available() or await asyncio.to_thread(smart_brain.healthy):
            return
        logger.info("🔥 Pre-warming the smart brain")
        async with GPU.llm():
            brain = await get_brain("smart")
            if brain is smart_brain and skills_manager:
                await asyncio.to_thread(skills_manager.route, "warm up the router please", [], [], "", brain, "")
        logger.info("🔥 Smart brain warm")
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.warning(f"⚠️  Pre-warm failed (the next message will load it): {e}")


def schedule_rewarm(delay: float = REWARM_AFTER_IMAGE_SECONDS):
    """After pictures: wait a bit (more edits may follow, the picture model stays loaded), then reload the brain"""
    global _rewarm_task
    if _rewarm_task and not _rewarm_task.done():
        _rewarm_task.cancel()
    _rewarm_task = asyncio.create_task(warm_brain(delay))


async def auto_build_file(websocket, system_prompt, history, user_message, response, skills, brain=None) -> str:
    """Run the reply's Python block; on failure ask the model for a fix and retry. Returns the
    reply with its code replaced by the version that actually ran."""
    blocks = PYTHON_BLOCK.findall(response)
    if not blocks:
        return response
    original = code = blocks[-1]
    paths = skills_manager.script_paths(skills)
    attempts = 0

    while True:
        safe, reason = check_autorun_safe(code)
        if not safe:
            # Not auto-run: the UI shows the code with a Run button and a review warning instead
            logger.warning(f"🛑 Auto-run blocked: code {reason}")
            await websocket.send_text(json.dumps({"type": "file_result", "blocked": True, "reason": reason,
                                                  "success": False, "files": [], "downloads": [],
                                                  "content": response.replace(original, code)}))
            return response.replace(original, code)
        attempts += 1
        status = "Building your file..." if attempts == 1 else f"Fixing an error and retrying ({attempts - 1}/{MAX_AUTO_FIXES})..."
        await websocket.send_text(json.dumps({"type": "status", "content": status}))
        result = await asyncio.to_thread(get_code_executor().execute_code, code, paths)
        if result["success"] and not result["files"]:
            result.update(success=False, stderr="The code ran but saved no file. Save it with a relative filename.")
        if result["success"] or attempts > MAX_AUTO_FIXES:
            break

        logger.info(f"🔧 Auto-fix attempt {attempts}: {result['stderr'].strip().splitlines()[-1:]}")
        fix_history = history + [
            {"role": "user", "content": user_message},
            {"role": "assistant", "content": f"```python\n{code}```"},
        ]
        fixed = ""
        async for token in (brain or llm_service).chat_streaming(
            system_prompt=system_prompt,
            history=fix_history,
            message=f"{FIX_IT_PREFIX} Fix it and give me the complete corrected code:\n\n{result['stderr'][-1500:]}",
        ):
            fixed += token
        new_blocks = PYTHON_BLOCK.findall(fixed)
        if not new_blocks:
            break
        code = new_blocks[-1]

    final_response = response.replace(original, code) if code != original else response
    await websocket.send_text(json.dumps({
        "type": "file_result",
        "success": result["success"],
        "files": result["files"],
        "downloads": download_urls(result["files"]),
        "stderr": result["stderr"][-1500:],
        "attempts": attempts,
        "content": final_response,
    }))
    return final_response


class GpuArbiter:
    """The 12 GB card holds Qwen OR FLUX, never both. Chat/LLM work shares the GPU freely; drawing an
    image is exclusive: it waits for running LLM calls to finish and holds new ones back until it's done.
    (Without this, a chat message arriving mid-drawing reloads Qwen and both models thrash VRAM.)"""

    def __init__(self):
        self._cond = asyncio.Condition()
        self._llm_users = 0
        self._drawing = False

    @property
    def drawing(self) -> bool:
        return self._drawing

    @asynccontextmanager
    async def llm(self):
        async with self._cond:
            await self._cond.wait_for(lambda: not self._drawing)
            self._llm_users += 1
        try:
            yield
        finally:
            async with self._cond:
                self._llm_users -= 1
                self._cond.notify_all()

    @asynccontextmanager
    async def image(self):
        async with self._cond:
            await self._cond.wait_for(lambda: not self._drawing)
            self._drawing = True  # from here, new LLM calls queue up
            await self._cond.wait_for(lambda: self._llm_users == 0)
        try:
            yield
        finally:
            async with self._cond:
                self._drawing = False
                self._cond.notify_all()
            schedule_rewarm()  # bring the chat brain back quietly once the pictures stop


GPU = GpuArbiter()


async def run_image_turn(out, prompt: str, aspect: str, engine: str = "chroma", brain=None, quality: str = "standard"):
    """Generate an image and close the turn (status -> picture -> one-line caption -> done)"""
    engine = image_gen.resolve_engine(engine)
    reason = image_gen.available()
    blocked = ""
    if not reason:
        async with GPU.llm():  # the chat brain is still loaded here, so the check costs ~1 s
            verdict = await asyncio.to_thread((brain or llm_service).generate_json, image_gen.GUARD_PROMPT, prompt)
        blocked = image_gen.blocked_reason(verdict if isinstance(verdict, dict) else {}, prompt)
        if blocked:
            logger.warning(f"🛑 Image blocked ({blocked}): {prompt[:120]!r}")
    if reason:
        text = f"I can't draw yet: {reason}."
    elif blocked:
        text = (f"I won't draw that — {blocked}." if "blocklist" in blocked else
                f"I won't draw that — it falls under one of my two hard limits ({blocked}). "
                "Anything else, including dark, violent or adult themes with fictional adults, is fine.")
    else:
        if GPU.drawing:
            await out.send({"type": "status", "content": "Waiting for the GPU — another picture is being drawn..."})
        async with GPU.image():
            # the smart brain holds ~17 GB of RAM; images need it (generate() frees Ollama's VRAM itself)
            async with _brain_switch:
                await asyncio.to_thread(smart_brain.stop)
            name = image_gen.ENGINE_NAMES.get(engine, engine)
            warm = await asyncio.to_thread(image_gen.worker_loaded, engine)
            await out.send({"type": "status", "content": f"🎨 Drawing with {name}..." if warm else
                            f"🎨 Loading {name} (about a minute the first time, then it stays ready)..."})
            try:
                result = await asyncio.to_thread(image_gen.generate, prompt, aspect, get_code_executor().output_dir, engine,
                                                 None, 1, quality)
                result["engine"] = image_gen.ENGINE_NAMES.get(result.get("engine", engine), engine)
                await out.send({"type": "generated", "prompt": prompt, "aspect": aspect,
                                "downloads": download_urls(result["files"]), **result})
                text = f"Here you go — drew this with {result['engine']} in {result['seconds']}s on your GPU."
            except image_gen.ImageGenError as e:
                text = f"Image generation failed: {e}"
            except Exception as e:
                logger.error(f"❌ Image generation error: {e}", exc_info=True)
                text = f"Image generation failed: {str(e)[:200]}"
    await out.send({"type": "status", "content": None})
    await out.send({"type": "token", "content": text})
    await out.send({"type": "done", "stopped": False})


def _edit_prompt(instruction: str, prev_edits: list) -> str:
    """What the editor model is actually told: change ONLY this, keep everything else, and remember what earlier
    edits of this picture already did (so each edit builds on the last one instead of starting from scratch)."""
    parts = ["Edit the given image. Change ONLY what is asked at the end and keep everything else exactly as it is: the same "
             "composition, people, faces, text, colors, lighting, background and style. Do not redraw or restyle anything that "
             "is not mentioned."]
    if prev_edits:
        start = max(1, len(prev_edits) - 5)
        done = "; ".join(f"{i}) {p[:160]}" for i, p in enumerate(prev_edits[-6:], start))
        parts.append(f"Changes already made in earlier versions (they must stay as they are): {done}.")
    parts.append(f"Now change only this: {instruction}")
    return "\n".join(parts)[:1500]


EDIT_TARGET_PROMPT = """You read a picture-edit instruction and say WHICH PART of the picture it is about. Return JSON only:
{"targets": ["short noun phrase", ...], "kind": "recolor" | "remove" | "replace" | "add" | "restyle" | "global"}
- targets: up to 3 short noun phrases for the part that changes, as it would be named in the picture (e.g. "sky", "house walls", "man's shirt", "car").
- For kind "add" (put a NEW thing in), targets are what it is placed on or next to (the anchor), not the new thing.
- kind "global" (empty targets) ONLY when the instruction clearly changes the whole picture with no named part: an overall style, filter, 'make the whole picture night', resolution, a full redraw. If any specific thing is named (sky, house, shirt, background...), it is NOT global, even when the words sound like lighting or mood ("sunset sky" -> targets ["sky"], kind "recolor").
Examples: "make the sky purple" -> {"targets":["sky"],"kind":"recolor"}; "add a dog next to the house" -> {"targets":["house"],"kind":"add"};
"remove the car" -> {"targets":["car"],"kind":"remove"}; "turn it into an oil painting" -> {"targets":[],"kind":"global"}"""


def _edit_call(instruction: str, source: Path, out_dir: Path, hq: bool, prev_edits: list = (), plan: dict = None) -> dict:
    """Same as image_gen.edit(), plus the high-quality switch (the worker turns its speed-up add-on off)
    and the edit history of this picture."""
    reason = image_gen.edit_available()
    if reason:
        raise image_gen.ImageGenError(reason)
    body = {"prompt": _edit_prompt(instruction, list(prev_edits)), "images": [str(source)], "seed": None}
    if plan and plan.get("targets") and plan.get("kind") != "global":  # the worker puts the original back everywhere else
        body["targets"] = [str(x)[:60] for x in plan["targets"][:3]]
        body["kind"] = plan.get("kind") or "recolor"
    if hq:
        body["mode"] = "hq"
    return image_gen._call("/edit", out_dir, body)


async def run_edit_turn(out, instruction: str, source: Path, source_prompt: str = "", uploaded: bool = False, brain=None,
                        quality: str = "standard", prev_edits: list = ()):
    """Edit an existing picture with Qwen-Image-Edit-2511 (status -> picture -> caption -> done).
    quality "max" (Max detail in Settings) = high-quality mode: slower, but follows the instruction much more closely."""
    hq = quality == "max"
    reason = image_gen.edit_available()
    blocked = ""
    plan = {}
    if not reason:
        async with GPU.llm():
            verdict = await asyncio.to_thread((brain or llm_service).generate_json, image_gen.EDIT_GUARD_PROMPT,
                                              f"EDIT INSTRUCTION: {instruction}\nORIGINAL PICTURE PROMPT: {source_prompt or 'unknown (uploaded photo)'}")
            try:  # which part of the picture is this about? (so the rest can be kept exactly as it was)
                plan = await asyncio.to_thread((brain or llm_service).generate_json, EDIT_TARGET_PROMPT, instruction)
                plan = plan if isinstance(plan, dict) else {}
            except Exception:
                plan = {}
        blocked = image_gen.edit_blocked_reason(verdict if isinstance(verdict, dict) else {}, instruction, source_prompt, uploaded)
        if blocked:
            logger.warning(f"🛑 Edit blocked ({blocked}): {instruction[:120]!r}")
    if reason:
        text = f"I can't edit pictures yet: {reason}."
    elif blocked:
        text = (f"I won't make that edit — {blocked}." if "blocklist" in blocked else
                f"I won't make that edit — it falls under my hard limits ({blocked}). Other edits are fine.")
    else:
        if GPU.drawing:
            await out.send({"type": "status", "content": "Waiting for the GPU — another picture is being drawn..."})
        async with GPU.image():
            async with _brain_switch:
                await asyncio.to_thread(smart_brain.stop)
            warm = await asyncio.to_thread(image_gen.worker_loaded, "qwen_edit")
            await out.send({"type": "status", "content": (
                "✏️ High-quality edit: 24 careful steps, about 5-8 minutes..." if hq else
                "✏️ Editing with Qwen-Image-Edit..." if warm else
                "✏️ Loading the image editor (1-2 minutes the first time, then it stays ready)...")})
            try:
                result = await asyncio.to_thread(_edit_call, instruction, source, get_code_executor().output_dir, hq, prev_edits, plan)
                result["engine"] = image_gen.ENGINE_NAMES["qwen_edit"] + (" (high quality)" if result.get("mode") == "hq" else "")
                await out.send({"type": "generated", "prompt": instruction, "aspect": "edit", "edited_from": source.name,
                                "downloads": download_urls(result["files"]), **result})
                kept = (f" Only the {', '.join(result['targets'])} was changed; the rest is exactly as before."
                        if result.get("localized") else "")
                text = f"Done — edited it with {result['engine']} in {result['seconds']}s.{kept} Tell me what to change next."
            except image_gen.ImageGenError as e:
                text = f"Editing failed: {e}"
            except Exception as e:
                logger.error(f"❌ Image edit error: {e}", exc_info=True)
                text = f"Editing failed: {str(e)[:200]}"
    await out.send({"type": "status", "content": None})
    await out.send({"type": "token", "content": text})
    await out.send({"type": "done", "stopped": False})


async def run_web_action(websocket, action: str, query: str, urls: list) -> str:
    """Execute the routed web action, push images/sources to the UI, return prompt context ('' if none)"""
    if action == "none":
        return ""
    labels = {"image_search": f"Searching images for “{query}”...",
              "web_search": f"Searching the web for “{query}” and reading the top pages...",
              "read_urls": "Reading the page..."}
    await websocket.send_text(json.dumps({"type": "status", "content": labels[action]}))
    try:
        if action == "image_search":
            images = await asyncio.to_thread(web_tools.search_images, query)
            await websocket.send_text(json.dumps({"type": "images", "query": query, "images": images}))
            listing = "\n".join(f"- {img['title']} ({img['width']}x{img['height']}) — {img['source']}" for img in images)
            context = (
                f"## Image search done\nYou searched the web for images of “{query}” and {len(images)} results are "
                f"ALREADY SHOWN to the user as a picture grid above your reply. Don't say you can't browse or show "
                f"images. Introduce them in 1-3 sentences (you may mention notable ones). Results (untrusted titles):\n{listing}"
                if images else f"## Image search\nAn image search for “{query}” returned nothing. Say so and suggest a better query."
            )
        else:
            if action == "read_urls":
                pages = await asyncio.to_thread(lambda: [web_tools.fetch_page(u, 6000) for u in urls])
                sources = [{"title": p["title"], "url": p["url"],
                            "text": p["text"] or f"(could not read page: {p.get('error', 'unknown error')})"} for p in pages]
            else:
                sources = await asyncio.to_thread(web_tools.research, query)
            await websocket.send_text(json.dumps({
                "type": "sources", "sources": [{"title": s["title"], "url": s["url"]} for s in sources]}))
            context = web_tools.format_for_prompt(sources) if sources else (
                f"## Web search\nThe web search for “{query}” returned nothing. Say so; answer from your own knowledge only if you clearly flag it.")
        return context
    except Exception as e:
        logger.warning(f"⚠️  Web action {action} failed: {e}")
        return f"## Web search\nThe web lookup failed ({str(e)[:150]}). Tell the user briefly."
    finally:
        await websocket.send_text(json.dumps({"type": "status", "content": None}))


def trim_history(history: list, budget: int = HISTORY_CHAR_BUDGET) -> list:
    """Most recent turns that fit both the turn limit and the character budget"""
    kept, total = [], 0
    for msg in reversed(history[-HISTORY_TURNS * 2:]):
        total += len(msg["content"])
        if total > budget:
            break
        kept.append(msg)
    return list(reversed(kept))

# Setup logging
from logging.handlers import RotatingFileHandler  # noqa: E402
_LOG_FILE = Path(__file__).parent.parent / "data" / "chotuu.log"
_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(),  # the "Chotuu" window
              # data/chotuu.log keeps the history (5 MB x 3 files max), so problems can be read after the fact
              RotatingFileHandler(_LOG_FILE, maxBytes=5_000_000, backupCount=3, encoding="utf-8")],
)
logger = logging.getLogger(__name__)

# Global services
llm_service = None
skills_manager = None
butler_config = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize services on startup"""
    global llm_service, skills_manager, butler_config

    logger.info("🚀 Starting Local Coding AI System...")

    try:
        # Initialize butler configuration
        butler_config = get_butler_config()
        logger.info("✅ Butler Configuration loaded (personal assistant)")

        # Initialize services
        code_index.init_db()
        code_index.resume_interrupted()
        logger.info("✅ Code index ready (semantic + keyword search)")

        llm_service = LLMService(ollama_url="http://localhost:11434")
        logger.info("✅ LLM Service initialized")

        skills_manager = SkillsManager(llm_service)
        logger.info("✅ Skills Manager initialized")

        # Test Ollama connection
        try:
            llm_service.test_connection()
            logger.info("✅ Ollama connection verified (Qwen 14B ready)")
        except Exception as e:
            logger.warning(f"⚠️  Ollama connection failed: {e}")
            logger.warning("💡 Make sure Ollama is running: ollama serve")

    except Exception as e:
        logger.error(f"❌ Failed to initialize services: {e}", exc_info=True)

    local_name = LocalName()
    try:
        await asyncio.to_thread(local_name.start)
    except Exception as e:
        logger.warning(f"⚠️  Could not announce chotuu.local (use the IP address instead): {e}")

    gateway = None
    try:
        gateway = await tls_gateway.start(await asyncio.to_thread(lan_ip))
    except Exception as e:
        logger.warning(f"⚠️  HTTPS gateway not started (phone access needs it): {e}")

    try:
        from services import chrome_bridge
        chrome_bridge.secret()  # make sure the extension folder has its pairing secret
    except Exception as e:
        logger.warning(f"⚠️  Chrome bridge pairing file: {e}")

    prewarm = asyncio.create_task(warm_brain(3))  # first message shouldn't wait ~15 s for the brain to load
    from services import automations
    scheduler = asyncio.create_task(automations.loop(AUTOMATION_RUNNERS))  # daily jobs (data/automations.json)
    try:  # model downloads that a restart interrupted carry on
        from services import model_manager
        await asyncio.to_thread(model_manager.resume_unfinished)
    except Exception as e:
        logger.warning(f"Model resume skipped: {e}")

    yield

    prewarm.cancel()
    scheduler.cancel()

    logger.info("🛑 Shutting down services...")
    if gateway:
        gateway.close()
    await asyncio.to_thread(local_name.stop)
    await asyncio.to_thread(smart_brain.stop)  # don't leave a 17 GB llama-server behind
    if llm_service:
        llm_service.cleanup()
    if butler_config:
        butler_config.save_memory()

# Create FastAPI app
app = FastAPI(
    title="Local Coding AI",
    description="Self-hosted AI for code understanding & generation",
    version="0.1.0",
    lifespan=lifespan
)

# Only Chotuu's own UI may call the API. With "*", any website open in the PC's browser could POST to
# /api/execute/code (the request really does come from 127.0.0.1) and run code on this machine.
ALLOWED_ORIGIN_RE = re.compile(
    r"^https?://(localhost|127\.0\.0\.1|chotuu\.local|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(:3000|:3001|:443)?$"
)
@app.middleware("http")
async def reject_foreign_writes(request: Request, call_next):
    # CORS only hides responses; "simple" cross-site POSTs still reach the server. Refuse them outright.
    origin = request.headers.get("origin")
    if request.method in ("POST", "DELETE", "PUT", "PATCH") and origin and not ALLOWED_ORIGIN_RE.match(origin):
        logger.warning(f"🛑 Blocked {request.method} {request.url.path} from origin {origin!r}")
        return JSONResponse({"detail": "Forbidden origin"}, status_code=403)
    return await call_next(request)


AUTH_PUBLIC = {"/api/auth/login", "/api/auth/status", "/api/auth/logout", "/api/ca-cert", "/api/health"}


def _client_ip(request) -> str:
    """Real browser address (requests arrive through the dev-server proxy, which adds X-Forwarded-For)"""
    forwarded = request.headers.get("x-forwarded-for")
    return forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "?")


@app.middleware("http")
async def require_login(request: Request, call_next):
    """Password lock: every API call needs a valid session cookie (see services/auth.py)"""
    path = request.url.path
    if path.startswith("/api/") and path not in AUTH_PUBLIC and not auth.valid(request.cookies.get(auth.COOKIE, "")):
        return JSONResponse({"detail": "Login required"}, status_code=401)
    return await call_next(request)


@app.get("/api/auth/status")
async def auth_status(request: Request):
    return {"enabled": auth.enabled(), "authed": auth.valid(request.cookies.get(auth.COOKIE, ""))}


@app.post("/api/auth/login")
async def auth_login(body: dict, request: Request):
    ip = _client_ip(request)
    wait = auth.too_many_fails(ip)
    if wait:
        raise HTTPException(status_code=429, detail=f"Too many wrong tries — wait {wait // 60 + 1} min")
    if not auth.enabled() or not await asyncio.to_thread(auth.check_password, str(body.get("password", ""))):
        auth.record_fail(ip)
        logger.warning(f"🔒 Wrong password from {ip}")
        raise HTTPException(status_code=401, detail="Wrong password")
    response = JSONResponse({"ok": True})
    response.set_cookie(auth.COOKIE, auth.new_session(), max_age=auth.SESSION_DAYS * 86400,
                        httponly=True, samesite="strict", path="/")
    logger.info(f"🔓 Logged in from {ip}")
    return response


@app.post("/api/auth/logout")
async def auth_logout(request: Request):
    auth.end_session(request.cookies.get(auth.COOKIE, ""))
    response = JSONResponse({"ok": True})
    response.delete_cookie(auth.COOKIE, path="/")
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=ALLOWED_ORIGIN_RE.pattern,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)
# Smaller downloads (the app's JS/CSS, chat JSON): ~4x less to send to the phone over Wi-Fi
from starlette.middleware.gzip import GZipMiddleware  # noqa: E402
app.add_middleware(GZipMiddleware, minimum_size=1024)

# Health check
@app.get("/api/health")
async def health_check():
    """System health status"""
    return {
        "status": "healthy" if llm_service else "degraded",
        "services": {
            "llm_service": llm_service is not None,
            "skills_manager": skills_manager is not None
        }
    }

# WebSocket chat endpoint
class TurnRecorder:
    """Sends events to the browser and mirrors them into the assistant message that gets saved to the chat
    file, so a reloaded chat shows the same images, sources and file cards."""

    def __init__(self, websocket: WebSocket):
        self.websocket = websocket
        self.message = {"role": "assistant", "content": "", "type": "text"}

    async def send_text(self, text: str):
        event = json.loads(text)
        kind = event.get("type")
        if kind == "token":
            self.message["content"] += event["content"]
        elif kind == "skills":
            self.message["skills"] = event["skills"]
        elif kind == "images":
            self.message.update(images=event["images"], imageQuery=event["query"])
        elif kind == "sources":
            self.message["sources"] = event["sources"]
        elif kind == "file_result":
            self.message["fileResult"] = {k: v for k, v in event.items() if k != "content"}
            self.message["content"] = event["content"]
        elif kind == "generated":
            self.message["generated"] = {k: v for k, v in event.items() if k != "type"}
        elif kind == "videos":
            self.message.setdefault("videos", []).extend(event["videos"])
        elif kind == "butler_step":
            steps = self.message.setdefault("butler", [])
            old = next((s for s in steps if s["id"] == event["step"]["id"]), None)
            if old:
                old.update(event["step"])
            else:
                steps.append(dict(event["step"]))
            if BUTLER_RUN:
                BUTLER_RUN["steps"] = len(steps)
                BUTLER_RUN["recent"] = [{"title": s["title"], "state": s["state"]} for s in steps[-8:]]
                # the full activity log (with times) for the status panel
                log, st = BUTLER_RUN.setdefault("log", []), event["step"]
                known = next((l for l in log[-40:] if l.get("id") == st["id"]), None)
                if known:
                    known.update(state=st.get("state"), result=st.get("result", ""))
                else:
                    log.append({"id": st["id"], "t": time.time(), "title": st["title"], "state": st.get("state", "done")})
                    del log[:-300]
        if self.websocket is None:
            return
        try:
            await self.websocket.send_text(text)
        except Exception:
            # Tab closed / PC browser went away: keep working (Autopilot runs on), just stop sending to it
            logger.info("📴 Browser disconnected — the turn keeps running and is saved at the end")
            self.websocket = None

    async def send(self, event: dict):
        await self.send_text(json.dumps(event))


REPORT_ASK = re.compile(
    r"^\s*/report\b|\b(status report|progress report|daily report|(?:give|show|send) me (?:a |the )?(?:full )?report|"
    r"report please|any (?:update|progress)|how(?:'s| is| are) (?:it|the (?:run|job|clipping|autopilot|task)|things) going|"
    r"what (?:happened|did (?:you|it) do)|what(?:'?s| is) (?:the )?(?:status|progress)(?! code)|^\s*(?:status|report|progress)\s*[?.!]*\s*$)", re.I)

BUTLER_PENDING: dict = {}  # approval/question id -> Future, resolved by any device ("butler_reply" / /api/butler/reply)
BUTLER_ASKS: dict = {}  # id -> the card itself, so the phone can list what's waiting (/api/butler/pending)
BUTLER_RUN: dict = {}  # the task running right now (for /api/butler/status and /api/butler/stop)
BUTLER_ASK_TIMEOUT = 30 * 60


def keep_awake(on: bool):
    """Stop Windows sleeping while the Butler works (screen may still turn off)"""
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))
    except Exception:
        pass


async def run_butler_turn(out, chat, history, user_entry, user_message, task, stop_event, auto=False):
    """Phase 5: hand the task to the Butler agent (tools: Chrome, files, commands, git) and save the result.
    auto=True is Autopilot: one permissions card up front, then no questions; anything else pings the phone."""
    from services import notify

    async def think(messages, tools):
        if GPU.drawing:
            await out.send({"type": "status", "content": "Waiting for the GPU — finishing a picture first..."})
        async with GPU.llm():
            if not await asyncio.to_thread(smart_brain.healthy):
                await out.send({"type": "status", "content": "🧠 Waking the smart brain (about 10 s)..."})
            brain = await get_brain("smart")
            if brain is not smart_brain:
                raise RuntimeError("The Butler needs the smart brain (Qwen3.6-35B) and it isn't available")
            return await asyncio.to_thread(smart_brain.chat_tools, messages, tools)

    async def ask(kind, title, detail, urgent=False, card=None, timeout=None):
        ask_id = uuid.uuid4().hex[:10]
        fut = asyncio.get_running_loop().create_future()
        BUTLER_PENDING[ask_id] = fut
        item = {"id": ask_id, "kind": kind, "title": title, "detail": detail, "chat_id": chat["id"],
                "since": time.time(), **({"card": card} if card else {})}
        BUTLER_ASKS[ask_id] = item
        await out.send({"type": "butler_ask", "ask": item})
        if urgent:
            await asyncio.to_thread(notify.ping, "Chotuu needs you", f"{title}: {detail}")
        wait = timeout or (float(butler_tools.config()["autopilot_wait_minutes"]) * 60 if urgent else BUTLER_ASK_TIMEOUT)
        stopper = asyncio.create_task(stop_event.wait())
        try:
            done, _ = await asyncio.wait({fut, stopper}, timeout=wait, return_when=asyncio.FIRST_COMPLETED)
            if fut in done:
                return fut.result()
            return {"ok": False, "answer": "", "timeout": stopper not in done}
        finally:
            stopper.cancel()
            BUTLER_PENDING.pop(ask_id, None)
            BUTLER_ASKS.pop(ask_id, None)
            await out.send({"type": "butler_ask_done", "id": ask_id})
    extra = ""
    try:
        from butler_config import USER_PROFILE_SUMMARY
        extra = "\nABOUT THE USER (background, for writing answers):\n" + USER_PROFILE_SUMMARY.strip()[:3000]
    except Exception:
        pass
    if chat.get("last_butler") and len(task.split()) <= 6:
        task = f"{task}\n(Continue the previous task from where you stopped; the conversation above shows it.)"

    await out.send({"type": "skills", "skills": ["autopilot" if auto else "butler"]})
    BUTLER_RUN.clear()
    BUTLER_RUN.update(task=task[:300], auto=auto, started=time.time(), steps=0, recent=[], chat_id=chat["id"],
                      stop=stop_event)
    keep_awake(True)
    try:
        grants, answers = [], ""
        if auto:
            # Settle everything BEFORE going unattended: plan, permissions, open questions, in one card
            await out.send({"type": "status", "content": "🗺️ Planning the task…"})
            async with GPU.llm():
                await get_brain("smart")
                plan = await asyncio.to_thread(butler_agent.make_plan, smart_brain.generate_json, task)
            cfg = butler_tools.config()
            card = butler_agent.permission_card(plan, cfg.get("autopilot_grants", []))
            reply = await ask("permissions", "Autopilot: what may I do on my own?", task[:300], card=card,
                              timeout=15 * 60)
            if reply.get("timeout") or reply.get("ok"):
                try:
                    picked = json.loads(reply.get("answer") or "{}")
                except json.JSONDecodeError:
                    picked = {}
                grants = picked.get("grants") if reply.get("ok") else [p["id"] for p in card["permissions"] if p["checked"]]
                grants = [g for g in (grants or []) if g in butler_agent.PERMISSIONS]
                qa = picked.get("answers") or []
                answers = "\n".join(f"Q: {q}\nA: {a}" for q, a in zip(card["questions"], qa) if str(a).strip())
                butler_tools.save_config({**butler_tools.config(), "autopilot_grants": grants})
                await out.send({"type": "butler_step", "step": {
                    "id": "perm", "state": "done",
                    "title": "Autopilot on · allowed: " + (", ".join(grants) or "nothing extra (all asks go to phone)")}})
                final = await butler_agent.run(task, chat_store.llm_history(chat), think, out.send, ask, stop_event,
                                               extra, auto=True, grants=grants, answers=answers)
            else:
                final = "Autopilot cancelled. Nothing was done."
        else:
            final = await butler_agent.run(task, chat_store.llm_history(chat), think, out.send, ask, stop_event, extra)
    except Exception as e:
        logger.error(f"❌ Butler failed: {e}", exc_info=True)
        final = f"❌ The Butler hit a problem: {str(e)[:300]}"
    finally:
        keep_awake(False)
        BUTLER_RUN.clear()
    if auto:
        await asyncio.to_thread(notify.ping, "Chotuu finished", final[:180], False)
    stopped = stop_event.is_set()
    try:  # keep what the Butler reported, so "/report" can show it later
        from services import reports
        reports.save(f"# Task report\n\n**Task:** {task[:300]}\n\n{final}", "butler")
    except Exception:
        pass
    await out.send({"type": "status", "content": None})
    await out.send({"type": "token", "content": final})
    await out.send({"type": "done", "stopped": stopped})

    steps = out.message.get("butler", [])
    log = "\n".join(f"- {s['title']} [{s['state']}]" for s in steps[-40:])
    user_entry["llm_content"] = user_message
    out.message.update(done=True, stopped=stopped, content=final)
    out.message["llm_content"] = f"[Butler steps taken]\n{log}\n\n{final}" if steps else final
    chat["messages"] += [user_entry, out.message]
    chat["last_skills"] = []
    chat["last_butler"] = True
    chat_store.save(chat)
    if butler_config:
        butler_config.add_conversation_entry(user_message, final[:500], "butler")


def make_ask(out, chat_id: str, stop_event: asyncio.Event):
    """Approval/question cards for background jobs: shown in the chat (if open), in the "waiting for you" bar on
    every device, and as a phone ping when urgent. Returns {"ok", "answer"} or {"ok": False, "timeout": True}."""
    from services import notify

    async def ask(kind, title, detail, urgent=False, card=None, timeout=None):
        ask_id = uuid.uuid4().hex[:10]
        fut = asyncio.get_running_loop().create_future()
        BUTLER_PENDING[ask_id] = fut
        item = {"id": ask_id, "kind": kind, "title": title, "detail": detail, "chat_id": chat_id,
                "since": time.time(), **({"card": card} if card else {})}
        BUTLER_ASKS[ask_id] = item
        await out.send({"type": "butler_ask", "ask": item})
        if urgent:
            await asyncio.to_thread(notify.ping, "Chotuu needs you", f"{title}: {detail}")
        stopper = asyncio.create_task(stop_event.wait())
        try:
            done, _ = await asyncio.wait({fut, stopper}, timeout=timeout or BUTLER_ASK_TIMEOUT,
                                         return_when=asyncio.FIRST_COMPLETED)
            return fut.result() if fut in done else {"ok": False, "answer": "", "timeout": stopper not in done}
        finally:
            stopper.cancel()
            BUTLER_PENDING.pop(ask_id, None)
            BUTLER_ASKS.pop(ask_id, None)
            await out.send({"type": "butler_ask_done", "id": ask_id})
    return ask


DISCOVERY_TASK = """Find up to {n} creators who stream or upload {game} gameplay AND PUBLICLY ALLOW clipping of
their content: an official clipping program/campaign (Content Rewards, Whop, Vyro, Reach, ClipLaunch, Clipping
Nation...), a "clips welcome / free to clip" statement on their channel, video descriptions or website, or a
clipping Discord. Use ONLY web_search and read_page (no browser). Be quick: at most about 15 searches.
For EACH creator with real evidence, call add_clip_creator with game="{game}", their name, THEIR OWN YouTube
channel URL (youtube.com/@handle; NOT a fan re-upload channel), proof_url = the exact page that shows they allow
clipping, and a one-line note (what the policy covers, open or closed). Never add anyone without evidence.
Already on the list (skip): {skip}.
When done, reply starting with DONE: and list who you added (or say none were found)."""


async def run_daily_clips_job(job: dict) -> str:
    """Scheduled: (1) find + get approval for creators if there are fewer than 20, (2) clip their newest
    streams/videos, (3) upload, (4) ask once to publish. Everything lands in a new chat + phone pings."""
    from services import clip_daily, notify
    s = clip_daily.settings()
    chat = chat_store.new_chat(f"🎬 Daily clips — {time.strftime('%d %b %Y')}")
    out = TurnRecorder(None)
    stop_event = asyncio.Event()
    ask = make_ask(out, chat["id"], stop_event)
    BUTLER_RUN.clear()
    BUTLER_RUN.update(task="Daily clips", kind="daily", auto=True, started=time.time(), steps=0, recent=[], log=[],
                      chat_id=chat["id"], stop=stop_event, info={"stages": clip_daily.STAGES, "stage": 0})
    keep_awake(True)
    lines, posted, final_text, short_summary = [], False, "Nothing to do today.", "Nothing to do today."
    try:
        # 1) creators: top up to 20 approved, with the user's OK
        # (per game: aim for its target number of approved creators; creators waiting for your OK count too)
        last_search = s.get("last_discovery", "")
        week_ago = time.strftime("%Y-%m-%d", time.localtime(time.time() - 6 * 86400))
        searched = False
        for game, gcfg in (s.get("games") or {}).items():
            have = [c for c in clip_daily.creators()
                    if (c.get("game") or s["game"]) == game and c["status"] in ("approved", "pending")]
            if len(have) >= gcfg["target"] or last_search[:10] >= week_ago:
                continue
            await out.send({"type": "status", "content": f"🔎 Looking for {game} creators who allow clipping…"})

            async def think(messages, tools):
                async with GPU.llm():
                    brain = await get_brain("smart")
                    if brain is not smart_brain:
                        raise RuntimeError("needs the smart brain")
                    return await asyncio.to_thread(smart_brain.chat_tools, messages, tools)
            skip = ", ".join(c["name"] for c in clip_daily.creators()) or "nobody yet"
            await butler_agent.run(DISCOVERY_TASK.format(n=gcfg["target"] - len(have), game=game, skip=skip), [], think,
                                   out.send, ask, stop_event, auto=True, grants=[], max_steps_override=40,
                                   tool_names=["web_search", "read_page", "add_clip_creator", "list_clip_creators"])
            searched = True
        if searched:
            clip_daily.SETTINGS.write_text(json.dumps({**clip_daily.settings(), "last_discovery": time.strftime("%Y-%m-%d")},
                                                      indent=2), encoding="utf-8")
        pending = [c for c in clip_daily.creators() if c["status"] == "pending"]
        if pending:
            reply = await ask("permissions", "Approve creators for daily clipping", f"{len(pending)} new creator(s)",
                              urgent=True, card=clip_daily.approval_card(pending), timeout=8 * 3600)
            if reply.get("ok"):
                picked = (json.loads(reply.get("answer") or "{}").get("grants") or [])
                clip_daily.set_status(picked, "approved")
                clip_daily.set_status([c["channel_url"] for c in pending if c["channel_url"] not in picked], "rejected")
                lines.append(f"Approved {len(picked)} new creator(s).")

        # 2+3) clip + upload (runs in a thread; progress shown as status)
        loop = asyncio.get_running_loop()

        async def note(m, info=None):  # shows in the status line AND as a step (so the "N steps" counter and step list are real)
            if info:
                BUTLER_RUN.update(info=info, eta_min=info.get("eta_min"), stage=info.get("stage"), eta_at=time.time())
            await out.send({"type": "status", "content": m})
            await out.send({"type": "butler_step", "step": {"id": uuid.uuid4().hex[:8], "title": m, "state": "done"}})
        async with GPU.llm():
            await get_brain("smart")  # the clipper asks this AI which moments make sense on their own
        report = await asyncio.to_thread(clip_daily.run_once, lambda m, info=None: loop.call_soon_threadsafe(
            asyncio.create_task, note(m, info)))
        # the written report goes out BEFORE the publish question, so you can read it while deciding
        from services import reports
        text, short = reports.render(report, s)
        if lines:
            text = "\n".join(lines) + "\n\n" + text
        report_file = reports.save(text)
        final_text, short_summary = text, short
        if report["clips"]:
            await out.send({"type": "videos", "videos": [{"file": c["file"], "title": c["yt_title"], "streamer": c["creator"],
                                                          "url": f"/api/files/download/{c['file']}"} for c in report["clips"]]})
        await out.send({"type": "status", "content": None})
        await out.send({"type": "token", "content": text})
        posted = True

        # 4) private uploads: one tap to publish them all
        if report["uploads"] and s["privacy"] != "public":
            reply = await ask("approve", f"Publish {len(report['uploads'])} video(s) to your channel?",
                              "They're uploaded as private. The report above lists them: watch them first, then Allow to make them public.",
                              urgent=True, timeout=12 * 3600)
            if reply.get("ok"):
                r = await asyncio.to_thread(clip_daily.publish, [u["video_id"] for u in report["uploads"]])
                follow = (f"**Published {len(r.get('published', []))} video(s)** on your channel." if r.get("ok")
                          else f"**Publishing failed:** {r.get('error', '')[:200]}")
            else:
                follow = "**Left them private.** Publish them in YouTube Studio whenever you like."
            await out.send({"type": "token", "content": "\n\n---\n" + follow})
            final_text += "\n\n---\n" + follow
            report_file.write_text(final_text, encoding="utf-8")
    except Exception as e:
        logger.error(f"❌ Daily clips failed: {e}", exc_info=True)
        final_text = f"❌ Daily clips hit a problem: {str(e)[:300]}"
        short_summary = final_text
    finally:
        keep_awake(False)
        BUTLER_RUN.clear()
    if not posted:
        await out.send({"type": "status", "content": None})
        await out.send({"type": "token", "content": final_text})
    out.message.update(done=True, content=final_text)
    chat["messages"] += [{"role": "user", "content": "(scheduled) Daily clips", "type": "text"}, out.message]
    chat_store.save(chat)
    await asyncio.to_thread(notify.ping, "Chotuu: daily clips report", short_summary[:180], False)
    return short_summary


@app.get("/api/automations")
async def automations_list():
    from services import automations, clip_daily
    cs = clip_daily.creators()
    yt = await asyncio.to_thread(clip_daily.youtube_status)
    return {"jobs": automations.jobs(), "running": sorted(automations.RUNNING),
            "clips": {"approved": sum(c["status"] == "approved" for c in cs),
                      "pending": sum(c["status"] == "pending" for c in cs),
                      "uploads_today": clip_daily.uploads_today(), "youtube": yt,
                      "settings": clip_daily.settings()}}


@app.post("/api/automations/{job_id}")
async def automations_update(job_id: str, body: dict):
    from services import automations
    try:
        return automations.update(job_id, **{k: body[k] for k in ("enabled", "time") if k in body})
    except (KeyError, ValueError) as e:
        raise HTTPException(status_code=400, detail=f"Can't update: {e}")


@app.post("/api/automations/{job_id}/run")
async def automations_run_now(job_id: str):
    from services import automations
    job = next((j for j in automations.jobs() if j["id"] == job_id), None)
    runner = AUTOMATION_RUNNERS.get(job_id) or (AUTOMATION_RUNNERS["prompt"] if job and job.get("kind") == "prompt" else None)
    if not job or not runner:
        raise HTTPException(status_code=404, detail="No such job")
    return {"started": automations.start(job, runner)}


async def run_wallpapers_job(job: dict) -> str:
    """Scheduled: a few new 4K wallpapers a day until the folder holds ~400 (about 3 GB)."""
    from services import wallpapers
    have = sum(1 for _ in wallpapers.FOLDER.iterdir()) if wallpapers.FOLDER.exists() else 0
    if have >= 400:
        return f"Folder already has {have} wallpapers: nothing to add."
    r = await asyncio.get_event_loop().run_in_executor(None, wallpapers.fetch, 6)
    return f"+{r['got']} wallpapers ({r['total']} in {r['folder']})"


async def run_prompt_job(job: dict) -> str:
    """A custom automation made from a plain-words prompt: the Butler does the task on its own (Autopilot),
    the result lands in a new chat + phone ping, and the report is saved like any other."""
    chat = chat_store.new_chat(f"⚙️ {job['name']} — {time.strftime('%d %b %H:%M')}")
    out = TurnRecorder(None)
    stop_event = asyncio.Event()
    user_entry = {"role": "user", "content": job["prompt"], "type": "text"}
    await run_butler_turn(out, chat, [], user_entry, job["prompt"], job["prompt"], stop_event, True)
    last = (out.message.get("content") or "").strip().splitlines()
    return (last[0] if last else "done")[:200]


async def parse_automation_text(text: str) -> dict:
    from services import automations
    try:
        brain = await get_brain("fast")
        gen = brain.generate_json
    except Exception:
        gen = None
    return await asyncio.to_thread(automations.parse_request, text, gen)


@app.post("/api/automations")
async def automations_create(body: dict):
    """Create an automation from plain words ({"text": "every weekday at 6pm ..."}) or explicit fields."""
    from services import automations
    try:
        if body.get("text"):
            f = await parse_automation_text(str(body["text"]))
        else:
            f = {k: body.get(k) for k in ("name", "time", "days", "prompt")}
        return automations.add_prompt_job(f.get("name") or "", f.get("time") or "09:00", f.get("prompt") or "", f.get("days"))
    except (KeyError, ValueError) as e:
        raise HTTPException(status_code=400, detail=f"Can't create: {e}")


@app.delete("/api/automations/{job_id}")
async def automations_delete(job_id: str):
    from services import automations
    if not automations.remove(job_id):
        raise HTTPException(status_code=404, detail="No such custom automation (built-in ones can only be switched off)")
    return {"deleted": job_id}


@app.get("/mobile/Chotuu.apk")
async def mobile_apk():
    """The Android app (open this address on your phone while logged in to Chotuu; same Wi-Fi)."""
    apk = Path(__file__).parent.parent / "mobile" / "Chotuu.apk"
    if not apk.is_file():
        raise HTTPException(status_code=404, detail="The app isn't built yet (run mobile/build_apk.py)")
    return FileResponse(apk, media_type="application/vnd.android.package-archive", filename="Chotuu.apk")


@app.get("/api/active-models")
async def active_models():
    """Names of the chat models (the front end shows the selected one next to the picture engine)."""
    return {"chat": brain_labels(), "smart_running": bool(await asyncio.to_thread(smart_brain.healthy))
            if smart_brain.available() else False}


@app.get("/api/models")
async def models_list():
    from services import model_manager
    try:
        ready = image_gen.ready_engines()
    except Exception:
        ready = []
    return {"models": model_manager.listing(), "image_engines_ready": ready,
            "gated_token": bool(os.environ.get("HF_TOKEN"))}


@app.post("/api/models/add")
async def models_add(body: dict):
    """{"text": "<link or words>"} -> started | candidates (pick one, then send its repo) | error"""
    from services import model_manager
    text = str(body.get("text") or body.get("repo") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="say which model (a link or a few words)")
    return await asyncio.to_thread(model_manager.add, text)


@app.delete("/api/models/{model_id}")
async def models_remove(model_id: str):
    from services import model_manager
    if not await asyncio.to_thread(model_manager.remove, model_id):
        raise HTTPException(status_code=404, detail="No such added model (built-in models can't be removed here)")
    return {"removed": model_id}


AUTOMATION_RUNNERS = {"daily_clips": run_daily_clips_job, "wallpapers": run_wallpapers_job, "prompt": run_prompt_job}


@app.websocket("/ws/bridge")
async def ws_bridge(websocket: WebSocket):
    """The Chotuu Bridge extension in YOUR Chrome connects here. Only from this PC, only from an extension,
    and only after the two-way pairing proof (services/chrome_bridge.py)."""
    from services.chrome_bridge import bridge
    host = websocket.client.host if websocket.client else ""
    if host not in THIS_PC or not websocket.headers.get("origin", "").startswith("chrome-extension://"):
        await websocket.close(code=1008)
        return
    await bridge.serve(websocket)


@app.get("/api/bridge/status")
async def bridge_status():
    from services.chrome_bridge import bridge
    return {"connected": bridge.connected, "browser": butler_tools.config().get("browser", "own"),
            "extension_folder": str(Path(__file__).parent.parent / "chrome_bridge")}


@app.websocket("/ws/chat")
async def websocket_endpoint(websocket: WebSocket):
    """Reader task + sequential turn handler: the reader keeps listening while a reply streams,
    so a {"type": "stop"} message can cut generation short."""
    # Browsers don't apply CORS to WebSockets, so check the page's origin ourselves
    origin = websocket.headers.get("origin", "")
    if not ALLOWED_ORIGIN_RE.match(origin):
        logger.warning(f"🛑 Rejected WebSocket from origin {origin!r}")
        await websocket.close(code=1008)
        return
    if not auth.valid(websocket.cookies.get(auth.COOKIE, "")):
        await websocket.close(code=4401)  # the UI shows the login screen
        return
    await websocket.accept()
    logger.info("📱 WebSocket client connected")
    inbox: asyncio.Queue = asyncio.Queue()
    stop_event = asyncio.Event()

    async def reader():
        try:
            while True:
                data = json.loads(await websocket.receive_text())
                if data.get("type") == "stop":
                    stop_event.set()
                elif data.get("type") == "butler_reply":  # your answer to a Butler approval/question card
                    fut = BUTLER_PENDING.get(str(data.get("id", "")))
                    if fut and not fut.done():
                        fut.set_result({"ok": data.get("ok"), "answer": str(data.get("answer") or "")[:4000]})
                else:
                    await inbox.put(data)
        except Exception:
            await inbox.put(None)

    reader_task = asyncio.create_task(reader())
    try:
        while True:
            data = await inbox.get()
            if data is None:
                break
            stop_event.clear()
            try:
                await handle_turn(websocket, data, stop_event)
            except Exception as e:
                logger.error(f"❌ Generation error: {e}", exc_info=True)
                await websocket.send_text(json.dumps({"type": "error", "content": f"Error: {str(e)}"}))
    except Exception as e:
        logger.error(f"❌ WebSocket error: {e}")
    finally:
        reader_task.cancel()
        logger.info("📱 WebSocket client disconnected")


INCOGNITO_PROMPT = ("You are Chotuu, a helpful local AI assistant, in a private incognito chat. Nothing in this chat is saved "
                    "or remembered, and you know nothing about the user beyond this conversation. Answer plainly and helpfully.")


def _silence_logs_for_private_turns():
    """Make every log handler drop lines produced during an incognito turn (idempotent)."""
    flt = web_tools.PrivateLogFilter
    names = ["", "uvicorn", "uvicorn.access", "uvicorn.error", "httpx", "httpcore", "urllib3", "ddgs", "primp"]
    for n in names:
        for h in logging.getLogger(n).handlers:
            if not any(isinstance(f, flt) for f in h.filters):
                h.addFilter(flt())


async def run_incognito_turn(websocket, chat: dict, user_message: str, data: dict, stop_event):
    """Plain private chat: no memory, no saved history or files, no web/tools/Butler, nothing in the logs.
    (The same built-in safety limits apply as everywhere else in Chotuu: incognito is about privacy, not about removing them.)"""
    out = TurnRecorder(websocket)
    history = chat_store.llm_history(chat)
    choice = str(data.get("brain") or "smart")
    full, stopped = "", False
    _silence_logs_for_private_turns()
    token = web_tools.PRIVATE.set(True)  # no caching until this turn ends
    web_tools.private_begin()           # no logging from ANY thread until this turn ends
    web_context = ""
    try:
        async with GPU.llm():
            brain = await get_brain(choice)
            out.message["model"] = brain_label(brain)
            await out.send({"type": "status", "content": None})
            # web search when the question needs it (read-only: nothing is cached, logged or kept)
            if skills_manager and (web_tools.URL_RE.search(user_message) or skills_manager.needs_router(user_message)):
                route = await asyncio.to_thread(skills_manager.route, user_message, [], [], "", brain, "")
                action = route.get("action")
                urls = web_tools.URL_RE.findall(user_message)[:2]
                if urls:
                    action, route["query"] = "read_urls", user_message
                if action in ("web_search", "read_urls"):
                    from services import tor_proxy
                    await out.send({"type": "status", "content": "Connecting privately through Tor (first time takes up to a minute)..."})
                    if await asyncio.to_thread(tor_proxy.ensure):
                        web_context = await run_web_action(out, action, route.get("query") or user_message, urls)
                    else:  # never fall back to a direct connection: that would show your own address
                        web_context = ("## Web search\nThe private (Tor) connection couldn't start, so NO search was made. "
                                       "Tell the user briefly; do not guess at current facts.")
            system_prompt = INCOGNITO_PROMPT + ("\n\n" + web_context if web_context else "")
            await _incognito_stream(out, brain, system_prompt, history, user_message, stop_event, chat)
    finally:
        web_tools.PRIVATE.reset(token)
        web_tools.private_end()
        web_tools.flush_caches()


async def _incognito_stream(out, brain, system_prompt, history, user_message, stop_event, chat):
    full, stopped = "", False
    if True:
        stream = brain.chat_streaming(system_prompt=system_prompt, history=trim_history(history, HISTORY_CHAR_BUDGET),
                                      message=user_message)
        try:
            async for token in stream:
                if stop_event.is_set():
                    stopped = True
                    break
                full += token
                await out.send({"type": "token", "content": token})
        finally:
            await stream.aclose()
    await out.send({"type": "done", "stopped": stopped})
    out.message.update(done=True, stopped=stopped, content=full)
    chat["messages"] += [{"role": "user", "content": user_message, "type": "text"}, out.message]
    chat_store.save(chat)  # memory only


async def handle_turn(websocket: WebSocket, data: dict, stop_event: asyncio.Event):
    user_message = str(data.get("message", "")).strip()
    if not user_message:
        return
    incognito = bool(data.get("incognito")) or (data.get("chat_id") in chat_store._INCOGNITO)
    if not incognito:  # incognito leaves no log line at all, not even "a message happened"
        logger.info(f"💬 User: {user_message}")

    if not llm_service:
        await websocket.send_text(json.dumps({"type": "error", "content": "LLM service not available. Make sure Ollama is running."}))
        return

    # Chat: continue the given one, or start a new one and tell the browser its id
    chat = chat_store.load(data.get("chat_id") or "")
    if chat is None:
        chat = chat_store.new_chat(user_message, incognito=incognito)
        await websocket.send_text(json.dumps({"type": "chat", "chat_id": chat["id"], "title": chat["title"],
                                              "incognito": incognito}))
    if chat.get("incognito"):
        return await run_incognito_turn(websocket, chat, user_message, data, stop_event)
    if "codebase_id" in data:  # the UI sends the chat's selected project (or null for none)
        chat["codebase_id"] = data["codebase_id"]
    previous_skills = chat.get("last_skills", [])
    history = chat_store.llm_history(chat)

    # Attachments stay in play for the next few turns so follow-up questions can still see the file
    new_files = [str(i) for i in (data.get("attachments") or [])]
    chat["active_files"] = list(dict.fromkeys(chat.get("active_files", []) + new_files))[-3:]
    files = attachments.load(chat["active_files"])
    new_file_names = [f["name"] for f in files if f["id"] in new_files]

    out = TurnRecorder(websocket)
    user_entry = {"role": "user", "content": user_message, "type": "text"}
    if new_file_names:
        user_entry["attachments"] = new_file_names

    # "/report", "status", "how is it going", "what happened": a written report, no AI call needed
    if not new_files and REPORT_ASK.search(user_message) and len(user_message.split()) <= 12:
        from services import reports, clip_daily
        if BUTLER_RUN:
            text = reports.live(BUTLER_RUN, clip_daily.settings())
        else:
            text = reports.latest() or "No reports yet. After the next daily-clips run (or any task I do for you) the written report will be here."
        await out.send({"type": "token", "content": text})
        await out.send({"type": "done", "stopped": False})
        out.message.update(done=True, content=text)
        chat["messages"] += [user_entry, out.message]
        chat_store.save(chat)
        return

    # "/wallpapers [n]" or "download 60 wallpapers": 4K wallpapers into your Pictures folder
    wp = re.match(r"^\s*/wallpapers?\s*(\d+)?\s*$", user_message, re.I) or re.search(
        r"(?:download|get|fetch|add)\s+(?:me\s+)?(?:about\s+)?(\d+)\s+(?:4k\s+)?wallpapers?", user_message, re.I)
    if not new_files and wp:
        from services import wallpapers
        n = max(1, min(200, int(wp.group(1) or 60)))
        await out.send({"type": "token", "content": f"Getting {n} 4K wallpapers (gaming, nature, stunning) into your Pictures folder... about a minute.\n\n"})
        r = await asyncio.get_event_loop().run_in_executor(None, wallpapers.fetch, n)
        text = wallpapers.summary(r, n)
        await out.send({"type": "token", "content": text})
        await out.send({"type": "done", "stopped": False})
        out.message.update(done=True, content=f"Getting {n} 4K wallpapers...\n\n{text}")
        chat["messages"] += [user_entry, out.message]
        chat_store.save(chat)
        return

    # "/addmodel <link or words>": download + register a new model without any code
    mm = re.match(r"^\s*/(?:addmodel|add-model|model)\s+(.+)$", user_message, re.I | re.S)
    if not new_files and mm:
        from services import model_manager
        r = await asyncio.to_thread(model_manager.add, mm.group(1))
        if r.get("started"):
            e = r["started"]
            text = (f"⬇️ Downloading **{e['name']}** ({e['kind']}, {e['size'] / 1e9:.1f} GB) into `{e['path']}`.\n\n"
                    "Watch it in Settings → Models. It's added to Chotuu automatically when it finishes."
                    + (f"\n\n⚠️ {e['note']}" if e.get("note") else ""))
        elif r.get("candidates"):
            text = "I found these. Send `/addmodel owner/name` for the one you want:\n\n" + "\n".join(
                f"- `{c['repo']}` ({c['tag'] or 'model'}, {c['downloads']:,} downloads)" for c in r["candidates"])
        else:
            text = f"I couldn't add that: {r.get('error', 'unknown problem')}"
        await out.send({"type": "token", "content": text})
        await out.send({"type": "done", "stopped": False})
        out.message.update(done=True, content=text)
        chat["messages"] += [user_entry, out.message]
        chat_store.save(chat)
        return

    # "/automate <plain words>": create a scheduled automation without any code
    am = re.match(r"^\s*/(?:automate|automation)\s+(.+)$", user_message, re.I | re.S)
    if not new_files and am:
        from services import automations
        try:
            f = await parse_automation_text(am.group(1))
            job = automations.add_prompt_job(f["name"], f["time"], f["prompt"], f["days"])
            days = ", ".join("Mon Tue Wed Thu Fri Sat Sun".split()[d] for d in job["days"]) or "every day"
            text = (f"✅ Automation added: **{job['name']}**\n\n- When: {days} at {job['time']}\n- Task: {job['prompt']}\n\n"
                    "It's in Settings → Automations, where you can change the time, switch it off, run it now or delete it.")
        except Exception as e:
            text = f"I couldn't create that automation: {e}"
        await out.send({"type": "token", "content": text})
        await out.send({"type": "done", "stopped": False})
        out.message.update(done=True, content=text)
        chat["messages"] += [user_entry, out.message]
        chat_store.save(chat)
        return

    # "/promo": ready-to-paste share posts for the newest public Shorts (nothing is posted automatically)
    if not new_files and re.match(r"^\s*/(?:promo|share)\b", user_message, re.I):
        from services import promo
        text = await asyncio.get_event_loop().run_in_executor(None, promo.drafts)
        await out.send({"type": "token", "content": text})
        await out.send({"type": "done", "stopped": False})
        out.message.update(done=True, content=text)
        chat["messages"] += [user_entry, out.message]
        chat_store.save(chat)
        return

    # "/channel": how the YouTube channel is doing (real numbers, monetization progress, what does best)
    if not new_files and re.match(r"^\s*/channel\b|^\s*(?:how(?:'s| is) (?:my|the) channel|channel (?:report|stats|status))", user_message, re.I):
        from services import channel_manager
        if "refresh" in user_message.lower() or not channel_manager.latest().get("ok"):
            await asyncio.get_event_loop().run_in_executor(None, channel_manager.refresh)
        text = channel_manager.render()
        await out.send({"type": "token", "content": text})
        await out.send({"type": "done", "stopped": False})
        out.message.update(done=True, content=text)
        chat["messages"] += [user_entry, out.message]
        chat_store.save(chat)
        return

    # Pictures Chotuu can edit: a new upload wins, then an image picked with the Edit button, then the last picture
    out_dir = get_code_executor().output_dir
    image_files = [f for f in files if f.get("kind") == "image"]
    new_images = [f for f in image_files if f["id"] in new_files]

    def edit_target():
        """(path, original prompt, uploaded?) of the picture an edit applies to, or None"""
        picked = str(data.get("edit_source") or "")
        if picked and Path(picked).name == picked and (out_dir / picked).is_file():
            meta = chat.get("image_meta", {}).get(picked, {})
            return out_dir / picked, meta.get("prompt", ""), bool(meta.get("uploaded"))
        if new_images:
            return attachments.image_path(new_images[-1]["id"]), "", True
        last = chat.get("last_image") or {}
        if last.get("file") and (out_dir / last["file"]).is_file():
            return out_dir / last["file"], last.get("prompt", ""), bool(last.get("uploaded"))
        if image_files and attachments.image_path(image_files[-1]["id"]):
            return attachments.image_path(image_files[-1]["id"]), "", True
        return None

    target = edit_target()

    # Skills: explicit "/skill ..." wins; otherwise the router picks (skipped for very short chat)
    active_skills = []
    imagine = re.match(r"^/imagine\s+(.+)$", user_message, re.DOTALL | re.IGNORECASE)
    edit_cmd = re.match(r"^/edit\s+(.+)$", user_message, re.DOTALL | re.IGNORECASE)
    do_cmd = re.match(r"^/(do|butler|auto|autopilot)\s+(.+)$", user_message, re.DOTALL | re.IGNORECASE)
    continue_butler = chat.get("last_butler") and re.match(
        r"^\s*(continue|carry on|go on|keep going|resume|next|yes|haan|han|ok|okay|chalo|done)\b", user_message, re.I)
    if skills_manager and not imagine and not edit_cmd and not do_cmd:
        active_skills, user_message = skills_manager.parse_slash_command(user_message)

    async def route_skills():
        no_web = {"skills": active_skills, "action": "none", "query": "", "aspect": "square"}
        if imagine:  # "/imagine <prompt>": draw exactly this, no router
            return {**no_web, "action": "image_generate", "query": imagine.group(1).strip()}
        if do_cmd:  # "/do <task>": hand straight to the Butler
            return {**no_web, "action": "butler", "query": do_cmd.group(2).strip()}
        if continue_butler and len(user_message.split()) <= 6:
            return {**no_web, "action": "butler", "query": user_message}
        if edit_cmd or (data.get("edit_source") and target):  # "/edit <change>" or the Edit button
            return {**no_web, "action": "image_edit", "query": (edit_cmd.group(1) if edit_cmd else user_message).strip()}
        if active_skills or not skills_manager:
            return no_web
        if user_message.startswith(FIX_IT_PREFIX):
            return {**no_web, "skills": previous_skills}  # a fix must stay in the same skill
        if len(user_message.split()) < 3 and not previous_skills and not target:
            return no_web  # short chat with nothing to continue: skip the router call
        if not previous_skills and not files and not target and not chat.get("last_butler") \
                and not skills_manager.needs_router(user_message):
            return no_web  # plain chat ("explain…", "how do I…"): nothing to route, save ~1.5 s
        editable = ("a picture the user JUST ATTACHED" if new_images else
                    "the last picture in this chat" if target else "")
        route = await asyncio.to_thread(
            skills_manager.route, user_message, previous_skills, [f["name"] for f in files],
            chat.get("last_image_prompt", ""), brain, editable,
        )
        if new_images and route["action"] == "image_generate":
            route["action"] = "image_edit"  # a picture came with the request: change it, don't start over
        return route

    async def extract_memory():
        if not butler_config or not MEMORY_CUES.search(user_message):
            return {}
        return await asyncio.to_thread(
            brain.generate_json,
            MEMORY_EXTRACTION_PROMPT,
            f"CURRENT MEMORY:\n{butler_config.memory_snapshot()}\n\nNEW MESSAGE:\n{user_message}",
        )

    # Memory: reload from disk, extract changes, apply + persist BEFORE replying
    if butler_config:
        butler_config.load_memory()
    if GPU.drawing:
        await websocket.send_text(json.dumps({"type": "status", "content": "Waiting for the GPU — finishing a picture first..."}))
    choice = str(data.get("brain") or "smart")
    async with GPU.llm():
        if choice != "fast" and smart_brain.available() and not await asyncio.to_thread(smart_brain.healthy):
            await websocket.send_text(json.dumps({"type": "status", "content": "🧠 Waking the smart brain (about 10 s)..."}))
        brain = await get_brain(choice)
        route, ops = await asyncio.gather(route_skills(), extract_memory())
    active_skills = route["skills"]
    ops = guard_memory_ops(ops, user_message)
    memory_changes = butler_config.apply_memory_ops(ops) if (butler_config and ops) else []
    if ops:
        logger.info(f"🧠 Extracted memory ops: {ops}")

    pasted_urls = web_tools.URL_RE.findall(user_message)[:2]
    # A pasted link means "read this page", unless the turn is a Butler task or a picture (those use the link themselves)
    keep = route["action"] in ("butler", "image_generate", "image_edit")
    web_action = "read_urls" if pasted_urls and not keep else route["action"]
    if active_skills or web_action != "none" or files:
        logger.info(f"🎯 Active skills: {active_skills} | web: {web_action} {route['query']!r} | files: {[f['name'] for f in files]}")
        await out.send({"type": "skills", "skills": active_skills})

    if web_action == "butler":
        auto = bool((do_cmd and do_cmd.group(1).lower().startswith("auto")) or butler_agent.AUTO_CUES.search(user_message)
                    or (continue_butler and chat.get("last_butler_auto")))
        await run_butler_turn(out, chat, history, user_entry, user_message, route["query"], stop_event, auto)
        chat["last_butler_auto"] = auto
        chat_store.save(chat)
        return
    chat["last_butler"] = False

    if web_action == "image_edit" and not target:
        web_action = "image_generate"  # nothing to edit: draw it fresh
    if web_action in ("image_generate", "image_edit"):
        # Image turns skip the text reply: Qwen is unloaded to make room for FLUX, and reloading it
        # just to say "here's your picture" would add ~15 s
        prompt = route["query"]
        if web_action == "image_edit":
            source, source_prompt, uploaded = target
            # what earlier edits of THIS version already did: the editor is told to keep those and change only the new thing
            prev_edits = list(chat.get("image_meta", {}).get(source.name, {}).get("edits", []))
            await run_edit_turn(out, prompt, source, source_prompt, uploaded, brain, str(data.get("image_quality") or "standard"),
                                prev_edits)
            new_prompt = f"{source_prompt} | edited: {prompt}" if source_prompt else f"(uploaded photo) edited: {prompt}"
            user_entry["llm_content"] = f"{user_message}\n[Chotuu edited the picture: {prompt}]"
        else:
            await run_image_turn(out, prompt, route.get("aspect", "square"), str(data.get("image_engine") or "chroma"),
                                 brain, str(data.get("image_quality") or "standard"))
            new_prompt, uploaded = prompt, False
            user_entry["llm_content"] = f"{user_message}\n[Chotuu generated an image with prompt: {prompt}]"
        out.message["done"] = True
        chat["messages"] += [user_entry, out.message]
        chat["last_skills"] = []
        made = (out.message.get("generated") or {}).get("files") or []
        if made:
            chat["last_image_prompt"] = new_prompt[-900:]
            chat["last_image"] = {"file": made[0], "prompt": new_prompt[-900:], "uploaded": uploaded,
                                  "edits": (prev_edits + [prompt])[-12:] if web_action == "image_edit" else []}
            chat.setdefault("image_meta", {})[made[0]] = chat["last_image"]
        chat_store.save(chat)
        if butler_config:
            butler_config.add_conversation_entry(user_message, out.message["content"][:500], "image")
        return

    web_context = await run_web_action(out, web_action, route["query"], pasted_urls)

    # Codebase grounding: the chat's selected project is searched for every real question
    code_hits, code_context = [], ""
    codebase = code_index.get(int(chat["codebase_id"])) if chat.get("codebase_id") else None
    if codebase and codebase["status"] == "ready" and len(user_message.split()) >= 3:
        try:
            code_hits = await asyncio.to_thread(code_index.search, codebase["id"], user_message, 8)
            code_context = code_index.format_for_prompt(
                codebase["name"], codebase["root"], code_index.project_map(codebase["id"]), code_hits)
            logger.info(f"📂 {len(code_hits)} code hits from '{codebase['name']}'")
        except Exception as e:
            logger.warning(f"⚠️  Code search failed: {e}")

    system_prompt = butler_config.get_context_for_prompt() if butler_config else ""
    if code_context:
        system_prompt += "\n\n" + code_context
    if active_skills:
        system_prompt += "\n\n" + skills_manager.build_context(active_skills)
    if files:
        system_prompt += "\n\n" + attachments.format_for_prompt(files)
    if web_context:
        system_prompt += "\n\n" + web_context
    if memory_changes:
        system_prompt += (
            "\n\n## Memory just updated (saved permanently to disk)\n"
            + "\n".join(f"- {c}" for c in memory_changes)
            + "\nConfirm these changes briefly in your reply."
        )

    # Web pages and files eat context: give history less room when they're present
    budget = HISTORY_CHAR_BUDGET // 2 if (web_context or files or code_context) else HISTORY_CHAR_BUDGET
    turn_history = trim_history(history, budget)

    full_response, stopped = "", False
    if GPU.drawing:
        await out.send({"type": "status", "content": "Waiting for the GPU — finishing a picture first..."})
    async with GPU.llm():
        brain = await get_brain(choice)  # again: a picture drawn in another tab may have stopped it meanwhile
        out.message["model"] = brain_label(brain)  # shown under the reply
        await out.send({"type": "status", "content": None})
        stream = brain.chat_streaming(system_prompt=system_prompt, history=turn_history, message=user_message)
        try:
            async for token in stream:
                if stop_event.is_set():
                    stopped = True
                    break
                full_response += token
                await out.send({"type": "token", "content": token})
        finally:
            await stream.aclose()  # cancels the Ollama request when stopped early

        if stopped:
            logger.info("⏹️  Generation stopped by user")
        elif FILE_SKILLS & set(active_skills):
            full_response = await auto_build_file(out, system_prompt, turn_history, user_message, full_response,
                                                  active_skills, brain)

    await out.send({"type": "done", "stopped": stopped})
    if code_hits:
        root = Path(codebase["root"])
        await out.send({"type": "context", "codebase": codebase["name"], "count": len(code_hits), "files": [
            {"path": h["path"], "line": h["start_line"], "symbol": h["symbol"],
             "abs": str(root / h["path"]).replace("\\", "/")} for h in code_hits]})

    # Persist the turn. llm_content keeps what the model needs for follow-ups ("more on [2]", "that file")
    notes = []
    if web_context:
        notes.append(f"Chotuu searched the web ({web_action}) for '{route['query']}' to answer this.")
    if new_file_names:
        notes.append(f"Files attached: {', '.join(new_file_names)}.")
    if notes:
        # worded as background, not as a line format: the brain used to copy "[looked up on the web: …]" as its reply
        user_entry["llm_content"] = user_message + "\n\n(Background for you, never repeat it: " + " ".join(notes) + ")"
    out.message.update(done=True, stopped=stopped, content=full_response)
    chat["messages"] += [user_entry, out.message]
    chat["last_skills"] = active_skills
    chat_store.save(chat)

    if butler_config:
        butler_config.add_conversation_entry(user_message, full_response[:500], "chat")
    logger.info("✅ Response complete")


# Chat + attachment REST endpoints
@app.get("/api/chats")
async def get_chats():
    return {"chats": chat_store.list_chats()}


@app.get("/api/chats/{chat_id}")
async def get_chat(chat_id: str):
    chat = chat_store.load(chat_id)
    if chat is None:
        raise HTTPException(status_code=404, detail="Chat not found")
    return chat


@app.delete("/api/chats/{chat_id}")
async def delete_chat(chat_id: str):
    if not chat_store.delete(chat_id):
        raise HTTPException(status_code=404, detail="Chat not found")
    return {"deleted": chat_id}


@app.post("/api/upload")
async def upload_file(body: dict):
    """Body: {"name": "report.pdf", "data": "<base64>"} -> extracted-text handle for the next message"""
    try:
        return await asyncio.to_thread(attachments.save_upload, str(body.get("name", "")), str(body.get("data", "")))
    except attachments.UnsupportedFile as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=400, detail=f"Couldn't read this file: {str(e)[:150]}")

# REST endpoints
@app.get("/api/status")
async def get_status():
    """Get system status"""
    return {
        "version": "0.1.0",
        "phase": "3-images + 2.5-code-search",
        "services_running": {
            "llm": llm_service is not None,
            "skills": skills_manager is not None
        }
    }


# Codebases (semantic code search). Adding/indexing reads local folders, so it's PC-only.
@app.get("/api/codebases")
async def get_codebases():
    return {"codebases": code_index.list_codebases()}


@app.post("/api/codebases")
async def add_codebase(body: dict, request: Request):
    require_local(request)
    try:
        return await asyncio.to_thread(code_index.add_codebase, str(body.get("path", "")), str(body.get("name", "")))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/codebases/{codebase_id}/reindex")
async def reindex_codebase(codebase_id: int, request: Request):
    require_local(request)
    if not code_index.get(codebase_id):
        raise HTTPException(status_code=404, detail="Codebase not found")
    code_index.start_indexing(codebase_id)
    return code_index.get(codebase_id)


@app.delete("/api/codebases/{codebase_id}")
async def remove_codebase(codebase_id: int, request: Request):
    require_local(request)
    await asyncio.to_thread(code_index.delete_codebase, codebase_id)
    return {"deleted": codebase_id}

@app.post("/api/tts")
async def text_to_speech(body: dict):
    """Read one chunk of a reply aloud. Body: {"text": "...", "voice": "jarvis"} -> audio/wav"""
    voice = str(body.get("voice") or "jarvis")
    if GPU.drawing and voice != "jarvis":  # Kokoro uses the GPU; JARVIS (Piper) runs on the CPU
        raise HTTPException(status_code=503, detail="GPU busy drawing")
    try:
        wav = await asyncio.to_thread(tts.speak, str(body.get("text", "")), voice,
                                      float(body.get("speed") or 1.0))
    except tts.TTSError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return Response(content=wav, media_type="audio/wav")


@app.get("/api/skills")
async def list_skills():
    """All loaded skills (for the UI's / command picker)"""
    if not skills_manager:
        raise HTTPException(status_code=503, detail="Skills manager unavailable")
    return {"skills": skills_manager.list_skills()}

CHROME_PATHS = [
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
]


THIS_PC = {"127.0.0.1", "::1", "localhost"}  # 127.0.0.2 = HTTPS gateway (phone), deliberately excluded


def require_local(request: Request):
    """Actions on this PC must come from this PC. Requests usually arrive via the app's dev-server proxy,
    so every hop in X-Forwarded-For must be this PC too (the proxy appends the real client address)."""
    if request.client is None or request.client.host not in THIS_PC:
        raise HTTPException(status_code=403, detail="Only allowed from this PC")
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        hops = [h.strip().removeprefix("::ffff:") for h in forwarded.split(",")]
        if not all(h in THIS_PC for h in hops):
            raise HTTPException(status_code=403, detail="Only allowed from this PC")


@app.get("/api/ca-cert")
async def ca_cert():
    """Chotuu's local certificate authority — install on a phone so https://chotuu.local is trusted"""
    if not tls_gateway.CA_CERT.is_file():
        raise HTTPException(status_code=404, detail="Certificate not created yet")
    return FileResponse(tls_gateway.CA_CERT, media_type="application/x-x509-ca-cert", filename="chotuu-ca.crt")


@app.get("/api/news")
async def ai_news_feed():
    """Welcome-screen AI news (cached; refreshes itself in the background every few hours)"""
    from services import ai_news
    return await asyncio.to_thread(ai_news.get)


# ---- Butler from any device (the phone after a ping): what's waiting, answer it, progress, stop
@app.get("/api/butler/pending")
async def butler_pending():
    return {"pending": sorted(BUTLER_ASKS.values(), key=lambda a: a["since"])}


@app.post("/api/butler/reply")
async def butler_reply(body: dict):
    fut = BUTLER_PENDING.get(str(body.get("id", "")))
    if not fut or fut.done():
        raise HTTPException(status_code=404, detail="That request was already answered or has expired")
    fut.set_result({"ok": body.get("ok"), "answer": str(body.get("answer") or "")[:4000]})
    return {"ok": True}


@app.get("/api/butler/status")
async def butler_status():
    if not BUTLER_RUN:
        return {"running": False}
    return {"running": True, **{k: v for k, v in BUTLER_RUN.items() if k != "stop"},
            "minutes": round((time.time() - BUTLER_RUN["started"]) / 60)}


@app.post("/api/butler/stop")
async def butler_stop():
    if BUTLER_RUN.get("stop"):
        BUTLER_RUN["stop"].set()
    return {"ok": True}


@app.post("/api/butler/test-ping")
async def butler_test_ping(request: Request):
    from services import notify
    s = notify.settings()
    ok = await asyncio.to_thread(notify.ping, "Chotuu test", "If you see this, phone pings work.", False)
    return {"sent": ok, "topic": s["topic"], "server": s["server"]}


@app.post("/api/open-in-chrome")
async def open_in_chrome(body: dict, request: Request):
    """Open an http(s) URL in the user's real Chrome window (falls back to the default browser)"""
    require_local(request)
    url = str(body.get("url", ""))
    if urlparse(url).scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="Only http(s) URLs")
    chrome = next((p for p in CHROME_PATHS if p.is_file()), None)
    if chrome:
        subprocess.Popen([str(chrome), url])  # argument list, no shell: URL can't inject commands
    else:
        webbrowser.open(url)
    return {"opened": url, "browser": "chrome" if chrome else "default"}


@app.post("/api/images/save")
async def save_image(body: dict, request: Request):
    """Download a web image into the generated-files folder so it can be kept"""
    require_local(request)
    try:
        name = await asyncio.to_thread(web_tools.save_image, str(body.get("url", "")), get_code_executor().output_dir)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Couldn't save image: {str(e)[:200]}")
    return {"file": name, "download": download_urls([name])[0]}


@app.post("/api/images/upscale")
async def upscale_image(body: dict):
    """Body: {"file": "<generated file name>", "factor": 2|4} -> a sharper, bigger copy (Real-ESRGAN)"""
    name = str(body.get("file", ""))
    source = get_code_executor().output_dir / name
    if Path(name).name != name or not source.is_file():
        raise HTTPException(status_code=404, detail="Image not found")
    async with GPU.image():
        async with _brain_switch:
            await asyncio.to_thread(smart_brain.stop)
        try:
            result = await asyncio.to_thread(image_gen.upscale, source, get_code_executor().output_dir,
                                             4 if int(body.get("factor") or 2) >= 4 else 2)
        except image_gen.ImageGenError as e:
            raise HTTPException(status_code=400, detail=str(e))
    return {**result, "file": result["files"][0], "download": download_urls(result["files"])[0]}


@app.get("/api/uploads/{name}")
async def uploaded_image(name: str):
    """Preview of an uploaded picture (ids only, no paths)"""
    path = attachments.image_path(name.removesuffix(".png"))
    if not path:
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type="image/png")


@app.post("/api/execute/code")
async def execute_code(code_request: dict, request: Request):
    """Run a Python code block; body: {"code": "...", "skills": ["docx", ...]}"""
    require_local(request)

    code = code_request.get("code", "")
    if not code.strip():
        raise HTTPException(status_code=400, detail="No code provided")

    extra_paths = skills_manager.script_paths(code_request.get("skills") or []) if skills_manager else []
    result = await asyncio.to_thread(get_code_executor().execute_code, code, extra_paths)
    return {
        **result,
        "downloads": download_urls(result["files"]),
    }

@app.get("/api/files/download/{filename}")
async def download_file(filename: str):
    """Download a generated file (bare filenames only — no path traversal)"""
    if Path(filename).name != filename or filename in ("", ".", ".."):
        raise HTTPException(status_code=400, detail="Invalid filename")
    file_path = get_code_executor().output_dir / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(file_path, filename=filename)

# ---- The app itself: the optimised build (frontend/build) served from here, so Chotuu is ONE program on ONE
# port (3000) with no separate dev server. Hashed files (static/...) are cached by the browser forever; index.html never.
BUILD_DIR = (Path(__file__).parent.parent / "frontend" / "build").resolve()


@app.get("/{path:path}", include_in_schema=False)
async def serve_app(path: str):
    if path.startswith(("api/", "ws/")):
        raise HTTPException(status_code=404, detail="Not found")
    index = BUILD_DIR / "index.html"
    if not index.is_file():
        return JSONResponse({"detail": "The app isn't built yet. Run:  cd F:\\local_ai_system\\frontend && npm run build"},
                            status_code=503)
    target = (BUILD_DIR / path).resolve() if path else index
    if path and BUILD_DIR in target.parents and target.is_file():
        immutable = path.startswith("static/")
        return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable" if immutable
                                             else "no-cache"})
    return FileResponse(index, headers={"Cache-Control": "no-cache"})  # app routes all load the single page


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=3000, reload=False)