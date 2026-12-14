"""Check real llama-server (32k context) VRAM + speed for a few --n-cpu-moe values, on a spare port."""

import json
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
cfg = json.loads((ROOT / "data" / "brains.json").read_text(encoding="utf-8"))["smart"]
PORT = 8091
VALUES = [int(v) for v in sys.argv[1:]] or [20, 22, 24]
PROMPT = "Explain, in about 300 words, how a mixture-of-experts language model routes tokens to experts and why that makes it fast."


def vram():
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout
    return int(out.strip().splitlines()[0])


def post(path, body, timeout=300):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


print("idle VRAM", vram(), flush=True)
for n in VALUES:
    args = list(cfg["args"])
    args[args.index("--n-cpu-moe") + 1] = str(n)
    proc = subprocess.Popen([cfg["exe"], "-m", cfg["model"], "--port", str(PORT), *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    peak = [0]; stop = threading.Event()
    threading.Thread(target=lambda: [(peak.__setitem__(0, max(peak[0], vram())), time.sleep(0.5)) for _ in iter(stop.is_set, True)], daemon=True).start()
    try:
        t0 = time.time()
        while True:
            try:
                if urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2).status == 200:
                    break
            except Exception:
                pass
            if proc.poll() is not None or time.time() - t0 > 240:
                raise RuntimeError("server didn't start")
            time.sleep(1)
        load_s = time.time() - t0
        runs = []
        for _ in range(2):
            r = post("/v1/chat/completions", {"messages": [{"role": "user", "content": PROMPT}], "max_tokens": 400,
                                               "chat_template_kwargs": {"enable_thinking": False}})
            runs.append(r["timings"])
        t = runs[-1]
        print(json.dumps({"n_cpu_moe": n, "ctx": 32768, "load_s": round(load_s), "peak_vram_mib": peak[0],
                          "prompt_tok_s": round(t["prompt_per_second"], 1), "gen_tok_s": round(t["predicted_per_second"], 1)}), flush=True)
    except Exception as e:
        print(json.dumps({"n_cpu_moe": n, "error": str(e)[:150], "peak_vram_mib": peak[0]}), flush=True)
    finally:
        stop.set(); proc.kill(); proc.wait(); time.sleep(4)
