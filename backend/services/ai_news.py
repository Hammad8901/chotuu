"""AI news for the welcome screen: new local models (Ollama), trending open models (Hugging Face) and AI stories
(Hacker News). Public feeds only: nothing about you is sent. Cached in data/ai_news.json and refreshed every
few hours in the background, so the welcome screen never waits on the internet.

Each model gets a rough "will it run here?" verdict for this PC (RTX 5070 12 GB + 32 GB RAM), from its size."""

import datetime
import html
import json
import logging
import re
import threading
import time
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent.parent
CACHE_FILE = ROOT / "data" / "ai_news.json"
REFRESH_HOURS = 3
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chotuu-news/1.0"}
VRAM_GB, RAM_GB = 12, 32

AI_WORDS = re.compile(
    r"\b(AI|A\.I\.|LLMs?|GPT[\w.\-]*|ChatGPT|OpenAI|Anthropic|Claude|Gemini|Gemma|Llama|Qwen|Mistral|DeepSeek|Kimi|"
    r"Phi-?\d|Grok|Copilot|transformers?|diffusion|Stable Diffusion|FLUX|neural|machine learning|deep learning|"
    r"inference|fine-?tun\w*|embeddings?|RAG|agents?|agentic|MCP|tokens?|llama\.cpp|Ollama|vLLM|GGUF|quantiz\w*|"
    r"Hugging ?Face|NVIDIA|CUDA|GPU|TPU|open[- ]weights?|reasoning model|chatbot|text-to-\w+|multimodal|vision model)\b",
    re.I)
_lock = threading.Lock()
_refreshing = False


# ---------------- "will it run here?"
def _params(text: str):
    """(total_b, active_b) parsed from text like '26B parameters, 5.4B active' or 'Qwen3-30B-A3B'"""
    t = text.replace(",", "")
    active = re.search(r"(\d+(?:\.\d+)?)\s*B\s*(?:active|activated)", t, re.I) or re.search(r"-A(\d+(?:\.\d+)?)B\b", t)
    sizes = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*[Bb]\b(?!\s*(?:active|activated))", t)]
    sizes = [s for s in sizes if 0.1 <= s <= 2000]
    total = max(sizes) if sizes else None
    return total, (float(active.group(1)) if active else None)


def fit(total_b, active_b=None) -> dict:
    """Rough verdict at 4-bit (about 0.6 GB per billion parameters)"""
    if not total_b:
        return {"level": "unknown", "label": "size unknown"}
    gb = total_b * 0.6
    if gb <= VRAM_GB - 1.5:
        return {"level": "great", "label": f"fits your GPU (~{gb:.0f} GB at Q4)"}
    if active_b and active_b <= 12 and gb <= VRAM_GB + RAM_GB - 8:
        return {"level": "good", "label": f"runs like your smart brain (MoE, ~{gb:.0f} GB)"}
    if gb <= VRAM_GB + RAM_GB - 8:
        return {"level": "slow", "label": f"runs, but slowly (~{gb:.0f} GB, spills to RAM)"}
    return {"level": "no", "label": f"too big for this PC (~{gb:.0f} GB)"}


# ---------------- sources
def _ollama_newest(limit=10) -> list:
    h = requests.get("https://ollama.com/library?sort=newest", headers=UA, timeout=20).text
    out = []
    for block in h.split('href="/library/')[1:]:
        name = block.split('"', 1)[0]
        block = block[:7000]
        desc = re.search(r'<p class="max-w-lg[^"]*">(.*?)</p>', block, re.S)
        desc = html.unescape(re.sub(r"<[^>]+>", "", desc.group(1))).strip() if desc else ""
        spans = [html.unescape(s).replace("\xa0", " ").strip() for s in
                 re.findall(r"<span[^>]*>\s*([^<>]{1,40}?)\s*</span>", block)]
        caps = [s for s in spans if s in ("vision", "tools", "thinking", "embedding", "audio", "cloud")]
        if "cloud" in caps and not re.search(r"\d+(?:\.\d+)?\s*b\b", " ".join(spans), re.I):
            continue  # cloud-only: can't run locally
        sizes = [s for s in spans if re.fullmatch(r"[\d.]+[bmBM](-[\w.]+)?|e?\d+b", s)]
        updated = next((spans[i + 1] for i, s in enumerate(spans) if s.startswith("Updated") and i + 1 < len(spans)), "")
        pulls = next((spans[i - 1] for i, s in enumerate(spans) if s.strip() == "Pulls" and i), "")
        total, active = _params(desc + " " + " ".join(sizes))
        verdict = fit(total, active)
        if len(sizes) > 1 and verdict["level"] not in ("great", "good"):
            # several sizes: say which one suits this PC ("the 9b fits your GPU")
            for s in sorted(sizes, key=lambda s: _params(s)[0] or 0, reverse=True):
                f = fit(_params(s)[0])
                if f["level"] == "great":
                    verdict = {"level": "great", "label": f"the {s} size {f['label']}"}
                    break
        out.append({"name": name, "desc": desc[:220], "caps": [c for c in caps if c != "cloud"], "sizes": sizes[:6],
                    "updated": updated, "pulls": pulls, "url": f"https://ollama.com/library/{name}",
                    "pull": f"ollama pull {name}", "fit": verdict})
        if len(out) >= limit:
            break
    return out


HF_TASKS = {"text-generation", "image-text-to-text", "text-to-image", "image-to-image", "text-to-speech",
            "automatic-speech-recognition", "text-to-video", "image-to-video", "any-to-any", None}


def _hf_trending(limit=8) -> list:
    r = requests.get("https://huggingface.co/api/models?sort=trendingScore&limit=60&expand[]=safetensors"
                     "&expand[]=createdAt&expand[]=pipeline_tag&expand[]=likes&expand[]=downloads", headers=UA, timeout=20)
    r.raise_for_status()
    seen, out = set(), []
    for m in r.json():
        mid, task = m.get("id", ""), m.get("pipeline_tag")
        if task not in HF_TASKS:
            continue
        base = re.split(r"[-_](?:GGUF|AWQ|GPTQ|GSQ|MLX|FP8|NVFP4|EXL\d|bnb|\d+bit|Uncensored|abliterated|Strata|i1)",
                        mid.split("/")[-1], flags=re.I)[0].lower()
        if any(base == s or base.startswith(s + "-") or s.startswith(base + "-") for s in seen):
            continue  # a quant/fine-tune of a model already listed
        seen.add(base)
        st = (m.get("safetensors") or {}).get("total")
        total, active = _params(mid)
        if st:
            total = st / 1e9
        created = (m.get("createdAt") or "")[:10]
        out.append({"name": mid, "task": task or "model", "created": created, "likes": m.get("likes", 0),
                    "downloads": m.get("downloads", 0), "params_b": round(total, 1) if total else None,
                    "url": f"https://huggingface.co/{mid}", "gguf": "gguf" in mid.lower(), "fit": fit(total, active)})
        if len(out) >= limit:
            break
    return out


def _hn_ai(limit=8) -> list:
    since = int(time.time()) - 3 * 86400
    r = requests.get("https://hn.algolia.com/api/v1/search_by_date", headers=UA, timeout=20, params={
        "tags": "story", "numericFilters": f"created_at_i>{since},points>40", "hitsPerPage": 300})
    r.raise_for_status()
    hits = [h for h in r.json().get("hits", []) if h.get("title") and AI_WORDS.search(h["title"])]
    hits.sort(key=lambda h: h.get("points", 0), reverse=True)
    return [{"title": h["title"], "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
             "discuss": f"https://news.ycombinator.com/item?id={h['objectID']}", "points": h.get("points", 0),
             "comments": h.get("num_comments", 0), "when": h.get("created_at", "")[:16]} for h in hits[:limit]]


# ---------------- cache
def _load() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def refresh() -> dict:
    """Fetch all sources (each one failing alone is fine) and save"""
    global _refreshing
    try:
        return _refresh()
    finally:
        _refreshing = False


def _refresh() -> dict:
    old = _load()
    data = {"updated": datetime.datetime.now().isoformat(timespec="minutes")}
    for key, fn in (("ollama", _ollama_newest), ("huggingface", _hf_trending), ("news", _hn_ai)):
        try:
            data[key] = fn()
        except Exception as e:
            logger.warning(f"⚠️  AI news source {key} failed: {e}")
            data[key] = old.get(key, [])
    # what's new since the last refresh, for the greeting ("2 new local models since yesterday")
    seen_before = set(old.get("seen_models", []))
    names = [m["name"] for m in data["ollama"]]
    data["new_models"] = [n for n in names if seen_before and n not in seen_before]
    data["seen_models"] = sorted(seen_before | set(names))[-400:]
    tmp = CACHE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(CACHE_FILE)
    return data


def get() -> dict:
    """Cached news right away; starts a background refresh when it's stale"""
    global _refreshing
    data = _load()
    stale = True
    if data.get("updated"):
        age = datetime.datetime.now() - datetime.datetime.fromisoformat(data["updated"])
        stale = age > datetime.timedelta(hours=REFRESH_HOURS)
    with _lock:
        if stale and not _refreshing:
            _refreshing = True
            threading.Thread(target=refresh, daemon=True).start()
    data.pop("seen_models", None)
    return {**data, "refreshing": _refreshing}
