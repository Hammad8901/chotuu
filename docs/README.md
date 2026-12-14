# Chotuu: Start Here

Chotuu is your personal AI assistant. It runs **completely on this PC**: no internet AI services and no monthly fees.
Your chats, pictures and memory never leave the computer, except when you ask it to search the web.

This folder explains the whole project in plain language, one part ("module") at a time.
You do not need to be a programmer to read it. Each page tells you:

- **what that part does**
- **where its files are**
- **what is safe for you to change**, and how
- **what not to touch**

---

**New here? Read the [complete guide](GUIDE.md) first.**

## The guides

| Guide | Read it when you want to… |
|---|---|
| [HOW_TO_LOCK.md](HOW_TO_LOCK.md) | change the password, or remove the lock |
| [PHASES.md](PHASES.md) | see what's built, what was skipped, what's left |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | fix something that stopped working |
| [modules/01-starting-chotuu.md](modules/01-starting-chotuu.md) | start or stop Chotuu, and see what runs where |
| [modules/02-chat-and-brains.md](modules/02-chat-and-brains.md) | understand how a message becomes an answer, and switch "brains" |
| [modules/03-memory-and-personality.md](modules/03-memory-and-personality.md) | change how Chotuu talks, or what it remembers about you |
| [modules/04-skills.md](modules/04-skills.md) | add, remove or use skills (`/pdf`, `/docx`, …) |
| [modules/05-code-search.md](modules/05-code-search.md) | let Chotuu read and answer questions about a code project |
| [modules/06-pictures.md](modules/06-pictures.md) | make, edit and enlarge pictures; change the picture filter |
| [modules/07-voice.md](modules/07-voice.md) | the read-aloud voice (JARVIS) |
| [modules/08-files-web-and-code.md](modules/08-files-web-and-code.md) | attaching files, web search, running code |
| [modules/09-phone-access.md](modules/09-phone-access.md) | use Chotuu from your phone |
| [modules/10-screen-and-themes.md](modules/10-screen-and-themes.md) | change the look: themes, colours, the Chotuu character |
| [modules/11-health-checks-and-tests.md](modules/11-health-checks-and-tests.md) | check everything is healthy, and run speed tests |
| [modules/13-daily-clips.md](modules/13-daily-clips.md) | the daily automation: clip creators who allow it → upload to your YouTube channel |
| [modules/12-butler-and-autopilot.md](modules/12-butler-and-autopilot.md) | have Chotuu **do** tasks: apply for jobs, files, git, overnight Autopilot with phone pings |

---

## The big picture (one minute)

Chotuu is several small programs that talk to each other:

```
 You (browser on PC or phone)
        │
        ▼
 ┌──────────────┐   ONE program on http://localhost:3000 (window "Chotuu"):
 │   Chotuu     │   • serves the screen you see        (built from folder: frontend)
 │  (backend)   │   • the "manager": decides what to do with each message   (folder: backend)
 └──┬───┬───┬───┘   • restarts itself if it ever crashes
    │   │   │
    │   │   └──► Voice worker     reads replies aloud            (image_worker/tts_worker.py)
    │   └──────► Picture worker   makes / edits / enlarges pictures  (image_worker/worker.py)
    └──────────► Brains           the AI models that write the answers
                   • Smart brain: Qwen3.6-35B (llama.cpp)
                   • Fast brain:  Qwen2.5-Coder-14B (Ollama)
```

The graphics card (12 GB) can't hold the smart brain and the picture models at the same time.
So when you ask for a picture, Chotuu **pauses the brain, draws, then brings the brain back**. That's why the first
reply after a picture is a bit slower.

---

## Where everything lives

Everything is on the **F: drive**, in `F:\local_ai_system`. That's a rule for this project: nothing goes on C:.

| Folder | What's inside | Safe to edit? |
|---|---|---|
| `backend\` | The manager program (Python) | Only the settings this guide points to |
| `backend\services\` | One file per feature (pictures, voice, login, …) | Only the settings this guide points to |
| `frontend\` | The screen (React / JavaScript) | Only the settings this guide points to |
| `image_worker\` | Picture and voice programs | Only the settings this guide points to |
| `data\` | **Your stuff**: chats, memory, pictures, uploads, settings | Yes, see each module |
| `data\chats\` | One file per conversation | Delete a file = delete that chat |
| `data\outputs\` | Pictures and files Chotuu made | Yes |
| `data\uploads\` | Files you attached | Yes |
| `skills\` | Skill instructions (plain text `.md` files) | Yes, see [04-skills](modules/04-skills.md) |
| `models\` | The AI model files (very large) | **No.** Don't rename or move these |
| `backend_env\`, `image_env\` | Python installations | **No** |
| `llama.cpp\` | The program that runs the smart brain | **No** |
| `docs\` | These guides | Yes |

**Before you change any file: make a copy of it first** (for example `image_gen.py` → `image_gen.py.bak`).
If something breaks, put the copy back.

**When do changes take effect?**
| You changed… | What to do |
|---|---|
| A setting in `data\` (`brains.json` aside), the blocklist, `butler_profile.md`, `butler.json` | Nothing. Read fresh every time |
| A `.py` file (backend, personality, skills) or `data\brains.json` | **Restart Chotuu**: close the window called "Chotuu", double-click `Chotuu.bat` |
| A screen file in `frontend\src\` (themes, words on screen) | **Restart Chotuu**. The launcher sees the change and rebuilds the app (about a minute) |

(Chotuu no longer reloads itself on every code save. That used to kill long Autopilot jobs whenever a file changed.)

---

## Words you'll see

| Word | Meaning |
|---|---|
| **Brain / model / LLM** | The AI that writes the answers |
| **Backend** | The behind-the-scenes manager program |
| **Frontend** | The page you look at in the browser (its source is in `frontend\src`; the launcher turns it into the fast "build") |
| **Worker** | A helper program that does one heavy job (pictures, voice) |
| **VRAM** | The graphics card's own memory (12 GB). Most AI work happens here |
| **Port** | A numbered "door" a program listens on, like `3000` (Chotuu) or `443` (phone) |
| **Skill** | A set of written instructions that teaches Chotuu a task (make a PDF, a Word file, …) |
| **`.env` / `_env` folder** | A private Python installation for one part of Chotuu |
