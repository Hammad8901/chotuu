# Module 12: The Butler and Autopilot (Phase 5)

## What it does
The Butler makes Chotuu **do things itself** instead of telling you how:
- **Websites in its own Chrome window:** apply for jobs on LinkedIn and Indeed, fill forms, search, click, upload your CV
- **Files and folders:** find, read, create, rename, move, organise, delete (to a trash you can undo)
- **Commands and git:** run PowerShell commands; git status, commit, branches, push

It works step by step. You see every step in the chat: ✓ done, ✗ error, ⊘ denied.

## Making Shorts / Reels clips
The Butler uses your clipper at **`F:\gta6-clipper`**. Just ask, e.g. *"make 3 clips from https://youtube.com/…"* or
*"make a clip from F:\videos\stream.mp4, creator XYZ"*. Long videos: it finds the most exciting moments by loudness.
Short videos: clipped whole. Every clip is 1080×1920 with **word-by-word subtitles** (the spoken word lights up yellow)
and a title at the top. The clips **play right in the chat** (with a Save button) and are also in `F:\gta6-clipper\out`.
- Look and quality: `F:\gta6-clipper\config.yaml` (`render` = frame style/quality, `subtitles` = font, size,
  colours, words per line, position; `hook` = the title at the top). A backup of the old file is `config.yaml.bak`.
- Only clip creators who allow clipping, and credit them (the Butler does both).
- What was fixed (28 Nov 2026): subtitles never worked (Vosk was never set up; now faster-whisper with real word
  timings); videos stuttered (35% duplicated frames from forcing 60 fps + two encodes; now one encode at the source's
  own frame rate on the GPU encoder, 3-4x faster).

## Two ways to use it
| | **Butler** (`/do …`) | **Autopilot** (`/auto …`) |
|---|---|---|
| For | Tasks while you watch | Overnight / away. No input needed |
| Risky steps | Asks you each time (Allow / Allow all / Deny) | You tick permissions **once** at the start. Anything else pings your **phone** |
| Questions | Asks you in the chat | Decides itself from your details. Only truly human things (login, CAPTCHA) ping your phone. No answer in 30 min → it skips that item and carries on |
| Step limit | 60 | 600 steps / 10 hours |

You don't always need the command. Just say it ("apply to 10 ML jobs on LinkedIn", "organise my Downloads folder").
Words like *overnight*, *autopilot*, *without asking me*, *while I sleep* switch on Autopilot automatically.
After it stops, say **"continue"** to resume.

### Starting Autopilot
1. Send e.g. `/auto apply to 20 AI/ML engineer jobs in my city or remote on LinkedIn and Indeed`.
2. Chotuu shows **one card**: its plan, the permissions this task needs (pre-ticked), and any questions it can't
   answer itself. Tick/untick, answer, press **Start Autopilot**.
3. Go to sleep. The PC is kept awake while it works (the screen can still switch off). Closing the browser tab
   doesn't stop it.
4. In the morning, read the report in the chat and the tracker (see below). Your phone also gets a "Chotuu finished" ping.

### Permissions you can pre-approve
| Permission | Covers |
|---|---|
| submit | Final Submit / Send / Confirm buttons (job applications, forms) |
| upload | Uploading files **other than** your CV (the CV in your details always uploads freely) |
| overwrite | Changing or replacing existing files |
| move_delete | Moving, renaming, deleting files |
| commands | Running PowerShell commands |
| git_change | git add / commit / branch / merge |
| git_push | git push to the online remote |

**Never automatic, always asked (phone on Autopilot):** payment pages, logins, CAPTCHAs.
**Never done at all:** typing passwords, solving CAPTCHAs, creating accounts, touching Chotuu's own password/models folders.

## One-time setup

### 1. Connect your own Chrome (once, 1 minute)
The Butler works in **your normal Chrome**, so it's already logged in to LinkedIn, Indeed, Gmail and the rest.
It connects through a tiny extension that lives in `F:\local_ai_system\chrome_bridge`:
1. In Chrome, open **`chrome://extensions`**.
2. Switch on **Developer mode** (top right).
3. Click **Load unpacked** and choose the folder **`F:\local_ai_system\chrome_bridge`**.
4. A "Chotuu Bridge" icon appears. Click it: it should say **Connected to Chotuu** (Chotuu must be running).
   Chotuu's settings panel also shows "✓ Your Chrome is connected".

How it behaves:
- It opens its **own tabs** in a cyan **"Chotuu"** tab group and works only there (plus tabs those tabs open, e.g.
  "apply on company site"). **Your other tabs are never touched.**
- Chrome shows a bar saying *"Chotuu Bridge started debugging this browser"* while it works. That's Chrome's own
  safety notice; leave it. (Pressing *Cancel* there stops Chotuu's current page action.)
- If Chrome is closed when a task starts, Chotuu opens it for you.
- The extension only talks to Chotuu on this PC, and both sides prove a shared secret (`chrome_bridge\pairing.json`,
  made by Chotuu) before anything happens. No other program can use it to control your browser.
- Prefer a separate browser? Set `"browser": "chotuu"` in `data\butler.json` to use Chotuu's own Chrome profile
  (`data\chrome_profile`) instead. You then log in to sites there once.

### 2. Fill in your details
Open **`F:\local_ai_system\data\butler_profile.md`** in Notepad. It holds what goes into forms: CV path, phone,
notice period, salary, and so on. **Blank lines are never invented**: Chotuu asks, or on Autopilot skips jobs
that need them. Keep the CV path pointing to your **current** CV.

### 3. Phone pings (for Autopilot)
1. Install the free **ntfy** app (Play Store / App Store). No account needed.
2. In Chotuu: round theme button → **Phone pings (Autopilot)** → **Show my topic + send a test ping**.
3. In ntfy tap **+** and subscribe to that topic (looks like `chotuu-6b7d…`). You should get the test ping.
4. When a ping comes, tap it. It opens `https://chotuu.local` (phone on home Wi-Fi, logged in). A card at the top
   shows what's waiting: **Allow / Deny**, or type an answer. A status bar there also shows progress and a **Stop** button.

Pings only say **"Chotuu needs you"**. No task details leave your PC. (To include short details, set
`"details": true` under `"phone_ping"` in `data\butler.json`.)

## The job tracker
Every application is logged in **`F:\local_ai_system\data\job_applications.csv`** (opens in Excel): date, site,
company, role, location, link, status (`applied`, `skipped`, `needs-user`, `failed`) and notes.
Chotuu checks it before applying, so it never applies to the same job twice.
`needs-user` means the job needs you (external site with its own account, an assessment, …).

## Files
| File | What it does |
|---|---|
| `backend\services\butler_agent.py` | The Butler's brain loop, its instructions, the permission rules (`needs_approval`), Autopilot |
| `backend\services\butler_tools.py` | Files, folders, commands, git, the job tracker, the folder safety rules |
| `backend\services\browser_tools.py` | The browser actions (open, read, click, type, upload) for your Chrome or Chotuu's |
| `backend\services\chrome_bridge.py` | The secure link to the extension in your Chrome |
| `chrome_bridge\` | The **Chotuu Bridge** extension you load into Chrome (`pairing.json` = its secret, don't share it) |
| `backend\services\notify.py` | Phone pings (ntfy) |
| `frontend\src\components\ButlerBanner.jsx` | "Running / waiting for you" bar (works on the phone) |
| `data\butler.json` | **Settings** (below) |
| `data\butler_profile.md` | **Your details** for forms |
| `data\job_applications.csv` | The tracker |
| `data\butler_trash\` | Everything the Butler deleted or overwrote, with a note of where it came from |
| `data\chrome_profile\` | Chotuu's Chrome logins. Delete to log out of everything |

## Safe to change: `data\butler.json`
| Setting | Default | Meaning |
|---|---|---|
| `browser` | `"own"` | `"own"` = your Chrome (extension), `"chotuu"` = Chotuu's separate Chrome profile |
| `browser_fallback_to_chotuu_chrome` | `false` | If your Chrome can't connect, use Chotuu's instead of stopping |
| `allowed_folders` | `["F:\\"]` | The only places the Butler may touch. Add more, e.g. `"C:\\Users\\<you>\\Desktop"` |
| `max_steps` | `60` | Butler step limit per task |
| `autopilot_max_steps` / `autopilot_max_hours` | `600` / `10` | Autopilot limits |
| `autopilot_wait_minutes` | `30` | How long it waits for your phone answer before skipping |
| `autopilot_grants` | last choice | Remembered permission ticks |
| `phone_ping` | auto-created | ntfy topic/server; `"enabled": false` turns pings off |

Restart isn't needed. It's re-read for every task.

## Undo something
- **A deleted/overwritten file:** look in `data\butler_trash\<time>\`. `ORIGINAL_LOCATION.txt` says where it came from.
  Move it back.
- **A git change:** `git log` shows the commit; ask Chotuu to revert it.
- **A job application:** can't be unsent. That's why "submit" is a permission you choose.

## Good to know
- **LinkedIn and Indeed don't like automation.** Applying in bulk can get an account limited. Keep batches reasonable
  (about 15–30 a day) rather than hundreds.
- It uses the **smart brain** only (needs Qwen3.6-35B). Each step takes a few seconds; a job application is roughly 1–3 minutes.
- Pressing **Stop** in the chat (or in the phone's status bar) stops it after the current step.
