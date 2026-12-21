"""
Raikō - Settings → Appearance.

  Theme       a gallery of live miniatures (painted with each theme's own
              colours and fonts). Click = apply now (and saved); "Preview"
              walks through the real app in that theme without committing.
  Accent      curated swatches (+ theme default), applied instantly.
  Text size   90 % - 125 %.
"""
from __future__ import annotations

from typing import Dict

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor as _RawColor, QCursor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from ui.layout_helpers import FlowLayout
from ui.theme import Mapper, ThemeManager, set_raw_style
from ui.themes_catalog import ACCENTS, ORDER, build, info


def _c(m: Mapper, h: str, a: int = 255) -> _RawColor:
    c = _RawColor(m.hex(h))
    c.setAlpha(a)
    return c


class ThemeCard(QWidget):
    """A miniature of Raikō in one theme."""
    chosen = pyqtSignal(str)
    preview = pyqtSignal(str)
    W, H = 236, 150

    def __init__(self, tid: str, accent: str = "", parent=None):
        super().__init__(parent)
        self.tid = tid
        self.accent = accent
        self.meta = info(tid)
        self.theme = build(tid, accent)
        self.m = Mapper(self.theme)
        self.current = False
        self._hover = False
        self.setFixedSize(self.W, self.H + 58)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip(f"{self.meta['name']} — {self.meta['tagline']}\nClick to use it · Preview to walk through it")
        self.pv = QPushButton("Preview", self)
        self.pv.setObjectName("themePreviewBtn")
        self.pv.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.pv.clicked.connect(lambda: self.preview.emit(self.tid))
        self.pv.adjustSize()
        self.pv.move(self.W - self.pv.width() - 10, self.H - self.pv.height() - 10)
        self.pv.hide()

    def set_current(self, on: bool):
        self.current = on
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.pv.show()
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.pv.hide()
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(self.tid)

    def _mini(self):
        """The miniature, drawn once and reused: repainting ~20 shapes per card
        on every scroll frame made the Appearance page stutter."""
        from PyQt6.QtGui import QPixmap
        dpr = self.devicePixelRatioF() or 1.0
        key = (dpr,)
        if getattr(self, "_mini_key", None) == key:
            return self._mini_px
        px = QPixmap(int(self.W * dpr), int(self.H * dpr))
        px.setDevicePixelRatio(dpr)
        px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_mini(p)
        p.end()
        self._mini_px, self._mini_key = px, key
        return px

    def _frame(self):
        r = QRectF(1, 1, self.W - 2, self.H - 2)
        rad = 12 * float(self.theme.extra.get("radius", 1.0))
        frame = QPainterPath()
        frame.addRoundedRect(r, rad, rad)
        return r, frame

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, frame = self._frame()
        p.drawPixmap(0, 0, self._mini())
        self._paint_chrome(p, frame)
        p.end()

    def _paint_mini(self, p):
        m = self.m
        r, frame = self._frame()
        p.save()
        p.setClipPath(frame)
        p.fillRect(r, _c(m, "#0b0d12"))
        # sidebar
        p.fillRect(QRectF(r.left(), r.top(), 52, r.height()), _c(m, "#0f111a"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_c(m, "#8b7bff"))
        p.drawEllipse(QRectF(18, 12, 16, 16))
        for i in range(5):
            p.setBrush(_c(m, "#f4f5fa" if i == 0 else "#4a5070", 230 if i == 0 else 200))
            p.drawRoundedRect(QRectF(12, 40 + i * 16, 28 if i else 30, 5), 2, 2)
        # greeting
        f = QFont(self.theme.fonts.get("display") or "Segoe UI")
        f.setPixelSize(11)
        f.setBold(True)
        p.setFont(f)
        p.setPen(_c(m, "#f4f5fa"))
        p.drawText(QRectF(64, 8, 160, 16), Qt.AlignmentFlag.AlignLeft, "Good evening")
        # spotlight
        sp = QRectF(64, 28, r.width() - 76, 56)
        g = QLinearGradient(sp.topLeft(), sp.topRight())
        g.setColorAt(0, _c(m, "#1a1d28"))
        g.setColorAt(1, _c(m, "#8b7bff", 150))
        p.setBrush(g)
        p.drawRoundedRect(sp, 6 * float(self.theme.extra.get("radius", 1.0)),
                          6 * float(self.theme.extra.get("radius", 1.0)))
        p.setBrush(_c(m, "#f87171"))
        p.drawRoundedRect(QRectF(sp.left() + 8, sp.top() + 8, 30, 7), 3, 3)
        p.setBrush(_c(m, "#f4f5fa"))
        p.drawRoundedRect(QRectF(sp.left() + 8, sp.top() + 22, 70, 7), 3, 3)
        p.setBrush(_c(m, "#8b7bff"))
        p.drawRoundedRect(QRectF(sp.left() + 8, sp.top() + 38, 34, 10), 4, 4)
        # cards
        accents = ["#8b7bff", "#38bdf8", "#fbbf24", "#34d399"]
        cw = (r.width() - 76 - 3 * 6) / 4
        for i in range(4):
            cr = QRectF(64 + i * (cw + 6), 92, cw, 46)
            p.setBrush(_c(m, "#1a1d28"))
            p.drawRoundedRect(cr, 4 * float(self.theme.extra.get("radius", 1.0)),
                              4 * float(self.theme.extra.get("radius", 1.0)))
            p.setBrush(_c(m, accents[i]))
            p.drawRoundedRect(QRectF(cr.left() + 5, cr.bottom() - 9, cw * 0.6, 4), 2, 2)
        p.restore()

    def _paint_chrome(self, p, frame):
        """Border and caption: cheap, follow hover / current."""
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.current:
            p.setPen(QPen(_RawColor(ThemeManager.get().hex("#8b7bff")), 2.5))
        elif self._hover:
            p.setPen(QPen(_RawColor(255, 255, 255, 90) if self.theme.dark else _RawColor(0, 0, 0, 90), 1.5))
        else:
            p.setPen(QPen(_RawColor(128, 128, 140, 70), 1))
        p.drawPath(frame)
        # caption (in the current app theme)
        tf = QFont(self.font())
        tf.setBold(True)
        tf.setPixelSize(13)
        p.setFont(tf)
        p.setPen(_RawColor(ThemeManager.get().hex("#eef0f7")))
        name = self.meta["name"] + ("   ✓" if self.current else "")
        p.drawText(QRectF(2, self.H + 6, self.W, 20), Qt.AlignmentFlag.AlignLeft, name)
        tf.setBold(False)
        tf.setPixelSize(11)
        p.setFont(tf)
        p.setPen(_RawColor(ThemeManager.get().hex("#8c93ad")))
        p.drawText(QRectF(2, self.H + 26, self.W - 4, 30), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
                   self.meta["tagline"])


class AppearancePage(QWidget):
    preview_requested = pyqtSignal(str, str)        # theme id, accent

    def __init__(self, parent=None):
        super().__init__(parent)
        from core.app_settings import app_settings
        st = app_settings()
        self.tid = str(st.value("theme_id", "raiko_night") or "raiko_night")
        self.accent = str(st.value("theme_accent", "") or "")
        try:
            self.scale = float(st.value("font_scale", 1.0) or 1.0)
        except (TypeError, ValueError):
            self.scale = 1.0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.grid_host = QWidget()
        self.grid = FlowLayout(self.grid_host, 14, 16)
        lay.addWidget(self.grid_host)
        self.cards: Dict[str, ThemeCard] = {}
        for tid in ORDER:
            c = ThemeCard(tid)
            c.chosen.connect(self._choose)
            c.preview.connect(lambda t: self.preview_requested.emit(t, self.accent))
            self.cards[tid] = c
            self.grid.addWidget(c)

        acc_head = QLabel("ACCENT")
        acc_head.setObjectName("statusSwitchHead")
        lay.addSpacing(6)
        lay.addWidget(acc_head)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.swatches: Dict[str, QPushButton] = {}
        for h in [""] + ACCENTS:
            b = QPushButton("Theme" if not h else "")
            b.setObjectName("accentSwatch")
            b.setFixedSize(64 if not h else 30, 30)
            b.setCheckable(True)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setToolTip("The theme's own accent" if not h else h)
            if h:
                b.setProperty("swatch", h)
            b.clicked.connect(lambda _=False, h=h: self._set_accent(h))
            self.swatches[h] = b
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)

        size_head = QLabel("TEXT SIZE")
        size_head.setObjectName("statusSwitchHead")
        lay.addSpacing(6)
        lay.addWidget(size_head)
        srow = QHBoxLayout()
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(90, 125)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(5)
        self.slider.setValue(int(round(self.scale * 100)))
        self.slider.setFixedWidth(260)
        self.size_lbl = QLabel()
        self.size_lbl.setObjectName("settingsValueText")
        self.slider.valueChanged.connect(lambda v: self.size_lbl.setText(f"{v}%"))
        self.slider.sliderReleased.connect(self._set_scale)
        self.slider.valueChanged.connect(lambda _v: (not self.slider.isSliderDown()) and self._set_scale())
        srow.addWidget(self.slider)
        srow.addWidget(self.size_lbl)
        srow.addStretch()
        lay.addLayout(srow)
        self.size_lbl.setText(f"{self.slider.value()}%")

        mot_head = QLabel("MOTION")
        mot_head.setObjectName("statusSwitchHead")
        lay.addSpacing(6)
        lay.addWidget(mot_head)
        mrow = QHBoxLayout()
        mrow.setSpacing(6)
        self.motion_btns: Dict[str, QPushButton] = {}
        cur = str(st.value("motion", "calm") or "calm")
        for key, label, tip in (("on", "Full", "Ambient effects and animated ornaments"),
                                ("calm", "Calm", "Fewer, slower effects"),
                                ("off", "Off", "No ambient effects; ornaments stay still")):
            b = QPushButton(label)
            b.setObjectName("hallSeg")
            b.setCheckable(True)
            b.setChecked(key == cur)
            b.setToolTip(tip)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.clicked.connect(lambda _=False, k=key: self._set_motion(k))
            self.motion_btns[key] = b
            mrow.addWidget(b)
        mrow.addSpacing(16)
        from PyQt6.QtWidgets import QCheckBox
        self.follow = QCheckBox("Follow Windows' animation setting")
        self.follow.setChecked(str(st.value("motion_follow_windows", "true")).lower() != "false")
        self.follow.toggled.connect(self._set_follow)
        mrow.addWidget(self.follow)
        mrow.addStretch()
        lay.addLayout(mrow)
        self.mascot = QCheckBox("Show Rai, the Raikō mascot, during events")
        self.mascot.setChecked(str(st.value("mascot", "true")).lower() != "false")
        self.mascot.toggled.connect(self._set_mascot)
        lay.addWidget(self.mascot)
        self._build_events(lay)
        self._refresh()

    def _refresh(self):
        for tid, c in self.cards.items():
            c.set_current(tid == self.tid)
        for h, b in self.swatches.items():
            b.setChecked(h == self.accent)
            if h:
                col = h
                ring = ThemeManager.get().hex("#f4f5fa")
                set_raw_style(b, f"QPushButton#accentSwatch{{background:{col};border-radius:15px;"
                                 f"border:{'3px solid ' + ring if h == self.accent else '1px solid rgba(128,128,140,0.5)'};}}")

    def _apply(self):
        """Mark the choice at once; restyle the app a moment later, once (quick
        clicks through several themes only pay for the last one)."""
        from PyQt6.QtCore import QTimer
        self._refresh()
        if getattr(self, "_apply_timer", None) is None:
            self._apply_timer = QTimer(self)
            self._apply_timer.setSingleShot(True)
            self._apply_timer.timeout.connect(self._apply_now)
        self._apply_timer.start(180)

    def _apply_now(self):
        from PyQt6.QtGui import QGuiApplication, QCursor
        tm = ThemeManager.get()
        QGuiApplication.setOverrideCursor(QCursor(Qt.CursorShape.BusyCursor))
        try:
            tm.save(self.tid, self.accent, self.scale)
            tm.reapply()                 # your theme (+ any event on top, at the right intensity)
        finally:
            QGuiApplication.restoreOverrideCursor()
        self._refresh()

    def _choose(self, tid: str):
        if tid == self.tid:
            return                       # already this theme: nothing to do
        self.tid = tid
        self._apply()

    def _set_accent(self, h: str):
        self.accent = h
        self._apply()

    # ── event themes ─────────────────────────────────────────────────────────

    def _build_events(self, lay):
        from PyQt6.QtWidgets import QCheckBox, QComboBox, QFrame
        from core import events
        head = QLabel("EVENT THEMES")
        head.setObjectName("statusSwitchHead")
        lay.addSpacing(10)
        lay.addWidget(head)
        note = QLabel("Raikō dresses up for events on its own. On the default theme you get the full look; if you "
                      "picked your own theme it stays, and the event only adds decorations. Adjust each event here.")
        note.setObjectName("settingsHelperText")
        note.setWordWrap(True)
        lay.addWidget(note)
        tm = ThemeManager.get()
        ev_now = getattr(tm, "event", None)
        if ev_now is not None and events.choice(ev_now) == "off":
            row = QHBoxLayout()
            msg = QLabel(f"{ev_now['name']} is on now — you switched it off for this year.")
            msg.setObjectName("settingsValueText")
            row.addWidget(msg, 1)
            back = QPushButton(f"Bring {ev_now['name']} back")
            back.setObjectName("secondaryBtn")
            back.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            back.clicked.connect(lambda: self._bring_back(ev_now, back))
            row.addWidget(back)
            lay.addLayout(row)
        self.event_rows = {}
        rows = []
        for _cat, label, items in events.by_category():
            rows.append((None, label, None))
            rows += items
        for ev, start, end in rows:
            if ev is None:                                    # category heading
                head = QLabel(start.upper())
                head.setObjectName("statusSwitchHead")
                head.setContentsMargins(2, 10, 0, 2)
                lay.addWidget(head)
                continue
            fr = QFrame()
            fr.setObjectName("eventRow")
            h = QHBoxLayout(fr)
            h.setContentsMargins(12, 8, 12, 8)
            h.setSpacing(10)
            on_now = ev_now is not None and ev_now["id"] == ev["id"]
            when = (f"{start.strftime('%b')} {start.day}" + (
                f" – {end.strftime('%b')} {end.day}" if end != start else "")
                    + ("  ·  on now" if on_now else "")
                    + ("  ·  off unless you switch it on" if ev.get("default") == "off" else ""))
            from core.event_art import icon_path
            ip = icon_path(ev.get("icon") or "")
            if ip:
                from PyQt6.QtGui import QIcon
                ic = QLabel()
                ic.setPixmap(QIcon(str(ip)).pixmap(22, 22))
                ic.setFixedSize(24, 24)
                h.addWidget(ic)
                name = QLabel(f"<b>{ev['name']}</b>  <span style='color:#8c93ad'>{when}</span>")
            else:
                name = QLabel(f"{ev['emoji']}  <b>{ev['name']}</b>  <span style='color:#8c93ad'>{when}</span>")
            name.setObjectName("settingsValueText")
            h.addWidget(name, 1)
            lvl = QComboBox()
            for k, label in events.INTENSITIES.items():
                lvl.addItem(label, k)
            lvl.setCurrentIndex(max(0, lvl.findData(events.setting(ev["id"]))))
            lvl.setFixedWidth(220)
            lvl.currentIndexChanged.connect(lambda _i, ev=ev, c=lvl: self._set_level(ev, c.currentData()))
            h.addWidget(lvl)
            look = QComboBox()
            for vid in ev["variants"]:
                look.addItem(info(vid)["name"], vid)
            look.setCurrentIndex(max(0, look.findData(events.variant(ev))))
            look.setFixedWidth(170)
            look.setToolTip("Which look to use for the full theme")
            look.currentIndexChanged.connect(lambda _i, ev=ev, c=look: self._set_look(ev, c.currentData()))
            h.addWidget(look)
            pv = QPushButton("Preview")
            pv.setObjectName("secondaryBtn")
            pv.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            pv.clicked.connect(lambda _=False, c=look, e=ev: self.preview_requested.emit(
                c.currentData() if e["variants"] else f"event:{e['id']}", ""))
            pv.setToolTip("See this event's full theme")
            h.addWidget(pv)
            if not ev["variants"]:          # hide only once parented: never flashes as its own window
                look.hide()                 # (one generated look - Preview still shows it)
            lay.addWidget(fr)
            self.event_rows[ev["id"]] = (lvl, look)
        for live in events.LIVE:
            fr = QFrame()
            fr.setObjectName("eventRow")
            h = QHBoxLayout(fr)
            h.setContentsMargins(12, 8, 12, 8)
            name = QLabel(f"{live['emoji']}  <b>{live['name']}</b>  <span style='color:#8c93ad'>{live['about']}</span>")
            name.setObjectName("settingsValueText")
            name.setWordWrap(True)
            h.addWidget(name, 1)
            lvl = QComboBox()
            for k, label in events.INTENSITIES.items():
                lvl.addItem(label, k)
            lvl.setCurrentIndex(max(0, lvl.findData(events.setting(live["id"]))))
            lvl.setFixedWidth(220)
            lvl.currentIndexChanged.connect(lambda _i, ev=live, c=lvl: self._set_level(ev, c.currentData()))
            h.addWidget(lvl)
            lay.addWidget(fr)
        self.ask = QCheckBox("Ask me first instead of applying event themes automatically")
        self.ask.setChecked(events.ask_first())
        self.ask.toggled.connect(lambda on: (events.set_ask_first(on), self._events_changed()))
        lay.addWidget(self.ask)

    def _events_changed(self):
        ThemeManager.get().reapply()
        self._refresh()

    def _set_level(self, ev, level):
        from core import events
        events.set_setting(ev["id"], level)
        tm = ThemeManager.get()
        if getattr(tm, "event", None) is not None and tm.event["id"] == ev["id"]:
            events.set_choice(ev, "kept")         # your setting now decides (and no banner again)
        self._events_changed()

    def _set_look(self, ev, vid):
        from core import events
        events.set_variant(ev, vid)
        self._events_changed()

    def _bring_back(self, ev, btn):
        from core import events
        events.set_choice(ev, "kept")
        btn.setEnabled(False)
        btn.setText("Back on")
        self._events_changed()

    def _decor_changed(self):
        tm = ThemeManager.get()
        tm.changed.emit(tm.theme)

    def _set_motion(self, key: str):
        from core.app_settings import app_settings
        app_settings().setValue("motion", key)
        for k, b in self.motion_btns.items():
            b.setChecked(k == key)
        self._decor_changed()

    def _set_follow(self, on: bool):
        from core.app_settings import app_settings
        app_settings().setValue("motion_follow_windows", "true" if on else "false")
        self._decor_changed()

    def _set_mascot(self, on: bool):
        from core.app_settings import app_settings
        app_settings().setValue("mascot", "true" if on else "false")
        self._decor_changed()

    def _set_scale(self):
        v = self.slider.value() / 100
        if abs(v - self.scale) < 0.001:
            return
        self.scale = v
        self._apply()
