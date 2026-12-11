"""Bridge to the Kokoro read-aloud worker (image_env, port 8101): starts it on demand, cleans text for speech."""

import hashlib
import logging
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent.parent
WORKER_PY = ROOT / "image_env" / "Scripts" / "python.exe"
WORKER_SCRIPT = ROOT / "image_worker" / "tts_worker.py"
LOG_FILE = ROOT / "data" / "tts_worker.log"
URL = "http://127.0.0.1:8101"
CACHE_DIR = ROOT / "data" / "tts_cache"  # same text + voice + speed = same audio: replay instantly
CACHE_MAX_FILES = 300
_start_lock = threading.Lock()  # two Read-aloud clicks at once must not start two workers


class TTSError(RuntimeError):
    pass


def _healthy() -> bool:
    try:
        return requests.get(f"{URL}/health", timeout=2).ok
    except requests.RequestException:
        return False


def ensure_worker():
    if _healthy():
        return
    with _start_lock:
        if not _healthy():
            _start_worker()


def _start_worker():
    tmp = ROOT / ".tmp"
    tmp.mkdir(exist_ok=True)
    env = {**os.environ, "TMP": str(tmp), "TEMP": str(tmp), "HF_HOME": str(ROOT / "models" / "hf"),
           "TORCH_HOME": str(ROOT / "models" / "torch"), "CUDA_CACHE_PATH": str(ROOT / "models" / "cuda_cache")}
    logger.info("🔊 Starting read-aloud worker...")
    subprocess.Popen([str(WORKER_PY), str(WORKER_SCRIPT)], env=env, stdout=open(LOG_FILE, "a", encoding="utf-8"),
                     stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    t0 = time.time()
    while time.time() - t0 < 120:
        if _healthy():
            return
        time.sleep(1)
    raise TTSError(f"read-aloud worker didn't start — see {LOG_FILE}")


def speakable(text: str) -> str:
    """Strip what shouldn't be read out: code, links, markdown symbols, emoji-only noise"""
    text = re.sub(r"```.*?```", " (code shown on screen) ", text, flags=re.S)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"^\s*#+\s*", "", text, flags=re.M)
    text = re.sub(r"[*_~|>]", "", text)
    text = re.sub(r"\[\d+\]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def speak(text: str, voice: str = "jarvis", speed: float = 1.0) -> bytes:
    clean = speakable(text)
    if not clean:
        raise TTSError("nothing to read")
    key = hashlib.sha256(f"{voice}|{speed:.2f}|{clean}".encode("utf-8")).hexdigest()[:32]
    cached = CACHE_DIR / f"{key}.wav"
    if cached.is_file():
        try:
            os.utime(cached)  # mark as recently used
        except OSError:
            pass
        return cached.read_bytes()
    ensure_worker()
    r = requests.post(f"{URL}/speak", json={"text": clean, "voice": voice, "speed": speed}, timeout=120)
    if not r.ok:
        raise TTSError(r.json().get("error", f"worker error {r.status_code}"))
    _remember(cached, r.content)
    return r.content


def _remember(path: Path, audio: bytes):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        files = sorted(CACHE_DIR.glob("*.wav"), key=lambda f: f.stat().st_mtime)
        for old in files[:-CACHE_MAX_FILES]:  # keep the newest few hundred
            old.unlink(missing_ok=True)
    except OSError as e:
        logger.debug(f"tts cache write failed: {e}")
