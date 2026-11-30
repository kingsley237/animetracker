"""
Raikō - "▶ Watch Ep 7 · Telegram": your quick links, where you need them
(top of the detail panel, the Home spotlight), named for what's next.

  next        ▶  Watch Ep 7 · Telegram         (primary: there's something to watch)
  movie       ▶  Watch · Netflix
  caught_up   Open Telegram  ·  next airs Fri  (quiet: you're up to date)
  done        ↻  Rewatch on Telegram           (quiet)
  upcoming / waiting   hidden at the top - the links stay in Quick links below

One link opens straight away; several get a ▾ with all of them (and "open in
browser"). Nothing shows when the title has no links.
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


def _platform_name(link: Dict) -> str:
    from core.link_opener import detect_platform, platform_label
    plat = link.get("platform") or "auto"
    if plat in ("auto", "other", ""):
        plat = detect_platform(link["url"])
    name = platform_label(plat)
    if name.lower() in ("other", "link", ""):
        return link.get("label") or "link"
    return name


def open_first(db, lib_id: int) -> bool:
    from core.link_opener import detect_platform, open_link
    links = db.get_anime_links(lib_id)
    if not links:
        return False
    l0 = links[0]
    plat = l0.get("platform") or detect_platform(l0["url"])
    if plat == "auto":
        plat = detect_platform(l0["url"])
    return open_link(l0["url"], platform=plat)


def _when(airs_at) -> str:
    if not airs_at:
        return ""
    try:
        d = datetime.fromtimestamp(int(airs_at)) if str(airs_at).isdigit() else datetime.strptime(str(airs_at)[:10], "%Y-%m-%d")
    except (TypeError, ValueError):
        return ""
    days = (d.date() - datetime.now().date()).days
    if days == 0:
        return "next episode today"
    if days == 1:
        return "next episode tomorrow"
    if 1 < days < 7:
        return "next episode " + d.strftime("%a")
    return "next episode " + d.strftime("%b ") + str(d.day)


def spec(db, row: Dict, for_top: bool = True) -> Optional[Tuple[str, bool, str]]:
    """(button text, primary?, tooltip) - or None when there's nothing to show."""
    if not row or row.get("id", 0) <= 0:
        return None
    links: List[Dict] = db.get_anime_links(row["id"])
    if not links:
        return None
    from core.watch_target import watch_target
    t = watch_target(db, row)
    where = _platform_name(links[0])
    if t["state"] == "next":
        return f"▶  Watch {t['label']} · {where}", True, f"Open {links[0].get('label') or where} to watch {t['label']}"
    if t["state"] == "movie":
        return f"▶  Watch · {where}", True, f"Open {links[0].get('label') or where}"
    if t["state"] == "caught_up":
        when = _when(t.get("airs_at"))
        return f"Open {where}", False, "You're caught up" + (f" — {when}." if when else ".")
    if t["state"] == "done":
        return f"↻  Rewatch on {where}", False, f"Open {links[0].get('label') or where}"
    if not for_top:
        return f"Open {where}", False, "Not out yet"
    return None


class WatchNow(QWidget):
    """The Watch button (+ ▾ for more links) for the top of a detail panel."""
    opened = pyqtSignal()

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._row: Optional[Dict] = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.btn = QPushButton()
        self.btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn.setMinimumHeight(38)
        self.btn.clicked.connect(self._open)
        self.more = QPushButton("▾")
        self.more.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.more.setFixedSize(34, 38)
        self.more.setToolTip("All quick links")
        self.more.clicked.connect(self._menu)
        lay.addWidget(self.btn)
        lay.addWidget(self.more)
        lay.addStretch()
        self.hint = QLabel()
        self.hint.setObjectName("plannedReleaseHint")
        self.setVisible(False)

    def load(self, row: Optional[Dict]):
        self._row = row
        s = spec(self.db, row) if row else None
        if not s:
            self.setVisible(False)
            return
        text, primary, tip = s
        many = len(self.db.get_anime_links(row["id"])) > 1
        self.btn.setText(text)
        self.btn.setToolTip(tip)
        self.btn.setObjectName("watchNowPrimary" if primary else "watchNowQuiet")
        self.more.setObjectName("watchNowMorePrimary" if primary else "watchNowMoreQuiet")
        for b in (self.btn, self.more):
            b.style().unpolish(b)
            b.style().polish(b)
        self.btn.setProperty("joined", "true" if many else "false")
        self.more.setVisible(many)
        self.setVisible(True)

    def refresh(self, *_):
        if self._row:
            fresh = self.db.get_anime_by_id(self._row["id"])
            self.load(fresh)

    def _open(self):
        if self._row and open_first(self.db, self._row["id"]):
            self.opened.emit()

    def _menu(self):
        if not self._row:
            return
        from ui.anime_links import LinkOpenMenu
        m = LinkOpenMenu(self._row["id"], self.db, self)
        m.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))


def hero_action(db, row: Dict) -> Optional[Tuple[str, Callable]]:
    """For the Home spotlight: ("▶ Watch Ep 7 · Telegram", open) or None."""
    s = spec(db, row)
    if not s or not s[1]:
        return None
    return s[0], (lambda lid=row["id"]: open_first(db, lid))
