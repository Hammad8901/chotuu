"""Model manager: add a model to Chotuu from plain words or a Hugging Face link, no coding.

  "add https://huggingface.co/stabilityai/stable-diffusion-3.5-medium"   -> image model
  "add the best Qwen coder GGUF model"                                    -> searches, shows candidates to pick

It looks at the repo's files, decides what kind of model it is, downloads only the files that are needed (fp16 weights,
one GGUF quantization that fits the 12 GB card) into the right folder under F:\\local_ai_system\\models, and records it in
data/models_registry.json. Image models are then loaded by the image worker with no per-model code.
Gated models (license to accept) need an HF_TOKEN environment variable; Chotuu never stores a token.
"""
import json
import logging
import os
import re
import shutil
import threading
import time
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent.parent
MODELS = ROOT / "models"
REGISTRY = ROOT / "data" / "models_registry.json"
HF = "https://huggingface.co"
MAX_LLM_GB = 9.5          # biggest GGUF file we pick for a 12 GB card (bigger ones are streamed from RAM and crawl)
KEEP_FREE_GB = 25         # always leave this much free on F:
PROGRESS: dict = {}       # model id -> {"done": bytes, "total": bytes, "file": name}
_lock = threading.Lock()
CANCEL = set()   # model ids removed while downloading: their download stops and cleans up

SKIP_EXT = {".bin", ".ckpt", ".onnx", ".msgpack", ".h5", ".pb", ".tflite", ".md", ".png", ".jpg", ".jpeg", ".gif",
            ".mp4", ".webp", ".pt", ".pth", ".txt~"}
SKIP_DIRS = ("onnx/", "openvino/", "flax/", "coreml/", "tflite/", "images/", "assets/", "examples/")
QUANT_ORDER = ["Q4_K_M", "Q4_K_S", "Q5_K_M", "Q5_K_S", "IQ4_XS", "Q4_0", "Q4_1", "Q6_K", "Q3_K_L", "Q3_K_M", "Q5_0", "Q8_0"]


def _headers() -> dict:
    h = {"User-Agent": "Chotuu-models/1.0"}
    if os.environ.get("HF_TOKEN"):
        h["Authorization"] = f"Bearer {os.environ['HF_TOKEN']}"
    return h


# ---------------------------------------------------------------- registry
def registry() -> list:
    try:
        return json.loads(REGISTRY.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save(reg: list):
    with _lock:
        tmp = REGISTRY.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(REGISTRY)


def _update(model_id: str, **kw):
    reg = registry()
    for m in reg:
        if m["id"] == model_id:
            m.update(kw)
    _save(reg)


def listing() -> list:
    out = []
    for m in registry():
        m = dict(m)
        p = PROGRESS.get(m["id"])
        if p and m.get("status") == "downloading":
            m["progress"] = p
        out.append(m)
    return out


# ---------------------------------------------------------------- finding the model
def find_repo(text: str):
    m = re.search(r"huggingface\.co/([\w.\-]+/[\w.\-]+)", text)
    if m:
        return m.group(1)
    m = re.search(r"(?<![\w/])([A-Za-z0-9][\w.\-]{1,40}/[A-Za-z0-9][\w.\-]{1,80})(?![\w/])", text)
    return m.group(1) if m and "." not in m.group(1).split("/")[0] else None


def search(query: str, limit: int = 5) -> list:
    q = re.sub(r"(?i)\b(add|download|get|install|the|a|an|model|models|please|to chotuu|for chotuu)\b", " ", query)
    q = " ".join(q.split())
    words = q.split()
    while words:  # HF search wants exact word matches: drop the last word until something is found
        r = requests.get(f"{HF}/api/models", params={"search": " ".join(words), "sort": "downloads", "direction": -1,
                                                      "limit": limit}, headers=_headers(), timeout=20)
        r.raise_for_status()
        if r.json():
            return [{"repo": x["id"], "downloads": x.get("downloads", 0), "likes": x.get("likes", 0),
                     "tag": x.get("pipeline_tag", "")} for x in r.json()]
        words = words[:-1]
    return []


def inspect(repo: str) -> dict:
    r = requests.get(f"{HF}/api/models/{repo}", params={"blobs": "true"}, headers=_headers(), timeout=30)
    if r.status_code in (401, 403):
        raise PermissionError("this model is gated: accept its license on huggingface.co and start Chotuu with an HF_TOKEN set")
    if r.status_code == 404:
        raise FileNotFoundError(f"{repo} wasn't found on Hugging Face")
    r.raise_for_status()
    return r.json()


def _slug(repo: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", repo.lower()).strip("-")[:60]


def _ext(name: str) -> str:
    return os.path.splitext(name)[1].lower()


# ---------------------------------------------------------------- deciding what to download
def plan(repo: str, info: dict) -> dict:
    files = [(s["rfilename"], s.get("size") or (s.get("lfs") or {}).get("size") or 0) for s in info.get("siblings", [])]
    names = {n for n, _ in files}
    tag = info.get("pipeline_tag", "") or ""
    tags = " ".join(info.get("tags", [])).lower()
    lic = (info.get("cardData") or {}).get("license", "")
    base = {"repo": repo, "id": _slug(repo), "name": repo.split("/")[-1], "license": lic}

    # 1) a diffusers image model (has model_index.json)
    if "model_index.json" in names:
        r = requests.get(f"{HF}/{repo}/resolve/main/model_index.json", headers=_headers(), timeout=30)
        idx = r.json() if r.ok else {}
        cls = idx.get("_class_name", "")
        comps = {k for k, v in idx.items() if isinstance(v, list)}  # only the folders the pipeline actually uses
        keep = [(n, s) for n, s in files
                if _ext(n) not in SKIP_EXT and not n.startswith(SKIP_DIRS) and not n.startswith(".")
                and not re.search(r"onnx|openvino|\.ot$|_data$", n)
                and (("/" in n and n.split("/")[0] in comps) or ("/" not in n and _ext(n) in (".json", ".txt", ".model")))]
        has_fp16 = any(n.endswith(".fp16.safetensors") for n, _ in keep)
        if has_fp16:
            keep = [(n, s) for n, s in keep if not n.endswith(".safetensors") or ".fp16." in n]
        else:
            keep = [(n, s) for n, s in keep if ".fp16." not in n and ".non_ema." not in n and ".ema." not in n]
        # sharded weights without fp16: fine (index json + shards are all kept)
        return {**base, "kind": "image", "format": "diffusers", "files": keep, "total": sum(s for _, s in keep),
                "dir": MODELS / "image" / base["id"], "gen": _gen_defaults(cls, repo, has_fp16)}

    # 2) GGUF files: a language model (image GGUFs need a base folder and are not supported by this one-step flow)
    ggufs = [(n, s) for n, s in files if n.lower().endswith(".gguf") and "mmproj" not in n.lower()]
    if ggufs:
        if tag == "text-to-image" or re.search(r"flux|stable-diffusion|diffusers|image", tags + repo.lower()) and tag != "text-generation":
            return {**base, "kind": "unsupported",
                    "why": "that's a quantized image model (GGUF); it needs a matching base model, so use the original diffusers repo instead"}
        by_quant = {}
        for n, s in ggufs:
            m = re.search(r"(IQ\d_\w+|Q\d(?:_[A-Z0-9]+)+|F16|BF16)", n, re.I)
            q = (m.group(1).upper() if m else "?")
            by_quant.setdefault(q, []).append((n, s))
        size = lambda q: sum(s for _, s in by_quant[q])
        fits = [q for q in by_quant if size(q) <= MAX_LLM_GB * 1e9]
        pick = next((q for q in QUANT_ORDER if q in fits), None) or (max(fits, key=size) if fits else None)
        if not pick:
            return {**base, "kind": "unsupported",
                    "why": f"every version is bigger than {MAX_LLM_GB} GB, too big to run well on a 12 GB card"}
        chosen = sorted(by_quant[pick])
        return {**base, "kind": "llm", "format": "gguf", "quant": pick, "files": chosen, "total": size(pick),
                "dir": MODELS / "llm", "gen": {}}

    # 3) one big checkpoint file (the usual Stable Diffusion / SDXL community format)
    root = [(n, s) for n, s in files if "/" not in n and n.endswith(".safetensors") and s > 1.5e9]
    if root and (tag == "text-to-image" or "stable-diffusion" in tags):
        pref = [x for x in root if re.search(r"fp16|pruned|emaonly", x[0], re.I)] or root
        n, s = min(pref, key=lambda x: x[1])
        sdxl = bool(re.search(r"xl|pony|illustrious|noob|animagine", (repo + tags).lower()))
        cls = "StableDiffusionXLPipeline" if sdxl else "StableDiffusionPipeline"
        return {**base, "kind": "image", "format": "checkpoint", "files": [(n, s)], "total": s,
                "dir": MODELS / "image" / base["id"], "gen": _gen_defaults(cls, repo, False) | {"checkpoint": n}}

    return {**base, "kind": "unsupported", "why": "I couldn't tell what kind of model this is (no diffusers files, GGUF or checkpoint)"}


def _gen_defaults(cls: str, repo: str, fp16: bool) -> dict:
    c, r = cls.lower(), repo.lower()
    neg = "low quality, worst quality, blurry, deformed, bad anatomy, extra limbs, watermark, text, signature"
    if "flux" in c:
        sch = "schnell" in r
        return {"pipeline": cls, "steps": 4 if sch else 24, "guidance": 0.0 if sch else 3.5, "max_seq": 256 if sch else 512,
                "negative": None, "dtype": "bfloat16"}
    if "stablediffusion3" in c:
        return {"pipeline": cls, "steps": 28, "guidance": 4.5, "max_seq": 256, "negative": neg, "dtype": "float16"}
    if "xl" in c:
        return {"pipeline": cls, "steps": 30, "guidance": 6.5, "max_seq": None, "negative": neg, "dtype": "float16",
                "variant": "fp16" if fp16 else None}
    return {"pipeline": cls or "AutoPipelineForText2Image", "steps": 30, "guidance": 6.0, "max_seq": None, "negative": neg,
            "dtype": "float16", "variant": "fp16" if fp16 else None}


# ---------------------------------------------------------------- downloading
def _download_file(repo: str, name: str, dest: Path, size: int, model_id: str):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and (not size or dest.stat().st_size == size):
        PROGRESS[model_id]["done"] += dest.stat().st_size
        return
    part = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(6):
        have = part.stat().st_size if part.exists() else 0
        h = _headers() | ({"Range": f"bytes={have}-"} if have else {})
        try:
            with requests.get(f"{HF}/{repo}/resolve/main/{name}", headers=h, stream=True, timeout=60, allow_redirects=True) as r:
                if r.status_code in (401, 403):
                    raise PermissionError("gated: accept the license on huggingface.co and set HF_TOKEN")
                if r.status_code == 416:
                    break
                r.raise_for_status()
                mode = "ab" if have and r.status_code == 206 else "wb"
                if mode == "wb":
                    have = 0
                    PROGRESS[model_id]["done"] -= PROGRESS[model_id].get("_cur", 0)
                with open(part, mode) as f:
                    for chunk in r.iter_content(1 << 20):
                        if model_id in CANCEL:
                            raise InterruptedError('cancelled')
                        f.write(chunk)
                        PROGRESS[model_id]["done"] += len(chunk)
                        PROGRESS[model_id]["_cur"] = PROGRESS[model_id].get("_cur", 0) + len(chunk)
            break
        except (PermissionError, InterruptedError):
            raise
        except Exception as e:
            logger.warning(f"download of {name} interrupted ({str(e)[:80]}), retry {attempt + 1}")
            time.sleep(3 * (attempt + 1))
    PROGRESS[model_id]["_cur"] = 0
    if size and part.stat().st_size != size:
        raise IOError(f"{name} came down incomplete ({part.stat().st_size} of {size} bytes)")
    part.replace(dest)


def _run_download(p: dict):
    mid = p["id"]
    try:
        for n, s in p["files"]:
            PROGRESS[mid]["file"] = n
            _download_file(p["repo"], n, p["dir"] / n, s, mid)
        main = p["dir"] / p["files"][0][0] if p["kind"] == "llm" else p["dir"]
        _update(mid, status="ready", path=str(main), error="")
        logger.info(f"✅ Model ready: {p['repo']} -> {main}")
    except InterruptedError:
        logger.info(f"Download of {p['repo']} cancelled")
    except Exception as e:
        logger.error(f"❌ Model download failed: {p['repo']}: {e}")
        _update(mid, status="error", error=str(e)[:300])
    finally:
        PROGRESS.pop(mid, None)
        CANCEL.discard(mid)


def add(text: str) -> dict:
    """Plain words or a link -> {"started": entry} | {"candidates": [...]} | {"error": "..."}"""
    repo = find_repo(text)
    if not repo:
        try:
            cands = search(text)
        except Exception as e:
            return {"error": f"couldn't search Hugging Face: {str(e)[:100]}"}
        return {"candidates": cands} if cands else {"error": "nothing matching that was found; paste a Hugging Face link"}
    try:
        info = inspect(repo)
    except Exception as e:
        return {"error": str(e)}
    if info.get("gated") and not os.environ.get("HF_TOKEN"):
        return {"error": f"{repo} is gated: open https://huggingface.co/{repo}, accept its license, then start Chotuu with an "
                         "HF_TOKEN environment variable set (Chotuu never stores the token). Or pick an open alternative."}
    p = plan(repo, info)
    if p["kind"] == "unsupported":
        return {"error": p["why"]}
    if any(m["id"] == p["id"] and m.get("status") in ("ready", "downloading") for m in registry()):
        return {"error": f"{p['name']} is already added"}
    MODELS.mkdir(exist_ok=True)
    free_gb = shutil.disk_usage(MODELS).free / 1e9
    need_gb = p["total"] / 1e9
    if need_gb + KEEP_FREE_GB > free_gb:
        return {"error": f"not enough room on F: ({need_gb:.1f} GB needed, {free_gb:.0f} GB free, {KEEP_FREE_GB} GB kept spare)"}
    note = ""
    if p["kind"] == "image" and need_gb > 14:
        note = f"large ({need_gb:.0f} GB): it will run, but slowly, with parts moved between RAM and the GPU"
    entry = {"id": p["id"], "name": p["name"], "kind": p["kind"], "format": p.get("format"), "repo": repo,
             "path": str(p["dir"]), "filenames": [str(p["dir"] / n) for n, _ in p["files"]], "size": p["total"], "files": len(p["files"]), "status": "downloading", "error": "",
             "gen": p.get("gen", {}), "license": p.get("license", ""), "quant": p.get("quant", ""), "note": note,
             "added": time.strftime("%Y-%m-%d")}
    reg = [m for m in registry() if m["id"] != entry["id"]] + [entry]
    _save(reg)
    PROGRESS[p["id"]] = {"done": 0, "total": p["total"], "file": ""}
    threading.Thread(target=_run_download, args=(p,), daemon=True, name=f"dl-{p['id']}").start()
    return {"started": entry}


def remove(model_id: str) -> bool:
    reg = registry()
    m = next((x for x in reg if x["id"] == model_id), None)
    if not m:
        return False
    if model_id in PROGRESS:
        CANCEL.add(model_id)       # stop the download first
        time.sleep(1.5)
    models = MODELS.resolve()
    try:  # only ever delete inside our own models folder
        base = Path(m["path"])
        if m["kind"] == "image":
            folder = base if base.is_dir() else base.parent
            if models in folder.resolve().parents:
                shutil.rmtree(folder, ignore_errors=True)
        else:  # language model: the shared llm/ folder, so delete just this model's files (and half-finished parts)
            for name in m.get("filenames") or [m["path"]]:
                for f in (Path(name), Path(str(name) + ".part")):
                    if f.is_file() and models in f.resolve().parents:
                        f.unlink()
    except OSError as e:
        logger.warning(f"couldn't fully delete {model_id}: {e}")
    _save([x for x in reg if x["id"] != model_id])
    return True


def resume_unfinished():
    """After a restart: downloads that were interrupted continue where they stopped."""
    for m in registry():
        if m.get("status") == "downloading" and m["id"] not in PROGRESS:
            _save([x for x in registry() if x["id"] != m["id"]])  # re-adding re-plans it; finished files are skipped
            r = add(f"https://huggingface.co/{m['repo']}")
            logger.info(f"⬇️  Resuming model download {m['repo']}: {'ok' if r.get('started') else r.get('error')}")
