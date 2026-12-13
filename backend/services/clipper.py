"""Bridge to the optional Auto-Clipper project (F:\\gta6-clipper): turns a video / stream VOD (URL) or a video file
into vertical Shorts/Reels clips with word-by-word subtitles. Runs the clipper in its own Python (its venv),
then copies the finished clips into Chotuu's outputs so they play right in the chat.

Settings for the clips themselves (style, subtitle font/colours, quality) live in F:\\gta6-clipper\\config.yaml."""

import json
import logging
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from services import butler_tools as bt

logger = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent.parent
OUTPUTS = ROOT / "data" / "outputs"
TIMEOUT = 45 * 60


def folder() -> Path:
    return Path(bt.config().get("clipper_folder") or r"F:\gta6-clipper")


def available() -> str:
    """'' if ready, else why not"""
    f = folder()
    if not (f / "main.py").is_file():
        return f"the clipper isn't at {f} (set \"clipper_folder\" in data/butler.json)"
    if not (f / "venv" / "Scripts" / "python.exe").is_file():
        return f"the clipper's Python (venv) is missing in {f}"
    if not shutil.which("ffmpeg"):
        return "ffmpeg isn't installed"
    return ""


def make_clips(source: str, count: int = 3, title: str = "", mode: str = "", length: int = 0,
               streamer: str = "", fmt: str = "", seconds: int = 0, quality: str = "") -> dict:
    """fmt: "long" (16:9, 3-7 min, default in the clipper config) or "shorts" (9:16, max 3 min)"""
    reason = available()
    if reason:
        raise RuntimeError(f"Can't clip: {reason}")
    f = folder()
    py = f / "venv" / "Scripts" / "python.exe"
    source = str(source).strip().strip('"')
    if source.startswith(("http://", "https://")):
        cmd = [str(py), "main.py", "vod", source, "--max", str(max(1, min(int(count or 3), 12)))]
        if length:
            cmd += ["--length", str(int(length))]
        if title and not re.fullmatch(r"(?i)\W*(shorts?|reels?|clips?|tiktoks?|video)(\W+(shorts?|reels?|clips?|tiktoks?))*\W*", title):
            cmd += ["--title", title[:80]]  # otherwise the video's own title is used (better hook)
    else:
        path = bt.resolve(source, must_exist=True)
        cmd = [str(py), "main.py", "render", str(path), "--title", (title or path.stem)[:80],
               "--streamer", streamer or "local"]
    if mode in ("center", "blur", "stack"):
        cmd += ["--mode", mode]
    if cmd[2] == "vod" and fmt in ("long", "shorts"):
        cmd += ["--format", fmt]
    if cmd[2] == "vod" and seconds:
        cmd += ["--seconds", str(int(seconds))]
    if cmd[2] == "vod" and quality in ("small", "upload", "high", "max"):
        cmd += ["--quality", quality]

    # every run writes into its OWN folder, so it can never pick up another run's (or a test's) videos
    run_dir = f"out/run_{time.strftime('%Y%m%d-%H%M%S')}_{uuid.uuid4().hex[:4]}"
    cmd += ["--out", run_dir]
    # the clipper calls `yt-dlp` by name: put its venv's Scripts folder (where yt-dlp.exe lives) first on PATH
    env = {**os.environ, "TMP": str(ROOT / ".tmp"), "TEMP": str(ROOT / ".tmp"), "PYTHONIOENCODING": "utf-8",
           "PATH": str(f / "venv" / "Scripts") + os.pathsep + os.environ.get("PATH", "")}
    logger.info(f"🎬 Clipper: {' '.join(cmd[1:])}")
    from services import procguard  # the clipper (and its yt-dlp/ffmpeg) stops if Chotuu stops
    r = procguard.run(cmd, cwd=str(f), timeout=TIMEOUT, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
    log_tail = "\n".join(l for l in (r.stdout + r.stderr).splitlines() if "Warning" not in l)[-1500:]

    made = sorted((f / run_dir).glob("*.mp4"), key=lambda p: p.name)
    analysis = {}  # what the clipper considered and decided (moments kept / rejected, with reasons)
    for a in (f / run_dir).glob("analysis_*.json"):
        try:
            analysis = json.loads(a.read_text(encoding="utf-8"))
        except ValueError:
            pass
    if not made:
        err = RuntimeError("no Short was good enough" if analysis.get("moments") else f"The clipper made no clips. Its log:\n{log_tail}")
        err.analysis = analysis
        raise err
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    clips = []
    for p in made:
        meta = {}
        side = p.with_name(p.name + ".json")
        if side.is_file():
            try:
                meta = json.loads(side.read_text(encoding="utf-8"))
            except ValueError:
                pass
        name = f"clip_{uuid.uuid4().hex[:6]}_{p.name}"
        shutil.copy2(p, OUTPUTS / name)
        clips.append({"file": name, "original": str(p), "title": meta.get("title", p.stem),
                      "streamer": meta.get("streamer", ""), "source": meta.get("url", source),
                      "seconds": meta.get("seconds"), "start": meta.get("start"), "mb": round(p.stat().st_size / 1e6, 1)})
    return {"clips": clips, "folder": str(f / run_dir), "analysis": analysis}
