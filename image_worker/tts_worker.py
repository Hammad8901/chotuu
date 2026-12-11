"""Chotuu read-aloud worker, localhost-only (port 8101).
    POST /speak {"text": str, "voice": "jarvis", "speed": 1.0}  ->  audio/wav
    GET  /health
Voices:
  jarvis    — Piper "jarvis-high" (jgkawell/jarvis, MIT; fan-made JARVIS voice — personal use only). Runs on the CPU,
              faster than real time, so it never competes with Qwen/FLUX/Chroma for VRAM.
  bm_*      — Kokoro-82M British voices (Apache-2.0), loaded on the GPU only if one is actually requested."""

import io
import json
import logging
import os
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
from piper import PiperVoice  # noqa: E402
from piper.config import SynthesisConfig  # noqa: E402

PORT = 8101
JARVIS_MODEL = ROOT / "models" / "voices" / "jarvis" / "jarvis-high.onnx"
KOKORO_VOICES = {"bm_george", "bm_lewis", "bm_daniel", "bm_fable"}
logging.basicConfig(level=logging.INFO, format="%(asctime)s - tts_worker - %(levelname)s - %(message)s")
log = logging.getLogger("tts")

t0 = time.time()
jarvis = PiperVoice.load(str(JARVIS_MODEL))
log.info(f"JARVIS voice ready in {time.time() - t0:.1f}s")
kokoro = None
lock = threading.Lock()


def _wav_bytes(audio: np.ndarray, rate: int) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, audio, rate, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def speak_jarvis(text: str, speed: float) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        # length_scale > 1 is slower; JARVIS is unhurried
        jarvis.synthesize_wav(text, wav, syn_config=SynthesisConfig(length_scale=1.0 / speed))
    return buf.getvalue()


def speak_kokoro(text: str, voice: str, speed: float) -> bytes:
    global kokoro
    if kokoro is None:
        import torch
        from kokoro import KPipeline
        kokoro = KPipeline(lang_code="b", repo_id="hexgrad/Kokoro-82M", device="cuda" if torch.cuda.is_available() else "cpu")
    parts = [np.asarray(a) for _, _, a in kokoro(text, voice=voice, speed=speed)]
    return _wav_bytes(np.concatenate(parts) if parts else np.zeros(2400, dtype=np.float32), 24000)


class Handler(BaseHTTPRequestHandler):
    def _json(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            return self._json(200, {"ok": True, "voices": ["jarvis", *sorted(KOKORO_VOICES)]})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/speak":
            return self._json(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            text = str(body.get("text", "")).strip()[:1200]
            if not text:
                return self._json(400, {"error": "empty text"})
            voice = body.get("voice") or "jarvis"
            speed = min(1.5, max(0.7, float(body.get("speed", 1.0))))
            t = time.time()
            with lock:
                wav = speak_kokoro(text, voice, speed) if voice in KOKORO_VOICES else speak_jarvis(text, speed)
            log.info(f"{voice}: {len(text)} chars in {time.time() - t:.2f}s")
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(wav)))
            self.end_headers()
            self.wfile.write(wav)
        except Exception as e:
            log.exception("speak failed")
            self._json(500, {"error": str(e)[:200]})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
