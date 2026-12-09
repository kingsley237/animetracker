"""
Raikō - a title's own identity for the spotlight: its official title logo
(TMDB "logos": transparent artwork in the show's real lettering - the JoJo
look) and its signature colour (AniList cover colour).

There is no API that hands out a show's whole design system (fonts, palette,
rules); the logo artwork and the colour are what studios publish and what
TMDB / AniList carry, so that's what Raikō uses.

cached_logo(row)  -> url | "" (known: no logo) | None (not looked up yet)
fetch_logo(row)   network, off the UI thread; result cached for 30 days
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Dict, Optional

CACHE = Path.home() / ".animetracker" / "title_logos.json"
TTL = 30 * 86400
_lock = threading.Lock()
_mem: Optional[Dict[str, list]] = None


def _key(row: Dict) -> str:
    media = row.get("media_type") or "anime"
    if media in ("tv", "movie") and row.get("tmdb_id"):
        return f"{media}:{row['tmdb_id']}"
    return f"{media}:t:{(row.get('english_title') or row.get('romaji_title') or '').lower()}"


def _load() -> Dict[str, list]:
    global _mem
    if _mem is None:
        try:
            _mem = json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception:
            _mem = {}
    return _mem


def cached_logo(row: Dict) -> Optional[str]:
    with _lock:
        hit = _load().get(_key(row))
    if hit and time.time() - hit[1] < TTL and (len(hit) > 2 or not hit[0]):
        return hit[0]
    return None                         # unknown (or from before languages were kept): look again


def logo_lang(row: Dict) -> str:
    """'en' | 'ja' | '' (no language tag) - anything but 'en' gets the plain
    title shown under it, so you always know what the title really is."""
    with _lock:
        hit = _load().get(_key(row))
    return (hit[2] if hit and len(hit) > 2 else "") or ""


def _store(row: Dict, url: str, lang: str = ""):
    with _lock:
        m = _load()
        m[_key(row)] = [url, time.time(), lang]
        try:
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(m), encoding="utf-8")
        except OSError:
            pass


def _best(logos):
    """(url, language): an English logo if there is one, else a language-free
    one, else Japanese. Never another language (that's how "O Segredo de
    Neverwas" got in)."""
    from core import tmdb
    rank = {"en": 0, None: 1, "": 1, "xx": 1, "ja": 2}
    ok = [l for l in (logos or []) if l.get("iso_639_1") in rank and not (l.get("file_path") or "").endswith(".svg")]
    ok.sort(key=lambda l: (rank[l.get("iso_639_1")], -(l.get("vote_average") or 0)))
    if not ok:
        return "", ""
    return tmdb.image_url(ok[0]["file_path"], "w500"), ok[0].get("iso_639_1") or ""


def fetch_logo(row: Dict) -> str:
    """Look the title's logo up on TMDB (and cache the answer, even 'none')."""
    from core import tmdb
    url, lang = "", ""
    try:
        media = row.get("media_type") or "anime"
        params = {"include_image_language": "en,null,ja"}
        if media in ("tv", "movie") and row.get("tmdb_id"):
            im = tmdb.get(f"/{media}/{int(row['tmdb_id'])}/images", params, ttl=7 * 86400) or {}
            url, lang = _best(im.get("logos"))
        else:
            fmt = (row.get("format") or "").upper()
            kinds = ("movie", "tv") if fmt == "MOVIE" else ("tv", "movie")
            for q in [t for t in (row.get("english_title"), row.get("romaji_title")) if t]:
                for kind in kinds:
                    res = (tmdb.get(f"/search/{kind}", {"query": q}, ttl=7 * 86400) or {}).get("results") or []
                    res = [r for r in res if 16 in (r.get("genre_ids") or [])]   # animation only
                    if res:
                        im = tmdb.get(f"/{kind}/{res[0]['id']}/images", params, ttl=7 * 86400) or {}
                        url, lang = _best(im.get("logos"))
                        break
                if url:
                    break
    except Exception:
        url, lang = "", ""
    if url:                              # download now, so the slide shows it at once
        try:
            from core.image_cache import download_image
            download_image(url)
        except Exception:
            pass
    _store(row, url, lang)
    return url


def accent(row: Dict) -> str:
    """The title's signature colour, made readable on Raikō's dark surfaces."""
    c = row.get("cover_color") or ""
    if not c:
        return ""
    from core.events import readable_accent
    return readable_accent(c)
