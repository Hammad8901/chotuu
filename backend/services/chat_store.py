"""Persistent chats: one JSON file per conversation in data/chats"""

import datetime
import json
import re
import uuid
from pathlib import Path
from typing import Dict, List, Optional

CHATS_DIR = Path(__file__).parent.parent.parent / "data" / "chats"
ID_RE = re.compile(r"^[a-f0-9]{12}$")


def _path(chat_id: str) -> Optional[Path]:
    return CHATS_DIR / f"{chat_id}.json" if chat_id and ID_RE.match(chat_id) else None


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


# Incognito chats live ONLY in memory: never written to data/chats, gone when the chat is closed or Chotuu restarts.
_INCOGNITO: Dict[str, Dict] = {}


def new_chat(first_message: str = "", incognito: bool = False) -> Dict:
    if incognito:
        chat = {"id": uuid.uuid4().hex[:12], "title": "Incognito", "created": _now(), "updated": _now(),
                "last_skills": [], "messages": [], "incognito": True}
        _INCOGNITO[chat["id"]] = chat
        return chat
    title = " ".join(first_message.split())[:60] or "New chat"
    return {"id": uuid.uuid4().hex[:12], "title": title, "created": _now(), "updated": _now(),
            "last_skills": [], "messages": []}


def load(chat_id: str) -> Optional[Dict]:
    if chat_id in _INCOGNITO:
        return _INCOGNITO[chat_id]
    path = _path(chat_id)
    if not path or not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save(chat: Dict):
    if chat.get("incognito"):  # RAM only, nothing touches the disk
        _INCOGNITO[chat["id"]] = chat
        return
    CHATS_DIR.mkdir(parents=True, exist_ok=True)
    chat["updated"] = _now()
    path = _path(chat["id"])
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(chat, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def delete(chat_id: str) -> bool:
    if _INCOGNITO.pop(chat_id, None) is not None:
        return True
    path = _path(chat_id)
    if path and path.is_file():
        path.unlink()
        return True
    return False


_list_cache: Dict[str, tuple] = {}  # file name -> ((mtime, size), {id, title, updated})


def list_chats() -> List[Dict]:
    """Sidebar list. Refreshed after every reply, so each chat file is only re-read when it actually changed
    (long chats with pictures and web results are big; parsing all of them every time got slow)."""
    if not CHATS_DIR.exists():
        return []
    chats, seen = [], set()
    for path in CHATS_DIR.glob("*.json"):
        seen.add(path.name)
        try:
            st = path.stat()
            stamp = (st.st_mtime_ns, st.st_size)
            hit = _list_cache.get(path.name)
            if hit and hit[0] == stamp:
                chats.append(hit[1])
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            entry = {"id": data["id"], "title": data["title"], "updated": data["updated"]}
            _list_cache[path.name] = (stamp, entry)
            chats.append(entry)
        except (OSError, ValueError, KeyError):
            continue
    for gone in set(_list_cache) - seen:
        _list_cache.pop(gone, None)
    return sorted(chats, key=lambda c: c["updated"], reverse=True)


_OLD_NOTE = re.compile(r"\n?\[(looked up on the web|attached): ([^\]]*)\]")


def _clean(text: str) -> str:
    """Older chats stored notes as "[looked up on the web: …]", which the brain started copying as a reply.
    Rewrite them into the current wording; drop replies that were nothing but such a note."""
    return _OLD_NOTE.sub(lambda m: f"\n\n(Background for you, never repeat it: {m.group(1)} {m.group(2)})", text)


def llm_history(chat: Dict) -> List[Dict]:
    """Role/content pairs for the model (uses llm_content when the stored text differs from what the UI shows)"""
    out = []
    for m in chat["messages"]:
        text = m.get("llm_content") or m["content"]
        if m["role"] not in ("user", "assistant") or m.get("type") == "error" or not text:
            continue
        if m["role"] == "assistant" and not _OLD_NOTE.sub("", text).strip():
            continue  # a broken reply that only echoed a note
        out.append({"role": m["role"], "content": _clean(text)})
    return out
