"""
Raikō - Home: one place for everything you watch.

  Header          greeting + date, and a compact "Search everything" pill (Ctrl+K)
  Spotlight       your most pressing title, full backdrop: what's next, a line
                  of synopsis, one-click Watched, Open; stat chips
  Continue        the rest of what you're in the middle of (anime + TV)
  This week       a 7-day schedule (+ Later): small posters, what airs, when
  Ready to watch  Watchlist movies already out in HD
Search results (anime, shows, movies in your library, grouped) replace the
sections while you type; online fallbacks open the matching Discover.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from PyQt6.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from ui.theme import QColor  # noqa: E402,F811  (theme-aware colours)
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from workers.workers import PRIORITY_INTERACTIVE, ImageWorker, Worker, run_worker

LIB = {"anime": ("MIROKU", "#8b7bff"), "tv": ("KINEMA · TV", "#38bdf8"),
       "movie": ("KINEMA · MOVIE", "#fbbf24"), "event": ("RAIKŌ", "#f5c451")}


def _img_url(row: Dict, wide: bool) -> str:
    if wide:
        return row.get("banner_url") or row.get("cover_url") or ""
    return row.get("cover_url") or ""


class _Img:
    """Mixin: load one image into self._pix and repaint."""

    def _load_img(self, url: str):
        self._pix: Optional[QPixmap] = None
        if url:
            w = ImageWorker(url, url)
            w.signals.result.connect(self._on_img)
            run_worker(w)

    def _on_img(self, result):
        try:
            _k, _s, path = result
            if path:
                self._pix = QPixmap(str(path))
                self.update()
        except RuntimeError:
            pass

    def _draw_cover(self, p: QPainter, r: QRectF, y_bias: float = 0.5):
        if self._pix and not self._pix.isNull():
            key = (self._pix.cacheKey(), int(r.width()), int(r.height()))
            cached = getattr(self, "_scaled", None)
            if cached and cached[0] == key:
                sc = cached[1]
            else:
                sc = self._pix.scaled(int(r.width()), int(r.height()), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                      Qt.TransformationMode.SmoothTransformation)
                self._scaled = (key, sc)
            p.drawPixmap(int(r.x()), int(r.y()), sc, int((sc.width() - r.width()) / 2),
                         int((sc.height() - r.height()) * y_bias), int(r.width()), int(r.height()))
        else:
            p.fillRect(r, QColor("#161a2a"))


def _tag(p: QPainter, x: float, y: float, text: str, fg: str, bg: QColor) -> float:
    f = QFont(p.font())
    f.setPointSizeF(7)
    f.setBold(True)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.9)
    p.setFont(f)
    w = p.fontMetrics().horizontalAdvance(text) + 16
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(QRectF(x, y, w, 20), 6, 6)
    p.setPen(QColor(fg))
    p.drawText(QRectF(x, y, w, 20), Qt.AlignmentFlag.AlignCenter, text)
    return w


# ── spotlight ─────────────────────────────────────────────────────────────────

class _LogoLoader(QWidget):
    """A soft shimmering bar where the title's logo is about to appear."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(300, 64)
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)

    def start(self):
        from ui.decor import motion_level
        self.setVisible(True)
        if motion_level() != "off":
            self._timer.start(40)

    def stop(self):
        self._timer.stop()
        self.setVisible(False)

    def _step(self):
        self._t = (self._t + 0.04) % 1.6
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(0, 8, 260, 44)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 18))
        p.drawRoundedRect(r, 10, 10)
        x = r.left() + (self._t - 0.3) * r.width()
        g = QLinearGradient(x, 0, x + 90, 0)
        g.setColorAt(0, QColor(255, 255, 255, 0))
        g.setColorAt(0.5, QColor(255, 255, 255, 40))
        g.setColorAt(1, QColor(255, 255, 255, 0))
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.setClipPath(path)
        p.fillRect(r, g)
        p.end()


class _Spotlight(QWidget, _Img):
    """Rotating spotlight. Two kinds of slide, told apart at a glance:
      update  news about YOUR library: solid badge (NEW EPISODE, OUT IN HD,
              IN CINEMAS, NEW SEASON, NEW TRAILER, NEXT TO AIR)
      pick    something you don't have yet: outlined FOR YOU badge + reason
    Auto-advances every 9 s, pauses while hovered; dots and arrows to browse."""
    H = 340

    def __init__(self, parent=None):
        super().__init__(parent)
        self._logo_shown = False
        self.slides: List[Dict] = []
        self.idx = 0
        self._pix = None
        self._hover = False
        self.setFixedHeight(self.H)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(36, 28, 36, 28)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.badge = QLabel()
        self.badge.setObjectName("spotBadge")
        self.lib = QLabel()
        self.lib.setObjectName("spotLib")
        top.addWidget(self.badge)
        top.addWidget(self.lib)
        top.addStretch()
        lay.addLayout(top)
        self.reason = QLabel()
        self.reason.setObjectName("spotReason")
        rrow = QHBoxLayout()
        rrow.addWidget(self.reason)
        rrow.addStretch()
        lay.addLayout(rrow)
        lay.addStretch()
        self.title = QLabel()
        self.title.setObjectName("heroTitle")
        self.title.setWordWrap(True)
        # the plain title under a logo that isn't in English (or has no text tag)
        self.alt_title = QLabel()
        self.alt_title.setStyleSheet("color:rgba(255,255,255,0.78);font-size:13px;font-weight:700;"
                                     "background:transparent;")
        self.alt_title.setContentsMargins(2, 0, 0, 0)
        self.alt_title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.alt_title.setFixedHeight(30)                # its own line: never squeezed onto the logo
        self.alt_title.setVisible(False)
        self.logo_loader = _LogoLoader()          # while the title's logo is on its way
        self.logo_loader.setVisible(False)
        self.line = QLabel()
        self.line.setObjectName("heroNext")
        self.blurb = QLabel()
        self.blurb.setObjectName("heroBlurb")
        self.blurb.setWordWrap(True)
        self.blurb.setMaximumWidth(600)
        for w in (self.title, self.logo_loader, self.alt_title, self.line, self.blurb):
            lay.addWidget(w)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.btn1 = QPushButton()
        self.btn1.setObjectName("spotPrimary")
        self.btn2 = QPushButton()
        self.btn2.setObjectName("heroSecondary")
        self.btn3 = QPushButton()                 # ▶ Watch · <quick link>
        self.btn3.setObjectName("heroWatch")
        for b in (self.btn1, self.btn3, self.btn2):
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setMinimumHeight(40)
            row.addWidget(b)
        row.addStretch()
        self.prev = QPushButton("‹")
        self.next = QPushButton("›")
        for b in (self.prev, self.next):
            b.setObjectName("spotArrow")
            b.setFixedSize(36, 36)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            row.addWidget(b)
        self.prev.clicked.connect(lambda: self.show_slide(self.idx - 1))
        self.next.clicked.connect(lambda: self.show_slide(self.idx + 1))
        lay.addSpacing(6)
        lay.addLayout(row)
        self.btn1.clicked.connect(lambda: self._run(1))
        self.btn2.clicked.connect(lambda: self._run(2))
        self.btn3.clicked.connect(lambda: self._run(3))
        self._auto = QTimer(self)
        self._auto.timeout.connect(self._advance)
        self._auto.start(9000)
        self._clock = QTimer(self)
        self._clock.timeout.connect(self._tick)
        self._clock.start(30_000)
        self._hero_t0 = datetime.now().timestamp()
        self._hero_timer = QTimer(self)
        self._hero_timer.timeout.connect(self._hero_tick)

    # compat with the previous single-item hero
    @property
    def item(self) -> Optional[Dict]:
        return self.slides[self.idx].get("item") if self.slides else None

    on_shown = None                      # callback(key): a slide was actually shown

    def set_slides(self, slides: List[Dict], keep: bool = False, start_after: str = ""):
        cur = self.slides[self.idx].get("key") if (keep and self.slides) else None
        self.slides = slides
        idx = next((k for k, sl in enumerate(slides) if cur and sl.get("key") == cur), None)
        if idx is None and start_after:
            # back on Home: carry on after the slide you saw last, not from the top
            last = next((k for k, sl in enumerate(slides) if sl.get("key") == start_after), None)
            idx = (last + 1) % len(slides) if last is not None else 0
            if slides and slides[0].get("kind") == "event":
                idx = 0                  # an event on today still leads
        self.show_slide(idx or 0)

    def show_slide(self, idx: int):
        if not self.slides:
            return
        self.idx = idx % len(self.slides)
        sl = self.slides[self.idx]
        if self.on_shown and self.isVisible():
            self.on_shown(sl.get("key") or "")
        tag, color = LIB[sl["media"]]
        self._color = color
        pick = sl["kind"] == "pick"
        self.badge.setText(sl["badge"])
        self.badge.setStyleSheet(
            (f"color:{color};background:transparent;border:1.5px solid {color};" if pick else
             f"color:#0b0d12;background:{sl.get('badge_color') or color};border:none;")
            + "border-radius:8px;padding:3px 10px;font-size:10px;font-weight:900;letter-spacing:1.4px;")
        self.badge.ensurePolished()
        f = self.badge.font()
        f.setPixelSize(10)
        f.setBold(True)
        from PyQt6.QtGui import QFontMetrics
        # QSS letter-spacing isn't in the size hint: reserve it so the badge never clips
        self.badge.setMinimumWidth(QFontMetrics(f).horizontalAdvance(sl["badge"]) + int(len(sl["badge"]) * 1.6) + 30)
        self.lib.setText(tag)
        self.lib.setStyleSheet(f"color:{color};font-size:10px;font-weight:800;letter-spacing:1.4px;"
                               "background:rgba(8,9,14,0.6);border-radius:8px;padding:3px 9px;")
        self.reason.setText(sl.get("reason") or "")
        self.reason.setVisible(bool(sl.get("reason")))
        self._set_title(sl)
        self.line.setText(sl.get("line") or "")
        self.blurb.setText(sl.get("blurb") or "")
        for b, key in ((self.btn1, "primary"), (self.btn2, "secondary"), (self.btn3, "watch")):
            spec = sl.get(key)
            b.setVisible(bool(spec))
            if spec:
                b.setText(spec[0])
        self.btn1.setStyleSheet(f"QPushButton#spotPrimary{{background:{sl.get('accent') or color};color:#0b0d12;border:none;"
                                "border-radius:11px;padding:0 20px;font-size:13px;font-weight:800;}}")
        many = len(self.slides) > 1
        self.prev.setVisible(many)
        self.next.setVisible(many)
        self._load_img(sl.get("img") or "")
        self._tick()
        if sl.get("logo") and not self._logo_shown:   # not on disk yet: fetch, text as a fallback
            w = ImageWorker(sl["logo"], ("logo", self.idx))
            w.signals.result.connect(self._on_logo)
            run_worker(w)
            QTimer.singleShot(6000, lambda i=self.idx: self._logo_fallback(i))   # no logo after all: text
        self._portraits = []
        for i, url in enumerate(sl.get("portraits") or []):
            self._portraits.append(None)
            w = ImageWorker(url, ("portrait", self.idx, i))
            w.signals.result.connect(self._on_portrait)
            run_worker(w)
        from ui.decor import motion_level
        if sl["kind"] == "event" and motion_level() != "off":
            self._hero_timer.start(40)
        else:
            self._hero_timer.stop()
        self.update()

    def _set_title(self, sl: Dict):
        """The title's own logo when we have it on disk (shown at once - no
        plain-text-then-logo jump); otherwise the title stays quiet for a
        moment while the logo loads, then falls back to text."""
        self._logo_shown = False
        self.alt_title.setVisible(False)
        self.title.setMinimumHeight(0)
        self.title.setMaximumHeight(16777215)            # undo a logo's fixed height
        self.logo_loader.stop()
        self.title.setVisible(True)
        self.title.setToolTip("")
        url = sl.get("logo")
        if url:
            from core.image_cache import get_cached_path
            path = get_cached_path(url)
            if path and self._show_logo(str(path), sl):
                return
            self.title.setVisible(False)               # a loader holds the place, then the logo lands
            self.logo_loader.start()
            return
        self.title.setWordWrap(True)
        self.title.setMinimumHeight(0)
        self.title.setText(sl["title"])

    def _show_logo(self, path: str, sl: Dict) -> bool:
        pm = QPixmap(path)
        if pm.isNull():
            return False
        dpr = self.devicePixelRatioF()
        # the slide has a fixed height: with the title line under it, the logo
        # gives up a little height so nothing gets squeezed together
        max_h = 66 if sl.get("logo_caption") else (84 if sl.get("reason") else 96)
        sc = pm.scaled(int(460 * dpr), int(max_h * dpr), Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
        sc.setDevicePixelRatio(dpr)
        self.logo_loader.stop()
        self.title.setVisible(True)
        self.title.setWordWrap(False)                  # word-wrapped labels give pixmaps no height
        self.title.setFixedHeight(int(sc.height() / dpr) + 6)
        self.title.setPixmap(sc)
        self.title.setToolTip(sl["title"])
        if sl.get("logo_caption"):                     # logo not in English: say the real title
            self.alt_title.setText(sl["title"])
            self.alt_title.setVisible(True)
        self._logo_shown = True
        return True

    def _logo_fallback(self, idx: int):
        try:
            if idx == self.idx and not self._logo_shown and self.slides:
                sl = self.slides[self.idx]
                self.logo_loader.stop()
                self.title.setVisible(True)
                self.title.setWordWrap(True)
                self.title.setMinimumHeight(0)
                self.title.setText(sl["title"])
        except RuntimeError:
            pass

    def _on_logo(self, result):
        try:
            (_tag, idx), _s, path = result
            if idx != self.idx or self._logo_shown:
                return
            if not path or not self._show_logo(str(path), self.slides[self.idx]):
                self._logo_fallback(idx)
        except RuntimeError:
            pass

    def _on_portrait(self, result):
        try:
            (_tag, idx, i), _s, path = result
        except Exception:
            return
        try:
            if path and idx == self.idx and i < len(self._portraits):
                self._portraits[i] = QPixmap(str(path))
                self.update(self._hero_rect().toAlignedRect().adjusted(-20, -20, 20, 20))
        except RuntimeError:
            pass

    def _advance(self):
        """Auto-advance; an event slide stays up twice as long."""
        if self._hover or not self.slides:
            return
        if self.slides[self.idx]["kind"] == "event" and not getattr(self, "_dwelt", False):
            self._dwelt = True
            return
        self._dwelt = False
        self.show_slide(self.idx + 1)

    def _hero_rect(self) -> QRectF:
        h = self.height() * 0.86
        return QRectF(self.width() - h * 0.95 - 40, (self.height() - h) / 2, h * 0.95, h)

    def _hero_tick(self):
        if not self.isVisible() or self.window().isMinimized():
            return
        self.update(self._hero_rect().toAlignedRect().adjusted(-12, -12, 12, 12))

    def _run(self, which: int):
        sl = self.slides[self.idx] if self.slides else None
        spec = sl and sl.get({1: "primary", 2: "secondary", 3: "watch"}[which])
        if spec:
            spec[1]()

    def _tick(self):
        sl = self.slides[self.idx] if self.slides else None
        t = sl and sl.get("countdown_to")
        if not t:
            return
        secs = int(t - datetime.now().timestamp())
        if secs <= 0:
            self.line.setText(f"{sl['line_base']}   ·   out now")
            return
        d, rem = divmod(secs, 86400)
        h, rem = divmod(rem, 3600)
        m = rem // 60
        self.line.setText(f"{sl['line_base']}   ·   in " + (f"{d}d {h}h {m:02d}m" if d else f"{h}h {m:02d}m"))

    def enterEvent(self, e):
        self._hover = True

    def leaveEvent(self, e):
        self._hover = False

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        p.setClipPath(path)
        self._draw_cover(p, r, 0.3)
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, QColor(9, 10, 16, 250))
        g.setColorAt(0.42, QColor(9, 10, 16, 215))
        g.setColorAt(0.75, QColor(9, 10, 16, 70))
        g.setColorAt(1, QColor(9, 10, 16, 20))
        p.fillRect(r, g)
        v = QLinearGradient(0, self.height() * 0.55, 0, self.height())
        v.setColorAt(0, QColor(9, 10, 16, 0))
        v.setColorAt(1, QColor(9, 10, 16, 170))
        p.fillRect(r, v)
        p.setPen(QColor(255, 255, 255, 18))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        if not self.slides:
            p.end()
            return
        sl = self.slides[self.idx]
        if sl["kind"] == "event":
            from ui.decor import draw_hero
            t = datetime.now().timestamp() - self._hero_t0
            draw_hero(p, self._hero_rect(), t, sl.get("event") or "",
                      [pm for pm in getattr(self, "_portraits", [])] if sl.get("portraits") else None,
                      sl.get("ring") or "")
        prog = sl.get("progress")
        if prog is not None and sl["kind"] == "update":
            p.setPen(Qt.PenStyle.NoPen)
            p.fillRect(QRectF(0, self.height() - 4, self.width(), 4), QColor(255, 255, 255, 28))
            p.fillRect(QRectF(0, self.height() - 4, self.width() * max(0.02, min(1.0, prog)), 4),
                       QColor(self._color))
        # dots: solid = your library, ring = picked for you
        n = len(self.slides)
        if n > 1:
            x = self.width() - 36 - n * 14
            y = 34
            for k, s2 in enumerate(self.slides):
                c = QColor(LIB[s2["media"]][1])
                if k != self.idx:
                    c.setAlpha(110)
                if s2["kind"] == "pick":
                    p.setPen(QPen(c, 1.6))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                else:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(c)
                rad = 4.5 if k == self.idx else 3.5
                p.drawEllipse(QRectF(x + k * 14 - rad, y - rad, rad * 2, rad * 2))
        p.end()


class _Stat(QWidget):
    def __init__(self, value: str, label: str, color: str, parent=None):
        super().__init__(parent)
        self.setObjectName("homeStat")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        l = QVBoxLayout(self)
        l.setContentsMargins(16, 10, 16, 10)
        l.setSpacing(0)
        v = QLabel(value)
        v.setObjectName("homeStatValue")
        v.setStyleSheet(f"color:{color};")
        t = QLabel(label.upper())
        t.setObjectName("homeStatLabel")
        l.addWidget(v)
        l.addWidget(t)


# ── continue rail ─────────────────────────────────────────────────────────────

class _Rail(QScrollArea):
    def __init__(self, height: int, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFixedHeight(height)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        host = QWidget()
        host.setStyleSheet("background:transparent;")
        self.row = QHBoxLayout(host)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(16)
        self.row.addStretch()
        self.setWidget(host)

    def wheelEvent(self, e):
        bar = self.horizontalScrollBar()
        if bar.maximum() > 0:
            bar.setValue(bar.value() - e.angleDelta().y())
            e.accept()
        else:
            super().wheelEvent(e)

    def clear(self):
        while self.row.count() > 1:
            it = self.row.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def add(self, w: QWidget):
        self.row.insertWidget(self.row.count() - 1, w)


# ── this week ─────────────────────────────────────────────────────────────────

class _MiniItem(QWidget, _Img):
    open = pyqtSignal(int)
    picked = pyqtSignal(object)            # the item widget itself: the popover anchors to it
    PW, PH = 40, 58

    def __init__(self, item: Dict, parent=None):
        super().__init__(parent)
        self.item = item
        self._hover = False
        self.setFixedHeight(self.PH + 8)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip(f"{item['title']} — {item['label']}")
        self._load_img(_img_url(item["row"], wide=False))

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.picked.emit(self)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        tag, color = LIB[self.item["media"]]
        if self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 12))
            p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 8, 8)
        if self.width() >= 150:
            pr = QRectF(4, 4, self.PW, self.PH)
            path = QPainterPath()
            path.addRoundedRect(pr, 6, 6)
            p.save()
            p.setClipPath(path)
            self._draw_cover(p, pr)
            p.restore()
            x = self.PW + 12
        else:
            # narrow column (small screens): a colour bar instead of the poster
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(3, 8, 3, self.PH - 8), 1.5, 1.5)
            x = 12
        w = self.width() - x - 4
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#e8eaf2"))
        title = p.fontMetrics().elidedText(self.item["title"], Qt.TextElideMode.ElideRight, int(w))
        p.drawText(QRectF(x, 6, w, 16), Qt.AlignmentFlag.AlignLeft, title)
        f.setPointSizeF(8)
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(QRectF(x, 24, w, 16), Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(self.item["label"], Qt.TextElideMode.ElideRight, int(w)))
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor("#7f87a3"))
        when = datetime.fromtimestamp(self.item["when"])
        sub = when.strftime("%H:%M") if self.item.get("exact") else (
            "Movie" if self.item["media"] == "movie" else "TV")
        if self.item.get("later"):
            sub = when.strftime("%a %b ") + str(when.day)
        p.drawText(QRectF(x, 42, w, 16), Qt.AlignmentFlag.AlignLeft, sub)
        p.end()


class _DayColumn(QWidget):
    def __init__(self, title: str, sub: str, today: bool, parent=None):
        super().__init__(parent)
        self.setObjectName("homeDayColToday" if today else "homeDayCol")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(96)       # shrinks on small screens; text elides
        l = QVBoxLayout(self)
        l.setContentsMargins(10, 12, 10, 12)
        l.setSpacing(4)
        h = QLabel(title)
        h.setObjectName("homeDayTitle")
        s = QLabel(sub)
        s.setObjectName("homeDaySub")
        l.addWidget(h)
        l.addWidget(s)
        l.addSpacing(6)
        self.items = l

    def add(self, w: QWidget):
        self.items.addWidget(w)

    def finish(self, empty: bool):
        if empty:
            e = QLabel("Nothing")
            e.setObjectName("homeDayEmpty")
            self.items.addWidget(e)
        self.items.addStretch()


class _PosterCard(QWidget, _Img):
    open = pyqtSignal(int)
    W, H = 132, 198

    def __init__(self, item: Dict, parent=None):
        super().__init__(parent)
        self.item = item
        self._hover = False
        self.setFixedSize(self.W, self.H + 42)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._load_img(_img_url(item["row"], wide=False))

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.open.emit(self.item["id"])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(0, 0, self.W, self.H)
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.save()
        p.setClipPath(path)
        self._draw_cover(p, r)
        p.restore()
        p.setPen(QColor("#fbbf24") if self._hover else QColor(255, 255, 255, 30))
        p.drawPath(path)
        _tag(p, 8, 8, "IN HD", "#062016", QColor("#34d399"))
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#e8eaf2"))
        p.drawText(QRectF(0, self.H + 5, self.W, 18), Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(self.item["title"], Qt.TextElideMode.ElideRight, self.W))
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor("#7f87a3"))
        p.drawText(QRectF(0, self.H + 23, self.W, 16), Qt.AlignmentFlag.AlignLeft, self.item.get("label") or "")
        p.end()


class _SuggestRow(QWidget, _Img):
    """A title you don't have yet: opens its Discover preview to add it."""
    open = pyqtSignal(dict)

    def __init__(self, hit: Dict, parent=None):
        super().__init__(parent)
        self.hit = hit
        self._hover = False
        self.setFixedHeight(64)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._load_img(hit.get("poster_url") or "")

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.open.emit(self.hit)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        tag, color = LIB[self.hit["media_type"]]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 14 if self._hover else 6))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 10, 10)
        pr = QRectF(10, 6, 36, 52)
        path = QPainterPath()
        path.addRoundedRect(pr, 5, 5)
        p.save()
        p.setClipPath(path)
        self._draw_cover(p, pr)
        p.restore()
        f = QFont(self.font())
        f.setPointSizeF(10)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#eef0f7"))
        p.drawText(QRectF(58, 12, self.width() - 260, 20), Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(self.hit.get("title") or "", Qt.TextElideMode.ElideRight,
                                              self.width() - 260))
        f.setPointSizeF(8)
        p.setFont(f)
        p.setPen(QColor(color))
        year = self.hit.get("year")
        p.drawText(QRectF(58, 34, 320, 16), Qt.AlignmentFlag.AlignLeft, tag + (f"  ·  {year}" if year else ""))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(QRectF(self.width() - 190, 0, 176, self.height()),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "Preview & add  →")
        p.end()


class _SearchRow(QWidget, _Img):
    open = pyqtSignal(int)

    def __init__(self, row: Dict, parent=None):
        super().__init__(parent)
        self.row = row
        self.lib_id = row["id"]
        self._hover = False
        self.setFixedHeight(64)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._load_img(row.get("cover_url") or "")

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.open.emit(self.lib_id)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        media = self.row.get("media_type") or "anime"
        tag, color = LIB[media]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 14 if self._hover else 6))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 10, 10)
        pr = QRectF(10, 6, 36, 52)
        path = QPainterPath()
        path.addRoundedRect(pr, 5, 5)
        p.save()
        p.setClipPath(path)
        self._draw_cover(p, pr)
        p.restore()
        f = QFont(self.font())
        f.setPointSizeF(10)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#eef0f7"))
        name = self.row.get("english_title") or self.row.get("romaji_title") or ""
        p.drawText(QRectF(58, 12, self.width() - 240, 20), Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, self.width() - 240))
        f.setPointSizeF(8)
        p.setFont(f)
        p.setPen(QColor(color))
        year = self.row.get("season_year")
        p.drawText(QRectF(58, 34, 300, 16), Qt.AlignmentFlag.AlignLeft,
                   tag + (f"  ·  {year}" if year else ""))
        ws = {"watching": "Watching", "planned": "Plan to Watch" if media == "anime" else "Watchlist",
              "completed": "Completed" if media != "movie" else "Watched",
              "dropped": "Dropped"}.get(self.row.get("watch_status"), "")
        f.setBold(False)
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(QColor("#9da5c0"))
        p.drawText(QRectF(self.width() - 170, 0, 156, self.height()),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, ws)
        p.end()


# ── page ──────────────────────────────────────────────────────────────────────

class _PantheonStrip(QWidget):
    """Your four Pantheon picks, small, beside the stats. Click: the Hall."""
    open_hall = pyqtSignal()
    PW, PH = 40, 60

    def __init__(self, entries: List[Dict], parent=None):
        super().__init__(parent)
        self.entries = entries
        self.pix: Dict[str, QPixmap] = {}
        self._hover = False
        self.setFixedSize(16 + 4 * (self.PW + 8) + 88, self.PH + 16)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip("Your Pantheon — open the Hall of Fame")
        for e in entries:
            u = (e or {}).get("row", {}).get("cover_url") if e else None
            if u:
                w = ImageWorker(u, u)
                w.signals.result.connect(self._on_img)
                run_worker(w)

    def _on_img(self, res):
        try:
            k, _s, path = res
            if path:
                self.pix[k] = QPixmap(str(path))
                self.update()
        except RuntimeError:
            pass

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.open_hall.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QColor("#f5c451") if self._hover else QColor("#23273a"))
        p.setBrush(QColor("#12141d"))
        p.drawRoundedRect(box, 12, 12)
        f = QFont(self.font())
        f.setBold(True)
        f.setPixelSize(9)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        p.setFont(f)
        p.setPen(QColor("#f5c451"))
        p.drawText(QRectF(14, 12, 80, 14), Qt.AlignmentFlag.AlignLeft, "★ YOUR")
        p.drawText(QRectF(14, 26, 80, 14), Qt.AlignmentFlag.AlignLeft, "PANTHEON")
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0)
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(QColor("#7f87a3"))
        p.drawText(QRectF(14, 44, 80, 16), Qt.AlignmentFlag.AlignLeft, "Hall of Fame →")
        x = 96
        for e in self.entries:
            r = QRectF(x, 8, self.PW, self.PH)
            path = QPainterPath()
            path.addRoundedRect(r, 6, 6)
            u = (e or {}).get("row", {}).get("cover_url") if e else None
            pm = self.pix.get(u) if u else None
            p.setBrush(Qt.BrushStyle.NoBrush)
            if pm and not pm.isNull():
                p.save()
                p.setClipPath(path)
                sc = pm.scaled(self.PW, self.PH, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                               Qt.TransformationMode.SmoothTransformation)
                p.drawPixmap(int(r.x()), int(r.y()), sc, (sc.width() - self.PW) // 2, 0, self.PW, self.PH)
                p.restore()
                p.setPen(QColor(245, 196, 81, 150))
                p.drawPath(path)
            else:
                p.setPen(QPen(QColor("#2e3348"), 1, Qt.PenStyle.DashLine))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
            x += self.PW + 8
        p.end()


class HomePage(QWidget):
    open_title = pyqtSignal(int)
    changed = pyqtSignal(int)
    search_online = pyqtSignal(str, str)
    open_pick = pyqtSignal(dict)           # a recommendation -> its Discover preview
    play_trailer = pyqtSignal(str, str, str)
    open_hall = pyqtSignal()
    _PICKS: Dict = {"at": 0, "hits": []}   # shared cache: picks are slow (network)

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setObjectName("contentArea")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        from ui.layout_helpers import FitWidthScroll
        self.scroll = FitWidthScroll()
        body = QWidget()
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(36, 26, 36, 36)
        self.lay.setSpacing(0)
        self.scroll.setWidget(body)
        outer.addWidget(self.scroll)

        head = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        self.hello = QLabel()
        self.hello.setObjectName("homeHello")
        from ui import decor as _decor
        _decor.register("home_greeting", self.hello)
        self.date = QLabel()
        self.date.setObjectName("homeDate")
        col.addWidget(self.hello)
        col.addWidget(self.date)
        head.addLayout(col)
        head.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName("homeSearch")
        self.search.setPlaceholderText("🔎  Search everything     Ctrl+K")
        self.search.setFixedSize(340, 40)
        self.search.setClearButtonEnabled(True)
        head.addWidget(self.search, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.lay.addLayout(head)
        self.lay.addSpacing(20)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._run_search)
        self.search.textChanged.connect(lambda _t: self._timer.start(200))
        self.search.returnPressed.connect(self._open_first)

        self.results = QWidget()
        self.res_lay = QVBoxLayout(self.results)
        self.res_lay.setContentsMargins(0, 0, 0, 0)
        self.res_lay.setSpacing(6)
        self.results.setVisible(False)
        from ui.event_banner import EventBanner
        self.event_banner = EventBanner()
        self.lay.addWidget(self.event_banner)
        self.lay.addWidget(self.results)

        self.sections = QWidget()
        sl = QVBoxLayout(self.sections)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        self.hero = _Spotlight()
        sl.addWidget(self.hero)
        self.stats = QHBoxLayout()
        self.stats.setSpacing(12)
        sl.addSpacing(14)
        sl.addLayout(self.stats)
        self.hero_empty = QLabel("Nothing in progress. Find something new in Discover, or press Ctrl+N to add it.")
        self.hero_empty.setObjectName("homeEmpty")
        self.hero_empty.setWordWrap(True)
        sl.addWidget(self.hero_empty)

        self.wk_head = self._head("This week", sl)
        self.week = QHBoxLayout()
        self.week.setSpacing(10)
        sl.addLayout(self.week)

        self.rd_head = self._head("Ready to watch  ·  out in HD", sl)
        self.rd_rail = _Rail(_PosterCard.H + 50)
        sl.addWidget(self.rd_rail)

        sl.addStretch()
        self.lay.addWidget(self.sections)
        self.lay.addStretch()
        self._last_results: List[Dict] = []
        # left open for hours: pick up the next rotation without leaving Home
        self._rot_timer = QTimer(self)
        self._rot_timer.timeout.connect(
            lambda: getattr(self, "_picks", None) and self._render_spotlight(keep=True))
        self._rot_timer.start(20 * 60 * 1000)

    @staticmethod
    def _head(text: str, lay: QVBoxLayout) -> QLabel:
        lay.addSpacing(30)
        l = QLabel(text)
        l.setObjectName("homeSection")
        lay.addWidget(l)
        lay.addSpacing(12)
        return l

    @staticmethod
    def _muted(text: str) -> QLabel:
        l = QLabel(text)
        l.setObjectName("homeEmpty")
        l.setWordWrap(True)
        return l

    @staticmethod
    def _clear(layout):
        while layout.count():
            it = layout.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                HomePage._clear(it.layout())

    # ── load ──────────────────────────────────────────────────────────────────

    def load(self):
        h = datetime.now().hour
        self.hello.setText("Good morning" if 5 <= h < 12 else "Good afternoon" if h < 18 else "Good evening")
        from ui.theme import ThemeManager
        tm = ThemeManager.get()
        if getattr(tm, "event", None) is not None and tm.event_level != "off":
            self.hello.setText(tm.event["greeting"])
        self.event_banner.refresh()
        from core.events import today
        d = today()                                   # follows --date previews too
        self.date.setText(d.strftime("%A, %B ") + str(d.day))

        def work():
            from core import up_next as un
            return (un.continue_watching(self.db), un.coming_up(self.db), un.ready_to_watch(self.db),
                    un.library_updates(self.db))

        w = Worker(work)
        w.signals.result.connect(self._render)
        run_worker(w, PRIORITY_INTERACTIVE)
        self._load_picks()
        self._load_event_picks()

    def _load_event_picks(self):
        from ui.theme import ThemeManager
        tm = ThemeManager.get()
        ev = getattr(tm, "event", None)
        if ev is None or tm.event_level == "off":
            self._event_picks = []
            self._event = None
            return
        self._event = ev
        self._events = [e for e in (getattr(tm, "events", None) or [ev])]
        cal = [e for e in self._events if not e.get("dynamic")]
        self._event_picks = []
        if not cal:                           # the show itself is the event: no list of picks
            return
        ev_id = cal[0]["id"]

        def work():
            from core.event_picks import picks
            return picks(ev_id, self.db, limit=5)

        def done(hits):
            from PyQt6 import sip
            if sip.isdeleted(self):
                return
            self._event_picks = hits or []
            if getattr(self, "_updates", None) is not None:
                self._render_spotlight(keep=True)

        w = Worker(work)
        w.signals.result.connect(done)
        w.signals.error.connect(lambda _e: done([]))
        run_worker(w)

    def _load_picks(self, force: bool = False):
        import time as _t
        cache = HomePage._PICKS
        if cache["hits"] and not force and _t.time() - cache["at"] < 15 * 60:
            self._picks = cache["hits"]
            return

        def work():
            from core import up_next as un
            return un.picks(self.db)

        def done(hits):
            from PyQt6 import sip
            cache.update(at=_t.time(), hits=hits or [])
            if sip.isdeleted(self):
                return
            self._picks = cache["hits"]
            self._render_picks()

        w = Worker(work)
        w.signals.result.connect(done)
        run_worker(w)

    def _render(self, data):
        from PyQt6 import sip
        if sip.isdeleted(self):
            return
        cw, up, ready, updates = data
        self._data = data
        # spotlight: never empty - a new episode, else what airs next from what
        # you watch, else something from your Plan to Watch / Watchlist
        self._updates = updates
        self._up = up
        self._render_spotlight()
        self._clear(self.stats)
        now = datetime.now().timestamp()
        new = sum(1 for c in cw if c["new"])
        week = [u for u in up if u["when"] <= now + 7 * 86400]
        watching = sum(len(self.db.get_all_anime(watch_status="watching", media_type=m)) for m in ("anime", "tv"))
        for v, label, color in ((watching, "watching", "#f0f1f6"), (new, "new episodes", "#f87171"),
                                (len(week), "airing this week", "#8b7bff"),
                                (len(ready), "movies in HD", "#fbbf24")):
            self.stats.addWidget(_Stat(str(v), label, color))
        self.stats.addStretch()
        self._pantheon_strip = None
        self.refresh_pantheon()

        # this week: 7 day columns + Later
        self._clear(self.week)
        today = datetime.now().date()
        cols = []
        for i in range(7):
            d = today + timedelta(days=i)
            title = "Today" if i == 0 else "Tomorrow" if i == 1 else d.strftime("%A")
            cols.append((d, _DayColumn(title, d.strftime("%b ") + str(d.day), i == 0)))
        later = _DayColumn("Later", "next 2 weeks", False)
        placed = {id(c): 0 for _d, c in cols}
        placed[id(later)] = 0
        for item in up:
            d = datetime.fromtimestamp(item["when"]).date()
            col = next((c for dd, c in cols if dd == d), None)
            if col is None:
                if d < today:
                    col = cols[0][1]
                else:
                    col = later
                    item = {**item, "later": True}
            if placed[id(col)] >= 5:
                continue
            mi = _MiniItem(item)
            mi.picked.connect(self._show_popover)
            col.add(mi)
            placed[id(col)] += 1
        for _d, c in cols + [(None, later)]:
            c.finish(placed[id(c)] == 0)
            self.week.addWidget(c, 1)
        self.wk_head.setVisible(True)

        # ready to watch
        self.rd_rail.clear()
        for item in ready:
            c = _PosterCard(item)
            c.open.connect(self.open_title.emit)
            self.rd_rail.add(c)
        self.rd_head.setVisible(bool(ready))
        self.rd_rail.setVisible(bool(ready))

    # ── spotlight slides ──────────────────────────────────────────────────────

    def _render_spotlight(self, keep: bool = False):
        updates = getattr(self, "_updates", [])
        slides = [self._update_slide(u) for u in updates]
        if not any(u["update"] == "episode" for u in updates):
            # caught up: what airs next from what you watch (or something to start)
            nxt = self._fallback_hero(getattr(self, "_up", []))
            if nxt and not (nxt["mode"] == "planned" and slides):
                s2 = self._airing_slide(nxt) if nxt["mode"] == "airing" else self._planned_slide(nxt)
                slides.insert(0, s2)
        slides += [self._pick_slide(h) for h in self._rotated_picks()]
        ev = getattr(self, "_event", None)
        if ev is not None:
            evs = getattr(self, "_events", None) or [ev]
            # the one-day show leads; the holiday follows with its picks
            evs = sorted(evs, key=lambda e: 0 if e.get("dynamic") else 1)
            lead: List[Dict] = []
            for e in evs:
                lead += self._event_slides(e, [] if e.get("dynamic") else getattr(self, "_event_picks", []))
            slides = lead + slides
            shown = {s.get("key") for s in getattr(self.hero, "slides", [])}
            if any(f"ev-{e['id']}" not in shown for e in evs):
                keep = False                       # an event just arrived: lead with it
        self.hero.setVisible(bool(slides))
        self.hero_empty.setVisible(not slides)
        if slides:
            self.hero.set_slides(slides, keep=keep)

    # ── spotlight freshness: nothing camps at the front ─────────────────────

    _SEEN_KEY = "spotlight_seen"

    def _seen(self) -> Dict:
        import json
        from core.app_settings import app_settings
        try:
            return json.loads(str(app_settings().value(self._SEEN_KEY, "") or "{}"))
        except ValueError:
            return {}

    def _note_shown(self, key: str):
        """Count a view (once a minute at most) and remember the last slide shown."""
        if not key:
            return
        import json
        import time as _t
        from core.app_settings import app_settings
        seen = self._seen()
        now = _t.time()
        n, first, last = seen.get(key, [0, now, 0])
        if now - first > 3 * 86400:
            n, first = 0, now                      # a fresh 3-day window
        if now - last > 60:
            n += 1
        seen[key] = [n, first, now]
        seen = {k: v for k, v in seen.items() if now - v[2] < 7 * 86400}
        st = app_settings()
        st.setValue(self._SEEN_KEY, json.dumps(seen))
        st.setValue("spotlight_last", key)

    def _last_shown(self) -> str:
        from core.app_settings import app_settings
        return str(app_settings().value("spotlight_last", "") or "")

    def _rest_stale(self, slides: List[Dict]) -> List[Dict]:
        """Seen 6+ times in 3 days without you acting on it: step behind the
        fresh slides for a day (still there, just not up front). Events and
        episodes out less than a day keep their place."""
        import time as _t
        seen, now = self._seen(), _t.time()

        def stale(sl):
            if sl.get("kind") == "event" or sl.get("fresh"):
                return False
            n, first, _last = seen.get(sl.get("key") or "", [0, now, 0])
            return n >= 6 and now - first < 3 * 86400
        return [s for s in slides if not stale(s)] + [s for s in slides if stale(s)]

    # A new mix every few hours and every app start; recently shown picks rest.
    _ROTATE_EVERY = 4 * 3600
    _SESSION_SEED = None

    def _rotated_picks(self) -> List[Dict]:
        import random
        import time as _t
        pool = getattr(self, "_picks", []) or []
        if not pool:
            return []
        if HomePage._SESSION_SEED is None:
            HomePage._SESSION_SEED = random.randrange(1 << 30)      # new mix on each start
        seed = HomePage._SESSION_SEED + int(_t.time() // self._ROTATE_EVERY)
        cached = getattr(self, "_rot", None)
        ids = tuple(sorted(f"{h.get('media_type')}:{h.get('provider_id')}" for h in pool))
        if cached and cached[0] == seed and cached[1] == ids:
            return cached[2]
        from core import up_next as un
        from core.app_settings import app_settings
        st = app_settings()
        import json
        try:
            recent = json.loads(st.value("spotlight_recent_picks", "{}") or "{}")
        except (TypeError, ValueError):
            recent = {}
        now = _t.time()
        recent = {k: v for k, v in recent.items() if now - float(v) < 24 * 3600}
        chosen = un.rotate_picks(pool, recent, seed)
        for h in chosen:
            recent[f"{h.get('media_type')}:{h.get('provider_id')}"] = now
        st.setValue("spotlight_recent_picks", json.dumps(recent))
        self._rot = (seed, ids, chosen)
        return chosen

    def _render_picks(self):
        self._render_spotlight(keep=True)

    @staticmethod
    def _blurb(text: str) -> str:
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text or "")).strip()
        return t if len(t) < 190 else t[:185].rsplit(" ", 1)[0] + "…"

    _logo_wait: set = set()
    _art_wait: set = set()

    def _with_identity(self, sl: Dict, row: Optional[Dict]) -> Dict:
        """The title's own look: its official logo instead of plain text, and its
        signature colour on the buttons (looked up once, cached for a month)."""
        if not row:
            return sl
        from core import title_art
        acc = title_art.accent(row)
        if acc:
            sl["accent"] = acc
        logo = title_art.cached_logo(row)
        if logo:
            sl.setdefault("logo", logo)
            if title_art.logo_lang(row) != "en":
                sl["logo_caption"] = True
        elif logo is None:
            key = title_art._key(row)
            if key not in HomePage._logo_wait:
                HomePage._logo_wait.add(key)
                w = Worker(title_art.fetch_logo, dict(row))

                def done(url, key=key):
                    HomePage._logo_wait.discard(key)
                    from PyQt6 import sip
                    if url and not sip.isdeleted(self) and getattr(self, "_updates", None) is not None:
                        self._render_spotlight(keep=True)
                w.signals.result.connect(done)
                run_worker(w)
        return sl

    def _with_watch(self, sl: Dict, row: Optional[Dict]) -> Dict:
        """Add "▶ Watch Ep 7 · Telegram" when the title has quick links and
        something to watch."""
        if row and row.get("id", 0) > 0:
            from ui.watch_now import hero_action
            act = hero_action(self.db, row)
            if act:
                sl["watch"] = act
        return self._with_identity(sl, row)

    def _update_slide(self, u: Dict) -> Dict:
        row, kind = u["row"], u["update"]
        sl = {"kind": "update", "key": f"u{u['id']}{kind}", "badge": u["badge"], "media": u["media"],
              "title": u["title"], "img": _img_url(row, wide=True), "blurb": self._blurb(row.get("description")),
              "progress": u.get("progress"), "item": u if kind == "episode" else None,
              "badge_color": {"episode": "#f87171", "hd": "#34d399", "cinema": "#fbbf24",
                              "season": "#f472b6", "trailer": "#38bdf8"}.get(kind)}
        if kind == "episode":
            short = u["label"].split(" · ")[0]
            sl.update(line=f"{u['label']}   ·   {u['sub']}",
                      primary=(f"✓  Watched {short}", lambda u=u: self._mark(u)),
                      secondary=("Open details", lambda i=u["id"]: self.open_title.emit(i)))
        elif kind == "trailer" and (u.get("payload") or {}).get("trailer_id"):
            pl = u["payload"]
            sl.update(line=u["sub"],
                      primary=("▶  Play trailer", lambda pl=pl, t=u["title"]: self.play_trailer.emit(
                          pl["trailer_id"], pl.get("trailer_site") or "youtube", t)),
                      secondary=("Open details", lambda i=u["id"]: self.open_title.emit(i)))
        else:
            sl.update(line=f"{u['label']}   ·   {u['sub']}" if u.get("sub") else u["label"],
                      primary=("Open details", lambda i=u["id"]: self.open_title.emit(i)))
        return self._with_watch(sl, row)

    def _airing_slide(self, it: Dict) -> Dict:
        return self._with_watch({
            "kind": "update", "key": f"a{it['id']}", "badge": "NEXT TO AIR", "media": it["media"],
            "title": it["title"], "img": _img_url(it["row"], wide=True),
            "blurb": self._blurb(it["row"].get("description")), "progress": it.get("progress"),
            "line": it["label"], "line_base": it["label"], "countdown_to": it.get("when"),
            "badge_color": "#c7cbe0", "item": it,
            "primary": ("See the episodes", lambda i=it["id"]: self.open_title.emit(i))}, it["row"])

    def _planned_slide(self, it: Dict) -> Dict:
        return self._with_watch({
            "kind": "update", "key": f"p{it['id']}", "badge": "READY WHEN YOU ARE", "media": it["media"],
            "title": it["title"], "img": _img_url(it["row"], wide=True),
            "blurb": self._blurb(it["row"].get("description")), "progress": None,
            "line": f"{it['label']}   ·   {it['sub']}" if it.get("sub") else it["label"],
            "badge_color": "#c7cbe0", "item": it,
            "primary": ("Start watching", lambda i=it["id"]: self.open_title.emit(i))}, it["row"])

    def _show_slide(self, ev: Dict) -> Dict:
        """Premiere / farewell: the show leads the spotlight, its characters around it."""
        from core.events import readable_accent
        when = datetime.fromtimestamp(ev["airing_at"])
        at = when.strftime("%H:%M")
        bits = ([f"Episode 1 · today at {at}"] if ev["kind"] == "premiere" else
                [f"Final episode ({ev.get('episode')}) · today at {at}"])
        if ev.get("score"):
            bits.append(f"★ {ev['score'] / 10:.1f}")
        if ev.get("characters"):
            bits.append(", ".join(ev["characters"][:3]))
        s = {"kind": "event", "key": f"ev-{ev['id']}", "event": ev["kind"], "media": "event",
             "badge": "PREMIERE DAY" if ev["kind"] == "premiere" else "FAREWELL",
             "badge_color": readable_accent(ev.get("color") or "#8b7bff"),
             "ring": readable_accent(ev.get("color") or "#8b7bff"),
             "title": ev["name"], "img": (ev.get("backdrops") or [""])[0] or ev.get("banner") or ev.get("cover") or "",
             "reason": "", "logo": ev.get("logo") or "",
             "progress": None, "line": "   ·   ".join(bits), "blurb": ev.get("tagline") or "",
             "portraits": ev.get("portraits") or [], "countdown_to": ev["airing_at"] if ev["kind"] == "premiere" else None,
             "line_base": bits[0]}
        if ev.get("lib_id"):
            s["primary"] = ("Open details", lambda i=ev["lib_id"]: self.open_title.emit(i))
        else:
            hit = {"media_type": "anime", "provider_id": ev["anilist_id"], "title": ev["name"],
                   "poster_url": ev.get("cover") or "", "raw": {}}
            s["primary"] = ("Preview && add", lambda h=hit: self.open_pick.emit(h))
        tr = ev.get("trailer") or {}
        if ev["kind"] == "premiere" and tr.get("id"):
            s["secondary"] = ("▶  Trailer", lambda: self.play_trailer.emit(tr["id"], tr.get("site") or "youtube",
                                                                         ev["name"]))
        elif ev["kind"] == "farewell":
            s["secondary"] = ("🏆  Rank its songs", lambda: self._rank_songs(ev["name"]))
        return s

    def _rank_songs(self, title: str):
        from ui.music_rank import SongFinder, rank_flow
        f = SongFinder(self.db, "op", self.window(), query=title)
        if f.exec() and f.chosen:
            rank_flow(self.db, self.window(), f.lst, f.chosen)

    def _event_slides(self, ev: Dict, picks: List[Dict]) -> List[Dict]:
        """The event leads the spotlight: a centrepiece slide, then its picks."""
        if ev.get("dynamic"):
            return [self._show_slide(ev)]
        from core import tmdb
        first = picks[0] if picks else None
        img = ""
        if first:
            raw = first.get("raw") or {}
            img = (raw.get("bannerImage") or first.get("poster_url")) if first["media_type"] == "anime" else \
                (tmdb.image_url(raw.get("backdrop_path"), "w1280") or first.get("poster_url"))
        what = "anime" if ev.get("category") == "anime" else "picks"
        head = {"kind": "event", "key": f"ev-{ev['id']}",
                "event": ev.get("centrepiece") or (ev["id"].split("_")[0] if ev["id"].startswith("season") else ev["id"]),
                "badge": ev["greeting"].upper(), "media": "event",
                "title": ev["greeting"] if not picks else
                (f"{len(picks)} {what} for {ev['name']}" if what == "picks" else "The season's most anticipated"),
                "img": img, "reason": "", "progress": None,
                "line": "   ·   ".join(p.get("title") or "" for p in picks[:3]),
                "blurb": ev.get("tagline") or ""}
        if ev.get("art"):                               # official art (One Piece Day, Star Wars Day...)
            from core import event_art
            art = event_art.cached(ev)
            if art:
                if art.get("img"):
                    head["img"] = art["img"]
                if art.get("logo"):
                    head["logo"] = art["logo"]
                    head["title"] = ev["greeting"]
            elif ev["id"] not in HomePage._art_wait:
                HomePage._art_wait.add(ev["id"])
                w = Worker(event_art.resolve, ev)
                w.signals.result.connect(lambda _r: getattr(self, "_updates", None) is not None
                                         and self._render_spotlight(keep=True))
                run_worker(w)
        if first:
            head["primary"] = self._pick_action(first)
            if len(picks) > 1:
                head["secondary"] = ("Next pick  ›", lambda: self.hero.show_slide(self.hero.idx + 1))
        out = [head]
        for h in picks:
            s = self._pick_slide(h)
            s["badge"] = f"{ev['name'].upper()} PICK"
            s["key"] = f"ev{ev['id']}{h['media_type']}{h['provider_id']}"
            s["primary"] = self._pick_action(h)
            out.append(s)
        return out

    def _pick_action(self, h: Dict):
        if h.get("_lib_id"):
            return ("Open details", lambda i=h["_lib_id"]: self.open_title.emit(i))
        return ("Preview && add", lambda h=h: self.open_pick.emit(h))

    def _pick_slide(self, h: Dict) -> Dict:
        from core import tmdb
        raw = h.get("raw") or {}
        if h["media_type"] == "anime":
            img = raw.get("bannerImage") or h.get("poster_url")
        else:
            img = tmdb.image_url(raw.get("backdrop_path"), "w1280") or h.get("poster_url")
        kind = {"anime": "Anime", "tv": "TV show", "movie": "Movie"}[h["media_type"]]
        bits = [kind] + ([str(h["year"])] if h.get("year") else []) + \
            ([f"★ {h['score'] / 10:.1f}"] if h.get("score") else [])
        return self._with_identity({
                "kind": "pick", "key": f"k{h['media_type']}{h['provider_id']}", "badge": "FOR YOU",
                "media": h["media_type"], "title": h.get("title") or "", "img": img,
                "reason": h.get("reason") or "", "line": "   ·   ".join(bits),
                "blurb": self._blurb(h.get("overview")), "progress": None,
                "primary": ("Preview && add", lambda h=h: self.open_pick.emit(h))},
                {"media_type": h["media_type"], "title": h.get("title") or "",
                 "romaji_title": h.get("title") or "", "english_title": h.get("title") or "",
                 "tmdb_id": h.get("provider_id") if h["media_type"] in ("tv", "movie") else None,
                 "cover_color": ((raw.get("coverImage") or {}).get("color") or "") if h["media_type"] == "anime" else "",
                 "format": raw.get("format") or ""})

    def _fallback_hero(self, up: List[Dict]) -> Optional[Dict]:
        mine = [u for u in up if u["media"] in ("anime", "tv")
                and (u["row"].get("watch_status") == "watching")]
        pick = mine[0] if mine else (up[0] if up else None)
        if pick:
            when = datetime.fromtimestamp(pick["when"])
            day = ("today" if when.date() == datetime.now().date() else
                   "tomorrow" if when.date() == (datetime.now() + timedelta(days=1)).date()
                   else when.strftime("%A"))
            at = f" at {when.strftime('%H:%M')}" if pick.get("exact") else ""
            return {**pick, "mode": "airing", "label": f"{pick['label']} · {day}{at}", "sub": "",
                    "progress": self._progress(pick["row"])}
        for media in ("anime", "tv", "movie"):
            rows = self.db.get_all_anime(watch_status="planned", media_type=media, sort_by="top_rated")
            rows = [r for r in rows if (r.get("status") or "") != "NOT_YET_RELEASED"]
            if rows:
                r = rows[0]
                return {"id": r["id"], "media": media, "row": r, "mode": "planned",
                        "title": r.get("english_title") or r.get("romaji_title") or "",
                        "label": "On your " + ("Plan to Watch" if media == "anime" else "Watchlist"),
                        "sub": f"★ {r['average_score'] / 10:.1f}" if r.get("average_score") else "",
                        "progress": 0}
        return None

    def _progress(self, row: Dict) -> float:
        if (row.get("media_type") or "anime") == "tv":
            p = self.db.tv_progress(row["id"])
            return p["watched"] / p["aired"] if p["aired"] else 0
        total = row.get("total_episodes") or 0
        return self.db.get_watched_count(row["id"]) / total if total else 0

    # ── This week popover ─────────────────────────────────────────────────────

    def _show_popover(self, mini):
        from ui.home_popover import EpisodePopover
        old = getattr(self, "_popover", None)
        if old is not None:
            from PyQt6 import sip
            same = not sip.isdeleted(old) and old.item is mini.item
            if not sip.isdeleted(old):
                old.close_popover()
            if same:
                return                                  # clicking the same entry again closes it
        pop = EpisodePopover(mini.item, self.db, self)
        pop.open_details.connect(self.open_title.emit)
        pop.play_trailer.connect(self.play_trailer.emit)
        pop.closed.connect(lambda: setattr(self, "_popover", None))
        self._popover = pop
        pop.show_at(mini)
        if not getattr(self, "_pop_filter", False):
            self.scroll.viewport().installEventFilter(self)
            self.installEventFilter(self)
            self._pop_filter = True

    def eventFilter(self, obj, ev):
        """Close the popover on scroll or a click outside it."""
        from PyQt6.QtCore import QEvent
        pop = getattr(self, "_popover", None)
        if pop is not None:
            t = ev.type()
            if t == QEvent.Type.Wheel:
                pop.close_popover()
            elif t == QEvent.Type.MouseButtonPress:
                gp = ev.globalPosition().toPoint()
                if not pop.geometry().contains(self.mapFromGlobal(gp)):
                    # let a click on another entry reopen it there
                    QTimer.singleShot(0, lambda p=pop: p.isVisible() and p.close_popover()
                                      if getattr(self, "_popover", None) is p else None)
        return False

    def refresh_pantheon(self):
        """The Pantheon strip at the end of the stats row (hidden when empty)."""
        old = getattr(self, "_pantheon_strip", None)
        if old is not None:
            try:
                old.deleteLater()
            except RuntimeError:
                pass
            self._pantheon_strip = None
        try:
            from core.hall import Hall
            h = Hall(self.db)
            h.auto_pantheon()
            slots = h.pantheon()
        except Exception:
            return
        if not any(slots):
            return
        strip = _PantheonStrip(slots)
        strip.open_hall.connect(self.open_hall.emit)
        self.stats.addWidget(strip)
        self._pantheon_strip = strip

    def _mark(self, item: Dict):
        from core import up_next as un
        un.mark_next(self.db, item)
        from ui.toast import Toast
        from core.event_words import word
        what = item['label'].split(' · ')[0]
        Toast.show(self.window(), f"{item['title']}: " + word("watched", f"{what} watched.", what=what,
                                                                title=item['title']), kind="success")
        self.changed.emit(item["id"])
        self.load()

    # ── unified search ────────────────────────────────────────────────────────

    def focus_search(self):
        self.scroll.verticalScrollBar().setValue(0)
        self.search.setFocus()
        self.search.selectAll()

    def _run_search(self):
        q = self.search.text().strip()
        self.sections.setVisible(not q)
        self.results.setVisible(bool(q))
        self._clear(self.res_lay)
        if not q:
            return
        rows = self.find(self.db, q)
        self._last_results = rows
        for media, label in (("anime", "Miroku · Anime"), ("tv", "Kinema · TV shows"), ("movie", "Kinema · Movies")):
            hits = [r for r in rows if (r.get("media_type") or "anime") == media]
            if not hits:
                continue
            h = QLabel(f"{label}   {len(hits)}")
            h.setObjectName("homeSection")
            self.res_lay.addSpacing(10)
            self.res_lay.addWidget(h)
            for r in hits[:12]:
                sr = _SearchRow(r)
                sr.open.connect(self.open_title.emit)
                self.res_lay.addWidget(sr)
        if not rows:
            self.res_lay.addWidget(self._muted(f"Nothing called “{q}” in your library yet."))
        # suggestions you don't have yet (local catalogue: instant, partial words work)
        sugg = self.suggest(self.db, q)
        if sugg:
            h = QLabel(f"Not in your library yet   {len(sugg)}")
            h.setObjectName("homeSection")
            self.res_lay.addSpacing(10)
            self.res_lay.addWidget(h)
            for hit in sugg:
                sr = _SuggestRow(hit)
                sr.open.connect(self.open_pick.emit)
                self.res_lay.addWidget(sr)
        host = QWidget()
        online = QHBoxLayout(host)
        online.setContentsMargins(0, 14, 0, 0)
        online.setSpacing(8)
        for text, where in (("Find anime on AniList", "anime"), ("Find movies && shows on TMDB", "kinema")):
            b = QPushButton(text + "  →")
            b.setObjectName("secondaryBtn")
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.clicked.connect(lambda _=False, w=where: self.search_online.emit(w, self.search.text().strip()))
            online.addWidget(b)
        online.addStretch()
        self.res_lay.addWidget(host)

    @staticmethod
    def find(db, q: str) -> List[Dict]:
        out, seen = [], set()
        try:
            out += db.search_anime(q) or []
        except Exception:
            pass
        for m in ("tv", "movie"):
            out += db.search_titles(q, m) or []
        ql = q.lower()
        rows = []
        for r in out:
            if r["id"] in seen or (r.get("id") or 0) <= 0:
                continue
            seen.add(r["id"])
            rows.append(r)
        rows.sort(key=lambda r: (not any((r.get(k) or "").lower().startswith(ql)
                                          for k in ("english_title", "romaji_title")),
                                 (r.get("english_title") or r.get("romaji_title") or "").lower()))
        return rows

    @staticmethod
    def suggest(db, q: str, limit: int = 8) -> List[Dict]:
        """Popular titles matching what's typed that aren't in your library."""
        from core import catalog
        out = []
        for kind in ("anime", "tv", "movie"):
            for h in catalog.search(kind, q, limit=6):
                pid = h.get("provider_id")
                mine = (db.get_anime_by_anilist_id(pid) if kind == "anime"
                        else db.get_title_by_tmdb(kind, pid))
                if not mine:
                    out.append(dict(h, media_type=kind))
        return catalog.rank(out, q)[:limit]

    def _open_first(self):
        if self._last_results:
            self.open_title.emit(self._last_results[0]["id"])
