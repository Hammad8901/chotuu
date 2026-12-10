"""One-time download of Chroma1-HD (Apache-2.0, uncensored FLUX retrain) for the image worker (~16 GB, all to F:)"""

from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download

ROOT = Path(__file__).resolve().parent.parent
CHROMA = ROOT / "models" / "chroma"
CHROMA.mkdir(parents=True, exist_ok=True)

print("1/2 transformer (GGUF Q6_K, ~7.1 GB)...", flush=True)
hf_hub_download("silveroxides/Chroma1-HD-GGUF", "Chroma1-HD-Q6_K.gguf", local_dir=CHROMA)

print("2/2 T5 text encoder + VAE + configs (~9 GB)...", flush=True)
snapshot_download(
    "lodestones/Chroma1-HD",
    local_dir=CHROMA / "base",
    # skip the 16.6 GB full-precision transformer: the GGUF above replaces it
    allow_patterns=["model_index.json", "scheduler/*", "text_encoder/*", "tokenizer/*", "vae/*", "transformer/config.json"],
)
print("done", flush=True)
