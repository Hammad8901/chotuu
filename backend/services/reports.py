"""Written reports for Chotuu's jobs, in plain language.

Every daily-clips run ends with a report like:
  Summary → What it did → The Shorts (with links) → What it skipped and why → Problems → Where things stand → What you need to do
It is saved in data/reports/ and shown in the run's chat. You can ask for it any time: type /report, or say "report",
"status", "how is it going", "what happened". While a job is still running you get a live progress report instead."""

import csv
import datetime
import time
from pathlib import Path

DATA = Path(__file__).parent.parent.parent / "data"
REPORTS = DATA / "reports"


def _mmss(sec) -> str:
    sec = int(sec or 0)
    return f"{sec // 60}:{sec % 60:02d}"


def _mins(m) -> str:
    m = float(m or 0)
    return "under a minute" if m < 1 else (f"{round(m)} min" if m < 60 else f"{int(m // 60)} h {round(m % 60)} min")


def _plural(n, word, many=None) -> str:
    return f"{n} {word if n == 1 else (many or word + 's')}"


def render(report: dict, s: dict, publish: str = "") -> tuple:
    """(full markdown report, one-line summary for the phone) for a finished daily-clips run"""
    meta = report.get("meta", {})
    videos = report.get("videos", [])
    clips = report.get("clips", [])
    uploads = report.get("uploads", [])
    notes = report.get("notes", [])
    now = datetime.datetime.now()
    took = ((meta.get("finished") or time.time()) - meta.get("started", time.time())) / 60
    est = meta.get("eta_first")
    private = s.get("privacy", "private") != "public"
    g = lambda *a: "\n".join(a)

    summary = (f"Made {_plural(len(clips), 'Short')} from {_plural(len(videos), 'video')}, "
               f"uploaded {len(uploads)}{' (private)' if private and uploads else ''}. Took {_mins(took)}.")
    if not clips:
        summary = "No Shorts today: " + (notes[0] if notes else "nothing good enough was found.")

    out = [f"# Daily clips report: {now.strftime('%A %d %B, %H:%M')}", "", f"**Summary:** {summary}", ""]

    # ---- what it did
    out += ["## What it did"]
    out += [f"- Checked **{meta.get('creators', 0)}** approved creators and found **{meta.get('found', 0)}** new video(s) about "
            f"{'/'.join(sorted({v.get('game', s['game']) for v in videos})) or s['game']} (last {s['max_age_hours']} hours, 1080p or better).",
            f"- Picked **{meta.get('picked', 0)}** to work on (best first, one per creator, within today's limit)."]
    for v in videos:
        a = v.get("analysis") or {}
        moments = a.get("moments") or []
        kept = sum(1 for m in moments if m.get("outcome") == "kept")
        line = f"- **{v['creator']}**: \"{v['title'][:70]}\" took {_mins(v.get('minutes'))}"
        if v["status"] == "failed":
            line += f", but it **failed**: {v.get('error', 'unknown error')[:120]}"
        elif v["status"] == "nothing_good":
            line += f". It looked at {_plural(a.get('loud_moments', len(moments)), 'loud moment')} and none made a good Short."
        else:
            line += (f". Listened to {_plural(a.get('loud_moments', len(moments)), 'loud moment')}, "
                     f"kept {kept}, made {_plural(len(v['clips']), 'Short')}.")
        out.append(line)
    out.append("")

    # ---- the shorts
    if clips:
        out += ["## The Shorts"]
        n = 0
        for v in videos:
            kept = {m.get("title"): m for m in (v.get("analysis") or {}).get("moments", []) if m.get("outcome") == "kept"}
            for c in v.get("clips", []):
                n += 1
                m = kept.get(c.get("title")) or {}
                score = f", rated **{m['score']:g}/10**" if m.get("score") is not None and m.get("ai") else ""
                link = f" [watch on YouTube{' (private)' if private else ''}]({c['yt_url']})" if c.get("yt_url") else " (not uploaded)"
                out.append(f"{n}. **{c.get('yt_title') or c.get('title')}**: {v['creator']}, {round(c.get('seconds') or m.get('length') or 0)} s"
                           f"{score}, {c.get('mb', 0):g} MB.{link}")
                if m.get("why"):
                    out.append(f"   - Why it was chosen: {m['why'][:200]}")
        out.append("")

    # ---- what was skipped
    skipped = []
    for v in videos:
        for m in (v.get("analysis") or {}).get("moments", []):
            if m.get("outcome") in ("skipped", "rejected"):
                what = f"{v['creator']} at {_mmss(m.get('at'))}"
                if m["outcome"] == "rejected":
                    skipped.append(f"- {what}: **rejected**, rated {m.get('score'):g}/10" + (f" (\"{m['title']}\")" if m.get("title") else "") + f". {str(m.get('why', ''))[:170]}")
                else:
                    skipped.append(f"- {what}: **skipped**, {m.get('why', '')}")
    if skipped:
        out += ["## What it left out, and why", *skipped[:14], ("- ...and " + str(len(skipped) - 14) + " more.") if len(skipped) > 14 else "",
                "*It would rather make fewer good Shorts than random ones. To make it pickier or less picky, change `shorts.min_score` in `F:\\gta6-clipper\\config.yaml` (now "
                + str(6) + ").*", ""]

    # ---- problems
    problems = [n for n in notes if n]
    if problems:
        out += ["## Problems", *[f"- {p}" for p in problems], ""]

    # ---- where things stand
    out += ["## Where things stand"]
    if uploads:
        out.append(f"- **{len(uploads)}** Short(s) are on **your channel** as **{'private' if private else 'public'}**."
                   + (f" {publish}" if publish else ""))
    elif clips:
        out.append("- The Shorts are saved in `F:\\gta6-clipper\\out` but were **not uploaded**" + ("." if meta.get("uploading") else " (YouTube isn't connected, or today's limit was reached)."))
    if meta.get("budget_start"):
        used = meta["budget_start"] - meta.get("budget_left", 0)
        out.append(f"- Today's YouTube upload limit: **{used} of {s.get('max_uploads_per_day', 6)}** used by this run.")
    if est is not None:
        out.append(f"- Time: **{_mins(took)}** (estimated {_mins(est)} at the start).")
    out.append("")

    # ---- what the user needs to do
    todo = []
    if uploads and private:
        todo.append("**Watch the first Shorts** (links above) and check the start, end and subtitles. You're the judge of whether the moments are good.")
        todo.append("Tap **Allow** on the \"Publish?\" card (also pinged to your phone) to make them public, or leave them private.")
    if any(v["status"] == "failed" for v in videos):
        todo.append("Look at the failed video(s) above. Ask me \"what went wrong with <creator>?\" and I'll check the log.")
    if not clips and meta.get("picked"):
        todo.append("Nothing needed. If you want more Shorts per day, lower `shorts.min_score` a little.")
    if todo:
        out += ["## What you need to do", *[f"{i}. {t}" for i, t in enumerate(todo, 1)], ""]

    return "\n".join(x for x in out if x is not None), summary


def save(text: str, kind: str = "daily-clips") -> Path:
    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / f"{datetime.datetime.now().strftime('%Y-%m-%d_%H%M')}_{kind}.md"
    path.write_text(text, encoding="utf-8")
    return path


def latest() -> str:
    files = sorted(REPORTS.glob("*.md"), key=lambda p: p.stat().st_mtime) if REPORTS.exists() else []
    return files[-1].read_text(encoding="utf-8") if files else ""


def _uploads_today() -> list:
    f = DATA / "clip_uploads.csv"
    if not f.exists():
        return []
    today = datetime.date.today().isoformat()
    with open(f, encoding="utf-8-sig") as fh:
        return [r for r in csv.DictReader(fh) if r.get("date") == today]


def live(run: dict, s: dict) -> str:
    """Progress report for a job that is running right now"""
    info = run.get("info") or {}
    elapsed = (time.time() - run.get("started", time.time())) / 60
    eta = info.get("eta_min")
    eta_at = run.get("eta_at")
    if eta is not None and eta_at:
        eta = max(0.0, eta - (time.time() - eta_at) / 60)
    log = run.get("log") or []
    stages = info.get("stages") or []
    out = [f"# Progress report: {run.get('task', 'task')}", "",
           f"**Running for {_mins(elapsed)}.** " + (f"About **{_mins(eta)} left** (an estimate that learns from earlier runs)." if eta is not None else "No time estimate for this kind of task."), ""]
    if stages:
        st = info.get("stage", 0)
        out += ["## Stage", " → ".join(f"**{n}**" if i == st else (f"~~{n}~~" if i < st else n) for i, n in enumerate(stages)), ""]
    if info.get("videos_total"):
        out += ["## So far",
                f"- Videos finished: **{info.get('videos_done', 0)} of {info['videos_total']}**",
                f"- Shorts made: **{info.get('clips_made', 0)}**",
                f"- Uploaded: **{info.get('uploads_done', 0)}**" + ("" if info.get("uploading", True) else " (uploading is off)"), ""]
    out += ["## Right now", f"- {log[-1]['title']}" if log else "- Starting up.", ""]
    if len(log) > 1:
        out += ["## Last steps", *[f"- {datetime.datetime.fromtimestamp(l['t']).strftime('%H:%M:%S')}  {l['title']}" for l in log[-8:-1]][::-1], ""]
    ups = _uploads_today()
    if ups:
        out += [f"## Uploaded today ({len(ups)})", *[f"- [{u['title']}]({u['youtube']}) ({u['privacy']})" for u in ups], ""]
    out += ["Click the bar at the top of the screen for the live view. Type `/report` again for a fresh update."]
    return "\n".join(out)
