"""Event themes: dates, intensity model, banner and coach mark."""
from datetime import date

from tests.conftest import pump


def test_windows_and_new_year_wrap():
    from core import events
    assert events.active(date(2026, 12, 24))["id"] == "christmas"
    assert events.active(date(2026, 12, 31))["id"] == "new_year"
    assert events.active(date(2027, 1, 2))["id"] == "new_year"
    assert events.active(date(2026, 10, 31))["id"] == "halloween"
    assert events.active(date(2026, 11, 27)) is None
    ny = events.BY_ID["new_year"]
    assert events.season_key(ny, date(2027, 1, 1)) == events.season_key(ny, date(2026, 12, 31)) == "new_year-2026"
    up = events.upcoming(date(2026, 11, 27), limit=10)
    assert [e["id"] for e, *_ in up][:3] == ["jump_festa", "christmas", "new_year"]
    assert {e["id"] for e, *_ in events.upcoming(date(2026, 11, 27), limit=50)} >= {"halloween", "season_spring", "season_summer", "season_fall", "oscars", "anime_expo"}


def test_intensity_respects_an_explicit_theme(monkeypatch):
    from core import events
    from ui.themes_catalog import build
    monkeypatch.setenv("RAIKO_DATE", "2026-12-25")
    ev = events.active()
    # default look -> the full event theme
    t, e, level = events.resolve(build("raiko_night"), "raiko_night")
    assert e["id"] == "christmas" and level == "full" and t.extra["event"] == "christmas"
    assert t.roles != build("raiko_night").roles and t.extra.get("ornaments")
    # a theme you chose yourself -> it stays; only decorations are added
    own = build("sakura_dawn")
    t, e, level = events.resolve(own, "sakura_dawn")
    assert level == "decorations" and t.roles == own.roles and t.extra.get("ornaments")
    # your banner choice wins for this year; a per-event setting otherwise
    events.set_choice(ev, "off")
    assert events.resolve(own, "sakura_dawn")[2] == "off"
    events.set_choice(ev, "kept")
    events.set_setting("christmas", "full")
    assert events.resolve(own, "sakura_dawn")[2] == "full"
    events.set_setting("christmas", "auto")
    events.set_ask_first(True)
    assert events.resolve(own, "sakura_dawn")[2] == "decorations"      # 'kept' = already answered
    events.set_choice(ev, "")
    assert events.resolve(own, "sakura_dawn")[2] == "off"              # ask first: nothing until yes
    events.set_ask_first(False)


def test_banner_flows_and_coach_mark_once(qapp, monkeypatch):
    from PyQt6.QtWidgets import QMainWindow, QPushButton, QVBoxLayout, QWidget
    from core import events
    from ui.event_banner import EventBanner, show_coach_mark
    from ui.theme import ThemeManager
    monkeypatch.setenv("RAIKO_DATE", "2026-10-30")
    tm = ThemeManager.get()
    tm.save("raiko_night", "", 1.0)
    tm.reapply()
    assert tm.event["id"] == "halloween" and tm.event_level == "full"
    win = QMainWindow()
    c = QWidget()
    v = QVBoxLayout(c)
    win._settings_btn = QPushButton("Settings")
    v.addWidget(win._settings_btn)
    b = EventBanner()
    v.addWidget(b)
    win.setCentralWidget(c)
    win.resize(900, 600)
    win.show()
    b.refresh()
    assert not b.isHidden()
    b._off()
    assert tm.event_level == "off" and not tm.theme.extra.get("event")      # switched back
    b.refresh()
    assert b.isHidden()                                                     # once per event per year
    events.set_choice(tm.event, "")
    tm.reapply()
    b.refresh()
    b._pick("hw_yokai")
    assert tm.theme.id == "hw_yokai" and events.variant(tm.event) == "hw_yokai"
    events.set_choice(tm.event, "")
    b.refresh()
    b._close()                                                              # ✕: stays, coach mark once
    pump(20)
    assert events.choice(tm.event) == "kept" and show_coach_mark(win) is None
    win.close()
    monkeypatch.setenv("RAIKO_DATE", "2026-11-27")             # an ordinary day (not "today": it may be a holiday)
    tm.reapply()
    assert tm.event is None
    pump(20)


def test_event_spotlight_slides_and_centrepieces(qapp, db, monkeypatch):
    from PyQt6.QtCore import QRectF
    from PyQt6.QtGui import QImage, QPainter
    from core import events
    from ui import decor
    from ui.home_page import HomePage
    ev = events.BY_ID["christmas"]
    page = HomePage(db)
    picks = [{"media_type": "movie", "provider_id": i, "title": f"Film {i}", "poster_url": "", "raw": {},
              "year": 1990} for i in range(3)] + [{"media_type": "movie", "provider_id": 9, "title": "Saved",
                                                    "poster_url": "", "raw": {}, "_lib_id": 42}]
    slides = page._event_slides(ev, picks)
    assert slides[0]["kind"] == "event" and slides[0]["title"] == "4 picks for Christmas"
    assert slides[0]["blurb"] == ev["tagline"] and "Next pick" in slides[0]["secondary"][0]
    assert [s["badge"] for s in slides[1:]] == ["CHRISTMAS PICK"] * 4
    assert slides[-1]["primary"][0] == "Open details"                 # already on your Watchlist
    assert page._event_slides(ev, [])[0]["title"] == "Merry Christmas"  # offline: greeting slide alone
    img = QImage(400, 300, QImage.Format.Format_ARGB32)
    p = QPainter(img)
    for eid in ("christmas", "halloween", "new_year", "season"):
        decor.draw_hero(p, QRectF(0, 0, 400, 300), 1.3, eid)           # every centrepiece paints
    p.end()
    season = events.active(__import__("datetime").date(2026, 10, 3))
    assert season["category"] == "anime" and events.intensity(season, "raiko_night") == "full" and events.intensity(season, "sakura_dawn") == "decorations"
    page.deleteLater()
    pump(20)


def _sched(ep, total, pop, mid=500, color="#f1a143", when=None):
    import time as _t
    return {"episode": ep, "airingAt": when or int(_t.time()), "media": {
        "id": mid, "title": {"english": f"Show {mid}", "romaji": ""}, "popularity": pop, "episodes": total,
        "status": "RELEASING", "format": "TV", "isAdult": False, "averageScore": 84,
        "coverImage": {"large": "c", "color": color}, "bannerImage": "b", "trailer": {"id": "tr", "site": "youtube"},
        "characters": {"nodes": [{"name": {"full": f"Hero {i}"}, "image": {"large": f"img{i}"}} for i in range(6)]}}}


def test_anime_events_premiere_farewell_and_yours_first(db, monkeypatch):
    from core import anime_events
    from tests.conftest import add_anime
    add_anime(db, "Mine", "watching", anilist_id=7)
    monkeypatch.setattr(anime_events, "_schedule", lambda a, b: [
        _sched(1, 12, 300_000, mid=1), _sched(5, 12, 900_000, mid=2),     # big premiere; mid-season episode
        _sched(24, 24, 40_000, mid=7)])                                   # finale of a show you watch
    ev = anime_events.detect(db)
    assert ev["kind"] == "farewell" and ev["anilist_id"] == 7 and ev["lib_id"]   # yours beats more popular
    assert len(ev["portraits"]) == 5 and ev["greeting"] == "Thank you, Show 7"
    monkeypatch.setattr(anime_events, "_schedule", lambda a, b: [_sched(1, 12, 300_000, mid=1),
                                                                 _sched(1, 12, 20_000, mid=3)])
    ev = anime_events.detect(db)
    assert ev["kind"] == "premiere" and ev["anilist_id"] == 1
    monkeypatch.setattr(anime_events, "_schedule", lambda a, b: [_sched(1, 12, 20_000, mid=3)])
    assert anime_events.detect(db) is None                                # not anticipated, not yours


def test_show_event_decorates_and_offers_its_colours(qapp, db, monkeypatch):
    from core import anime_events, events
    from ui.theme import ThemeManager, contrast
    from ui.themes_catalog import build
    monkeypatch.setattr(anime_events, "_schedule", lambda a, b: [_sched(1, 12, 300_000, mid=1, color="#93281a")])
    ev = anime_events.detect(db)
    day = events.today().strftime("%Y-%m-%d")
    ev["date"] = day
    anime_events.store(day, ev)
    assert events.active()["id"] == ev["id"]                              # beats the calendar for its day
    t, e, level = events.resolve(build("raiko_night"), "raiko_night")
    assert level == "decorations" and t.roles == build("raiko_night").roles and t.extra.get("event")
    events.set_choice(e, "full")
    t, e, level = events.resolve(build("raiko_night"), "raiko_night")
    acc = t.roles["violet"]
    assert level == "full" and contrast(acc, "#12141d") >= 3 and contrast("#0b0d12", acc) >= 4.5
    events.set_choice(e, "")
    tm = ThemeManager.get()
    tm.reapply()
    from ui.event_banner import EventBanner, _Portraits
    b = EventBanner()
    b.refresh()
    assert b.findChildren(_Portraits) and not b.isHidden()
    from ui.home_page import HomePage
    page = HomePage(db)
    s = page._event_slides(ev, [])
    assert len(s) == 1 and s[0]["badge"] == "PREMIERE DAY" and len(s[0]["portraits"]) == 5
    assert s[0]["secondary"][0].endswith("Trailer") and s[0]["primary"][0].startswith("Preview")
    anime_events.store(day, None)
    tm.reapply()
    b.deleteLater()
    page.deleteLater()
    pump(20)


def test_milestones_once_and_quiet_first_time(db):
    from core import milestones
    from tests.conftest import add_anime
    for i in range(9):
        add_anime(db, f"M{i}", "completed", media_type="movie")
    assert milestones.check(db) is None                                   # first run: quiet baseline
    add_anime(db, "M9", "completed", media_type="movie")
    assert milestones.check(db) == ("movies", 10)
    assert milestones.check(db) is None                                   # never twice


def test_holiday_and_show_share_a_day(qapp, db, monkeypatch):
    from core import anime_events, events
    from ui.theme import ThemeManager
    monkeypatch.setenv("RAIKO_DATE", "2026-10-31")
    monkeypatch.setattr(anime_events, "_schedule", lambda a, b: [_sched(1, 12, 300_000, mid=1)])
    monkeypatch.setattr(anime_events, "tmdb_art", lambda *a: {"logo": "", "backdrops": []})
    monkeypatch.setattr(anime_events, "prefetch", lambda ev: None)
    ev = anime_events.detect(db)
    ev["date"] = "2026-10-31"
    anime_events.store("2026-10-31", ev)
    evs = events.active_all()
    assert [e["id"] for e in evs] == ["halloween", ev["id"]]              # the holiday keeps the look
    tm = ThemeManager.get()
    tm.reapply()
    assert tm.event["id"] == "halloween" and len(tm.events) == 2
    from ui.event_banner import EventBanner
    b = EventBanner()
    b.refresh()
    assert len(b.findChildren(type(b._inner), "eventBannerInner")) == 1
    from PyQt6.QtWidgets import QFrame
    assert b.findChildren(QFrame, "eventBannerSep")                       # two rows
    from ui.home_page import HomePage
    page = HomePage(db)
    page._load_event_picks()
    assert len(page._events) == 2
    # the logo dresses up and names the day
    from PyQt6.QtGui import QPixmap
    from ui import event_logo
    px = event_logo.render(QPixmap(), tm.event)
    assert not px.isNull() and event_logo.subtitle(tm.event, 2026) == "Happy Halloween"
    assert event_logo.subtitle(ev, 2026).startswith("Premiere")
    anime_events.store("2026-10-31", None)
    tm.reapply()
    b.deleteLater()
    page.deleteLater()
    pump(20)


def test_moments_once_each(qapp, db):
    from PyQt6.QtWidgets import QMainWindow, QWidget
    from core import events
    from ui.event_message import EventMoment, show_moment
    win = QMainWindow()
    win.setCentralWidget(QWidget())
    win.resize(1000, 700)
    ev = events.EVENTS[0]
    m = show_moment(win, ev)
    assert isinstance(m, EventMoment) and m.card.width() > 0
    m.card.grab()                                                         # paints without error
    m.close_moment()
    assert show_moment(win, ev) is None                                   # once
    m2 = show_moment(win, ev, force=True)                                 # re-open from the banner
    assert m2 is not None
    m2.close_moment()
    win.deleteLater()
    pump(20)


def test_catalog_is_data_validated_and_ruled(tmp_path, monkeypatch):
    from datetime import date
    from core import event_catalog as cat, events
    ev = events.BY_ID["comic_con"]                               # 4th Thursday of July
    assert cat.occurrence(ev, 2027) == (date(2027, 7, 22), date(2027, 7, 25))
    assert events.setting("lunar_new_year") == "off"              # cultural / religious: opt-in
    assert events.setting("valentines") == "auto"
    bad = {"version": 99, "events": [
        {"id": "ok_one", "name": "Fine", "category": "anime", "when": {"fixed": [5, 5]},
         "look": {"ambient": "stars", "colors": ["#ffffff", "javascript:alert(1)"]}},
        {"id": "BAD ID", "category": "anime", "when": {"fixed": [1, 1]}},
        {"id": "no_date", "category": "anime", "when": {"fixed": [2, 31]}},
        {"id": "weird", "category": "nope", "when": {"fixed": [1, 1]}},
        {"id": "evil_fx", "category": "anime", "when": {"fixed": [3, 3]}, "look": {"ambient": "exec"},
         "variants": ["not_a_theme"]}]}
    import json
    p = tmp_path / "events.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    monkeypatch.setattr(cat, "CACHE", p)
    import base64
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    k = Ed25519PrivateKey.generate()                              # downloaded catalogs must be signed
    monkeypatch.setattr(cat, "PUBLIC_KEY", base64.b64encode(k.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode())
    p.with_suffix(".json.sig").write_text(base64.b64encode(k.sign(p.read_bytes())).decode(), encoding="ascii")
    evs, _labels = cat.load()
    ids = {e["id"] for e in evs}
    assert "ok_one" in ids and "evil_fx" in ids and not ({"BAD ID", "no_date", "weird"} & ids)
    ok = next(e for e in evs if e["id"] == "ok_one")
    assert ok["extra"]["ambient"]["colors"] == ["#ffffff"]        # only real colours survive
    fx = next(e for e in evs if e["id"] == "evil_fx")
    assert "extra" not in fx and fx["variants"] == []             # unknown effects / themes dropped


def test_signed_catalog_only(tmp_path, monkeypatch):
    import base64
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    from core import event_catalog as cat
    k = Ed25519PrivateKey.generate()
    pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    monkeypatch.setattr(cat, "PUBLIC_KEY", base64.b64encode(pub).decode())
    data = b'{"version": 99, "events": []}'
    good = base64.b64encode(k.sign(data)).decode()
    assert cat.verify(data, good)
    assert not cat.verify(data + b" ", good)                       # tampered: rejected
    assert not cat.verify(data, base64.b64encode(Ed25519PrivateKey.generate().sign(data)).decode())
    p = tmp_path / "events.json"
    p.write_bytes(data)
    monkeypatch.setattr(cat, "CACHE", p)
    assert not cat._cache_signed()                                  # no signature file: not used
    p.with_suffix(".json.sig").write_text(good, encoding="ascii")
    assert cat._cache_signed()


def test_event_look_fields_and_words(qapp, monkeypatch):
    from core import event_catalog as cat, events
    from core.event_scheme import theme_for
    from core.event_words import word
    from ui.themes_catalog import ORDER, _EVENT_DEFS
    ids = set(ORDER) | set(_EVENT_DEFS)
    ok = cat._valid({"id": "x_day", "category": "anime", "when": {"fixed": [1, 1]},
                     "look": {"font": "Bangers", "radius": 9, "words": {"add": "Add!", "hack": "no"},
                              "icon": "fluent-emoji-flat:dragon", "centrepiece": "dragonballs",
                              "outfit": "straw", "art": {"anilist": "21"}}}, ids)
    assert ok["font"] == "Bangers" and ok["radius"] == 1.7 and ok["words"] == {"add": "Add!"}
    assert ok["icon"] and ok["centrepiece"] == "dragonballs" and ok["art"] == {"anilist": 21}
    bad = cat._valid({"id": "y_day", "category": "anime", "when": {"fixed": [1, 1]},
                      "look": {"font": "Comic Sans", "icon": "../../etc", "centrepiece": "exec",
                               "outfit": "nothing", "art": {"anilist": "abc"}}}, ids)
    assert not any(k in bad for k in ("font", "icon", "centrepiece", "outfit", "art"))
    t = theme_for(events.BY_ID["one_piece_day"])
    assert t.fonts.get("display") == "Bangers" and t.extra.get("mascot") == "straw"
    from ui.theme import ThemeManager
    tm = ThemeManager.get()
    monkeypatch.setattr(tm, "event", events.BY_ID["one_piece_day"])
    monkeypatch.setattr(tm, "event_level", "full")
    assert word("watched", "Ep 3 watched.", what="Ep 3") == "Ep 3 — another island cleared!"
    assert word("nothing_here", "plain") == "plain"
    monkeypatch.setattr(tm, "event_level", "off")
    assert word("watched", "Ep 3 watched.", what="Ep 3") == "Ep 3 watched."


def test_every_centrepiece_and_outfit_draws(qapp):
    from PyQt6.QtCore import QRectF
    from PyQt6.QtGui import QImage, QPainter
    from ui.decor import draw_hero, draw_rai
    from ui.decor_events import CENTREPIECES
    img = QImage(400, 300, QImage.Format.Format_ARGB32)
    p = QPainter(img)
    for name in list(CENTREPIECES) + ["tree", "pumpkin", "fireworks", "sparkle"]:
        for t in (0.0, 1.7):
            draw_hero(p, QRectF(0, 0, 400, 300), t, name)
    for outfit in ("flower", "straw", "bowtie", "lantern", "santa", "witch", "party"):
        draw_rai(p, QRectF(0, 0, 120, 120), 1.0, outfit)
    p.end()
