"""Overnight smoke test of the new image tools: Qwen-Image-Edit-2511 edit + Real-ESRGAN upscale.
Writes everything to bench/results/overnight.log (read it in the morning)."""

import json
import subprocess
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from services import image_gen  # noqa: E402

LOG = ROOT / "bench" / "results" / "overnight.log"
OUT = ROOT / "data" / "outputs"


def log(msg):
    line = f"{time.strftime('%H:%M:%S')}  {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def vram():
    return subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                          capture_output=True, text=True).stdout.strip()


LOG.parent.mkdir(parents=True, exist_ok=True)
log("==== overnight image test ====")
subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True)  # smart brain off the GPU
image_gen.free_ollama_vram()
log(f"edit files ready: {image_gen.edit_available() or 'yes'} | VRAM used before: {vram()} MiB")

sources = sorted((p for p in OUT.glob("chotuu_*.png") if "_x" not in p.stem and "edit" not in p.stem),
                 key=lambda p: p.stat().st_mtime, reverse=True)
if not sources:
    log("no source picture in data/outputs — skipping")
    sys.exit(0)
src = sources[0]
log(f"source picture: {src.name}")

for label, instruction in [
    ("first edit (includes model load)", "Change the scene to a dramatic sunset with warm orange light; keep everything else the same."),
    ("second edit (model warm)", "Make it a rainy night with neon reflections on the ground; keep the subject unchanged."),
]:
    try:
        t0 = time.time()
        r = image_gen.edit(instruction, [src], OUT)
        log(f"EDIT OK  {label}: {r['files'][0]} {r['width']}x{r['height']} — {r['seconds']}s on GPU, "
            f"{time.time() - t0:.0f}s total | VRAM now {vram()} MiB")
    except Exception as e:
        log(f"EDIT FAILED {label}: {e}")
        log(traceback.format_exc()[-1500:])
        break

try:
    r = image_gen.upscale(src, OUT, 2)
    log(f"UPSCALE OK: {r['files'][0]} {r['width']}x{r['height']} in {r['seconds']}s")
except Exception as e:
    log(f"UPSCALE FAILED: {e}")

image_gen.release_worker()
tail = (ROOT / "data" / "image_worker.log").read_text(encoding="utf-8", errors="replace").splitlines()[-15:]
log("image_worker.log tail:\n    " + "\n    ".join(tail))
log("==== done ====")
