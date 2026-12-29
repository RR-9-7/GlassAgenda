"""Fragile crystal frosted-glass Calendar Popover with exact event-count dots
and a side-by-side chronological Day Schedule pane.
"""

from __future__ import annotations

import calendar as pycal
from datetime import date, datetime, timedelta
from typing import Optional

from PySide6.QtCore import (
    QEvent,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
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
from .glass_backdrop import FrostedWallpaperBackdrop
from .icons import vector_icon
from .theme import hex_to_rgb, is_light_glass_theme


def _contrast_dot_color(hex_color: str, light_glass: bool) -> QColor:
    """Keep calendar dot tints refined yet clearly legible on both light & dark glass."""
    c = QColor(hex_color or "#7C9EE8")
    if not c.isValid():
        c = QColor("#7C9EE8")
    if light_glass:
        # Deepen pale pastel dots slightly so they stay razor-clear on Apple Light glass
        h, s, l, a = c.getHslF()
        if l > 0.52:
            c.setHslF(h, min(1.0, max(s, 0.48)), 0.42, a)
    else:
        h, s, l, a = c.getHslF()
        if l < 0.50:
            c.setHslF(h, min(1.0, max(s, 0.45)), 0.66, a)
    return c


class CrystalMonthGrid(QWidget):
    """Minimalist 7x6 HiDPI month calendar grid with exact event-count dots under each date."""

    date_selected = Signal(object)   # datetime.date
    month_delta = Signal(int)        # -1 or +1

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(244, 214)

        self._year: int = date.today().year
        self._month: int = date.today().month
        self._selected: date = date.today()
        self._hover_day: Optional[date] = None
        self._dots: dict[date, list[str]] = {}
        self._cells: list[tuple[date, QRectF]] = []
        self._lang: str = "ru"
        self._font_family: str = "Inter"
        self._text_color: str = "#F4F6FA"
        self._muted_color: str = "#BDC6D6"
        self._accent_color: str = "#D7E0F2"
        self._light_glass: bool = False

    def set_style_tokens(
        self,
        lang: str,
        font_family: str,
        text_color: str,
        muted_color: str,
        accent_color: str,
        light_glass: bool,
    ) -> None:
        self._lang = lang
        self._font_family = font_family or "Inter"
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
        start_d = first - timedelta(days=first.weekday())  # Monday-first week
        w = max(1.0, float(self.width()))
        h = max(1.0, float(self.height()))
        wd_h = 20.0
        cell_w = w / 7.0
        cell_h = (h - wd_h) / 6.0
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
        f_wd.setPixelSize(10)
        f_wd.setWeight(QFont.Medium)
        p.setFont(f_wd)
        cell_w = self.width() / 7.0
        for col, lbl in enumerate(wd_labels):
            alpha = 115 if col >= 5 else 145
            p.setPen(QColor(mr_c, mg_c, mb_c, alpha))
            p.drawText(
                QRectF(col * cell_w, 0.0, cell_w, 18.0),
                Qt.AlignHCenter | Qt.AlignVCenter,
                lbl[:2],
            )

        # 2. Day cells + exact event-count dots
        f_day = QFont(self._font_family)
        f_day.setPixelSize(11)
        f_day_bold = QFont(self._font_family)
        f_day_bold.setPixelSize(11)
        f_day_bold.setWeight(QFont.DemiBold)

        for d, rect in self._cells:
            in_month = d.month == self._month
            is_today = d == today
            is_sel = d == self._selected
            is_hov = d == self._hover_day

            pill = rect.adjusted(2.0, 1.5, -2.0, -1.5)
            pill_r = 7.0

            # Hover / Selection / Today crystal highlights
            if is_sel:
                fill_col = (
                    QColor(ar_c, ag_c, ab_c, 34)
                    if self._light_glass
                    else QColor(ar_c, ag_c, ab_c, 42)
                )
                rim_col = (
                    QColor(ar_c, ag_c, ab_c, 125)
                    if self._light_glass
                    else QColor(ar_c, ag_c, ab_c, 130)
                )
                p.setBrush(fill_col)
                p.setPen(QPen(rim_col, 1.0))
                p.drawRoundedRect(pill, pill_r, pill_r)
            elif is_hov:
                hov_col = (
                    QColor(255, 255, 255, 92)
                    if self._light_glass
                    else QColor(255, 255, 255, 24)
                )
                p.setBrush(hov_col)
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(pill, pill_r, pill_r)

            if is_today and not is_sel:
                ring_col = QColor(ar_c, ag_c, ab_c, 175 if self._light_glass else 195)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(ring_col, 1.15))
                p.drawRoundedRect(pill.adjusted(0.5, 0.5, -0.5, -0.5), pill_r, pill_r)

            # Day number
            if is_today:
                p.setFont(f_day_bold)
                p.setPen(QColor(ar_c, ag_c, ab_c, 245))
            elif is_sel:
                p.setFont(f_day_bold)
                p.setPen(QColor(tr_c, tg_c, tb_c, 250))
            elif in_month:
                p.setFont(f_day)
                p.setPen(QColor(tr_c, tg_c, tb_c, 228))
            else:
                p.setFont(f_day)
                p.setPen(QColor(mr_c, mg_c, mb_c, 78))

            num_rect = QRectF(pill.left(), pill.top() + 1.5, pill.width(), pill.height() - 9.5)
            p.drawText(num_rect, Qt.AlignHCenter | Qt.AlignVCenter, str(d.day))

            # Exact event-count dots beneath the date
            dot_colors = self._dots.get(d)
            if dot_colors:
                total = len(dot_colors)
                overflow = total > 6
                shown = dot_colors[:5] if overflow else dot_colors
                dot_d = 3.2
                gap = 2.0
                extra_w = 5.0 if overflow else 0.0
                row_w = len(shown) * dot_d + max(0, len(shown) - 1) * gap + (gap + extra_w if overflow else 0.0)
                start_x = pill.center().x() - row_w / 2.0
                cy = pill.bottom() - 4.6

                p.setPen(Qt.NoPen)
                for idx, hex_c in enumerate(shown):
                    col = _contrast_dot_color(hex_c, self._light_glass)
                    if not in_month:
                        col.setAlpha(110)
                    p.setBrush(col)
                    cx = start_x + idx * (dot_d + gap) + dot_d / 2.0
                    p.drawEllipse(QPointF(cx, cy), dot_d / 2.0, dot_d / 2.0)

                if overflow:
                    plus_x = start_x + len(shown) * (dot_d + gap) + 2.2
                    plus_col = QColor(tr_c, tg_c, tb_c, 155 if in_month else 85)
                    p.setPen(QPen(plus_col, 1.0, Qt.SolidLine, Qt.RoundCap))
                    p.drawLine(QPointF(plus_x - 1.7, cy), QPointF(plus_x + 1.7, cy))
                    p.drawLine(QPointF(plus_x, cy - 1.7), QPointF(plus_x, cy + 1.7))

        p.end()


class _ScheduleEventRow(QFrame):
    """Refined minimalist schedule row for a single event on the selected day."""

    def __init__(
        self,
        ev: CalendarEvent,
        lang: str,
        font_family: str,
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

        hov_bg = (
            "rgba(255, 255, 255, 88)"
            if light_glass
            else "rgba(255, 255, 255, 20)"
        )
        now_bg = (
            f"rgba({ar_c}, {ag_c}, {ab_c}, 22)"
            if light_glass
            else f"rgba({ar_c}, {ag_c}, {ab_c}, 26)"
        )
        base_bg = now_bg if is_now else "transparent"
        self.setStyleSheet(
            f"""
            QFrame#CalEventRow {{
                background: {base_bg};
                border-radius: 7px;
            }}
            QFrame#CalEventRow:hover {{
                background: {hov_bg};
            }}
            """
        )

        outer = QHBoxLayout(self)
        outer.setContentsMargins(6, 5, 6, 5)
        outer.setSpacing(8)

        # Left vertical 2.5px calendar color bar
        bar = QFrame(self)
        bar.setFixedWidth(3)
        bar.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        bar.setStyleSheet(
            f"background: {bar_col.name()}; border-radius: 1px;"
            if not ev.is_task
            else f"background: rgba({bar_col.red()}, {bar_col.green()}, {bar_col.blue()}, 170); border-radius: 1px;"
        )
        outer.addWidget(bar)

        body = QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(1)

        # Time & source micro-row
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
            else f"rgba({mr_c}, {mg_c}, {mb_c}, {190 if light_glass else 185})"
        )
        lbl_time.setStyleSheet(
            f"font-family: '{font_family}'; font-size: 10px; font-weight: {'600' if is_now else '500'};"
            f" color: {time_col}; background: transparent;"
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
                vector_icon("external", muted_color, 11, 1.3, 180).pixmap(QSize(11, 11))
            )
            ico.setStyleSheet("background: transparent;")
            top_row.addWidget(ico)

        body.addLayout(top_row)

        # Event title
        lbl_title = QLabel(ev.title, self)
        lbl_title.setWordWrap(True)
        lbl_title.setStyleSheet(
            f"font-family: '{font_family}'; font-size: 11.5px; font-weight: 500;"
            f" color: rgb({tr_c}, {tg_c}, {tb_c}); background: transparent;"
        )
        body.addWidget(lbl_title)

        # Subtle source / location caption
        meta_parts = [p for p in (ev.calendar_name, ev.location) if p]
        if meta_parts:
            lbl_meta = QLabel(" · ".join(meta_parts), self)
            lbl_meta.setStyleSheet(
                f"font-family: '{font_family}'; font-size: 9.5px;"
                f" color: rgba({mr_c}, {mg_c}, {mb_c}, {140 if light_glass else 145});"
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


class CrystalCalendarPopover(QWidget):
    """Floating two-pane crystal frosted-glass calendar + right-side day schedule."""

    hover_changed = Signal(bool)
    refresh_requested = Signal()
    settings_requested = Signal()
    closed_by_user = Signal()

    SHADOW_PAD = 12
    POPOVER_W = 568
    POPOVER_H = 318

    def __init__(
        self,
        config: AppConfig,
        backdrop: FrostedWallpaperBackdrop,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.cfg = config
        self._backdrop = backdrop
        self._events: list[CalendarEvent] = []
        self._pinned: bool = False
        self._syncing: bool = False
        self._has_external_feeds: bool = False

        today = date.today()
        self._view_year: int = today.year
        self._view_month: int = today.month
        self._selected_date: date = today

        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setFixedSize(
            self.POPOVER_W + self.SHADOW_PAD * 2,
            self.POPOVER_H + self.SHADOW_PAD * 2,
        )

        self._build_ui()
        self.apply_theme()

    @property
    def lang(self) -> str:
        return self.cfg.window.language

    @property
    def is_pinned(self) -> bool:
        return self._pinned

    def set_pinned(self, pinned: bool) -> None:
        self._pinned = pinned
        self._btn_close.setVisible(pinned)
        if pinned:
            self.setAttribute(Qt.WA_ShowWithoutActivating, False)
        else:
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self._refresh_icons()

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

    def show_near(self, anchor_global_rect: QRect, host_rect: QRect, pinned: bool) -> None:
        self.set_pinned(pinned)
        screen = QGuiApplication.screenAt(anchor_global_rect.center()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        w, h = self.width(), self.height()
        pad = self.SHADOW_PAD
        # Prefer opening cleanly right next to the host widget (to its right, or left if near right edge),
        # aligned with the top glass edge; fall back to directly below the header trigger.
        x_right = host_rect.right() - pad + 6
        x_left = host_rect.left() - w + pad - 6
        y_top = host_rect.top()

        if x_right + w - pad <= avail.right():
            x, y = x_right, y_top
        elif x_left + pad >= avail.left():
            x, y = x_left, y_top
        else:
            x = anchor_global_rect.left() - pad - 12
            y = anchor_global_rect.bottom() - pad + 8

        # Clamp strictly within available monitor geometry
        x = max(avail.left() - pad + 4, min(x, avail.right() - w + pad - 4))
        y = max(avail.top() - pad + 4, min(y, avail.bottom() - h + pad - 4))

        self.move(x, y)
        self._refresh_calendar_data()
        if not self.isVisible():
            self.show()
        self.raise_()
        if pinned:
            self.activateWindow()
        self.update()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        pad = self.SHADOW_PAD
        root = QHBoxLayout(self)
        root.setContentsMargins(pad + 12, pad + 10, pad + 12, pad + 10)
        root.setSpacing(12)

        # --- LEFT PANE: Minimalist Month Grid ---
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(6)

        m_hdr = QHBoxLayout()
        m_hdr.setContentsMargins(2, 0, 0, 0)
        m_hdr.setSpacing(4)

        self._lbl_month = QLabel("", self)
        self._lbl_month.setObjectName("CalMonthTitle")
        m_hdr.addWidget(self._lbl_month)

        self._btn_today = QPushButton("", self)
        self._btn_today.setObjectName("CalPillBtn")
        self._btn_today.setCursor(Qt.PointingHandCursor)
        self._btn_today.clicked.connect(self.reset_to_today)
        m_hdr.addWidget(self._btn_today)

        m_hdr.addStretch(1)

        self._btn_prev = QPushButton(self)
        self._btn_prev.setObjectName("CalIconBtn")
        self._btn_prev.setCursor(Qt.PointingHandCursor)
        self._btn_prev.clicked.connect(lambda: self._shift_month(-1))
        m_hdr.addWidget(self._btn_prev)

        self._btn_next = QPushButton(self)
        self._btn_next.setObjectName("CalIconBtn")
        self._btn_next.setCursor(Qt.PointingHandCursor)
        self._btn_next.clicked.connect(lambda: self._shift_month(1))
        m_hdr.addWidget(self._btn_next)

        left.addLayout(m_hdr)

        self._grid = CrystalMonthGrid(self)
        self._grid.date_selected.connect(self._on_date_selected)
        self._grid.month_delta.connect(self._shift_month)
        left.addWidget(self._grid, 1)

        left_box = QWidget(self)
        left_box.setStyleSheet("background: transparent;")
        left_box.setLayout(left)
        left_box.setFixedWidth(256)
        root.addWidget(left_box)

        # --- VERTICAL HAIRLINE DIVIDER ---
        self._vsep = QFrame(self)
        self._vsep.setObjectName("CalVertSep")
        self._vsep.setFixedWidth(1)
        root.addWidget(self._vsep)

        # --- RIGHT PANE: Selected Day Schedule ---
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(6)

        r_hdr = QHBoxLayout()
        r_hdr.setContentsMargins(2, 0, 0, 0)
        r_hdr.setSpacing(4)

        self._lbl_day_title = QLabel("", self)
        self._lbl_day_title.setObjectName("CalDayTitle")
        r_hdr.addWidget(self._lbl_day_title)

        self._lbl_day_cnt = QLabel("", self)
        self._lbl_day_cnt.setObjectName("CalDayCount")
        r_hdr.addWidget(self._lbl_day_cnt)

        r_hdr.addStretch(1)

        self._btn_refresh = QPushButton(self)
        self._btn_refresh.setObjectName("CalIconBtn")
        self._btn_refresh.setCursor(Qt.PointingHandCursor)
        self._btn_refresh.clicked.connect(self.refresh_requested.emit)
        r_hdr.addWidget(self._btn_refresh)

        self._btn_settings = QPushButton(self)
        self._btn_settings.setObjectName("CalIconBtn")
        self._btn_settings.setCursor(Qt.PointingHandCursor)
        self._btn_settings.clicked.connect(self.settings_requested.emit)
        r_hdr.addWidget(self._btn_settings)

        self._btn_close = QPushButton(self)
        self._btn_close.setObjectName("CalIconBtn")
        self._btn_close.setCursor(Qt.PointingHandCursor)
        self._btn_close.clicked.connect(self._on_close_clicked)
        self._btn_close.hide()
        r_hdr.addWidget(self._btn_close)

        right.addLayout(r_hdr)

        self._hsep = QFrame(self)
        self._hsep.setObjectName("CalHorizSep")
        self._hsep.setFixedHeight(1)
        right.addWidget(self._hsep)

        self._scroll = QScrollArea(self)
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

        right_box = QWidget(self)
        right_box.setStyleSheet("background: transparent;")
        right_box.setLayout(right)
        root.addWidget(right_box, 1)

    # ------------------------------------------------------------------
    # Theme & Painting (Matches AgendaMainWidget Live Frosted Glass!)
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
        btn_hov = (
            "rgba(255, 255, 255, 115)" if light else "rgba(255, 255, 255, 26)"
        )
        pill_bg = (
            f"rgba({ar_c}, {ag_c}, {ab_c}, 22)"
            if light
            else f"rgba({ar_c}, {ag_c}, {ab_c}, 26)"
        )
        sb_col = f"rgba({tr_c}, {tg_c}, {tb_c}, 48)" if light else "rgba(255, 255, 255, 42)"

        self.setStyleSheet(
            f"""
            QLabel#CalMonthTitle, QLabel#CalDayTitle {{
                font-family: "{t.font_family}", "Inter", "Segoe UI", sans-serif;
                font-size: 12.5px;
                font-weight: 600;
                color: rgb({tr_c}, {tg_c}, {tb_c});
                background: transparent;
            }}
            QLabel#CalDayCount {{
                font-family: "{t.font_family}", "Inter", "Segoe UI", sans-serif;
                font-size: 10.5px;
                font-weight: 500;
                color: rgba({mr_c}, {mg_c}, {mb_c}, {165 if light else 155});
                background: transparent;
                padding-left: 2px;
            }}
            QPushButton#CalIconBtn {{
                background: transparent;
                border: none;
                border-radius: 6px;
                min-width: 22px;
                max-width: 22px;
                min-height: 22px;
                max-height: 22px;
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
                padding: 2px 7px;
            }}
            QPushButton#CalPillBtn:hover {{
                background: {btn_hov};
            }}
            QFrame#CalVertSep, QFrame#CalHorizSep {{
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
                min-height: 20px;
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
            text_color=t.text_color,
            muted_color=t.muted_text_color,
            accent_color=t.accent_color,
            light_glass=light,
        )
        self._refresh_icons()
        self._refresh_calendar_data()
        self.update()

    def _refresh_icons(self) -> None:
        t = self.cfg.theme
        l = self.lang
        ic = t.text_color
        self._btn_prev.setIcon(vector_icon("chevron_left", ic, 13, 1.35, 215))
        self._btn_prev.setIconSize(QSize(12, 12))
        self._btn_prev.setToolTip(tr("cal_tip_prev_month", l))

        self._btn_next.setIcon(vector_icon("chevron_right", ic, 13, 1.35, 215))
        self._btn_next.setIconSize(QSize(12, 12))
        self._btn_next.setToolTip(tr("cal_tip_next_month", l))

        self._btn_refresh.setIcon(vector_icon("refresh", ic, 12, 1.3, 195))
        self._btn_refresh.setIconSize(QSize(11, 11))
        self._btn_refresh.setToolTip(
            tr("cal_syncing", l) if self._syncing else tr("cal_tip_refresh", l)
        )

        self._btn_settings.setIcon(vector_icon("sliders", ic, 12, 1.3, 195))
        self._btn_settings.setIconSize(QSize(11, 11))
        self._btn_settings.setToolTip(tr("cal_tip_settings", l))

        self._btn_close.setIcon(vector_icon("close", ic, 12, 1.35, 200))
        self._btn_close.setIconSize(QSize(10, 10))
        self._btn_close.setToolTip(tr("cal_tip_close", l))

        self._btn_today.setText(tr("cal_today", l))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        t = self.cfg.theme
        pad = self.SHADOW_PAD
        g_rect = self.rect().adjusted(pad, pad, -pad, -pad)
        rect_f = QRectF(g_rect).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = float(max(12, min(22, t.corner_radius)))
        light = is_light_glass_theme(t)

        # 1. Soft studio elevation shadow (popover floats subtly above the desktop)
        for expand, alpha in [(9, 6), (6, 10), (3.5, 16), (1.5, 22)]:
            sr = rect_f.adjusted(-expand, -expand + 2.2, expand, expand + 3.2)
            sp = QPainterPath()
            sp.addRoundedRect(sr, radius + expand * 0.45, radius + expand * 0.45)
            painter.fillPath(sp, QColor(0, 0, 0, alpha))

        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect_f, radius, radius)

        painter.save()
        painter.setClipPath(clip_path)

        # 2. Live blurred desktop wallpaper slice + optional custom image blend
        has_custom_img = bool(t.bg_image_path) and t.bg_image_opacity > 0
        custom_pm = (
            self._backdrop.get_custom_image_pixmap(
                t.bg_image_path, g_rect.size(), max(t.bg_image_blur, 6)
            )
            if has_custom_img
            else None
        )
        img_alpha = max(0, min(100, int(t.bg_image_opacity))) / 100.0

        if t.blur_mode == "frosted" and not (
            custom_pm is not None and not custom_pm.isNull() and img_alpha >= 1.0
        ):
            global_tl = self.mapToGlobal(g_rect.topLeft())
            slice_pm = self._backdrop.get_cropped_pixmap(
                QRect(global_tl, g_rect.size()), max(t.blur_radius, 8)
            )
            if slice_pm is not None and not slice_pm.isNull():
                painter.drawPixmap(g_rect, slice_pm)

        if custom_pm is not None and not custom_pm.isNull():
            painter.save()
            painter.setOpacity(img_alpha)
            painter.drawPixmap(g_rect, custom_pm)
            painter.restore()

        # 3. Translucent crystal glass tint (gentle readability floor for floating popover)
        r, g, b = hex_to_rgb(t.bg_color)
        if light:
            alpha = max(138, min(230, t.bg_opacity + 105))
            # Soft pearlescent veil so black typography stays crisp over any wallpaper/window
            painter.fillRect(g_rect, QColor(246, 245, 248, 128))
            painter.fillRect(g_rect, QColor(r, g, b, min(160, max(35, t.bg_opacity))))
        else:
            alpha = 255 if t.blur_mode == "solid" else max(185, min(245, t.bg_opacity + 38))
            painter.fillRect(g_rect, QColor(r, g, b, alpha))

        # 4. Delicate top-to-bottom specular sheen
        sheen = QLinearGradient(rect_f.topLeft(), rect_f.bottomLeft())
        if light:
            sheen.setColorAt(0.0, QColor(255, 255, 255, 64))
            sheen.setColorAt(0.32, QColor(255, 255, 255, 22))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 6))
        else:
            sheen.setColorAt(0.0, QColor(255, 255, 255, 24))
            sheen.setColorAt(0.30, QColor(255, 255, 255, 6))
            sheen.setColorAt(1.0, QColor(0, 0, 0, 14))
        painter.fillRect(g_rect, sheen)

        # 5. Subtle frosted micro-grain
        if t.glass_grain:
            painter.drawTiledPixmap(g_rect, self._backdrop.grain_tile())

        painter.restore()

        # 6. Fragile 1px crystal rim
        br, bg_c, bb = hex_to_rgb(t.border_color)
        b_alpha = max(72 if light else 48, min(255, t.border_opacity + 28))
        rim_grad = QLinearGradient(rect_f.topLeft(), rect_f.bottomRight())
        rim_grad.setColorAt(0.0, QColor(br, bg_c, bb, min(255, int(b_alpha * 1.55))))
        rim_grad.setColorAt(0.5, QColor(br, bg_c, bb, int(b_alpha * 0.65)))
        rim_grad.setColorAt(1.0, QColor(br, bg_c, bb, min(255, int(b_alpha * 1.05))))
        painter.setPen(QPen(rim_grad, 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(clip_path)

    # ------------------------------------------------------------------
    # Data & Interaction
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

        # Clear existing schedule rows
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
            v.setContentsMargins(8, 48, 8, 12)
            v.setSpacing(6)

            lbl = QLabel(tr("cal_no_events", l), box)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet(
                f"font-family: '{t.font_family}'; font-size: 12px; font-weight: 500;"
                f" color: rgba({mr_c}, {mg_c}, {mb_c}, 185); background: transparent;"
            )
            v.addWidget(lbl)

            if not self._has_external_feeds:
                cta = QPushButton(tr("cal_connect_cta", l), box)
                cta.setCursor(Qt.PointingHandCursor)
                cta.setStyleSheet(
                    f"QPushButton {{ font-family: '{t.font_family}'; font-size: 11px; font-weight: 500;"
                    f" color: rgb({ar_c}, {ag_c}, {ab_c}); background: rgba({ar_c}, {ag_c}, {ab_c}, 20);"
                    " border: none; border-radius: 6px; padding: 5px 11px; }"
                    f"QPushButton:hover {{ background: rgba({ar_c}, {ag_c}, {ab_c}, 38); }}"
                )
                cta.clicked.connect(self.settings_requested.emit)
                v.addWidget(cta, 0, Qt.AlignCenter)

            self._sched_layout.addWidget(box)
            self._sched_layout.addStretch(1)
            return

        now = datetime.now()
        for ev in day_events:
            is_now = (
                sel == today
                and not ev.all_day
                and ev.start <= now <= ev.end
            )
            row = _ScheduleEventRow(
                ev=ev,
                lang=l,
                font_family=t.font_family,
                text_color=t.text_color,
                muted_color=t.muted_text_color,
                accent_color=t.accent_color,
                light_glass=light,
                is_now=is_now,
                parent=self._sched_container,
            )
            self._sched_layout.addWidget(row)

        self._sched_layout.addStretch(1)

    def _on_close_clicked(self) -> None:
        self.set_pinned(False)
        self.hide()
        self.closed_by_user.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self._on_close_clicked()
            event.accept()
            return
        super().keyPressEvent(event)

    def enterEvent(self, event) -> None:
        self.hover_changed.emit(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.hover_changed.emit(False)
        super().leaveEvent(event)
