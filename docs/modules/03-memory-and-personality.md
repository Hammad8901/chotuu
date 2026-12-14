# Module 3: Personality and memory

## What it does
- **Personality:** a written description of *who Chotuu is* and *how it should talk to you*: direct, no padding,
  Roman Urdu when you write Roman Urdu, complete code. Every brain reads it before answering.
- **Memory:** Chotuu notices facts, preferences, decisions and projects you mention, and saves them so you don't have to
  repeat yourself.

## Files
| File | What it does |
|---|---|
| `backend\butler_config.py` | Holds the **personality text** (`BUTLER_SYSTEM_PROMPT`) and **your profile** (read from `data\butler_profile.md`, which you write yourself). It also holds the rules for what may be saved to memory |
| `data\user_memory.json` | **What Chotuu remembers about you**, in sections: `facts`, `preferences`, `decisions`, `projects`, `conversations` |

## Safe to change

### Change how Chotuu talks
1. Make a copy of `backend\butler_config.py` first.
2. Open it and find `BUTLER_SYSTEM_PROMPT = """` near the top.
3. Everything between the two `"""` marks is plain English instructions. Edit them like a normal document.
   For example, add a line: `Always end with a one-line summary.`
4. Save. The next message uses the new text.

**Rule:** don't delete the `"""` marks themselves, or the file breaks.

### Change what it knows about you
Create `data\butler_profile.md` (copy `data\butler_profile.example.md`) and write a short background about yourself, under about 3,000 characters. It stays on your computer and is git-ignored. Restart Chotuu after editing it.

### Edit or wipe its memory
- **One wrong fact:** open `data\user_memory.json` in Notepad, find the line, delete it. Keep the commas and brackets
  tidy (each item in a list is separated by a comma, and the last item has none).
- **Forget everything:** close Chotuu, rename `user_memory.json` to `user_memory.old.json`, start Chotuu.
  A fresh empty memory is created.
- **Easiest way:** just tell Chotuu in chat: *"forget that I…"* or *"remember that I…"*.

## Safety built in
Chotuu won't wipe memories just because a message *sounds* like "delete". It only removes things when you clearly ask
(`guard_memory_ops` in `butler_config.py`).
