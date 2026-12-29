# Module 17: Job & scholarship application tooling

## What it does
Gives the Butler the tooling to find roles, fill application forms in your own Chrome, and keep an honest record of
every application — so it can prepare (or, with your approval, submit) applications and never apply to the same place
twice.

## The tracker (`backend/services/butler_tools.py`)
A simple, local CSV tracker underpins the whole flow:

| Helper | What it does |
|---|---|
| `log_application(...)` | appends one row (company, role, location, url, status, notes, date) to the tracker |
| `applied_before(url, company, role)` | de-dupe check — has this role already been logged? |
| `list_applications()` | reads the tracker back for a summary / dashboard |
| `TRACKER_FIELDS` | the fixed column set, so every row is consistent |

Statuses are honest by design: `applied` only after a real, visible confirmation; otherwise `prepared` (filled and
waiting for you to submit) or `skipped` (with the reason). The tracker file itself lives under `data/` and is private.

## How a run works
Working one role at a time, Chotuu checks the tracker first (skip if already applied), opens the role, fills every
field it can from your stored profile, uploads your CV, answers screening questions, and either stops before Submit
for you to approve or logs it as `prepared`. It never creates accounts, types passwords, solves CAPTCHAs, or spends
money — those it hands to you.

## Reliability
Job runs read an accumulating `lessons.md` playbook (kept private) before each session, so hard-won tactics —
per-platform quirks, what to skip, how to recover — carry forward instead of being relearned every time.
