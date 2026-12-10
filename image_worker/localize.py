"""Keeps picture edits local. The editor model redraws the whole picture, which can quietly change things nobody asked
about (relighting, extra objects, shifted colors). After an edit this finds the part of the ORIGINAL the instruction is
about (a small text-guided segmentation model, CLIPSeg, run on the CPU) and puts the original back everywhere else.
The edit only survives inside that region (plus a margin and a soft edge)."""
import logging
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageFilter

log = logging.getLogger("image_worker")
MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "clipseg"
_proc = _model = None


def available() -> bool:
    return (MODEL_DIR / "model.safetensors").is_file()


def _load():
    global _proc, _model
    if _model is None:
        from transformers import CLIPSegForImageSegmentation, CLIPSegProcessor
        _proc = CLIPSegProcessor.from_pretrained(str(MODEL_DIR))
        _model = CLIPSegForImageSegmentation.from_pretrained(str(MODEL_DIR)).eval()  # CPU: ~150M parameters, about a second
    return _proc, _model


def target_mask(img: Image.Image, phrases: list):
    """0..1 mask (image size) of everything matching any phrase ("sky", "house walls"...), or None if nothing is found."""
    proc, model = _load()
    phrases = [p.strip() for p in phrases if p and p.strip()][:3]
    variants = []  # "house walls" is also tried as "house" and "walls": the model matches plain nouns better
    for p in phrases:
        words = [w for w in p.replace("'s", "").split() if w.lower() not in ("the", "a", "an", "of")]
        for v in [p] + (words if len(words) > 1 else []):
            if v not in variants:
                variants.append(v)
    phrases = variants[:6]
    if not phrases:
        return None
    inputs = proc(text=phrases, images=[img.convert("RGB")] * len(phrases), padding=True, return_tensors="pt")
    with torch.no_grad():
        logits = model(**inputs).logits
    if logits.dim() == 2:
        logits = logits.unsqueeze(0)
    probs = torch.sigmoid(logits)
    union = None
    for p in probs:
        peak = float(p.max())
        if peak < 0.18:  # the model isn't sure this thing is in the picture
            continue
        m = ((p / peak) - 0.35) / 0.3
        m = m.clamp(0, 1)
        union = m if union is None else torch.maximum(union, m)
    if union is None:
        return None
    up = torch.nn.functional.interpolate(union[None, None], size=(img.height, img.width), mode="bilinear", align_corners=False)
    return up[0, 0].numpy()


def _dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    """Grow the mask by `radius` pixels. Done on a quarter-size copy with two one-direction passes: one big square
    window over the full-size mask took minutes (that hung the 'add an object' edits)."""
    if radius <= 0:
        return mask
    h, w = mask.shape
    s = 4
    small = torch.nn.functional.interpolate(torch.from_numpy(mask)[None, None], size=(max(1, h // s), max(1, w // s)),
                                            mode="bilinear", align_corners=False)
    r = max(1, radius // s)
    k = r * 2 + 1
    small = torch.nn.functional.max_pool2d(small, kernel_size=(1, k), stride=1, padding=(0, r))
    small = torch.nn.functional.max_pool2d(small, kernel_size=(k, 1), stride=1, padding=(r, 0))
    return torch.nn.functional.interpolate(small, size=(h, w), mode="bilinear", align_corners=False)[0, 0].numpy()


def localize(original: Image.Image, edited: Image.Image, targets: list, kind: str):
    """Returns (picture, info). The picture is the edit inside the target region and the original everywhere else."""
    if kind == "global" or not targets or not available():
        return edited, {"localized": False, "why": "whole-picture edit" if kind == "global" else "no target found"}
    w, h = edited.size
    orig = original.convert("RGB").resize((w, h), Image.LANCZOS)
    try:
        m = target_mask(orig, targets)
    except Exception as e:  # never lose the edit because the helper failed
        log.warning(f"localize: mask failed ({str(e)[:100]})")
        return edited, {"localized": False, "why": "helper failed"}
    if m is None:
        return edited, {"localized": False, "why": "couldn't find the target in the picture"}
    cover = float((m > 0.5).mean())
    if cover < 0.004 or cover > 0.8:  # nothing found, or it is basically the whole picture
        return edited, {"localized": False, "why": f"target covers {cover:.0%} of the picture"}
    big = max(w, h)
    margin = int(big * (0.18 if kind == "add" else 0.025))  # an added object may land beside what it's placed next to
    allowed = _dilate(m, margin)
    soft = Image.fromarray((np.clip(allowed, 0, 1) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(max(2, margin * 0.4)))
    a = (np.asarray(soft).astype("float32") / 255.0)[..., None]
    comp = a * np.asarray(edited.convert("RGB")).astype("float32") + (1 - a) * np.asarray(orig).astype("float32")
    kept = float(1 - a.mean())
    log.info(f"localize[{kind}] targets={targets}: target {cover:.0%}, original kept on {kept:.0%} of the picture")
    return Image.fromarray(comp.clip(0, 255).astype("uint8")), {"localized": True, "targets": targets, "kept_original": round(kept, 2)}
