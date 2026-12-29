"""Loop 5 — self-improving lessons.

Turns Chotuu's OWN recent runs (metrics + the failures the trace/evals loops already record) into concrete,
agent-facing LESSONS, and appends them to data/jobs/auto_lessons.md so the Butler reads them on its next run.

Safety / design:
  * Never touches the human-curated data/jobs/lessons.md — auto lessons go in a SEPARATE file, clearly labelled,
    so Hammad can review and promote the good ones.
  * Fail-open everywhere: if Ollama is down, the brain misbehaves, or there's nothing to learn, it writes nothing
    and returns "" — it can never block or corrupt anything.
  * Caps the file so it stays small.

Run nightly:  F:\\local_ai_system\\backend_env\\Scripts\\python.exe -m services.loops.self_improve
Or from the backend (which already has a `think`):  await self_improve.learn(think)
"""

import datetime
import json
import logging
from pathlib import Path

from services.loops import evals

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent.parent.parent
AUTO = ROOT / "data" / "jobs" / "auto_lessons.md"
HEADER = ("# Auto-generated lessons (Chotuu learning from its own runs)\n\n"
          "> Written by the self-improvement loop from recent run metrics + failures. REVIEW these — promote the\n"
          "> good ones into lessons.md and delete the rest. Lower trust than the curated playbook.\n\n")
MAX_BLOCKS = 12  # keep only the most recent N dated blocks

_PROMPT = """You are Chotuu's Butler agent reviewing your OWN recent runs to get better. You do real tasks with \
tools (files, PowerShell, a browser via a Chrome bridge, git) on a local, offline setup.

Measured metrics from your recent runs:
{metrics}

Write 2 to 4 NEW, CONCRETE lessons that would prevent the specific failures above from happening again. Rules for \
each lesson:
- start with "- "
- name the exact tool, site, or failure pattern you are reacting to (from the numbers above)
- say what to DO INSTEAD next time, specifically
- no generic advice ("be careful", "double-check"); no restating metrics
If nothing clearly went wrong (healthy numbers, no failures), reply with exactly: NONE"""


def _render_prompt(limit):
    m = evals.metrics(limit)
    if not m.get("runs"):
        return None, m
    return _PROMPT.format(metrics=json.dumps(m, indent=2, ensure_ascii=False)), m


def _usable(text: str) -> bool:
    text = (text or "").strip()
    return bool(text) and not text.upper().startswith("NONE") and "- " in text


def _append(text: str):
    """Append a dated block, keeping only the most recent MAX_BLOCKS blocks."""
    try:
        AUTO.parent.mkdir(parents=True, exist_ok=True)
        body = ""
        if AUTO.exists():
            body = AUTO.read_text(encoding="utf-8", errors="ignore")
            if body.startswith(HEADER):
                body = body[len(HEADER):]
        block = f"## {datetime.date.today().isoformat()}\n{text.strip()}\n\n"
        blocks = [b for b in (body.strip().split("\n## ") if body.strip() else []) if b.strip()]
        # normalise: re-prefix all but the first with "## "
        norm = []
        for i, b in enumerate(blocks):
            norm.append(("## " + b) if (i > 0 or not b.startswith("## ")) else b)
        norm.append(block.strip())
        norm = norm[-MAX_BLOCKS:]
        AUTO.write_text(HEADER + "\n\n".join(norm) + "\n", encoding="utf-8")
        return True
    except OSError as e:
        logger.debug("self_improve: append failed: %s", e)
        return False


async def learn(think, limit=200) -> str:
    """Backend entry (uses the Butler's own async `think`). Returns the new lessons, or "" (fail-open)."""
    prompt, m = _render_prompt(limit)
    if not prompt:
        return ""
    try:
        msg = await think([{"role": "system", "content": "You are a precise engineering reviewer. Be concrete and brief."},
                           {"role": "user", "content": prompt}], [])
        text = (msg.get("content") or "").strip()
    except Exception as e:  # noqa: BLE001
        logger.debug("self_improve: think failed: %s", e)
        return ""
    if not _usable(text):
        return ""
    _append(text)
    logger.info("🧠 self-improvement: wrote %d new lesson line(s) to auto_lessons.md", text.count("\n- ") + 1)
    return text


def _ollama_think(prompt: str, model: str, url: str) -> str:
    import requests
    try:
        r = requests.post(f"{url}/api/chat", timeout=180, json={
            "model": model, "stream": False, "options": {"temperature": 0.3},
            "messages": [{"role": "system", "content": "You are a precise engineering reviewer. Be concrete and brief."},
                         {"role": "user", "content": prompt}]})
        r.raise_for_status()
        return (r.json().get("message", {}).get("content") or "").strip()
    except Exception as e:  # noqa: BLE001
        logger.debug("self_improve: ollama call failed: %s", e)
        return ""


def run_standalone(limit=200) -> str:
    """CLI/nightly entry — talks to Ollama directly so it needs nothing from the running backend. Fail-open."""
    prompt, m = _render_prompt(limit)
    if not prompt:
        return "No Butler runs traced yet — nothing to learn from."
    model, url = "qwen3.5:9b", "http://localhost:11434"
    try:
        cfg = json.loads((ROOT / "data" / "butler.json").read_text(encoding="utf-8"))
        model = cfg.get("fast_model") or cfg.get("model") or model
    except (OSError, ValueError):
        pass
    text = _ollama_think(prompt, model, url)
    if not _usable(text):
        return "Nothing new to learn (brain unavailable or runs look healthy)."
    _append(text)
    return f"Wrote new lessons to {AUTO}:\n\n{text}"


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT / "backend"))
    print(run_standalone())
