"""Chotuu's scheduled jobs (data/automations.json). Checked every minute while Chotuu runs; a job whose time has
passed today and that hasn't run today starts in the background (results appear as a new chat + phone ping).
If the PC was off at that time, the job runs as soon as Chotuu starts (catch-up), once per day."""

import asyncio
import datetime
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

FILE = Path(__file__).parent.parent.parent / "data" / "automations.json"
DEFAULT_JOBS = [{
    "id": "daily_clips", "name": "Daily game clips → your YouTube channel", "time": "03:00", "enabled": False,
    "last_run": None, "last_result": "",
}, {
    "id": "wallpapers", "name": "New 4K wallpapers → Pictures folder", "time": "04:30", "enabled": False,
    "last_run": None, "last_result": "",
}]
RUNNING: set = set()


def jobs() -> list:
    try:
        saved = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = []
    by_id = {j["id"]: j for j in saved}
    out = [{**d, **by_id.get(d["id"], {})} for d in DEFAULT_JOBS]
    out += [j for j in saved if j["id"] not in {d["id"] for d in DEFAULT_JOBS}]
    return out


def save(all_jobs: list):
    tmp = FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(all_jobs, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(FILE)


EDITABLE = ("enabled", "time", "last_run", "last_result", "name", "prompt", "days")


def update(job_id: str, **changes) -> dict:
    all_jobs = jobs()
    for j in all_jobs:
        if j["id"] == job_id:
            if "time" in changes:
                datetime.datetime.strptime(changes["time"], "%H:%M")  # validates
            if "days" in changes:
                changes["days"] = sorted({int(d) for d in changes["days"] if 0 <= int(d) <= 6})
            if j.get("kind") != "prompt":  # built-in jobs: only on/off and time can change
                changes = {k: v for k, v in changes.items() if k in ("enabled", "time", "last_run", "last_result")}
            j.update({k: v for k, v in changes.items() if k in EDITABLE})
            save(all_jobs)
            return j
    raise KeyError(job_id)


def add_prompt_job(name: str, time_: str, prompt: str, days=None) -> dict:
    """A custom automation: at this time, Chotuu's Butler runs the prompt on its own (Autopilot) and reports back."""
    import uuid
    datetime.datetime.strptime(time_, "%H:%M")
    prompt = prompt.strip()
    if not prompt:
        raise ValueError("an automation needs a prompt")
    job = {"id": "p_" + uuid.uuid4().hex[:8], "kind": "prompt", "name": (name or prompt)[:80].strip(), "time": time_,
           "days": sorted({int(d) for d in (days or []) if 0 <= int(d) <= 6}), "prompt": prompt[:2000],
           "enabled": True, "last_run": None, "last_result": ""}
    all_jobs = jobs()
    all_jobs.append(job)
    save(all_jobs)
    return job


def remove(job_id: str) -> bool:
    all_jobs = jobs()
    keep = [j for j in all_jobs if not (j["id"] == job_id and j.get("kind") == "prompt")]
    if len(keep) == len(all_jobs):
        return False
    save(keep)
    return True


def due(job: dict, now: datetime.datetime) -> bool:
    if not job.get("enabled") or job["id"] in RUNNING:
        return False
    if job.get("days") and now.weekday() not in job["days"]:
        return False
    if job.get("last_run", "") and job["last_run"][:10] == now.date().isoformat():
        return False
    hh, mm = map(int, job.get("time", "03:00").split(":"))
    return (now.hour, now.minute) >= (hh, mm)


async def loop(runners: dict):
    """runners: job id -> async function(job). Runs forever (started from main.py's lifespan)."""
    await asyncio.sleep(20)  # let Chotuu finish starting (brain pre-load etc.)
    while True:
        try:
            now = datetime.datetime.now()
            for job in jobs():
                runner = runners.get(job["id"]) or (runners.get("prompt") if job.get("kind") == "prompt" else None)
                if due(job, now) and runner:
                    start(job, runner)
        except Exception as e:
            logger.warning(f"⏰ Scheduler check failed: {e}")
        await asyncio.sleep(60)


def start(job: dict, runner) -> bool:
    if job["id"] in RUNNING:
        return False
    RUNNING.add(job["id"])
    update(job["id"], last_run=datetime.datetime.now().isoformat(timespec="minutes"), last_result="running…")

    async def wrapped():
        try:
            result = await runner(job)
            update(job["id"], last_result=str(result)[:300])
        except Exception as e:
            logger.error(f"⏰ Job {job['id']} failed: {e}", exc_info=True)
            update(job["id"], last_result=f"failed: {str(e)[:250]}")
        finally:
            RUNNING.discard(job["id"])
    logger.info(f"⏰ Starting scheduled job: {job['name']}")
    asyncio.create_task(wrapped())
    return True


DAY_WORDS = {"monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3,
             "thurs": 3, "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6}

PARSE_PROMPT = """Turn the user's request for a scheduled automation into JSON only:
{"name": "<short title, max 6 words>", "time": "HH:MM" (24-hour, local time; default "09:00" if none given),
 "days": [] for every day, or weekday numbers (Monday=0 ... Sunday=6) if they said certain days (weekdays = [0,1,2,3,4]),
 "prompt": "<the task itself, rewritten as a complete instruction for an assistant that can use a browser, files, the web and run commands; drop the schedule words>"}"""


def parse_request(text: str, generate_json=None) -> dict:
    """Plain words ("every weekday at 6pm check my YouTube stats and message me a summary") -> job fields.
    The model does the understanding; a regex fallback finds the time if the model is unavailable."""
    import re
    out = {}
    if generate_json:
        try:
            r = generate_json(PARSE_PROMPT, text)
            if isinstance(r, dict) and r.get("prompt"):
                out = r
        except Exception:
            out = {}
    low = text.lower()
    time_ = str(out.get("time") or "")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time_):
        m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", low) or re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b()", low)
        h, mi, ap = (int(m.group(1)), int(m.group(2) or 0), m.group(3)) if m else (9, 0, "")
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        time_ = f"{h:02d}:{mi:02d}"
    days = out.get("days")
    if not isinstance(days, list):
        days = []
        if "weekday" in low:
            days = [0, 1, 2, 3, 4]
        elif "weekend" in low:
            days = [5, 6]
        else:
            days = sorted({n for w, n in DAY_WORDS.items() if re.search(rf"\b{w}s?\b", low)})
    return {"name": str(out.get("name") or text)[:80], "time": time_, "days": days, "prompt": str(out.get("prompt") or text)}
