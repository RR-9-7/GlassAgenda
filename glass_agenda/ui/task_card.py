"""Ultra-refined, zero-jump TaskRow widget with smooth delayed overlay actions."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..i18n import format_short_month_day, tr
from ..models import Priority, TaskItem, TaskStatus, ThemeConfig
from .icons import vector_icon
from .theme import density_metrics, is_light_glass_theme


def format_due_short(
    task: TaskItem, lang: str = "ru", today: date | None = None
) -> tuple[str, bool]:
    """Return (short_label, is_overdue)."""
    if task.due_date is None:
        return (task.due_time or "", False)
    ref = today or date.today()
    delta = (task.due_date - ref).days
    t_part = f" {task.due_time}" if task.due_time else ""
    if delta < 0:
        return (tr("due_overdue_days", lang, days=abs(delta)), True)
    if delta == 0:
        if t_part:
            return (f"{tr('due_today_short', lang)}{t_part}", False)
        return (tr("due_today", lang), False)
    if delta == 1:
        return (f"{tr('due_tomorrow', lang)}{t_part}", False)
    return (f"{format_short_month_day(task.due_date, lang)}{t_part}", False)


def _priority_label(priority: Priority, lang: str) -> str:
    key = {
        Priority.CRITICAL: "prio_critical",
        Priority.HIGH: "prio_high",
        Priority.MEDIUM: "prio_medium",
        Priority.LOW: "prio_low",
    }[priority]
    return tr(key, lang)


class HairlineCheck(QPushButton):
    """Fragile 13px circular glass checkbox (hollow / inner dot / thin check)."""

    def __init__(
        self,
        status: TaskStatus,
        stroke_color: str,
        accent_color: str,
        size: int = 13,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._status = status
        self._stroke = QColor(stroke_color)
        self._accent = QColor(accent_color)
        self._size = size
        self.setFixedSize(size + 4, size + 4)
        self.setCursor(Qt.PointingHandCursor)
        self.setFlat(True)
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(2.5, 2.5, -2.5, -2.5)

        if self._status == TaskStatus.DONE:
            fill = QColor(self._accent)
            fill.setAlpha(40)
            p.setBrush(fill)
            border = QColor(self._accent)
            border.setAlpha(195)
            p.setPen(QPen(border, 1.2))
            p.drawEllipse(r)
            chk = QPen(self._accent, 1.35, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(chk)
            cx, cy = r.center().x(), r.center().y()
            p.drawLine(QPointF(cx - 2.6, cy + 0.1), QPointF(cx - 0.6, cy + 2.1))
            p.drawLine(QPointF(cx - 0.6, cy + 2.1), QPointF(cx + 2.8, cy - 2.0))
        elif self._status == TaskStatus.IN_PROGRESS:
            ring = QColor(self._accent)
            ring.setAlpha(220)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(ring, 1.25))
            p.drawEllipse(r)
            dot = r.adjusted(3.2, 3.2, -3.2, -3.2)
            p.setBrush(ring)
            p.setPen(Qt.NoPen)
            p.drawEllipse(dot)
        else:
            c = QColor(self._accent if self.underMouse() else self._stroke)
            c.setAlpha(215 if self.underMouse() else 135)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(c, 1.15))
            p.drawEllipse(r)


class PriorityDot(QWidget):
    """Minimal 4.5px luminous priority dot (invisible for low priority)."""

    def __init__(
        self,
        priority: Priority,
        lang: str = "ru",
        muted: bool = False,
        light_ui: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._priority = priority
        self._muted = muted
        self._light_ui = light_ui
        self.setFixedSize(7, 12)
        self.setToolTip(tr("prio_tooltip", lang, label=_priority_label(priority, lang)))

    def paintEvent(self, event) -> None:
        if self._priority == Priority.LOW:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if self._light_ui:
            color_map = {
                Priority.CRITICAL: "#C8374A",
                Priority.HIGH: "#B87324",
                Priority.MEDIUM: "#334155",
            }
            c = QColor(color_map.get(self._priority, self._priority.color))
        else:
            c = QColor(self._priority.color)

        if self._muted:
            c.setAlpha(60)
        elif self._priority == Priority.MEDIUM:
            c.setAlpha(105)
        else:
            c.setAlpha(220)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        d = 4.4 if self._priority in (Priority.CRITICAL, Priority.HIGH) else 3.4
        p.drawEllipse(QRectF((self.width() - d) / 2, (self.height() - d) / 2, d, d))


class TaskCard(QFrame):
    """Zero-jump minimal task row with non-layout floating overlay actions & smooth fades."""

    status_toggled = Signal(object, object)  # (TaskItem, TaskStatus)
    focus_requested = Signal(object)         # (TaskItem)
    open_file_requested = Signal(str)        # (file_path)
    substep_added = Signal(object, str)      # (TaskItem, substep_title)
    expand_changed = Signal(str, bool)       # (task.uid, expanded)
    row_hovered = Signal(object)             # (self)
    row_unhovered = Signal(object)           # (self)

    def __init__(
        self,
        task: TaskItem,
        theme: ThemeConfig,
        lang: str = "ru",
        expanded: bool = False,
        compact_origin: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.task = task
        self.theme = theme
        self.lang = lang
        self._expanded = expanded
        self._compact_origin = compact_origin
        self._light = is_light_glass_theme(theme)
        self._has_drawer = bool(task.subtasks or task.notes or task.links)

        self.setObjectName("TaskRow")
        self.setProperty("in_progress", task.status == TaskStatus.IN_PROGRESS)
        self.setProperty("expanded", expanded)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        # Gentle molasses settle delay before crossfading action icons
        mol_frac = max(0, min(100, int(getattr(theme, "molasses", 65)))) / 100.0
        self._fade_ms = int(60 + 250 * mol_frac)
        self._action_delay = QTimer(self)
        self._action_delay.setSingleShot(True)
        self._action_delay.setInterval(int(240 * mol_frac))
        self._action_delay.timeout.connect(lambda: self._animate_overlay(True))

        self._build_ui()

    def _build_ui(self) -> None:
        m = density_metrics(self.theme.density)

        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(m["row_pad_h"], m["row_pad_v"], m["row_pad_h"], m["row_pad_v"])
        vbox.setSpacing(2)

        self._top_row_widget = QWidget(self)
        self._top_row_widget.setStyleSheet("background: transparent;")
        row = QHBoxLayout(self._top_row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)

        if self._has_drawer:
            chev_name = "chevron_down" if self._expanded else "chevron_right"
            btn_exp = QPushButton(self._top_row_widget)
            btn_exp.setObjectName("RowActionBtn")
            btn_exp.setFixedSize(15, 17)
            btn_exp.setIcon(vector_icon(chev_name, self.theme.muted_text_color, 11, 1.35, 200))
            btn_exp.setIconSize(QSize(10, 10))
            btn_exp.setCursor(Qt.PointingHandCursor)
            btn_exp.setToolTip(tr("tip_expand", self.lang))
            btn_exp.clicked.connect(self._toggle_expand)
            row.addWidget(btn_exp, 0, Qt.AlignVCenter)
        else:
            spacer = QWidget(self._top_row_widget)
            spacer.setFixedWidth(15)
            spacer.setStyleSheet("background: transparent;")
            row.addWidget(spacer, 0)

        chk = HairlineCheck(
            self.task.status,
            self.theme.muted_text_color,
            self.theme.accent_color,
            size=13,
            parent=self._top_row_widget,
        )
        chk.setToolTip(tr("tip_check", self.lang))
        chk.clicked.connect(self._on_main_check)
        row.addWidget(chk, 0, Qt.AlignVCenter)

        title_lbl = QLabel(self.task.title, self._top_row_widget)
        title_lbl.setObjectName("TaskTitle")
        title_lbl.setProperty("completed", self.task.status.is_completed)
        title_lbl.setProperty("in_progress", self.task.status == TaskStatus.IN_PROGRESS)
        title_lbl.setWordWrap(True)
        title_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        row.addWidget(title_lbl, 1, Qt.AlignVCenter)

        # Quiet right metadata container (never resizes! gently crossfades under overlay on dwell)
        self._meta_widget = QWidget(self._top_row_widget)
        self._meta_widget.setStyleSheet("background: transparent;")
        right_meta = QHBoxLayout(self._meta_widget)
        right_meta.setContentsMargins(2, 0, 0, 0)
        right_meta.setSpacing(5)

        if self.theme.show_category_badges:
            origin = self._short_origin_text()
            if origin:
                orig_lbl = QLabel(origin, self._meta_widget)
                orig_lbl.setObjectName("MetaQuiet")
                orig_lbl.setToolTip(self.task.badge_text)
                right_meta.addWidget(orig_lbl, 0, Qt.AlignVCenter)

        due_txt, is_over = format_due_short(self.task, lang=self.lang)
        if due_txt:
            due_lbl = QLabel(due_txt, self._meta_widget)
            due_lbl.setObjectName("MetaQuiet")
            if is_over:
                over_col = "#C8374A" if self._light else "#E56B7A"
                due_lbl.setStyleSheet(
                    f"color: {over_col}; font-weight: 600; background: transparent;"
                )
            right_meta.addWidget(due_lbl, 0, Qt.AlignVCenter)

        if self.task.is_project:
            done_c, total_c = self.task.progress()
            frac = QLabel(f"{done_c}/{total_c}", self._meta_widget)
            frac.setObjectName("MetaQuiet")
            right_meta.addWidget(frac, 0, Qt.AlignVCenter)

        self._meta_opacity = QGraphicsOpacityEffect(self._meta_widget)
        self._meta_opacity.setOpacity(1.0)
        self._meta_widget.setGraphicsEffect(self._meta_opacity)
        self._meta_anim = QPropertyAnimation(self._meta_opacity, b"opacity", self)
        self._meta_anim.setDuration(self._fade_ms)
        self._meta_anim.setEasingCurve(QEasingCurve.OutCubic)

        row.addWidget(self._meta_widget, 0, Qt.AlignVCenter)

        pdot = PriorityDot(
            self.task.priority,
            lang=self.lang,
            muted=self.task.status.is_completed,
            light_ui=self._light,
            parent=self._top_row_widget,
        )
        row.addWidget(pdot, 0, Qt.AlignVCenter)
        vbox.addWidget(self._top_row_widget)

        # --- Non-layout Floating Action Overlay (0.00px layout shift!) ---
        self._action_overlay = QWidget(self._top_row_widget)
        ov_bg = "rgba(242, 244, 248, 175)" if self._light else "rgba(18, 22, 32, 185)"
        self._action_overlay.setStyleSheet(
            f"background: {ov_bg}; border-radius: 6px;"
        )
        ao_lay = QHBoxLayout(self._action_overlay)
        ao_lay.setContentsMargins(3, 1, 3, 1)
        ao_lay.setSpacing(2)

        if not self.task.status.is_completed:
            btn_focus = QPushButton(self._action_overlay)
            btn_focus.setObjectName("RowActionBtn")
            btn_focus.setIcon(vector_icon("play", self.theme.accent_color, 11, 1.35, 220))
            btn_focus.setIconSize(QSize(10, 10))
            btn_focus.setCursor(Qt.PointingHandCursor)
            btn_focus.setToolTip(tr("tip_focus_btn", self.lang))
            btn_focus.clicked.connect(lambda: self.focus_requested.emit(self.task))
            ao_lay.addWidget(btn_focus)

        btn_open = QPushButton(self._action_overlay)
        btn_open.setObjectName("RowActionBtn")
        btn_open.setIcon(vector_icon("external", self.theme.text_color, 11, 1.3, 210))
        btn_open.setIconSize(QSize(10, 10))
        btn_open.setCursor(Qt.PointingHandCursor)
        btn_open.setToolTip(tr("tip_open_md", self.lang))
        btn_open.clicked.connect(lambda: self.open_file_requested.emit(self.task.file_path))
        ao_lay.addWidget(btn_open)

        self._action_overlay.adjustSize()
        self._overlay_opacity = QGraphicsOpacityEffect(self._action_overlay)
        self._overlay_opacity.setOpacity(0.0)
        self._action_overlay.setGraphicsEffect(self._overlay_opacity)
        self._action_overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._overlay_anim = QPropertyAnimation(self._overlay_opacity, b"opacity", self)
        self._overlay_anim.setDuration(self._fade_ms)
        self._overlay_anim.setEasingCurve(QEasingCurve.OutCubic)

        if self.task.is_project and self.theme.show_progress_bars and not self._expanded:
            done_c, total_c = self.task.progress()
            if done_c > 0:
                bar = QProgressBar(self)
                bar.setObjectName("ThinProgress")
                bar.setRange(0, max(1, total_c))
                bar.setValue(done_c)
                bar.setTextVisible(False)
                bw = QHBoxLayout()
                bw.setContentsMargins(34, 0, 6, 0)
                bw.addWidget(bar)
                vbox.addLayout(bw)

        if (
            self.task.is_project
            and not self._expanded
            and self.theme.show_next_step
            and not self.task.status.is_completed
        ):
            nxt = self.task.next_step()
            if nxt is not None:
                ns_row = QHBoxLayout()
                ns_row.setContentsMargins(34, 1, 6, 0)
                ns_row.setSpacing(5)
                n_chk = HairlineCheck(
                    nxt.status, self.theme.muted_text_color, self.theme.accent_color, 11, self
                )
                n_chk.clicked.connect(
                    lambda _=False, st=nxt: self.status_toggled.emit(st, TaskStatus.DONE)
                )
                ns_row.addWidget(n_chk, 0, Qt.AlignVCenter)
                nl = QLabel(nxt.title, self)
                nl.setObjectName("MetaQuiet")
                nl.setWordWrap(True)
                ns_row.addWidget(nl, 1)
                vbox.addLayout(ns_row)

        if self._has_drawer and self._expanded:
            drawer = QWidget(self)
            drawer.setStyleSheet("background: transparent;")
            d_lay = QVBoxLayout(drawer)
            d_lay.setContentsMargins(33, 2, 6, 2)
            d_lay.setSpacing(m["sub_pad_v"])

            if self.task.is_project and self.theme.show_progress_bars:
                done_c, total_c = self.task.progress()
                bar = QProgressBar(drawer)
                bar.setObjectName("ThinProgress")
                bar.setRange(0, max(1, total_c))
                bar.setValue(done_c)
                bar.setTextVisible(False)
                d_lay.addWidget(bar)

            if self.task.badge_text:
                cat_lbl = QLabel(self.task.badge_text, drawer)
                cat_lbl.setObjectName("MetaQuiet")
                d_lay.addWidget(cat_lbl)

            for note in self.task.notes:
                n_lbl = QLabel(note, drawer)
                n_lbl.setWordWrap(True)
                n_lbl.setStyleSheet(
                    f"color: {self.theme.muted_text_color}; font-style: italic;"
                    f"font-size: {max(10, self.theme.font_size - 1)}px; background: transparent;"
                )
                d_lay.addWidget(n_lbl)

            for url in self.task.links:
                short_url = url.replace("https://", "").replace("http://", "").replace("www.", "")
                if len(short_url) > 40:
                    short_url = short_url[:37] + "…"
                l_btn = QPushButton(short_url, drawer)
                l_btn.setIcon(vector_icon("link", self.theme.accent_color, 11, 1.3, 220))
                l_btn.setIconSize(QSize(11, 11))
                l_btn.setCursor(Qt.PointingHandCursor)
                l_btn.setStyleSheet(
                    f"text-align: left; background: transparent; border: none;"
                    f"color: {self.theme.accent_color}; font-size: {max(10, self.theme.font_size - 1)}px;"
                    f"padding: 1px 0px;"
                )
                l_btn.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
                d_lay.addWidget(l_btn)

            self._add_subtasks_ui(self.task.subtasks, d_lay, depth=0)

            step_inp = QLineEdit(drawer)
            step_inp.setObjectName("InlineStepInput")
            step_inp.setPlaceholderText(tr("add_step_placeholder", self.lang))
            step_inp.returnPressed.connect(lambda inp=step_inp: self._submit_substep(inp))
            d_lay.addWidget(step_inp)

            vbox.addWidget(drawer)

    def _position_overlay(self) -> None:
        ow = self._action_overlay.width()
        oh = self._action_overlay.height()
        tw = self._top_row_widget.width()
        th = self._top_row_widget.height()
        # Sit cleanly right next to the priority dot, completely independent of layout!
        x = max(0, tw - ow - 12)
        y = max(0, (th - oh) // 2)
        self._action_overlay.move(x, y)
        self._action_overlay.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_overlay()

    def _animate_overlay(self, visible: bool) -> None:
        self._position_overlay()
        self._action_overlay.setAttribute(Qt.WA_TransparentForMouseEvents, not visible)

        self._overlay_anim.stop()
        self._overlay_anim.setStartValue(self._overlay_opacity.opacity())
        self._overlay_anim.setEndValue(1.0 if visible else 0.0)
        self._overlay_anim.start()

        self._meta_anim.stop()
        self._meta_anim.setStartValue(self._meta_opacity.opacity())
        self._meta_anim.setEndValue(0.0 if visible else 1.0)
        self._meta_anim.start()

    def _short_origin_text(self) -> str:
        src = self.task.source_name
        cat = self.task.category
        short_cat = cat.split(" ")[0] if cat else ""
        if len(short_cat) > 9:
            short_cat = short_cat[:8] + "…"

        if not self._compact_origin:
            return short_cat

        if short_cat and short_cat.lower() != src.lower():
            combined = f"{src} · {short_cat}" if src else short_cat
            if len(combined) > 17:
                return f"{src[:8]}·{short_cat[:7]}"
            return combined
        return src[:14]

    def _add_subtasks_ui(
        self, subtasks: list[TaskItem], layout: QVBoxLayout, depth: int
    ) -> None:
        for st in subtasks:
            row = QHBoxLayout()
            row.setContentsMargins(depth * 14, 1, 0, 1)
            row.setSpacing(5)

            s_chk = HairlineCheck(
                st.status,
                self.theme.muted_text_color,
                self.theme.accent_color,
                size=11,
                parent=self,
            )
            next_st = TaskStatus.TODO if st.status.is_completed else TaskStatus.DONE
            s_chk.clicked.connect(
                lambda _=False, item=st, ns=next_st: self.status_toggled.emit(item, ns)
            )
            row.addWidget(s_chk, 0, Qt.AlignVCenter)

            s_lbl = QLabel(st.title, self)
            s_lbl.setWordWrap(True)
            done_css = (
                f"color: {self.theme.muted_text_color}; text-decoration: line-through;"
                if st.status.is_completed
                else f"color: {self.theme.text_color};"
            )
            s_lbl.setStyleSheet(
                f"{done_css} font-size: {max(10, self.theme.font_size - 1)}px; background: transparent;"
            )
            row.addWidget(s_lbl, 1)
            layout.addLayout(row)

            if st.subtasks:
                self._add_subtasks_ui(st.subtasks, layout, depth + 1)

    def enterEvent(self, event) -> None:
        self.row_hovered.emit(self)
        self._action_delay.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._action_delay.stop()
        self._animate_overlay(False)
        self.row_unhovered.emit(self)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._has_drawer:
            child = self.childAt(event.position().toPoint())
            if not isinstance(child, (QPushButton, QLineEdit)):
                self._toggle_expand()
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if not self._has_drawer:
            self.open_file_requested.emit(self.task.file_path)
        super().mouseDoubleClickEvent(event)

    def _on_main_check(self) -> None:
        new_status = TaskStatus.TODO if self.task.status.is_completed else TaskStatus.DONE
        self.status_toggled.emit(self.task, new_status)

    def _toggle_expand(self) -> None:
        self._expanded = not self._expanded
        self.expand_changed.emit(self.task.uid, self._expanded)

    def _submit_substep(self, inp: QLineEdit) -> None:
        text = inp.text().strip()
        if text:
            inp.clear()
            self.substep_added.emit(self.task, text)

    def _show_context_menu(self, pos) -> None:
        menu = QMenu(self)
        if self.task.status.is_completed:
            a = menu.addAction(tr("ctx_restore", self.lang))
            a.triggered.connect(lambda: self.status_toggled.emit(self.task, TaskStatus.TODO))
        else:
            a = menu.addAction(tr("ctx_done", self.lang))
            a.triggered.connect(lambda: self.status_toggled.emit(self.task, TaskStatus.DONE))

        if self.task.status != TaskStatus.IN_PROGRESS:
            a2 = menu.addAction(tr("ctx_in_progress", self.lang))
            a2.triggered.connect(lambda: self.status_toggled.emit(self.task, TaskStatus.IN_PROGRESS))
        else:
            a2 = menu.addAction(tr("ctx_clear_progress", self.lang))
            a2.triggered.connect(lambda: self.status_toggled.emit(self.task, TaskStatus.TODO))

        a3 = menu.addAction(tr("ctx_timer", self.lang))
        a3.triggered.connect(lambda: self.focus_requested.emit(self.task))

        menu.addSeparator()
        a4 = menu.addAction(
            tr("ctx_collapse", self.lang) if self._expanded else tr("ctx_expand", self.lang)
        )
        a4.triggered.connect(self._toggle_expand)

        a5 = menu.addAction(tr("ctx_open_file", self.lang))
        a5.triggered.connect(lambda: self.open_file_requested.emit(self.task.file_path))
        menu.exec(self.mapToGlobal(pos))
