# Module 2: Chat and the two brains

## What it does
Takes your message, works out what kind of job it is (normal chat, a picture, a web search, a skill…), sends it to a
"brain" (AI model) and streams the answer back word by word.

## The two brains
| Brain | Model | Speed | Good for |
|---|---|---|---|
| **Smart** (default) | Qwen3.6-35B-A3B, run by llama.cpp | about 44 tokens/sec (≈ 33 words/sec) | Thinking, writing, hard questions |
| **Fast** | Qwen2.5-Coder-14B, run by Ollama | faster to start | Quick replies, code |

**Switch brains:** click the round theme button at the top right → **Brain** → pick one. The choice is remembered.

## What happens to one message
1. The page sends your message to the backend (`backend\main.py`, function `handle_turn`).
2. The **router** (`services\skills_manager.py`) reads it and decides: plain chat? picture? edit? web search? which skill?
3. Your memory and the personality text (Module 3) are added so the brain knows who you are.
4. The chosen brain writes the answer, which appears as it's written.
5. The chat is saved to `data\chats\<id>.json`.
6. Anything worth remembering about you is saved to `data\user_memory.json`.

## Files
| File | What it does |
|---|---|
| `backend\main.py` | The manager: receives messages, runs the steps above, plus all web addresses (`/api/...`) |
| `backend\services\llama_brain.py` | Starts/stops the smart brain and talks to it |
| `backend\services\llm_service.py` | Talks to the fast brain (Ollama) |
| `backend\services\chat_store.py` | Saves and loads chats |
| `data\brains.json` | **Brain settings** (see below) |
| `data\chats\` | Your chats, one file each |

## Safe to change
**`data\brains.json`**:
- `"--n-cpu-moe", "22"`: how much of the smart brain stays in normal memory instead of the graphics card.
  **Lower = faster, but uses more graphics memory.** 22 was measured as the best safe value. 20 is slightly faster but leaves
  almost no room. Below 20 it no longer fits and becomes very slow.
- `"-c", "32768"`: how much text the smart brain can keep in mind at once (32k tokens ≈ 25,000 words).
  Bigger uses more graphics memory.
- `"ollama_model": "qwen2.5-coder:14b"`: which Ollama model is the fast brain. Any model you've pulled with
  `ollama pull` works here.

After editing `brains.json`, close and restart Chotuu.

**Delete a chat:** use the bin icon in the sidebar, or delete its file in `data\chats\`.

## Don't touch
- The `"exe"` and `"model"` paths in `brains.json`, unless you've moved those files.
- `main.py` beyond small text changes. It's the heart of the system (about 1,000 lines).
