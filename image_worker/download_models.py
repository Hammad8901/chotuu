"""One-time download of FLUX.1-schnell for the image worker (~17 GB, all to F:)"""

from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download

ROOT = Path(__file__).resolve().parent.parent
FLUX = ROOT / "models" / "flux"
FLUX.mkdir(parents=True, exist_ok=True)

print("1/2 transformer (GGUF Q5_K_S, ~8.3 GB)...", flush=True)
hf_hub_download("city96/FLUX.1-schnell-gguf", "flux1-schnell-Q5_K_S.gguf", local_dir=FLUX)

print("2/2 text encoders + VAE + configs (~9.8 GB)...", flush=True)
snapshot_download(
    "black-forest-labs/FLUX.1-schnell",
    local_dir=FLUX / "base",
    # skip the 23 GB full-precision transformer: the GGUF above replaces it
    allow_patterns=["model_index.json", "scheduler/*", "text_encoder/*", "text_encoder_2/*",
                    "tokenizer/*", "tokenizer_2/*", "vae/*", "transformer/config.json"],
)
print("done", flush=True)
