"""The AniList traffic controller: spacing, priority, one shared back-off."""
import threading
import time

import pytest


@pytest.fixture
def gate(monkeypatch):
    from core import anilist_gate as g
    g.reset()
    monkeypatch.setattr(g, "SPACING", 0.05)
    yield g
    g.reset()


def test_requests_are_spaced(gate):
    t = time.monotonic()
    for _ in range(4):
        assert gate.acquire()
    assert time.monotonic() - t >= 0.14            # 3 gaps of 0.05 s


def test_429_holds_everyone_back_once(gate):
    gate.acquire()
    gate.report(429, {"Retry-After": "0.3"})
    assert gate.busy_for() > 0.2
    t = time.monotonic()
    with gate.background():
        assert gate.acquire()
    assert time.monotonic() - t >= 0.3


def test_interactive_gives_up_instead_of_freezing(gate, monkeypatch):
    monkeypatch.setattr(gate, "FOREGROUND_MAX_WAIT", 0.2)
    gate.report(429, {"Retry-After": "5"})
    t = time.monotonic()
    assert gate.acquire() is False                 # a click doesn't wait a minute
    assert time.monotonic() - t < 0.1
    with gate.background():                        # background work just waits its turn later
        pass


def test_interactive_goes_before_background(gate):
    gate.acquire()
    gate.report(429, {"Retry-After": "0.2"})
    order = []

    def bg():
        with gate.background():
            gate.acquire()
            order.append("background")

    def fg():
        time.sleep(0.05)
        gate.acquire()
        order.append("you")
    ts = [threading.Thread(target=bg), threading.Thread(target=fg)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(10)
    assert order == ["you", "background"]


def test_low_allowance_spreads_requests(gate):
    gate.acquire()
    gate.report(200, {"X-RateLimit-Remaining": "5"})
    assert gate._state["next"] - time.monotonic() > 5      # ~60/6 s apart while little is left
    gate.reset()
    gate.report(200, {"X-RateLimit-Remaining": "29"})
    assert gate._state["next"] - time.monotonic() < 1


def test_status_check_treats_slow_down_as_up(gate, monkeypatch):
    from core import anilist_status
    gate.report(429, {"Retry-After": "30"})
    up, msg = anilist_status.check_anilist_status()
    assert up and "busy" in msg


def test_post_reuses_recent_identical_answers(gate, monkeypatch):
    import importlib
    import requests
    import core.api as api
    importlib.reload(api)                          # the real _post (conftest stubs it)
    calls = []

    class R:
        status_code = 200
        headers = {"X-RateLimit-Remaining": "29"}

        def raise_for_status(self):
            pass

        def json(self):
            return {"data": {"Media": {"id": 1}}}
    monkeypatch.setattr(requests, "post", lambda *a, **k: calls.append(1) or R())
    a = api._post("q", {"x": 1})
    a["Media"]["id"] = 99                          # a caller changing its copy...
    b = api._post("q", {"x": 1})
    assert len(calls) == 1 and b["Media"]["id"] == 1   # ...doesn't change the cached answer
    api._recent.clear()
