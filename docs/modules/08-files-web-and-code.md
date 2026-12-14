# Module 8: Attaching files, web search, running code

## Attaching files
- Click the **paperclip** button in the message box. Up to **10 MB** per file.
- Accepted: pictures (PNG, JPG, WEBP, BMP), PDF, Word, Excel, PowerPoint, text, CSV, JSON and code files.
- **Documents** (PDF, Word, text, code…): Chotuu pulls the text out once and keeps it, so you can ask about the file
  later in the same chat.
- **Pictures:** shown as a thumbnail, and Chotuu can **edit** them (Module 6).
- Saved in `data\uploads\`.
- Code: `backend\services\attachments.py`.

## Web search
- Just ask something that needs fresh information ("latest news on…", "price of…"). The router decides to search.
- It can also search **images** and **read a web page** you give it.
- Uses DuckDuckGo. Nothing about you is sent except the search words.
- For safety it refuses addresses inside your home network, and caps download sizes (pages 2 MB, images 15 MB).
- Code: `backend\services\web_tools.py`.

## Running code
- When Chotuu writes Python code, a **Run** button appears. Files the code creates (PDF, Word, Excel, charts…) show up
  as **downloads**.
- Code stops after **60 seconds** (`TIMEOUT_SECONDS` in `backend\services\code_executor.py`).
- Created files go to `data\outputs\`.
- Dangerous-looking code is never run automatically (`check_autorun_safe`). You always press Run yourself.
- Helper code for making nice documents: `backend\doc_helpers\`.
