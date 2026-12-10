"""Download Chroma1-HD with curl (resumable, retries). The huggingface_hub downloader stalled on this network;
curl sustains full speed. Everything goes to F:\\local_ai_system\\models\\chroma."""

import fnmatch
import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("HF_HOME", r"F:\local_ai_system\models\hf")
from huggingface_hub import HfApi  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CHROMA = ROOT / "models" / "chroma"
BASE_PATTERNS = ["model_index.json", "scheduler/*", "text_encoder/*", "tokenizer/*", "vae/*", "transformer/config.json"]

jobs = [("silveroxides/Chroma1-HD-GGUF", "Chroma1-HD-Q6_K.gguf", CHROMA / "Chroma1-HD-Q6_K.gguf")]
for s in HfApi().model_info("lodestones/Chroma1-HD", files_metadata=True).siblings:
    if any(fnmatch.fnmatch(s.rfilename, p) for p in BASE_PATTERNS):
        jobs.append(("lodestones/Chroma1-HD", s.rfilename, CHROMA / "base" / s.rfilename))

for i, (repo, name, dest) in enumerate(jobs, 1):
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"[{i}/{len(jobs)}] {repo}/{name}", flush=True)
    url = f"https://huggingface.co/{repo}/resolve/main/{name}"
    for attempt in range(1, 6):
        code = subprocess.call(["curl.exe", "-sSL", "-C", "-", "--retry", "5", "--retry-delay", "5",
                                "--speed-limit", "50000", "--speed-time", "60", "-o", str(dest), url])
        if code in (0, 33):  # 33 = server can't resume because the file is already complete
            break
        print(f"   curl exit {code}, retrying ({attempt}/5)...", flush=True)
    else:
        sys.exit(f"failed: {name}")
print("done", flush=True)
