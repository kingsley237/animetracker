"""
Raikō - one-click rating, everywhere (1-6 stars, Raikō's scale).

QuickStars   painted stars: hover previews (with the word for it - "Great"),
             click rates, clicking the current value clears it. Unrated stars
             are faint outlines that brighten on hover, so they're easy to
             find without cluttering long episode lists.
             prompt(text) lights them up with a short invitation ("Rate it?")
             for a few seconds - used right after you mark an episode
             watched. Ignoring it is fine: rating is always optional.

RatePill     the dark hover pill on library cards (stars + a label).
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor as _Raw, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

LABELS = {1: "Awful", 2: "Bad", 3: "Okay", 4: "Good", 5: "Great", 6: "Masterpiece"}
GOLD = "#fbbf24"


def _star_path(c: QPointF, r: float) -> QPainterPath:
    import math
    path = QPainterPath()
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pt = QPointF(c.x() + math.cos(a) * rr, c.y() + math.sin(a) * rr)
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    return path


class QuickStars(QWidget):
    rated = pyqtSignal(object)           # int 1-6 | None (cleared)

    def __init__(self, value: Optional[float] = None, size: int = 14, show_label: bool = False,
                 parent=None):
        super().__init__(parent)
        self._value = int(value) if value else 0
        self._hover = 0
        self._size = size
        self._gap = max(2, size // 5)
        self._show_label = show_label
        self._prompt = ""
        self._prompt_timer = QTimer(self)
        self._prompt_timer.setSingleShot(True)
        self._prompt_timer.timeout.connect(self._end_prompt)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._stars_w = 6 * size + 5 * self._gap
        self.setFixedHeight(size + 6)
        self._resize()
        self._tip()

    # ── API ───────────────────────────────────────────────────────────────────

    def value(self) -> int:
        return self._value

    def set_value(self, v):
        self._value = int(v) if v else 0
        self._tip()
        self.update()

    def prompt(self, text: str = "Rate it?", ms: int = 7000):
        """Invite a rating for a moment (after marking watched). Optional."""
        self._prompt = text
        self._resize()
        self._prompt_timer.start(ms)
        self.update()

    def prompting(self) -> bool:
        return bool(self._prompt)

    # ── internals ─────────────────────────────────────────────────────────────

    def _label_text(self) -> str:
        if self._hover:
            return LABELS[self._hover]
        if self._prompt:
            return self._prompt
        if self._show_label and self._value:
            return LABELS.get(self._value, "")
        return ""

    def _resize(self):
        extra = 0
        if self._show_label or self._prompt:
            f = self._font()
            from PyQt6.QtGui import QFontMetrics
            fm = QFontMetrics(f)
            extra = 8 + max(fm.horizontalAdvance(t) for t in [*LABELS.values(), self._prompt or ""])
        self.setFixedWidth(self._stars_w + extra + 2)

    def _font(self) -> QFont:
        f = QFont(self.font())
        f.setPixelSize(max(10, self._size - 2))
        f.setBold(True)
        return f

    def _tip(self):
        self.setToolTip(f"Your rating: {LABELS[self._value]} ({self._value}/6) — click the same star to clear"
                        if self._value else "Rate it — click a star")

    def _end_prompt(self):
        self._prompt = ""
        self._resize()
        self.update()

    def _star_at(self, x: float) -> int:
        if x < 0 or x > self._stars_w + 2:
            return 0
        return max(1, min(6, int(x // (self._size + self._gap)) + 1))

    def mouseMoveEvent(self, e):
        h = self._star_at(e.position().x())
        if h != self._hover:
            self._hover = h
            self.update()

    def leaveEvent(self, e):
        self._hover = 0
        self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(e)
        v = self._star_at(e.position().x())
        if not v:
            return
        new = None if v == self._value else v
        self._value = new or 0
        self._prompt = ""
        self._prompt_timer.stop()
        self._resize()
        self._tip()
        self.update()
        self.rated.emit(new)
        e.accept()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shown = self._hover or self._value
        gold = _Raw(GOLD)
        dim = _Raw(255, 255, 255, 70 if (self._prompt or self.underMouse()) else 38)
        if self._prompt and not self._hover:
            glow = _Raw(GOLD)
            glow.setAlpha(40)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawRoundedRect(QRectF(0, 0, self._stars_w + 2, self.height()), 6, 6)
        y = self.height() / 2
        for i in range(1, 7):
            cx = 1 + (i - 1) * (self._size + self._gap) + self._size / 2
            path = _star_path(QPointF(cx, y), self._size / 2)
            if i <= shown:
                c = _Raw(gold)
                if self._hover and i > (self._value or 0):
                    c.setAlpha(190)                   # previewing
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c)
            else:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(dim if not self._prompt else _Raw(251, 191, 36, 150), 1.2))
            p.drawPath(path)
        text = self._label_text()
        if text:
            p.setFont(self._font())
            p.setPen(gold if (self._hover or self._prompt) else _Raw(255, 255, 255, 170))
            p.drawText(QRectF(self._stars_w + 8, 0, self.width() - self._stars_w - 8, self.height()),
                       int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), text)
        p.end()


class RatePill(QWidget):
    """Dark rounded pill holding stars + a caption, for card covers."""
    rated = pyqtSignal(object)

    def __init__(self, caption: str = "Your rating", value=None, parent=None):
        super().__init__(parent)
        from PyQt6.QtWidgets import QHBoxLayout, QLabel
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 5, 10, 5)
        lay.setSpacing(6)
        self.caption = QLabel(caption)
        self.caption.setStyleSheet("color:rgba(255,255,255,0.75);font-size:10px;font-weight:700;"
                                   "background:transparent;letter-spacing:0.5px;")
        self.stars = QuickStars(value, size=15)
        self.stars.rated.connect(self.rated.emit)
        lay.addWidget(self.caption)
        lay.addWidget(self.stars)
        self.adjustSize()

    def set_caption(self, text: str):
        self.caption.setText(text)
        self.adjustSize()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(_Raw(255, 255, 255, 30), 1))
        p.setBrush(_Raw(10, 11, 18, 225))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.height() / 2, self.height() / 2)
        p.end()
