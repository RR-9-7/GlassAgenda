"""Embedded fragile-crystal Calendar + Day Schedule view that replaces the
agenda list directly inside GlassAgenda's own glass slab (exact same backdrop,
tint, rim, blur, and typography — zero extra floating window).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..calendar_sync import event_dots_by_day, events_for_day
from ..i18n import WEEKDAYS, format_month_year, format_short_month_day, tr
from ..models import AppConfig, CalendarEvent
from .icons import vector_icon
from .theme import hex_to_rgb, is_light_glass_theme


def _contrast_dot_color(hex_color: str, light_glass: bool) -> QColor:
    """Keep calendar dot tints refined yet razor-clear on both light & dark glass."""
    c = QColor(hex_color or "#7C9EE8")
    if not c.isValid():
        c = QColor("#7C9EE8")
    h, s, l, a = c.getHslF()
    if light_glass:
        if l > 0.48:
            c.setHslF(h, min(1.0, max(s, 0.55)), 0.36, a)
    else:
        if l < 0.50:
            c.setHslF(h, min(1.0, max(s, 0.48)), 0.68, a)
    return c


class CrystalMonthGrid(QWidget):
    """Minimalist 7x6 HiDPI month calendar grid with exact event-count dots under each date."""

    date_selected = Signal(object)   # datetime.date
    month_delta = Signal(int)        # -1 or +1

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background: transparent;")
        self.setMinimumSize(196, 178)

        self._year: int = date.today().year
        self._month: int = date.today().month
        self._selected: date = date.today()
        self._hover_day: Optional[date] = None
        self._dots: dict[date, list[str]] = {}
        self._cells: list[tuple[date, QRectF]] = []
        self._lang: str = "ru"
        self._font_family: str = "Inter"
        self._font_size: int = 12
        self._text_color: str = "#F4F6FA"
        self._muted_color: str = "#BDC6D6"
        self._accent_color: str = "#D7E0F2"
        self._light_glass: bool = False

    def set_style_tokens(
        self,
        lang: str,
        font_family: str,
        font_size: int,
        text_color: str,
        muted_color: str,
        accent_color: str,
        light_glass: bool,
    ) -> None:
        self._lang = lang
        self._font_family = font_family or "Inter"
        self._font_size = max(10, min(16, int(font_size)))
        self._text_color = text_color
        self._muted_color = muted_color
        self._accent_color = accent_color
        self._light_glass = light_glass
        self.update()

    def set_month_data(
        self, year: int, month: int, selected: date, dots: dict[date, list[str]]
    ) -> None:
        self._year = year
        self._month = month
        self._selected = selected
        self._dots = dots
        self._rebuild_cells()
        self.update()

    def _rebuild_cells(self) -> None:
        self._cells.clear()
        first = date(self._year, self._month, 1)
        start_d = first - timedelta(days=first.weekday())  # Monday-first
        w = max(1.0, float(self.width()))
        h = max(1.0, float(self.height()))
        wd_h = 19.0
        cell_w = w / 7.0
        cell_h = max(24.0, (h - wd_h) / 6.0)
        for row in range(6):
            for col in range(7):
                d = start_d + timedelta(days=row * 7 + col)
                rect = QRectF(col * cell_w, wd_h + row * cell_h, cell_w, cell_h)
                self._cells.append((d, rect))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._rebuild_cells()

    def _hit_day(self, pos: QPointF) -> Optional[date]:
        for d, rect in self._cells:
            if rect.contains(pos):
                return d
        return None

    def mouseMoveEvent(self, event) -> None:
        d = self._hit_day(event.position())
        if d != self._hover_day:
            self._hover_day = d
            if d is not None:
                cnt = len(self._dots.get(d, ()))
                if cnt > 0:
                    self.setToolTip(
                        f"{format_short_month_day(d, self._lang)} · {tr('cal_events_count', self._lang, n=cnt)}"
                    )
                else:
                    self.setToolTip("")
            else:
                self.setToolTip("")
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hover_day is not None:
            self._hover_day = None
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            d = self._hit_day(event.position())
            if d is not None:
                self._selected = d
                self.date_selected.emit(d)
                self.update()
                event.accept()
                return
        super().mousePressEvent(event)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if delta > 0:
            self.month_delta.emit(-1)
            event.accept()
        elif delta < 0:
            self.month_delta.emit(1)
            event.accept()
        else:
            super().wheelEvent(event)

    def paintEvent(self, event) -> None:
        if not self._cells:
            self._rebuild_cells()

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)

        today = date.today()
        tr_c, tg_c, tb_c = hex_to_rgb(self._text_color)
        mr_c, mg_c, mb_c = hex_to_rgb(self._muted_color)
        ar_c, ag_c, ab_c = hex_to_rgb(self._accent_color)

        # 1. Weekday header strip
        wd_labels = WEEKDAYS["en" if self._lang == "en" else "ru"]
        f_wd = QFont(self._font_family)
        f_wd.setPixelSize(max(9, self._font_size - 2))
        f_wd.setWeight(QFont.Medium)
        p.setFont(f_wd)
        cell_w = self.width() / 7.0
        for col, lbl in enumerate(wd_labels):
            alpha = 125 if col >= 5 else 165
            p.setPen(QColor(mr_c, mg_c, mb_c, alpha))
            p.drawText(
                QRectF(col * cell_w, 0.0, cell_w, 17.0),
                Qt.AlignHCenter | Qt.AlignVCenter,
                lbl[:2],
            )

        # 2. Day cells + exact event-count dots
        day_px = max(10, self._font_size - 1)
        f_day = QFont(self._font_family)
        f_day.setPixelSize(day_px)
        f_day_bold = QFont(self._font_family)
        f_day_bold.setPixelSize(day_px)
        f_day_bold.setWeight(QFont.DemiBold)

        for d, rect in self._cells:
            in_month = d.month == self._month
            is_today = d == today
            is_sel = d == self._selected
            is_hov = d == self._hover_day

            pill = rect.adjusted(1.5, 1.5, -1.5, -1.5)
            pill_r = 7.0

            if is_sel:
                fill_col = (
                    QColor(255, 255, 255, 76)
                    if self._light_glass
                    else QColor(255, 255, 255, 26)
                )
                rim_col = (
                    QColor(ar_c, ag_c, ab_c, 130)
                    if self._light_glass
                    else QColor(ar_c, ag_c, ab_c, 125)
                )
                p.setBrush(fill_col)
                p.setPen(QPen(rim_col, 1.0))
                p.drawRoundedRect(pill, pill_r, pill_r)
            elif is_hov:
                hov_col = (
                    QColor(255, 255, 255, 68)
                    if self._light_glass
                    else QColor(255, 255, 255, 20)
                )
                p.setBrush(hov_col)
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(pill, pill_r, pill_r)

            if is_today and not is_sel:
                ring_col = QColor(ar_c, ag_c, ab_c, 185 if self._light_glass else 200)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(ring_col, 1.15))
                p.drawRoundedRect(pill.adjusted(0.5, 0.5, -0.5, -0.5), pill_r, pill_r)

            if is_today:
                p.setFont(f_day_bold)
                p.setPen(QColor(ar_c, ag_c, ab_c, 250))
            elif is_sel:
                p.setFont(f_day_bold)
                p.setPen(QColor(tr_c, tg_c, tb_c, 255))
            elif in_month:
                p.setFont(f_day)
                p.setPen(QColor(tr_c, tg_c, tb_c, 232))
            else:
                p.setFont(f_day)
                p.setPen(QColor(mr_c, mg_c, mb_c, 82))

            num_rect = QRectF(pill.left(), pill.top() + 1.0, pill.width(), pill.height() - 9.0)
            p.drawText(num_rect, Qt.AlignHCenter | Qt.AlignVCenter, str(d.day))

            # Exact event-count dots beneath the date
            dot_colors = self._dots.get(d)
            if dot_colors:
                total = len(dot_colors)
                overflow = total > 6
                shown = dot_colors[:5] if overflow else dot_colors
                dot_d = 3.2
                gap = 1.9
                extra_w = 4.6 if overflow else 0.0
                row_w = (
                    len(shown) * dot_d
                    + max(0, len(shown) - 1) * gap
                    + (gap + extra_w if overflow else 0.0)
                )
                start_x = pill.center().x() - row_w / 2.0
                cy = pill.bottom() - 4.4

                p.setPen(Qt.NoPen)
                for idx, hex_c in enumerate(shown):
                    col = _contrast_dot_color(hex_c, self._light_glass)
                    if not in_month:
                        col.setAlpha(105)
                    p.setBrush(col)
                    cx = start_x + idx * (dot_d + gap) + dot_d / 2.0
                    p.drawEllipse(QPointF(cx, cy), dot_d / 2.0, dot_d / 2.0)

                if overflow:
                    plus_x = start_x + len(shown) * (dot_d + gap) + 2.0
                    plus_col = QColor(tr_c, tg_c, tb_c, 160 if in_month else 85)
                    p.setPen(QPen(plus_col, 1.0, Qt.SolidLine, Qt.RoundCap))
                    p.drawLine(QPointF(plus_x - 1.6, cy), QPointF(plus_x + 1.6, cy))
                    p.drawLine(QPointF(plus_x, cy - 1.6), QPointF(plus_x, cy + 1.6))

        p.end()


class _ScheduleEventRow(QFrame):
    """Minimalist schedule row matching the agenda's own crystal typography."""

    def __init__(
        self,
        ev: CalendarEvent,
        lang: str,
        font_family: str,
        font_size: int,
        text_color: str,
        muted_color: str,
        accent_color: str,
        light_glass: bool,
        is_now: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.event_obj = ev
        self.setObjectName("CalEventRow")
        self.setAttribute(Qt.WA_Hover, True)
        if ev.url:
            self.setCursor(Qt.PointingHandCursor)
            self.setToolTip(tr("cal_open_link_tip", lang))

        tr_c, tg_c, tb_c = hex_to_rgb(text_color)
        mr_c, mg_c, mb_c = hex_to_rgb(muted_color)
        ar_c, ag_c, ab_c = hex_to_rgb(accent_color)
        bar_col = _contrast_dot_color(ev.color, light_glass)

        hov_bg = "rgba(255, 255, 255, 68)" if light_glass else "rgba(255, 255, 255, 18)"
        now_bg = (
            f"rgba(255, 255, 255, 76)"
            if light_glass
            else f"rgba({ar_c}, {ag_c}, {ab_c}, 24)"
        )
        now_border = (
            f"1px solid rgba({ar_c}, {ag_c}, {ab_c}, 75)"
            if is_now
            else "1px solid transparent"
        )
        base_bg = now_bg if is_now else "transparent"
        self.setStyleSheet(
            f"""
            QFrame#CalEventRow {{
                background: {base_bg};
                border: {now_border};
                border-radius: 7px;
            }}
            QFrame#CalEventRow:hover {{
                background: {hov_bg};
            }}
            """
        )

        outer = QHBoxLayout(self)
        outer.setContentsMargins(6, 4, 6, 4)
        outer.setSpacing(7)

        bar = QFrame(self)
        bar.setFixedWidth(3)
        bar.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        bar.setStyleSheet(
            f"background: {bar_col.name()}; border-radius: 1px;"
            if not ev.is_task
            else f"background: rgba({bar_col.red()}, {bar_col.green()}, {bar_col.blue()}, 175); border-radius: 1px;"
        )
        outer.addWidget(bar)

        body = QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(1)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(5)

        if ev.all_day:
            time_str = tr("cal_all_day", lang)
        elif ev.is_task:
            time_str = ev.start.strftime("%H:%M")
        else:
            time_str = f"{ev.start.strftime('%H:%M')} – {ev.end.strftime('%H:%M')}"

        lbl_time = QLabel(time_str, self)
        time_col = (
            f"rgb({ar_c}, {ag_c}, {ab_c})"
            if is_now
            else f"rgba({mr_c}, {mg_c}, {mb_c}, {195 if light_glass else 185})"
        )
        lbl_time.setStyleSheet(
            f"font-family: '{font_family}'; font-size: {max(9, font_size - 2)}px;"
            f" font-weight: {'600' if is_now else '500'}; color: {time_col}; background: transparent;"
        )
        top_row.addWidget(lbl_time)

        if is_now:
            dot = QLabel("●", self)
            dot.setStyleSheet(
                f"font-size: 7px; color: rgb({ar_c}, {ag_c}, {ab_c}); background: transparent;"
            )
            top_row.addWidget(dot)

        top_row.addStretch(1)

        if ev.url:
            ico = QLabel(self)
            ico.setPixmap(
                vector_icon("external", muted_color, 11, 1.3, 185).pixmap(QSize(11, 11))
            )
            ico.setStyleSheet("background: transparent;")
            top_row.addWidget(ico)

        body.addLayout(top_row)

        lbl_title = QLabel(ev.title, self)
        lbl_title.setWordWrap(True)
        lbl_title.setStyleSheet(
            f"font-family: '{font_family}'; font-size: {max(10, font_size - 1)}px; font-weight: 500;"
            f" color: rgb({tr_c}, {tg_c}, {tb_c}); background: transparent;"
        )
        body.addWidget(lbl_title)

        meta_parts = [p for p in (ev.calendar_name, ev.location) if p]
        if meta_parts:
            lbl_meta = QLabel(" · ".join(meta_parts), self)
            lbl_meta.setStyleSheet(
                f"font-family: '{font_family}'; font-size: {max(9, font_size - 3)}px;"
                f" color: rgba({mr_c}, {mg_c}, {mb_c}, {150 if light_glass else 145});"
                " background: transparent;"
            )
            body.addWidget(lbl_meta)

        outer.addLayout(body, 1)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.event_obj.url:
            QDesktopServices.openUrl(QUrl(self.event_obj.url))
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class CrystalCalendarView(QWidget):
    """Transparent embedded Calendar + Day Schedule panel placed inside AgendaMainWidget."""

    refresh_requested = Signal()
    settings_requested = Signal()
    close_requested = Signal()

    SIDE_BY_SIDE_MIN_W = 405

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cfg = config
        self._events: list[CalendarEvent] = []
        self._syncing: bool = False
        self._has_external_feeds: bool = False
        self._pinned: bool = False
        self._is_horizontal: bool = True

        today = date.today()
        self._view_year: int = today.year
        self._view_month: int = today.month
        self._selected_date: date = today

        self.setStyleSheet("background: transparent;")
        self._build_ui()
        self.apply_theme()

    @property
    def lang(self) -> str:
        return self.cfg.window.language

    def set_pinned(self, pinned: bool) -> None:
        self._pinned = pinned
        self._btn_close.setVisible(pinned)

    def set_syncing(self, syncing: bool) -> None:
        self._syncing = syncing
        self._btn_refresh.setEnabled(not syncing)
        self._btn_refresh.setToolTip(
            tr("cal_syncing", self.lang) if syncing else tr("cal_tip_refresh", self.lang)
        )

    def set_events(self, events: list[CalendarEvent], has_external_feeds: bool) -> None:
        self._events = list(events)
        self._has_external_feeds = has_external_feeds
        self._refresh_calendar_data()

    def reset_to_today(self) -> None:
        today = date.today()
        self._view_year = today.year
        self._view_month = today.month
        self._selected_date = today
        self._refresh_calendar_data()

    # ------------------------------------------------------------------
    # UI Construction (Responsive Side-by-Side / Stacked)
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        self._root = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._root.setContentsMargins(2, 2, 2, 2)
        self._root.setSpacing(10)

        # --- LEFT PANE: Minimalist Month Grid ---
        self._left_box = QWidget(self)
        self._left_box.setStyleSheet("background: transparent;")
        left = QVBoxLayout(self._left_box)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(5)

        m_hdr = QHBoxLayout()
        m_hdr.setContentsMargins(2, 0, 0, 0)
        m_hdr.setSpacing(4)

        self._lbl_month = QLabel("", self._left_box)
        self._lbl_month.setObjectName("CalMonthTitle")
        m_hdr.addWidget(self._lbl_month)

        self._btn_today = QPushButton("", self._left_box)
        self._btn_today.setObjectName("CalPillBtn")
        self._btn_today.setCursor(Qt.PointingHandCursor)
        self._btn_today.clicked.connect(self.reset_to_today)
        m_hdr.addWidget(self._btn_today)

        m_hdr.addStretch(1)

        self._btn_prev = QPushButton(self._left_box)
        self._btn_prev.setObjectName("CalIconBtn")
        self._btn_prev.setCursor(Qt.PointingHandCursor)
        self._btn_prev.clicked.connect(lambda: self._shift_month(-1))
        m_hdr.addWidget(self._btn_prev)

        self._btn_next = QPushButton(self._left_box)
        self._btn_next.setObjectName("CalIconBtn")
        self._btn_next.setCursor(Qt.PointingHandCursor)
        self._btn_next.clicked.connect(lambda: self._shift_month(1))
        m_hdr.addWidget(self._btn_next)

        left.addLayout(m_hdr)

        self._grid = CrystalMonthGrid(self._left_box)
        self._grid.date_selected.connect(self._on_date_selected)
        self._grid.month_delta.connect(self._shift_month)
        left.addWidget(self._grid, 1)

        self._root.addWidget(self._left_box, 10)

        # --- HAIRLINE DIVIDER (switches vertical <-> horizontal responsively) ---
        self._sep = QFrame(self)
        self._sep.setObjectName("CalSep")
        self._sep.setFixedWidth(1)
        self._root.addWidget(self._sep)

        # --- RIGHT PANE: Selected Day Schedule ---
        self._right_box = QWidget(self)
        self._right_box.setStyleSheet("background: transparent;")
        right = QVBoxLayout(self._right_box)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(4)

        r_hdr = QHBoxLayout()
        r_hdr.setContentsMargins(2, 0, 0, 0)
        r_hdr.setSpacing(4)

        self._lbl_day_title = QLabel("", self._right_box)
        self._lbl_day_title.setObjectName("CalDayTitle")
        r_hdr.addWidget(self._lbl_day_title)

        self._lbl_day_cnt = QLabel("", self._right_box)
        self._lbl_day_cnt.setObjectName("CalDayCount")
        r_hdr.addWidget(self._lbl_day_cnt)

        r_hdr.addStretch(1)

        self._btn_refresh = QPushButton(self._right_box)
        self._btn_refresh.setObjectName("CalIconBtn")
        self._btn_refresh.setCursor(Qt.PointingHandCursor)
        self._btn_refresh.clicked.connect(self.refresh_requested.emit)
        r_hdr.addWidget(self._btn_refresh)

        self._btn_settings = QPushButton(self._right_box)
        self._btn_settings.setObjectName("CalIconBtn")
        self._btn_settings.setCursor(Qt.PointingHandCursor)
        self._btn_settings.clicked.connect(self.settings_requested.emit)
        r_hdr.addWidget(self._btn_settings)

        self._btn_close = QPushButton(self._right_box)
        self._btn_close.setObjectName("CalIconBtn")
        self._btn_close.setCursor(Qt.PointingHandCursor)
        self._btn_close.clicked.connect(self.close_requested.emit)
        self._btn_close.hide()
        r_hdr.addWidget(self._btn_close)

        right.addLayout(r_hdr)

        self._hsep = QFrame(self._right_box)
        self._hsep.setObjectName("CalSep")
        self._hsep.setFixedHeight(1)
        right.addWidget(self._hsep)

        self._scroll = QScrollArea(self._right_box)
        self._scroll.setObjectName("CalScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self._sched_container = QWidget(self._scroll)
        self._sched_container.setStyleSheet("background: transparent;")
        self._sched_layout = QVBoxLayout(self._sched_container)
        self._sched_layout.setContentsMargins(0, 2, 2, 4)
        self._sched_layout.setSpacing(3)
        self._sched_layout.addStretch(1)
        self._scroll.setWidget(self._sched_container)
        right.addWidget(self._scroll, 1)

        self._root.addWidget(self._right_box, 11)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        want_horiz = self.width() >= self.SIDE_BY_SIDE_MIN_W
        if want_horiz != self._is_horizontal:
            self._is_horizontal = want_horiz
            if want_horiz:
                self._root.setDirection(QBoxLayout.LeftToRight)
                self._root.setSpacing(10)
                self._sep.setMaximumSize(1, 16777215)
                self._sep.setMinimumSize(1, 0)
                self._root.setStretch(0, 10)
                self._root.setStretch(2, 11)
            else:
                self._root.setDirection(QBoxLayout.TopToBottom)
                self._root.setSpacing(7)
                self._sep.setMaximumSize(16777215, 1)
                self._sep.setMinimumSize(0, 1)
                self._root.setStretch(0, 0)
                self._root.setStretch(2, 1)

    # ------------------------------------------------------------------
    # Theme (100% Unified with AgendaMainWidget)
    # ------------------------------------------------------------------

    def apply_theme(self) -> None:
        t = self.cfg.theme
        light = is_light_glass_theme(t)
        tr_c, tg_c, tb_c = hex_to_rgb(t.text_color)
        mr_c, mg_c, mb_c = hex_to_rgb(t.muted_text_color)
        ar_c, ag_c, ab_c = hex_to_rgb(t.accent_color)
        br_c, bg_c, bb_c = hex_to_rgb(t.border_color)

        sep_rgba = (
            f"rgba({tr_c}, {tg_c}, {tb_c}, 26)"
            if light
            else f"rgba({br_c}, {bg_c}, {bb_c}, 24)"
        )
        btn_hov = "rgba(255, 255, 255, 82)" if light else "rgba(255, 255, 255, 24)"
        pill_bg = (
            f"rgba({ar_c}, {ag_c}, {ab_c}, 22)"
            if light
            else f"rgba({ar_c}, {ag_c}, {ab_c}, 26)"
        )
        sb_col = f"rgba({tr_c}, {tg_c}, {tb_c}, 46)" if light else "rgba(255, 255, 255, 42)"

        self.setStyleSheet(
            f"""
            QWidget {{
                background: transparent;
            }}
            QLabel#CalMonthTitle, QLabel#CalDayTitle {{
                font-family: "{t.font_family}", "Inter", "Segoe UI", sans-serif;
                font-size: {max(11, t.font_size)}px;
                font-weight: 600;
                color: rgb({tr_c}, {tg_c}, {tb_c});
                background: transparent;
            }}
            QLabel#CalDayCount {{
                font-family: "{t.font_family}", "Inter", "Segoe UI", sans-serif;
                font-size: {max(10, t.badge_font_size)}px;
                font-weight: 500;
                color: rgba({mr_c}, {mg_c}, {mb_c}, {175 if light else 155});
                background: transparent;
                padding-left: 2px;
            }}
            QPushButton#CalIconBtn {{
                background: transparent;
                border: none;
                border-radius: 6px;
                min-width: 21px;
                max-width: 21px;
                min-height: 21px;
                max-height: 21px;
                padding: 0px;
            }}
            QPushButton#CalIconBtn:hover {{
                background: {btn_hov};
            }}
            QPushButton#CalPillBtn {{
                font-family: "{t.font_family}", "Inter", "Segoe UI", sans-serif;
                font-size: 10px;
                font-weight: 500;
                color: rgb({ar_c}, {ag_c}, {ab_c});
                background: {pill_bg};
                border: none;
                border-radius: 5px;
                padding: 2px 6px;
            }}
            QPushButton#CalPillBtn:hover {{
                background: {btn_hov};
            }}
            QFrame#CalSep {{
                background: {sep_rgba};
                border: none;
            }}
            QScrollArea#CalScroll {{
                background: transparent;
                border: none;
            }}
            QScrollArea#CalScroll > QWidget > QWidget {{
                background: transparent;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 4px;
                margin: 2px 0px;
            }}
            QScrollBar::handle:vertical {{
                background: {sb_col};
                border-radius: 2px;
                min-height: 18px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: transparent;
                height: 0px;
            }}
            """
        )

        self._grid.set_style_tokens(
            lang=self.lang,
            font_family=t.font_family,
            font_size=t.font_size,
            text_color=t.text_color,
            muted_color=t.muted_text_color,
            accent_color=t.accent_color,
            light_glass=light,
        )
        self._refresh_icons()
        self._refresh_calendar_data()

    def _refresh_icons(self) -> None:
        t = self.cfg.theme
        l = self.lang
        ic = t.text_color
        self._btn_prev.setIcon(vector_icon("chevron_left", ic, 12, 1.35, 215))
        self._btn_prev.setIconSize(QSize(11, 11))
        self._btn_prev.setToolTip(tr("cal_tip_prev_month", l))

        self._btn_next.setIcon(vector_icon("chevron_right", ic, 12, 1.35, 215))
        self._btn_next.setIconSize(QSize(11, 11))
        self._btn_next.setToolTip(tr("cal_tip_next_month", l))

        self._btn_refresh.setIcon(vector_icon("refresh", ic, 12, 1.3, 195))
        self._btn_refresh.setIconSize(QSize(11, 11))
        self._btn_refresh.setToolTip(
            tr("cal_syncing", l) if self._syncing else tr("cal_tip_refresh", l)
        )

        self._btn_settings.setIcon(vector_icon("sliders", ic, 12, 1.3, 195))
        self._btn_settings.setIconSize(QSize(11, 11))
        self._btn_settings.setToolTip(tr("cal_tip_settings", l))

        self._btn_close.setIcon(vector_icon("close", ic, 11, 1.35, 200))
        self._btn_close.setIconSize(QSize(10, 10))
        self._btn_close.setToolTip(tr("cal_tip_close", l))

        self._btn_today.setText(tr("cal_today", l))

    # ------------------------------------------------------------------
    # Data Rendering
    # ------------------------------------------------------------------

    def _shift_month(self, delta: int) -> None:
        total = (self._view_year * 12 + (self._view_month - 1)) + delta
        self._view_year = total // 12
        self._view_month = (total % 12) + 1
        self._refresh_calendar_data()

    def _on_date_selected(self, d: date) -> None:
        self._selected_date = d
        if d.year != self._view_year or d.month != self._view_month:
            self._view_year = d.year
            self._view_month = d.month
        self._refresh_calendar_data()

    def _refresh_calendar_data(self) -> None:
        today = date.today()
        l = self.lang

        self._lbl_month.setText(format_month_year(self._view_year, self._view_month, l))
        show_today_btn = (
            self._view_year != today.year
            or self._view_month != today.month
            or self._selected_date != today
        )
        self._btn_today.setVisible(show_today_btn)

        dots = event_dots_by_day(self._events, self._view_year, self._view_month)
        self._grid.set_month_data(self._view_year, self._view_month, self._selected_date, dots)
        self._rebuild_schedule_pane()

    def _rebuild_schedule_pane(self) -> None:
        today = date.today()
        l = self.lang
        sel = self._selected_date
        t = self.cfg.theme
        light = is_light_glass_theme(t)

        if sel == today:
            day_hdr = f"{tr('cal_today', l)} · {format_short_month_day(sel, l)}"
        elif sel == today + timedelta(days=1):
            day_hdr = f"{tr('cal_tomorrow', l)} · {format_short_month_day(sel, l)}"
        else:
            wd = WEEKDAYS["en" if l == "en" else "ru"][sel.weekday()]
            day_hdr = f"{format_short_month_day(sel, l)} · {wd}"
        self._lbl_day_title.setText(day_hdr)

        day_events = events_for_day(self._events, sel)
        self._lbl_day_cnt.setText(str(len(day_events)) if day_events else "")

        while self._sched_layout.count():
            item = self._sched_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        if not day_events:
            mr_c, mg_c, mb_c = hex_to_rgb(t.muted_text_color)
            ar_c, ag_c, ab_c = hex_to_rgb(t.accent_color)
            box = QWidget(self._sched_container)
            box.setStyleSheet("background: transparent;")
            v = QVBoxLayout(box)
            v.setContentsMargins(6, 36, 6, 10)
            v.setSpacing(6)

            lbl = QLabel(tr("cal_no_events", l), box)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet(
                f"font-family: '{t.font_family}'; font-size: {max(11, t.font_size)}px; font-weight: 500;"
                f" color: rgba({mr_c}, {mg_c}, {mb_c}, 185); background: transparent;"
            )
            v.addWidget(lbl)

            if not self._has_external_feeds:
                cta = QPushButton(tr("cal_connect_cta", l), box)
                cta.setCursor(Qt.PointingHandCursor)
                cta.setStyleSheet(
                    f"QPushButton {{ font-family: '{t.font_family}'; font-size: 11px; font-weight: 500;"
                    f" color: rgb({ar_c}, {ag_c}, {ab_c}); background: rgba({ar_c}, {ag_c}, {ab_c}, 20);"
                    " border: none; border-radius: 6px; padding: 5px 10px; }"
                    f"QPushButton:hover {{ background: rgba({ar_c}, {ag_c}, {ab_c}, 38); }}"
                )
                cta.clicked.connect(self.settings_requested.emit)
                v.addWidget(cta, 0, Qt.AlignCenter)

            self._sched_layout.addWidget(box)
            self._sched_layout.addStretch(1)
            return

        now = datetime.now()
        for ev in day_events:
            is_now = sel == today and not ev.all_day and ev.start <= now <= ev.end
            row = _ScheduleEventRow(
                ev=ev,
                lang=l,
                font_family=t.font_family,
                font_size=t.font_size,
                text_color=t.text_color,
                muted_color=t.muted_text_color,
                accent_color=t.accent_color,
                light_glass=light,
                is_now=is_now,
                parent=self._sched_container,
            )
            self._sched_layout.addWidget(row)

        self._sched_layout.addStretch(1)
