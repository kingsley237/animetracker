"""
Miroku - rich notification banner.
"""
from __future__ import annotations

from typing import Dict, List

from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame


class NotificationBanner(QFrame):
    open_anime = pyqtSignal(int)
    mark_watched = pyqtSignal(int, int)
    move_to_watching = pyqtSignal(int)
    set_status = pyqtSignal(int, str)
    remind_later = pyqtSignal(int)
    dismissed = pyqtSignal(int)
    play_trailer = pyqtSignal(str, str, str)   # trailer id, site, title
    open_doctor = pyqtSignal()

    _ACCENTS = {
        "episode_aired": ("#fbbf24", "#201804"),
        "planned_started": ("#34d399", "#071f17"),
        "planned_ended": ("#9da5c0", "#151821"),
        "upcoming_date": ("#a594f9", "#15102c"),
        "upcoming_trailer": ("#38bdf8", "#071826"),
        "upcoming_episodes": ("#a594f9", "#15102c"),
        "movie_theaters": ("#fbbf24", "#201804"),
        "movie_streaming": ("#34d399", "#071f17"),
        "movie_digital": ("#34d399", "#071f17"),
        "tv_new_episodes": ("#38bdf8", "#04172a"),
        "tv_new_season": ("#38bdf8", "#04172a"),
        "tv_premiere_date": ("#7dd3fc", "#04172a"),
        "movie_digital_date": ("#fbbf24", "#201804"),
        "new_season": ("#f87171", "#240909"),
        "auto_completed": ("#34d399", "#071f17"),
        "auto_planned": ("#9da5c0", "#151821"),
        "incomplete_completion": ("#fbbf24", "#201804"),
        "data_health": ("#f472b6", "#2a0a1c"),
        "app_error": ("#f87171", "#240909"),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue: List[Dict] = []
        self._current: Dict | None = None
        self._queued_ids: set[int] = set()
        self._paused_for_detail = False
        self.setObjectName("richNotification")
        self.setFixedWidth(420)
        self.setMinimumHeight(120)
        self.setStyleSheet(
            "QFrame#richNotification{background:#0a0c10;border:1px solid #252a40;"
            "border-radius:10px;}"
        )
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(16, 14, 16, 14)
        self._root.setSpacing(10)
        self.hide()

    def show_notifications(self, notifications: List[Dict]):
        if not notifications:
            return
        for notification in notifications:
            nid = notification.get("id")
            if nid is None:
                continue
            current_id = self._current.get("id") if self._current else None
            if nid == current_id or nid in self._queued_ids:
                continue
            self._queue.append(notification)
            self._queued_ids.add(nid)
        if not self.isVisible() and not self._paused_for_detail:
            self._show_next()

    def clear_if_idle(self):
        if self._current is None and not self._queue:
            self.hide()

    def pause_for_detail(self):
        """Hide notifications while the detail drawer is open."""
        self._paused_for_detail = True
        self.hide()

    def resume_after_detail(self):
        """Resume queued notifications after the detail drawer closes."""
        self._paused_for_detail = False
        if self._queue and not self.isVisible():
            self._show_next()

    def _show_next(self):
        if self._paused_for_detail:
            return
        self._clear()
        if not self._queue:
            self._current = None
            self.hide()
            return
        self._current = self._queue.pop(0)
        self._queued_ids.discard(self._current.get("id"))
        self._build(self._current)
        self._fit_to_content()
        self._reposition()
        self.show()
        self.raise_()

    def _clear(self):
        while self._root.count():
            item = self._root.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def _build(self, item: Dict):
        kind = item.get("kind", "")
        accent, bg = self._ACCENTS.get(kind, ("#a594f9", "#15102c"))

        top = QHBoxLayout()
        badge = QLabel(self._kind_label(kind))
        badge.setStyleSheet(
            f"font-size:10px;font-weight:700;color:{accent};"
            f"background:{bg};border-radius:7px;padding:3px 8px;"
        )
        top.addWidget(badge)
        top.addStretch()
        close = QPushButton("x")
        close.setObjectName("iconBtn")
        close.setFixedSize(26, 26)
        close.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        close.clicked.connect(self._dismiss_current)
        top.addWidget(close)
        self._root.addLayout(top)

        title = QLabel(item.get("title", "Notification"))
        title.setStyleSheet("font-size:16px;font-weight:700;color:#f0f1f5;")
        title.setWordWrap(True)
        self._root.addWidget(title)

        message = QLabel(item.get("message", ""))
        message.setStyleSheet("font-size:12px;color:#9da5c0;line-height:1.5;")
        message.setWordWrap(True)
        self._root.addWidget(message)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        for label, callback, primary in self._actions_for(item):
            btn = QPushButton(label)
            btn.setObjectName("primaryBtn" if primary else "secondaryBtn")
            btn.setMinimumHeight(34)
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.clicked.connect(callback)
            actions.addWidget(btn)
        self._root.addLayout(actions)

    def _fit_to_content(self):
        self._root.activate()
        hint = self.sizeHint()
        self.setFixedSize(420, max(150, hint.height()))
        QTimer.singleShot(0, self._reposition)

    def _actions_for(self, item: Dict):
        nid = item["id"]
        aid = item.get("anime_id") or 0
        payload = item.get("payload") or {}
        kind = item.get("kind")
        actions = []

        if kind in ("data_health", "app_error"):
            actions.append(("🩺  Open Data Doctor", lambda: self._doctor(nid), True))
            actions.append(("Later", lambda: self._remind(nid), False))
            actions.append(("Dismiss", lambda: self._dismiss(nid), False))
            return actions
        if kind == "episode_aired":
            episode = int(payload.get("episode") or 0)
            actions.append(("Mark Watched", lambda: self._mark_watched(aid, episode), True))
            actions.append(("Open", lambda: self._open(aid), False))
        elif kind in ("planned_started", "tv_season_out"):
            actions.append(("▶  Start watching", lambda: self._move_to_watching(aid), True))
            actions.append(("Open", lambda: self._open(aid), False))
        elif kind == "tv_new_season" and payload.get("moved"):
            actions.append(("Open", lambda: self._open(aid), True))
            actions.append(("Keep in Completed", lambda: self._set_status(nid, aid, "completed"), False))
        elif kind == "upcoming_trailer" and payload.get("trailer_id"):
            actions.append(("▶  Watch Trailer", lambda: self._play(payload), True))
            actions.append(("Open", lambda: self._open(aid), False))
        else:
            actions.append(("View", lambda: self._open(aid), True))

        actions.append(("Later", lambda: self._remind(nid), False))
        actions.append(("Dismiss", lambda: self._dismiss(nid), False))
        return actions

    def _set_status(self, nid: int, aid: int, status: str):
        self.set_status.emit(aid, status)
        self._dismiss(nid)

    def _kind_label(self, kind: str) -> str:
        return {
            "episode_aired": "NEW EPISODE",
            "planned_started": "NOW AIRING",
            "planned_ended": "STATUS CHANGE",
            "upcoming_date": "RELEASE DATE",
            "upcoming_trailer": "NEW TRAILER",
            "upcoming_episodes": "EPISODES",
            "movie_theaters": "IN THEATERS",
            "movie_streaming": "NOW STREAMING",
            "movie_digital": "OUT IN HD",
            "tv_new_episodes": "NEW EPISODE",
            "tv_new_season": "NEW SEASON",
            "tv_season_out": "SEASON PREMIERE",
            "tv_premiere_date": "PREMIERE DATE",
            "movie_digital_date": "HD DATE",
            "new_season": "NEW SEASON",
            "auto_completed": "COMPLETED",
            "auto_planned": "MOVED TO PLANNED",
            "incomplete_completion": "UNFINISHED",
            "data_health": "DATA DOCTOR",
            "app_error": "SOMETHING WENT WRONG",
        }.get(kind, "RAIKŌ")

    def _doctor(self, nid: int):
        self.dismissed.emit(nid)
        self.open_doctor.emit()
        self._dismiss_current()

    def _open(self, anime_id: int):
        self.open_anime.emit(anime_id)
        self._dismiss_current()

    def _play(self, payload: Dict):
        self.play_trailer.emit(
            str(payload.get("trailer_id") or ""),
            str(payload.get("trailer_site") or "youtube"),
            str(payload.get("anime_title") or ""),
        )
        self._dismiss_current()

    def _mark_watched(self, anime_id: int, episode: int):
        self.mark_watched.emit(anime_id, episode)
        self._dismiss_current()

    def _move_to_watching(self, anime_id: int):
        self.move_to_watching.emit(anime_id)
        self._dismiss_current()

    def _remind(self, notification_id: int):
        self.remind_later.emit(notification_id)
        if not self._paused_for_detail:
            self._show_next()

    def _dismiss(self, notification_id: int):
        self.dismissed.emit(notification_id)
        if not self._paused_for_detail:
            self._show_next()

    def _dismiss_current(self):
        if self._current:
            self.dismissed.emit(self._current["id"])
        if not self._paused_for_detail:
            self._show_next()

    def _reposition(self):
        parent = self.parentWidget()
        if not parent:
            return
        margin = 18
        self.move(
            parent.width() - self.width() - margin,
            margin,
        )
