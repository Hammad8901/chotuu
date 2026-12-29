"""Loop 2 — Verification. After the Butler produces a result, grade it against a rubric with the LOCAL LLM.
If it fails, hand back a concrete critique so the Butler fixes it before the result is delivered.

Uses the SAME brain as the agent (passed in as `think`), so it stays fully offline. FAIL-OPEN by design:
if the grader errors or returns junk, we DELIVER anyway — a reliability check must never make Chotuu worse
by blocking real, finished work on a flaky judgement."""
import json
import logging
import re

logger = logging.getLogger(__name__)

RUBRIC = """You are a STRICT quality grader for an AI assistant that just finished a task on the user's PC.
Judge ONLY whether the ASSISTANT RESULT actually completes the USER TASK. Check, in order:
1. DONE, not described — it must actually do the task, not explain how the user could. ("You could..." = fail.)
2. COMPLETE — no placeholders ([fill in], TODO, "I will…", "next I would"), nothing left half-finished.
3. GROUNDED — it only claims things the work really produced; no invented files, links, numbers or results.
4. CORRECT — no obvious errors, wrong targets, or parts of the request ignored.

Reply with ONLY a JSON object, nothing else:
{"pass": true or false, "score": 0-10, "problems": "1-2 sentences; empty if pass", "fix": "the exact next actions to fix it; empty if pass"}"""


def _extract_json(text: str):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


async def verify(task: str, result: str, think, min_score: int = 7) -> dict:
    """Grade `result` against `task`. Returns {"ok", "score", "problems", "fix"}; ok=True means deliver.
    `think(messages, tools)` is the agent's own brain callable (async), returning an assistant message dict."""
    try:
        messages = [
            {"role": "system", "content": RUBRIC},
            {"role": "user", "content": f"USER TASK:\n{str(task)[:3000]}\n\nASSISTANT RESULT:\n{str(result)[:6000]}"},
        ]
        msg = await think(messages, [])
        content = msg.get("content") if isinstance(msg, dict) else str(msg)
        data = _extract_json(content)
        if not data:
            logger.info("verifier: no JSON verdict, delivering (fail-open)")
            return {"ok": True, "score": None, "problems": "", "fix": ""}
        score = data.get("score")
        passed = bool(data.get("pass")) or (isinstance(score, (int, float)) and score >= min_score)
        return {
            "ok": passed,
            "score": score if isinstance(score, (int, float)) else None,
            "problems": str(data.get("problems", ""))[:500],
            "fix": str(data.get("fix", ""))[:800],
        }
    except Exception as e:
        logger.warning(f"verifier errored, delivering anyway (fail-open): {str(e)[:150]}")
        return {"ok": True, "score": None, "problems": "", "fix": ""}
