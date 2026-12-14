# Troubleshooting

**Step 1, always:** run the doctor (see [modules/11-health-checks-and-tests.md](modules/11-health-checks-and-tests.md)).
It usually names the problem.

| Problem | What to do |
|---|---|
| **Page says "Offline"** or "Waiting for Chotuu to wake up…" | Chotuu isn't running. Start `Chotuu.bat`. If it is, open the window called "Chotuu" and read the last red lines |
| **Page says "The app isn't built yet"** | Run `cd F:\local_ai_system\frontend` then `npm run build` (or just restart `Chotuu.bat`, which builds it) |
| **My change to a file did nothing** | Restart Chotuu. Code changes only load on start (see README, "When do changes take effect?") |
| **Forgot the password** | Set a new one: [HOW_TO_LOCK.md](HOW_TO_LOCK.md) |
| **"Too many tries"** on the lock screen | Wait 5 minutes |
| **Replies are very slow** (a few words per second) | The smart brain doesn't fit on the card any more. Close other GPU programs (games, other AI apps). Or raise `--n-cpu-moe` to `24` in `data\brains.json` and restart |
| **Picture fails: "CUDA GPU not available to torch"** | The picture Python lost its graphics-card version of torch. Fix in PowerShell: `F:\local_ai_system\image_env\Scripts\python.exe -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128` |
| **Picture fails, other reason** | Open `data\image_worker.log` and read the last lines |
| **"…is still downloading"** for pictures/editing | A model file is missing. Run `F:\local_ai_system\image_env\Scripts\python.exe F:\local_ai_system\image_worker\download_all.py` |
| **Picture refused** | Either it matched a word in `data\image_blocklist.txt` (the reply names the word), or it hit one of the two fixed limits (see Module 6) |
| **Voice doesn't play** | Click anywhere on the page once (browsers block sound until you do). Check `data\tts_worker.log` |
| **British voice unavailable** | Expected while a picture is being drawn. Use JARVIS or wait |
| **Phone can't open `chotuu.local`** | Use the IP address Chotuu.bat prints. Check the phone is on the same Wi-Fi. See Module 9 |
| **A skill doesn't appear** | Check its header (`---` lines, `name:`, `description:`), then restart Chotuu. See Module 4 |
| **Same text shows twice in a reply** | That's a screen bug, not the AI. Refresh the page. If it keeps happening, look at `hooks\useWebSocket.js` |
| **Butler: "Your Chrome isn't connected"** | Install/turn on the Chotuu Bridge extension (Module 12, step 1). Click its icon → Reconnect. Chotuu must be running |
| **Butler says it needs you to log in** | Log in yourself in Chotuu's Chrome window (it's a separate window from your normal Chrome), then reply "done" |
| **Butler: "outside the folders Chotuu may use"** | Add the folder to `allowed_folders` in `data\butler.json` (Module 12) |
| **No phone pings** | Theme panel → Phone pings → send a test ping; check the ntfy app is subscribed to that exact topic |
| **Butler deleted/changed the wrong file** | It's in `data\butler_trash\` with a note of where it came from. Move it back |
| **I edited a file and now it's broken** | Put your backup copy back (`.bak`). That's why we make one first |

## Golden rules
1. **Copy a file before editing it.**
2. Everything stays on **F:**. Don't install or save Chotuu things on C:.
3. When installing anything into `image_env`, **always** include `torch==2.11.0` in the same command, from the cu128 address above.
4. Don't move or rename anything in `models\`.
