"""Loop 4 — evaluation. Reads the local trace DB and turns raw runs into metrics.

No cloud, no LangSmith. This is the "eval" half of the hill-climbing loop: look back over what
Chotuu actually did, measure how it went, and hand the numbers to insights.py so it can suggest
improvements. Pure read-only over trace.py; never writes, never raises (fail-open -> empty metrics).
"""

import logging
from collections import Counter, defaultdict

from services.loops import trace

logger = logging.getLogger(__name__)


def metrics(limit=200):
    """Summarise the last `limit` runs. Returns a dict; {} / zeros if there's nothing yet."""
    out = {
        "runs": 0, "done": 0, "stopped": 0, "limit": 0, "success_rate": 0.0,
        "avg_steps": 0.0, "avg_duration": 0.0,
        "verify_runs": 0, "verify_retry_rate": 0.0,
        "tool_calls": 0, "tool_errors": 0, "error_rate": 0.0,
        "tool_error_counts": {}, "slow_tools": {}, "recent_failures": [],
    }
    try:
        runs = trace.recent_runs(limit)
    except Exception as e:  # noqa: BLE001
        logger.debug("evals: metrics failed: %s", e)
        return out
    if not runs:
        return out

    n = len(runs)
    out["runs"] = n
    out["done"] = sum(1 for r in runs if r.get("outcome") == "done")
    out["stopped"] = sum(1 for r in runs if r.get("outcome") == "stopped")
    out["limit"] = sum(1 for r in runs if r.get("outcome") == "limit")
    out["success_rate"] = round(out["done"] / n, 3)
    out["avg_steps"] = round(sum(r.get("steps") or 0 for r in runs) / n, 1)
    durs = [r.get("duration") or 0 for r in runs if r.get("duration")]
    out["avg_duration"] = round(sum(durs) / len(durs), 1) if durs else 0.0
    out["verify_runs"] = sum(1 for r in runs if (r.get("verifs") or 0) > 0)
    out["verify_retry_rate"] = round(out["verify_runs"] / n, 3)

    err_by_tool = Counter()
    dur_by_tool = defaultdict(list)
    calls = errors = 0
    for r in runs:
        if r.get("outcome") in ("stopped", "limit"):
            out["recent_failures"].append({"task": (r.get("task") or "")[:120],
                                           "outcome": r.get("outcome"), "steps": r.get("steps")})
        for s in trace.run_steps(r["id"]):
            if s.get("kind") != "tool":
                continue
            calls += 1
            tool = s.get("tool") or "?"
            if s.get("duration") is not None:
                dur_by_tool[tool].append(s["duration"])
            if s.get("state") in ("error", "denied"):
                errors += 1
                err_by_tool[tool] += 1

    out["tool_calls"] = calls
    out["tool_errors"] = errors
    out["error_rate"] = round(errors / calls, 3) if calls else 0.0
    out["tool_error_counts"] = dict(err_by_tool.most_common(8))
    out["slow_tools"] = {t: round(sum(ds) / len(ds), 2)
                         for t, ds in sorted(dur_by_tool.items(),
                                             key=lambda kv: -sum(kv[1]) / len(kv[1]))[:6]}
    out["recent_failures"] = out["recent_failures"][:8]
    return out


if __name__ == "__main__":  # quick peek:  python -m services.loops.evals
    import json
    import sys
    sys.path.insert(0, ".")
    print(json.dumps(metrics(), indent=2, ensure_ascii=False))
