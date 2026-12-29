"""Main frameless Apple-minimalist frosted-glass desktop agenda widget."""

from __future__ import annotations

import os
import subprocess
from datetime import date
from urllib.parse import quote

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..calendar_sync import tasks_to_calendar_events
from ..i18n import format_header_date, tr
from ..macos_effects import IS_MAC, apply_macos_window_layer
from ..models import AppConfig, CalendarEvent, Horizon, TaskItem, TaskStatus
from ..platform_utils import open_path_in_os
from ..queue_engine import (
    compute_counts,
    compute_routine_progress,
    filter_and_sort_tasks,
    load_all_tasks,
)
from ..routines import check_and_reset_routines, is_routine_active_now
from ..win32_effects import (
    IS_WIN,
    WM_HOTKEY,
    WM_WINDOWPOSCHANGING,
    apply_rounded_region,
    apply_window_blur,
    attach_owner_to_desktop,
    enforce_bottom_on_pos_changing,
    register_global_hotkey,
    send_to_desktop_bottom,
    set_toolwindow_style,
    set_topmost,
    unregister_global_hotkey,
)
from ..writer import (
    add_substep,
    move_task_to_completed,
    reset_routine_file,
    restore_file_content,
    restore_line,
    set_task_status,
)
from .calendar_popover import CrystalCalendarView
from .glass_backdrop import FrostedWallpaperBackdrop
from .icons import vector_icon
from .task_card import TaskCard
from .theme import (
    build_widget_stylesheet,
    density_metrics,
    hex_to_rgb,
    is_light_glass_theme,
)

HOTKEY_QUICK_ADD_ID = 0x51A1


def _horizon_label(h: Horizon, lang: str) -> str:
    key = {
        Horizon.OVERDUE: "horizon_overdue",
        Horizon.TODAY: "horizon_today",
        Horizon.UPCOMING: "horizon_upcoming",
        Horizon.SCHEDULED: "horizon_scheduled",
        Horizon.SOMEDAY: "horizon_someday",
    }[h]
    return tr(key, lang)


class MolassesListCanvas(QWidget):
    """Paints viscous, trajectory-following per-row glass illumination at 60fps (0% CPU idle)."""

    def __init__(self, theme_getter, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme_getter = theme_getter
        self._rows: list[QWidget] = []
        self._row_glow: dict[int, float] = {}
        self._target_row: QWidget | None = None

        self._wave_y: float = 0.0
        self._wave_h: float = 28.0
        self._tgt_y: float = 0.0
        self._tgt_h: float = 28.0
        self._wave_alpha: float = 0.0
        self._tgt_alpha: float = 0.0
        self._has_position: bool = False

        self._timer = QTimer(self)
        self._timer.setInterval(16)  # ~60 FPS
        self._timer.timeout.connect(self._step)

    def reset_rows(self) -> None:
        self._rows.clear()
        self._row_glow.clear()
        self._target_row = None
        self._tgt_alpha = 0.0
        self._wave_alpha = 0.0
        self._has_position = False
        self._timer.stop()
        self.update()

    def register_row(self, row_widget: QWidget) -> None:
        self._rows.append(row_widget)
        self._row_glow[id(row_widget)] = 0.0

    def set_hover_row(self, row_widget: QWidget) -> None:
        if row_widget not in self._rows:
            return
        self._target_row = row_widget
        g = row_widget.geometry()
        self._tgt_y = float(g.y())
        self._tgt_h = float(max(18, g.height()))
        self._tgt_alpha = 1.0
        if not self._has_position or self._wave_alpha < 0.02:
            # First entry from rest: softly bloom at target row without flying from y=0
            self._wave_y = self._tgt_y
            self._wave_h = self._tgt_h
            self._has_position = True
        if not self._timer.isActive():
            self._timer.start()

    def clear_hover_row(self, row_widget: QWidget | None = None) -> None:
        if row_widget is not None and self._target_row is not row_widget:
            return
        self._target_row = None
        self._tgt_alpha = 0.0
        if not self._timer.isActive():
            self._timer.start()

    def _step(self) -> None:
        # Refresh target geometry in case a drawer expanded
        if self._target_row is not None and self._target_row in self._rows:
            g = self._target_row.geometry()
            self._tgt_y = float(g.y())
            self._tgt_h = float(max(18, g.height()))

        # Viscous molasses glide driven by theme.molasses (0% = instant, 65% = signature, 100% = ultra-thick)
        theme = self._theme_getter()
        mol = max(0, min(100, int(getattr(theme, "molasses", 65))))
        if mol == 0:
            pos_k = 1.0
            h_k = 1.0
            attack_k = 1.0
            decay_k = 0.55
            alpha_k = 1.0 if self._tgt_alpha > self._wave_alpha else 0.55
        else:
            m = mol / 100.0
            pos_k = 0.65 * (0.068 ** m)
            h_k = min(1.0, pos_k * 1.4)
            attack_k = 0.70 * (0.105 ** m)
            decay_k = 0.42 * (0.065 ** m)
            alpha_k = (
                0.60 * (0.10 ** m)
                if self._tgt_alpha > self._wave_alpha
                else 0.40 * (0.075 ** m)
            )

        self._wave_y += (self._tgt_y - self._wave_y) * pos_k
        self._wave_h += (self._tgt_h - self._wave_h) * h_k
        self._wave_alpha += (self._tgt_alpha - self._wave_alpha) * alpha_k

        wave_top = self._wave_y
        wave_bot = self._wave_y + self._wave_h

        any_active = (
            abs(self._tgt_y - self._wave_y) > 0.25
            or abs(self._tgt_h - self._wave_h) > 0.25
            or abs(self._tgt_alpha - self._wave_alpha) > 0.004
        )

        # Illuminate each element sequentially as the viscous molasses wave passes over it
        for row in self._rows:
            rid = id(row)
            g = row.geometry()
            r_top = float(g.y())
            r_bot = float(g.y() + max(1, g.height()))
            overlap = max(0.0, min(r_bot, wave_bot) - max(r_top, wave_top))
            frac = min(1.0, overlap / max(1.0, min(float(g.height()), self._wave_h)))
            desired = frac * self._wave_alpha

            cur = self._row_glow.get(rid, 0.0)
            k = attack_k if desired > cur else decay_k
            nxt = cur + (desired - cur) * k
            if nxt < 0.003 and desired == 0.0:
                nxt = 0.0
            self._row_glow[rid] = nxt
            if nxt > 0.003 or abs(desired - nxt) > 0.004:
                any_active = True

        self.update()
        if not any_active:
            if self._tgt_alpha == 0.0:
                self._wave_alpha = 0.0
                self._has_position = False
            self._timer.stop()

    def paintEvent(self, event) -> None:
        theme = self._theme_getter()
        light = is_light_glass_theme(theme)
        radius = float(theme.card_radius)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        for row in self._rows:
            glow = self._row_glow.get(id(row), 0.0)
            if glow <= 0.004:
                continue
            g = row.geometry()
            rect_f = QRectF(g).adjusted(0.5, 0.5, -0.5, -0.5)
            path = QPainterPath()
            path.addRoundedRect(rect_f, radius, radius)

            # Soft glass illumination (silky translucent frost, zero harsh edges)
            fill_grad = QLinearGradient(rect_f.topLeft(), rect_f.bottomLeft())
            if light:
                fill_grad.setColorAt(0.0, QColor(255, 255, 255, int(86 * glow)))
                fill_grad.setColorAt(1.0, QColor(255, 255, 255, int(54 * glow)))
                rim_col = QColor(255, 255, 255, int(110 * glow))
            else:
                fill_grad.setColorAt(0.0, QColor(255, 255, 255, int(28 * glow)))
                fill_grad.setColorAt(1.0, QColor(255, 255, 255, int(14 * glow)))
                rim_col = QColor(255, 255, 255, int(44 * glow))

            painter.fillPath(path, fill_grad)
            painter.setPen(QPen(rim_col, 0.9))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)


class AgendaMainWidget(QWidget):
    """Frameless Apple-grade frosted-glass desktop widget with dropdown navigation."""

    settings_requested = Signal()
    calendar_settings_requested = Signal()
    calendar_refresh_requested = Signal()
    quick_add_requested = Signal()
    config_changed = Signal()
    files_written_by_us = Signal()

    SHADOW_PAD = 10
    RESIZE_MARGIN = 8

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cfg = config
        self._backdrop = FrostedWallpaperBackdrop()
        self._all_tasks: list[TaskItem] = []
        self._expanded_uids: set[str] = set()
        self._collapsed_groups: set[str] = set()
        self._search_text: str = ""
        self._search_visible: bool = False

        self._dragging = False
        self._drag_offset = QPoint()
        self._resizing = False
        self._resize_edges = ""
        self._resize_start_geom = QRect()
        self._resize_start_pos = QPoint()
        self._peeking = False
        self._hovered = False
        self._menu_open = False

        # Inline Calendar view state (hover=peek inside widget, click=pin open)
        self._external_cal_events: list[CalendarEvent] = []
        self._has_external_feeds: bool = any(c.enabled for c in self.cfg.calendars)
        self._cal_trigger_hovered: bool = False
        self._cal_preview: bool = False
        self._cal_pinned: bool = False
        self._cal_hover_open_timer = QTimer(self)
        self._cal_hover_open_timer.setSingleShot(True)
        self._cal_hover_open_timer.setInterval(130)
        self._cal_hover_open_timer.timeout.connect(self._open_calendar_preview)
        self._cal_hover_close_timer = QTimer(self)
        self._cal_hover_close_timer.setSingleShot(True)
        self._cal_hover_close_timer.setInterval(160)
        self._cal_hover_close_timer.timeout.connect(self._maybe_close_calendar_preview)

        self._undo_info: tuple[str, int, str, str] | None = None
        self._undo_file_snapshot: tuple[str, str] | None = None
        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.setInterval(5500)
        self._undo_timer.timeout.connect(self._hide_undo_toast)

        self._focus_task: TaskItem | None = None
        self._focus_total_sec: int = max(1, self.cfg.window.pomodoro_minutes) * 60
        self._focus_left_sec: int = self._focus_total_sec
        self._focus_running: bool = False
        self._focus_timer = QTimer(self)
        self._focus_timer.setInterval(1000)
        self._focus_timer.timeout.connect(self._tick_focus_timer)

        self._last_date = date.today()
        self._last_routine_state: dict[str, bool] = {}
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(30_000)
        self._clock_timer.timeout.connect(self._on_periodic_check)
        self._clock_timer.start()

        self._setup_window_flags()
        self._build_ui()
        self.setMouseTracking(True)
        self.setMinimumSize(300, 320)
        self._apply_initial_geometry()
        self.apply_theme()
        self.reload_tasks()

    @property
    def lang(self) -> str:
        return self.cfg.window.language

    def _setup_window_flags(self) -> None:
        flags = Qt.FramelessWindowHint
        if self.cfg.window.layer_mode == "desktop":
            flags |= Qt.Tool
        elif self.cfg.window.layer_mode == "top":
            flags |= Qt.Tool | Qt.WindowStaysOnTopHint
        else:
            flags |= Qt.Window
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowTitle("GlassAgenda")

    def _apply_initial_geometry(self) -> None:
        w = max(310, self.cfg.window.width)
        h = max(360, self.cfg.window.height)
        screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1536, 824)
        x = self.cfg.window.x
        y = self.cfg.window.y
        if x < 0 or y < 0:
            x = avail.right() - w - 18
            y = avail.top() + 18
            h = min(h, max(440, avail.height() - 36))
            self.cfg.window.x = x
            self.cfg.window.y = y
            self.cfg.window.height = h
        else:
            x = max(avail.left(), min(x, avail.right() - 120))
            y = max(avail.top(), min(y, avail.bottom() - 120))
        self.setGeometry(x, y, w, h)

    def _glass_rect(self) -> QRect:
        pad = self.SHADOW_PAD if self.cfg.theme.blur_mode != "dwm_blur" else 0
        return self.rect().adjusted(pad, pad, -pad, -pad)

    def _build_ui(self) -> None:
        pad = self.SHADOW_PAD
        # Apple-tight minimal top margin right above the date & icons!
        root = QVBoxLayout(self)
        root.setContentsMargins(pad + 10, pad + 6, pad + 10, pad + 7)
        root.setSpacing(5)

        # --- Razor-clean single-line header ---
        header = QHBoxLayout()
        header.setContentsMargins(2, 0, 0, 0)
        header.setSpacing(5)

        self._lbl_date = QLabel("", self)
        self._lbl_date.setObjectName("HeaderDate")
        header.addWidget(self._lbl_date)

        self._lbl_count = QLabel("", self)
        self._lbl_count.setObjectName("HeaderCount")
        header.addWidget(self._lbl_count)

        # Delicate crystal calendar trigger right next to date & counter (hover=peek, click=pin)
        self._btn_calendar = QPushButton(self)
        self._btn_calendar.setObjectName("GlassIconBtn")
        self._btn_calendar.setCursor(Qt.PointingHandCursor)
        self._btn_calendar.installEventFilter(self)
        self._btn_calendar.clicked.connect(self._on_calendar_button_clicked)
        header.addWidget(self._btn_calendar)
        header.addStretch(1)

        # Toolbar icons live inside a dedicated container for silky fade-out at rest
        self._header_tools = QWidget(self)
        self._header_tools.setStyleSheet("background: transparent;")
        ht_lay = QHBoxLayout(self._header_tools)
        ht_lay.setContentsMargins(0, 0, 0, 0)
        ht_lay.setSpacing(3)

        self._btn_search = QPushButton(self._header_tools)
        self._btn_search.setObjectName("GlassIconBtn")
        self._btn_search.setCursor(Qt.PointingHandCursor)
        self._btn_search.clicked.connect(self._toggle_search)
        ht_lay.addWidget(self._btn_search)

        self._btn_lock = QPushButton(self._header_tools)
        self._btn_lock.setObjectName("GlassIconBtn")
        self._btn_lock.setCursor(Qt.PointingHandCursor)
        self._btn_lock.clicked.connect(self.toggle_lock)
        ht_lay.addWidget(self._btn_lock)

        self._btn_settings = QPushButton(self._header_tools)
        self._btn_settings.setObjectName("GlassIconBtn")
        self._btn_settings.setCursor(Qt.PointingHandCursor)
        self._btn_settings.clicked.connect(self.settings_requested.emit)
        ht_lay.addWidget(self._btn_settings)

        self._btn_add = QPushButton(self._header_tools)
        self._btn_add.setObjectName("GlassIconBtn")
        self._btn_add.setCursor(Qt.PointingHandCursor)
        self._btn_add.clicked.connect(self.quick_add_requested.emit)
        ht_lay.addWidget(self._btn_add)

        self._tools_opacity = QGraphicsOpacityEffect(self._header_tools)
        self._header_tools.setGraphicsEffect(self._tools_opacity)
        self._tools_anim = QPropertyAnimation(self._tools_opacity, b"opacity", self)
        self._tools_anim.setDuration(180)
        self._tools_anim.setEasingCurve(QEasingCurve.OutCubic)
        header.addWidget(self._header_tools)

        root.addLayout(header)

        sep = QFrame(self)
        sep.setObjectName("HairlineSep")
        root.addWidget(sep)

        # --- Stacked Body: Page 0 = Agenda List, Page 1 = Embedded Crystal Calendar ---
        self._body_stack = QStackedWidget(self)
        self._body_stack.setStyleSheet("background: transparent;")

        self._agenda_page = QWidget(self._body_stack)
        self._agenda_page.setStyleSheet("background: transparent;")
        agenda_v = QVBoxLayout(self._agenda_page)
        agenda_v.setContentsMargins(0, 0, 0, 0)
        agenda_v.setSpacing(5)

        # --- Active Focus / Pomodoro Banner ---
        self._focus_banner = QFrame(self._agenda_page)
        self._focus_banner.setObjectName("FocusBanner")
        fb_v = QVBoxLayout(self._focus_banner)
        fb_v.setContentsMargins(8, 5, 7, 5)
        fb_v.setSpacing(4)

        fb_top = QHBoxLayout()
        fb_top.setContentsMargins(0, 0, 0, 0)
        fb_top.setSpacing(5)

        self._lbl_timer_ico = QLabel(self._focus_banner)
        self._lbl_timer_ico.setStyleSheet("background: transparent;")
        fb_top.addWidget(self._lbl_timer_ico)

        self._lbl_timer = QLabel("25:00", self._focus_banner)
        self._lbl_timer.setStyleSheet("font-weight: 600; font-size: 12px; background: transparent;")
        fb_top.addWidget(self._lbl_timer)

        self._lbl_focus_title = QLabel("", self._focus_banner)
        self._lbl_focus_title.setStyleSheet("font-size: 11px; background: transparent;")
        self._lbl_focus_title.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        fb_top.addWidget(self._lbl_focus_title, 1)

        self._btn_timer_toggle = QPushButton(self._focus_banner)
        self._btn_timer_toggle.setObjectName("RowActionBtn")
        self._btn_timer_toggle.setCursor(Qt.PointingHandCursor)
        self._btn_timer_toggle.clicked.connect(self._toggle_focus_pause)
        fb_top.addWidget(self._btn_timer_toggle)

        self._btn_timer_done = QPushButton(self._focus_banner)
        self._btn_timer_done.setObjectName("RowActionBtn")
        self._btn_timer_done.setCursor(Qt.PointingHandCursor)
        self._btn_timer_done.clicked.connect(self._complete_focus_task)
        fb_top.addWidget(self._btn_timer_done)

        self._btn_timer_stop = QPushButton(self._focus_banner)
        self._btn_timer_stop.setObjectName("RowActionBtn")
        self._btn_timer_stop.setCursor(Qt.PointingHandCursor)
        self._btn_timer_stop.clicked.connect(self._stop_focus_timer)
        fb_top.addWidget(self._btn_timer_stop)

        fb_v.addLayout(fb_top)

        self._focus_progress = QProgressBar(self._focus_banner)
        self._focus_progress.setObjectName("ThinProgress")
        self._focus_progress.setTextVisible(False)
        fb_v.addWidget(self._focus_progress)

        self._focus_banner.hide()
        agenda_v.addWidget(self._focus_banner)

        # --- Collapsible Search Bar ---
        self._search_input = QLineEdit(self._agenda_page)
        self._search_input.setObjectName("SearchInput")
        self._search_input.setClearButtonEnabled(True)
        self._search_input.textChanged.connect(self._on_search_changed)
        self._search_input.hide()
        agenda_v.addWidget(self._search_input)

        # --- Sleek Single-Row Dropdown Controls ---
        dd_row = QHBoxLayout()
        dd_row.setContentsMargins(0, 0, 0, 0)
        dd_row.setSpacing(4)

        self._btn_horizon_dd = QPushButton(self._agenda_page)
        self._btn_horizon_dd.setObjectName("DropdownBtn")
        self._btn_horizon_dd.setCursor(Qt.PointingHandCursor)
        self._btn_horizon_dd.setLayoutDirection(Qt.RightToLeft)
        self._btn_horizon_dd.clicked.connect(self._open_horizon_menu)
        dd_row.addWidget(self._btn_horizon_dd)

        self._btn_source_dd = QPushButton(self._agenda_page)
        self._btn_source_dd.setObjectName("DropdownBtn")
        self._btn_source_dd.setCursor(Qt.PointingHandCursor)
        self._btn_source_dd.setLayoutDirection(Qt.RightToLeft)
        self._btn_source_dd.clicked.connect(self._open_source_menu)
        dd_row.addWidget(self._btn_source_dd)

        dd_row.addStretch(1)

        self._btn_group_dd = QPushButton(self._agenda_page)
        self._btn_group_dd.setObjectName("DropdownBtn")
        self._btn_group_dd.setCursor(Qt.PointingHandCursor)
        self._btn_group_dd.setLayoutDirection(Qt.RightToLeft)
        self._btn_group_dd.clicked.connect(self._open_group_menu)
        dd_row.addWidget(self._btn_group_dd)

        agenda_v.addLayout(dd_row)

        # --- Scrollable Compact Task List ---
        self._scroll = QScrollArea(self._agenda_page)
        self._scroll.setObjectName("TaskScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self._list_container = MolassesListCanvas(lambda: self.cfg.theme, self._scroll)
        self._list_layout = QVBoxLayout(self._list_container)
        self._list_layout.setContentsMargins(0, 1, 3, 4)
        self._list_layout.setSpacing(1)
        self._list_layout.addStretch(1)
        self._scroll.setWidget(self._list_container)
        agenda_v.addWidget(self._scroll, 1)

        # --- Minimal Undo Toast ---
        self._undo_toast = QFrame(self._agenda_page)
        self._undo_toast.setObjectName("UndoToast")
        ut_lay = QHBoxLayout(self._undo_toast)
        ut_lay.setContentsMargins(9, 4, 7, 4)
        ut_lay.setSpacing(8)
        self._lbl_undo = QLabel("", self._undo_toast)
        self._lbl_undo.setStyleSheet("background: transparent; font-size: 11px;")
        ut_lay.addWidget(self._lbl_undo, 1)
        self._btn_undo = QPushButton(self._undo_toast)
        self._btn_undo.setCursor(Qt.PointingHandCursor)
        self._btn_undo.setStyleSheet(
            "background: transparent; border: none; font-weight: 600; font-size: 11px; padding: 2px 4px;"
        )
        self._btn_undo.clicked.connect(self._perform_undo)
        ut_lay.addWidget(self._btn_undo)
        self._undo_toast.hide()
        agenda_v.addWidget(self._undo_toast)

        self._body_stack.addWidget(self._agenda_page)

        # Page 1: Embedded Crystal Calendar (shares exact same glass slab!)
        self._calendar_view = CrystalCalendarView(self.cfg, self._body_stack)
        self._calendar_view.refresh_requested.connect(self.calendar_refresh_requested.emit)
        self._calendar_view.settings_requested.connect(self._on_calendar_settings_clicked)
        self._calendar_view.close_requested.connect(self._close_calendar_view)
        self._body_stack.addWidget(self._calendar_view)

        root.addWidget(self._body_stack, 1)

        self.refresh_localization()
        self._refresh_icons()
        self._update_chrome_visibility(animate=False)

    def _is_chrome_idle(self) -> bool:
        return (
            self.cfg.theme.auto_hide_chrome
            and not self._hovered
            and not self._menu_open
            and not self._search_visible
            and not self._dragging
            and not self._resizing
        )

    def _update_chrome_visibility(self, animate: bool = True) -> None:
        idle = self._is_chrome_idle()
        target_op = 0.0 if idle else 1.0

        self._tools_anim.stop()
        if animate:
            self._tools_anim.setStartValue(self._tools_opacity.opacity())
            self._tools_anim.setEndValue(target_op)
            self._tools_anim.start()
        else:
            self._tools_opacity.setOpacity(target_op)

        for w in (self._btn_horizon_dd, self._btn_source_dd, self._btn_group_dd, self._scroll):
            if w.property("idle") != idle:
                w.setProperty("idle", idle)
                w.style().unpolish(w)
                w.style().polish(w)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._update_chrome_visibility(animate=True)
        self._refresh_calendar_button_icon()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._list_container.clear_hover_row()
        if not self._menu_open:
            self._update_chrome_visibility(animate=True)
        self._refresh_calendar_button_icon()
        super().leaveEvent(event)

    def refresh_localization(self) -> None:
        l = self.lang
        self._update_date_header()
        self._btn_search.setToolTip(tr("tip_search", l))
        self._btn_calendar.setToolTip(tr("tip_calendar", l))
        self._btn_lock.setToolTip(tr("tip_lock", l))
        self._btn_settings.setToolTip(tr("tip_settings", l))
        self._btn_add.setToolTip(tr("tip_add", l, hotkey=self.cfg.window.global_hotkey))
        self._search_input.setPlaceholderText(tr("search_placeholder", l))
        self._btn_timer_done.setToolTip(tr("tip_timer_done", l))
        self._btn_timer_stop.setToolTip(tr("tip_timer_stop", l))
        self._btn_undo.setText(tr("undo_btn", l))
        self.render_tasks()

    def _refresh_icons(self) -> None:
        t = self.cfg.theme
        ico_col = t.text_color
        muted_col = t.muted_text_color

        self._btn_search.setIcon(vector_icon("search", ico_col, 13, 1.35, 210))
        self._btn_search.setIconSize(QSize(12, 12))
        self._refresh_calendar_button_icon()
        self.sync_lock_button()
        self._btn_settings.setIcon(vector_icon("sliders", ico_col, 13, 1.35, 210))
        self._btn_settings.setIconSize(QSize(12, 12))
        self._btn_add.setIcon(vector_icon("plus", ico_col, 13, 1.45, 230))
        self._btn_add.setIconSize(QSize(12, 12))

        chev = vector_icon("chevron_down", muted_col, 10, 1.35, 200)
        for btn in (self._btn_horizon_dd, self._btn_source_dd, self._btn_group_dd):
            btn.setIcon(chev)
            btn.setIconSize(QSize(9, 9))

        self._lbl_timer_ico.setPixmap(
            vector_icon("clock", t.accent_color, 12, 1.35, 225).pixmap(12, 12)
        )
        self._btn_timer_toggle.setIcon(
            vector_icon("pause" if self._focus_running else "play", ico_col, 11, 1.35, 215)
        )
        self._btn_timer_toggle.setIconSize(QSize(10, 10))
        self._btn_timer_done.setIcon(vector_icon("check", t.accent_color, 11, 1.4, 225))
        self._btn_timer_done.setIconSize(QSize(10, 10))
        self._btn_timer_stop.setIcon(vector_icon("close", muted_col, 10, 1.35, 200))
        self._btn_timer_stop.setIconSize(QSize(9, 9))

    # ------------------------------------------------------------------
    # Win32 Effects, Antialiased Frosted Wallpaper Glass & Desktop Layer
    # ------------------------------------------------------------------

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(35, self._apply_native_effects)

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        if self.cfg.theme.blur_mode == "frosted":
            self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_native_region()
        if self.cfg.theme.blur_mode == "frosted":
            self.update()

    def _update_native_region(self) -> None:
        if not IS_WIN:
            return
        hwnd = int(self.winId())
        dpr = self.devicePixelRatioF()
        radius_px = int(self.cfg.theme.corner_radius * dpr)
        apply_rounded_region(hwnd, radius_px, self.cfg.theme.blur_mode)

    def _apply_native_effects(self, dragging: bool = False) -> None:
        hwnd = int(self.winId())
        if IS_MAC:
            apply_macos_window_layer(hwnd, self.cfg.window.layer_mode, peeking=self._peeking)
            return
        if not IS_WIN:
            return
        t = self.cfg.theme
        apply_window_blur(hwnd, t.blur_mode, t.bg_color, t.bg_opacity, dragging=dragging)
        self._update_native_region()

        mode = self.cfg.window.layer_mode
        if mode == "desktop":
            set_toolwindow_style(hwnd, True)
            set_topmost(hwnd, False)
            if not self._peeking:
                attach_owner_to_desktop(hwnd, True)
                send_to_desktop_bottom(hwnd)
        elif mode == "top":
            attach_owner_to_desktop(hwnd, False)
            set_toolwindow_style(hwnd, True)
            set_topmost(hwnd, True)
        else:
            attach_owner_to_desktop(hwnd, False)
            set_toolwindow_style(hwnd, False)
            set_topmost(hwnd, False)

        self.register_hotkeys()

    def peek_to_front(self) -> None:
        self._peeking = True
        if not self.isVisible():
            self.show()
        hwnd = int(self.winId())
        if IS_WIN:
            attach_owner_to_desktop(hwnd, False)
            set_topmost(hwnd, True)
            set_topmost(hwnd, self.cfg.window.layer_mode == "top")
        elif IS_MAC:
            apply_macos_window_layer(hwnd, self.cfg.window.layer_mode, peeking=True)
        self.raise_()
        self.activateWindow()

    def _end_peek_to_desktop(self) -> None:
        if not self._peeking:
            return
        self._peeking = False
        hwnd = int(self.winId())
        if self.cfg.window.layer_mode == "desktop":
            if IS_WIN:
                attach_owner_to_desktop(hwnd, True)
                send_to_desktop_bottom(hwnd)
            elif IS_MAC:
                apply_macos_window_layer(hwnd, "desktop", peeking=False)

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.WindowDeactivate and self._peeking:
            QTimer.singleShot(120, self._end_peek_to_desktop)
        super().changeEvent(event)

    def register_hotkeys(self) -> None:
        if not IS_WIN:
            return
        hwnd = int(self.winId())
        hk = self.cfg.window.global_hotkey.strip()
        if hk:
            register_global_hotkey(hwnd, HOTKEY_QUICK_ADD_ID, hk)
        else:
            unregister_global_hotkey(hwnd, HOTKEY_QUICK_ADD_ID)

    def cleanup_native(self) -> None:
        self._cal_hover_open_timer.stop()
        self._cal_hover_close_timer.stop()
        if IS_WIN:
            unregister_global_hotkey(int(self.winId()), HOTKEY_QUICK_ADD_ID)

    def apply_layer_mode(self) -> None:
        was_visible = self.isVisible()
        self._setup_window_flags()
        if was_visible:
            self.show()
            QTimer.singleShot(50, self._apply_native_effects)

    def nativeEvent(self, eventType, message):
        if IS_WIN and eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            import ctypes
            from ctypes import wintypes

            msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
            if (
                msg.message == WM_WINDOWPOSCHANGING
                and self.cfg.window.layer_mode == "desktop"
                and not self._peeking
            ):
                enforce_bottom_on_pos_changing(msg.lParam)
            elif msg.message == WM_HOTKEY and msg.wParam == HOTKEY_QUICK_ADD_ID:
                self.quick_add_requested.emit()
                return True, 0
        return super().nativeEvent(eventType, message)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        t = self.cfg.theme
        g_rect = self._glass_rect()
        rect_f = QRectF(g_rect).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = float(t.corner_radius)
        light = is_light_glass_theme(t)

        # 1. Optional floating drop shadow (OFF by default -> sits flush in the wallpaper!)
        if t.window_shadow and t.blur_mode != "dwm_blur":
            shadow_steps = [(7, 4), (5, 7), (3, 12), (1.5, 18)]
            for expand, alpha in shadow_steps:
                sr = rect_f.adjusted(-expand, -expand + 1.8, expand, expand + 2.2)
                sp = QPainterPath()
                sp.addRoundedRect(sr, radius + expand * 0.55, radius + expand * 0.55)
                painter.setPen(Qt.NoPen)
                painter.fillPath(sp, QColor(0, 0, 0, alpha))

        # 2. Sub-pixel antialiased glass slab clip
        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect_f, radius, radius)

        painter.save()
        painter.setClipPath(clip_path)

        # 3. Live blurred desktop wallpaper slice + optional custom image blend
        has_custom_img = bool(t.bg_image_path) and t.bg_image_opacity > 0
        custom_pm = (
            self._backdrop.get_custom_image_pixmap(
                t.bg_image_path, g_rect.size(), t.bg_image_blur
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
                QRect(global_tl, g_rect.size()), t.blur_radius
            )
            if slice_pm is not None and not slice_pm.isNull():
                painter.drawPixmap(g_rect, slice_pm)

        if custom_pm is not None and not custom_pm.isNull():
            painter.save()
            painter.setOpacity(img_alpha)
            painter.drawPixmap(g_rect, custom_pm)
            painter.restore()

        # 4. Translucent tint + delicate Apple Liquid Glass surface sheen
        r, g, b = hex_to_rgb(t.bg_color)
        alpha = 255 if t.blur_mode == "solid" else max(0, min(255, t.bg_opacity))
        painter.fillRect(g_rect, QColor(r, g, b, alpha))

        sheen = QLinearGradient(rect_f.topLeft(), rect_f.bottomLeft())
        if light:
            sheen.setColorAt(0.0, QColor(255, 255, 255, 42))
            sheen.setColorAt(0.28, QColor(255, 255, 255, 14))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 4))
        else:
            sheen.setColorAt(0.0, QColor(255, 255, 255, 20))
            sheen.setColorAt(0.28, QColor(255, 255, 255, 5))
            sheen.setColorAt(1.0, QColor(0, 0, 0, 12))
        painter.fillRect(g_rect, sheen)

        # 5. Subtle frosted glass micro-grain
        if t.glass_grain and t.blur_mode in ("frosted", "transparent"):
            painter.drawTiledPixmap(g_rect, self._backdrop.grain_tile())

        painter.restore()

        # 6. Fragile specular glass rim
        br, bg_c, bb = hex_to_rgb(t.border_color)
        b_alpha = max(0, min(255, t.border_opacity))
        rim_grad = QLinearGradient(rect_f.topLeft(), rect_f.bottomRight())
        rim_grad.setColorAt(0.0, QColor(br, bg_c, bb, min(255, int(b_alpha * 1.65))))
        rim_grad.setColorAt(0.45, QColor(br, bg_c, bb, int(b_alpha * 0.6)))
        rim_grad.setColorAt(1.0, QColor(br, bg_c, bb, min(255, int(b_alpha * 1.05))))
        painter.setPen(QPen(rim_grad, 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(clip_path)

    # ------------------------------------------------------------------
    # Dropdown Menus
    # ------------------------------------------------------------------

    def _open_horizon_menu(self) -> None:
        l = self.lang
        counts = compute_counts(
            self._all_tasks,
            source_filter=self.cfg.window.active_source_filter,
            show_completed=self.cfg.theme.show_completed,
        )
        menu = QMenu(self)
        items = [
            ("focus", f"{tr('tab_focus', l)}  ({counts['focus']})"),
            ("upcoming", f"{tr('tab_upcoming_full', l)}  ({counts['upcoming']})"),
            ("someday", f"{tr('tab_someday_full', l)}  ({counts['someday']})"),
            ("all", f"{tr('tab_all_full', l)}  ({counts['all']})"),
        ]
        for key, label in items:
            act = menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(self.cfg.window.active_tab == key)
            act.triggered.connect(lambda _=False, k=key: self._select_tab(k))
        self._exec_dropdown_menu(
            menu, self._btn_horizon_dd.mapToGlobal(QPoint(0, self._btn_horizon_dd.height() + 4))
        )

    def _exec_dropdown_menu(self, menu: QMenu, global_pos: QPoint) -> None:
        self._menu_open = True
        try:
            menu.exec(global_pos)
        finally:
            self._menu_open = False
            self._hovered = self.rect().contains(self.mapFromGlobal(self.cursor().pos()))
            self._update_chrome_visibility(animate=True)

    def _open_source_menu(self) -> None:
        l = self.lang
        menu = QMenu(self)
        act_all = menu.addAction(tr("all_projects", l))
        act_all.setCheckable(True)
        act_all.setChecked(self.cfg.window.active_source_filter == "all")
        act_all.triggered.connect(lambda: self._select_source_filter("all"))
        menu.addSeparator()

        for src in self.cfg.sources:
            if not src.enabled:
                continue
            cnt = sum(
                1
                for t in self._all_tasks
                if t.source_id == src.id
                and (self.cfg.theme.show_completed or not t.status.is_completed)
            )
            act = menu.addAction(f"{src.name}  ({cnt})")
            act.setIcon(vector_icon("dot", src.color, 10, 1.0, 230))
            act.setCheckable(True)
            act.setChecked(self.cfg.window.active_source_filter == src.id)
            act.triggered.connect(lambda _=False, sid=src.id: self._select_source_filter(sid))
        self._exec_dropdown_menu(
            menu, self._btn_source_dd.mapToGlobal(QPoint(0, self._btn_source_dd.height() + 4))
        )

    def _open_group_menu(self) -> None:
        l = self.lang
        menu = QMenu(self)
        for key, label in [
            ("project", tr("group_project_full", l)),
            ("queue", tr("group_queue_full", l)),
            ("horizon", tr("group_horizon_full", l)),
        ]:
            act = menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(self.cfg.window.group_by == key)
            act.triggered.connect(lambda _=False, k=key: self._select_grouping(k))
        self._exec_dropdown_menu(
            menu, self._btn_group_dd.mapToGlobal(QPoint(0, self._btn_group_dd.height() + 4))
        )

    # ------------------------------------------------------------------
    # Theme & Data Rendering
    # ------------------------------------------------------------------

    def apply_theme(self) -> None:
        self.setStyleSheet(build_widget_stylesheet(self.cfg.theme))
        m = density_metrics(self.cfg.theme.density)
        self._list_layout.setSpacing(m["list_gap"])
        self._refresh_icons()
        self._apply_native_effects()
        self._update_chrome_visibility(animate=False)
        self._calendar_view.apply_theme()
        self.update()
        self.render_tasks()

    def set_external_calendar_events(
        self, events: list[CalendarEvent], has_external_feeds: bool
    ) -> None:
        self._external_cal_events = list(events)
        self._has_external_feeds = has_external_feeds
        self._sync_calendar_popover_events()

    def set_calendar_syncing(self, syncing: bool) -> None:
        self._calendar_view.set_syncing(syncing)

    def _sync_calendar_popover_events(self) -> None:
        combined = list(self._external_cal_events)
        if self.cfg.window.calendar_show_tasks:
            combined.extend(tasks_to_calendar_events(self._all_tasks))
        self._calendar_view.set_events(combined, self._has_external_feeds)

    def _refresh_calendar_button_icon(self) -> None:
        t = self.cfg.theme
        active = self._cal_pinned or self._cal_preview
        col = t.accent_color if active else t.text_color
        alpha = 240 if (active or self._cal_trigger_hovered or self._hovered) else 150
        self._btn_calendar.setIcon(vector_icon("calendar", col, 13, 1.35, alpha))
        self._btn_calendar.setIconSize(QSize(13, 13))
        self._btn_calendar.setProperty("active", self._cal_pinned)
        self._btn_calendar.style().unpolish(self._btn_calendar)
        self._btn_calendar.style().polish(self._btn_calendar)

    def _open_calendar_preview(self) -> None:
        if self._cal_pinned or not self._cal_trigger_hovered:
            return
        self._sync_calendar_popover_events()
        self._cal_preview = True
        self._calendar_view.set_pinned(False)
        self._body_stack.setCurrentIndex(1)
        self._refresh_calendar_button_icon()

    def _maybe_close_calendar_preview(self) -> None:
        if self._cal_pinned or self._cal_trigger_hovered:
            return
        if self._cal_preview:
            self._cal_preview = False
            self._body_stack.setCurrentIndex(0)
            self._refresh_calendar_button_icon()

    def _close_calendar_view(self) -> None:
        self._cal_hover_open_timer.stop()
        self._cal_hover_close_timer.stop()
        self._cal_pinned = False
        self._cal_preview = False
        self._calendar_view.set_pinned(False)
        self._body_stack.setCurrentIndex(0)
        self._refresh_calendar_button_icon()

    def _on_calendar_button_clicked(self) -> None:
        self._cal_hover_open_timer.stop()
        self._cal_hover_close_timer.stop()
        if self._cal_pinned:
            self._close_calendar_view()
        else:
            self._sync_calendar_popover_events()
            self._cal_pinned = True
            self._cal_preview = False
            self._calendar_view.set_pinned(True)
            self._body_stack.setCurrentIndex(1)
            self._refresh_calendar_button_icon()

    def _on_calendar_settings_clicked(self) -> None:
        self.calendar_settings_requested.emit()

    def reload_tasks(self) -> None:
        reset_ids = check_and_reset_routines(self.cfg.sources)
        if reset_ids:
            self.files_written_by_us.emit()
            self.config_changed.emit()
        self._last_routine_state = {
            s.id: is_routine_active_now(s) for s in self.cfg.sources if s.enabled and s.is_routine
        }
        self._all_tasks = load_all_tasks(self.cfg.sources)
        self._update_date_header()
        self._sync_calendar_popover_events()
        self.render_tasks()

    def _update_date_header(self) -> None:
        self._lbl_date.setText(format_header_date(date.today(), self.lang))

    def _on_periodic_check(self) -> None:
        needs_reload = False
        now_d = date.today()
        if now_d != self._last_date:
            self._last_date = now_d
            needs_reload = True

        # Check if any routine crossed its daily reset boundary or active time window (e.g., 22:00)
        if check_and_reset_routines(self.cfg.sources):
            self.files_written_by_us.emit()
            self.config_changed.emit()
            needs_reload = True

        cur_r_state = {
            s.id: is_routine_active_now(s) for s in self.cfg.sources if s.enabled and s.is_routine
        }
        if cur_r_state != self._last_routine_state:
            self._last_routine_state = cur_r_state
            needs_reload = True

        if needs_reload:
            self.reload_tasks()
        if self.cfg.theme.blur_mode == "frosted":
            self._backdrop.ensure_ready(self.cfg.theme.blur_radius)
            self.update()

    def _update_dropdown_labels(self, counts: dict[str, int]) -> None:
        l = self.lang
        tab_names = {
            "focus": f"{tr('tab_focus', l)} · {counts['focus']}",
            "upcoming": f"{tr('tab_upcoming', l)} · {counts['upcoming']}",
            "someday": f"{tr('tab_someday', l)} · {counts['someday']}",
            "all": f"{tr('tab_all', l)} · {counts['all']}",
        }
        self._btn_horizon_dd.setText(tab_names.get(self.cfg.window.active_tab, tr("tab_focus", l)))

        src_label = tr("all_projects", l)
        for src in self.cfg.sources:
            if src.id == self.cfg.window.active_source_filter and src.enabled:
                src_label = src.name
                break
        if src_label == tr("all_projects", l) and self.cfg.window.active_source_filter != "all":
            self.cfg.window.active_source_filter = "all"
        self._btn_source_dd.setText(src_label)

        grp_names = {
            "queue": tr("group_queue", l),
            "project": tr("group_project", l),
            "horizon": tr("group_horizon", l),
        }
        self._btn_group_dd.setText(grp_names.get(self.cfg.window.group_by, tr("group_project", l)))

        overdue_part = (
            f" · {counts['overdue']} {tr('overdue_short', l)}" if counts["overdue"] else ""
        )
        self._lbl_count.setText(f"{counts['focus']}/{counts['all']}{overdue_part}")

    def render_tasks(self) -> None:
        self._list_container.reset_rows()
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        l = self.lang
        counts = compute_counts(
            self._all_tasks,
            source_filter=self.cfg.window.active_source_filter,
            show_completed=self.cfg.theme.show_completed,
        )
        self._update_dropdown_labels(counts)

        filtered = filter_and_sort_tasks(
            self._all_tasks,
            tab=self.cfg.window.active_tab,
            source_filter=self.cfg.window.active_source_filter,
            search_query=self._search_text,
            show_completed=self.cfg.theme.show_completed,
        )

        if not self.cfg.sources:
            self._add_empty_state(
                tr("empty_no_sources_title", l), tr("empty_no_sources_desc", l)
            )
            return

        if not filtered:
            msg = tr("empty_search_desc", l) if self._search_text else tr("empty_tab_desc", l)
            self._add_empty_state(tr("empty_list_title", l), msg)
            return

        group_mode = self.cfg.window.group_by

        if group_mode == "project":
            routine_prog = compute_routine_progress(self._all_tasks)
            groups: list[tuple[str, str, list[TaskItem], bool, str]] = []
            by_src: dict[str, list[TaskItem]] = {}
            for t in filtered:
                by_src.setdefault(t.source_name or "General", []).append(t)
            # Sort so active daily routines in their time window sit at the VERY TOP
            ordered_entries = sorted(
                by_src.items(),
                key=lambda kv: (
                    0
                    if any(
                        it.is_routine and it.routine_active_now and not it.status.is_completed
                        for it in kv[1]
                    )
                    else 1,
                ),
            )
            for sname, items in ordered_entries:
                sample = items[0]
                is_r = sample.is_routine
                r_path = sample.file_path if is_r else ""
                if is_r:
                    done_c, total_c = routine_prog.get(sample.source_id, (0, len(items)))
                    win_part = f" · {sample.routine_window}" if sample.routine_window else ""
                    hdr = f"{sname}{win_part} · {done_c}/{total_c}"
                else:
                    hdr = f"{sname} · {len(items)}"
                groups.append((f"proj:{sname}", hdr, items, is_r and sample.routine_active_now, r_path))
            self._render_grouped_sections(groups, show_origin_in_row=False)

        elif group_mode == "horizon" or len({t.horizon for t in filtered}) > 1:
            groups = []
            by_h: dict[str, tuple[str, list[TaskItem]]] = {}
            for t in filtered:
                gkey = "done" if t.status.is_completed else t.horizon.name
                gtitle = tr("horizon_done", l) if t.status.is_completed else _horizon_label(t.horizon, l)
                if gkey not in by_h:
                    by_h[gkey] = (gtitle, [])
                by_h[gkey][1].append(t)
            for gkey, (gtitle, items) in by_h.items():
                groups.append((f"hor:{gkey}", f"{gtitle} · {len(items)}", items, False, ""))
            self._render_grouped_sections(groups, show_origin_in_row=True)

        else:
            for task in filtered:
                self._add_task_row(task, compact_origin=True)
            self._list_layout.addStretch(1)

    def _render_grouped_sections(
        self,
        groups: list[tuple[str, str, list[TaskItem], bool, str]],
        show_origin_in_row: bool,
    ) -> None:
        light = is_light_glass_theme(self.cfg.theme)
        for gkey, gtitle, items, is_active_routine, routine_path in groups:
            is_collapsed = gkey in self._collapsed_groups
            sec_btn = QPushButton(gtitle.upper(), self._list_container)
            sec_btn.setObjectName("SectionDropdownBtn")
            sec_btn.setCursor(Qt.PointingHandCursor)
            icon_col = (
                self.cfg.theme.accent_color
                if is_active_routine
                else self.cfg.theme.muted_text_color
            )
            sec_btn.setIcon(
                vector_icon(
                    "chevron_right" if is_collapsed else "chevron_down",
                    icon_col,
                    10,
                    1.35,
                    210,
                )
            )
            sec_btn.setIconSize(QSize(9, 9))
            if gkey == "hor:OVERDUE":
                sec_btn.setStyleSheet(f"color: {'#C8374A' if light else '#E56B7A'};")
            elif is_active_routine:
                sec_btn.setStyleSheet(f"color: {self.cfg.theme.accent_color}; font-weight: 700;")
            sec_btn.clicked.connect(lambda _=False, k=gkey: self._toggle_group(k))
            if routine_path:
                sec_btn.setContextMenuPolicy(Qt.CustomContextMenu)
                sec_btn.customContextMenuRequested.connect(
                    lambda pos, rp=routine_path, btn=sec_btn: self._show_routine_header_menu(btn, pos, rp)
                )
            sec_btn.installEventFilter(self)
            self._list_container.register_row(sec_btn)
            self._list_layout.addWidget(sec_btn)

            if not is_collapsed:
                for task in items:
                    self._add_task_row(task, compact_origin=show_origin_in_row)

        self._list_layout.addStretch(1)

    def _show_routine_header_menu(self, btn: QPushButton, pos: QPoint, routine_path: str) -> None:
        menu = QMenu(self)
        act_reset = menu.addAction(tr("routine_reset_ctx", self.lang))
        act_reset.triggered.connect(lambda: self._manual_reset_routine(routine_path))
        act_open = menu.addAction(tr("ctx_open_file", self.lang))
        act_open.triggered.connect(lambda: self._open_source_file(routine_path))
        self._exec_dropdown_menu(menu, btn.mapToGlobal(pos))

    def _manual_reset_routine(self, routine_path: str) -> None:
        self.files_written_by_us.emit()
        reset_routine_file(routine_path)
        self.reload_tasks()

    def _add_task_row(self, task: TaskItem, compact_origin: bool) -> None:
        card = TaskCard(
            task,
            self.cfg.theme,
            lang=self.lang,
            expanded=(task.uid in self._expanded_uids),
            compact_origin=compact_origin,
            parent=self._list_container,
        )
        card.status_toggled.connect(self._on_task_status_toggled)
        card.focus_requested.connect(self._start_focus_timer)
        card.open_file_requested.connect(self._open_source_file)
        card.substep_added.connect(self._on_substep_added)
        card.expand_changed.connect(self._on_expand_changed)
        card.row_hovered.connect(self._list_container.set_hover_row)
        card.row_unhovered.connect(self._list_container.clear_hover_row)
        self._list_container.register_row(card)
        self._list_layout.addWidget(card)

    def eventFilter(self, watched, event) -> bool:
        if watched is self._btn_calendar:
            if event.type() == QEvent.Enter:
                self._cal_trigger_hovered = True
                self._cal_hover_close_timer.stop()
                self._refresh_calendar_button_icon()
                if not self._cal_pinned and not self._cal_preview:
                    self._cal_hover_open_timer.start()
            elif event.type() == QEvent.Leave:
                self._cal_trigger_hovered = False
                self._cal_hover_open_timer.stop()
                self._refresh_calendar_button_icon()
                if self._cal_preview and not self._cal_pinned:
                    self._cal_hover_close_timer.start()
        elif isinstance(watched, QPushButton) and watched.objectName() == "SectionDropdownBtn":
            if event.type() == QEvent.Enter:
                self._list_container.set_hover_row(watched)
            elif event.type() == QEvent.Leave:
                self._list_container.clear_hover_row(watched)
        return super().eventFilter(watched, event)

    def _toggle_group(self, gkey: str) -> None:
        if gkey in self._collapsed_groups:
            self._collapsed_groups.remove(gkey)
        else:
            self._collapsed_groups.add(gkey)
        self.render_tasks()

    def _add_empty_state(self, title: str, desc: str) -> None:
        box = QWidget(self._list_container)
        box.setStyleSheet("background: transparent;")
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 36, 16, 16)
        v.setSpacing(4)
        t = QLabel(title, box)
        t.setAlignment(Qt.AlignCenter)
        t.setStyleSheet("font-weight: 600; font-size: 13px; background: transparent;")
        d = QLabel(desc, box)
        d.setAlignment(Qt.AlignCenter)
        d.setWordWrap(True)
        d.setObjectName("MetaQuiet")
        v.addWidget(t)
        v.addWidget(d)
        self._list_layout.addWidget(box)
        self._list_layout.addStretch(1)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _on_task_status_toggled(self, task: TaskItem, new_status: TaskStatus) -> None:
        self.files_written_by_us.emit()
        should_move = (
            new_status == TaskStatus.DONE
            and self.cfg.window.move_completed_to_done
            and task.parent_line_index is None
            and not task.is_routine
        )

        if should_move:
            ok, prev_text = move_task_to_completed(
                task.file_path,
                task.line_index,
                expected_raw=task.raw_line,
                done_heading=tr("done_section_name", self.lang),
            )
            if not ok:
                return
            self._undo_info = None
            if prev_text is not None:
                self._undo_file_snapshot = (task.file_path, prev_text)
                short = task.title if len(task.title) <= 28 else task.title[:25] + "…"
                self._lbl_undo.setText(tr("undo_done", self.lang, title=short))
                self._undo_toast.show()
                self._undo_timer.start()
            self.reload_tasks()
            return

        ok, old_line = set_task_status(
            task.file_path, task.line_index, new_status, expected_raw=task.raw_line
        )
        if not ok:
            return

        if new_status == TaskStatus.DONE and old_line is not None:
            new_line = old_line.replace("[ ]", "[x]", 1).replace("[/]", "[x]", 1)
            self._undo_file_snapshot = None
            self._undo_info = (task.file_path, task.line_index, old_line, new_line)
            short = task.title if len(task.title) <= 28 else task.title[:25] + "…"
            self._lbl_undo.setText(tr("undo_done", self.lang, title=short))
            self._undo_toast.show()
            self._undo_timer.start()

        self.reload_tasks()

    def _perform_undo(self) -> None:
        if self._undo_file_snapshot:
            fp, prev_text = self._undo_file_snapshot
            self._undo_file_snapshot = None
            self._undo_info = None
            self._undo_toast.hide()
            self._undo_timer.stop()
            self.files_written_by_us.emit()
            restore_file_content(fp, prev_text)
            self.reload_tasks()
            return

        if not self._undo_info:
            return
        fp, idx, old_ln, cur_ln = self._undo_info
        self._undo_info = None
        self._undo_toast.hide()
        self._undo_timer.stop()
        self.files_written_by_us.emit()
        restore_line(fp, idx, old_ln, current_expected=cur_ln)
        self.reload_tasks()

    def _hide_undo_toast(self) -> None:
        self._undo_toast.hide()
        self._undo_info = None
        self._undo_file_snapshot = None

    def _on_substep_added(self, task: TaskItem, step_title: str) -> None:
        self.files_written_by_us.emit()
        if add_substep(
            task.file_path, task.line_index, step_title, expected_parent_raw=task.raw_line
        ):
            self._expanded_uids.add(task.uid)
            self.reload_tasks()

    def _on_expand_changed(self, uid: str, expanded: bool) -> None:
        if expanded:
            self._expanded_uids.add(uid)
        else:
            self._expanded_uids.discard(uid)
        self.render_tasks()

    def _open_source_file(self, file_path: str) -> None:
        if not file_path or not os.path.exists(file_path):
            return
        if self.cfg.window.open_in_obsidian:
            uri = f"obsidian://open?path={quote(file_path)}"
            if QDesktopServices.openUrl(QUrl(uri)):
                return
        open_path_in_os(file_path)

    # --- Focus / Pomodoro Timer ---

    def _start_focus_timer(self, task: TaskItem) -> None:
        if task.status == TaskStatus.TODO:
            self.files_written_by_us.emit()
            set_task_status(
                task.file_path, task.line_index, TaskStatus.IN_PROGRESS, expected_raw=task.raw_line
            )
            self.reload_tasks()

        self._focus_task = task
        self._focus_total_sec = max(1, self.cfg.window.pomodoro_minutes) * 60
        self._focus_left_sec = self._focus_total_sec
        self._focus_running = True
        self._focus_progress.setRange(0, self._focus_total_sec)
        self._focus_progress.setValue(0)
        display_name = (
            task.next_step().title if (task.is_project and task.next_step()) else task.title
        )
        short = display_name if len(display_name) <= 30 else display_name[:27] + "…"
        self._lbl_focus_title.setText(short)
        self._update_timer_label()
        self._refresh_icons()
        self._focus_banner.show()
        self._focus_timer.start()

    def _tick_focus_timer(self) -> None:
        if not self._focus_running:
            return
        self._focus_left_sec = max(0, self._focus_left_sec - 1)
        self._focus_progress.setValue(self._focus_total_sec - self._focus_left_sec)
        self._update_timer_label()
        if self._focus_left_sec <= 0:
            self._focus_running = False
            self._focus_timer.stop()
            self._lbl_timer.setText("00:00")
            self._refresh_icons()

    def _update_timer_label(self) -> None:
        mins, secs = divmod(self._focus_left_sec, 60)
        self._lbl_timer.setText(f"{mins:02d}:{secs:02d}")

    def _toggle_focus_pause(self) -> None:
        if self._focus_left_sec <= 0 and self._focus_task:
            self._start_focus_timer(self._focus_task)
            return
        self._focus_running = not self._focus_running
        if self._focus_running:
            self._focus_timer.start()
        else:
            self._focus_timer.stop()
        self._refresh_icons()

    def _complete_focus_task(self) -> None:
        if self._focus_task:
            target = (
                self._focus_task.next_step()
                if (self._focus_task.is_project and self._focus_task.next_step())
                else self._focus_task
            )
            if target:
                self._on_task_status_toggled(target, TaskStatus.DONE)
        self._stop_focus_timer()

    def _stop_focus_timer(self) -> None:
        self._focus_timer.stop()
        self._focus_running = False
        self._focus_task = None
        self._focus_banner.hide()

    # --- Filters, Search, Lock ---

    def _select_tab(self, tab_key: str) -> None:
        self.cfg.window.active_tab = tab_key
        self.config_changed.emit()
        self.render_tasks()

    def _select_source_filter(self, source_id: str) -> None:
        self.cfg.window.active_source_filter = source_id
        self.config_changed.emit()
        self.render_tasks()

    def _select_grouping(self, group_key: str) -> None:
        self.cfg.window.group_by = group_key
        self.config_changed.emit()
        self.render_tasks()

    def _toggle_search(self) -> None:
        if self._cal_pinned or self._cal_preview:
            self._close_calendar_view()
        self._search_visible = not self._search_visible
        self._btn_search.setProperty("active", self._search_visible)
        self._btn_search.style().unpolish(self._btn_search)
        self._btn_search.style().polish(self._btn_search)
        if self._search_visible:
            self._search_input.show()
            self._search_input.setFocus()
        else:
            self._search_input.clear()
            self._search_input.hide()
        self._update_chrome_visibility(animate=True)

    def _on_search_changed(self, text: str) -> None:
        self._search_text = text
        self.render_tasks()

    def toggle_lock(self) -> None:
        self.cfg.window.locked = not self.cfg.window.locked
        self.sync_lock_button()
        self.config_changed.emit()

    def sync_lock_button(self) -> None:
        ico_name = "lock" if self.cfg.window.locked else "unlock"
        col = self.cfg.theme.accent_color if self.cfg.window.locked else self.cfg.theme.text_color
        self._btn_lock.setIcon(vector_icon(ico_name, col, 13, 1.35, 220))
        self._btn_lock.setIconSize(QSize(12, 12))
        self._btn_lock.setProperty("active", self.cfg.window.locked)
        self._btn_lock.style().unpolish(self._btn_lock)
        self._btn_lock.style().polish(self._btn_lock)

    # ------------------------------------------------------------------
    # Drag & Edge Resize
    # ------------------------------------------------------------------

    def _hit_test_edges(self, pos: QPoint) -> str:
        if self.cfg.window.locked:
            return ""
        g = self._glass_rect()
        m = self.RESIZE_MARGIN
        edges = ""
        if g.top() - 2 <= pos.y() <= g.top() + m:
            edges += "T"
        elif g.bottom() - m <= pos.y() <= g.bottom() + 2:
            edges += "B"
        if g.left() - 2 <= pos.x() <= g.left() + m:
            edges += "L"
        elif g.right() - m <= pos.x() <= g.right() + 2:
            edges += "R"
        return edges

    def _update_cursor_for_edges(self, edges: str) -> None:
        cursor_map = {
            "L": Qt.SizeHorCursor,
            "R": Qt.SizeHorCursor,
            "T": Qt.SizeVerCursor,
            "B": Qt.SizeVerCursor,
            "TL": Qt.SizeFDiagCursor,
            "BR": Qt.SizeFDiagCursor,
            "TR": Qt.SizeBDiagCursor,
            "BL": Qt.SizeBDiagCursor,
        }
        if edges in cursor_map:
            self.setCursor(cursor_map[edges])
        else:
            self.unsetCursor()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self.cfg.window.locked:
            pos = event.position().toPoint()
            edges = self._hit_test_edges(pos)
            if edges:
                self._resizing = True
                self._resize_edges = edges
                self._resize_start_geom = self.geometry()
                self._resize_start_pos = event.globalPosition().toPoint()
                event.accept()
                return
            g = self._glass_rect()
            child = self.childAt(pos)
            is_interactive = isinstance(child, (QPushButton, QLineEdit))
            if not is_interactive and g.contains(pos):
                # Allow natural desktop-widget dragging from header or empty glass areas
                if pos.y() <= g.top() + 62 or child in (None, self, self._list_container):
                    self._dragging = True
                    self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._resizing:
            delta = event.globalPosition().toPoint() - self._resize_start_pos
            g = QRect(self._resize_start_geom)
            min_w, min_h = self.minimumWidth(), self.minimumHeight()
            if "R" in self._resize_edges:
                g.setRight(max(g.left() + min_w, g.right() + delta.x()))
            if "B" in self._resize_edges:
                g.setBottom(max(g.top() + min_h, g.bottom() + delta.y()))
            if "L" in self._resize_edges:
                g.setLeft(min(g.right() - min_w, g.left() + delta.x()))
            if "T" in self._resize_edges:
                g.setTop(min(g.bottom() - min_h, g.top() + delta.y()))
            self.setGeometry(g)
            event.accept()
            return

        if self._dragging:
            target = event.globalPosition().toPoint() - self._drag_offset
            if self.cfg.window.snap_to_edges and not (event.modifiers() & Qt.AltModifier):
                target = self._apply_magnetic_snap(target)
            self.move(target)
            event.accept()
            return

        edges = self._hit_test_edges(event.position().toPoint())
        self._update_cursor_for_edges(edges)
        super().mouseMoveEvent(event)

    def _apply_magnetic_snap(self, pos: QPoint) -> QPoint:
        """Gently snap the glass slab to desktop screen edges and center lines."""
        screen = QGuiApplication.screenAt(pos + QPoint(self.width() // 2, self.height() // 2))
        if not screen:
            screen = QGuiApplication.primaryScreen()
        if not screen:
            return pos
        avail = screen.availableGeometry()
        pad = self.SHADOW_PAD if self.cfg.theme.blur_mode != "dwm_blur" else 0
        margin = 14
        thresh = 14

        gx_left = avail.left() + margin - pad
        gx_right = avail.right() - self.width() - margin + pad
        gx_center = avail.center().x() - self.width() // 2
        gy_top = avail.top() + margin - pad
        gy_bottom = avail.bottom() - self.height() - margin + pad
        gy_center = avail.center().y() - self.height() // 2

        x, y = pos.x(), pos.y()
        for snap_x in (gx_left, gx_right, gx_center):
            if abs(x - snap_x) <= thresh:
                x = snap_x
                break
        for snap_y in (gy_top, gy_bottom, gy_center):
            if abs(y - snap_y) <= thresh:
                y = snap_y
                break
        return QPoint(x, y)

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging or self._resizing:
            self._dragging = False
            self._resizing = False
            g = self.geometry()
            self.cfg.window.x = g.x()
            self.cfg.window.y = g.y()
            self.cfg.window.width = g.width()
            self.cfg.window.height = g.height()
            self.config_changed.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape and (self._cal_pinned or self._cal_preview):
            self._close_calendar_view()
            return
        if event.modifiers() & Qt.ControlModifier:
            if event.key() == Qt.Key_F:
                self._toggle_search()
                return
            if event.key() == Qt.Key_N:
                self.quick_add_requested.emit()
                return
            if event.key() == Qt.Key_R:
                self.reload_tasks()
                return
        super().keyPressEvent(event)
