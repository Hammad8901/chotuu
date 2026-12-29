"""Chotuu's LinkedIn content queue — the single source of truth for scheduled posts.

The daily automation (butler, autopilot) calls this as a subprocess so posting is deterministic and the butler
never has to parse/rewrite JSON by hand:

    python -m services.linkedin_queue next        -> prints the next pending post as JSON (or {} if none)
    python -m services.linkedin_queue done <id>   -> marks that post as posted (with timestamp)
    python -m services.linkedin_queue list         -> short status of the whole queue
    python -m services.linkedin_queue add --text .. --image ..   -> append a post

One post per run keeps LinkedIn happy (no bursts). Posts go out oldest-first by `order`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

QUEUE = Path(__file__).resolve().parent.parent.parent / "data" / "linkedin_queue.json"


def _load() -> list:
    try:
        return json.loads(QUEUE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(items: list):
    QUEUE.parent.mkdir(parents=True, exist_ok=True)
    tmp = QUEUE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(QUEUE)


def next_pending() -> dict | None:
    pend = [p for p in _load() if p.get("status", "pending") == "pending"]
    pend.sort(key=lambda p: p.get("order", 1e9))
    return pend[0] if pend else None


def mark_posted(post_id: str) -> bool:
    items = _load()
    for p in items:
        if p.get("id") == post_id:
            p["status"] = "posted"
            p["posted_at"] = datetime.datetime.now().isoformat(timespec="minutes")
            _save(items)
            return True
    return False


def add(text: str, image: str = "", order: int | None = None) -> dict:
    import uuid
    items = _load()
    post = {"id": "li_" + uuid.uuid4().hex[:8], "status": "pending",
            "order": order if order is not None else (max([p.get("order", 0) for p in items], default=0) + 1),
            "text": text, "image": image, "posted_at": None}
    items.append(post)
    _save(items)
    return post


def _cli():
    for stream in (sys.stdout, sys.stderr):  # Windows console is cp1252; our posts contain emoji/unicode
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="linkedin_queue")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("next")
    d = sub.add_parser("done"); d.add_argument("id")
    sub.add_parser("list")
    a = sub.add_parser("add"); a.add_argument("--text", required=True); a.add_argument("--image", default="")
    a.add_argument("--order", type=int, default=None)
    args = ap.parse_args()

    if args.cmd == "next":
        print(json.dumps(next_pending() or {}, ensure_ascii=False))
    elif args.cmd == "done":
        print(json.dumps({"ok": mark_posted(args.id), "id": args.id}))
    elif args.cmd == "add":
        print(json.dumps(add(args.text, args.image, args.order), ensure_ascii=False))
    elif args.cmd == "list":
        for p in sorted(_load(), key=lambda p: p.get("order", 0)):
            print(f"[{p.get('status','?'):7}] #{p.get('order')} {p.get('id')}  {p.get('text','')[:60].splitlines()[0] if p.get('text') else ''}")


if __name__ == "__main__":
    sys.exit(_cli())
