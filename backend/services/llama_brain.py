"""The "smart" brain: a MoE model (Qwen3.6-35B-A3B) served by llama.cpp with its experts parked in system RAM
(--n-cpu-moe), so a ~35B-class model runs on the 12 GB card. Same interface as LLMService (chat_streaming,
generate_json) so the rest of Chotuu doesn't care which brain answers. All tunables live in data/brains.json."""

import asyncio
import json
import logging
import subprocess
import threading
import time
from pathlib import Path
from typing import AsyncGenerator, Dict, List

import requests

logger = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent.parent
CONFIG_FILE = ROOT / "data" / "brains.json"
LOG_FILE = ROOT / "data" / "llama_server.log"
DEFAULT_CONFIG = {
    "smart": {
        "label": "Qwen3.6-35B-A3B (MoE, smart)",
        "exe": str(ROOT / "llama.cpp" / "llama-server.exe"),
        "model": str(ROOT / "models" / "llm" / "Qwen3.6-35B-A3B-UD-IQ4_XS.gguf"),
        "port": 8090,
        # experts of the first N layers stay in RAM; tune with the sweep (lower N = faster, more VRAM)
        "args": ["-ngl", "99", "--n-cpu-moe", "30", "-c", "32768", "-ub", "1024",
                 "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "--jinja", "--no-webui"],
    },
    "fast": {"label": "Qwen2.5-Coder-14B (fast)", "ollama_model": "qwen2.5-coder:14b"},
}


def load_config() -> Dict:
    if not CONFIG_FILE.is_file():
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(DEFAULT_CONFIG, indent=2), encoding="utf-8")
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


class LlamaCppBrain:
    def __init__(self):
        self.proc = None
        self.cfg = load_config()["smart"]
        self.label = self.cfg["label"]

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.cfg['port']}"

    def available(self) -> bool:
        return Path(self.cfg["exe"]).is_file() and Path(self.cfg["model"]).is_file()

    def healthy(self) -> bool:
        try:
            return requests.get(f"{self.url}/health", timeout=2).status_code == 200
        except requests.RequestException:
            return False

    def start(self, timeout: int = 240):
        """Launch llama-server and wait until the model is loaded. Idempotent."""
        if self.healthy():
            return
        self.cfg = load_config()["smart"]  # pick up tuning edits
        cmd = [self.cfg["exe"], "-m", self.cfg["model"], "--host", "127.0.0.1", "--port", str(self.cfg["port"]),
               *self.cfg["args"]]
        logger.info(f"🧠 Starting smart brain: {' '.join(cmd[1:])}")
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(cmd, stdout=open(LOG_FILE, "w", encoding="utf-8"), stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                raise RuntimeError(f"llama-server exited (code {self.proc.returncode}) — see {LOG_FILE}")
            if self.healthy():
                logger.info(f"🧠 Smart brain ready in {time.time() - t0:.0f}s")
                return
            time.sleep(1)
        self.stop()
        raise RuntimeError(f"llama-server didn't become ready in {timeout}s — see {LOG_FILE}")

    def _orphan_pid(self):
        """PID of a llama-server still listening on our port from an earlier (crashed/restarted) backend"""
        try:
            out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=10,
                                 creationflags=subprocess.CREATE_NO_WINDOW).stdout
        except Exception:
            return None
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[1].endswith(f":{self.cfg['port']}") and parts[3] == "LISTENING":
                return int(parts[4])
        return None

    def stop(self):
        """Free its VRAM and RAM (the model is ~17 GB in system RAM). Also stops one left over by an earlier
        backend that crashed, which this process didn't start and would otherwise never release."""
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            logger.info("🧠 Smart brain stopped (VRAM + RAM released)")
        elif self.healthy():
            pid = self._orphan_pid()
            if pid:
                subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
                for _ in range(20):
                    if not self.healthy():
                        break
                    time.sleep(0.5)
                logger.info(f"🧠 Stopped a left-over smart brain (pid {pid})")
        self.proc = None

    def _body(self, messages, **extra):
        # Qwen3.x thinks out loud by default; Chotuu wants direct answers
        return {"messages": messages, "chat_template_kwargs": {"enable_thinking": False}, **extra}

    async def chat_streaming(self, system_prompt: str, history: List[Dict], message: str,
                             temperature: float = 0.6) -> AsyncGenerator[str, None]:
        messages = [{"role": "system", "content": system_prompt}, *history, {"role": "user", "content": message}]
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        finished, cancelled = object(), threading.Event()

        def emit(item):
            loop.call_soon_threadsafe(queue.put_nowait, item)

        def worker():
            try:
                with requests.post(f"{self.url}/v1/chat/completions", stream=True, timeout=600,
                                   json=self._body(messages, stream=True, temperature=temperature, top_p=0.9)) as r:
                    r.raise_for_status()
                    for line in r.iter_lines():
                        if cancelled.is_set():
                            return
                        if not line or not line.startswith(b"data: "):
                            continue
                        data = line[6:]
                        if data == b"[DONE]":
                            return
                        delta = json.loads(data)["choices"][0].get("delta", {})
                        if delta.get("content"):
                            emit(delta["content"])
            except Exception as e:
                logger.error(f"❌ Smart brain error: {e}")
                emit(f"\n❌ **Error:** {str(e)[:200]}\n")
            finally:
                emit(finished)

        threading.Thread(target=worker, daemon=True).start()
        try:
            while True:
                item = await queue.get()
                if item is finished:
                    return
                yield item
        finally:
            cancelled.set()

    def chat_tools(self, messages: List[Dict], tools: List[Dict], max_tokens: int = 1500) -> Dict:
        """One agent step: returns the assistant message (content and/or tool_calls). Used by the Butler."""
        extra = {"tools": tools} if tools else {}
        r = requests.post(f"{self.url}/v1/chat/completions", timeout=600, json=self._body(
            messages, temperature=0.3, top_p=0.9, max_tokens=max_tokens, **extra))
        if not r.ok:
            raise RuntimeError(f"smart brain {r.status_code}: {r.text[:300]}")
        return r.json()["choices"][0]["message"]

    def generate_json(self, system_prompt: str, user_prompt: str) -> Dict:
        try:
            r = requests.post(f"{self.url}/v1/chat/completions", timeout=180, json=self._body(
                [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
                temperature=0, max_tokens=400, response_format={"type": "json_object"}))
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"] or ""
            return json.loads(content) if content.strip() else {}
        except Exception as e:
            logger.warning(f"⚠️  Smart brain JSON failed: {e}")
            return {}
