"""Patient, resumable downloader for Chotuu's big model files (curl -C - continues from the exact byte).
Survives internet drops: waits and retries for up to ~2 h of outages per file, one file at a time.
A file counts as done only when its size matches Hugging Face's metadata."""

import fnmatch
import os
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HOME", r"F:\local_ai_system\models\hf")
from huggingface_hub import HfApi  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MAX_ATTEMPTS, WAIT_S = 360, 20

BASE_PATTERNS = ["model_index.json", "scheduler/*", "text_encoder/*", "tokenizer/*", "vae/*", "transformer/config.json"]
WANTED = [
    ("silveroxides/Chroma1-HD-GGUF", ["Chroma1-HD-Q6_K.gguf"], ROOT / "models" / "chroma"),
    ("lodestones/Chroma1-HD", BASE_PATTERNS, ROOT / "models" / "chroma" / "base"),
    ("unsloth/Qwen3.6-35B-A3B-GGUF", ["Qwen3.6-35B-A3B-UD-IQ4_XS.gguf"], ROOT / "models" / "llm"),
    # image editing: Qwen-Image-Edit-2511 (Apache-2.0) — Q4_K_M transformer + 4-step Lightning LoRA + base parts
    ("unsloth/Qwen-Image-Edit-2511-GGUF", ["qwen-image-edit-2511-Q4_K_M.gguf"], ROOT / "models" / "qwen_edit"),
    ("lightx2v/Qwen-Image-Edit-2511-Lightning", ["Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors"],
     ROOT / "models" / "qwen_edit"),
    ("Qwen/Qwen-Image-Edit-2511", BASE_PATTERNS + ["processor/*"], ROOT / "models" / "qwen_edit" / "base"),
]
if len(sys.argv) > 1:  # e.g. `download_all.py Qwen-Image-Edit` -> only repos whose id contains that text
    WANTED = [w for w in WANTED if any(a.lower() in w[0].lower() for a in sys.argv[1:])]


def plan():
    """Resolve the file list + expected sizes (retries the metadata call too, the net may be down)."""
    for attempt in range(MAX_ATTEMPTS):
        try:
            jobs = []
            for repo, patterns, folder in WANTED:
                for s in HfApi().model_info(repo, files_metadata=True).siblings:
                    if any(fnmatch.fnmatch(s.rfilename, p) for p in patterns):
                        jobs.append((repo, s.rfilename, folder / s.rfilename, s.size or 0))
            return jobs
        except Exception as e:
            print(f"   can't reach Hugging Face ({type(e).__name__}), waiting {WAIT_S}s...", flush=True)
            time.sleep(WAIT_S)
    sys.exit("gave up: Hugging Face unreachable")


jobs = plan()
for i, (repo, name, dest, size) in enumerate(jobs, 1):
    dest.parent.mkdir(parents=True, exist_ok=True)
    have = dest.stat().st_size if dest.exists() else 0
    if size and have == size:
        print(f"[{i}/{len(jobs)}] {name}: already complete", flush=True)
        continue
    if size and have > size:  # can't be right — start this file over
        dest.unlink()
    print(f"[{i}/{len(jobs)}] {name}: {have / 2**30:.2f} of {size / 2**30:.2f} GB, downloading...", flush=True)
    url = f"https://huggingface.co/{repo}/resolve/main/{name}"
    for attempt in range(1, MAX_ATTEMPTS + 1):
        subprocess.call(["curl.exe", "-sSL", "-C", "-", "--retry", "3", "--retry-delay", "5",
                         "--speed-limit", "50000", "--speed-time", "60", "-o", str(dest), url])
        have = dest.stat().st_size if dest.exists() else 0
        if not size or have == size:
            break
        print(f"   interrupted at {have / 2**30:.2f} GB, waiting {WAIT_S}s then resuming ({attempt})...", flush=True)
        time.sleep(WAIT_S)
    else:
        sys.exit(f"gave up on {name}")
print("ALL DONE", flush=True)
