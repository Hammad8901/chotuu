"""Daily clips: every day, take the newest streams/videos of the creators YOU approved (who allow clipping),
cut the most exciting 3-7 minute stretches with subtitles, upload them to your channel and credit the creator.

Files (all in F:\\local_ai_system\\data):
  clip_creators.json   creators: pending (found, waiting for your OK) / approved / rejected, with proof links
  clip_daily.json      settings (see DEFAULTS)
  clip_state.json      videos already clipped (never clipped twice)
  clip_uploads.csv     everything uploaded: date, creator, source, YouTube link, privacy
YouTube sign-in: F:\\gta6-clipper\\youtube_upload.py (one-time `auth`)."""

import csv
import datetime
import json
import logging
import os
import re
import subprocess
from pathlib import Path

from services import clipper

logger = logging.getLogger(__name__)

DATA = Path(__file__).parent.parent.parent / "data"
CREATORS = DATA / "clip_creators.json"
SETTINGS = DATA / "clip_daily.json"
STATE = DATA / "clip_state.json"
UPLOADS = DATA / "clip_uploads.csv"
DEFAULTS = {
    "channel": "",                 # your YouTube channel URL (data/clip_daily.json)
    "game": "GTA 6",               # default game for creators without one
    # per game: how many approved creators to aim for, videos clipped per day, title words, tags
    "games": {
        "GTA 6": {"target": 15, "videos_per_day": 2, "words": "gta|grand theft|vice city",
                  "tags": ["GTA 6", "GTA VI", "Grand Theft Auto VI", "GTA 6 gameplay", "GTA 6 funny moments", "gaming"]},
        "Cyberpunk 2077": {"target": 7, "videos_per_day": 2, "words": "cyberpunk|night city|phantom liberty|edgerunners",
                           "tags": ["Cyberpunk 2077", "Cyberpunk", "Night City", "Cyberpunk 2077 gameplay", "gaming"]},
    },
    "videos_per_day": 3,           # (older single-game setting, unused when "games" is present)
    "format": "shorts",            # shorts = vertical Shorts (default) | long = 16:9 videos of 3-7 min
    "short_seconds": 45,           # length of each Short (up to 180 allowed; 30-60 s works best)
    "clips_per_video": 3,          # Shorts made from each source video (YouTube's upload limit is ~6/day in total)
    "seconds": 300,                # length of each long video when format = long (180-420)
    "quality": "upload",           # upload = ~550 MB per 5 min (fast uploads, YouTube re-encodes anyway) | high | max
    "max_uploads_per_day": 6,      # YouTube's default API quota allows about 6 uploads a day
    "privacy": "private",          # private = waits for your "Publish all" | public = goes live directly
    "max_age_hours": 120,          # only videos/streams from the last 5 days
    "min_source_minutes": 10,      # skip short videos (we make 3-7 min ones)
    "tags": ["GTA 6", "GTA VI", "Grand Theft Auto VI", "GTA 6 gameplay", "GTA 6 funny moments", "gaming"],
}


def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(path: Path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def settings() -> dict:
    s = {**DEFAULTS, **_load(SETTINGS, {})}
    if not SETTINGS.exists():
        _save(SETTINGS, s)
    return s


# ---------------- creators
def creators() -> list:
    return _load(CREATORS, [])


def _norm(url: str) -> str:
    url = url.strip().rstrip("/")
    for tail in ("/videos", "/streams", "/featured", "/shorts", "/live"):
        if url.endswith(tail):
            url = url[: -len(tail)]
    return url


def add_creator(name: str, channel_url: str, proof_url: str = "", notes: str = "", game: str = "") -> str:
    url = _norm(channel_url)
    if not re.match(r"https?://(www\.)?(youtube\.com/(@|channel/|c/)|twitch\.tv/)", url):
        raise ValueError("channel_url must be a YouTube channel (youtube.com/@name) or a Twitch channel")
    items = creators()
    for c in items:
        if _norm(c["channel_url"]).lower() == url.lower():
            return f"{c['name']} is already on the list ({c['status']})"
    items.append({"name": name.strip()[:60], "channel_url": url, "proof_url": proof_url.strip(), "notes": notes[:400],
                  "game": game or settings()["game"],
                  "status": "pending", "added": datetime.date.today().isoformat()})
    _save(CREATORS, items)
    return f"added {name} as pending (the user approves before anything is clipped)"


def set_status(urls: list, status: str):
    wanted = {_norm(u).lower() for u in urls}
    items = creators()
    for c in items:
        if _norm(c["channel_url"]).lower() in wanted:
            c["status"] = status
    _save(CREATORS, items)


def approval_card(pending: list) -> dict:
    """Card for the user: tick the creators that may be clipped (re-uses the Autopilot permissions card)"""
    return {
        "plan": [f"Found {len(pending)} creator(s) who seem to allow clipping. Tick the ones you're happy to clip "
                 "and upload every day. Check the proof link if unsure."],
        "permissions": [{"id": c["channel_url"], "label": f"[{c.get('game', 'GTA 6')}] {c['name']} — {c.get('notes', '')[:120]}"
                         + (f"  (proof: {c['proof_url']})" if c.get("proof_url") else "  (no proof link)"),
                         "checked": False, "suggested": bool(c.get("proof_url"))} for c in pending],
        "questions": [],
        "never": "Only ticked creators are ever clipped. Unticked ones are marked 'rejected'.",
        "button": "Approve ticked creators",
    }


# ---------------- finding new videos
def _yt_dlp():
    return str(clipper.folder() / "venv" / "Scripts" / "yt-dlp.exe")


def recent_videos(channel_url: str, s: dict) -> list:
    """Newest videos + past streams of a channel with date/length/views (skips ones too old/short/live)"""
    out = []
    for tab in ("/streams", "/videos"):
        try:
            r = subprocess.run([_yt_dlp(), _norm(channel_url) + tab, "--playlist-end", "4", "--skip-download",
                                "--no-warnings", "--js-runtimes", "node", "--encoding", "utf-8", "--print",
                                "%(id)s|%(upload_date)s|%(duration)s|%(view_count)s|%(live_status)s|%(webpage_url)s|%(width)s|%(height)s|%(title)s"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=100,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:
            continue
        for line in r.stdout.splitlines():
            parts = line.split("|", 8)
            if len(parts) < 9:
                continue
            vid, date, dur, views, live, url, width, height, title = parts
            short_side = min(int(width), int(height)) if width.isdigit() and height.isdigit() else None
            out.append({"id": vid, "date": date, "minutes": round(float(dur) / 60, 1) if dur not in ("NA", "") else None,
                        "views": int(views) if views.isdigit() else 0, "live": live, "url": url, "title": title,
                        "short_side": short_side})
    cutoff = (datetime.datetime.now() - datetime.timedelta(hours=s["max_age_hours"])).strftime("%Y%m%d")
    seen, fresh = set(), []
    for v in out:
        if v["id"] in seen or v["live"] in ("is_live", "is_upcoming"):
            continue  # a stream still running is clipped once it's finished (its full replay is better)
        seen.add(v["id"])
        if v["date"] != "NA" and v["date"] < cutoff:
            continue
        if v["minutes"] is not None and v["minutes"] < s["min_source_minutes"]:
            continue
        if v.get("short_side") is not None and v["short_side"] < 1070:
            continue  # below 1080p: it would make a blurry Short, so skip it
        fresh.append(v)
    return fresh


# ---------------- uploading
def _uploader(*args, timeout=3600) -> dict:
    py = clipper.folder() / "venv" / "Scripts" / "python.exe"
    from services import procguard
    r = procguard.run([str(py), "youtube_upload.py", *args], cwd=str(clipper.folder()), timeout=timeout,
                      creationflags=subprocess.CREATE_NO_WINDOW, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    lines = [l for l in r.stdout.splitlines() if l.strip().startswith("{")]
    try:
        return json.loads(lines[-1]) if lines else {"ok": False, "error": (r.stderr or r.stdout)[-400:]}
    except ValueError:
        return {"ok": False, "error": r.stdout[-400:]}


def youtube_status() -> dict:
    if not (DATA / "youtube" / "token.json").exists():
        return {"ok": False, "error": "YouTube isn't connected yet (one-time sign-in needed)"}
    return _uploader("channel", timeout=60)


def _title(source_title: str, creator: str, part: int, total: int, game: str, shorts: bool = True, numbered: bool = True,
           style: str = "creator_first") -> str:
    t = re.sub(r"^[^\w#]+", "", source_title)
    t = re.sub(r"\s*\d{4}-\d{2}-\d{2}( \d{2}:\d{2})?$", "", t)      # live-stream timestamps
    t = re.sub(r"(?i)\b(live|🔴|!\w+)\b", "", t).strip(" -|:")
    t = re.sub(r"\s{2,}", " ", t)
    suffix = f" (Part {part})" if total > 1 and numbered else ""
    title = f"{t}{suffix}" if style == "hook_first" else f"{creator} | {t}{suffix}"
    if game.lower() not in title.lower():
        title += f" | {game}"
    if shorts:  # "#Shorts" in the title helps YouTube file it under Shorts
        return title[:91].rstrip(" |-") + " #Shorts"
    return title[:100]


def _description(creator: str, source_url: str, start: float, s: dict) -> str:
    at = f"&t={int(start)}s" if start and "youtube" in source_url and "?" in source_url else ""
    return (f"Highlights from {creator}'s {s['game']} stream, with subtitles.\n\n"
            f"🎥 Full stream / original: {source_url}{at}\n"
            f"👉 Go support {creator} and watch them live!\n\n"
            f"All gameplay and stream footage belongs to {creator}; clipped with permission under their clipping policy.\n\n"
            f"#{re.sub(r'[^A-Za-z0-9]', '', s['game'])} #{re.sub(r'[^A-Za-z0-9]', '', creator)} #gaming #Shorts")


def _log_upload(row: dict):
    new = not UPLOADS.exists()
    with open(UPLOADS, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["date", "creator", "title", "source", "youtube", "privacy", "file"])
        if new:
            w.writeheader()
        w.writerow(row)


def uploads_today() -> int:
    if not UPLOADS.exists():
        return 0
    today = datetime.date.today().isoformat()
    with open(UPLOADS, encoding="utf-8-sig") as f:
        return sum(1 for r in csv.DictReader(f) if r.get("date") == today)


# ---------------- the daily run
def _game_cfg(s: dict, game: str) -> dict:
    g = (s.get("games") or {}).get(game) or {}
    return {"target": g.get("target", 10), "videos_per_day": g.get("videos_per_day", 2),
            "words": g.get("words", re.escape(game)), "tags": g.get("tags", s["tags"])}


TIMING = DATA / "clip_timing.json"
STAGES = ["Checking creators", "Making Shorts", "Uploading", "Publishing"]


def run_once(progress=lambda msg, info=None: None) -> dict:
    """One full day's work. Returns a report: made clips, uploads, skipped reasons.
    progress(msg, info) is called as it goes; info carries stage, counts and a time estimate (learned from past runs)."""
    import time as _time
    s = settings()
    timing = _load(TIMING, {"video_min": 12.0, "upload_min": 1.6})  # minutes; refined after every real step
    info = {"stages": STAGES, "stage": 0, "videos_total": 0, "videos_done": 0, "clips_made": 0,
            "uploads_done": 0, "uploads_planned": 0, "eta_min": None, "uploading": True}
    cur = {"video_t0": None}

    def eta():
        if not info["videos_total"]:
            return None
        left = info["videos_total"] - info["videos_done"]
        spent = (_time.time() - cur["video_t0"]) / 60 if cur["video_t0"] else 0
        minutes = 0.0
        if left > 0:  # videos still to make (the one in progress counts for what is left of its usual time)
            minutes += max(1.0, timing["video_min"] - spent) + (left - 1) * timing["video_min"]
        if info["uploading"]:
            future_clips = max(0, left - (1 if cur["video_t0"] else 0)) * s["clips_per_video"] * 0.7
            minutes += max(0, info["clips_made"] - info["uploads_done"] + future_clips) * timing["upload_min"]
        return round(minutes)

    def P(msg, stage=None, **kw):
        if stage is not None:
            info["stage"] = stage
        info.update(kw)
        info["eta_min"] = eta()
        try:
            progress(msg, dict(info))
        except TypeError:  # an older caller that takes only the message
            progress(msg)
    approved = [c for c in creators() if c["status"] == "approved"]
    try:  # the channel manager: read real results, clip more from the creators whose Shorts do best
        from services import channel_manager
        channel_manager.refresh(max_age_min=10)
        channel_manager.adapt()
        s = settings()
        w = channel_manager.creator_weights()
        approved.sort(key=lambda c: -w.get(c["name"], 1.0))
    except Exception as e:
        logger.warning(f"Channel check skipped: {str(e)[:100]}")
    report = {"clips": [], "uploads": [], "notes": []}
    if not approved:
        report["notes"].append("No approved creators yet: nothing to clip.")
        return report
    state = _load(STATE, {"done": []})
    done = set(state["done"])

    report["videos"] = []  # one record per source video: what happened and why (turned into the written report)
    report["meta"] = {"started": _time.time(), "creators": len(approved), "found": 0, "picked": 0,
                      "eta_first": None, "uploading": False, "budget_start": 0, "budget_left": 0}
    P(f"Checking {len(approved)} creators for new videos…")
    candidates = []
    from concurrent.futures import ThreadPoolExecutor

    def scan(c):
        try:
            return c, recent_videos(c["channel_url"], s)
        except Exception as e:
            logger.warning(f"⚠ï¸  Couldn't check {c['name']}: {e}")
            return c, []
    with ThreadPoolExecutor(max_workers=6) as pool:  # all creators checked at the same time
        scanned = list(pool.map(scan, approved))
    for c, videos in scanned:
        game = c.get("game") or s["game"]
        words = re.compile(_game_cfg(s, game)["words"], re.I)
        for v in videos:
            # only streams/videos actually about this game (variety streamers play many games)
            if v["id"] not in done and words.search(v["title"]):
                candidates.append({**v, "creator": c["name"], "game": game})
    report["meta"]["found"] = len(candidates)
    P(f"Found {len(candidates)} new video(s) from {len(approved)} creators", stage=0)
    candidates.sort(key=lambda v: v["views"], reverse=True)
    picks, per_creator, per_game = [], {}, {}
    for v in candidates:  # best first, one per creator, up to videos_per_day per game
        if per_creator.get(v["creator"]) or per_game.get(v["game"], 0) >= _game_cfg(s, v["game"])["videos_per_day"]:
            continue
        picks.append(v)
        per_creator[v["creator"]] = 1
        per_game[v["game"]] = per_game.get(v["game"], 0) + 1
    if not picks:
        report["notes"].append("No new videos from your creators in the last "
                               f"{s['max_age_hours']} hours.")
        return report

    yt_ok = youtube_status().get("ok")
    if not yt_ok:
        report["notes"].append("YouTube isn't connected, so clips were made but NOT uploaded (see Module 13 to connect).")
    budget = max(0, s["max_uploads_per_day"] - uploads_today())

    info["uploading"] = bool(yt_ok and budget > 0)
    info["videos_total"] = len(picks)
    report["meta"].update(picked=len(picks), uploading=info["uploading"], budget_start=budget, budget_left=budget,
                          eta_first=eta())
    P(f"Plan: {len(picks)} video(s) to turn into Shorts" + (f", up to {budget} upload(s) allowed today" if yt_ok else ""), stage=1)

    for v in picks:
        cur["video_t0"] = _time.time()
        P(f"Making Shorts from {v['creator']}: {v['title'][:60]}…")
        try:
            shorts = s.get("format", "shorts") == "shorts"
            res = clipper.make_clips(v["url"], count=s["clips_per_video"], streamer=v["creator"],
                                     fmt="shorts" if shorts else "long",
                                     seconds=s.get("short_seconds", 45) if shorts else s["seconds"],
                                     quality=s.get("quality", "upload"))
        except Exception as e:
            analysis = getattr(e, "analysis", None) or {}
            vrec = {"creator": v["creator"], "title": v["title"], "url": v["url"], "game": v["game"], "clips": [],
                    "minutes": round((_time.time() - cur["video_t0"]) / 60, 1), "analysis": analysis}
            if analysis.get("moments"):  # it WAS analysed: nothing was good enough. That's a result, not an error
                vrec["status"] = "nothing_good"
                done.add(v["id"])
                _save(STATE, {"done": sorted(done)[-2000:]})
                P(f"{v['creator']}: looked at it, but no moment was good enough for a Short")
            else:
                vrec["status"] = "failed"
                vrec["error"] = str(e)[:300]
                report["notes"].append(f"{v['creator']}: couldn't make Shorts ({str(e)[:160]})")
                P(f"{v['creator']}: couldn't make Shorts ({str(e)[:90]})")
            report["videos"].append(vrec)
            info["videos_done"] += 1
            cur["video_t0"] = None
            continue
        took = (_time.time() - cur["video_t0"]) / 60
        timing["video_min"] = round(0.6 * timing["video_min"] + 0.4 * took, 2)
        cur["video_t0"] = None
        info["videos_done"] += 1
        info["clips_made"] += len(res["clips"])
        P(f"Made {len(res['clips'])} Short(s) from {v['creator']}" + ("" if res["clips"] else " (no moment was good enough)"), stage=2 if res["clips"] else 1)
        done.add(v["id"])
        _save(STATE, {"done": sorted(done)[-2000:]})
        total = len(res["clips"])
        vrec = {"creator": v["creator"], "title": v["title"], "url": v["url"], "game": v["game"], "status": "made",
                "minutes": round(took, 1),
                "analysis": res.get("analysis") or {}, "clips": []}
        report["videos"].append(vrec)
        for i, clip in enumerate(res["clips"], 1):
            try:
                from services import channel_manager as _cm
                style = _cm.pick("style", _cm.STYLES)
            except Exception:
                style = "creator_first"
            clip = {**clip, "creator": v["creator"], "source": v["url"], "style": style,
                    "yt_title": _title(clip.get("title") or v["title"], v["creator"], i, total, v["game"], s.get("format", "shorts") == "shorts", numbered=total > 1 and clip.get("title") in (None, "", v["title"]), style=style)}
            report["clips"].append(clip)
            vrec["clips"].append(clip)
            if not yt_ok or budget <= 0:
                continue
            P(f"Uploading: {clip['yt_title'][:70]}…")
            _u0 = _time.time()
            r = _uploader("upload", clip["original"], "--title", clip["yt_title"], "--description",
                          _description(v["creator"], v["url"], clip.get("start") or 0, {**s, "game": v["game"]}),
                          "--tags", ",".join(_game_cfg(s, v["game"])["tags"] + [v["creator"]]), "--privacy", s["privacy"])
            if r.get("ok"):
                timing["upload_min"] = round(0.6 * timing["upload_min"] + 0.4 * (_time.time() - _u0) / 60, 2)
                info["uploads_done"] += 1
                P(f"Uploaded ({info['uploads_done']}/{info['clips_made']}): {clip['yt_title'][:60]}", stage=2)
                budget -= 1
                report["meta"]["budget_left"] = budget
                clip["yt_url"], clip["yt_id"] = r.get("url"), r.get("video_id")
                try:
                    from services import channel_manager as _cm
                    _cm.record(r.get("video_id"), style=style, game=v["game"], creator=v["creator"])
                except Exception:
                    pass
                report["uploads"].append({**r, "title": clip["yt_title"], "creator": v["creator"]})
                _log_upload({"date": datetime.date.today().isoformat(), "creator": v["creator"],
                             "title": clip["yt_title"], "source": v["url"], "youtube": r["url"],
                             "privacy": s["privacy"], "file": clip["original"]})
            else:
                report["notes"].append(f"Upload failed: {r.get('error', '')[:200]}")
                if "limit" in r.get("error", "").lower():
                    budget = 0
        if budget <= 0 and yt_ok:
            report["notes"].append(f"Reached today's upload limit ({s['max_uploads_per_day']}); the rest stay on disk.")
    _save(TIMING, timing)
    report["meta"].update(finished=_time.time(), budget_left=budget)
    P("All videos processed", stage=3)
    return report


def publish(video_ids: list, schedule: bool = True) -> dict:
    """Publish approved videos spread over the best posting hours (learned from results) instead of all at once."""
    if not video_ids:
        return {"ok": True, "published": []}
    if schedule:
        try:
            from services import channel_manager as _cm
            slots, hours = _cm.publish_slots(len(video_ids))
            r = _uploader("publish", *video_ids, "--at", ",".join(slots), timeout=300)
            if r.get("ok"):
                for vid, h in zip(video_ids, hours):
                    _cm.record(vid, hour=h)
                r["scheduled"] = list(zip(slots, hours))
                return r
        except Exception as e:
            logger.warning(f"Scheduling failed, publishing now: {str(e)[:100]}")
    return _uploader("publish", *video_ids, timeout=300)
