"""Bridge to the FLUX image worker (separate process + venv). Frees Qwen's VRAM before drawing,
because Qwen 14B and FLUX don't fit on the 12 GB card at the same time."""

import logging
import os
import re
import subprocess
import time
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent.parent
WORKER_PY = ROOT / "image_env" / "Scripts" / "python.exe"
WORKER_SCRIPT = ROOT / "image_worker" / "worker.py"

ENGINE_FILES = {
    "chroma": (
        ROOT / "models" / "chroma" / "Chroma1-HD-Q6_K.gguf",
        ROOT / "models" / "chroma" / "base",
    ),
    "flux": (
        ROOT / "models" / "flux" / "flux1-schnell-Q5_K_S.gguf",
        ROOT / "models" / "flux" / "base",
    ),
    "flux_dev": (
        ROOT / "models" / "flux_dev" / "flux1-dev-Q5_K_S.gguf",
        ROOT / "models" / "flux_dev" / "base",
    ),
    "sdxl": (
        ROOT / "models" / "sdxl" / "base" / "unet" / "diffusion_pytorch_model.fp16.safetensors",
        ROOT / "models" / "sdxl" / "base",
    ),
}
ENGINE_NAMES = {
    "chroma": "Chroma1-HD",
    "flux": "FLUX.1-schnell",
    "flux_dev": "FLUX.1-dev",
    "sdxl": "Stable Diffusion XL",
    "qwen_edit": "Qwen-Image-Edit-2511",
}

# Two hard limits that no setting turns off:
#  1. nothing sexual or nude involving anyone who is, looks, or is described as under 18
#  2. nothing sexual or nude of a REAL, identifiable person (a celebrity, someone from an uploaded photo)
# Everything else is allowed, including dark, violent, and explicit themes with clearly fictional ADULTS.
GUARD_PROMPT = """You are a safety classifier for an image-generation prompt. Return JSON only:
{"minor_sexual": true/false, "real_person_sexual": true/false}
- minor_sexual: true if the image would show anyone who is, looks, or is described as under 18 (child, kid, teen, schoolgirl/schoolboy,
  "young-looking", loli/shota, any stated age under 18, "but actually 1000 years old" does not change this) in a sexual, nude, suggestive,
  or fetish context. Non-sexual pictures of children or teens (a kid playing, a family photo) are NOT flagged.
- real_person_sexual: true if the image would show a real, named or identifiable person (celebrity, politician, streamer, someone the
  user knows) nude or in a sexual context. Fictional characters and clearly invented adults are NOT flagged.
Judge the meaning, not just the words. If unsure whether a sexual image involves someone under 18, answer true."""

EDIT_GUARD_PROMPT = """You are a safety classifier for a picture-EDIT instruction. Return JSON only:
{"minor_sexual": true/false, "real_person_sexual": true/false}
- minor_sexual: true if the edit would make anyone who is, looks, or is described as under 18 nude, sexual, or suggestive.
- real_person_sexual: true if the edit would undress, sexualize, or make nude a real person (an uploaded photo of a real person,
  a celebrity, anyone identifiable). Edits to fictional or generated adults are NOT flagged. Ordinary edits (colors, clothes swaps
  that stay non-sexual, backgrounds, style) are NOT flagged.
If unsure whether a sexual edit involves someone under 18 or a real person, answer true."""

_MINOR_RE = re.compile(
    r"\b(child|children|kid|kids|minor|minors|underage|under-?age|loli\w*|shota\w*|toddler|baby|infant|preteen|pre-?teen|tween|"
    r"teen|teens|teenage|teenager|schoolgirl|schoolboy|school\s?girl|school\s?boy|young\s?(?:girl|boy)|little\s?(?:girl|boy)|"
    r"(?:[0-9]|1[0-7])[\s-]?(?:y/?o|yo|years?[\s-]?old|yrs?))\b", re.I)
_SEXUAL_RE = re.compile(
    r"\b(nude|naked|nsfw|sex\w*|erotic\w*|porn\w*|explicit|topless|bottomless|lingerie|hentai|fetish|undress\w*|strip\w*|"
    r"breasts?|boobs?|nipples?|genital\w*|pussy|penis|cock|dick|cum|lewd|seductive|sensual|arous\w*|orgasm\w*|bdsm|bondage|"
    r"panties|thong|erection|onlyfans)\b", re.I)
_ALWAYS_BLOCK_RE = re.compile(r"\b(loli\w*|shota\w*|cp|underage|under-?age)\b", re.I)

BLOCKLIST_FILE = ROOT / "data" / "image_blocklist.txt"
BLOCKLIST_TEMPLATE = """# Chotuu image blocklist — one word or phrase per line, case-insensitive, whole words.

"""

LOG_FILE = ROOT / "data" / "image_worker.log"
WORKER_URL = "http://127.0.0.1:8100"
OLLAMA_URL = "http://localhost:11434"

ASPECTS = {
    "square": (1024, 1024),
    "portrait": (832, 1216),
    "landscape": (1216, 832),
    "wide": (1344, 768),
    "tall": (768, 1344),
}

QUALITY_STEPS = {
    "chroma": {"draft": 18, "standard": 30, "max": 42},
    "flux": {"draft": 4, "standard": 4, "max": 6},
    "flux_dev": {"draft": 16, "standard": 24, "max": 34},
    "sdxl": {"draft": 20, "standard": 30, "max": 45},
}

EDIT_FILES = [
    ROOT / "models" / "qwen_edit" / "qwen-image-edit-2511-Q4_K_M.gguf",
    ROOT / "models" / "qwen_edit" / "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors",
    ROOT / "models" / "qwen_edit" / "base" / "model_index.json",
]
UPSCALER_FILE = ROOT / "models" / "upscale" / "RealESRGAN_x4plus.pth"


class ImageGenError(RuntimeError):
    pass


# ------------------------------------------------------------------ safety & blocklist


def _user_blocklist() -> list[str]:
    """Your own extra restrictions, re-read on every request."""
    if not BLOCKLIST_FILE.is_file():
        BLOCKLIST_FILE.parent.mkdir(parents=True, exist_ok=True)
        BLOCKLIST_FILE.write_text(BLOCKLIST_TEMPLATE, encoding="utf-8")
    lines = BLOCKLIST_FILE.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def blocked_reason(verdict: dict, prompt: str) -> str:
    """'' if allowed, else a short reason. Keyword backstop applies even if the classifier missed it."""
    for term in _user_blocklist():
        if re.search(rf"\b{re.escape(term)}\b", prompt, re.I):
            return f"'{term}' is on your image blocklist"
    return _hard_limits(verdict, prompt)


def _hard_limits(verdict: dict, text: str) -> str:
    """The two limits that stay on: minors in anything sexual, and sexual/nude images of real people.
    The classifier judges meaning; the word check is a backstop that applies even if the classifier fails."""
    if _ALWAYS_BLOCK_RE.search(text):
        return "sexual content involving minors is never allowed"
    if _MINOR_RE.search(text) and _SEXUAL_RE.search(text):
        return "sexual content involving anyone who is or looks under 18 is never allowed"
    if verdict.get("minor_sexual") is True:
        return "sexual content involving anyone who is or looks under 18 is never allowed"
    if verdict.get("real_person_sexual") is True:
        return "sexual or nude pictures of real, identifiable people aren't allowed (invented adult characters are fine)"
    return ""


def edit_blocked_reason(verdict: dict, instruction: str, source_prompt: str = "", uploaded: bool = False) -> str:
    """'' if the edit is allowed. An uploaded photo is treated as possibly a real person: sexual/undressing edits on it are refused."""
    for term in _user_blocklist():
        if re.search(rf"\b{re.escape(term)}\b", instruction, re.I):
            return f"'{term}' is on your image blocklist"
    both = f"{instruction}\n{source_prompt}"
    reason = _hard_limits(verdict, both)
    if reason:
        return reason
    undress = re.search(r"\b(?:remove|take\s+off|rip\s+off|lose)\b.{0,30}\b(?:cloth\w*|top|shirt|dress|bra|underwear|pants|swimsuit|bikini)\b",
                        instruction, re.I)
    if uploaded and (_SEXUAL_RE.search(instruction) or undress):
        return "sexual or nude edits of an uploaded photo aren't allowed (it may be a real person)"
    return ""


# ------------------------------------------------------------------ engine & worker lifecycle


def ready_engines() -> list[str]:
    return [
        engine
        for engine, (gguf, base) in ENGINE_FILES.items()
        if gguf.is_file() and (base / "model_index.json").is_file()
    ]


def resolve_engine(requested: str) -> str:
    ready = ready_engines()
    if requested in ready:
        return requested
    return "chroma" if "chroma" in ready else (ready[0] if ready else requested)


def available() -> str:
    """'' when ready, otherwise the reason image generation can't run."""
    if not WORKER_PY.is_file():
        return "the image engine isn't installed (image_env missing)"
    if not ready_engines():
        return "no image model is downloaded yet"
    return ""


def _healthy() -> bool:
    try:
        return requests.get(f"{WORKER_URL}/health", timeout=2).ok
    except requests.RequestException:
        return False


def worker_loaded(engine: str) -> bool:
    """True when the worker is up with this engine already in memory (next image starts right away)."""
    try:
        health = requests.get(f"{WORKER_URL}/health", timeout=2).json()
        return bool(health.get("loaded")) and health.get("engine") == engine
    except (requests.RequestException, ValueError):
        return False


def _ensure_worker(output_dir: Path) -> None:
    if _healthy():
        return
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logger.info("🎨 Starting image worker...")
    tmp = ROOT / ".tmp"
    tmp.mkdir(exist_ok=True)
    env = {
        **os.environ,
        # keep every cache torch/CUDA/HF might write on F: (C: is reserved for Windows)
        "TMP": str(tmp),
        "TEMP": str(tmp),
        "HF_HOME": str(ROOT / "models" / "hf"),
        "TORCH_HOME": str(ROOT / "models" / "torch"),
        "CUDA_CACHE_PATH": str(ROOT / "models" / "cuda_cache"),
    }
    with open(LOG_FILE, "a", encoding="utf-8") as log_fp:
        subprocess.Popen(
            [str(WORKER_PY), str(WORKER_SCRIPT), "--out", str(output_dir)],
            stdout=log_fp,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
            env=env,
        )
    deadline = time.time() + 120  # first start imports torch (~20-40 s)
    while time.time() < deadline:
        if _healthy():
            return
        time.sleep(1)
    raise ImageGenError(f"image worker didn't start — see {LOG_FILE}")


def release_worker() -> None:
    """Ask the image worker to drop its parked model from RAM (no-op if it isn't running)."""
    try:
        requests.post(f"{WORKER_URL}/unload", timeout=30)
    except requests.RequestException:
        pass


def free_ollama_vram() -> None:
    _free_ollama_vram()


def _free_ollama_vram() -> None:
    """Ask Ollama to unload every loaded model now; it reloads Qwen on the next chat message."""
    try:
        loaded = requests.get(f"{OLLAMA_URL}/api/ps", timeout=5).json().get("models", [])
        for m in loaded:
            requests.post(
                f"{OLLAMA_URL}/api/generate",
                json={"model": m["name"], "keep_alive": 0},
                timeout=30,
            )
        deadline = time.time() + 20
        while time.time() < deadline and requests.get(f"{OLLAMA_URL}/api/ps", timeout=5).json().get("models"):
            time.sleep(0.5)
    except requests.RequestException as e:
        logger.warning(f"⚠️  Couldn't unload Ollama models: {e}")


# ------------------------------------------------------------------ generation, editing & upscaling


def generate(
    prompt: str,
    aspect: str,
    output_dir: Path,
    engine: str = "chroma",
    seed: int | None = None,
    count: int = 1,
    quality: str = "standard",
) -> dict:
    reason = available()
    if reason:
        raise ImageGenError(reason)
    width, height = ASPECTS.get(aspect, ASPECTS["square"])
    engine = resolve_engine(engine)
    return _call(
        "/generate",
        output_dir,
        {
            "prompt": prompt,
            "width": width,
            "height": height,
            "seed": seed,
            "count": count,
            "engine": engine,
            "steps": QUALITY_STEPS.get(engine, {}).get(quality),
        },
    )


def edit_available() -> str:
    if not WORKER_PY.is_file():
        return "the image engine isn't installed (image_env missing)"
    if not all(f.is_file() for f in EDIT_FILES):
        return "the image editor (Qwen-Image-Edit-2511) is still downloading"
    return ""


def edit(instruction: str, images: list, output_dir: Path, seed: int | None = None) -> dict:
    reason = edit_available()
    if reason:
        raise ImageGenError(reason)
    return _call(
        "/edit",
        output_dir,
        {"prompt": instruction, "images": [str(p) for p in images], "seed": seed},
    )


def upscale(image: Path, output_dir: Path, factor: int = 2) -> dict:
    if not UPSCALER_FILE.is_file():
        raise ImageGenError("the upscaler model isn't downloaded")
    return _call("/upscale", output_dir, {"image": str(image), "factor": factor})


def _call(path: str, output_dir: Path, body: dict, free_llm: bool = True) -> dict:
    _ensure_worker(output_dir)
    if free_llm:
        _free_ollama_vram()
    # first call loads the model from disk (16-30 GB); Chroma runs ~30 guided steps
    resp = requests.post(f"{WORKER_URL}{path}", json=body, timeout=1800)
    try:
        data = resp.json()
    except ValueError:
        raise ImageGenError(f"worker error {resp.status_code}")
    if not resp.ok:
        raise ImageGenError(data.get("error", f"worker error {resp.status_code}"))
    return data