"""
Raikō - one traffic controller for every AniList request.

AniList allows ~30 requests a minute (it was 90; it's been lowered) and also
refuses short bursts. Before this, each part of Raikō (airing refresh, sequel
scan, metadata sync, Discover, events...) called AniList on its own: they
burst together at start-up, all got "429 Too Many Requests", all waited the
same 60 s and burst again - forever.

Now every request passes through here:

  spacing      at most one request every SPACING seconds (~28/min)
  priority     what you're doing right now (search, opening a title) goes
               before background work (refreshes, scans) - background code
               runs inside `with anilist_gate.background():`
  one back-off when AniList says "slow down" (429 + Retry-After), *everyone*
               waits that long once, with a little jitter - no retry storms
  headroom     AniList says how many requests are left this minute; as that
               drops, requests are spread out so the minute isn't used up early.
               The allowance is per internet address - on shared connections
               (Starlink, mobile carriers: many customers behind one address)
               other people's apps use it too, which is why Raikō kept being
               refused even when it was quiet.
"""
from __future__ import annotations

import contextlib
import random
import threading
import time
from typing import Mapping, Optional

SPACING = 2.1              # seconds between requests (30/min limit)
FOREGROUND_MAX_WAIT = 25   # an interactive request gives up rather than freeze the UI longer

_cond = threading.Condition()
_state = {"next": 0.0, "blocked": 0.0, "fg_waiting": 0, "last_ok": 0.0, "last_429": 0.0}
_local = threading.local()


@contextlib.contextmanager
def background():
    """Requests made inside this block yield to interactive ones."""
    prev = getattr(_local, "bg", False)
    _local.bg = True
    try:
        yield
    finally:
        _local.bg = prev


def is_background() -> bool:
    return bool(getattr(_local, "bg", False))


def acquire() -> bool:
    """Wait for this thread's turn. False = an interactive request would have to
    wait too long (AniList asked us to back off) - the caller should give up."""
    bg = is_background()
    with _cond:
        if not bg:
            _state["fg_waiting"] += 1
        try:
            while True:
                now = time.monotonic()
                ready = max(_state["next"], _state["blocked"])
                if not bg and ready - now > FOREGROUND_MAX_WAIT:
                    return False
                if bg and _state["fg_waiting"] > 0:
                    _cond.wait(0.25)
                    continue
                if now >= ready:
                    _state["next"] = now + SPACING
                    return True
                _cond.wait(min(ready - now, 1.0))
        finally:
            if not bg:
                _state["fg_waiting"] -= 1
            _cond.notify_all()


def report(status: int, headers: Optional[Mapping] = None):
    """Tell the controller how AniList answered."""
    headers = headers or {}
    with _cond:
        now = time.monotonic()
        if status == 429:
            try:
                wait = float(headers.get("Retry-After") or 60)
            except (TypeError, ValueError):
                wait = 60.0
            _state["blocked"] = max(_state["blocked"], now + wait + random.uniform(0.5, 3.0))
            _state["last_429"] = now
        elif 200 <= status < 300:
            _state["last_ok"] = now
            try:
                remaining = int(headers.get("X-RateLimit-Remaining", 99))
            except (TypeError, ValueError):
                remaining = 99
            # The allowance is per internet address, and on shared connections
            # (Starlink, mobile carriers) other people use it too. Spread what's
            # left over the rest of the minute instead of running into a 429.
            if remaining <= 3:
                _state["next"] = max(_state["next"], now + 15)
            elif remaining < 28:
                _state["next"] = max(_state["next"], now + min(12.0, 60.0 / (remaining + 1)))
        _cond.notify_all()


def busy_for() -> float:
    """Seconds until AniList will be asked again (0 when not backing off)."""
    return max(0.0, _state["blocked"] - time.monotonic())


def recently_ok(within: float = 120) -> bool:
    return _state["last_ok"] and time.monotonic() - _state["last_ok"] < within


def reset():
    """Tests: forget all timing state."""
    with _cond:
        _state.update({"next": 0.0, "blocked": 0.0, "fg_waiting": 0, "last_ok": 0.0, "last_429": 0.0})
