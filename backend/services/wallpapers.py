"""Wallpaper collector: downloads 4K (3840x2160 or bigger), safe-for-work wallpapers from Wallhaven's public API
into your Pictures folder. Gaming + nature + other stunning ones, the most-loved first, never the same picture twice.
Used by the "/wallpapers" command and by the daily job (a few new ones each day until the folder is big enough)."""
import json
import logging
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

logger = logging.getLogger(__name__)

FOLDER = Path.home() / "Pictures" / "Chotuu Wallpapers"
STATE = Path(__file__).resolve().parent.parent.parent / "data" / "wallpapers.json"
API = "https://wallhaven.cc/api/v1/search"
MIN_RES = "3840x2160"
UA = {"User-Agent": "Chotuu-wallpapers/1.0"}

THEMES = {
    "gaming": ["cyberpunk 2077", "gta", "red dead redemption", "witcher", "elden ring", "god of war", "video games",
               "horizon", "halo", "starfield", "ghost of tsushima", "assassin's creed", "mass effect", "doom"],
    "nature": ["nature", "mountains", "forest", "ocean", "northern lights", "waterfall", "lake", "sunset", "alps", "aurora"],
    "stunning": ["space", "neon city", "futuristic city", "abstract", "fantasy landscape", "sci-fi", "synthwave"],
}
MIX = {"gaming": 0.45, "nature": 0.35, "stunning": 0.20}


def _state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"ids": []}


def _have_ids() -> set:
    ids = set(_state().get("ids", []))
    if FOLDER.exists():
        for f in FOLDER.iterdir():
            m = re.search(r"wallhaven-(\w+)", f.name)
            if m:
                ids.add(m.group(1))
    return ids


def _get(url: str, tries=3) -> bytes:
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 429:  # asked to slow down
                time.sleep(8 * (k + 1))
                continue
            raise
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(2)
    raise RuntimeError("rate limited")


def _search(query: str, page: int, sorting="toplist", top_range="1y") -> list:
    qs = urllib.parse.urlencode({"q": query, "categories": "100", "purity": "100", "atleast": MIN_RES,
                                 "ratios": "16x9", "sorting": sorting, "topRange": top_range, "page": page})
    return json.loads(_get(f"{API}?{qs}")).get("data", [])


def _download(item: dict) -> Path:
    ext = Path(item["path"]).suffix or ".jpg"
    dest = FOLDER / f"wallhaven-{item['id']}-{item['resolution']}{ext}"
    part = dest.with_suffix(dest.suffix + ".part")
    part.write_bytes(_get(item["path"]))
    part.replace(dest)
    return dest


def fetch(count: int = 60, progress=lambda msg: None) -> dict:
    """Download `count` NEW wallpapers. Returns {"got": n, "files": [...], "skipped_existing": n, "folder": ...}."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    have = _have_ids()
    want = {t: max(1, round(count * share)) for t, share in MIX.items()}
    picks, seen = [], set(have)
    for theme, n in want.items():
        pool, queries = [], THEMES[theme][:]
        random.shuffle(queries)
        for q in queries:
            if len(pool) >= n * 3:  # enough candidates, we then keep the best
                break
            page = random.randint(1, 3)
            try:
                items = _search(q, page)
            except Exception as e:
                logger.warning(f"Wallpaper search '{q}' failed: {str(e)[:80]}")
                continue
            progress(f"Looking for {theme} wallpapers ({q})…")
            for it in items:
                if it["id"] not in seen and it["resolution"].split("x")[0].isdigit() and int(it["resolution"].split("x")[0]) >= 3840:
                    seen.add(it["id"])
                    pool.append(it)
            time.sleep(1.4)  # stay well under the API's limit
        pool.sort(key=lambda it: -(it.get("favorites", 0) * 5 + it.get("views", 0)))  # most-loved first
        picks += pool[:n]
    picks = picks[:count]
    got, files = 0, []

    def one(it):
        try:
            return _download(it), it["id"]
        except Exception as e:
            logger.warning(f"Wallpaper {it['id']} failed: {str(e)[:80]}")
            return None, it["id"]
    with ThreadPoolExecutor(max_workers=4) as pool_:
        for k, (path, wid) in enumerate(pool_.map(one, picks), 1):
            if path:
                got += 1
                files.append(path.name)
                have.add(wid)
            progress(f"Downloaded {got}/{len(picks)}")
    STATE.write_text(json.dumps({"ids": sorted(have)[-5000:], "last": time.strftime("%Y-%m-%d %H:%M")}), encoding="utf-8")
    return {"got": got, "files": files, "folder": str(FOLDER), "total": sum(1 for _ in FOLDER.iterdir())}


def summary(r: dict, wanted: int) -> str:
    gb = sum(f.stat().st_size for f in FOLDER.iterdir() if f.is_file()) / 1e9
    s = f"Downloaded **{r['got']}** new 4K wallpapers to `{r['folder']}` (asked for {wanted}). The folder now has {r['total']} files, {gb:.1f} GB."
    if r["got"] < wanted:
        s += " Fewer than asked: not enough new 4K ones turned up right now; ask again later for more."
    return s
