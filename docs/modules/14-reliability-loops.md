# Module 14: Reliability loops (self-checking agent)

## What it does
Makes the Butler agent trustworthy enough to run on its own. Instead of blindly doing steps and hoping, Chotuu now
watches its own work: it grades its result before handing it over, records every run, learns what tends to fail, and
stops itself if it gets stuck. Everything here is **local** and **fail-open** — if a check ever errors, the task still
goes through; the safety layer can never block real work.

## The four loops
| Loop | File | What it does |
|---|---|---|
| **Verify** | `backend/services/loops/verifier.py` | After the agent produces an answer, a quick pass grades it against the task (0–10). If it falls short, the agent gets that feedback and retries — up to a small limit. |
| **Trace** | `backend/services/loops/trace.py` | Every run and every step is written to a local trace (task, tools used, outcomes, timing), so a run can be inspected after the fact. |
| **Evals + insights** | `backend/services/loops/evals.py`, `insights.py` | Turns the traces into signal: which kinds of tasks succeed, which tools error most, where time goes — so weaknesses are visible instead of guessed at. |
| **Guard** | `backend/services/loops/guard.py` | Stuck-loop detection (the same action firing in a circle gets a nudge, then a hard stop) plus crash-safe checkpoints so a long run can resume instead of starting over. |
| **Self-improve** | `backend/services/loops/self_improve.py` | Nightly, turns the recorded metrics + failures into concrete, agent-facing *lessons* and appends them to a separate, review-first file so the agent gets better from its own runs. Fail-open; never edits the human-curated playbook. |

## How it's wired
The agent loop imports these and uses them around each step: the guard watches for repeats, the tracer logs, and the
verifier grades the final answer before delivery. Thresholds (verify score, retry count, loop nudge/stop limits,
whether tracing/checkpoints are on) are read from `data/butler.json`, so each can be tuned or turned off without code
changes.

## Why it matters
A demo agent that works once is easy. An agent you can leave running needs to know when it's going in circles, when
its own output isn't good enough, and what it keeps getting wrong. These loops are that difference — small, local, and
designed to never get in the way of the task itself.
