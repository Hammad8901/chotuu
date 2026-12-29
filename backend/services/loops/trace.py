"""Loop 4 foundation — local tracing.

Every Butler run and every step inside it is written to a small SQLite database on F:
(data/traces.db). Nothing leaves the machine. This is the record the evals / hill-climbing
loop reads later to spot what keeps failing and suggest improvements.

Design rules:
  * FAIL-OPEN. Tracing must never break a real Butler run. Every DB call is wrapped; on any
    error we log once at debug level and carry on. A broken trace is better than a broken task.
  * Cheap. One tiny connection, WAL mode, short writes. No ORM, no extra deps.
  * Self-contained. Creates its own schema on first use.

Usage (see butler_agent.run):
    tr = trace.start(task, auto=auto)          # a Tracer (or a silent no-op one)
    tr.step(kind="tool", title=..., tool=..., args=..., state=..., result=..., duration=...)
    tr.verdict(ok=..., score=..., problems=...) # a verification result
    tr.finish(outcome="done", final=..., steps=..., verifs=...)
"""

import json
import logging
import sqlite3
import threading
import time
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).resolve().parents[3] / "data" / "traces.db"
_lock = threading.Lock()
_conn = None
_init_failed = False

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id        TEXT PRIMARY KEY,
    started   REAL,
    ended     REAL,
    duration  REAL,
    task      TEXT,
    auto      INTEGER,
    steps     INTEGER,
    verifs    INTEGER,
    outcome   TEXT,
    final     TEXT
);
CREATE TABLE IF NOT EXISTS steps (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id    TEXT,
    idx       INTEGER,
    ts        REAL,
    kind      TEXT,
    title     TEXT,
    tool      TEXT,
    args      TEXT,
    state     TEXT,
    result    TEXT,
    duration  REAL
);
CREATE INDEX IF NOT EXISTS idx_steps_run ON steps(run_id);
CREATE INDEX IF NOT EXISTS idx_runs_started ON runs(started);
"""


def _db():
    """Return a shared connection, creating the schema once. None if the DB can't be opened."""
    global _conn, _init_failed
    if _conn is not None:
        return _conn
    if _init_failed:
        return None
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=5.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(_SCHEMA)
        conn.commit()
        _conn = conn
        return _conn
    except Exception as e:  # noqa: BLE001 — fail open, tracing is best-effort
        _init_failed = True
        logger.debug("trace: could not open %s: %s", DB_PATH, e)
        return None


def _exec(sql, params=()):
    """Run one write under the lock. Swallows every error (fail-open)."""
    try:
        with _lock:
            conn = _db()
            if conn is None:
                return
            conn.execute(sql, params)
            conn.commit()
    except Exception as e:  # noqa: BLE001
        logger.debug("trace: write failed: %s", e)


def _clip(v, n=4000):
    if v is None:
        return None
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
    return s[:n]


class Tracer:
    """One Butler run. Methods never raise."""

    def __init__(self, run_id, task, auto):
        self.id = run_id
        self._t0 = time.time()
        self._idx = 0
        _exec("INSERT INTO runs (id, started, task, auto, steps, verifs, outcome) "
              "VALUES (?,?,?,?,0,0,?)", (run_id, self._t0, _clip(task), 1 if auto else 0, "running"))

    def step(self, kind="tool", title="", tool="", args=None, state="done", result="", duration=None):
        self._idx += 1
        _exec("INSERT INTO steps (run_id, idx, ts, kind, title, tool, args, state, result, duration) "
              "VALUES (?,?,?,?,?,?,?,?,?,?)",
              (self.id, self._idx, time.time(), kind, _clip(title, 400), tool,
               _clip(args), state, _clip(result), duration))

    def verdict(self, ok, score=None, problems="", fix=""):
        """Record a Loop-2 verification result as a step."""
        self.step(kind="verify",
                  title=("self-check passed" if ok else "self-check failed")
                        + (f" (score {score})" if score is not None else ""),
                  tool="verifier", args=None, state="done" if ok else "retry",
                  result=_clip({"score": score, "problems": problems, "fix": fix}))

    def finish(self, outcome="done", final="", steps=None, verifs=0):
        dur = round(time.time() - self._t0, 2)
        _exec("UPDATE runs SET ended=?, duration=?, outcome=?, final=?, steps=?, verifs=? WHERE id=?",
              (time.time(), dur, outcome, _clip(final), steps if steps is not None else self._idx,
               verifs, self.id))


class _NullTracer:
    """Used when tracing is disabled in config — same API, does nothing."""
    id = ""

    def step(self, *a, **k):
        pass

    def verdict(self, *a, **k):
        pass

    def finish(self, *a, **k):
        pass


def start(task, auto=False, enabled=True):
    """Begin a run. enabled=False (or any failure) returns a silent no-op tracer."""
    if not enabled:
        return _NullTracer()
    try:
        return Tracer(uuid.uuid4().hex[:12], task, auto)
    except Exception as e:  # noqa: BLE001
        logger.debug("trace: start failed: %s", e)
        return _NullTracer()


# --- read helpers (used by the evals loop and any CLI report) -------------------------------------

def recent_runs(limit=50):
    """Most recent runs, newest first. Returns a list of dicts (empty on any error)."""
    try:
        with _lock:
            conn = _db()
            if conn is None:
                return []
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, started, duration, task, auto, steps, verifs, outcome FROM runs "
                "ORDER BY started DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]
    except Exception as e:  # noqa: BLE001
        logger.debug("trace: recent_runs failed: %s", e)
        return []


def run_steps(run_id):
    """All steps of one run, in order."""
    try:
        with _lock:
            conn = _db()
            if conn is None:
                return []
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT idx, kind, title, tool, args, state, result, duration FROM steps "
                "WHERE run_id=? ORDER BY idx", (run_id,)).fetchall()
            return [dict(r) for r in rows]
    except Exception as e:  # noqa: BLE001
        logger.debug("trace: run_steps failed: %s", e)
        return []
