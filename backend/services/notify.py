"""Phone pings for the Butler's Autopilot, via ntfy (free app for Android/iPhone, no account).

Setup (once): install the "ntfy" app on your phone -> "+" -> subscribe to the topic shown in data/butler.json
("phone_ping" -> "topic"). The topic is a long random name, so only you get the pings.

Privacy: by default the ping only says "Chotuu needs you", with nothing about the task. Tapping it opens
https://chotuu.local where you see and answer the request (phone must be on your Wi-Fi and logged in).
Set "details": true in data/butler.json if you want the short request text in the ping itself."""

import logging
import secrets
import subprocess

import requests

from services import butler_tools as bt

logger = logging.getLogger(__name__)


def settings() -> dict:
    cfg = bt.config()
    ping = cfg.get("phone_ping") or {}
    if not ping.get("topic"):  # first use: make a private random topic and save it
        ping = {"enabled": True, "server": "https://ntfy.sh", "topic": f"chotuu-{secrets.token_hex(12)}",
                "details": False, "open_url": "https://chotuu.local", **ping}
        bt.save_config({**cfg, "phone_ping": ping})
    return ping


def ping(title: str, detail: str = "", urgent: bool = True) -> bool:
    s = settings()
    if not s.get("enabled"):
        return False
    body = detail[:180] if s.get("details") and detail else "A task is waiting for you. Tap to open Chotuu."
    url = f"{s['server'].rstrip('/')}/{s['topic']}"
    headers = {
        "Title": title if s.get("details") else "Chotuu needs you",
        "Priority": "high" if urgent else "default",
        "Tags": "robot",
        "Click": s.get("open_url") or "https://chotuu.local",
    }
    # Some networks reset Python's and Windows-curl's TLS handshake to ntfy but let Git's curl through, so try that first
    import os
    for exe in (r"C:\Program Files\Git\mingw64\bin\curl.exe", "curl.exe"):
        if exe != "curl.exe" and not os.path.isfile(exe):
            continue
        try:
            cmd = [exe, "-s", "-m", "15", "-o", "NUL", "-w", "%{http_code}", "--data-binary", "@-", url]
            for k, v in headers.items():
                cmd += ["-H", f"{k}: {v}"]
            r = subprocess.run(cmd, input=body.encode("utf-8"), capture_output=True, timeout=20,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.stdout.decode().strip() == "200":
                return True
        except Exception as e:
            logger.info(f"Phone ping via {exe} failed: {str(e)[:60]}")
    try:
        return requests.post(url, data=body.encode("utf-8"), timeout=10, headers=headers).ok
    except requests.RequestException as e:
        logger.warning(f"⚠️  Phone ping failed: {e}")
        return False
