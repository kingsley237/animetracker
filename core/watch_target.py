"""
Raikō - what "Watch" means for a title right now (for quick links).

state       label        when
next        Ep 7 / S01E07   an aired episode you haven't watched (finished
                         anime, or an airing show you're behind on)
caught_up   ""           airing, every aired episode watched (airs_at = next one)
done        ""           ended and fully watched (a rewatch)
upcoming    ""           nothing has aired yet
movie       ""           a movie you can watch at home (or already watched)
waiting     ""           a movie not out at home yet
"""
from __future__ import annotations

from typing import Dict


def watch_target(db, row: Dict) -> Dict:
    media = row.get("media_type") or "anime"
    if media == "movie":
        try:
            from core.kinema_sync import release_state
            ready = release_state(row)["state"] == "digital" or row.get("watch_status") == "completed"
        except Exception:
            ready = row.get("watch_status") == "completed"
        return {"state": "movie" if ready else "waiting", "label": "", "airs_at": None}
    if media == "tv":
        p = db.tv_progress(row["id"])
        if p["next"]:
            e = p["next"]
            return {"state": "next", "label": f"S{e['season_number']:02d}E{e['episode_number']:02d}",
                    "airs_at": None, "episode": (e["season_number"], e["episode_number"])}
        if not p["aired"]:
            return {"state": "upcoming", "label": "", "airs_at": None}
        running = (row.get("status") or "") in ("RELEASING", "HIATUS", "NOT_YET_RELEASED")
        up = p.get("upcoming")
        return {"state": "caught_up" if running or up else "done", "label": "",
                "airs_at": (up or {}).get("air_date")}
    from core.up_next import _anime_counts
    total, aired, watched, ended = _anime_counts(db, row)
    if not aired:
        return {"state": "upcoming", "label": "", "airs_at": row.get("next_episode_at")}
    n = next((k for k in range(1, aired + 1) if k not in watched), None)
    if n:
        return {"state": "next", "label": f"Ep {n + (row.get('episode_offset') or 0)}", "airs_at": None,
                "episode": n}
    return {"state": "done" if ended else "caught_up", "label": "", "airs_at": row.get("next_episode_at")}
