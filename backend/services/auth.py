"""Password lock for Chotuu. The password is stored only as a salted PBKDF2 hash (data/auth.json);
a successful login gets a random session token in an HttpOnly cookie (only its hash is kept on disk).
Change the password with:  backend_env\\Scripts\\python.exe backend\\set_password.py"""

import hashlib
import hmac
import json
import secrets
import threading
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
AUTH_FILE = ROOT / "data" / "auth.json"
SESSIONS_FILE = ROOT / "data" / "sessions.json"
COOKIE = "chotuu_session"
SESSION_DAYS = 30
ITERATIONS = 310_000
MAX_FAILS, FAIL_WINDOW = 5, 300  # 5 wrong tries per 5 minutes per address

_lock = threading.Lock()
_fails: dict = {}


def _hash(password: str, salt: bytes, iterations: int = ITERATIONS) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations).hex()


def set_password(password: str):
    salt = secrets.token_bytes(16)
    AUTH_FILE.parent.mkdir(parents=True, exist_ok=True)
    AUTH_FILE.write_text(json.dumps({"salt": salt.hex(), "hash": _hash(password, salt), "iterations": ITERATIONS}),
                         encoding="utf-8")
    SESSIONS_FILE.unlink(missing_ok=True)  # new password logs every device out


def enabled() -> bool:
    return AUTH_FILE.is_file()


def check_password(password: str) -> bool:
    cfg = json.loads(AUTH_FILE.read_text(encoding="utf-8"))
    return hmac.compare_digest(_hash(password, bytes.fromhex(cfg["salt"]), cfg["iterations"]), cfg["hash"])


def too_many_fails(ip: str) -> int:
    """Seconds to wait before another try is allowed (0 = go ahead)"""
    now = time.time()
    recent = [t for t in _fails.get(ip, []) if now - t < FAIL_WINDOW]
    _fails[ip] = recent
    return int(FAIL_WINDOW - (now - recent[0])) + 1 if len(recent) >= MAX_FAILS else 0


def record_fail(ip: str):
    _fails.setdefault(ip, []).append(time.time())


_cache = {"mtime": None, "data": {}}


def _sessions() -> dict:
    """Read on every request, so it's kept in memory and only re-read when the file changes"""
    try:
        st = SESSIONS_FILE.stat()
        mtime = (st.st_mtime_ns, st.st_size)  # size too: Windows timestamps can be coarse
    except OSError:
        return {}
    if _cache["mtime"] != mtime:
        try:
            _cache["data"] = json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _cache["data"] = {}
        _cache["mtime"] = mtime
    return dict(_cache["data"])


def _save_sessions(sessions: dict):
    """Write-then-rename: a power cut mid-write can't corrupt the file (and log every device out)"""
    tmp = SESSIONS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(sessions), encoding="utf-8")
    tmp.replace(SESSIONS_FILE)
    st = SESSIONS_FILE.stat()
    _cache.update(mtime=(st.st_mtime_ns, st.st_size), data=dict(sessions))  # this process sees it immediately


def new_session() -> str:
    token = secrets.token_urlsafe(32)
    with _lock:
        now = time.time()
        sessions = {k: v for k, v in _sessions().items() if v > now}
        sessions[hashlib.sha256(token.encode()).hexdigest()] = now + SESSION_DAYS * 86400
        _save_sessions(sessions)
    return token


def valid(token: str) -> bool:
    if not enabled():
        return True
    if not token:
        return False
    return _sessions().get(hashlib.sha256(token.encode()).hexdigest(), 0) > time.time()


def end_session(token: str):
    if not token:
        return
    with _lock:
        sessions = _sessions()
        sessions.pop(hashlib.sha256(token.encode()).hexdigest(), None)
        _save_sessions(sessions)
