"""
Raikō - animated centrepieces and Rai outfits for catalog events (event
theming phase 4). Drawn with QPainter: light on the CPU, nothing to license,
frozen when motion is off (t stays 0).

centrepieces  hearts · sakura · lanterns · dragonballs · strawhat · statuette ·
              starfield · leaves
outfits       flower (crown) · straw (hat) · bowtie · lantern (carried)
"""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor as _Raw, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient


def _heart(p: QPainter, x: float, y: float, s: float, c: _Raw):
    path = QPainterPath()
    path.moveTo(x, y + s * 0.35)
    path.cubicTo(x - s * 1.1, y - s * 0.4, x - s * 0.45, y - s * 1.05, x, y - s * 0.45)
    path.cubicTo(x + s * 0.45, y - s * 1.05, x + s * 1.1, y - s * 0.4, x, y + s * 0.35)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawPath(path)


def draw_hearts(p: QPainter, r: QRectF, t: float):
    cx, cy = r.center().x(), r.center().y()
    pulse = 1 + 0.08 * math.sin(t * 4)
    glow = QRadialGradient(QPointF(cx, cy), r.height() * 0.45)
    glow.setColorAt(0, _Raw(255, 95, 162, 90))
    glow.setColorAt(1, _Raw(255, 95, 162, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    p.drawEllipse(QPointF(cx, cy), r.height() * 0.45, r.height() * 0.45)
    _heart(p, cx, cy + r.height() * 0.05, r.height() * 0.22 * pulse, _Raw("#ff5fa2"))
    for i in range(7):
        ph = (t * 0.25 + i / 7) % 1.0
        x = cx + math.sin(i * 2.1 + t * 0.8) * r.width() * 0.3
        y = r.bottom() - ph * r.height()
        c = _Raw("#ffb3cf")
        c.setAlpha(int(220 * (1 - ph)))
        _heart(p, x, y, 6 + (i % 3) * 3, c)


def _petal(p: QPainter, x: float, y: float, s: float, rot: float, c: _Raw):
    p.save()
    p.translate(x, y)
    p.rotate(rot)
    path = QPainterPath()
    path.moveTo(0, -s)
    path.cubicTo(s * 0.8, -s * 0.6, s * 0.6, s * 0.6, 0, s)
    path.cubicTo(-s * 0.6, s * 0.6, -s * 0.8, -s * 0.6, 0, -s)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawPath(path)
    p.restore()


def draw_sakura(p: QPainter, r: QRectF, t: float):
    cx, cy = r.center().x(), r.center().y()
    for k in range(5):                                    # the blossom
        a = k * 72 + t * 8
        rad = math.radians(a)
        _petal(p, cx + math.cos(rad) * r.height() * 0.1, cy + math.sin(rad) * r.height() * 0.1,
               r.height() * 0.11, a + 90, _Raw("#ffc2d9"))
    p.setBrush(_Raw("#ff7aa8"))
    p.drawEllipse(QPointF(cx, cy), r.height() * 0.04, r.height() * 0.04)
    for i in range(12):                                   # petals swirling around it
        a = t * 0.6 + i * (math.tau / 12)
        rr = r.height() * (0.28 + 0.06 * math.sin(t + i))
        c = _Raw("#ffd1e3")
        c.setAlpha(200)
        _petal(p, cx + math.cos(a) * rr * 1.4, cy + math.sin(a) * rr, 5 + (i % 3) * 2, math.degrees(a) * 2, c)


def draw_lanterns(p: QPainter, r: QRectF, t: float):
    from ui.decor import draw_lantern
    for i, dx in enumerate((-0.3, 0.0, 0.3)):
        p.save()
        x = r.center().x() + dx * r.width()
        y = r.top() + r.height() * (0.18 if i != 1 else 0.1)
        p.translate(x, y)
        p.scale(2.2, 2.2)
        draw_lantern(p, 0, 0, math.sin(t * 1.4 + i) * 9)
        p.restore()


def draw_dragonballs(p: QPainter, r: QRectF, t: float):
    cx, cy = r.center().x(), r.center().y()
    for i in range(7):
        a = t * 0.7 + i * (math.tau / 7)
        x, y = cx + math.cos(a) * r.width() * 0.32, cy + math.sin(a) * r.height() * 0.3
        s = r.height() * 0.08
        g = QRadialGradient(QPointF(x - s * 0.3, y - s * 0.3), s * 1.3)
        g.setColorAt(0, _Raw("#ffe08a"))
        g.setColorAt(1, _Raw("#f08a1f"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(x, y), s, s)
        p.setBrush(_Raw("#e8323f"))
        for k in range(i + 1):                            # 1..7 stars
            sa = k * math.tau / (i + 1)
            sr = 0 if i == 0 else s * 0.38
            p.drawEllipse(QPointF(x + math.cos(sa) * sr, y + math.sin(sa) * sr), s * 0.13, s * 0.13)
    glow = QRadialGradient(QPointF(cx, cy), r.height() * 0.2)
    glow.setColorAt(0, _Raw(255, 210, 120, 120 + int(60 * math.sin(t * 3))))
    glow.setColorAt(1, _Raw(255, 210, 120, 0))
    p.setBrush(glow)
    p.drawEllipse(QPointF(cx, cy), r.height() * 0.2, r.height() * 0.2)


def _straw_hat(p: QPainter, cx: float, cy: float, w: float):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(_Raw("#e9c46a"))
    p.drawEllipse(QPointF(cx, cy), w, w * 0.32)                       # brim
    crown = QPainterPath()
    crown.moveTo(cx - w * 0.5, cy - w * 0.05)
    crown.cubicTo(cx - w * 0.5, cy - w * 0.7, cx + w * 0.5, cy - w * 0.7, cx + w * 0.5, cy - w * 0.05)
    crown.closeSubpath()
    p.setBrush(_Raw("#f2d27b"))
    p.drawPath(crown)
    p.setBrush(_Raw("#e8323f"))
    p.drawRect(QRectF(cx - w * 0.5, cy - w * 0.2, w, w * 0.14))      # the red band
    p.setPen(QPen(_Raw(150, 110, 40, 140), max(1.0, w * 0.02)))
    for k in range(-3, 4):
        p.drawLine(QPointF(cx + k * w * 0.12, cy + w * 0.05), QPointF(cx + k * w * 0.16, cy + w * 0.25))


def draw_strawhat(p: QPainter, r: QRectF, t: float):
    cx, cy = r.center().x(), r.center().y() + math.sin(t * 1.6) * 4
    p.save()
    p.translate(cx, cy)
    p.rotate(math.sin(t * 1.1) * 6)
    _straw_hat(p, 0, 0, r.height() * 0.32)
    p.restore()


def draw_statuette(p: QPainter, r: QRectF, t: float):
    from ui.decor import draw_sparkle
    cx, base = r.center().x(), r.bottom() - r.height() * 0.1
    h = r.height() * 0.72
    glow = QRadialGradient(QPointF(cx, base - h * 0.5), h * 0.6)
    glow.setColorAt(0, _Raw(255, 209, 103, 110))
    glow.setColorAt(1, _Raw(255, 209, 103, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    p.drawEllipse(QPointF(cx, base - h * 0.5), h * 0.6, h * 0.6)
    g = QLinearGradient(cx - h * 0.1, 0, cx + h * 0.1, 0)
    g.setColorAt(0, _Raw("#c9a227"))
    g.setColorAt(0.5, _Raw("#fff1b8"))
    g.setColorAt(1, _Raw("#b8860b"))
    p.setBrush(g)
    body = QPainterPath()                                               # a stylised golden statuette
    body.addEllipse(QPointF(cx, base - h * 0.88), h * 0.06, h * 0.07)
    body.addRoundedRect(QRectF(cx - h * 0.07, base - h * 0.8, h * 0.14, h * 0.55), h * 0.05, h * 0.05)
    body.addRect(QRectF(cx - h * 0.045, base - h * 0.27, h * 0.09, h * 0.12))
    p.drawPath(body)
    p.setBrush(_Raw("#2b2b2b"))
    p.drawRoundedRect(QRectF(cx - h * 0.16, base - h * 0.15, h * 0.32, h * 0.15), 3, 3)
    for i in range(6):
        a = t * 0.8 + i
        draw_sparkle(p, cx + math.cos(a) * h * 0.35, base - h * 0.55 + math.sin(a * 1.3) * h * 0.3,
                     3 + 3 * (0.5 + 0.5 * math.sin(t * 3 + i)), _Raw("#fff1b8"))


def draw_starfield(p: QPainter, r: QRectF, t: float):
    cx, cy = r.center().x(), r.center().y()
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(40):
        a = (i * 2.399) % math.tau                                      # golden-angle spread
        ph = (t * 0.35 + (i * 0.137) % 1.0) % 1.0                       # flying outwards
        d = ph * ph * r.width() * 0.6
        x, y = cx + math.cos(a) * d, cy + math.sin(a) * d * 0.6
        if not r.adjusted(-20, -20, 20, 20).contains(QPointF(x, y)):
            continue
        c = _Raw(255, 255, 255, int(255 * min(1.0, ph * 1.6)))
        p.setPen(QPen(c, 1 + ph * 2.2))
        tail = 0.08 * d
        p.drawLine(QPointF(x, y), QPointF(x - math.cos(a) * tail, y - math.sin(a) * tail * 0.6))


def _leaf(p: QPainter, x: float, y: float, s: float, rot: float, c: _Raw):
    p.save()
    p.translate(x, y)
    p.rotate(rot)
    path = QPainterPath()
    for k in range(5):                                                   # a simple 5-point maple leaf
        a = math.radians(-90 + k * 72)
        a2 = math.radians(-90 + k * 72 + 36)
        if k == 0:
            path.moveTo(math.cos(a) * s, math.sin(a) * s)
        else:
            path.lineTo(math.cos(a) * s, math.sin(a) * s)
        path.lineTo(math.cos(a2) * s * 0.45, math.sin(a2) * s * 0.45)
    path.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawPath(path)
    p.restore()


def draw_leaves(p: QPainter, r: QRectF, t: float):
    cols = ("#e0603a", "#ffb15c", "#c9a227", "#e8323f")
    for i in range(10):
        ph = (t * 0.18 + i / 10) % 1.0
        x = r.left() + r.width() * ((i * 0.37) % 1.0) + math.sin(t * 1.2 + i) * 18
        y = r.top() + ph * r.height()
        c = _Raw(cols[i % 4])
        c.setAlpha(int(255 * (1 - ph * 0.6)))
        _leaf(p, x, y, 8 + (i % 3) * 4, t * 40 + i * 30, c)


CENTREPIECES = {"hearts": draw_hearts, "sakura": draw_sakura, "lanterns": draw_lanterns,
                "dragonballs": draw_dragonballs, "strawhat": draw_strawhat, "statuette": draw_statuette,
                "starfield": draw_starfield, "leaves": draw_leaves}


# ── Rai's outfits ─────────────────────────────────────────────────────────────

def draw_outfit(p: QPainter, outfit: str, cx: float, cy: float, rad: float, t: float, still: bool):
    sway = 0 if still else math.sin(t * 1.5)
    if outfit == "flower":                                               # a flower crown
        for k in range(5):
            a = math.radians(200 + k * 35)
            x, y = cx + math.cos(a) * rad * 0.95, cy + math.sin(a) * rad * 0.95
            for j in range(5):
                pa = math.radians(j * 72 + sway * 10)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_Raw("#ffc2d9" if k % 2 else "#ff8fb8"))
                p.drawEllipse(QPointF(x + math.cos(pa) * rad * 0.09, y + math.sin(pa) * rad * 0.09),
                              rad * 0.08, rad * 0.08)
            p.setBrush(_Raw("#ffd166"))
            p.drawEllipse(QPointF(x, y), rad * 0.05, rad * 0.05)
    elif outfit == "straw":
        p.save()
        p.translate(cx, cy - rad * 0.8)
        p.rotate(sway * 5)
        _straw_hat(p, 0, 0, rad * 0.95)
        p.restore()
    elif outfit == "bowtie":
        y = cy + rad * 0.95
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_Raw("#111111"))
        for d in (-1, 1):
            wing = QPainterPath()
            wing.moveTo(cx, y)
            wing.lineTo(cx + d * rad * 0.42, y - rad * 0.2)
            wing.lineTo(cx + d * rad * 0.42, y + rad * 0.2)
            wing.closeSubpath()
            p.drawPath(wing)
        p.drawEllipse(QPointF(cx, y), rad * 0.08, rad * 0.08)
    elif outfit == "lantern":
        from ui.decor import draw_lantern
        draw_lantern(p, cx + rad * 1.15, cy - rad * 0.2, sway * 10)
