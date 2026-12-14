# Module 11: Health checks and speed tests

## The doctor: "is everything OK?"
Checks the graphics card, the Python installations, models, brains and workers, and prints a PASS / WARN / FAIL list.

Run in PowerShell:
```
cd F:\local_ai_system\backend
F:\local_ai_system\backend_env\Scripts\python.exe doctor.py
```
The last line says **HEALTHY** or **BROKEN**, with how many checks failed. WARN lines are fine; FAIL lines need fixing.
**Run this first whenever something seems wrong.**

## Speed tests (only needed if you change brain settings)
| File | What it tests | Results saved to |
|---|---|---|
| `backend\bench_ncmoe.py` | Smart-brain speed for different `--n-cpu-moe` values | `bench\results\ncmoe-sweep.json` |
| `backend\bench_ctx.py` | Smart-brain memory use and speed with 32k context | printed on screen |
| `backend\overnight_test.py` | Picture editing + enlarging work end to end | `bench\results\overnight.log` |

Close Chotuu's smart brain before running speed tests. `bench_ncmoe.py` refuses to start if the graphics card is busy.

### Last measured (24 Nov 2026)
| `--n-cpu-moe` | Speed | Graphics memory | Verdict |
|---|---|---|---|
| 20 | 45.8 tokens/s | 11.1 GB | Too tight |
| **22** | **43.8 tokens/s** | **10.4 GB** | **In use** |
| 24 | 40.9 tokens/s | 9.7 GB | Safe, slower |
| 16 | 20.6 tokens/s | doesn't fit | Very slow |

_(A "token" is a piece of a word, so 44 tokens/s is roughly 33 words per second.)_

### Reply speed (time until the first word appears), 28 Nov 2026
| Situation | Before | After the speed pass |
|---|---|---|
| First message after starting Chotuu | ~18 s (brain loading) | ~1 s once the background pre-load is done (it starts 3 s after Chotuu and takes ~15 s) |
| Normal chat message | ~2 s | **~0.5 s** (no routing step for plain chat) |
| Message that needs routing (picture, file, web, task) | ~2 s | ~1.3–2 s (the brain re-reads ~60 tokens instead of ~1,000) |
| Same web search again within 15 min | ~7 s | instant (cached) |
| Sidebar chat list | re-read every chat file | only changed chats are re-read |
