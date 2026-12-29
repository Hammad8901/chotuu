"""The Butler's hands outside the browser: files, folders, commands, git, and the job-application tracker.

Safety (enforced here, not left to the brain):
- Only works inside the folders listed in data/butler.json -> "allowed_folders" (default: all of F:\\).
- Reading, listing, searching and creating NEW files happen freely.
- Overwriting, editing, moving, deleting, running commands and changing git need your approval
  (the agent asks; see butler_agent.needs_approval).
- "Delete" never really deletes: the item moves to data/butler_trash/<time>/ so you can undo it."""

import csv
import datetime
import fnmatch
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
CONFIG_FILE = ROOT / "data" / "butler.json"
TRASH_DIR = ROOT / "data" / "butler_trash"
TRACKER_FILE = ROOT / "data" / "job_applications.csv"
DEFAULT_CONFIG = {
    "allowed_folders": ["F:\\"],
    "max_steps": 60,
    "command_timeout_seconds": 120,
    # "own" = YOUR Chrome via the Chotuu Bridge extension (your logins); "chotuu" = Chotuu's separate Chrome profile
    "browser": "own",
    "browser_fallback_to_chotuu_chrome": True,  # your Chrome not connected? use Chotuu's instead of stalling
    # Autopilot (overnight, no questions): limits + what you allowed last time
    "autopilot_max_steps": 600,
    "autopilot_max_hours": 10,
    "autopilot_wait_minutes": 30,  # how long to wait for your phone answer before skipping that item
    "autopilot_grants": ["submit", "upload"],
    # Loop Engineering (reliability). All default-on; set any to false to switch that loop off.
    "verify": True,            # Loop 2: grade the result before delivering it
    "verify_min_score": 7,     # 1-10; below this the result is sent back for a fix
    "verify_max_retries": 2,   # how many self-check fixes before delivering anyway
    "trace": True,             # Loop 4: log every run/step to data/traces.db (local only)
    "checkpoint": True,        # save resumable run state to data/checkpoints (survives a restart)
    "loop_nudge_at": 3,        # warn the agent after this many identical tool calls in a row
    "loop_stop_at": 5,         # force it off that action after this many
}
NEVER_TOUCH = [ROOT / "data" / "auth.json", ROOT / "data" / "sessions.json", ROOT / "data" / "certs",
               ROOT / "data" / "chrome_profile", ROOT / "models", ROOT / "backend_env", ROOT / "image_env",
               ROOT / "backend" / "services" / "image_gen.py"]  # the image safety rules: only the owner edits this, by hand
READ_LIMIT = 12000
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "backend_env", "image_env", "chrome_profile"}

READONLY_GIT = {"status", "log", "diff", "show", "branch", "remote", "rev-parse", "ls-files", "blame", "shortlog",
                "describe", "tag"}  # "branch"/"tag"/"remote" only when listing (checked below)


def config() -> dict:
    if not CONFIG_FILE.is_file():
        CONFIG_FILE.write_text(json.dumps(DEFAULT_CONFIG, indent=2), encoding="utf-8")
    cfg = {**DEFAULT_CONFIG, **json.loads(CONFIG_FILE.read_text(encoding="utf-8"))}
    return cfg


def save_config(cfg: dict):
    tmp = CONFIG_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    tmp.replace(CONFIG_FILE)


def resolve(path: str, must_exist: bool = False, writing: bool = False) -> Path:
    """Absolute path inside an allowed folder, or an error the brain can read"""
    if not path:
        raise ValueError("no path given")
    p = Path(os.path.expandvars(os.path.expanduser(str(path).strip().strip('"')))).resolve()
    allowed = [Path(a).resolve() for a in config()["allowed_folders"]]
    if not any(p == a or a in p.parents for a in allowed):
        raise PermissionError(f"{p} is outside the folders Chotuu may use ({', '.join(map(str, allowed))}). "
                              "The user can add folders in data/butler.json")
    if writing and any(p == n or n in p.parents for n in NEVER_TOUCH):
        raise PermissionError(f"{p} is a protected Chotuu system file/folder")
    if must_exist and not p.exists():
        raise FileNotFoundError(f"{p} doesn't exist")
    return p


# ---------------- files
def list_dir(path: str) -> str:
    p = resolve(path, must_exist=True)
    if p.is_file():
        return f"{p} is a file ({p.stat().st_size:,} bytes)"
    rows = []
    for c in sorted(p.iterdir(), key=lambda c: (c.is_file(), c.name.lower()))[:300]:
        try:
            rows.append(f"{'📁' if c.is_dir() else '📄'} {c.name}" + ("" if c.is_dir() else f"  ({c.stat().st_size:,} B)"))
        except OSError:
            rows.append(f"? {c.name}")
    return f"{p}\n" + ("\n".join(rows) or "(empty folder)")


def read_file(path: str, start_line: int = 1) -> str:
    p = resolve(path, must_exist=True)
    if p.suffix.lower() in (".pdf", ".docx", ".xlsx", ".pptx"):
        from services import attachments
        text = attachments._extract(p.read_bytes(), p.suffix.lower().lstrip("."))
    else:
        text = p.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    start = max(1, int(start_line or 1))
    body = "\n".join(f"{i}: {l}" for i, l in enumerate(lines[start - 1:], start))
    more = len(body) > READ_LIMIT
    return f"{p} ({len(lines)} lines)\n" + body[:READ_LIMIT] + ("\n…cut off. Call again with a later start_line" if more else "")


def _walk(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            yield Path(dirpath) / f


def find_files(folder: str, pattern: str) -> str:
    root = resolve(folder, must_exist=True)
    hits = [str(f) for f in _walk(root) if fnmatch.fnmatch(f.name.lower(), pattern.lower())]
    return "\n".join(hits[:200]) + (f"\n…{len(hits) - 200} more" if len(hits) > 200 else "") if hits else "no matches"


def search_text(folder: str, text: str, file_pattern: str = "*") -> str:
    root, needle, hits = resolve(folder, must_exist=True), text.lower(), []
    for f in _walk(root):
        if not fnmatch.fnmatch(f.name.lower(), file_pattern.lower()):
            continue
        try:
            if f.stat().st_size > 2_000_000:
                continue
            for n, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                if needle in line.lower():
                    hits.append(f"{f}:{n}: {line.strip()[:160]}")
                    if len(hits) >= 150:
                        return "\n".join(hits) + "\n…stopped at 150 matches"
        except OSError:
            continue
    return "\n".join(hits) or "no matches"


def write_file(path: str, content: str) -> str:
    p = resolve(path, writing=True)
    p.parent.mkdir(parents=True, exist_ok=True)
    existed = p.exists()
    if existed:
        _to_trash(p, copy=True)  # keep the old version
    p.write_text(content, encoding="utf-8")
    return f"{'overwrote' if existed else 'created'} {p} ({len(content):,} chars)" + (
        " (old version kept in data/butler_trash)" if existed else "")


def edit_file(path: str, old_text: str, new_text: str) -> str:
    p = resolve(path, must_exist=True, writing=True)
    text = p.read_text(encoding="utf-8")
    count = text.count(old_text)
    if count == 0:
        raise ValueError("old_text not found in the file. Read the file again and copy the text exactly")
    if count > 1:
        raise ValueError(f"old_text appears {count} times. Include more surrounding text so it's unique")
    _to_trash(p, copy=True)
    p.write_text(text.replace(old_text, new_text, 1), encoding="utf-8")
    return f"edited {p} (old version kept in data/butler_trash)"


def make_folder(path: str) -> str:
    p = resolve(path, writing=True)
    p.mkdir(parents=True, exist_ok=True)
    return f"folder ready: {p}"


def move(source: str, destination: str) -> str:
    src, dst = resolve(source, must_exist=True, writing=True), resolve(destination, writing=True)
    if dst.is_dir():
        dst = dst / src.name
    if dst.exists():
        raise FileExistsError(f"{dst} already exists. Choose another name")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return f"moved {src} -> {dst}"


def copy(source: str, destination: str) -> str:
    src, dst = resolve(source, must_exist=True), resolve(destination, writing=True)
    if dst.is_dir():
        dst = dst / src.name
    if dst.exists():
        raise FileExistsError(f"{dst} already exists. Choose another name")
    dst.parent.mkdir(parents=True, exist_ok=True)
    (shutil.copytree if src.is_dir() else shutil.copy2)(str(src), str(dst))
    return f"copied {src} -> {dst}"


def _to_trash(p: Path, copy: bool = False) -> Path:
    slot = TRASH_DIR / datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    slot.mkdir(parents=True, exist_ok=True)
    target = slot / p.name
    (slot / "ORIGINAL_LOCATION.txt").write_text(str(p), encoding="utf-8")
    if copy:
        (shutil.copytree if p.is_dir() else shutil.copy2)(str(p), str(target))
    else:
        shutil.move(str(p), str(target))
    return target


def delete(path: str) -> str:
    p = resolve(path, must_exist=True, writing=True)
    where = _to_trash(p)
    return f"moved {p} to Chotuu's trash ({where.parent}). Restore it by moving it back"


# ---------------- commands + git
def run_command(command: str, folder: str = "") -> str:
    cwd = resolve(folder or config()["allowed_folders"][0], must_exist=True)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command], cwd=str(cwd),
                           capture_output=True, text=True, timeout=int(config()["command_timeout_seconds"]),
                           encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        return f"timed out after {config()['command_timeout_seconds']} s"
    out = (r.stdout or "") + (f"\n[stderr]\n{r.stderr}" if r.stderr.strip() else "")
    return f"exit code {r.returncode}\n{out[-8000:]}"


def git_is_readonly(args: list) -> bool:
    if not args:
        return True
    sub, rest = args[0], args[1:]
    if sub not in READONLY_GIT:
        return False
    if sub in ("branch", "tag", "remote"):  # listing only; creating/deleting needs approval
        return all(a.startswith("-") and a in ("-a", "-r", "-v", "-vv", "--list", "--all", "-l") for a in rest)
    return True


def git(args: list, repo: str) -> str:
    cwd = resolve(repo, must_exist=True)
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise ValueError("args must be a list of strings, e.g. [\"status\"] or [\"commit\", \"-m\", \"message\"]")
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=120,
                       encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
    out = (r.stdout or "") + (f"\n{r.stderr}" if r.stderr.strip() else "")
    return f"git {' '.join(args)} -> exit {r.returncode}\n{out[-8000:] or '(no output)'}"


# ---------------- job tracker
TRACKER_FIELDS = ["date", "site", "company", "role", "location", "url", "status", "notes"]


def log_application(company: str, role: str, url: str = "", site: str = "", location: str = "",
                    status: str = "applied", notes: str = "") -> str:
    new = not TRACKER_FILE.is_file()
    with open(TRACKER_FILE, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=TRACKER_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"date": datetime.date.today().isoformat(), "site": site, "company": company, "role": role,
                    "location": location, "url": url, "status": status, "notes": notes})
    return f"logged in {TRACKER_FILE}: {company} / {role} ({status})"


def applied_before(url: str = "", company: str = "", role: str = "") -> bool:
    if not TRACKER_FILE.is_file():
        return False
    with open(TRACKER_FILE, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if url and row.get("url") == url:
                return True
            if company and role and row.get("company", "").lower() == company.lower() and \
                    row.get("role", "").lower() == role.lower():
                return True
    return False


def list_applications() -> str:
    if not TRACKER_FILE.is_file():
        return "no applications logged yet"
    rows = TRACKER_FILE.read_text(encoding="utf-8-sig").splitlines()
    return f"{len(rows) - 1} logged applications (latest last):\n" + "\n".join(rows[:1] + rows[-60:])
