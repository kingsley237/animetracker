"""
Raikō - Plan to watch / Watchlist (anime and TV), grouped by where each title
is in its release, nearest first.

  airing      Airing now            soonest next episode first
  out         Out now · ready to binge   newest first
  soon        Coming soon           nearest premiere first ("Jan 19, 2027",
                                    month-only "Jan 2027" after that month's exact dates)
  tba         Date not announced    only a year (or nothing) known, earliest first

Dates come in mixed precision ("Jan 19, 2027", "Jan 2027", "2027"); a show
with a next-episode time uses that.
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple

GROUPS = [
    ("airing", "Airing now", "#34d399"),
    ("out", "Out now · ready to binge", "#a594f9"),
    ("soon", "Coming soon", "#fbbf24"),
    ("tba", "Date not announced", "#6b7280"),
]
_SEASON_MONTH = {"WINTER": 1, "SPRING": 4, "SUMMER": 7, "FALL": 10}


def parse_date(s) -> Tuple[Optional[datetime], str]:
    """(date, precision) where precision is 'day' | 'month' | 'year' | ''."""
    s = str(s or "").strip()
    if not s:
        return None, ""
    for fmt, prec in (("%b %d, %Y", "day"), ("%Y-%m-%d", "day"), ("%B %d, %Y", "day"),
                      ("%b %Y", "month"), ("%B %Y", "month"), ("%Y-%m", "month"), ("%Y", "year")):
        try:
            return datetime.strptime(s, fmt), prec
        except ValueError:
            continue
    return None, ""


def _when(row: Dict) -> Tuple[Optional[float], str]:
    """Best known release moment (timestamp, precision)."""
    nxt = row.get("next_episode_at")
    if nxt:
        return float(nxt), "day"
    d, prec = parse_date(row.get("start_date"))
    if prec == "year" and row.get("season") in _SEASON_MONTH:      # "2027" + WINTER -> Jan 2027
        d, prec = d.replace(month=_SEASON_MONTH[row["season"]]), "month"
    if d is None and row.get("season_year"):
        y = int(row["season_year"])
        if row.get("season") in _SEASON_MONTH:
            return datetime(y, _SEASON_MONTH[row["season"]], 1).timestamp(), "month"
        return datetime(y, 1, 1).timestamp(), "year"
    return (d.timestamp() if d else None), prec


def _sort_ts(row: Dict) -> Optional[float]:
    """Month-only dates sort at the end of their month: exact dates first."""
    ts, prec = _when(row)
    if ts is None:
        return None
    return ts + (27 * 86400 if prec == "month" else 300 * 86400 if prec == "year" else 0)


def group_of(row: Dict) -> str:
    st = (row.get("status") or "").upper()
    if st in ("RELEASING", "HIATUS"):
        return "airing"
    if st in ("FINISHED", "CANCELLED"):
        return "out"
    ts, prec = _when(row)
    if ts is not None and prec in ("day", "month"):
        if prec == "day" and ts < time.time() - 86400:
            return "out"                          # premiered already, status not refreshed yet
        return "soon"
    return "tba"


def group(rows: List[Dict]) -> List[Tuple[str, str, str, List[Dict]]]:
    """[(key, label, colour, rows)] in display order, empty groups left out."""
    far = 9e12
    buckets: Dict[str, List[Dict]] = {k: [] for k, _, _ in GROUPS}
    for r in rows:
        buckets[group_of(r)].append(r)
    buckets["airing"].sort(key=lambda r: (float(r.get("next_episode_at") or far), -(_when(r)[0] or 0)))
    buckets["out"].sort(key=lambda r: -(_when(r)[0] or 0))
    buckets["soon"].sort(key=lambda r: _sort_ts(r) or far)
    buckets["tba"].sort(key=lambda r: _sort_ts(r) or far)
    return [(k, label, color, buckets[k]) for k, label, color in GROUPS if buckets[k]]


def when_label(row: Dict) -> str:
    """Short date for a card's group context: 'Jan 19', 'Jan 2027', '2027'."""
    ts, prec = _when(row)
    if ts is None:
        return "TBA"
    d = datetime.fromtimestamp(ts)
    if prec == "day":
        return d.strftime("%b ") + str(d.day) + ("" if d.year == datetime.now().year else d.strftime(", %Y"))
    if prec == "month":
        return d.strftime("%b %Y")
    return str(d.year)
