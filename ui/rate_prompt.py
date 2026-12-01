"""
Raikō - "How was it?": rating a title once it has ended.

can_rate_title(db, row)   a title gets an overall rating once it's over: a
                          watched movie, or an anime / TV show that has ended
                          and that you finished (or marked Completed). An
                          airing show is rated episode by episode until then.
RatePopup                 small in-window card: cover-free, title, big stars,
                          "Later". Opened from the completion toast, the daily
                          reminder or the card badge.
unrated_recent(db)        finished in the last 30 days and not rated yet.
"""
from __future__ import annotations

import time
from typing import Dict, List, Optional

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor as _Raw, QPainter, QPen
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


def can_rate_title(db, row: Dict) -> bool:
    if not row or row.get("id", 0) <= 0:
        return False
    media = row.get("media_type") or "anime"
    ws = row.get("watch_status")
    if media == "movie":
        return ws == "completed"
    ended = (row.get("status") or "").upper() in ("FINISHED", "CANCELLED")
    if not ended:
        return False
    if ws == "completed":
        return True
    try:
        from core.status_rules import finished_watching
        return finished_watching(db, row)
    except Exception:
        return False


def unrated_recent(db, days: int = 30) -> List[Dict]:
    cutoff = time.time() - days * 86400
    out = []
    for r in db.get_all_anime(watch_status="completed"):
        if (r.get("completed_at") or 0) >= cutoff and not db.get_overall_rating(r["id"]):
            out.append(r)
    return out


class RatePopup(QWidget):
    """In-window: "How was <title>?" with big stars. Click outside / Later closes."""
    rated = pyqtSignal(int, object)

    def __init__(self, window, db, rows: List[Dict]):
        host = window.centralWidget() or window
        super().__init__(host)
        self.db, self.rows, self.i = db, list(rows), 0
        self.setGeometry(host.rect())
        self.card = QWidget(self)
        self.card.setFixedWidth(400)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        self.kicker = QLabel()
        self.kicker.setStyleSheet("color:#fbbf24;font-size:11px;font-weight:800;letter-spacing:1px;background:transparent;")
        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setStyleSheet("color:#f4f5fa;font-size:18px;font-weight:800;background:transparent;")
        from ui.quick_rate import QuickStars
        self.stars = QuickStars(None, size=30, show_label=True)
        self.stars.rated.connect(self._rated)
        row = QHBoxLayout()
        row.addStretch()
        self.later = QPushButton("Later")
        self.later.setObjectName("secondaryBtn")
        self.later.setCursor(Qt.CursorShape.PointingHandCursor)
        self.later.clicked.connect(self._next)
        row.addWidget(self.later)
        for w in (self.kicker, self.title, self.stars):
            lay.addWidget(w)
        lay.addLayout(row)
        self._show_current()
        self.show()
        self.raise_()

    def _show_current(self):
        r = self.rows[self.i]
        n = len(self.rows)
        self.kicker.setText("YOU FINISHED IT" + (f"  ·  {self.i + 1} of {n}" if n > 1 else ""))
        self.title.setText(f"How was {r.get('english_title') or r.get('romaji_title')}?")
        self.stars.set_value(None)
        self.card.adjustSize()
        self.card.move((self.width() - self.card.width()) // 2, (self.height() - self.card.height()) // 2)
        self.update()

    def _rated(self, v):
        from ui.quick_rate import LABELS
        r = self.rows[self.i]
        if v:
            self.db.set_rating(r["id"], 0, float(v), LABELS[v])
            self.rated.emit(r["id"], v)
        self._next()

    def _next(self):
        self.i += 1
        if self.i >= len(self.rows):
            self.hide()
            self.deleteLater()
            return
        self._show_current()

    def mousePressEvent(self, e):
        if not self.card.geometry().contains(e.position().toPoint()):
            self.hide()
            self.deleteLater()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), _Raw(4, 5, 9, 150))
        g = QRectF(self.card.geometry()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(_Raw(255, 255, 255, 30), 1))
        p.setBrush(_Raw("#151824"))
        p.drawRoundedRect(g, 16, 16)
        p.end()


def ask(window, db, rows: List[Dict]) -> Optional[RatePopup]:
    rows = [r for r in rows if r]
    if not rows:
        return None
    pop = RatePopup(window, db, rows)
    if hasattr(window, "_on_card_rated"):
        pop.rated.connect(lambda lid, _v: window._on_card_rated(lid))
    return pop
