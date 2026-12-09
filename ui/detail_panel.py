"""
Miroku — Detail Panel
Fixed:
  - Episodes only shown up to last aired (next_episode_num - 1)
  - Cannot rate an episode that hasn't aired yet
  - Per-episode rating + overall anime rating
  - Synopsis/meta fetched from AniList if missing (imported anime)
  - Status change emits signal immediately (real-time card update)
"""
import re
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,
    QFrame, QPushButton, QSizePolicy, QMessageBox, QDialog,
    QTextEdit, QDialogButtonBox,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap, QColor, QPainter, QPainterPath, QCursor, QFont
from ui.theme import QColor  # noqa: E402,F811  (theme-aware colours)

from core.database import DatabaseManager

RATING_LABELS = {
    1: "Terrible",
    2: "Bad",
    3: "Fair",
    4: "Good",
    5: "Great",
    6: "Masterpiece",
}

WATCH_STATUS_LABELS = {
    "watching": "Watching",
    "completed": "Completed",
    "planned": "Plan to Watch",
    "dropped": "Dropped",
}

def _strip_html(txt: str) -> str:
    return re.sub(r"<[^>]+>", "", txt or "")

def _score_color(s: float) -> str:
    if s >= 8: return "#a594f9"
    if s >= 6: return "#34d399"
    if s >= 4: return "#fbbf24"
    return "#f87171"


class DetailPanel(QWidget):
    episode_changed       = pyqtSignal(int)   # anime_id — card + stats strip refresh
    stats_changed         = pyqtSignal()      # status changed → stats strip
    watch_status_changed  = pyqtSignal(int, str)  # anime_id, new watch_status
    anime_dropped    = pyqtSignal(int)
    anime_deleted    = pyqtSignal(int)
    close_requested  = pyqtSignal()
    links_changed    = pyqtSignal()
    archive_changed  = pyqtSignal(int)
    open_sequel      = pyqtSignal(int)
    dropped_restored = pyqtSignal(int, str)
    dropped_removed  = pyqtSignal()
    rewatch_changed  = pyqtSignal(int)
    movie_changed    = pyqtSignal(int)
    hall_changed     = pyqtSignal()

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self._anime: Optional[Dict] = None
        self._ep_rows: Dict[int, "_EpRow"] = {}
        self.setObjectName("detailPanel")
        self.setFixedWidth(390)
        self._build_ui()

    # ── build ──────────────────────────────────────────────────────────────────

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(14, 12, 14, 10)
        top_bar.setSpacing(8)

        panel_title = QLabel("Details")
        panel_title.setObjectName("detailPanelTitle")
        top_bar.addWidget(panel_title)
        top_bar.addStretch()

        x = QPushButton("X")
        x.setObjectName("iconBtn")
        x.setFixedSize(28, 28)
        x.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        x.clicked.connect(self.close_requested.emit)
        top_bar.addWidget(x)
        outer.addLayout(top_bar)

        # Content is pinned to the visible width: nothing scrolls sideways.
        from ui.layout_helpers import FitWidthScroll, FlowLayout
        scroll = FitWidthScroll()
        self._scroll = scroll

        body = QWidget()
        self._lay = QVBoxLayout(body)
        self._lay.setContentsMargins(14, 0, 14, 18)
        self._lay.setSpacing(12)

        # Banner
        self.banner_lbl = QLabel()
        self.banner_lbl.setObjectName("detailHeroBanner")
        self.banner_lbl.setFixedHeight(132)
        self.banner_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lay.addWidget(self.banner_lbl)

        # Cover + title
        hdr = QFrame()
        hdr.setObjectName("detailSummaryCard")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(14, 14, 14, 14)
        hl.setSpacing(12)

        self.cover_lbl = QLabel()
        self.cover_lbl.setObjectName("detailCover")
        self.cover_lbl.setFixedSize(88, 128)
        self.cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(self.cover_lbl)

        tb = QVBoxLayout()
        tb.setSpacing(5)
        tb.setContentsMargins(0, 0, 0, 0)

        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("detailTitle")
        self.title_lbl.setWordWrap(True)
        tb.addWidget(self.title_lbl)

        self.eng_lbl = QLabel()
        self.eng_lbl.setObjectName("detailEngTitle")
        self.eng_lbl.setWordWrap(True)
        tb.addWidget(self.eng_lbl)

        self.studio_lbl = QLabel()
        self.studio_lbl.setObjectName("detailStudio")
        self.studio_lbl.setWordWrap(True)
        tb.addWidget(self.studio_lbl)

        tb.addSpacing(6)

        metrics = QHBoxLayout()
        metrics.setSpacing(10)

        score_box = QFrame()
        score_box.setObjectName("detailMetricBox")
        sc_col = QVBoxLayout(score_box)
        sc_col.setContentsMargins(10, 8, 10, 8)
        sc_col.setSpacing(0)
        self.score_lbl = QLabel("–")
        self.score_lbl.setObjectName("detailScore")
        self.score_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sc_col.addWidget(self.score_lbl)
        sl = QLabel("SCORE")
        sl.setObjectName("detailScoreLabel")
        sl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sc_col.addWidget(sl)
        metrics.addWidget(score_box)

        self.meta_lbl = QLabel()
        self.meta_lbl.setObjectName("detailMeta")
        self.meta_lbl.setWordWrap(True)
        metrics.addWidget(self.meta_lbl, stretch=1)
        tb.addLayout(metrics)

        hl.addLayout(tb, stretch=1)
        self._lay.addWidget(hdr)

        # Hall of Fame: rank badge, or an offer to induct a finished title
        self.hof_btn = QPushButton("★  Hall of Fame")
        self.hof_btn.setObjectName("hofBtn")
        self.hof_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.hof_btn.clicked.connect(self._hall_action)
        self.hof_btn.hide()
        self._lay.addWidget(self.hof_btn)

        # Status: Watchlist / Watching / Finished / Dropped, only moves that make sense
        from ui.status_switcher import StatusSwitcher
        self.status_switch = StatusSwitcher()
        self.status_switch.requested.connect(self._switch_status)
        self._lay.addWidget(self.status_switch)
        # Quick links up top: "▶ Watch Ep 7 · Telegram" (not buried at the bottom)
        from ui.watch_now import WatchNow
        self.watch_now = WatchNow(self.db)
        self._lay.addWidget(self.watch_now)
        for sig in (self.episode_changed, self.movie_changed, self.links_changed, self.watch_status_changed):
            sig.connect(self.watch_now.refresh)

        # Progress info — last watched + next airing (clear, separate lines)
        self.progress_info_lbl = QLabel()
        self.progress_info_lbl.setObjectName("detailProgressCard")
        self.progress_info_lbl.setWordWrap(True)
        self.progress_info_lbl.setVisible(False)
        self._lay.addWidget(self.progress_info_lbl)

        # Watching: the Kinema layout (up next, progress, episodes, trailers)
        from ui.anime_watch import AnimeWatchSection
        self.watch_section = AnimeWatchSection(self.db)
        self.watch_section.changed.connect(self._on_watch_section_changed)
        self.watch_section.status_requested.connect(self._set_status_from_section)
        self.watch_section.drop_requested.connect(self._drop)
        self.watch_section.export_requested.connect(self._export_ratings)
        self.watch_section.setVisible(False)
        self._lay.addWidget(self.watch_section)

        # Plan-to-Watch: release countdown + trailer (hidden otherwise)
        from ui.planned_details import PlannedTop, PlannedBottom
        self.planned_top = PlannedTop()
        self.planned_top.move_to_watching.connect(self._planned_move_to_watching)
        self.planned_top.setVisible(False)
        self._lay.addWidget(self.planned_top)

        # Completed: finished / verdict / journey / season curve
        from ui.completed_details import CompletedTop, CompletedBottom
        self.completed_top = CompletedTop(self.db)
        self.completed_top.rated.connect(lambda aid: self.stats_changed.emit())
        self.completed_top.rewatch_changed.connect(self.rewatch_changed.emit)
        self.completed_top.setVisible(False)
        self._lay.addWidget(self.completed_top)

        # Dropped: where you stopped / why / since you left / decide
        from ui.dropped_details import DroppedSection
        self.dropped_section = DroppedSection(self.db)
        self.dropped_section.restored.connect(self.dropped_restored.emit)
        self.dropped_section.removed.connect(self.dropped_removed.emit)
        self.dropped_section.setVisible(False)
        self._lay.addWidget(self.dropped_section)

        # Kinema: movies
        from ui.movie_details import MovieSection
        self.movie_section = MovieSection(self.db)
        self.movie_section.changed.connect(self.movie_changed.emit)
        self.movie_section.setVisible(False)
        self._lay.addWidget(self.movie_section)
        from ui.tv_details import TVSection
        self.tv_section = TVSection(self.db)
        self.tv_section.changed.connect(self.movie_changed.emit)
        self.tv_section.changed.connect(lambda _id: self._refresh_status())
        self.tv_section.setVisible(False)
        self._lay.addWidget(self.tv_section)

        # Genres
        self.genres_w = QWidget()
        self.genres_l = FlowLayout(self.genres_w, h_spacing=6, v_spacing=6)
        self._lay.addWidget(self.genres_w)

        # Synopsis
        synopsis_card = self._detail_card("Synopsis")
        synopsis_lay = synopsis_card.layout()
        self.synopsis_lbl = QLabel()
        self.synopsis_lbl.setObjectName("detailSynopsis")
        self.synopsis_lbl.setWordWrap(True)
        self.synopsis_lbl.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        synopsis_lay.addWidget(self.synopsis_lbl)
        self._lay.addWidget(synopsis_card)

        # Plan-to-Watch: facts + characters (hidden otherwise)
        self.planned_bottom = PlannedBottom()
        self.planned_bottom.setVisible(False)
        self._lay.addWidget(self.planned_bottom)

        # Completed: what's next / themes
        self.completed_bottom = CompletedBottom(self.db)
        self.completed_bottom.open_sequel.connect(self.open_sequel.emit)
        self.completed_bottom.setVisible(False)
        self._lay.addWidget(self.completed_bottom)

        # Quick links (streaming, Telegram, etc.)
        links_card = self._detail_card("Quick links")
        self._links_card = links_card
        from ui.anime_links import LinksManagerWidget
        self.links_manager = LinksManagerWidget(self.db)
        self.links_manager.links_changed.connect(self.links_changed.emit)
        links_card.layout().addWidget(self.links_manager)
        self._lay.addWidget(links_card)

        # Status actions
        actions_card = self._detail_card("Actions")
        arl_host = QWidget()
        arl = FlowLayout(arl_host, h_spacing=8, v_spacing=8)
        self._actions_card = actions_card

        self.status_btn = QPushButton("Watching")
        self.status_btn.setObjectName("secondaryBtn")
        self.status_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.status_btn.clicked.connect(self._cycle_status)
        arl.addWidget(self.status_btn)

        self.archive_btn = QPushButton("Archive")
        self.archive_btn.setObjectName("secondaryBtn")
        self.archive_btn.setToolTip(
            "Hide from the Completed list. Stays in search.")
        self.archive_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.archive_btn.clicked.connect(self._toggle_archive)
        arl.addWidget(self.archive_btn)

        drop_btn = QPushButton("Drop")
        self.drop_btn = drop_btn
        drop_btn.setObjectName("dangerBtn")
        drop_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        drop_btn.clicked.connect(self._drop)
        arl.addWidget(drop_btn)

        del_btn = QPushButton("Delete")
        del_btn.setObjectName("dangerBtn")
        del_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        del_btn.clicked.connect(self._delete)
        arl.addWidget(del_btn)
        actions_card.layout().addWidget(arl_host)
        self._lay.addWidget(actions_card)

        # Overall rating
        rating_card = self._detail_card("Overall rating")
        self.overall_rating = _RatingWidget(self.db, overall=True)
        self.overall_rating.rated.connect(self._on_overall_rated)
        rating_card.layout().addWidget(self.overall_rating)
        self._lay.addWidget(rating_card)
        self._rating_card = rating_card

        # Episodes
        episodes_card = self._detail_card("")
        episodes_lay = episodes_card.layout()
        ep_hdr = QHBoxLayout()
        ep_hdr.setContentsMargins(0, 0, 0, 0)
        ep_hdr.addWidget(self._section_label("Episodes"))
        ep_hdr.addStretch()
        self.mark_all_btn = QPushButton("Mark watched")
        self.mark_all_btn.setObjectName("secondaryBtn")
        self.mark_all_btn.setStyleSheet(
            self.mark_all_btn.styleSheet() + "font-size:11px;padding:4px 10px;"
        )
        self.mark_all_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.mark_all_btn.clicked.connect(self._mark_all)
        ep_hdr.addWidget(self.mark_all_btn)

        self.export_btn = QPushButton("Export ratings")
        self.export_btn.setObjectName("secondaryBtn")
        self.export_btn.setStyleSheet(
            self.export_btn.styleSheet() + "font-size:11px;padding:4px 10px;"
        )
        self.export_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.export_btn.setVisible(False)
        self.export_btn.clicked.connect(self._export_ratings)
        ep_hdr.addWidget(self.export_btn)

        self.ep_toggle_btn = QPushButton("Show ▾")
        self.ep_toggle_btn.setObjectName("secondaryBtn")
        self.ep_toggle_btn.setStyleSheet(
            self.ep_toggle_btn.styleSheet() + "font-size:11px;padding:4px 10px;"
        )
        self.ep_toggle_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.ep_toggle_btn.setVisible(False)
        self.ep_toggle_btn.clicked.connect(self._toggle_episodes)
        ep_hdr.addWidget(self.ep_toggle_btn)
        episodes_lay.addLayout(ep_hdr)

        # Episode list container
        self.ep_container = QWidget()
        self.ep_vbox = QVBoxLayout(self.ep_container)
        self.ep_vbox.setContentsMargins(0, 0, 0, 0)
        self.ep_vbox.setSpacing(5)
        episodes_lay.addWidget(self.ep_container)
        self._lay.addWidget(episodes_card)
        self._episodes_card = episodes_card
        self._lay.addStretch()

        scroll.setWidget(body)
        outer.addWidget(scroll)

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("detailSectionLabel")
        return lbl

    def _detail_card(self, title: str) -> QFrame:
        card = QFrame()
        card.setObjectName("detailCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        if title:
            lay.addWidget(self._section_label(title))
        return card

    # ── load ───────────────────────────────────────────────────────────────────

    def load_anime(self, anime: Dict):
        self._anime = anime
        aid = anime["id"]
        self._refresh_hall()
        self._refresh_status()
        self.watch_now.load(anime)

        self.title_lbl.setText(anime.get("romaji_title", ""))
        eng = anime.get("english_title", "")
        show_eng = bool(eng and eng != anime.get("romaji_title"))
        self.eng_lbl.setText(eng if show_eng else "")
        self.eng_lbl.setVisible(show_eng)

        studios = anime.get("studios") or []
        self.studio_lbl.setText(", ".join(studios) if studios else "")

        sc = anime.get("average_score")
        if sc:
            self.score_lbl.setText(f"{sc/10:.1f}")
            self.score_lbl.setStyleSheet(
                f"font-size:22px;font-weight:700;color:{_score_color(sc/10)};"
            )
        else:
            self.score_lbl.setText("–")
            self.score_lbl.setStyleSheet("")

        total  = anime.get("total_episodes") or 0
        season = (anime.get("season") or "").title()
        year   = anime.get("season_year") or ""
        api_status = (anime.get("status") or "").upper()
        status_display = api_status.replace("_", " ").title()

        # Episode progress line
        next_ep    = anime.get("next_episode_num")
        next_ep_at = anime.get("next_episode_at")
        watched    = self.db.get_watched_count(anime["id"]) if anime.get("id") and anime["id"] > 0 else 0

        if total and api_status in ("FINISHED", "CANCELLED"):
            aired = total
        elif next_ep and next_ep > 1:
            aired = next_ep - 1
        else:
            aired = 0

        meta_parts = []
        if season or year:
            meta_parts.append(f"{season} {year}".strip())
        if anime.get("media_type") == "movie":
            meta_parts = []
            if anime.get("duration"):
                h, m = divmod(int(anime["duration"]), 60)
                meta_parts.append(f"{h}h {m:02d}m" if h else f"{m}m")
            if anime.get("start_date"):
                meta_parts.append(anime["start_date"])
            meta_parts.append("Coming soon" if api_status == "NOT_YET_RELEASED" else "Movie")
        elif anime.get("media_type") == "tv":
            meta_parts = []
            n_seasons = len(self.db.get_tv_seasons(anime["id"])) if anime.get("id", 0) > 0 else 0
            if n_seasons:
                meta_parts.append(f"{n_seasons} season{'s' if n_seasons != 1 else ''}")
            if anime.get("season_year"):
                meta_parts.append(str(anime["season_year"]))
            meta_parts.append({"RELEASING": "Returning series", "FINISHED": "Ended",
                               "CANCELLED": "Cancelled", "NOT_YET_RELEASED": "Coming soon"}
                              .get(api_status, "TV"))
        else:
            if total and anime.get("watch_status") != "dropped":
                meta_parts.append(f"{total} episodes total")
            if status_display:
                meta_parts.append(status_display)
        self.meta_lbl.setText("  ·  ".join(meta_parts))

        # ── Progress block — clear, unambiguous ──────────────────────
        # Show: last watched ep + next airing ep separately
        detail_ws = anime.get("watch_status", "watching")
        is_incomplete_completion = detail_ws == "completed" and total and watched < total

        prog_lines = []
        if is_incomplete_completion:
            prog_lines.append(
                f"⚠ Marked Completed but {total - watched} episode(s) unwatched "
                f"({watched}/{total})"
            )
        elif watched > 0:
            prog_lines.append(f"Last watched: Episode {watched}")
        elif aired > 0:
            prog_lines.append("Not started yet")

        if next_ep and next_ep_at and api_status not in ("FINISHED", "CANCELLED"):
            from datetime import datetime, timezone
            now_ts = int(datetime.now(timezone.utc).timestamp())
            secs   = next_ep_at - now_ts
            if secs <= 0:
                prog_lines.append(f"Episode {next_ep - 1} just aired")
            else:
                d, rem = divmod(secs, 86400)
                h, rem = divmod(rem, 3600)
                m      = rem // 60
                if d > 0:
                    time_str = f"{d}d {h}h {m}m"
                elif h > 0:
                    time_str = f"{h}h {m}m"
                else:
                    time_str = f"{m}m"
                prog_lines.append(f"Episode {next_ep} airs in {time_str}")
        elif api_status in ("FINISHED", "CANCELLED"):
            prog_lines.append(f"Finished airing ({total or '?'} eps total)")

        if prog_lines:
            self.progress_info_lbl.setText("\n".join(prog_lines))
            self.progress_info_lbl.setVisible(True)
            if is_incomplete_completion:
                self.progress_info_lbl.setStyleSheet(
                    "background-color:#1f1a0a;border:1px solid #fbbf24;"
                    "border-radius:8px;color:#fde68a;font-size:12px;"
                    "line-height:1.7;padding:10px 14px;font-weight:600;"
                )
            else:
                self.progress_info_lbl.setStyleSheet("")
        else:
            self.progress_info_lbl.setVisible(False)

        # Genres
        self.genres_l.clear()
        for g in (anime.get("genres") or [])[:6]:
            chip = QLabel(g)
            chip.setObjectName("genreChip")
            self.genres_l.addWidget(chip)
        self.genres_w.setVisible(bool(anime.get("genres")))

        # Synopsis — if empty, fetch from AniList in background
        desc = _strip_html(anime.get("description") or "")
        if not desc and anime.get("anilist_id"):
            self.synopsis_lbl.setText("Loading synopsis…")
            self._fetch_missing_meta(anime)
        else:
            synopsis = desc[:500] + ("…" if len(desc) > 500 else "")
            self.synopsis_lbl.setText(synopsis or "No synopsis available.")

        ws = anime.get("watch_status", "watching")
        self.status_btn.setText(WATCH_STATUS_LABELS.get(ws, ws.title()))

        # Overall rating
        self.overall_rating.load(aid, episode_num=0)

        # Episode list
        self._build_episodes(anime)

        if anime.get("id", 0) > 0:
            self.links_manager.load(anime["id"])
        else:
            self.links_manager.load(-1)

        self._apply_mode(anime)

    # ── Plan-to-Watch mode ─────────────────────────────────────────────────────

    def _toggle_archive(self):
        a = self._anime
        if not a or a.get("id", 0) <= 0 or a.get("watch_status") != "completed":
            return
        new = not bool(a.get("archived"))
        self.db.set_archived([a["id"]], new)
        a["archived"] = 1 if new else 0
        self.archive_btn.setText("Unarchive" if new else "Archive")
        self.archive_changed.emit(a["id"])
        from ui.toast import Toast
        Toast.show(self.window(),
                   f"'{a.get('romaji_title', 'Anime')}' "
                   + ("archived. Find it under Completed > Archived." if new
                      else "is back in your Completed list."),
                   kind="success")

    def _apply_mode(self, anime: Dict):
        """Planned anime get release/trailer/facts/cast instead of the
        episode tracker and rating, which mean nothing before you start."""
        ws = anime.get("watch_status")
        movie = anime.get("media_type") == "movie"
        tv = anime.get("media_type") == "tv"
        self.movie_section.setVisible(movie)
        self.tv_section.setVisible(tv)
        watching_anime = not (movie or tv) and ws == "watching" and anime.get("id", 0) > 0
        self.watch_section.setVisible(watching_anime)
        if not watching_anime:
            self.watch_section.stop()
        # the status switcher at the top replaces these
        self.status_btn.setVisible(False)
        self.drop_btn.setVisible(False)
        if tv:
            self.movie_section.stop()
            self.archive_btn.setVisible(ws == "completed")
            self.archive_btn.setText("Unarchive" if anime.get("archived") else "Archive")
            self._actions_card.setVisible(True)
            self._links_card.setVisible(True)
            for w in (self.planned_top, self.planned_bottom, self.completed_top,
                      self.completed_bottom, self.dropped_section, self._rating_card,
                      self._episodes_card, self.progress_info_lbl):
                w.setVisible(False)
            self.planned_top.stop()
            self.tv_section.load(anime, keep_season=True)
            return
        self.tv_section.stop()
        if movie:
            self.archive_btn.setVisible(ws == "completed")
            self.archive_btn.setText("Unarchive" if anime.get("archived") else "Archive")
            self._actions_card.setVisible(True)
            self._links_card.setVisible(True)
            for w in (self.planned_top, self.planned_bottom, self.completed_top,
                      self.completed_bottom, self.dropped_section, self._rating_card,
                      self._episodes_card, self.progress_info_lbl):
                w.setVisible(False)
            self.planned_top.stop()
            self.movie_section.load(anime)
            return
        self.movie_section.stop()
        planned = ws == "planned"
        completed = ws == "completed" and anime.get("id", 0) > 0
        dropped = ws == "dropped"
        self.dropped_section.setVisible(dropped)
        self._actions_card.setVisible(not dropped)
        self._links_card.setVisible(not dropped)
        if dropped:
            self._rating_card.setVisible(False)
            self._episodes_card.setVisible(False)
            self.progress_info_lbl.setVisible(False)
            for w in (self.planned_top, self.planned_bottom,
                      self.completed_top, self.completed_bottom):
                w.setVisible(False)
            self.planned_top.stop()
            self.dropped_section.load(anime)
            return
        self.archive_btn.setVisible(completed)
        self.archive_btn.setText("Unarchive" if anime.get("archived") else "Archive")
        if watching_anime:
            # Kinema layout: status + episodes live in the watch section;
            # facts & characters below like every other library.
            for w in (self.planned_top, self.completed_top, self.completed_bottom,
                      self._episodes_card, self.progress_info_lbl, self.status_btn):
                w.setVisible(False)
            self.planned_top.stop()
            self.drop_btn.setVisible(False)
            self._rating_card.setVisible(True)
            self.planned_bottom.setVisible(True)
            self.planned_bottom.load(anime)
            self.watch_section.load(anime, keep_block=True)
            return
        self.planned_top.setVisible(planned)
        self.planned_bottom.setVisible(planned)
        self.completed_top.setVisible(completed)
        self.completed_bottom.setVisible(completed)
        # Completed has its own verdict card with the rating in it
        self._rating_card.setVisible(not planned and not completed)
        self._episodes_card.setVisible(not planned)
        # Completed: the episode list is reference material - folded away
        self.ep_toggle_btn.setVisible(completed)
        self.ep_container.setVisible(not completed)
        self.mark_all_btn.setVisible(not completed)
        self.ep_toggle_btn.setText("Show ▾")
        if planned:
            self.progress_info_lbl.setVisible(False)
            self.planned_top.load(anime)
            self.planned_bottom.load(anime)
        else:
            self.planned_top.stop()
        if completed:
            total = anime.get("total_episodes") or 0
            watched = self.db.get_watched_count(anime["id"])
            # keep the amber "unwatched episodes" warning, drop the rest
            if not (total and watched < total):
                self.progress_info_lbl.setVisible(False)
            self.completed_top.load(anime)
            self.completed_bottom.load(anime)

    def _on_watch_section_changed(self, aid: int):
        self.overall_rating.refresh_average(self.db.get_overall_rating(aid))
        self.episode_changed.emit(aid)

    def _set_status_from_section(self, new: str):
        """Watching -> Completed (finished shows) or Plan to Watch."""
        if not self._anime:
            return
        aid = self._anime["id"]
        if new == "planned":
            watched = self.db.get_watched_count(aid)
            if watched and QMessageBox.question(
                    self, "Move to Plan to Watch?",
                    f"You have already watched {watched} episode(s).\n"
                    "Move this to Plan to Watch anyway? You can move it back any time.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return
        self.db.update_anime(aid, {"watch_status": new})
        self._anime["watch_status"] = new
        self.watch_status_changed.emit(aid, new)
        if new == "completed":
            self._maybe_offer_induct(aid)
        else:
            self._refresh_hall()
        self.stats_changed.emit()
        self.load_anime(self.db.get_anime_by_id(aid) or self._anime)
        from ui.toast import Toast
        name = self._anime.get("romaji_title", "Anime")
        Toast.show(self.window(),
                   f"You finished '{name}'! How was it?" if new == "completed"
                   else f"'{name}' moved to Plan to Watch.", kind="success")

    def _toggle_episodes(self):
        show = not self.ep_container.isVisible()
        self.ep_container.setVisible(show)
        self.ep_toggle_btn.setText("Hide ▴" if show else "Show ▾")

    def refresh_from_db(self):
        """Re-render the open anime after a background metadata sync."""
        if not self._anime or self._anime.get("id", 0) <= 0:
            return
        fresh = self.db.get_anime_by_id(self._anime["id"])
        if fresh:
            self.load_anime(fresh)

    def _planned_move_to_watching(self, aid: int):
        if not self._anime or self._anime["id"] != aid:
            return
        from core.status_rules import respect_choice
        respect_choice(aid)
        self.db.update_anime(aid, {"watch_status": "watching"})
        self._anime["watch_status"] = "watching"
        self.watch_status_changed.emit(aid, "watching")
        self.stats_changed.emit()
        self.load_anime(self.db.get_anime_by_id(aid) or self._anime)
        from ui.toast import Toast
        Toast.show(self.window(),
                   f"'{self._anime.get('romaji_title', 'Anime')}' moved to Watching.",
                   kind="success")

    def _fetch_missing_meta(self, anime: Dict):
        """Fetch synopsis/studios/score from AniList for imported anime with no data."""
        from workers.workers import Worker, run_worker
        from core.api import get_anime_by_id

        def fetch():
            return get_anime_by_id(anime["anilist_id"])

        def on_done(media):
            if not media:
                self.synopsis_lbl.setText("No synopsis available.")
                return
            desc = _strip_html(media.get("description") or "")
            synopsis = desc[:500] + ("…" if len(desc) > 500 else "")
            self.synopsis_lbl.setText(synopsis or "No synopsis available.")

            # Persist to DB so we don't fetch again
            updates = {}
            if desc:
                updates["description"] = desc
            sc = media.get("averageScore")
            if sc:
                updates["average_score"] = sc
                self.score_lbl.setText(f"{sc/10:.1f}")
                self.score_lbl.setStyleSheet(
                    f"font-size:22px;font-weight:700;color:{_score_color(sc/10)};"
                )
            studios = [s["name"] for s in (media.get("studios", {}).get("nodes") or [])]
            if studios:
                updates["studios"] = studios
                self.studio_lbl.setText(", ".join(studios))
            eps = media.get("episodes")
            if eps:
                updates["total_episodes"] = eps
                # Rebuild episode list with correct count
                if self._anime and self._anime["id"] == anime["id"]:
                    self._anime["total_episodes"] = eps
                    self._build_episodes(self._anime)
            if updates:
                self.db.update_anime(anime["id"], updates)

        w = Worker(fetch)
        w.signals.result.connect(on_done)
        run_worker(w)

    def set_cover(self, path: str):
        if not path: return
        px = QPixmap(path)
        if px.isNull(): return
        target_w = self.cover_lbl.width() or 88
        target_h = self.cover_lbl.height() or 128
        sc = px.scaled(target_w, target_h,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation)
        x = (sc.width() - target_w) // 2
        y = (sc.height() - target_h) // 2
        cr = sc.copy(x, y, target_w, target_h)
        res = QPixmap(target_w, target_h)
        res.fill(QColor(0, 0, 0, 0))
        p = QPainter(res)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pa = QPainterPath()
        pa.addRoundedRect(0, 0, target_w, target_h, 8, 8)
        p.setClipPath(pa)
        p.drawPixmap(0, 0, cr)
        p.end()
        self.cover_lbl.setPixmap(res)

    def set_banner(self, path: str):
        if not path: return
        px = QPixmap(path)
        if px.isNull(): return
        w = self.banner_lbl.width() or 380
        h = self.banner_lbl.height() or 132
        sc = px.scaled(w, h,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation)
        x = (sc.width() - w) // 2
        self.banner_lbl.setPixmap(sc.copy(x, 0, w, h))
        self.banner_lbl.setVisible(True)

    def clear_images(self):
        """Reset cover and banner to placeholders. Call before loading a new anime."""
        # Cover placeholder — dark rounded rect
        placeholder = QPixmap(
            self.cover_lbl.width() or 88,
            self.cover_lbl.height() or 128,
        )
        placeholder.fill(QColor("#1a1d28"))
        self.cover_lbl.setPixmap(placeholder)
        # Banner placeholder — solid dark strip
        self.clear_banner()

    def clear_banner(self):
        """No banner art: collapse the strip instead of showing an empty
        block (set_banner shows it again when art arrives)."""
        self.banner_lbl.setPixmap(QPixmap())
        self.banner_lbl.setVisible(False)

    # ── Episode list ───────────────────────────────────────────────────────────

    def _build_episodes(self, anime: Dict):
        for i in reversed(range(self.ep_vbox.count())):
            w = self.ep_vbox.itemAt(i).widget()
            if w:
                w.hide()                 # never un-parent a visible widget (it flashes as a window)
                w.setParent(None)
                w.deleteLater()
        self._ep_rows.clear()
        self.export_btn.setVisible(False)

        aid      = anime["id"]
        total    = anime.get("total_episodes") or 0
        offset   = anime.get("episode_offset", 0)
        next_ep  = anime.get("next_episode_num")         # episode that will air next
        next_at  = anime.get("next_episode_at")          # UTC timestamp of next ep
        now_ts   = int(datetime.now(timezone.utc).timestamp())

        # How many episodes have actually aired?
        api_status = (anime.get("status") or "").upper()
        if total and (not next_ep or api_status in ("FINISHED", "CANCELLED")):
            # Finished / no next ep scheduled
            aired_count = total
        elif next_ep and next_ep > 1:
            # episodes 1 … (next_ep - 1) have aired
            aired_count = next_ep - 1
        else:
            aired_count = 0

        if aired_count == 0 and total == 0:
            lbl = QLabel("No episodes available yet.")
            lbl.setStyleSheet("font-size:12px;color:#4a5070;")
            self.ep_vbox.addWidget(lbl)
            return

        watched_data = {e["episode_num"]: e for e in self.db.get_episodes(aid)}
        ratings_data = {r["episode_num"]: r for r in self.db.get_ratings(aid)}
        self.export_btn.setVisible(any(
            ep_n > 0 and (r.get("score") or 0) > 0
            for ep_n, r in ratings_data.items()
        ))

        # Lock ALL episodes if anime hasn't aired yet
        api_status = (anime.get("status") or "").upper()
        is_unreleased = (api_status == "NOT_YET_RELEASED" or
                         anime.get("watch_status") == "planned" and not aired_count)

        show_count = min(aired_count, 60)
        for ep_n in range(1, show_count + 1):
            ep_data = watched_data.get(ep_n, {})
            ep_rating = ratings_data.get(ep_n)
            row = _EpRow(aid, ep_n, ep_n + offset, ep_data, ep_rating, self.db)
            row.changed.connect(self._on_ep_changed)
            if is_unreleased:
                row.set_locked(True)
            self.ep_vbox.addWidget(row)
            self._ep_rows[ep_n] = row

        if aired_count > 60:
            self.ep_vbox.addWidget(
                self._dim_label(f"+ {aired_count - 60} more aired episodes")
            )

        # Show upcoming (not yet aired) episodes as locked — only makes sense
        # for a show that's still actually releasing episodes. A finished/
        # cancelled show's stale next_episode_num equals its last aired
        # episode, which would otherwise get listed twice.
        if (next_ep and total and next_ep <= total
                and api_status not in ("FINISHED", "CANCELLED")):
            self.ep_vbox.addWidget(self._dim_label("── Upcoming (not yet aired) ──"))
            for ep_n in range(next_ep, min(next_ep + 3, total + 1)):
                locked = _LockedEpRow(ep_n, ep_n + offset)
                self.ep_vbox.addWidget(locked)
            remaining = total - (next_ep - 1) - 3
            if remaining > 0:
                self.ep_vbox.addWidget(
                    self._dim_label(f"+ {remaining} more upcoming episodes")
                )

    def _dim_label(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setStyleSheet("font-size:11px;color:#3b4260;padding:4px 0;")
        return l

    def _on_ep_changed(self, aid: int):
        # Re-sync the overall rating widget with its actual saved value.
        # (Per-episode ratings are separate and must not bleed into this.)
        rating = self.db.get_overall_rating(aid)
        self.overall_rating.refresh_average(rating)
        self.episode_changed.emit(aid)

    def _on_overall_rated(self, aid: int):
        self.episode_changed.emit(aid)
        self._maybe_offer_induct(aid)

    # ── Hall of Fame ───────────────────────────────────────────────────────────

    def _hall(self):
        from core.hall import Hall
        return Hall(self.db)

    def _refresh_hall(self):
        a = self._anime or {}
        if not a.get("id") or a["id"] <= 0:
            self.hof_btn.hide()
            return
        try:
            h = self._hall()
            e = h.entry(a["id"])
            from core.hall import WING_NAMES
            if e:
                self.hof_btn.setText(f"★  #{e['rank']} in your {WING_NAMES[e['wing']]} Hall")
                self.hof_btn.setToolTip("Open its plaque, re-rank it, or take it out")
                self.hof_btn.setProperty("inHall", "true")
                self.hof_btn.show()
            elif h.eligible(a):
                self.hof_btn.setText("★  Induct into Hall of Fame")
                self.hof_btn.setToolTip("Find its place among your all-time favourites")
                self.hof_btn.setProperty("inHall", "false")
                self.hof_btn.show()
            else:
                self.hof_btn.hide()
            self.hof_btn.style().unpolish(self.hof_btn)
            self.hof_btn.style().polish(self.hof_btn)
        except Exception:
            self.hof_btn.hide()

    # ── Status switcher ────────────────────────────────────────────────────────

    def _refresh_status(self):
        a = self._anime or {}
        if not a.get("id") or a["id"] <= 0 or a.get("_dropped_id"):
            self.status_switch.hide()
            return
        from core.status_rules import options
        row = self.db.get_anime_by_id(a["id"]) or a
        hint = ""
        if (row.get("media_type") == "tv" and row.get("watch_status") == "completed"
                and (row.get("status") or "") in ("RELEASING", "HIATUS")):
            hint = "Caught up — new episodes will bring it back to Watching."
        try:
            self.status_switch.set_options(options(self.db, row), hint)
            self.status_switch.show()
        except Exception:
            self.status_switch.hide()

    def _switch_status(self, key: str):
        a = self._anime or {}
        if not a.get("id"):
            return
        from core.status_rules import LABELS, apply, plan
        row = self.db.get_anime_by_id(a["id"]) or a
        media = row.get("media_type") or "anime"
        p = plan(self.db, row, key)
        if not p["allowed"]:
            return
        if media == "anime" and key == "dropped":
            self._drop()                      # moves it to the Dropped list (asks first)
            return
        if p["confirm"] and QMessageBox.question(
                self, f"Move to {LABELS[media][key]}?", p["confirm"] + "\n\nContinue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        msg = apply(self.db, row, key)
        aid = row["id"]
        from ui.toast import Toast
        Toast.show(self.window(), msg, kind="success")
        self.watch_status_changed.emit(aid, key)
        self.stats_changed.emit()
        if media in ("movie", "tv"):
            self.movie_changed.emit(aid)
        else:
            self.episode_changed.emit(aid)
        fresh = self.db.get_anime_by_id(aid)
        if fresh:
            self.load_anime(fresh)
        if key == "completed":
            self._maybe_offer_induct(aid)

    def _hall_action(self):
        a = self._anime or {}
        if not a.get("id"):
            return
        h = self._hall()
        if h.entry(a["id"]):
            from PyQt6.QtWidgets import QMenu
            m = QMenu(self)
            m.addAction("Open its plaque", lambda: self._open_plaque(a["id"]))
            m.addAction("Re-rank (which do you love more?)", lambda: self._rank(a["id"]))
            m.addSeparator()
            m.addAction("Remove from Hall of Fame", lambda: (h.remove(a["id"]), self._after_hall()))
            m.exec(self.hof_btn.mapToGlobal(self.hof_btn.rect().bottomLeft()))
        else:
            self._rank(a["id"])

    def _rank(self, lib_id: int):
        from ui.hall_rank import RankDialog
        RankDialog(self._hall(), lib_id, self.window()).exec()
        self._after_hall()

    def _open_plaque(self, lib_id: int):
        from ui.hall_page import PlaqueDialog
        d = PlaqueDialog(self._hall(), lib_id, self.window())
        d.exec()
        if d.action == "rerank":
            self._rank(lib_id)
        elif d.action == "remove":
            self._hall().remove(lib_id)
        elif d.action in ("pin", "unpin"):
            h = self._hall()
            if d.action == "unpin":
                h.unpin(lib_id)
            else:
                free = next((i + 1 for i, s in enumerate(h.pantheon()) if s is None), None)
                if free:
                    h.pin(lib_id, free)
        self._after_hall()

    def _after_hall(self):
        self._refresh_hall()
        self.hall_changed.emit()

    def _maybe_offer_induct(self, aid: int):
        """A finished title rated 6/6 (Masterpiece): offer it a place - once."""
        try:
            rating = self.db.get_overall_rating(aid)
            row = self.db.get_anime_by_id(aid) or {}
            h = self._hall()
            if (rating or 0) < 6 or h.entry(aid) or not h.eligible(row) or h.offer_declined(aid):
                self._refresh_hall()
                return
        except Exception:
            return
        from PyQt6.QtWidgets import QMessageBox
        title = row.get("english_title") or row.get("romaji_title") or "This title"
        box = QMessageBox(self.window())
        box.setWindowTitle("A masterpiece")
        box.setText(f"<b>{title}</b> — 6/6.")
        box.setInformativeText("Does it belong in your Hall of Fame? Raikō will ask a few "
                               "“which do you love more?” questions to find its place.")
        yes = box.addButton("★  Induct it", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self._rank(aid)
        else:
            h.decline_offer(aid)
            self._refresh_hall()

    # ── Actions ────────────────────────────────────────────────────────────────

    def _cycle_status(self):
        """
        Status state machine — enforces business rules based on AniList status.

        Rules:
          NOT_YET_RELEASED → planned only (locked)
          RELEASING        → watching ↔ planned only (cannot complete a running show)
          FINISHED         → watching ↔ completed ↔ planned (all allowed)
          Unknown/empty    → watching ↔ planned (conservative)

        Special case: if user has watched >= 1 episode and tries to move
        to planned, we warn them but allow it (they may be re-watching or
        pausing). This is the correct UX — never block, just inform.
        """
        if not self._anime:
            return

        api_s = (self._anime.get("status") or "").upper()
        cur   = self._anime.get("watch_status", "watching")
        aid   = self._anime["id"]

        # ── NOT_YET_RELEASED — hard lock to planned ──────────────────────
        if api_s == "NOT_YET_RELEASED":
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(
                self, "Not Released Yet",
                "This anime has not aired yet.\n"
                "It can only be set as Plan to Watch until it begins airing."
            )
            return

        # ── Determine allowed transitions ────────────────────────────────
        if api_s == "RELEASING":
            # Airing: watching ↔ planned. Cannot mark completed.
            if cur == "watching":
                # Warn if trying to step away while episodes remain
                watched = self.db.get_watched_count(aid)
                if watched > 0:
                    from PyQt6.QtWidgets import QMessageBox
                    res = QMessageBox.question(
                        self, "Move to Plan to Watch?",
                        f"You have already watched {watched} episode(s).\n"
                        "Move this to Plan to Watch anyway?\n\n"
                        "(You can move it back to Watching at any time.)",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    )
                    if res != QMessageBox.StandardButton.Yes:
                        return
                new = "planned"
            elif cur == "planned":
                new = "watching"
            else:
                new = "watching"

        elif api_s in ("FINISHED", "CANCELLED"):
            # Finished: full cycle watching → completed → planned → watching
            order = ["watching", "completed", "planned"]
            idx   = order.index(cur) if cur in order else 0
            new   = order[(idx + 1) % len(order)]

        else:
            # Unknown status: watching ↔ planned only (conservative)
            new = "planned" if cur == "watching" else "watching"

        self.db.update_anime(aid, {"watch_status": new})
        self._anime["watch_status"] = new
        self.status_btn.setText(WATCH_STATUS_LABELS.get(new, new.title()))
        self.watch_status_changed.emit(aid, new)
        if new == "completed":
            self._maybe_offer_induct(aid)
        else:
            self._refresh_hall()
        self.stats_changed.emit()
        if (new == "planned") != (cur == "planned"):
            self.load_anime(self.db.get_anime_by_id(aid) or self._anime)
        from ui.toast import Toast
        Toast.show(
            self.window(),
            f"'{self._anime.get('romaji_title','Anime')}' moved to {new.replace('_', ' ').title()}.",
            kind="success",
        )

    def _drop(self):
        if not self._anime: return
        # Already dropped
        if self._anime.get("watch_status") == "dropped" or self._anime.get("_dropped_id"):
            QMessageBox.information(self, "Already Dropped",
                "This anime is already in your Dropped list.")
            return
        # Cannot drop unreleased anime
        api_s = (self._anime.get("status") or "").upper()
        if api_s == "NOT_YET_RELEASED":
            QMessageBox.information(
                self, "Not Released Yet",
                "You cannot drop an anime that has not aired yet. Use Delete instead.",
            )
            return
        if QMessageBox.question(
            self, "Drop Anime",
            f"Move '{self._anime.get('romaji_title','')}' to Dropped?\n"
            "You can restore it later.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) == QMessageBox.StandardButton.Yes:
            name = self._anime.get("romaji_title", "Anime")
            self.db.delete_anime(self._anime["id"], drop=True)
            self.anime_dropped.emit(self._anime["id"])
            self.stats_changed.emit()
            from ui.toast import Toast
            Toast.show(self.window(), f"'{name}' moved to Dropped.", kind="success")

    def _delete(self):
        if not self._anime: return
        name = self._anime.get("romaji_title","")
        if QMessageBox.question(
            self, "Delete",
            f"Permanently delete '{name}'?\nThis cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        ) != QMessageBox.StandardButton.Yes:
            return
        # Dropped anime have a _dropped_id key and negative id
        dropped_id = self._anime.get("_dropped_id")
        if dropped_id:
            self.db.delete_dropped_anime(dropped_id)
            self.anime_deleted.emit(self._anime["id"])
        else:
            self.db.delete_anime(self._anime["id"])
            self.anime_deleted.emit(self._anime["id"])
        self.stats_changed.emit()
        from ui.toast import Toast
        Toast.show(self.window(), f"'{name}' deleted.", kind="success")

    def _export_ratings(self):
        if not self._anime: return
        from ui.episode_export import EpisodeExportDialog
        dlg = EpisodeExportDialog(self.db, self._anime, parent=self)
        dlg.exec()

    def _mark_all(self):
        if not self._anime: return
        api_s = (self._anime.get("status") or "").upper()
        if api_s == "NOT_YET_RELEASED":
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(self, "Not Released",
                "Cannot mark episodes watched — this anime has not aired yet.")
            return
        next_ep = self._anime.get("next_episode_num") or 0
        total   = self._anime.get("total_episodes") or 0
        count   = total if api_s in ("FINISHED", "CANCELLED") and total else (
            next_ep - 1 if next_ep > 1 else total
        )
        if count == 0: return
        for ep in range(1, count + 1):
            self.db.set_episode_watched(self._anime["id"], ep, True)
        self._build_episodes(self._anime)
        self.episode_changed.emit(self._anime["id"])
        from ui.toast import Toast
        Toast.show(
            self.window(),
            f"Marked {count} episode{'s' if count != 1 else ''} watched.",
            kind="success",
        )


# ── Episode Row ────────────────────────────────────────────────────────────────

class _EpRow(QFrame):
    changed = pyqtSignal(int)

    def __init__(self, anime_id, ep_num, display_num, ep_data, ep_rating, db):
        super().__init__()
        self.anime_id   = anime_id
        self.ep_num     = ep_num
        self.db         = db
        self._watched   = bool(ep_data.get("watched"))
        self._rating    = float(ep_rating["score"]) if ep_rating else 0.0

        self.setObjectName("episodeRow")
        self.setFixedHeight(44)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setStyleSheet(
            "QFrame#episodeRow{background:#0d0f14;border:1px solid #1a1d28;"
            "border-radius:7px;}"
            "QFrame#episodeRow:hover{border-color:#2a3150;}"
        )

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 4, 8, 4)
        lay.setSpacing(6)

        self.num_lbl = QLabel(f"Ep {display_num}")
        self.num_lbl.setObjectName("epNum")
        self.num_lbl.setFixedWidth(46)
        lay.addWidget(self.num_lbl)

        lay.addStretch()

        # Per-episode star rating (1–6, only if watched)
        self.stars_row = QHBoxLayout()
        self.stars_row.setSpacing(1)
        self._star_btns: List[QPushButton] = []
        for v in range(1, 7):
            b = QPushButton("★")
            b.setObjectName("starBtn")
            b.setFlat(True)
            b.setFixedSize(18, 18)
            b.setStyleSheet("font-size:11px;")
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.clicked.connect(lambda _, val=v: self._rate(val))
            b.enterEvent = lambda e, val=v: self._hover_stars(val)
            b.leaveEvent = lambda e: self._render_stars(self._rating)
            self.stars_row.addWidget(b)
            self._star_btns.append(b)
        lay.addLayout(self.stars_row)
        lay.addSpacing(4)

        # Download
        # Watch
        self.watch_btn = QPushButton()
        self.watch_btn.setFixedSize(28, 28)
        # Own name: the shared "iconBtn" style adds padding + a 28px
        # min-height that pushed the tick down and clipped it.
        self.watch_btn.setObjectName("epWatchBtn")
        self.watch_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.watch_btn.clicked.connect(self._toggle_watch)
        lay.addWidget(self.watch_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        self._refresh()

    def mousePressEvent(self, event):
        """Clicking anywhere on the row toggles watched state."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_watch()
        super().mousePressEvent(event)

    def set_locked(self, locked: bool):
        """Lock this row — prevents toggling for unreleased anime."""
        self._locked = locked
        if locked:
            self.setCursor(Qt.CursorShape.ForbiddenCursor)
            self.setStyleSheet(
                "QFrame#episodeRow{background:#0d0f14;border:1px solid #141720;"
                "border-radius:7px;opacity:0.55;}"
            )
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self._refresh()

    def _refresh(self):
        # Row style
        if self._watched:
            self.watch_btn.setText("✓")
            self.watch_btn.setStyleSheet(
                "QPushButton{background:#0e2a1f;color:#34d399;border-radius:6px;"
                "font-size:13px;font-weight:700;border:1px solid #1f4b35;"
                "padding:0;min-height:0;}"
            )
            self.setStyleSheet(
                "QFrame#episodeRow{background:#0c1a14;border:1px solid #1a3a28;"
                "border-radius:7px;}"
                "QFrame#episodeRow:hover{border-color:#2b6346;}"
            )
        else:
            self.watch_btn.setText("○")
            self.watch_btn.setStyleSheet(
                "QPushButton{background:#111420;color:#7c849b;border:1px solid #1e2235;"
                "border-radius:6px;font-size:13px;font-weight:700;"
                "padding:0;min-height:0;}"
            )
            self.setStyleSheet(
                "QFrame#episodeRow{background:#0d0f14;border:1px solid #1a1d28;"
                "border-radius:7px;}"
                "QFrame#episodeRow:hover{border-color:#2a3150;}"
            )


        # Stars only visible when watched
        for b in self._star_btns:
            b.setVisible(self._watched)
        self._render_stars(self._rating)

    def _render_stars(self, score: float):
        for i, b in enumerate(self._star_btns):
            filled = (i + 1) <= score
            b.setStyleSheet(
                f"font-size:11px;color:{'#fbbf24' if filled else '#2a2d42'};"
                "background:transparent;border:none;"
            )

    def _hover_stars(self, val: int):
        if self._watched:
            self._render_stars(float(val))

    def _rate(self, val: int):
        if not self._watched:
            return
        # Toggle off: clicking same star removes rating
        if val == int(self._rating):
            self._rating = 0.0
            self.db.set_rating(self.anime_id, self.ep_num, 0.0, "")
            self._render_stars(0.0)
            self.changed.emit(self.anime_id)
            from ui.toast import Toast
            Toast.show(self.window(), f"Episode {self.ep_num} rating removed.", kind="info")
            return
        self._rating = float(val)
        self.db.set_rating(self.anime_id, self.ep_num, self._rating,
                           RATING_LABELS.get(val, ""))
        self._render_stars(self._rating)
        self.changed.emit(self.anime_id)
        from ui.toast import Toast
        Toast.show(self.window(), f"Episode {self.ep_num} rated {val}/6.", kind="success")

    def _toggle_watch(self):
        if getattr(self, "_locked", False):
            return
        self._watched = not self._watched
        self.db.set_episode_watched(self.anime_id, self.ep_num, self._watched)
        if not self._watched:
            self._rating = 0.0
        self._refresh()
        self.changed.emit(self.anime_id)
        from ui.toast import Toast
        Toast.show(
            self.window(),
            f"Episode {self.ep_num} marked {'watched' if self._watched else 'unwatched'}.",
            kind="success" if self._watched else "info",
        )




class _LockedEpRow(QFrame):
    """Greyed-out row for episodes not yet aired."""
    def __init__(self, ep_num: int, display_num: int, parent=None):
        super().__init__(parent)
        self.setFixedHeight(36)
        self.setObjectName("lockedEpRow")
        # Scoped to the row: an unscoped "QFrame{border...}" also boxed the
        # labels inside it (QLabel is a QFrame).
        self.setStyleSheet(
            "QFrame#lockedEpRow{background:#0d0f14;border:1px solid #141720;border-radius:7px;}"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 10, 0)
        nl = QLabel(f"Ep {display_num}")
        nl.setStyleSheet("font-size:12px;color:#2a2d42;")
        lay.addWidget(nl)
        lay.addStretch()
        ll = QLabel("🔒 Not aired yet")
        ll.setStyleSheet("font-size:11px;color:#2a2d42;")
        lay.addWidget(ll)


# ── Rating widget (overall) ───────────────────────────────────────────────────

class _RatingWidget(QWidget):
    rated = pyqtSignal(int)   # anime_id

    def __init__(self, db: DatabaseManager, overall: bool = False, parent=None):
        super().__init__(parent)
        self.db      = db
        self.overall = overall
        self._aid    = None
        self._cur    = 0.0

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self._stars: List[QPushButton] = []
        for v in range(1, 7):
            b = QPushButton("★")
            b.setObjectName("starBtn")
            b.setFlat(True)
            b.setFixedSize(32, 32)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setToolTip(RATING_LABELS.get(v, str(v)))
            b.clicked.connect(lambda _, val=v: self._rate(val))
            b.enterEvent = lambda e, val=v: self._render(float(val))
            b.leaveEvent = lambda e: self._render(self._cur)
            lay.addWidget(b)
            self._stars.append(b)

        self.avg_lbl = QLabel()
        self.avg_lbl.setObjectName("detailRatingHint")
        lay.addWidget(self.avg_lbl)
        lay.addStretch()

    def load(self, anime_id: int, episode_num: int = 0):
        self._aid = anime_id
        rating = self.db.get_overall_rating(anime_id)
        self.refresh_average(rating)

    def refresh_average(self, rating: Optional[float]):
        # NOTE: despite the name, this must be seeded from the user's actual
        # saved overall rating (episode_num=0), never from a per-episode
        # average - otherwise the stars pre-fill to a value the user never
        # picked, and the first star they click gets read as "toggle off"
        # instead of "set my rating".
        if rating is not None:
            self._cur = rating
            label = RATING_LABELS.get(int(rating), "")
            self.avg_lbl.setText(f"{rating:.1f} / 6  —  {label}" if label else f"{rating:.1f} / 6")
        else:
            self._cur = 0.0
            self.avg_lbl.setText("Not rated yet")
        self._render(self._cur)

    def _rate(self, val: int):
        if not self._aid: return
        # Block rating of anime that has not aired yet
        anime = self.db.get_anime_by_id(self._aid)
        if anime:
            api_s = (anime.get("status") or "").upper()
            ws    = anime.get("watch_status","")
            if api_s == "NOT_YET_RELEASED":
                # nothing to judge yet - say so quietly, no popup
                self.avg_lbl.setText("You can rate it once it has aired.")
                self._render(self._cur)
                return
            _ = ws                                   # rating something on your list is fine
        # Toggle off: clicking same star again removes rating
        if val == int(self._cur):
            self._cur = 0.0
            self.db.set_rating(self._aid, 0, 0.0, "")
            self.avg_lbl.setText("Not rated — click a star to rate")
            self._render(0.0)
            self.rated.emit(self._aid)
            from ui.toast import Toast
            Toast.show(self.window(), "Overall rating removed.", kind="info")
            return
        real  = float(val)
        label = RATING_LABELS.get(val, "")
        self.db.set_rating(self._aid, 0, real, label)
        self._cur = real
        self.avg_lbl.setText(f"{real:.1f} / 6  —  {label}")
        self._render(real)
        self.rated.emit(self._aid)
        from ui.toast import Toast
        Toast.show(self.window(), f"Overall rating saved: {val}/6.", kind="success")
        self._maybe_sync_to_anilist(val)

    def _maybe_sync_to_anilist(self, our_score: int):
        """If logged into AniList, offer to sync the rating - but only for
        anime the user has actually finished (fully watched + marked
        Completed). A rating on
        something still in progress isn't a verdict worth pushing to a
        public list yet."""
        from core.anilist_auth import SCORE_MAP, get_anilist_auth
        auth = get_anilist_auth()
        if not auth.is_logged_in():
            return
        # Get anilist_id for this anime
        anime = self.db.get_anime_by_id(self._aid)
        if not anime or not anime.get("anilist_id"):
            return

        total = anime.get("total_episodes") or 0
        watched = self.db.get_watched_count(self._aid)
        is_fully_completed = (
            anime.get("watch_status") == "completed" and (not total or watched >= total)
        )
        if not is_fully_completed:
            return

        anilist_score = SCORE_MAP.get(our_score, our_score * 16)
        from PyQt6.QtWidgets import QMessageBox
        res = QMessageBox.question(
            self, "Sync to AniList?",
            f"Submit your rating ({RATING_LABELS.get(our_score, '')}) "
            f"to AniList as {anilist_score}/100?\n\n"
            "This contributes to the community score on AniList.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if res == QMessageBox.StandardButton.Yes:
            # Bound, self-disconnecting handlers - a plain toast/dialog only,
            # never mutated into avg_lbl's text (that caused the label to
            # grow unbounded and shift the panel's layout on every sync).
            def _on_synced(_id, widget=self):
                from ui.toast import Toast
                Toast.show(widget.window(), "Rating synced to AniList.", kind="success")
                try:
                    auth.score_synced.disconnect(_on_synced)
                except TypeError:
                    pass

            def _on_failed(err, widget=self):
                QMessageBox.warning(widget, "Sync Failed", err)
                try:
                    auth.score_failed.disconnect(_on_failed)
                except TypeError:
                    pass

            auth.score_synced.connect(_on_synced)
            auth.score_failed.connect(_on_failed)
            auth.submit_score(anime["anilist_id"], our_score)

    def _render(self, score: float):
        for i, b in enumerate(self._stars):
            filled = (i + 1) <= score
            b.setProperty("rated", "true" if filled else "false")
            b.style().unpolish(b)
            b.style().polish(b)

from typing import List   # re-import for use inside methods
Optional = Optional       # keep type checker happy
