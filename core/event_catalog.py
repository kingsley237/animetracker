"""
Raikō - the events catalog (resources/events.json): data, not code.

Dates are rules:
  {"fixed": [m, d]}                               same day every year
  {"nth_weekday": {"month", "weekday", "n"}}      e.g. 4th Thursday of July (weekday: Mon=0)
  {"by_year": {"2027": [m, d], ...}}              lunar / announced dates
  + "days" (length) and optional "before" (days of build-up)

Looks come from a fixed set of safe effects (ambient kind + colours), or a
full theme variant that exists in themes_catalog. Anything else is dropped.

Updates: the bundled file ships with Raikō; a newer catalog can be fetched
weekly (refresh()) from the project's repository and is cached in
~/.animetracker/events.json. It's validated exactly like the bundled one -
it's plain data, so the worst a bad file can do is be ignored.
"""
from __future__ import annotations

import json
import re
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

BUNDLED = Path(__file__).resolve().parent.parent / "resources" / "events.json"
CACHE = Path.home() / ".animetracker" / "events.json"
REMOTE = "https://raw.githubusercontent.com/kingsley237/animetracker/main/resources/events.json"

AMBIENTS = {"snow", "petals", "leaves", "confetti", "stars", "fireflies", "embers"}
CATEGORIES = ("holidays", "seasons", "anime", "film_tv")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_ID = re.compile(r"^[a-z0-9_]{2,40}$")


def _txt(v, n=200) -> str:
    return str(v)[:n] if isinstance(v, (str, int, float)) else ""


def _valid_when(w) -> Optional[Dict]:
    if not isinstance(w, dict):
        return None
    days = int(w.get("days", 1)) if str(w.get("days", 1)).isdigit() else 1
    before = int(w.get("before", 0)) if str(w.get("before", 0)).isdigit() else 0
    out = {"days": max(1, min(days, 31)), "before": max(0, min(before, 14))}
    try:
        if "fixed" in w:
            m, d = (int(x) for x in w["fixed"])
            date(2028, m, d)
            out["fixed"] = (m, d)
        elif "nth_weekday" in w:
            r = w["nth_weekday"]
            out["nth"] = (int(r["month"]), int(r["weekday"]) % 7, max(1, min(int(r["n"]), 5)))
        elif "by_year" in w:
            out["by_year"] = {int(y): (int(v[0]), int(v[1])) for y, v in dict(w["by_year"]).items()}
            for y, (m, d) in out["by_year"].items():
                date(y, m, d)
        else:
            return None
    except (TypeError, ValueError, KeyError):
        return None
    return out


def _valid(ev: Dict, theme_ids) -> Optional[Dict]:
    if not isinstance(ev, dict) or not _ID.match(str(ev.get("id", ""))):
        return None
    cat = ev.get("category")
    when = _valid_when(ev.get("when"))
    if cat not in CATEGORIES or not when:
        return None
    look = ev.get("look") or {}
    colors = [c for c in (look.get("colors") or []) if isinstance(c, str) and _HEX.match(c)][:4]
    palette = [c for c in (look.get("palette") or []) if isinstance(c, str) and _HEX.match(c)][:4]
    ambient = look.get("ambient") if look.get("ambient") in AMBIENTS else None
    variants = [v for v in (ev.get("variants") or []) if v in theme_ids]
    out = {
        "id": ev["id"], "name": _txt(ev.get("name"), 60) or ev["id"], "category": cat,
        "emoji": _txt(ev.get("emoji"), 8) or "✨", "anim": _txt(ev.get("anim"), 8) or "✨",
        "when": when, "default": "off" if ev.get("default") == "off" else "on",
        "variants": variants, "greeting": _txt(ev.get("greeting"), 60) or _txt(ev.get("name"), 60),
        "line": _txt(ev.get("line")), "tagline": _txt(ev.get("tagline")),
        "letter": _txt(ev.get("letter"), 30), "season": _txt(ev.get("season"), 10),
        "palette": palette or (colors[:3] + ["#ffffff"] if len(colors) >= 3 else []),
    }
    if ambient:
        out["extra"] = {"ambient": {"kind": ambient, "density": 0.35, "colors": colors or ["#ffffff"]},
                        "ornaments": [{"anchor": "logo", "kind": "sparkles"}]}
    return out


def _read(path: Path) -> Optional[Dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and isinstance(data.get("events"), list) else None
    except Exception:
        return None


def load() -> Tuple[List[Dict], Dict[str, str]]:
    """(validated events, category labels): the newest of bundled / cached."""
    from ui.themes_catalog import ORDER, _EVENT_DEFS
    theme_ids = set(ORDER) | set(_EVENT_DEFS)
    best = _read(BUNDLED) or {"events": []}
    cached = _read(CACHE)
    if cached and int(cached.get("version", 0)) > int(best.get("version", 0)):
        best = cached
    evs = [v for v in (_valid(e, theme_ids) for e in best["events"]) if v]
    seen, out = set(), []
    for e in evs:
        if e["id"] not in seen:
            seen.add(e["id"])
            out.append(e)
    labels = {k: _txt(v, 40) for k, v in (best.get("categories") or {}).items() if k in CATEGORIES}
    return out, {**{"holidays": "Holidays", "seasons": "Seasons", "anime": "Anime world",
                    "film_tv": "Film & TV"}, **labels}


def occurrence(ev: Dict, year: int) -> Optional[Tuple[date, date]]:
    """(start, end) of the event in `year`, or None when that year has no date."""
    w = ev["when"]
    if "fixed" in w:
        s = date(year, *w["fixed"])
    elif "nth" in w:
        m, wd, n = w["nth"]
        first = date(year, m, 1)
        s = first + timedelta(days=(wd - first.weekday()) % 7 + 7 * (n - 1))
        if s.month != m:
            return None
    else:
        md = w["by_year"].get(year)
        if not md:
            return None
        s = date(year, *md)
    return s - timedelta(days=w["before"]), s + timedelta(days=w["days"] - 1)


def window(ev: Dict, d: date) -> Optional[Tuple[date, date]]:
    """The current or next occurrence around `d`."""
    for y in (d.year - 1, d.year, d.year + 1, d.year + 2):
        occ = occurrence(ev, y)
        if occ and occ[1] >= d:
            return occ
    return None


def refresh(timeout: int = 10) -> bool:
    """Fetch a newer catalog (background, at most weekly). True when updated."""
    try:
        if CACHE.exists() and time.time() - CACHE.stat().st_mtime < 7 * 86400:
            return False
        import requests
        r = requests.get(REMOTE, timeout=timeout)
        if r.status_code != 200 or len(r.content) > 200_000:
            return False
        data = r.json()
        if not isinstance(data, dict) or not isinstance(data.get("events"), list):
            return False
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return True
    except Exception:
        return False
