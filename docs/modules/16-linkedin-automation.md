# Module 16: LinkedIn automation

## What it does
Lets Chotuu post to LinkedIn on a schedule, from a queue you control, driving your own logged-in Chrome (via the
Bridge, module 12) — so posts go out in your voice, one at a time, without bursts.

## The content queue (`backend/services/linkedin_queue.py`)
A small, deterministic queue is the single source of truth for scheduled posts. The daily automation calls it as a
subprocess instead of parsing JSON by hand:

| Command | Effect |
|---|---|
| `python -m services.linkedin_queue next` | prints the next pending post as JSON (or `{}` if none) |
| `python -m services.linkedin_queue done <id>` | marks that post as posted, with a timestamp |
| `python -m services.linkedin_queue list` | short status of the whole queue |
| `python -m services.linkedin_queue add --text .. --image ..` | append a post |

Posts go out **oldest-first**, **one per run** — which keeps LinkedIn happy and makes the behaviour easy to reason
about. The queue data itself lives under `data/` and is private; this module is just the engine.

## How posting works
A scheduled automation (module 9) wakes up, asks the queue for the next post, opens LinkedIn in your Chrome through
the Bridge, types the exact text, and (for image posts) hands off the picture step. Nothing is posted that didn't come
from the queue, and your password is never typed by the agent — you stay signed in yourself.
