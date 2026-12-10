"""Chotuu image worker — FLUX.1-schnell on the local GPU behind a tiny localhost-only HTTP API.

Runs in its own venv (F:\\local_ai_system\\image_env) so torch/diffusers never load into the chat backend.
The model loads on the first request, is parked in system RAM between images (VRAM is handed back to
Qwen), and the process exits after IDLE_EXIT_SECONDS without requests to free that RAM too.

    POST /generate  {"prompt": str, "width": int, "height": int, "seed": int|null, "count": 1-4}
    GET  /health
"""

import argparse
import json
import logging
import os
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models" / "flux"
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")  # everything is pre-downloaded by download_models.py

import gc  # noqa: E402
import torch  # noqa: E402
from diffusers import (  # noqa: E402
    ChromaPipeline, ChromaTransformer2DModel, FluxPipeline, FluxTransformer2DModel, GGUFQuantizationConfig,
    StableDiffusionXLPipeline,
)

# Two engines, one in memory at a time:
#  chroma — Chroma1-HD (Apache-2.0 uncensored FLUX retrain): detailed, follows long prompts, needs CFG + ~30 steps
#  flux   — FLUX.1-schnell: distilled to 4 steps, fast
ENGINES = {
    "chroma": {
        "gguf": ROOT / "models" / "chroma" / "Chroma1-HD-Q6_K.gguf",
        "base": ROOT / "models" / "chroma" / "base",
        "transformer": ChromaTransformer2DModel, "pipeline": ChromaPipeline,
        "steps": 30, "guidance": 4.0, "max_seq": 512,
        "negative": "low quality, ugly, unfinished, out of focus, deformed, disfigured, bad anatomy, extra limbs, "
                    "blurry, smudged, jpeg artifacts, watermark, signature, text overlay",
    },
    "flux": {
        "gguf": MODELS / "flux1-schnell-Q5_K_S.gguf",
        "base": MODELS / "base",
        "transformer": FluxTransformer2DModel, "pipeline": FluxPipeline,
        "steps": 4, "guidance": 0.0, "max_seq": 256, "negative": None,
    },
    # FLUX.1-dev (12B, non-commercial licence): same design as schnell but needs ~24 steps and a guidance value
    "flux_dev": {
        "gguf": ROOT / "models" / "flux_dev" / "flux1-dev-Q5_K_S.gguf",
        "base": ROOT / "models" / "flux_dev" / "base",
        "transformer": FluxTransformer2DModel, "pipeline": FluxPipeline,
        "steps": 24, "guidance": 3.5, "max_seq": 512, "negative": None,
    },
    # Stable Diffusion XL base 1.0 (fp16, ~7 GB): fast, huge community of fine-tuned checkpoints
    "sdxl": {
        "gguf": ROOT / "models" / "sdxl" / "base" / "unet" / "diffusion_pytorch_model.fp16.safetensors",
        "base": ROOT / "models" / "sdxl" / "base",
        "transformer": None, "pipeline": StableDiffusionXLPipeline, "sdxl": True,
        "steps": 30, "guidance": 6.5, "max_seq": None,
        "negative": "low quality, worst quality, blurry, deformed, bad anatomy, extra limbs, watermark, text, signature",
    },
}
DEFAULT_ENGINE = "chroma"

# Editor: Qwen-Image-Edit-2511 (20B, Apache-2.0). Q4_K_M transformer streamed through VRAM block by block,
# Qwen2.5-VL-7B text/vision encoder in 4-bit, Lightning LoRA -> 4 steps without CFG.
QE = ROOT / "models" / "qwen_edit"
EDIT = {
    "gguf": QE / "qwen-image-edit-2511-Q4_K_M.gguf",
    "lora": QE / "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors",
    "base": QE / "base",
    "steps": 4,
}
LIGHTNING_SCHEDULER = {  # from the Qwen-Image-Lightning README
    "base_image_seq_len": 256, "base_shift": 1.0986122886681098, "invert_sigmas": False, "max_image_seq_len": 8192,
    "max_shift": 1.0986122886681098, "num_train_timesteps": 1000, "shift": 1.0, "shift_terminal": None,
    "stochastic_sampling": False, "time_shift_type": "exponential", "use_beta_sigmas": False,
    "use_dynamic_shifting": True, "use_exponential_sigmas": False, "use_karras_sigmas": False,
}
UPSCALER = ROOT / "models" / "upscale" / "RealESRGAN_x4plus.pth"
PORT = 8100
IDLE_EXIT_SECONDS = 15 * 60

logging.basicConfig(level=logging.INFO, format="%(asctime)s - image_worker - %(levelname)s - %(message)s")
log = logging.getLogger("image_worker")

pipe = None
pipe_engine = None
gpu_lock = threading.Lock()
last_used = time.time()
output_dir: Path = ROOT / "data" / "outputs"


def registry_engines() -> dict:
    """Image models added from the front end (data/models_registry.json): engine name -> settings. No per-model code."""
    try:
        reg = json.loads((ROOT / "data" / "models_registry.json").read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for m in reg:
        if m.get("kind") == "image" and m.get("status") == "ready" and Path(m["path"]).exists():
            g = m.get("gen") or {}
            out[m["id"]] = {"registry": True, "base": Path(m["path"]), "format": m.get("format"), "gen": g,
                            "steps": g.get("steps", 30), "guidance": g.get("guidance", 6.0), "max_seq": g.get("max_seq"),
                            "negative": g.get("negative")}
    return out


def engine_cfg(engine: str) -> dict:
    return ENGINES.get(engine) or registry_engines()[engine]


def available_engines():
    ready = [name for name, e in ENGINES.items() if e["gguf"].is_file() and (e["base"] / "model_index.json").is_file()]
    ready += [n for n in registry_engines() if n not in ready]
    if edit_ready():
        ready.append("qwen_edit")
    return ready


def edit_ready() -> bool:
    return EDIT["gguf"].is_file() and EDIT["lora"].is_file() and (EDIT["base"] / "model_index.json").is_file()


edit_mode = None  # "fast" (Lightning 4 steps) or "hq" (no speed-up add-on, real guidance, ~24 steps)


def _drop_pipe():
    global pipe, pipe_engine, edit_mode
    pipe, pipe_engine, edit_mode = None, None, None
    gc.collect()
    torch.cuda.empty_cache()


def load_edit_pipeline():
    global pipe, pipe_engine
    from diffusers import FlowMatchEulerDiscreteScheduler, QwenImageEditPlusPipeline, QwenImageTransformer2DModel
    from transformers import BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration
    t0 = time.time()
    transformer = QwenImageTransformer2DModel.from_single_file(
        str(EDIT["gguf"]), quantization_config=GGUFQuantizationConfig(compute_dtype=torch.bfloat16),
        torch_dtype=torch.bfloat16, config=str(EDIT["base"]), subfolder="transformer")
    text_encoder = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        str(EDIT["base"]), subfolder="text_encoder", torch_dtype=torch.bfloat16,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                               bnb_4bit_compute_dtype=torch.bfloat16))
    p = QwenImageEditPlusPipeline.from_pretrained(
        str(EDIT["base"]), transformer=transformer, text_encoder=text_encoder, torch_dtype=torch.bfloat16,
        scheduler=FlowMatchEulerDiscreteScheduler.from_config(LIGHTNING_SCHEDULER))
    p.load_lora_weights(str(EDIT["lora"].parent), weight_name=EDIT["lora"].name, adapter_name="lightning")
    # 12 GB of transformer doesn't fit next to activations: stream its layers in from pinned RAM, overlapped
    p.transformer.enable_group_offload(onload_device=torch.device("cuda"), offload_device=torch.device("cpu"),
                                       offload_type="leaf_level", use_stream=True,
                                       # pin per layer on the fly — Windows refuses to page-lock 12 GB at once
                                       low_cpu_mem_usage=True)
    p.vae.to("cpu")
    p.vae.enable_tiling()
    pipe, pipe_engine = p, "qwen_edit"
    globals()["edit_mode"] = "fast"  # loaded with the Lightning add-on switched on
    log.info(f"qwen_edit loaded in {time.time() - t0:.0f}s")
    return p


def load_pipeline(engine: str):
    global pipe, pipe_engine
    if pipe is not None and pipe_engine == engine:
        return pipe
    if pipe is not None:  # switching engines: free RAM/VRAM first (both won't fit)
        _drop_pipe()
    if engine == "qwen_edit":
        return load_edit_pipeline()
    cfg = engine_cfg(engine)
    t0 = time.time()
    if cfg.get("registry"):  # a model added from the front end: whatever pipeline class it declared
        import diffusers
        g = cfg["gen"]
        cls = getattr(diffusers, g.get("pipeline") or "", None) or diffusers.AutoPipelineForText2Image
        dtype = getattr(torch, g.get("dtype") or "float16", torch.float16)
        if cfg["format"] == "checkpoint":
            pipe = cls.from_single_file(str(cfg["base"] / g["checkpoint"]), torch_dtype=dtype)
        else:
            kw = {"variant": g["variant"]} if g.get("variant") else {}
            pipe = cls.from_pretrained(str(cfg["base"]), torch_dtype=dtype, **kw)
        pipe.enable_model_cpu_offload()
        if hasattr(pipe, "vae") and hasattr(pipe.vae, "enable_tiling"):
            pipe.vae.enable_tiling()
        pipe_engine = engine
        log.info(f"{engine} (added model) loaded in {time.time() - t0:.0f}s")
        return pipe
    if cfg.get("sdxl"):  # a normal diffusers folder (fp16), no GGUF
        pipe = cfg["pipeline"].from_pretrained(str(cfg["base"]), torch_dtype=torch.float16, variant="fp16", use_safetensors=True)
        pipe.enable_model_cpu_offload()
        pipe.vae.enable_tiling()
        pipe_engine = engine
        log.info(f"{engine} loaded in {time.time() - t0:.0f}s")
        return pipe
    transformer = cfg["transformer"].from_single_file(
        str(cfg["gguf"]),
        quantization_config=GGUFQuantizationConfig(compute_dtype=torch.bfloat16),
        torch_dtype=torch.bfloat16,
        config=str(cfg["base"]),
        subfolder="transformer",
    )
    pipe = cfg["pipeline"].from_pretrained(str(cfg["base"]), transformer=transformer, torch_dtype=torch.bfloat16)
    # Each component visits the GPU only while it runs, then goes back to RAM -> VRAM is free between images
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_tiling()
    pipe_engine = engine
    log.info(f"{engine} loaded in {time.time() - t0:.0f}s")
    return pipe


def _snap(v: int) -> int:
    return max(256, min(1536, int(v) // 16 * 16))


def generate(body: dict) -> dict:
    global last_used
    prompt = str(body.get("prompt", "")).strip()[:2000]
    if not prompt:
        raise ValueError("Empty prompt")
    ready = available_engines()
    engine = body.get("engine") if body.get("engine") in ready else (DEFAULT_ENGINE if DEFAULT_ENGINE in ready else ready[0])
    cfg = engine_cfg(engine)
    width, height = _snap(body.get("width", 1024)), _snap(body.get("height", 1024))
    count = max(1, min(4, int(body.get("count", 1))))
    seed = body.get("seed")
    seed = int(seed) if seed is not None else int.from_bytes(os.urandom(4), "little")

    with gpu_lock:
        p = load_pipeline(engine)
        t0 = time.time()
        extra = {"negative_prompt": cfg["negative"]} if cfg["negative"] else {}
        images = p(
            prompt,
            width=width,
            height=height,
            num_inference_steps=max(1, min(60, int(body.get("steps") or cfg["steps"]))),
            guidance_scale=cfg["guidance"],
            num_images_per_prompt=count,
            generator=torch.Generator("cpu").manual_seed(seed),
            **({"max_sequence_length": cfg["max_seq"]} if cfg["max_seq"] else {}),
            **extra,
        ).images
        seconds = time.time() - t0
        torch.cuda.empty_cache()
        last_used = time.time()

    output_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for img in images:
        name = f"chotuu_{uuid.uuid4().hex[:10]}.png"
        img.save(output_dir / name)
        files.append(name)
    log.info(f"{engine}: {count} image(s) {width}x{height} in {seconds:.1f}s seed={seed}")
    return {"files": files, "seed": seed, "width": width, "height": height, "seconds": round(seconds, 1), "engine": engine}


def _safe_input(path: str) -> Path:
    """Inputs must be Chotuu's own files (uploads or outputs) — never an arbitrary path"""
    p = Path(path).resolve()
    allowed = [(ROOT / "data").resolve(), output_dir.resolve()]
    if not p.is_file() or not any(str(p).lower().startswith(str(a).lower()) for a in allowed):
        raise ValueError(f"input image not found: {Path(path).name}")
    return p


def _fit_1mp(w: int, h: int, area: int = 1024 * 1024) -> tuple:
    scale = (area / (w * h)) ** 0.5
    return max(256, int(w * scale) // 32 * 32), max(256, int(h * scale) // 32 * 32)


def _set_edit_mode(p, mode: str):
    """Switch the loaded editor between fast (Lightning add-on, 4 steps) and high quality (add-on off, real CFG)."""
    global edit_mode
    if edit_mode == mode:
        return
    from diffusers import FlowMatchEulerDiscreteScheduler
    if mode == "hq":
        p.disable_lora()
        p.scheduler = FlowMatchEulerDiscreteScheduler.from_pretrained(str(EDIT["base"]), subfolder="scheduler")
    else:
        p.enable_lora()
        p.scheduler = FlowMatchEulerDiscreteScheduler.from_config(LIGHTNING_SCHEDULER)
    edit_mode = mode
    log.info(f"qwen_edit mode -> {mode}")


def edit(body: dict) -> dict:
    global last_used
    from PIL import Image
    instruction = str(body.get("prompt", "")).strip()[:1500]
    if not instruction:
        raise ValueError("Empty edit instruction")
    if not edit_ready():
        raise ValueError("the image editor (Qwen-Image-Edit-2511) isn't downloaded yet")
    paths = [_safe_input(p) for p in (body.get("images") or [])][:3]
    if not paths:
        raise ValueError("no image to edit")
    images = [Image.open(p).convert("RGB") for p in paths]
    width, height = _fit_1mp(*images[0].size)
    seed = body.get("seed")
    seed = int(seed) if seed is not None else int.from_bytes(os.urandom(4), "little")
    mode = "hq" if body.get("mode") == "hq" else "fast"
    steps = EDIT["steps"] if mode == "fast" else max(8, min(50, int(body.get("steps") or 24)))
    cfg_scale = 1.0 if mode == "fast" else float(body.get("cfg") or 4.0)
    with gpu_lock:
        p = load_pipeline("qwen_edit")
        _set_edit_mode(p, mode)
        p.text_encoder.to("cuda"); p.vae.to("cuda")
        t0 = time.time()
        try:
            out = p(image=images if len(images) > 1 else images[0], prompt=instruction, negative_prompt=" ",
                    true_cfg_scale=cfg_scale, guidance_scale=1.0, num_inference_steps=steps,
                    width=width, height=height, generator=torch.Generator("cpu").manual_seed(seed)).images
        finally:
            p.text_encoder.to("cpu"); p.vae.to("cpu")  # hand VRAM back to the chat brain
            torch.cuda.empty_cache()
        seconds = time.time() - t0
        last_used = time.time()
    final, loc = out[0], {"localized": False}
    if body.get("targets"):  # keep the rest of the picture exactly as it was; the edit only survives where it belongs
        try:
            import localize
            final, loc = localize.localize(images[0], out[0], list(body["targets"]), str(body.get("kind") or "recolor"))
        except Exception as e:
            log.warning(f"localize skipped: {e}")
    output_dir.mkdir(parents=True, exist_ok=True)
    name = f"chotuu_edit_{uuid.uuid4().hex[:10]}.png"
    final.save(output_dir / name)
    log.info(f"qwen_edit[{mode}]: {len(images)} input(s) -> {width}x{height}, {steps} steps in {seconds:.1f}s seed={seed}")
    return {"files": [name], "seed": seed, "width": width, "height": height, "seconds": round(seconds, 1), "engine": "qwen_edit",
            "mode": mode, **{k: v for k, v in loc.items() if k in ("localized", "targets", "kept_original", "why")}}


upscaler = None


def upscale(body: dict) -> dict:
    """Real-ESRGAN x4plus, then resized to 2x — sharp detail without the 'painted' look of a plain 4x"""
    global upscaler, last_used
    from PIL import Image
    import numpy as np
    if not UPSCALER.is_file():
        raise ValueError("the upscaler model isn't downloaded yet")
    src = _safe_input(str(body.get("image", "")))
    factor = 4 if int(body.get("factor", 2)) >= 4 else 2
    with gpu_lock:
        if upscaler is None:
            from spandrel import ModelLoader
            upscaler = ModelLoader().load_from_file(str(UPSCALER)).eval()
        t0 = time.time()
        img = Image.open(src).convert("RGB")
        model = upscaler.model.to("cuda", dtype=torch.float16)
        x = torch.from_numpy(np.asarray(img)).permute(2, 0, 1).unsqueeze(0).to("cuda", torch.float16) / 255
        tile, pad, (_, _, H, W) = 384, 16, x.shape
        result = torch.zeros((1, 3, H * 4, W * 4), device="cuda", dtype=torch.float16)
        with torch.inference_mode():
            for y0 in range(0, H, tile):
                for x0 in range(0, W, tile):
                    ys, xs = max(0, y0 - pad), max(0, x0 - pad)
                    ye, xe = min(H, y0 + tile + pad), min(W, x0 + tile + pad)
                    o = model(x[:, :, ys:ye, xs:xe])
                    oy, ox = (y0 - ys) * 4, (x0 - xs) * 4
                    th, tw = min(tile, H - y0) * 4, min(tile, W - x0) * 4
                    result[:, :, y0 * 4:y0 * 4 + th, x0 * 4:x0 * 4 + tw] = o[:, :, oy:oy + th, ox:ox + tw]
        arr = (result[0].clamp(0, 1) * 255).round().byte().permute(1, 2, 0).cpu().numpy()
        model.to("cpu")
        del x, result
        torch.cuda.empty_cache()
        seconds = time.time() - t0
        last_used = time.time()
    big = Image.fromarray(arr)
    if factor == 2:
        big = big.resize((img.width * 2, img.height * 2), Image.LANCZOS)
    name = f"{src.stem}_x{factor}.png"
    big.save(output_dir / name)
    log.info(f"upscale x{factor}: {img.size} -> {big.size} in {seconds:.1f}s")
    return {"files": [name], "width": big.width, "height": big.height, "seconds": round(seconds, 1), "engine": "upscale"}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: dict):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True, "loaded": pipe is not None, "engine": pipe_engine, "engines": available_engines(),
                             "vram_free_gb": round(torch.cuda.mem_get_info()[0] / 2**30, 2)})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        global pipe, pipe_engine
        if self.path == "/unload":
            # The smart brain needs this RAM (~16 GB): drop the parked image model
            with gpu_lock:
                pipe, pipe_engine = None, None
                gc.collect()
                torch.cuda.empty_cache()
            log.info("Image model unloaded on request (RAM released)")
            return self._send(200, {"ok": True})
        handlers = {"/generate": generate, "/edit": edit, "/upscale": upscale}
        if self.path not in handlers:
            return self._send(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            self._send(200, handlers[self.path](body))
        except ValueError as e:
            self._send(400, {"error": str(e)[:300]})
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            self._send(507, {"error": "GPU ran out of memory — close other GPU apps or try a smaller size"})
        except Exception as e:
            log.exception("generation failed")
            self._send(500, {"error": str(e)[:300]})

    def log_message(self, *args):
        pass


def idle_watchdog(server):
    while True:
        time.sleep(30)
        if time.time() - last_used > IDLE_EXIT_SECONDS and not gpu_lock.locked():
            log.info("Idle — exiting to free RAM")
            server.shutdown()
            return


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(output_dir))
    args = parser.parse_args()
    output_dir = Path(args.out)
    if not torch.cuda.is_available():
        raise SystemExit("CUDA GPU not available to torch")
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)  # localhost only
    threading.Thread(target=idle_watchdog, args=(server,), daemon=True).start()
    log.info(f"Image worker ready on 127.0.0.1:{PORT} ({torch.cuda.get_device_name(0)})")
    server.serve_forever()
