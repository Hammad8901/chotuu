"""Loop 4 / reliability — guardrails & stop-conditions.

Chotuu's Butler already has the obvious stop-conditions: per-run step limit, an autopilot time
deadline, per-action approval gates (needs_approval), and the user's Stop button. This module adds
the two that were missing, both aimed at reliability:

  * LoopGuard   — catch the classic agent failure where it keeps firing the SAME tool with the SAME
                  arguments and getting nowhere. After a few repeats we tell it to change tack or
                  finish, instead of burning the whole step budget in a circle.

  * Checkpoint  — persist a run's working state (messages + step) to disk each step, on F:. If the
                  backend is restarted or crashes mid-run, the record survives and the run can be
                  resumed instead of lost. Cleared automatically on a clean finish.

Both are fail-open: a guard error must never break a real run.
"""

import json
import logging
import time
from pathlib import Path

logger = logging.getLogger(__name__)

CKPT_DIR = Path(__file__).resolve().parents[3] / "data" / "checkpoints"


class LoopGuard:
    """Detect a stuck agent: the same (tool, args) fired repeatedly.

    Call .hit(name, args) after deciding a tool call. It returns:
        "" (empty)   -> fine, carry on
        "nudge"      -> this exact call has repeated; warn the agent to try something else
        "stop"       -> it kept repeating even after the nudge; the run should end
    """

    def __init__(self, nudge_at=3, stop_at=5):
        self.nudge_at = nudge_at
        self.stop_at = stop_at
        self._counts = {}

    def _sig(self, name, args):
        try:
            return name + "|" + json.dumps(args, sort_keys=True, default=str)[:300]
        except Exception:  # noqa: BLE001
            return name

    def hit(self, name, args):
        try:
            sig = self._sig(name, args)
            n = self._counts.get(sig, 0) + 1
            self._counts[sig] = n
            if n >= self.stop_at:
                return "stop"
            if n >= self.nudge_at:
                return "nudge"
            return ""
        except Exception as e:  # noqa: BLE001
            logger.debug("guard: hit failed: %s", e)
            return ""


class Checkpoint:
    """Persist and clear a single run's resumable state. Never raises."""

    def __init__(self, run_id, task):
        self.id = run_id or str(int(time.time()))
        self.task = task
        self.path = CKPT_DIR / f"{self.id}.json"
        self._ok = True
        try:
            CKPT_DIR.mkdir(parents=True, exist_ok=True)
        except Exception as e:  # noqa: BLE001
            self._ok = False
            logger.debug("guard: checkpoint dir failed: %s", e)

    def save(self, messages, step, auto=False):
        if not self._ok:
            return
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({
                "id": self.id, "task": self.task, "step": step, "auto": auto,
                "updated": time.time(), "messages": messages,
            }, ensure_ascii=False, default=str), encoding="utf-8")
            tmp.replace(self.path)  # atomic-ish: never leave a half-written checkpoint
        except Exception as e:  # noqa: BLE001
            logger.debug("guard: checkpoint save failed: %s", e)

    def done(self):
        try:
            self.path.unlink(missing_ok=True)
        except Exception as e:  # noqa: BLE001
            logger.debug("guard: checkpoint clear failed: %s", e)


def pending():
    """List resumable checkpoints (runs that never finished cleanly), newest first."""
    out = []
    try:
        for p in CKPT_DIR.glob("*.json"):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                out.append({"id": d.get("id"), "task": (d.get("task") or "")[:120],
                            "step": d.get("step"), "updated": d.get("updated"), "path": str(p)})
            except Exception:  # noqa: BLE001
                continue
    except Exception as e:  # noqa: BLE001
        logger.debug("guard: pending failed: %s", e)
    return sorted(out, key=lambda r: r.get("updated") or 0, reverse=True)


def load(run_id):
    """Load one checkpoint's full state, or None."""
    try:
        return json.loads((CKPT_DIR / f"{run_id}.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
