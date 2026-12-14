# Module 7: Read-aloud voice

## What it does
Chotuu can read its replies out loud. The default voice is **JARVIS** (a free community voice in the style of the films).
It runs on the processor, not the graphics card, so it works even while a picture is being drawn, and speaks about 5×
faster than real time.

There are also four British voices (Kokoro: George, Lewis, Daniel, Fable). These use the graphics card, so they're
unavailable while a picture is being drawn.

## How to use it
- Click **🔊** under any reply to hear it. Click again to stop.
- **Read every reply automatically:** round theme button → **Read replies aloud** → tick **Read every reply automatically**.
- Same panel: choose the **voice**, press **Test**, move the **Speed** slider, and tick/untick **Suit effect** (a JARVIS-style radio sound).

## Files
| File | What it does |
|---|---|
| `image_worker\tts_worker.py` | The voice worker (port 8101). Turns text into sound |
| `backend\services\tts.py` | Starts the worker when needed, and cleans text before speaking (removes code blocks, symbols…) |
| `frontend\src\voice\voice.js` | Plays the sound in the browser, plus the voice list and the short "voice lines" |
| `models\voices\jarvis\jarvis-high.onnx` | The JARVIS voice file |

## Safe to change
- **Default voice and speed:** at the top of `frontend\src\voice\voice.js`, in `READ_VOICES`. The first voice is the default.
- **The short spoken reactions** ("on it", "done"): **Voice lines** in the theme panel.

## Licence note
The JARVIS voice is for **personal, non-commercial use only**. Don't use it in anything you sell or publish.
