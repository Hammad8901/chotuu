"""Loop Engineering for Chotuu — reliability layer around the Butler agent.

Four nested loops (all local, no cloud):
  1. Agent loop        — already in butler_agent.run()  (observe → think → act)
  2. Verification loop — verifier.py  (grade result vs. rubric, retry with feedback before delivery)
  3. Event-driven loop — the automations system in main.py (triggers → deliver)
  4. Hill-climbing loop — trace.py / evals.py / insights.py (trace → eval → improve)

Design goals: fully offline (local LLM as grader/insights brain, SQLite/JSONL on F:), fail-open
(never let a flaky reliability check block real work), and bolt-on (no rewrite of the working Butler).
"""
