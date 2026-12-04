# Chotuu: the complete guide

Chotuu (چھوٹو, "the little one") is a private AI assistant that runs entirely on your own Windows PC.

**Contents**
1. [What it is for](#1-what-it-is-for)
2. [What works offline](#2-what-works-offline)
3. [What is inside](#3-what-is-inside)
4. [Hardware: minimum to best](#4-hardware-minimum-to-best)
5. [Installation, step by step](#5-installation-step-by-step)
6. [Downloading the models](#6-downloading-the-models)
7. [First start](#7-first-start)
8. [Using Chotuu](#8-using-chotuu)
9. [Phone access](#9-phone-access)
10. [Optional extras](#10-optional-extras)
11. [Configuration files](#11-configuration-files)
12. [Security and privacy](#12-security-and-privacy)
13. [Troubleshooting](#13-troubleshooting)
14. [Backup, update, uninstall](#14-backup-update-uninstall)
15. [Known limits](#15-known-limits)
16. [Licences](#16-licences)

---

## 1. What it is for

Chotuu is built for everyday use when a cloud assistant is the wrong tool:

| Situation | Why Chotuu |
|---|---|
| **Everyday questions and small problems** | Ask, get an answer, no account, no quota. |
| **Basic tasks with no internet** | Chat, code help, documents, pictures and your own files keep working offline. |
| **Saving paid tokens** | Routine work (drafts, explanations, small scripts, summaries) stays local, so paid assistants such as Claude are kept for the hard jobs. |
| **Sensitive topics** | Conversations stay on your disk. Incognito chats are not saved at all. |
| **Jobs that run by themselves** | Scheduled tasks in plain words, with a written report afterwards. |

It is not a replacement for the strongest cloud models. A 12 GB graphics card runs very capable open models, but expect
more mistakes on long reasoning, large codebases and recent events.

## 2. What works offline

| Works with no internet | Needs internet |
|---|---|
| Chat with both brains | Web search and reading pages |
| Memory and your profile | AI news on the welcome screen |
| Attaching and reading files, building Word / PDF / Excel / PowerPoint | Wallpaper downloads |
| Code search over a project folder | Adding or downloading models |
| Making, editing and enlarging pictures | Phone pings (ntfy) |
| Read-aloud voice | Browser tasks on websites |
| Phone access on your home Wi-Fi | YouTube features |

Everything in the left column needs the models downloaded first.

## 3. What is inside

```
 Browser on the PC, or the phone app on the same Wi-Fi
            |
            v
 Chotuu backend (FastAPI)  ----  serves the React interface      http://localhost:3000
   |        |         |          HTTPS gateway for phones        https://chotuu.local  (443)
   |        |         |
   |        |         +--> Voice worker      (starts on demand, port 8101)
   |        +------------> Picture worker    (starts on demand, port 8100)
   +---------------------> Chat brains
                            smart: llama.cpp llama-server  (port 8090)
                            fast:  Ollama                  (port 11434)
```

| Folder | Contents |
|---|---|
| `backend/` | The server: chat, routing, the Butler agent, automations, model manager |
| `frontend/` | The interface (React) |
| `image_worker/` | Picture generation and editing, local-edit masking, voice, download scripts |
| `chrome_bridge/` | Chrome extension so the Butler can work in your own Chrome |
| `mobile/` | Small Android app that opens Chotuu |
| `docs/` | This guide and one page per module |
| `data/` | **Your** chats, memory, settings and outputs. Never committed to git |
| `models/`, `llama.cpp/`, `tor/` | Large downloads. Never committed to git |

A graphics card with 12 GB cannot hold the large chat model and a picture model at once. Chotuu pauses the chat brain,
draws, then brings the brain back. The first reply after a picture therefore takes a little longer.

## 4. Hardware: minimum to best

**Only the "reference" tier has actually been tested.** The other rows are estimates from model sizes; treat them as a
starting point, not a promise.

| Tier | Graphics card | RAM | Free disk | What to expect |
|---|---|---|---|---|
| **Minimum** (estimate) | none | 16 GB | 20 GB | Chat only, with a small model (about 7B) through Ollama. Slow. No practical picture generation. |
| **Entry** (estimate) | NVIDIA 8 GB (RTX 3060 Ti / 4060) | 16–32 GB | 40 GB | A 7–8B chat model on the GPU; SDXL; FLUX schnell is tight. Skip the large brain and the picture editor. |
| **Reference (tested)** | NVIDIA RTX 5070, 12 GB | 32 GB | 130 GB | Everything in this guide. |
| **Comfortable** (estimate) | NVIDIA 16 GB | 64 GB | 200 GB | Faster large brain (fewer layers left in RAM), bigger quantizations, less model swapping. |
| **Best** (estimate) | NVIDIA 24–32 GB (3090 / 4090 / 5090) | 64–128 GB | 500 GB+ | Large brain mostly on the GPU, higher quality editor quantizations, room for video models. |

Other requirements: Windows 10 or 11 (64-bit), a recent NVIDIA driver, and an SSD for the model folder. AMD and Apple
hardware are not supported as written.

### Measured on the reference machine

| Job | Result |
|---|---|
| Smart brain (Qwen3.6-35B-A3B) | about 40–45 tokens per second; roughly 10 s to wake |
| Fast brain (Qwen2.5-Coder-14B) | about 60 tokens per second |
| Chroma1-HD picture | about a minute |
| FLUX.1-schnell picture | about 15 s |
| Picture edit, standard | 35–55 s once loaded (1–2 minutes the first time) |
| Picture edit, "Max detail" | about 6 minutes |
| FLUX.1-dev and SDXL | installed and listed; speed not measured |

### Disk space by feature

| Feature | Approximate size |
|---|---|
| Smart brain | 18 GB |
| Fast brain (Ollama) | 9 GB |
| Chroma1-HD (default pictures) | 17 GB |
| FLUX.1-schnell | 17 GB |
| FLUX.1-dev (shares FLUX schnell's encoders) | 8 GB |
| Stable Diffusion XL | 7 GB |
| Picture editor | 29 GB |
| Local-edit mask model, upscaler, voice | under 1 GB |
| Python environments | 6 GB |

Install only what you want. Chotuu lists only the picture engines whose files are present.

## 5. Installation, step by step

> **Install location.** Several files assume Chotuu lives at **`F:\local_ai_system`**. Use that path. To use another
> drive, search the code for `F:\` and change those paths (`Chotuu.bat`, `backend/run_backend.bat`, `backend/doctor.py`,
> a few services, `image_worker/`, `mobile/build_apk.py`).

### 5.1 Install the prerequisites
1. **NVIDIA driver**: the current Game Ready or Studio driver.
2. **Python 3.12** (tested with 3.12.2). Tick "Add Python to PATH".
3. **Node.js** (tested with v26) for building the interface.
4. **Git** for Windows. Phone pings also use the `curl` that ships with Git.
5. **Ollama** from ollama.com.
6. **Google Chrome**, if you want the Butler to browse.

### 5.2 Get the code
```powershell
git clone <your-repository-url> F:\local_ai_system
cd F:\local_ai_system
```

### 5.3 Backend environment
```powershell
python -m venv backend_env
.\backend_env\Scripts\python.exe -m pip install --upgrade pip
.\backend_env\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend_env\Scripts\python.exe -m playwright install chromium
```

### 5.4 Picture and voice environment
```powershell
python -m venv image_env
.\image_env\Scripts\python.exe -m pip install --upgrade pip
.\image_env\Scripts\python.exe -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128
.\image_env\Scripts\python.exe -m pip install -r image_worker\requirements.txt
```
Check the GPU is visible (should print `True`):
```powershell
.\image_env\Scripts\python.exe -c "import torch; print(torch.cuda.is_available())"
```

### 5.5 llama.cpp (smart brain)
1. Open the llama.cpp releases page on GitHub and download the **Windows CUDA** build and its CUDA runtime archive.
2. Unzip both into `F:\local_ai_system\llama.cpp\` so that `llama.cpp\llama-server.exe` exists.

### 5.6 Fast brain and code search (Ollama)
```powershell
ollama pull qwen2.5-coder:14b
ollama pull qwen3-embedding:0.6b
```

### 5.7 The interface
```powershell
cd F:\local_ai_system\frontend
npm install
npm run build
cd ..
```

## 6. Downloading the models

### 6.1 The main set (one command)
This fetches Chroma1-HD, the smart brain and the picture editor, and resumes if your connection drops:
```powershell
.\image_env\Scripts\python.exe image_worker\download_all.py
```
To fetch only part of it, add text from a repository name, for example `download_all.py Qwen3.6`.

| What | Hugging Face repository | Goes to |
|---|---|---|
| Smart brain | `unsloth/Qwen3.6-35B-A3B-GGUF` → `Qwen3.6-35B-A3B-UD-IQ4_XS.gguf` | `models\llm\` |
| Chroma1-HD | `silveroxides/Chroma1-HD-GGUF` → `Chroma1-HD-Q6_K.gguf` | `models\chroma\` |
| Chroma base parts | `lodestones/Chroma1-HD` | `models\chroma\base\` |
| Editor | `unsloth/Qwen-Image-Edit-2511-GGUF` → `qwen-image-edit-2511-Q4_K_M.gguf` | `models\qwen_edit\` |
| Editor speed-up | `lightx2v/Qwen-Image-Edit-2511-Lightning` → `...4steps-V1.0-bf16.safetensors` | `models\qwen_edit\` |
| Editor base parts | `Qwen/Qwen-Image-Edit-2511` | `models\qwen_edit\base\` |

`models\chroma\base\transformer\` and `models\qwen_edit\base\transformer\` need only `config.json`.

### 6.2 FLUX.1-schnell (optional)
The base repository asks you to accept its terms: sign in on huggingface.co, open `black-forest-labs/FLUX.1-schnell`,
accept, then run `.\image_env\Scripts\hf.exe auth login` once.
```powershell
$hf = ".\image_env\Scripts\hf.exe"
& $hf download city96/FLUX.1-schnell-gguf flux1-schnell-Q5_K_S.gguf --local-dir models\flux
& $hf download black-forest-labs/FLUX.1-schnell --include "model_index.json" --include "scheduler/*" --include "text_encoder/*" --include "text_encoder_2/*" --include "tokenizer/*" --include "tokenizer_2/*" --include "vae/*" --include "transformer/config.json" --local-dir models\flux\base
```

### 6.3 FLUX.1-dev (optional, non-commercial licence)
It reuses FLUX schnell's encoders, so do 6.2 first.
```powershell
$hf = ".\image_env\Scripts\hf.exe"
& $hf download city96/FLUX.1-dev-gguf flux1-dev-Q5_K_S.gguf --local-dir models\flux_dev
$s = "F:\local_ai_system\models\flux\base"; $b = "F:\local_ai_system\models\flux_dev\base"
New-Item -ItemType Directory -Force "$b\transformer","$b\scheduler" | Out-Null
foreach ($d in "text_encoder","text_encoder_2","tokenizer","tokenizer_2","vae") { New-Item -ItemType Junction -Path "$b\$d" -Target "$s\$d" | Out-Null }
Copy-Item "$s\model_index.json" "$b\"
(Get-Content "$s\transformer\config.json" -Raw) -replace '"guidance_embeds": false','"guidance_embeds": true' | Set-Content "$b\transformer\config.json" -Encoding ascii
'{"_class_name":"FlowMatchEulerDiscreteScheduler","base_image_seq_len":256,"base_shift":0.5,"max_image_seq_len":4096,"max_shift":1.15,"num_train_timesteps":1000,"shift":3.0,"use_dynamic_shifting":true}' | Set-Content "$b\scheduler\scheduler_config.json" -Encoding ascii
```

### 6.4 Stable Diffusion XL (optional)
```powershell
.\image_env\Scripts\hf.exe download stabilityai/stable-diffusion-xl-base-1.0 --include "model_index.json" --include "scheduler/*" --include "tokenizer/*" --include "tokenizer_2/*" --include "text_encoder/config.json" --include "text_encoder/model.fp16.safetensors" --include "text_encoder_2/config.json" --include "text_encoder_2/model.fp16.safetensors" --include "unet/config.json" --include "unet/diffusion_pytorch_model.fp16.safetensors" --include "vae/config.json" --include "vae/diffusion_pytorch_model.fp16.safetensors" --local-dir models\sdxl\base
```

### 6.5 Helpers
```powershell
# keeps picture edits local (strongly recommended with the editor)
.\image_env\Scripts\hf.exe download CIDAS/clipseg-rd64-refined --include "*.json" --include "*.txt" --include "model.safetensors" --local-dir models\clipseg
# enlarging pictures
New-Item -ItemType Directory -Force models\upscale | Out-Null
curl.exe -L -o models\upscale\RealESRGAN_x4plus.pth https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth
```

### 6.6 Read-aloud voice (optional)
The "jarvis" voice is the Piper model from `jgkawell/jarvis` (fan-made; **personal use only**). Put `jarvis-high.onnx`
and `jarvis-high.onnx.json` in `models\voices\jarvis\`. The short spoken reactions in the interface come from a separate
voice pack that is not shipped: see `frontend/public/voice/README.md`.

## 7. First start

### 7.1 Set a password first
**Without a password, anyone on your network can open Chotuu, including the agent that can run commands on your PC.**
```powershell
.\backend_env\Scripts\python.exe backend\set_password.py
```

### 7.2 Tell Chotuu about yourself (optional)
```powershell
Copy-Item data\butler_profile.example.md data\butler_profile.md
notepad data\butler_profile.md
```

### 7.3 Start it
Double-click **`Chotuu.bat`**. It starts Ollama, rebuilds the interface if it changed, and opens the server in a
minimised window called "Chotuu" that restarts itself after a crash. Open <http://localhost:3000>.

Optional desktop shortcut:
```powershell
powershell -ExecutionPolicy Bypass -File create_chotuu_shortcut.ps1
```
Set your name for the greeting in **Settings** (the theme button, top right) → **Your name**.

### 7.4 Check health
```powershell
.\backend_env\Scripts\python.exe backend\doctor.py
```

## 8. Using Chotuu

### 8.1 Chat and brains
Type and send. In **Settings → Brain** choose **Smart** (deeper, longer memory) or **Fast** (quicker, and the automatic
backup if the smart one fails). The top bar shows which chat model and picture engine are selected, and each reply
names the model that produced it.

### 8.2 Commands

| Command | What it does |
|---|---|
| `/imagine <description>` | Draw a picture |
| `/edit <change>` | Edit the last picture or an attached one |
| `/do <task>` | The Butler does a task (browser, files, git), asking before risky steps |
| `/auto <task>` | Autopilot: grant permissions once, then it works alone |
| `/automate <plain words>` | Schedule a task, e.g. `/automate every weekday at 6pm summarise my downloads folder` |
| `/addmodel <link or words>` | Download and register a model |
| `/report` | Written report: live progress, or the last finished job |
| `/wallpapers 30` | Download 4K wallpapers into your Pictures folder |
| `/channel`, `/promo` | YouTube channel report and share drafts (see 10.4) |

### 8.3 Pictures
- Pick the engine in **Settings → Image engine**. **Draft / Standard / Max detail** trade speed for quality.
- **Editing:** attach a picture or press **Edit**, say what to change, then keep refining ("now make the shirt red").
  Chotuu remembers the earlier changes for that version.
- **Local edits:** when your instruction names a part ("the sky", "the car"), Chotuu keeps the edit inside that part and
  restores the original elsewhere. It says so in the reply. If it cannot find the part, it edits the whole picture.
- **Max detail** edits are slower but follow instructions more closely.
- Editing redraws pixels: it is unreliable for small text and handwriting.
- The picture safety rules refuse sexual content involving anyone who is or looks under 18, and sexual or nude images
  of real, identifiable people. Add your own blocked words in `data\image_blocklist.txt`.

### 8.4 Files, web and code
- Attach files with the paper clip, or ask for a Word, PDF, Excel or PowerPoint file.
- "Search the web for ..." gives answers with sources.
- Add a project folder in the sidebar to ask questions about your own code.
- Python that Chotuu writes can run on your machine: read it before you trust it.

### 8.5 Memory and skills
- Say "remember that ..." or "forget that ...". Memory is stored in `data\user_memory.json`.
- Skills are Markdown files in `skills\`; see `skills\README.md`.

### 8.6 The Butler and Autopilot
`/do` works step by step and asks before risky actions. `/auto` first shows a plan and a permissions card, then runs
unattended. Its allowed folders are set in `data\butler.json` (`allowed_folders`). Start narrow.

**Using your own Chrome:** open `chrome://extensions`, enable Developer mode, **Load unpacked**, choose
`F:\local_ai_system\chrome_bridge`. Chotuu creates the pairing secret on first run. The Butler works in its own tab group.

### 8.7 Automations
Use **Settings → Automations**, or `/automate`. You can change time and weekdays, run now, switch off or delete. A job
whose time passed while the PC was off runs once at the next start. Built-in jobs start switched off.

### 8.8 Adding models without code
**Settings → Models**, or `/addmodel`. Paste a Hugging Face link, or describe the model and pick from the results.
Chotuu selects the needed files and folder and refuses downloads that would leave less than 25 GB free. Gated models
need you to accept their licence and start Chotuu with an `HF_TOKEN` environment variable. Language models are
downloaded and registered; to make one a chat brain, edit `data\brains.json`. Added image models may need a one-line
entry in the engine list before they appear in the picker.

### 8.9 Incognito chat (sensitive topics)
Click **Incognito chat**. Nothing is written to chat history, memory or the log, and closing it wipes it. Web search in
incognito goes through Tor (see 10.1); if Tor is unavailable, no search is made.

## 9. Phone access

### 9.1 In the browser
With the phone on the same Wi-Fi, open `https://chotuu.local` (or the address `Chotuu.bat` prints). Install Chotuu's
certificate if your phone warns you; see `modules/09-phone-access.md`. Allow Python through the Windows firewall for
**private** networks only.

### 9.2 Android app
```powershell
.\backend_env\Scripts\python.exe mobile\build_apk.py
```
This needs a JDK 17 and the Android SDK (platform 34, build-tools 34.0.0) under `F:\android_build`
(`jdk_x\`, `sdk\`). It produces `mobile\Chotuu.apk`. Download it on the phone from
`http://<your-PC-address>:3000/mobile/Chotuu.apk`, or copy it over. The app asks for the address if
`https://chotuu.local` does not open.

### 9.3 Phone pings
Install the free **ntfy** app. In Chotuu open **Settings → Phone pings → Show my topic**, and subscribe to that exact
topic in the app. Pings only say that Chotuu needs you. The topic is a private random name: do not share it. If nothing
arrives, check Android notification and battery settings for ntfy.

## 10. Optional extras

### 10.1 Tor for incognito web search
Download the **Tor Expert Bundle (Windows x86_64)** from torproject.org and unzip it into `tor\pkg\` (so
`tor\pkg\tor\tor.exe` exists). Create `tor\torrc`:
```
SocksPort 127.0.0.1:9250
DataDirectory F:/local_ai_system/tor/data
Log notice file F:/local_ai_system/tor/tor.log
ClientOnly 1
AvoidDiskWrites 1
```
Sites then see a Tor address instead of yours. Search engines still see the query. Tor is slower and some sites block it.

### 10.2 Wallpapers
`/wallpapers 60` downloads safe-for-work 4K images from Wallhaven into `Pictures\Chotuu Wallpapers`. A daily job is
available in Automations.

### 10.3 Benchmarks
`backend\bench_ncmoe.py` helps find how many mixture-of-experts layers to keep in RAM (`--n-cpu-moe` in
`data\brains.json`). Lower is faster but needs more video memory.

### 10.4 YouTube clips and channel manager (advanced)
These features call a separate video-clipper project at `F:\gta6-clipper` which is **not included**. Without it, ignore
`/channel`, `/promo` and the daily clips job. If you build your own: only clip creators who allow it, credit them, and
never use fake views or engagement. See `modules/13-daily-clips.md`.

## 11. Configuration files

All live in `data\` and are never committed.

| File | Purpose |
|---|---|
| `auth.json`, `sessions.json` | Password hash and logins |
| `butler_profile.md` | Your background (you write it) |
| `user_memory.json` | What Chotuu remembers |
| `brains.json` | Which models the two brains use, and llama.cpp options |
| `butler.json` | Allowed folders, step limits, browser choice, phone ping topic |
| `automations.json` | Scheduled jobs |
| `models_registry.json` | Models added from the interface |
| `image_blocklist.txt` | Your own blocked words for pictures |
| `chats\`, `outputs\`, `uploads\` | Conversations and files |
| `chotuu.log` | Server log |

## 12. Security and privacy

- **Set a password** (7.1).
- **Never expose port 3000 or 443 to the internet** (no port forwarding, no public tunnels). The Butler can run commands
  and change files.
- Known weakness: the login attempt limit trusts a forwarding header that a client can fake. This matters if you put
  Chotuu behind a proxy. Keep it on your home network.
- Chats are stored unencrypted in `data\`. Use disk encryption if your PC could be lost.
- Web search, wallpaper and model downloads, news and phone pings contact outside services.
- Incognito hides nothing from the search engine itself, and nothing from someone with control of your PC.
- Never commit `data\`, `chrome_bridge\pairing.json`, tokens or key files. The included `.gitignore` covers them.

## 13. Troubleshooting

| Problem | Try |
|---|---|
| Page does not load | Is the "Chotuu" window open? Start `Chotuu.bat`. Read the end of `data\chotuu.log`. |
| "Login required" loop | Reset the password with `set_password.py`. |
| Smart brain fails to start | Check `llama.cpp\llama-server.exe`, the model path in `data\brains.json`, and `data\llama_server.log`. Raise `--n-cpu-moe` if video memory runs out. |
| Pictures fail | Read `data\image_worker.log`. Confirm the engine's files exist and `torch.cuda.is_available()` is `True`. |
| First picture is very slow | Normal: the model loads from disk. |
| Out of video memory | Close games and other GPU programs. |
| Phone cannot connect | Same Wi-Fi? Firewall allows private networks? Use the PC's IP address instead of `chotuu.local`. |
| Interface looks old | Ctrl+Shift+R; on the phone close and reopen the app. |
| No phone ping | Topic typed exactly? Notifications and battery settings for ntfy? |

More: `docs/TROUBLESHOOTING.md` and `docs/modules/`.

## 14. Backup, update, uninstall
- **Backup:** copy `data\`. That is everything personal.
- **Update:** `git pull`, reinstall requirements if they changed, then start `Chotuu.bat`.
- **Uninstall:** close the Chotuu window, remove the Chrome extension, delete the folder and shortcuts, and
  `ollama rm` the models.

## 15. Known limits
- Tested on one machine only (RTX 5070 12 GB, 32 GB RAM, Windows 10).
- Paths assume `F:\local_ai_system`.
- Local edits are heuristic: the mask model sometimes cannot find a part, and added objects can affect what is next to them.
- Video generation is not included.
- Local models can state wrong things confidently. Check anything that matters.

## 16. Licences
Each model and add-on has its own terms, which you accept when downloading. In particular **FLUX.1-dev is
non-commercial**, and the JARVIS voice is for **personal use only**. Check the model page before commercial use.
