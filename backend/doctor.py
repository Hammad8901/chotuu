"""Chotuu doctor — health check that fails loudly. Run:  F:\\local_ai_system\\backend_env\\Scripts\\python.exe doctor.py
Exit code 0 = healthy, 1 = something is broken (warnings don't fail)."""

import ctypes
import json
import shutil
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENVS = {"backend": ROOT / "backend_env", "image": ROOT / "image_env"}
MODELS = {
    "FLUX.1-schnell": [ROOT / "models/flux/flux1-schnell-Q5_K_S.gguf", ROOT / "models/flux/base/model_index.json"],
    "Chroma1-HD": [ROOT / "models/chroma/Chroma1-HD-Q6_K.gguf", ROOT / "models/chroma/base/model_index.json"],
}
OLLAMA_NEEDS = ["qwen2.5-coder:14b", "qwen3-embedding:0.6b"]
SERVICES = {3000: "Chotuu (app + backend)", 443: "HTTPS gateway (phone)", 11434: "Ollama"}

results = []  # (level, name, detail)  level: ok | warn | fail


def check(name, level, detail=""):
    results.append((level, name, detail))


def env_python(env: Path) -> Path:
    return env / "Scripts" / "python.exe"


# ---------------------------------------------------------------- GPU / torch (the silent-CPU-fallback trap)
probe = ("import json, torch; print(json.dumps({'cuda': torch.cuda.is_available(), 'arch': torch.cuda.get_arch_list(), "
         "'torch': torch.__version__, 'cu': torch.version.cuda}))")
img_py = env_python(ENVS["image"])
if img_py.is_file():
    try:
        out = subprocess.run([str(img_py), "-c", probe], capture_output=True, text=True, timeout=120).stdout.strip().splitlines()[-1]
        t = json.loads(out)
        check("torch sees the GPU (image env)", "ok" if t["cuda"] else "fail", f"torch {t['torch']} / CUDA {t['cu']}")
        check("sm_120 (Blackwell) kernels present", "ok" if "sm_120" in t["arch"] else "fail", ", ".join(t["arch"][-3:]))
    except Exception as e:
        check("torch probe (image env)", "fail", str(e)[:120])
else:
    check("image env", "fail", f"missing {img_py}")

for label, env in ENVS.items():
    py = env_python(env)
    if not py.is_file():
        check(f"{label} env", "fail", f"missing {py}")
        continue
    has = subprocess.run([str(py), "-c", "import importlib.util as u; print(bool(u.find_spec('xformers')))"],
                         capture_output=True, text=True, timeout=60).stdout.strip()
    check(f"no xformers in {label} env", "fail" if has == "True" else "ok",
          "xformers pulls a torch downgrade that drops sm_120" if has == "True" else "")

# ---------------------------------------------------------------- VRAM / RAM / disk
try:
    q = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True, timeout=20).stdout.strip().split(", ")
    total, used = int(q[1]), int(q[2])
    free_gb = (total - used) / 1024
    check("GPU", "ok", f"{q[0]}, {free_gb:.1f} GB of {total / 1024:.1f} GB VRAM free")
    if free_gb < 10.5:
        check("VRAM headroom", "warn", f"only {free_gb:.1f} GB free — fine if Qwen/FLUX is loaded, otherwise close GPU-heavy apps")
except Exception as e:
    check("nvidia-smi", "fail", str(e)[:120])


class MEMSTAT(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong),
                ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong)]


m = MEMSTAT(); m.dwLength = ctypes.sizeof(MEMSTAT)
ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
ram_total, ram_free = m.ullTotalPhys / 2**30, m.ullAvailPhys / 2**30
check("system RAM", "ok" if ram_total >= 30 else "warn", f"{ram_total:.1f} GB total, {ram_free:.1f} GB free")
if ram_free < 8:
    check("free RAM", "warn", "under 8 GB free — big MoE brain + image models will swap to disk")

for drive, need in (("C:\\", 10), ("F:\\", 40)):
    free = shutil.disk_usage(drive).free / 2**30
    check(f"disk {drive}", "ok" if free >= need else "warn", f"{free:.0f} GB free")

# ---------------------------------------------------------------- everything on F:
for label, env in ENVS.items():
    check(f"{label} env on F:", "ok" if str(env).upper().startswith("F:") else "fail", str(env))
for name, files in MODELS.items():
    missing = [f.name for f in files if not f.is_file()]
    check(f"image model {name}", "warn" if missing else "ok", f"missing: {', '.join(missing)}" if missing else "ready")

# ---------------------------------------------------------------- Ollama
try:
    tags = json.load(urllib.request.urlopen("http://localhost:11434/api/tags", timeout=5))["models"]
    names = {t["name"] for t in tags}
    for need in OLLAMA_NEEDS:
        check(f"Ollama model {need}", "ok" if need in names else "fail", "" if need in names else "not pulled")
    log = Path.home() / "AppData/Local/Ollama/server.log"
    if log.is_file():
        line = next((l for l in reversed(log.read_text(encoding="utf-8", errors="ignore").splitlines()) if "OLLAMA_MODELS:" in l), "")
        on_f = "OLLAMA_MODELS:F:" in line.replace("\\\\", "\\")
        check("Ollama reads models from F:", "ok" if on_f else "fail", "" if on_f else "check Ollama app → Settings → Model location")
except Exception as e:
    check("Ollama", "fail", f"not reachable on :11434 ({str(e)[:60]})")

# ---------------------------------------------------------------- llama.cpp (MoE brain, step 1)
llama = ROOT / "llama.cpp" / "llama-server.exe"
check("llama-server (MoE brain)", "ok" if llama.is_file() else "warn", str(llama) if llama.is_file() else "not installed yet")
brains_cfg = ROOT / "data" / "brains.json"
smart_model = Path(json.loads(brains_cfg.read_text(encoding="utf-8"))["smart"]["model"]) if brains_cfg.is_file() \
    else ROOT / "models" / "llm" / "Qwen3.6-35B-A3B-UD-IQ4_XS.gguf"
size_gb = smart_model.stat().st_size / 2**30 if smart_model.is_file() else 0
check("smart brain model", "ok" if size_gb > 16 else "warn",
      f"{smart_model.name} ({size_gb:.1f} GB)" if size_gb > 16 else f"downloading or missing ({size_gb:.1f} GB so far) — fast brain is used meanwhile")

# ---------------------------------------------------------------- services
for port, name in SERVICES.items():
    with socket.socket() as s:
        s.settimeout(1)
        up = s.connect_ex(("127.0.0.1", port)) == 0
    check(f"service {name} (:{port})", "ok" if up else "warn", "" if up else "not running")

# ---------------------------------------------------------------- report
ICON = {"ok": "PASS", "warn": "WARN", "fail": "FAIL"}
for level, name, detail in results:
    print(f"[{ICON[level]}] {name}" + (f" — {detail}" if detail else ""))
fails = sum(1 for r in results if r[0] == "fail")
warns = sum(1 for r in results if r[0] == "warn")
print(f"\n{'HEALTHY' if not fails else 'BROKEN'}: {fails} failed, {warns} warnings")
sys.exit(1 if fails else 0)
