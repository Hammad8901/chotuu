# Phases: what's built, what's skipped, what's left

_Last updated: 27 Nov 2026_

| Phase | What it is | Status |
|---|---|---|
| **1** | Basic chat app: type a message, get an answer, on your own PC | ✅ Done |
| **1.5** | Personality + memory (Chotuu learns about you), one-click launcher | ✅ Done |
| **2** | Skills: 29 skills such as PDF, Word, PowerPoint and Excel. Chosen automatically or with `/name`. Run-code button, file downloads | ✅ Done |
| **2.5** | Code search: point Chotuu at a code project, ask questions about it | ✅ Done |
| **3** | Pictures: make pictures (Chroma1-HD / FLUX) | ✅ Done |
| **3+** | Picture upgrade: edit any picture (Qwen-Image-Edit-2511), enlarge 2× (Real-ESRGAN), Draft/Standard/Max quality | ✅ Done (live-app test still to do) |
| **4** | Video generation | ⏭️ **Skipped**, your choice (replaced by the picture upgrade) |
| **5** | **Butler agent**: Chotuu does tasks itself in its own Chrome window (LinkedIn/Indeed job applications, forms) and on files, commands and git. Plus **Autopilot**: set permissions once, it works alone overnight and pings your phone if it needs you | ✅ Done (27 Nov 2026). See [modules/12](modules/12-butler-and-autopilot.md) |

**All planned phases are finished.**

### Extras added along the way (not in the original plan)
- Smart brain (Qwen3.6-35B) tuned to about 44 tokens/sec (≈ 33 words/sec)
- JARVIS read-aloud voice, on CPU, with no slowdown to the graphics card
- Themes, the animated Chotuu character, dark/light mode
- Phone access at `https://chotuu.local`
- Password lock (see [HOW_TO_LOCK.md](HOW_TO_LOCK.md))
- Web search, image search, reading web pages
- Health checker (`doctor.py`)

### Small things still open
- Try picture **editing** and the **Draft / Standard / Max** buttons in the real app. They pass tests but haven't been used through the app yet.
- **Butler on LinkedIn:** log in once in Chotuu's Chrome, then do a first supervised run (`/do apply to 2 jobs on LinkedIn`)
  before trusting Autopilot overnight. Indeed's search and apply flow is tested up to its login page.
- For job applications, put your current CV on your PC and set its path in `data\butler_profile.md`.

### Deliberately postponed
_Only start these after using Chotuu every day for a few weeks:_
- **vLLM**: a faster engine for running the brain
- **NVFP4**: a newer, smaller model format for the RTX 50-series card
- **Training Chotuu on your feedback** (KTO / GRPO)
