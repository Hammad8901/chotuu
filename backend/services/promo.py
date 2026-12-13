"""Share drafts: ready-to-paste posts for your newest public Shorts (Reddit, Discord, X, TikTok/Reels captions).
It only WRITES drafts, nothing is posted by itself: each community has its own self-promotion rules, and a
human posting a few good clips in the right place gets real viewers, while mass-posting gets accounts banned."""
import re
import time
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent.parent / "data"
OUT = DATA / "promo"

COMMUNITIES = {
    "GTA 6": {"reddit": ["r/GTA6", "r/GrandTheftAutoVI"], "tags": "#GTA6 #GTAVI #gaming #Shorts"},
    "Cyberpunk 2077": {"reddit": ["r/cyberpunkgame", "r/LowSodiumCyberpunk"], "tags": "#Cyberpunk2077 #NightCity #gaming #Shorts"},
}
RULES = ("Before posting: read each subreddit's rules (many limit self-promotion to ~10% of your posts or need a flair), "
         "join the Discord properly and post only in its self-promo / clips channel. Credit the creator, post a few "
         "clips a week at most per place, and reply to comments: that's what makes people watch.")


def _game(title: str) -> str:
    return "Cyberpunk 2077" if re.search(r"cyberpunk|night city", title, re.I) else "GTA 6"


def _clean(title: str) -> str:
    return re.sub(r"\s*#Shorts\s*$", "", title).strip()


def drafts(n: int = 3) -> str:
    from services import channel_manager
    snap = channel_manager.latest()
    who = channel_manager._creator_by_video()
    vids = [v for v in snap.get("videos", []) if v["privacy"] == "public"][:n]
    if not vids:
        return "No public Shorts yet to promote. Publish some first, then run `/promo`."
    L = ["## Share drafts", f"*{RULES}*", ""]
    for v in vids:
        g, t = _game(v["title"]), _clean(v["title"])
        c = COMMUNITIES[g]
        creator = who.get(v["id"], "")
        url = f"https://youtu.be/{v['id']}"
        credit = f" (clip from {creator}'s stream)" if creator else ""
        L += [f"### {t}", f"Link: {url}", "",
              f"**Reddit** ({', '.join(c['reddit'])}): title: `{t}`; comment: *Clipped this{credit}. More on my channel if you like it.*",
              f"**Discord** (self-promo channel): `{t}{credit} {url}`",
              f"**X / TikTok / Reels caption:** {t}{credit} {c['tags']}", ""]
    text = "\n".join(L)
    OUT.mkdir(exist_ok=True)
    (OUT / f"{time.strftime('%Y-%m-%d_%H%M')}_drafts.md").write_text(text, encoding="utf-8")
    return text
