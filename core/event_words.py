"""
Raikō - playful wording on event days (events catalog "look.words").

Only a few, always-clear spots change, and only while the event is on:

  add        the sidebar Add button          "Add to the crew"
  watched    "episode watched" message       "{what} — another island cleared!"
  finished   "you finished it" message       "{title}: voyage complete!"

{what} is the episode ("Episode 7", "S01E07"), {title} the title. Anything an
event doesn't define keeps Raikō's normal wording.
"""
from __future__ import annotations

from typing import Dict, Optional


def _active_words() -> Dict[str, str]:
    try:
        from ui.theme import ThemeManager
        tm = ThemeManager.get()
        ev = getattr(tm, "event", None)
        if ev is None or tm.event_level == "off":
            return {}
        return ev.get("words") or {}
    except Exception:
        return {}


def word(key: str, default: str, **fmt) -> str:
    text: Optional[str] = _active_words().get(key)
    if not text:
        return default
    try:
        return text.format(**fmt)
    except (KeyError, IndexError, ValueError):
        return default
