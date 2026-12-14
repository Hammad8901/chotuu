# Module 1: Starting and stopping Chotuu

## What it does
One double-click starts every part of Chotuu in the right order.

## How to use it
- **Start:** double-click **`Chotuu.lnk`** (desktop shortcut) or **`F:\local_ai_system\Chotuu.bat`**.
  A launcher window shows the addresses, and a minimised window called **"Chotuu"** appears. That one is Chotuu running.
- **Open it:** go to `http://localhost:3000` on this PC, or `https://chotuu.local` on your phone.
- **Stop:** close the window called **"Chotuu"**.
- **Crashes:** if Chotuu ever crashes, that window restarts it by itself within a few seconds.
- **After changing the screen code** the launcher rebuilds the app automatically (about a minute). Otherwise it starts in seconds.

## What starts, and where
| Window | Program | Address ("port") | Job |
|---|---|---|---|
| Chotuu - Ollama | Ollama | 11434 | Runs the **fast** brain and the code-search embedder |
| Chotuu | `backend\run_backend.bat` → `backend\main.py` | 3000 | The page you see **and** the manager behind it, one program. Restarts itself if it crashes |
| _(starts by itself when needed)_ | llama-server | 8090 | Runs the **smart** brain |
| _(starts by itself when needed)_ | `image_worker\worker.py` | 8100 | Pictures. Shuts down after 15 min unused to free memory |
| _(starts by itself when needed)_ | `image_worker\tts_worker.py` | 8101 | Read-aloud voice |
| _(inside the backend)_ | `services\tls_gateway.py` | 443 | The secure door for your phone |

## Speed features (automatic)
- **The brain is loaded at startup**, so your first message doesn't wait about 15 s. After pictures it is reloaded
  quietly 2 minutes later (in case more edits follow).
- **Plain chat skips the routing step** (about 1.5 s saved per message). Messages about pictures, files, the web or tasks still go through it.
- **Caches:** web searches (15 min), web pages and image searches (30 min), read-aloud audio (`data\tts_cache`,
  newest 300 clips), the chat list, login sessions. The browser keeps the app files, so pages open instantly.

## Files
| File | What it is |
|---|---|
| `Chotuu.bat` | The launcher: rebuilds the app if needed, then starts the "Chotuu" window |
| `backend\run_backend.bat` | Runs Chotuu and restarts it if it stops unexpectedly |
| `create_chotuu_shortcut.ps1` | Re-creates the desktop shortcut if you lose it |
| `backend_output.log`, `backend_error.log` | What the backend printed. Look here when something goes wrong |
| `data\llama_server.log` | Smart brain log |
| `data\image_worker.log` | Picture worker log |
| `data\tts_worker.log` | Voice log |

## Safe to change
- The messages Chotuu.bat prints (the `echo` lines).
- Nothing else here needs changing day-to-day.

## Don't touch
- The port numbers. Several files depend on them matching.
- The `set TMP=F:\...` part. It keeps temporary files off the C: drive.
