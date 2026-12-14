# Module 5: Code search ("codebases")

## What it does
You point Chotuu at a folder of code. It reads the whole project once, files it away in a searchable index, and from
then on can answer questions like *"where do we check the password?"* or *"how does the upload work?"* by finding
the right pieces of code and reading them.

It finds code two ways at once: by **meaning** (using a small local AI model, Qwen3-Embedding, via Ollama), and by
**exact names** (like a normal text search). It then combines the two.

## How to use it
1. Open the sidebar (☰ on phone) → **Codebases** → type a folder path, such as `F:\projects\myapp`.
2. Wait until it shows **"N files indexed"**. Big projects take a few minutes.
3. Click the codebase to make it **active**. Your questions now search it.
4. Click it again (or pick none) to go back to normal chat.
5. **Re-index** after the code has changed a lot. **Delete** removes the index only, never your code.

## Files
| File | What it does |
|---|---|
| `backend\services\code_index.py` | Reads, splits, indexes and searches code |
| `frontend\src\components\CodebasePanel.jsx` | The Codebases box in the sidebar |
| `data\code_index.db` | The saved index for all codebases. Deleting it removes every index; your code is untouched |

## Safe to change
Nothing needs changing for normal use. Chotuu only **reads** your code here; it never edits it.
