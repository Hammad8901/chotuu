"""Channel manager: reads the channel's own numbers (YouTube Studio data), finds which Shorts do well,
learns which creators/games to clip more of, and tracks progress toward monetization.

It only READS the channel's real numbers and tells the daily job where to focus. It never creates views,
likes or subscribers (fake engagement gets views removed and can get a channel demonetized or terminated).
"""
import csv
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent.parent / "data"
SNAP = DATA / "channel_stats.json"
UPLOADS = DATA / "clip_uploads.csv"

# YouTube Partner Program (2026 rules, before the 1 Feb 2027 increase for new applicants)
FAN_FUNDING_SUBS = 500
ADS_SUBS = 1000
ADS_SHORTS_VIEWS = 10_000_000
ADS_WATCH_HOURS = 4000


def refresh(max_age_min: float = 0) -> dict:
    """Pull fresh numbers from YouTube (channel + videos and watch-time/retention at the same time) and keep a
    snapshot with history. max_age_min > 0 reuses a recent snapshot instead of asking YouTube again."""
    from services import clip_daily
    from concurrent.futures import ThreadPoolExecutor
    cur = _load()
    if max_age_min and cur.get("ok") and time.time() - cur.get("t", 0) < max_age_min * 60:
        return cur
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_stats = pool.submit(clip_daily._uploader, "stats", timeout=180)
        f_an = pool.submit(clip_daily._uploader, "analytics", timeout=120)
        r, a = f_stats.result(), f_an.result()
    if not r.get("ok"):
        return r
    old = _load()
    hist = old.get("history", [])
    ch = r["channel"]
    hist.append({"t": int(time.time()), "subs": ch["subs"], "views": ch["views"], "videos": ch["videos"]})
    snap = {"ok": True, "t": int(time.time()), "channel": ch, "videos": r["videos"], "history": hist[-120:]}
    snap["analytics"] = a if a.get("ok") else {"ok": False, "error": a.get("error", "")[:200]}
    SNAP.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    return snap


def _load() -> dict:
    try:
        return json.loads(SNAP.read_text(encoding="utf-8"))
    except Exception:
        return {}


def latest() -> dict:
    return _load()


def _creator_by_video() -> dict:
    out = {}
    try:
        with open(UPLOADS, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                m = re.search(r"youtu\.be/([\w-]{11})", row.get("youtube", ""))
                if m:
                    out[m.group(1)] = row.get("creator", "")
    except Exception:
        pass
    return out


def _age_days(iso: str) -> float:
    try:
        return max(0.2, (datetime.now(timezone.utc) - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds() / 86400)
    except Exception:
        return 1.0


def ranked(snap=None) -> list:
    """Public videos best first. Score = views per day, with likes counting extra (they signal a real fit)."""
    snap = snap or _load()
    rows = []
    for v in snap.get("videos", []):
        if v["privacy"] != "public":
            continue
        age = _age_days(v["published"])
        an = (snap.get("analytics") or {}).get("videos", {}).get(v["id"], {})
        keep = 0.6 + min(an["avg_pct"], 100) / 250 if an.get("avg_pct") is not None else 1.0  # people who stay count for more
        v = dict(v, age_days=round(age, 1), avg_pct=an.get("avg_pct"), watch_min=an.get("minutes"),
                 score=round(keep * (v["views"] + 20 * v["likes"] + 30 * v["comments"]) / age, 1))
        rows.append(v)
    return sorted(rows, key=lambda x: -x["score"])


def creator_weights() -> dict:
    """creator name -> weight 0.5..2.0 from how their clips performed. Neutral (1.0) until there is real data."""
    snap = _load()
    who = _creator_by_video()
    per = {}
    for v in ranked(snap):
        if v["age_days"] < 1:  # too new to judge
            continue
        c = who.get(v["id"])
        if c:
            per.setdefault(c, []).append(v["score"])
    if len(per) < 2:
        return {}
    avg = {c: sum(x) / len(x) for c, x in per.items()}
    mean = sum(avg.values()) / len(avg) or 1
    return {c: round(min(2.0, max(0.5, a / mean)), 2) for c, a in avg.items()}


def winner_titles(n=5) -> list:
    return [v["title"] for v in ranked()[:n] if v["views"] > 0]


def tracker(snap=None) -> dict:
    snap = snap or _load()
    ch = snap.get("channel", {})
    subs, hist = ch.get("subs", 0), snap.get("history", [])
    per_day = None
    if len(hist) >= 2 and hist[-1]["t"] - hist[0]["t"] > 43200:
        per_day = (hist[-1]["subs"] - hist[0]["subs"]) / ((hist[-1]["t"] - hist[0]["t"]) / 86400)
    eta = None
    if per_day and per_day > 0:
        eta = max(0, (ADS_SUBS - subs) / per_day)
    return {"subs": subs, "views": ch.get("views", 0), "per_day": per_day, "eta_days": eta}


STRAT_LOG = DATA / "strategy_log.json"
META = DATA / "clip_meta.json"            # per uploaded video: which title style / posting hour was tried
STYLES = ["creator_first", "hook_first"]  # "Tomo | Shark chase..."  vs  "Shark chase while pulling chest | GTA 6"
HOURS = [12, 17, 21]                      # local hours tried when posting (learned from results afterwards)


def _meta() -> dict:
    try:
        return json.loads(META.read_text(encoding="utf-8"))
    except Exception:
        return {}


def record(video_id: str, **kw):
    if not video_id:
        return
    m = _meta()
    m.setdefault(video_id, {}).update(kw)
    META.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")


def _by(field, options, rows=None):
    """option -> scores of the videos (older than a day) that used it."""
    m, out = _meta(), {o: [] for o in options}
    for v in (rows if rows is not None else ranked()):
        o = m.get(v["id"], {}).get(field)
        if o in out and v["age_days"] >= 1:
            out[o].append(v["score"])
    return out


def pick(field, options) -> str:
    """Try every option until each has 3 judged videos; then use the best one 80% of the time and keep testing."""
    import random
    res = _by(field, options)
    if min(len(x) for x in res.values()) < 3:
        m = _meta()
        return min(options, key=lambda o: sum(1 for x in m.values() if x.get(field) == o))  # least-tried first
    best = max(options, key=lambda o: _avg(res[o]))
    return best if random.random() < 0.8 else random.choice([o for o in options if o != best] or [best])


def publish_slots(n: int):
    """(UTC ISO times, local hours) for n videos: the best local hours (or the trial hours while learning),
    starting 20+ minutes from now, with a few random minutes so posts don't look robotic."""
    import random
    from datetime import timedelta
    res = _by("hour", HOURS)
    order = sorted(HOURS, key=lambda h: -_avg(res[h])) if min(len(x) for x in res.values()) >= 2 else HOURS[:]
    now = datetime.now().astimezone()
    slots, day = [], 0
    while len(slots) < n and day < 6:
        for h in sorted(order):
            t0 = (now + timedelta(days=day)).replace(hour=h, minute=random.choice([0, 5, 10, 15]), second=0, microsecond=0)
            if t0 > now + timedelta(minutes=20) and len(slots) < n:
                slots.append(t0)
        day += 1
    slots.sort()
    return [s.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") for s in slots], [s.hour for s in slots]


def _secs(iso: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0) if m else 0


def _avg(xs):
    return sum(xs) / len(xs) if xs else 0


def adapt(apply=True) -> dict:
    """Rethink the plan from the channel's real condition. Small, bounded steps; every change is logged with its reason.
    Never touches privacy, quotas or anything that could look like spam (clips per video stays 2..4)."""
    from services import clip_daily
    snap = _load()
    s = clip_daily.settings()
    rows = [v for v in ranked(snap) if v["age_days"] >= 1]
    changes, why = {}, []
    if len(rows) < 6:
        phase = "explore"
        why.append(f"Only {len(rows)} public videos are old enough to judge: keep both games equal and gather data.")
    else:
        phase = "optimize"
        games = clip_daily.settings()["games"]
        per = {g: [v["score"] for v in rows if re.search(clip_daily._game_cfg(s, g)["words"], v["title"], re.I)] for g in games}
        per = {g: x for g, x in per.items() if len(x) >= 2}
        if len(per) >= 2:
            (ga, xa), (gb, xb) = sorted(per.items(), key=lambda kv: -_avg(kv[1]))[:2]
            ratio = _avg(xa) / max(_avg(xb), 0.01)
            na, nb = games[ga]["videos_per_day"], games[gb]["videos_per_day"]
            if ratio >= 1.5:
                changes[f"games.{ga}.videos_per_day"] = min(4, na + 1)
                changes[f"games.{gb}.videos_per_day"] = max(1, nb - 1)
                why.append(f"{ga} Shorts do {ratio:.1f}x better than {gb}: more {ga}, less {gb}.")
            elif ratio < 1.2:
                changes[f"games.{ga}.videos_per_day"] = changes[f"games.{gb}.videos_per_day"] = 2
                why.append("Both games perform about the same: back to an even split.")
        short = [v["score"] for v in rows if _secs(v["duration"]) < 40]
        longer = [v["score"] for v in rows if 40 <= _secs(v["duration"]) <= 60]
        if len(short) >= 3 and len(longer) >= 3:
            if _avg(short) >= 1.3 * _avg(longer):
                changes["short_seconds"] = 35
                why.append("Shorter Shorts (under 40 s) do better: aim for ~35 s.")
            elif _avg(longer) >= 1.3 * _avg(short):
                changes["short_seconds"] = 55
                why.append("Longer Shorts (40-60 s) do better: aim for ~55 s.")
        avg_views = _avg([v["views"] for v in rows])
        if len(rows) >= 10:
            if avg_views < 30 and s["clips_per_video"] > 2:
                changes["clips_per_video"] = 2
                why.append(f"Videos average only {avg_views:.0f} views: fewer, better Shorts per source video (quality over quantity).")
            elif avg_views >= 300 and s["clips_per_video"] < 4:
                changes["clips_per_video"] = s["clips_per_video"] + 1
                why.append(f"Videos average {avg_views:.0f} views: audience is responding, make one more per source video.")
        pct = [v["avg_pct"] for v in rows if v.get("avg_pct") is not None]
        if len(pct) >= 5:
            if _avg(pct) < 50 and s["short_seconds"] > 35:
                changes["short_seconds"] = changes.get("short_seconds", 35)
                why.append(f"Viewers watch only {_avg(pct):.0f}% of each Short on average: tighter, shorter Shorts (~35 s).")
            elif _avg(pct) >= 90:
                why.append(f"Viewers watch {_avg(pct):.0f}% of each Short: the cuts are holding attention.")
        for field, opts, name in (("style", STYLES, "title style"), ("hour", HOURS, "posting hour")):
            res = {o: x for o, x in _by(field, opts, rows).items() if len(x) >= 3}
            if len(res) >= 2:
                best = max(res, key=lambda o: _avg(res[o]))
                rest = [_avg(x) for o, x in res.items() if o != best]
                why.append(f"Best {name} so far: {best} ({_avg(res[best]):.0f} points/day vs {_avg(rest):.0f}).")
        if not changes:
            why.append("Nothing stands out yet: keeping the current plan.")
    applied = {}
    for k, v in changes.items():
        cur = s
        parts = k.split(".")
        for q in parts[:-1]:
            cur = cur[q]
        if cur.get(parts[-1]) != v:
            applied[k] = {"from": cur.get(parts[-1]), "to": v}
            cur[parts[-1]] = v
    if apply and applied:
        clip_daily._save(clip_daily.SETTINGS, s)
    entry = {"t": int(time.time()), "phase": phase, "changes": applied, "why": why}
    if apply:
        log = []
        try:
            log = json.loads(STRAT_LOG.read_text(encoding="utf-8"))
        except Exception:
            pass
        STRAT_LOG.write_text(json.dumps((log + [entry])[-60:], ensure_ascii=False, indent=1), encoding="utf-8")
    return entry


def render(snap=None) -> str:
    snap = snap or _load()
    if not snap.get("ok"):
        return "I haven't read the channel yet. Say `/channel refresh` (needs the YouTube sign-in)."
    ch, t = snap["channel"], tracker(snap)
    vids = snap["videos"]
    pub = [v for v in vids if v["privacy"] == "public"]
    priv = len(vids) - len(pub)
    when = datetime.fromtimestamp(snap["t"]).strftime("%Y-%m-%d %H:%M")
    L = [f"## Channel report: {ch['title']}", f"*Numbers read from YouTube at {when}.*", "",
         "### Summary",
         f"- **{ch['subs']:,}** subscribers{' (hidden)' if ch.get('subs_hidden') else ''}, **{ch['views']:,}** total views, "
         f"**{len(vids)}** videos ({len(pub)} public, {priv} private)."]
    if t["per_day"] is not None:
        L.append(f"- Growth: {t['per_day']:+.1f} subscribers/day over the tracked period.")
    L += ["", "### Progress toward monetization",
          f"- Fan funding & channel perks: {min(100, ch['subs'] * 100 // FAN_FUNDING_SUBS)}% ({ch['subs']}/{FAN_FUNDING_SUBS} subscribers).",
          f"- Ad revenue: {min(100, ch['subs'] * 100 // ADS_SUBS)}% of the subscriber goal ({ch['subs']}/{ADS_SUBS}), "
          f"**plus** 4,000 public watch hours **or** 10M Shorts views in the last 90 days."]
    if t["eta_days"] is not None:
        L.append(f"- At the current pace, 1,000 subscribers in about **{t['eta_days']:.0f} days**.")
    else:
        L.append("- Not enough history yet for a time estimate (needs a day or two of readings).")
    an = snap.get("analytics") or {}
    at = L.index("### Progress toward monetization") + 3
    if an.get("ok"):
        L.insert(at, f"- Last {an['days']} days: **{an['watch_hours']:,} watch hours** (goal 4,000), **{an['views']:,} views** "
                     f"(Shorts goal 10M), {an['subs_gained']} subscribers gained.")
    else:
        L.insert(at, "- Watch hours and retention aren't connected yet: run `youtube_upload.py auth-analytics` once "
                     "(and turn on the *YouTube Analytics API* in your Google Cloud project).")
    top = ranked(snap)[:5]
    L += ["", "### Best performers"]
    if top:
        who = _creator_by_video()
        for v in top:
            L.append(f"- **{v['title']}**: {v['views']:,} views, {v['likes']:,} likes, {v['comments']} comments "
                     f"({v['age_days']} days old)"
                     f"{', watched ' + str(round(v['avg_pct'])) + '%' if v.get('avg_pct') is not None else ''}"
                     f"{' · ' + who[v['id']] if v['id'] in who else ''}")
    else:
        L.append("- No public videos with data yet.")
    w = creator_weights()
    L += ["", "### What I'm doing with it"]
    if w:
        best = sorted(w.items(), key=lambda x: -x[1])
        L.append("- Clip more from: " + ", ".join(f"{c} (x{x})" for c, x in best[:3]) + ".")
        L.append("- Clip less from: " + ", ".join(f"{c} (x{x})" for c, x in best[::-1][:2] if x < 1) + "." if best[-1][1] < 1 else "- Nobody is under-performing yet.")
    else:
        L.append("- Not enough public videos older than a day to compare creators yet; the daily job keeps its normal order.")
    if priv:
        L.append(f"- {priv} video(s) are still private: they get no views until published.")
    try:
        log = json.loads(STRAT_LOG.read_text(encoding="utf-8"))
    except Exception:
        log = []
    if log:
        e = log[-1]
        L += ["", f"### Strategy now: {e['phase']}"] + [f"- {x}" for x in e["why"]]
        L += [f"- Changed {k}: {v['from']} → {v['to']}" for k, v in e["changes"].items()]
    L += ["", "### What you can do (all legitimate)",
          "- Keep posting daily; consistency matters more than any single video.",
          "- Add a short original voice reaction to some Shorts (the best protection against the reused-content review).",
          "- Share the Shorts yourself in GTA/Cyberpunk communities where it's allowed, and cross-post to TikTok/Reels.",
          "- Reply to comments in the first hour; ask permission from creators (they sometimes reshare).",
          "- I will **not** create fake views or likes: they get removed and risk demonetization."]
    return "\n".join(L)
