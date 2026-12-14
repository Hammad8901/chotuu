# Module 6: Pictures (make, edit, enlarge)

## What it does
| Job | Model | Time |
|---|---|---|
| **Make** a new picture | **Chroma1-HD** (default, best quality) or **FLUX.1-schnell** (fastest) | Chroma about 1–2 min, FLUX about 15 s |
| **Edit** a picture (yours or one Chotuu made) | **Qwen-Image-Edit-2511** | First edit about 2 min (loading), then about 35 s |
| **Enlarge 2×** | **Real-ESRGAN** | 2–10 s |

All of it runs on your graphics card. While a picture is being made, the brain is paused (the card can't hold both) and
comes back afterwards.

## How to use it
- **Make:** just ask ("draw a tea stall in the rain at night"), or type `/imagine <description>`.
- **Edit:**
  - Click **✏️ Edit this** under any picture, then type the change ("make it sunset").
  - Or **attach a photo** (paperclip button) and say what to change.
  - Or type `/edit <change>` to edit the last picture in the chat.
- **Enlarge:** click **⤢ Upscale 2×** under a picture.
- **Settings:** round theme button at the top right → **Image engine** → choose Chroma or FLUX, and **Draft / Standard / Max**.

| Quality | Chroma steps | FLUX steps | Use for |
|---|---|---|---|
| Draft | 18 | 4 | Quick ideas |
| Standard | 30 | 4 | Normal |
| Max | 42 | 6 | Final pictures (slower) |

Sizes: **square** 1024×1024, **portrait** 832×1216, **landscape** 1216×832. Just say "portrait" or "landscape" in your request.

## Where pictures go
- Made/edited pictures: `F:\local_ai_system\data\outputs\` (`chotuu_….png`, `chotuu_edit_….png`)
- Photos you attached: `F:\local_ai_system\data\uploads\`

## Files
| File | What it does |
|---|---|
| `backend\services\image_gen.py` | The **picture manager**: the filter, quality settings, sizes, and talking to the worker |
| `image_worker\worker.py` | The **picture worker**: loads the models and actually draws. Runs in its own Python (`image_env`) |
| `image_worker\download_all.py` | Re-downloads model files if any go missing |
| `models\chroma\`, `models\flux\`, `models\qwen_edit\`, `models\upscale\` | The model files (about 60 GB). **Don't move** |
| `data\image_worker.log` | Look here if a picture fails |

---

## The picture filter

Every request goes through two checks before anything is drawn:

### 1. Your blocklist: fully yours to edit
File: **`F:\local_ai_system\data\image_blocklist.txt`**

- One word or phrase per line. Matching ignores upper/lower case and only matches whole words.
- Lines starting with `#` are notes and are ignored.
- Takes effect **immediately**. No restart.

Example:
```
# things I never want pictures of
spider
blood
clown
```
- **Add a rule:** add a line.
- **Remove a rule:** delete the line (or put `#` in front of it to switch it off for now).

### 2. The two fixed limits: always on
These live in `backend\services\image_gen.py` and are **not** meant to be edited:
1. No sexual content involving **minors**.
2. No sexual or nude images of **real, identifiable people**. Because Chotuu can't tell who is in a photo you upload,
   **sexual/nude edits of uploaded photos are always refused**.

Everything else, including adult content of fictional adults, is allowed. These two are the only fixed limits.

How the check works: the brain reads your request and answers three yes/no questions ("sexual?", "minor?", "real
person?"). A keyword list backs it up in case the brain misses something. The code is in `blocked_reason` (new
pictures) and `edit_blocked_reason` (edits).

---

## Safe to change (in `backend\services\image_gen.py`)
| Setting | What it changes |
|---|---|
| `QUALITY_STEPS` | Steps for Draft/Standard/Max. More steps = slower but more detailed |
| `ASPECTS` | The picture sizes (keep both numbers divisible by 16) |

In `image_worker\worker.py`:
| Setting | Now | Meaning |
|---|---|---|
| `IDLE_EXIT_SECONDS` | `15 * 60` | The picture worker closes after 15 min unused to free memory. Next picture reloads (slower) |

## Don't touch
- The `EDIT` and `LIGHTNING_SCHEDULER` blocks in `worker.py`. They were tuned to make editing fit in 12 GB.
- The model folders.
- **Never `pip install` anything into `image_env` without pinning torch.** That once replaced the graphics-card version of
  torch with a CPU-only one and broke all pictures. See TROUBLESHOOTING.
