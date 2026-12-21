"""
Raikō - library cards drawn in one piece.

A card used to be ~15 child widgets (cover, gradients, badges, title, episode
line, countdown, progress bar, border...). Every widget alive has to be
restyled on a theme switch, so a library page meant hundreds of restyles.

Now those passive parts are lightweight stand-ins (`VText`, `VProgress`,
`VPixmap`, `VBox`) that keep the exact calls the card already makes
(setText, setStyleSheet, setVisible, move...) and simply ask the card to
repaint; `paint_card()` draws them all in one pass. Their colours still go
through the theme engine (ThemeManager.css) at paint time, so cards follow
themes and events exactly as before. Interactive pieces (the ✓ button, the
rating bar) stay real widgets, created only on hover.
"""
from __future__ import annotations

import re
from typing import Dict, Optional, Tuple

from PyQt6.QtCore import QPoint, QRect, QRectF, Qt
from PyQt6.QtGui import QColor as _Raw, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

# objectName styles that used to come from the app stylesheet
_NAMED = {
    "coverScoreBadge": "background-color:rgba(18,14,40,0.86);color:#c4b8ff;border-radius:5px;font-size:10px;"
                       "font-weight:700;padding:3px 2px;border:1px solid rgba(124,106,247,0.45);",
    "coverEpBadge": "background-color:rgba(18,14,40,0.86);color:#e2e4ec;border-radius:5px;font-size:10px;"
                    "font-weight:700;padding:3px 2px;border:1px solid rgba(255,255,255,0.12);",
    "coverBehindBadge": "background-color:rgba(22,16,0,0.90);color:#fbbf24;border-radius:5px;font-size:10px;"
                        "font-weight:700;padding:3px 2px;border:1px solid rgba(251,191,36,0.40);",
}
_COLOR = r"(#[0-9a-fA-F]{3,8}|rgba?\([^)]*\))"


def _color(s: str) -> Optional[_Raw]:
    s = s.strip()
    m = re.match(r"rgba?\(([^)]*)\)", s)
    if m:
        parts = [p.strip() for p in m.group(1).split(",")]
        try:
            r, g, b = (int(float(x)) for x in parts[:3])
            a = parts[3] if len(parts) > 3 else "1"
            a = float(a)
            return _Raw(r, g, b, int(a * 255) if a <= 1 else int(a))
        except ValueError:
            return None
    c = _Raw(s)
    return c if c.isValid() else None


_parse_cache: Dict[str, Dict] = {}


def parse_css(css: str) -> Dict:
    """The handful of properties the card uses, from a widget-style string."""
    hit = _parse_cache.get(css)
    if hit is not None:
        return hit
    st: Dict = {}

    def grab(prop):
        m = re.search(r"(?:^|[;{\s])" + prop + r"\s*:\s*([^;}]+)", css)
        return m.group(1).strip() if m else None
    v = grab("font-size")
    if v and v.endswith("px"):
        st["size"] = int(float(v[:-2]))
    v = grab("font-weight")
    if v:
        st["weight"] = 800 if v == "bold" else int(v) if v.isdigit() else 400
    v = grab("color")
    if v:
        st["color"] = _color(v)
    for prop in ("background-color", "background"):
        v = grab(prop)
        if v and v != "transparent":
            stops = re.findall(r"stop:\s*[\d.]+\s+" + _COLOR, v)
            if stops:
                st["bg"] = [_color(x) for x in stops]
            elif _color(v):
                st["bg"] = [_color(v)]
            break
    v = grab("border-radius")
    if v and v.endswith("px"):
        st["radius"] = float(v[:-2])
    v = grab("padding")
    if v:
        nums = [int(float(x[:-2])) for x in v.split() if x.endswith("px")]
        if nums:
            st["pad"] = (nums[0], nums[1] if len(nums) > 1 else nums[0])
    v = grab("border")
    if v and v != "none":
        m = re.search(_COLOR, v)
        if m:
            st["border"] = _color(m.group(1))
    v = grab("letter-spacing")
    if v and v.endswith("px"):
        st["spacing"] = float(v[:-2])
    # QProgressBar: track + chunk colours
    m = re.search(r"QProgressBar::chunk\s*\{[^}]*background:\s*" + _COLOR, css)
    if m:
        st["chunk"] = _color(m.group(1))
    m = re.search(r"QProgressBar\s*\{[^}]*background:\s*" + _COLOR, css)
    if m:
        st["track"] = _color(m.group(1))
    _parse_cache[css] = st
    return st


class _NoStyle:
    def polish(self, *_):
        pass

    def unpolish(self, *_):
        pass


class VBox:
    """A stand-in for a passive child widget: remembers state, repaints the card."""

    def __init__(self, card, name: str = ""):
        self._card = card
        self._name = name
        self._visible = True
        self._pos = QPoint(0, 0)
        self._css = ""
        self._tip = ""
        self._w, self._h = 0, 0

    # the QWidget-ish calls the card makes
    def update(self, *_):
        self._card.update()

    def setVisible(self, on: bool):
        if bool(on) != self._visible:
            self._visible = bool(on)
            self._card.update()

    def show(self):
        self.setVisible(True)

    def hide(self):
        self.setVisible(False)

    def isVisible(self) -> bool:
        return self._visible and self._card.isVisible()

    def isVisibleTo(self, _other) -> bool:
        return self._visible

    def setStyleSheet(self, css: str):
        if css != self._css:
            self._css = css or ""
            self._card.update()

    def styleSheet(self) -> str:
        return self._css

    def setObjectName(self, n: str):
        if n != self._name:
            self._name = n
            self._card.update()

    def objectName(self) -> str:
        return self._name

    def setToolTip(self, t: str):
        self._tip = t or ""

    def toolTip(self) -> str:
        return self._tip

    def move(self, x, y=None):
        self._pos = QPoint(x, y) if y is not None else QPoint(x)
        self._card.update()

    def pos(self) -> QPoint:
        return self._pos

    def x(self) -> int:
        return self._pos.x()

    def y(self) -> int:
        return self._pos.y()

    def setFixedSize(self, w, h=None):
        self._w, self._h = (w, h) if h is not None else (w.width(), w.height())

    def setFixedWidth(self, w):
        self._w = w

    def setFixedHeight(self, h):
        self._h = h

    def width(self) -> int:
        return self._w

    def height(self) -> int:
        return self._h

    def raise_(self):
        pass

    def adjustSize(self):
        pass

    def style(self):
        return _NoStyle()

    # accepted and ignored: layout / attribute plumbing that painting handles itself
    def setAttribute(self, *a):
        pass

    def setAlignment(self, *a):
        pass

    def setWordWrap(self, *a):
        pass

    def setSizePolicy(self, *a):
        pass

    def setCursor(self, *a):
        pass

    def setFont(self, *a):
        pass

    def setTextVisible(self, *a):
        pass

    def rect_in_card(self) -> QRect:
        return QRect(self._pos.x(), self._pos.y(), self._w, self._h)

    def styled(self) -> Dict:
        """This piece's style, through the theme engine (follows themes and events)."""
        from ui.theme import ThemeManager
        css = _NAMED.get(self._name, "") + self._css
        if not css:
            return {}
        return parse_css(ThemeManager.get().css(css))


class VText(VBox):
    def __init__(self, card, name: str = ""):
        super().__init__(card, name)
        self._text = ""

    def setText(self, t):
        t = "" if t is None else str(t)
        if "<" in t and ">" in t:
            t = re.sub(r"<[^>]+>", "", t)
        if t != self._text:
            self._text = t
            self._card.update()

    def text(self) -> str:
        return self._text

    def font_for(self, st: Dict) -> QFont:
        f = QFont(self._card.font())
        f.setPixelSize(st.get("size") or 11)
        w = st.get("weight") or 400
        f.setWeight(QFont.Weight.ExtraBold if w >= 800 else QFont.Weight.Bold if w >= 600 else
                    QFont.Weight.DemiBold if w >= 500 else QFont.Weight.Normal)
        if st.get("spacing"):
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, st["spacing"])
        return f

    def pill_size(self) -> Tuple[int, int]:
        st = self.styled()
        fm = QFontMetrics(self.font_for(st))
        py, px = st.get("pad", (0, 0))
        b = 2 if st.get("border") else 0
        return fm.horizontalAdvance(self._text) + 2 * px + b + 2, fm.height() + 2 * py + b

    def width(self) -> int:                       # badges are positioned from their width
        return self.pill_size()[0]

    def height(self) -> int:
        return self.pill_size()[1]


class VProgress(VBox):
    def __init__(self, card):
        super().__init__(card)
        self._max, self._val = 100, 0

    def setMaximum(self, m):
        self._max = max(1, int(m or 1))
        self._card.update()

    def setValue(self, v):
        self._val = int(v or 0)
        self._card.update()

    def value(self) -> int:
        return self._val

    def maximum(self) -> int:
        return self._max


class VPixmap(VBox):
    def __init__(self, card):
        super().__init__(card)
        self._pix: Optional[QPixmap] = None

    def setPixmap(self, pm: QPixmap):
        self._pix = pm
        self._card.update()

    def pixmap(self) -> Optional[QPixmap]:
        return self._pix


# ── painting ──────────────────────────────────────────────────────────────────

def _pill(p: QPainter, t: VText, x: int, y: int) -> QRect:
    st = t.styled()
    w, h = t.pill_size()
    r = QRectF(x, y, w, h)
    rad = st.get("radius", 4)
    bg = st.get("bg")
    if bg:
        if len(bg) > 1 and all(bg):
            g = QLinearGradient(r.topLeft(), r.topRight())
            for i, c in enumerate(bg):
                g.setColorAt(i / (len(bg) - 1), c)
            p.setBrush(g)
        elif bg[0] is not None:
            p.setBrush(bg[0])
    else:
        p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(st["border"], 1) if st.get("border") else Qt.PenStyle.NoPen)
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
    p.setFont(t.font_for(st))
    p.setPen(st.get("color") or _Raw("#e8eaf2"))
    p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), t.text())
    return r.toRect()


def _text_block(p: QPainter, t: VText, x: int, w: int, y_bottom: int, max_lines: int = 3) -> int:
    """Draw left-aligned (wrapping) text ending at y_bottom; returns its top."""
    st = t.styled()
    f = t.font_for(st)
    fm = QFontMetrics(f)
    rect = fm.boundingRect(QRect(0, 0, w, fm.height() * max_lines), int(Qt.TextFlag.TextWordWrap), t.text())
    h = min(rect.height(), fm.height() * max_lines)
    top = y_bottom - h
    p.setFont(f)
    p.setPen(st.get("color") or _Raw("#f0f1f5"))
    p.drawText(QRect(x, top, w, h), int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap), t.text())
    return top


def paint_card(card, p: QPainter):
    W, H, R = card.CARD_WIDTH, card.CARD_HEIGHT, card.CARD_RADIUS
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, W, H), R, R)
    p.setClipPath(clip)
    # cover
    pm = card.cover_label.pixmap()
    if pm is not None and not pm.isNull():
        p.drawPixmap(QRect(0, 0, W, H), pm)
    else:
        p.fillRect(QRect(0, 0, W, H), _Raw("#131620"))
    # gradients (badge contrast on top, info contrast at the bottom)
    if card._top_grad.isVisibleTo(card):
        g = QLinearGradient(0, 0, 0, 64)
        g.setColorAt(0, _Raw(0, 0, 0, 224))
        g.setColorAt(0.55, _Raw(0, 0, 0, 115))
        g.setColorAt(1, _Raw(0, 0, 0, 0))
        p.fillRect(QRect(0, 0, W, 64), g)
    g = QLinearGradient(0, H - 130, 0, H)
    g.setColorAt(0, _Raw(0, 0, 0, 0))
    g.setColorAt(0.3, _Raw(0, 0, 0, 153))
    g.setColorAt(1, _Raw(0, 0, 0, 247))
    p.fillRect(QRect(0, H - 130, W, 130), g)
    # top badges
    for b in (card.score_badge_lbl, card.behind_badge_lbl, card.ep_cover_badge, card.new_season_badge):
        if b.isVisibleTo(card) and b.text():
            b._hit = _pill(p, b, b.x(), b.y())
    # bottom info, stacked upwards from the progress bar
    x, w = 12, W - 24
    y = H - 10
    pb = card.progress_bar
    if pb.isVisibleTo(card):
        st = pb.styled()
        bar = QRect(x, y - 3, w, 3)
        p.fillRect(bar, st.get("track") or _Raw(255, 255, 255, 31))
        frac = max(0.0, min(1.0, pb.value() / pb.maximum()))
        if frac > 0:
            p.fillRect(QRect(x, y - 3, int(w * frac), 3), st.get("chunk") or _Raw("#7c6af7"))
        y -= 3 + 6
    for t in (card.countdown_label, card.ep_label):
        if t.isVisibleTo(card) and t.text():
            y = _text_block(p, t, x, w, y, max_lines=2) - 5
    if card.title_label.isVisibleTo(card) and card.title_label.text():
        y = _text_block(p, card.title_label, x, w, y, max_lines=3) - 5
    sb = card.status_badge
    if sb.isVisibleTo(card) and sb.text():
        bw, bh = sb.pill_size()
        _pill(p, sb, x, y - bh)
    p.setClipping(False)
    paint_border(card, p)


def paint_border(card, p: QPainter):
    accent = card.property("cardAccent") or ""
    selected = card.property("selected") == "true"
    hovered = card.property("hovered") == "true"
    media = (getattr(card, "_anime", None) or {}).get("media_type") or "anime"
    from ui.theme import ThemeManager
    lib = ThemeManager.get().hex({"anime": "#8b7bff", "tv": "#38bdf8", "movie": "#fbbf24"}.get(media, "#8b7bff"))
    if selected:
        color, width = _Raw(lib), 2.5
    elif accent == "behind":
        color, width = _Raw(ThemeManager.get().hex("#f87171")), 2.0
    elif accent == "incomplete":
        color, width = _Raw(251, 191, 36, 200), 1.5
    elif hovered:
        color, width = _Raw(255, 255, 255, 90), 1.2
    else:
        color, width = _Raw(255, 255, 255, 26), 1.0
    inset = width / 2.0 + 0.5
    rect = QRectF(0, 0, card.CARD_WIDTH, card.CARD_HEIGHT).adjusted(inset, inset, -inset, -inset)
    path = QPainterPath()
    path.addRoundedRect(rect, card.CARD_RADIUS - 1, card.CARD_RADIUS - 1)
    if hovered and not selected:
        p.fillPath(path, _Raw(255, 255, 255, 12))
    pen = QPen(color, width)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
