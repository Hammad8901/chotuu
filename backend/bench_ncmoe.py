"""--n-cpu-moe sweep for the smart brain (per the build guide). Lower N = more experts on the GPU = faster, until VRAM
runs out. Records tok/s (generation + prompt) and peak VRAM per N to bench/results/ncmoe-sweep.json."""

import json
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "llama.cpp" / "llama-bench.exe"
MODEL = json.loads((ROOT / "data" / "brains.json").read_text(encoding="utf-8"))["smart"]["model"]
OUT = ROOT / "bench" / "results" / "ncmoe-sweep.json"
VALUES = [40, 34, 28, 24, 20, 16, 12, 10]


def vram_used_mib():
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True).stdout
    return int(out.strip().splitlines()[0])


def free_gpu_and_ram():
    try:  # unload Ollama models (the 14B holds ~9.6 GB VRAM)
        for m in json.load(urllib.request.urlopen("http://localhost:11434/api/ps", timeout=5)).get("models", []):
            req = urllib.request.Request("http://localhost:11434/api/generate", headers={"Content-Type": "application/json"},
                                         data=json.dumps({"model": m["name"], "keep_alive": 0}).encode())
            urllib.request.urlopen(req, timeout=30)
    except Exception:
        pass
    try:  # the image worker may hold Chroma (~16 GB) in RAM
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8100/unload", data=b"{}", method="POST"), timeout=30)
    except Exception:
        pass
    time.sleep(5)


free_gpu_and_ram()
idle = vram_used_mib()
print(f"idle VRAM: {idle} MiB")
if idle > 2500:
    raise SystemExit("GPU isn't idle — something else is holding VRAM; results would be meaningless")
results = []
for n in VALUES:
    peak = [idle]
    stop = threading.Event()

    def sample():
        while not stop.is_set():
            peak[0] = max(peak[0], vram_used_mib())
            time.sleep(0.5)

    t = threading.Thread(target=sample, daemon=True)
    t.start()
    t0 = time.time()
    try:
        proc = subprocess.run([str(BENCH), "-m", MODEL, "-ngl", "99", "-ncmoe", str(n), "-fa", "on", "-ctk", "q8_0",
                               "-ctv", "q8_0", "-ub", "1024", "-p", "512", "-n", "128", "-r", "2", "-o", "json"],
                              capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        # Windows silently spills to shared system RAM instead of OOM-ing -> a crawl, i.e. this N doesn't fit
        subprocess.run(["taskkill", "/F", "/IM", "llama-bench.exe"], capture_output=True)
        proc = None
    stop.set(); t.join()
    row = {"n_cpu_moe": n, "peak_vram_mib": peak[0], "seconds": round(time.time() - t0)}
    if proc is None:
        row["error"] = "timeout (spilled out of VRAM)"
        results.append(row); print(json.dumps(row), flush=True)
        break
    try:
        tests = json.loads(proc.stdout)
        for test in tests:
            key = "gen_tok_s" if test.get("n_gen", 0) > 0 else "prompt_tok_s"
            row[key] = round(test["avg_ts"], 1)
    except (json.JSONDecodeError, KeyError):
        row["error"] = (proc.stderr.strip().splitlines() or ["failed"])[-1][:160]
    results.append(row)
    print(json.dumps(row), flush=True)
    if "error" in row:
        break  # lower N needs even more VRAM; stop here

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps({"model": Path(MODEL).name, "idle_vram_mib": idle, "date": time.strftime("%Y-%m-%d %H:%M"),
                           "results": results}, indent=2), encoding="utf-8")
print(f"saved {OUT}")
