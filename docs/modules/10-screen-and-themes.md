# Module 10: The screen, themes and the Chotuu character

## What it does
The page you see in the browser: chat list, message box, the animated Chotuu face, themes and settings.

## How to use it
- **Theme panel:** the round coloured button at the top right. Pick a theme, Light/Dark mode, the brain, image engine,
  voice settings.
- **Sun/moon button:** quick switch between light and dark.
- **🔒 button:** lock Chotuu (see [HOW_TO_LOCK.md](../HOW_TO_LOCK.md)).
- **Sidebar (left):** your chats and codebases. On the phone, open it with ☰.
- **Slash commands:** type `/` in the message box to see them.

### The welcome screen
- **A fresh greeting every time.** It depends on the time of day (and says Jumma Mubarak on Fridays), and never repeats
  the one before. Edit the wording in `frontend\src\components\Welcome.jsx` (`HEADLINES`, `LINES`).
- **A "Today in AI" card below it** (top 5 per tab, "Show more" for the rest; buttons appear when you hover an item). The dot is the "will it run here?" verdict:
  - **New local models:** newest models on Ollama, each with a "will it run on this PC?" badge (green = fits your
    GPU, blue = runs like your smart brain, grey = slow, red = too big). **Is it worth it?** asks Chotuu about it.
    **Download it** has the Butler run `ollama pull` (it asks you first).
  - **Trending open models:** what's hot on Hugging Face this week.
  - **AI news:** the most-discussed AI stories on Hacker News from the last 3 days. **Summarise** reads one for you.
- The news is fetched in the background every 3 hours and saved in `data\ai_news.json`, so the screen never waits for
  the internet. Code: `backend\services\ai_news.py`.

### The six themes
Chai Dhaba · Truck Art · Margalla Night · Jarvis · Monsoon · Lapis. Each has a light and a dark version.
**Auto** picks one for you.

## Files (folder `frontend\src\`)
| File | What it is |
|---|---|
| `App.jsx` | The overall page: header buttons, sidebar, chat area |
| `components\ChatPanel.jsx` | Messages, the message box, picture buttons (Edit / Upscale), the slash-command list |
| `components\MessageContent.jsx` | How a single reply is shown: text, code blocks, the Run button |
| `components\Sidebar.jsx` | The chat list |
| `components\CodebasePanel.jsx` | Codebases box (Module 5) |
| `components\AppearancePanel.jsx` | The theme/settings panel |
| `components\AuthGate.jsx` | The lock screen |
| `components\Chotuu.jsx`, `components\chotuu\acts.jsx` | The animated Chotuu character and its moods (idle, thinking, happy, error, sleep…) |
| `theme\themes.js` | **All theme colours** |
| `theme\ThemeScene.jsx` | The animated background for each theme |
| `hooks\useWebSocket.js` | The live connection to the backend (sending and receiving messages) |
| `voice\voice.js` | Read-aloud and voice lines (Module 7) |

## Safe to change

### Change a theme's colours
1. Open `frontend\src\theme\themes.js`.
2. Find the theme by its `name:` (e.g. `'Chai Dhaba'`).
3. Each has a `light:` and a `dark:` block. Change any colour code, e.g. `accent: '#A8561B'` → `accent: '#0077CC'`.
   Pick colours at a site such as htmlcolorcodes.com.
4. Save, then restart Chotuu (close the "Chotuu" window, double-click `Chotuu.bat`). The launcher rebuilds the app with your change (about a minute).

What the colour names mean:
| Name | Used for |
|---|---|
| `bg` | Page background |
| `panel` | Sidebar background |
| `surface` | Message box, cards |
| `ink` / `soft` / `faint` | Main text / secondary text / faint text |
| `line` | Thin borders |
| `accent` / `onaccent` | Buttons / text on buttons |
| `accent2` | Chotuu's second glow colour |
| `user` / `onuser` | Your message bubbles / text in them |
| `code` | Code block background |
| `danger` / `ok` | Error red / success green |

### Change words on the screen
Find the text in the `.jsx` files above (use Ctrl+Shift+F in VS Code), change only the words between the quotes or
tags, save.

## Don't touch
- `hooks\useWebSocket.js`. Mistakes here cause duplicated or missing messages.
- `setupProxy.js` and `config.js`. These connect the page to the backend.

### The living background and glass look (added 28 Nov 2026)
- **Background:** a real-time light show drawn by your graphics card in the colours of the current theme (flowing
  aurora-like light, glowing particles, an occasional shooting star at night). It follows your mouse, speeds up
  while Chotuu thinks or writes, and blends smoothly when you change theme. The drawn scenery (mosque, bells, rain…)
  sits on top of it.
- **Glass:** the sidebar, chat area, message box and cards are frosted glass. Hover over a card and its edge lights
  up where your cursor is. The message box has a border of light that circles while you type and races while
  Chotuu works.
- **Motion:** screens rise in one by one, replies spring in, "Thinking…" shows a wave of three glowing dots,
  buttons lift on hover, the Send button is a gradient with a shine.
- Code: `frontend\src\theme\LiveBackground.jsx` (background), `index.css` (everything else, section "PREMIUM LAYER").

### Visual effects levels (for slower devices)
Theme button → **Visual effects**. **Auto** (default) looks at the device and chooses; it also lowers itself if the
device still struggles, and remembers.
| Level | What you get | Suited to |
|---|---|---|
| **High** | Full background at good detail, 64 particles, glass everywhere | Gaming PCs, recent laptops |
| **Medium** | Lighter background, 28 particles | Ordinary laptops, good phones |
| **Low** | Tiny background, no particles, flat panels (no blur), calmer motion | Older laptops, budget phones |
| **Minimal / Off** | Still gradient, no blur, almost no animation | Very old devices, graphics that run on the CPU |
How it decides (`frontend\src\theme\perf.js`): graphics chip (CPU-only graphics → Minimal), CPU cores, memory,
phone vs PC, "data saver". If frames still drop, it shrinks the background's resolution first, then steps down a level.
After 45 seconds of no use it slows to a trickle of frames to save battery. "Reduce motion" in Windows/Android is respected.
Also for speed: the page's first download is 277 KB (was 1.3 MB). Code highlighting loads only when a reply contains code.