"""Plan to watch groups, one-click rating, quick links up top."""
import time
from datetime import datetime, timedelta

from tests.conftest import add_anime, pump


def _fmt(d):
    return d.strftime("%b ") + d.strftime("%d, %Y")


def test_plan_groups_nearest_first():
    from core.plan_groups import group, when_label
    soon = datetime.now() + timedelta(days=10)
    later = datetime.now() + timedelta(days=40)
    rows = [
        {"id": 1, "status": "NOT_YET_RELEASED", "start_date": _fmt(later)},
        {"id": 2, "status": "NOT_YET_RELEASED", "start_date": _fmt(soon)},
        {"id": 3, "status": "NOT_YET_RELEASED", "start_date": later.strftime("%b %Y")},   # month only
        {"id": 4, "status": "NOT_YET_RELEASED", "start_date": "2031"},                   # year only
        {"id": 5, "status": "RELEASING", "next_episode_at": int(time.time()) + 3600},
        {"id": 6, "status": "FINISHED", "start_date": "Oct 03, 2018"},
        {"id": 7, "status": "FINISHED", "start_date": "Oct 20, 2026"},
    ]
    g = {k: [r["id"] for r in rs] for k, _l, _c, rs in group(rows)}
    assert list(g) == ["airing", "out", "soon", "tba"]
    assert g["airing"] == [5] and g["out"] == [7, 6] and g["tba"] == [4]
    assert g["soon"][0] == 2                                     # nearest premiere on top
    assert g["soon"].index(1) < g["soon"].index(3) or later.day > 27   # exact date before month-only
    assert when_label(rows[3]) == "2031"


def test_quick_stars_rate_and_clear(qapp):
    from ui.quick_rate import QuickStars
    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import QMouseEvent
    from PyQt6.QtCore import QEvent
    s = QuickStars(None, size=14)
    got = []
    s.rated.connect(got.append)

    def click(star):
        x = (star - 1) * (14 + s._gap) + 7
        ev = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(x, 8), QPointF(x, 8),
                         Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        s.mousePressEvent(ev)
    click(5)
    click(5)                                                     # same star again clears
    assert got == [5, None] and s.value() == 0
    s.prompt("Rate it?", 50)
    assert s.prompting()
    pump(150)
    assert not s.prompting()                                     # the invitation just fades


def test_rating_an_unticked_episode_marks_it_watched(qapp, db):
    from ui.anime_watch import AnimeWatchSection
    aid = add_anime(db, "Show", "watching", total_episodes=3)
    sec = AnimeWatchSection(db)
    sec.load(db.get_anime_by_id(aid))
    sec._rate(2, 5)
    assert any(e["episode_num"] == 2 and e["watched"] for e in db.get_episodes(aid))
    assert {r["episode_num"]: r["score"] for r in db.get_ratings(aid)}[2] == 5
    sec._toggle(1, True)                                         # ticking invites a rating on that row
    from ui.anime_watch import _EpRow
    live = [sec.eps.itemAt(i).widget() for i in range(sec.eps.count())]
    rows = [w for w in live if isinstance(w, _EpRow) and w.n == 1]
    assert rows and rows[0].stars.prompting()
    sec.deleteLater()
    pump(20)


def test_card_rating_and_episode_invite(qapp, db):
    from ui.anime_card import AnimeCard
    aid = add_anime(db, "Card", "watching", total_episodes=3)
    card = AnimeCard(db.get_anime_by_id(aid), db)
    assert not card._ratable()                                   # not finished yet: rate episodes, not the show
    airing = AnimeCard(db.get_anime_by_id(add_anime(db, "Airing", "completed", status="RELEASING")), db)
    assert not airing._ratable()                                 # still airing: no overall rating yet
    done = add_anime(db, "Done", "completed", total_episodes=2)
    dcard = AnimeCard(db.get_anime_by_id(done), db)
    assert dcard._ratable()
    dcard._refresh_rate_badge()
    assert not dcard.rate_badge.isHidden()                       # finished, unrated: ☆ Rate reminder
    dcard._on_pill_rated(6)
    assert db.get_overall_rating(done) == 6 and dcard.rate_badge.isHidden()
    db.set_rating(aid, 0, 6.0, "")
    card._do_quick()                                             # ✓ next episode from the card
    assert card._rate_ep == ("anime", 1) and "Ep 1" in card.rate_pill.caption.text()
    card._on_pill_rated(4)                                       # rates that episode, not the show
    assert {r["episode_num"]: r["score"] for r in db.get_ratings(aid)}[1] == 4
    assert db.get_overall_rating(aid) == 6 and card._rate_ep is None
    planned = AnimeCard(db.get_anime_by_id(add_anime(db, "Later", "planned")), db)
    assert not planned._ratable()
    for w in (card, planned, airing, dcard):
        w.deleteLater()
    pump(20)


def test_watch_now_names_the_next_episode(qapp, db):
    from ui.watch_now import WatchNow, spec
    aid = add_anime(db, "Linked", "watching", total_episodes=3)
    assert spec(db, db.get_anime_by_id(aid)) is None             # no links: nothing shown
    db.add_anime_link(aid, "Channel", "https://t.me/example", "telegram") if hasattr(db, "add_anime_link") else None
    if not db.get_anime_links(aid):
        conn = db._get_conn()
        conn.execute("INSERT INTO anime_links (anime_id,label,url,platform,sort_order) VALUES (?,?,?,?,0)",
                     (aid, "Channel", "https://t.me/example", "telegram"))
        conn.commit()
    text, primary, _tip = spec(db, db.get_anime_by_id(aid))
    assert primary and "Watch Ep 1" in text and "Telegram" in text
    for n in (1, 2, 3):
        db.set_episode_watched(aid, n, True)
    text, primary, _tip = spec(db, db.get_anime_by_id(aid))     # ended + all watched: a quiet rewatch
    assert not primary and "Rewatch" in text
    up = add_anime(db, "Soon", "planned", status="NOT_YET_RELEASED", total_episodes=0)
    conn = db._get_conn()
    conn.execute("INSERT INTO anime_links (anime_id,label,url,platform,sort_order) VALUES (?,?,?,?,0)",
                 (up, "Channel", "https://t.me/x", "telegram"))
    conn.commit()
    assert spec(db, db.get_anime_by_id(up)) is None              # not aired: not at the top
    w = WatchNow(db)
    w.load(db.get_anime_by_id(aid))
    assert not w.isHidden() and w.more.isHidden()                # one link: no ▾
    w.deleteLater()
    pump(20)
