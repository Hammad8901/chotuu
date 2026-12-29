"""Loop 4 — insights. Turns eval metrics into something a human (or Chotuu) can act on.

Two outputs:
  * report()         -> a short plain-text scoreboard built straight from the numbers. No LLM.
  * suggest(think)   -> (async) ask the local brain for 3-5 concrete improvements, grounded in
                        the metrics. Fail-open: returns "" if the brain is down or misbehaves.

This is the "improve" half of the hill-climbing loop. It only *suggests* — nothing here changes
Chotuu's code or config. A human reads it and decides (Loop-Engineering rule: evals before merge,
human in the loop).
"""

import logging

from services.loops import evals

logger = logging.getLogger(__name__)


def report(limit=200):
    """A human-readable scoreboard of the last `limit` runs."""
    m = evals.metrics(limit)
    if not m["runs"]:
        return "No Butler runs traced yet. Run a task or two and check back."

    pct = lambda x: f"{round(x * 100)}%"
    lines = [
        f"Chotuu Butler — last {m['runs']} runs",
        "-" * 34,
        f"Completed:        {m['done']}/{m['runs']}  ({pct(m['success_rate'])})",
        f"Stopped/limit:    {m['stopped']} stopped, {m['limit']} hit step limit",
        f"Avg steps/run:    {m['avg_steps']}",
        f"Avg duration:     {m['avg_duration']}s",
        f"Self-check used:  {m['verify_runs']} runs needed a retry ({pct(m['verify_retry_rate'])})",
        f"Tool calls:       {m['tool_calls']}  (errors/denied {m['tool_errors']}, {pct(m['error_rate'])})",
    ]
    if m["tool_error_counts"]:
        lines.append("Most error-prone: " + ", ".join(f"{t} ×{n}" for t, n in m["tool_error_counts"].items()))
    if m["slow_tools"]:
        lines.append("Slowest tools:    " + ", ".join(f"{t} {s}s" for t, s in m["slow_tools"].items()))
    if m["recent_failures"]:
        lines.append("")
        lines.append("Recent tasks that didn't finish:")
        for f in m["recent_failures"]:
            lines.append(f"  • [{f['outcome']}, {f['steps']} steps] {f['task']}")
    return "\n".join(lines)


_PROMPT = """You are reviewing your own performance as Chotuu's Butler agent (a local, offline AI assistant \
that does real tasks with tools: files, PowerShell, a browser, git).

Here are the measured metrics from your recent runs:
{metrics}

Give 3 to 5 SPECIFIC, concrete improvements that would raise the completion rate or cut wasted steps.
Base every point on the numbers above — name the tool or the failure pattern you're reacting to.
No generic advice. Each point one short line, starting with "- ". If the numbers look healthy, say so \
and give at most two small tweaks."""


async def suggest(think, limit=200):
    """Ask the local brain for grounded improvement ideas. Returns "" on any problem (fail-open)."""
    import json
    m = evals.metrics(limit)
    if not m["runs"]:
        return "No runs traced yet — nothing to learn from."
    try:
        msg = await think([
            {"role": "system", "content": "You are a precise engineering reviewer. Be concrete and brief."},
            {"role": "user", "content": _PROMPT.format(metrics=json.dumps(m, indent=2, ensure_ascii=False))},
        ], [])
        return (msg.get("content") or "").strip()
    except Exception as e:  # noqa: BLE001
        logger.debug("insights: suggest failed: %s", e)
        return ""


if __name__ == "__main__":  # quick peek:  python -m services.loops.insights
    import sys
    sys.path.insert(0, ".")
    print(report())
