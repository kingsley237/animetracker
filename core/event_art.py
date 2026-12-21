"""
Raikō - artwork for events (event theming phase 3).

art      events tied to a title (One Piece Day, Goku Day, Star Wars Day) use its
         official art: AniList banner / TMDB backdrop + the title logo.
icons    every event has an open-licence icon (Microsoft Fluent Emoji, MIT, via
         the Iconify API) shown in Settings and on its letter.

Downloads only from the hosts below, images only (no code), cached on disk;
everything degrades quietly to the emoji / plain look when offline.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, Optional

CACHE_DIR = Path.home() / ".animetracker" / "cache" / "event_art"
ART_TTL = 30 * 86400
ICON_HOST = "https://api.iconify.design/"


def _art_file() -> Path:
    return CACHE_DIR / "art.json"


def cached(ev: Dict) -> Optional[Dict]:
    """{'img', 'logo'} when already looked up (None = not yet)."""
    try:
        m = json.loads(_art_file().read_text(encoding="utf-8"))
        hit = m.get(ev["id"])
        if hit and time.time() - hit.get("at", 0) < ART_TTL:
            return hit
    except Exception:
        pass
    return None


def resolve(ev: Dict) -> Dict:
    """Network (worker thread): the event's official art, cached."""
    art = ev.get("art") or {}
    out = {"img": "", "logo": "", "at": time.time()}
    try:
        if art.get("anilist"):
            from core.api import get_anime_by_id
            from core.title_art import fetch_logo
            m = get_anime_by_id(int(art["anilist"])) or {}
            t = m.get("title") or {}
            out["img"] = m.get("bannerImage") or ""
            out["logo"] = fetch_logo({"media_type": "anime", "english_title": t.get("english") or "",
                                      "romaji_title": t.get("romaji") or ""})
        elif art.get("tmdb"):
            from core import tmdb
            from core.title_art import _best
            im = tmdb.get(f"/{art['tmdb_type']}/{int(art['tmdb'])}/images",
                          {"include_image_language": "en,null"}, ttl=7 * 86400) or {}
            backs = sorted(im.get("backdrops") or [], key=lambda b: (b.get("iso_639_1") not in (None, ""),
                                                                     -(b.get("vote_average") or 0)))
            out["img"] = tmdb.image_url(backs[0]["file_path"], "w1280") if backs else ""
            out["logo"] = _best(im.get("logos"))[0]
        if out["img"]:
            from core.image_cache import download_image
            download_image(out["img"])
    except Exception:
        pass
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        f = _art_file()
        m = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        m[ev["id"]] = out
        f.write_text(json.dumps(m), encoding="utf-8")
    except Exception:
        pass
    return out


# ── icons ─────────────────────────────────────────────────────────────────────

def icon_path(name: str) -> Optional[Path]:
    """The cached SVG for 'set:icon', or None (fetch_icon downloads it)."""
    if not name or ":" not in name:
        return None
    p = CACHE_DIR / (name.replace(":", "__") + ".svg")
    return p if p.exists() and p.stat().st_size > 50 else None


def fetch_icon(name: str) -> Optional[Path]:
    """Network: download an Iconify SVG once. SVG text only, from Iconify only."""
    have = icon_path(name)
    if have:
        return have
    try:
        import requests
        set_, icon = name.split(":", 1)
        r = requests.get(f"{ICON_HOST}{set_}/{icon}.svg", timeout=10)
        body = r.content
        if r.status_code != 200 or len(body) > 100_000 or not body.lstrip().startswith(b"<svg") \
                or b"<script" in body.lower():
            return None
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        p = CACHE_DIR / (name.replace(":", "__") + ".svg")
        p.write_bytes(body)
        return p
    except Exception:
        return None


def prefetch_icons(events) -> int:
    """Background: make sure every event's icon is on disk."""
    n = 0
    for ev in events:
        if ev.get("icon") and fetch_icon(ev["icon"]):
            n += 1
    return n
