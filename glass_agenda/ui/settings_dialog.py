"""Minimalist bilingual SettingsDialog with live preview (RU / EN)."""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFontComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..calendar_sync import test_calendar_feed
from ..config import (
    SOURCE_COLOR_PALETTE,
    THEME_PRESETS,
    apply_preset,
    delete_custom_preset,
    is_custom_preset_key,
    is_windows_autostart_enabled,
    save_custom_preset,
    set_windows_autostart,
)
from ..i18n import tr
from ..models import AppConfig, CalendarFeedConfig, SourceConfig
from ..platform_utils import open_path_in_os
from ..queue_engine import load_all_tasks
from ..routines import format_routine_window
from ..writer import reset_routine_file
from .icons import vector_icon

SETTINGS_QSS = """
QDialog {
    background: #0D1017;
    color: #ECEFF5;
    font-family: "Inter", "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 12px;
}
QTabWidget::pane {
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 10px;
    background: #121620;
    padding: 8px;
}
QTabBar::tab {
    background: transparent;
    color: #8E97A8;
    padding: 7px 15px;
    margin-right: 4px;
    border: 1px solid transparent;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 500;
}
QTabBar::tab:hover {
    color: #E2E8F0;
}
QTabBar::tab:selected {
    background: #171C28;
    border-color: rgba(255, 255, 255, 22);
    color: #F8FAFC;
    font-weight: 600;
}
QLabel {
    color: #B4BDCD;
}
QLineEdit, QComboBox, QSpinBox, QFontComboBox {
    background: #171C28;
    border: 1px solid rgba(255, 255, 255, 24);
    border-radius: 7px;
    padding: 5px 9px;
    color: #F2F4F8;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QFontComboBox:focus {
    border-color: rgba(215, 224, 242, 110);
}
QComboBox QAbstractItemView {
    background: #151924;
    color: #F2F4F8;
    selection-background-color: rgba(255, 255, 255, 24);
    border: 1px solid rgba(255, 255, 255, 26);
}
QListWidget {
    background: #0E121A;
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 8px;
    padding: 4px;
    color: #ECEFF5;
}
QListWidget::item {
    padding: 7px 10px;
    border-radius: 6px;
    margin: 1px 0px;
}
QListWidget::item:selected {
    background: rgba(255, 255, 255, 20);
    color: #FFFFFF;
}
QPushButton {
    background: rgba(255, 255, 255, 13);
    border: 1px solid rgba(255, 255, 255, 24);
    border-radius: 7px;
    color: #E2E8F0;
    padding: 6px 12px;
    font-weight: 500;
}
QPushButton:hover {
    background: rgba(255, 255, 255, 24);
    color: #FFFFFF;
}
QPushButton#PrimaryBtn {
    background: #E2E8F0;
    border: 1px solid #E2E8F0;
    color: #0D1017;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover {
    background: #FFFFFF;
}
QPushButton#DangerBtn {
    background: rgba(229, 107, 122, 22);
    border-color: rgba(229, 107, 122, 75);
    color: #EFA3AC;
}
QPushButton#DangerBtn:hover {
    background: rgba(229, 107, 122, 42);
}
QSlider::groove:horizontal {
    height: 3px;
    background: rgba(255, 255, 255, 26);
    border-radius: 1px;
}
QSlider::handle:horizontal {
    background: #E2E8F0;
    width: 12px;
    height: 12px;
    margin: -5px 0;
    border-radius: 6px;
}
QCheckBox {
    spacing: 9px;
    color: #DDE3EE;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid rgba(255, 255, 255, 48);
    background: #171C28;
}
QCheckBox::indicator:hover {
    border-color: rgba(255, 255, 255, 110);
}
QCheckBox::indicator:checked {
    background: #E2E8F0;
    border-color: #E2E8F0;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 4px 1px;
}
QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 36);
    border-radius: 3px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(255, 255, 255, 62);
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
    height: 0px;
}
"""


def _build_settings_qss() -> str:
    candidates = [
        Path(__file__).resolve().parent.parent.parent / "assets" / "check_dark.png",
        Path(sys.executable).resolve().parent / "assets" / "check_dark.png",
        Path(sys.executable).resolve().parent / "_internal" / "assets" / "check_dark.png",
    ]
    if hasattr(sys, "_MEIPASS"):
        candidates.insert(0, Path(sys._MEIPASS) / "assets" / "check_dark.png")  # type: ignore[attr-defined]
    for p in candidates:
        if p.exists():
            url = p.as_posix()
            return SETTINGS_QSS + f'\nQCheckBox::indicator:checked {{ image: url("{url}"); }}\n'
    return SETTINGS_QSS


SETTINGS_QSS = _build_settings_qss()


class ColorButton(QPushButton):
    color_changed = Signal(str)

    def __init__(self, hex_color: str, lang: str = "ru", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._hex = hex_color
        self._lang = lang
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(26)
        self.clicked.connect(self._pick)
        self.set_color(hex_color)

    def set_color(self, hex_color: str) -> None:
        self._hex = hex_color
        c = QColor(hex_color)
        lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
        txt = "#0D1017" if lum > 155 else "#F2F4F8"
        self.setText(hex_color.upper())
        self.setStyleSheet(
            f"background: {hex_color}; color: {txt}; border: 1px solid rgba(255,255,255,40);"
            f"border-radius: 6px; padding: 2px 7px; font-size: 11px; font-weight: 600;"
        )

    def color_hex(self) -> str:
        return self._hex

    def _pick(self) -> None:
        chosen = QColorDialog.getColor(
            QColor(self._hex), self, tr("color_picker_title", self._lang)
        )
        if chosen.isValid():
            self.set_color(chosen.name())
            self.color_changed.emit(self._hex)


class SourceEditDialog(QDialog):
    def __init__(
        self, source: SourceConfig, lang: str = "ru", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.source = SourceConfig.from_dict(source.to_dict())
        self.lang = lang
        self.setWindowTitle(tr("src_title", lang))
        self.setMinimumWidth(440)
        self.setStyleSheet(SETTINGS_QSS)

        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        form = QFormLayout()
        form.setSpacing(8)

        path_row = QHBoxLayout()
        self._inp_path = QLineEdit(self.source.path, self)
        btn_browse = QPushButton(tr("src_browse", lang), self)
        btn_browse.clicked.connect(self._browse)
        path_row.addWidget(self._inp_path, 1)
        path_row.addWidget(btn_browse)
        form.addRow(tr("src_path", lang), path_row)

        self._inp_name = QLineEdit(self.source.name, self)
        self._inp_name.setPlaceholderText(tr("src_name_ph", lang))
        form.addRow(tr("src_name", lang), self._inp_name)

        color_row = QHBoxLayout()
        self._btn_color = ColorButton(self.source.color, lang, self)
        color_row.addWidget(self._btn_color)
        for sw in SOURCE_COLOR_PALETTE:
            sb = QPushButton("", self)
            sb.setFixedSize(18, 18)
            sb.setCursor(Qt.PointingHandCursor)
            sb.setStyleSheet(
                f"background: {sw}; border: 1px solid rgba(255,255,255,45); border-radius: 9px;"
            )
            sb.clicked.connect(lambda _=False, c=sw: self._btn_color.set_color(c))
            color_row.addWidget(sb)
        color_row.addStretch(1)
        form.addRow(tr("src_color", lang), color_row)

        self._cmb_horizon = QComboBox(self)
        self._cmb_horizon.addItem(tr("src_h_auto", lang), "auto")
        self._cmb_horizon.addItem(tr("src_h_today", lang), "today")
        self._cmb_horizon.addItem(tr("src_h_upcoming", lang), "upcoming")
        self._cmb_horizon.addItem(tr("src_h_someday", lang), "someday")
        idx = self._cmb_horizon.findData(self.source.default_horizon)
        self._cmb_horizon.setCurrentIndex(max(0, idx))
        form.addRow(tr("src_horizon", lang), self._cmb_horizon)

        self._chk_routine = QCheckBox(tr("src_is_routine", lang), self)
        self._chk_routine.setChecked(self.source.is_routine)
        self._chk_routine.toggled.connect(self._toggle_routine_ui)
        form.addRow("", self._chk_routine)

        rt_row = QHBoxLayout()
        rt_row.setSpacing(6)
        rt_row.addWidget(QLabel(tr("src_routine_from", lang), self))
        self._inp_r_start = QLineEdit(self.source.routine_start_time, self)
        self._inp_r_start.setPlaceholderText("22:00")
        self._inp_r_start.setFixedWidth(74)
        rt_row.addWidget(self._inp_r_start)
        rt_row.addWidget(QLabel(tr("src_routine_to", lang), self))
        self._inp_r_end = QLineEdit(self.source.routine_end_time, self)
        self._inp_r_end.setPlaceholderText("02:00")
        self._inp_r_end.setFixedWidth(74)
        rt_row.addWidget(self._inp_r_end)
        self._btn_r_reset = QPushButton(tr("src_routine_reset_now", lang), self)
        self._btn_r_reset.clicked.connect(self._reset_now)
        rt_row.addWidget(self._btn_r_reset)
        rt_row.addStretch(1)
        form.addRow(tr("src_routine_window", lang), rt_row)

        self._chk_r_hide = QCheckBox(tr("src_routine_hide", lang), self)
        self._chk_r_hide.setChecked(self.source.routine_hide_outside)
        form.addRow("", self._chk_r_hide)

        self._chk_folder = QCheckBox(tr("src_is_folder", lang), self)
        self._chk_folder.setChecked(self.source.is_folder)
        self._chk_folder.toggled.connect(self._toggle_folder_ui)
        form.addRow("", self._chk_folder)

        self._inp_pattern = QLineEdit(self.source.folder_pattern, self)
        form.addRow(tr("src_pattern", lang), self._inp_pattern)

        self._chk_plain = QCheckBox(tr("src_plain", lang), self)
        self._chk_plain.setChecked(self.source.parse_plain_lines)
        form.addRow("", self._chk_plain)

        self._chk_enabled = QCheckBox(tr("src_enabled", lang), self)
        self._chk_enabled.setChecked(self.source.enabled)
        form.addRow("", self._chk_enabled)

        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch(1)
        b_cancel = QPushButton(tr("qa_cancel", lang), self)
        b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton(tr("src_save", lang), self)
        b_ok.setObjectName("PrimaryBtn")
        b_ok.clicked.connect(self._save)
        btns.addWidget(b_cancel)
        btns.addWidget(b_ok)
        lay.addLayout(btns)

        self._toggle_folder_ui(self.source.is_folder)
        self._toggle_routine_ui(self.source.is_routine)

    def _toggle_folder_ui(self, is_folder: bool) -> None:
        self._inp_pattern.setEnabled(is_folder)

    def _toggle_routine_ui(self, is_routine: bool) -> None:
        self._inp_r_start.setEnabled(is_routine)
        self._inp_r_end.setEnabled(is_routine)
        self._chk_r_hide.setEnabled(is_routine)
        self._btn_r_reset.setEnabled(is_routine and bool(self._inp_path.text().strip()))

    def _reset_now(self) -> None:
        p = self._inp_path.text().strip()
        if p and Path(p).exists():
            reset_routine_file(p)

    def _browse(self) -> None:
        start_dir = (
            str(Path(self._inp_path.text()).parent)
            if self._inp_path.text()
            else str(Path.home() / "Documents")
        )
        if self._chk_folder.isChecked():
            path = QFileDialog.getExistingDirectory(self, tr("src_title", self.lang), start_dir)
        else:
            path, _ = QFileDialog.getOpenFileName(
                self, tr("src_title", self.lang), start_dir, "Markdown (*.md);;All files (*.*)"
            )
        if path:
            self._inp_path.setText(path)
            if not self._inp_name.text().strip():
                self._inp_name.setText(Path(path).stem)

    def _save(self) -> None:
        p = self._inp_path.text().strip()
        if not p:
            return
        self.source.path = p
        self.source.name = self._inp_name.text().strip() or Path(p).stem
        self.source.icon = ""
        self.source.color = self._btn_color.color_hex()
        self.source.default_horizon = str(self._cmb_horizon.currentData())
        self.source.is_routine = self._chk_routine.isChecked()
        self.source.routine_start_time = self._inp_r_start.text().strip()
        self.source.routine_end_time = self._inp_r_end.text().strip()
        self.source.routine_hide_outside = self._chk_r_hide.isChecked()
        self.source.is_folder = self._chk_folder.isChecked()
        self.source.folder_pattern = self._inp_pattern.text().strip() or "*.md"
        self.source.parse_plain_lines = self._chk_plain.isChecked()
        self.source.enabled = self._chk_enabled.isChecked()
        self.accept()


CALENDAR_PROVIDERS: list[tuple[str, str, str, str]] = [
    # (provider_key, label_i18n_key, help_i18n_key, default_name)
    ("google", "cal_prov_google", "cal_help_google", "Google Calendar"),
    ("icloud", "cal_prov_icloud", "cal_help_icloud", "Apple iCloud"),
    ("apple_local", "cal_prov_apple_local", "cal_help_apple_local", "Apple Calendar"),
    ("outlook", "cal_prov_outlook", "cal_help_outlook", "Outlook"),
    ("yandex", "cal_prov_yandex", "cal_help_yandex", "Yandex Calendar"),
    ("caldav", "cal_prov_caldav", "cal_help_caldav", "CalDAV"),
    ("ics", "cal_prov_ics", "cal_help_ics", "Calendar (.ics)"),
    ("local_ics", "cal_prov_local_ics", "cal_help_local_ics", "Local Calendar"),
]

CALENDAR_COLOR_PALETTE = [
    "#7C9EE8",  # Crystal Cobalt
    "#78B9A6",  # Alpine Sage
    "#C59AE0",  # Soft Lavender
    "#E0A970",  # Warm Amber
    "#DF8495",  # Dusty Rose
    "#82B7D9",  # Glacial Blue
    "#B6C48A",  # Olive Mist
    "#B8C4D4",  # Silver Slate
]


class CalendarFeedEditDialog(QDialog):
    """Guided editor for connecting Google, Apple iCloud/macOS, Outlook, Yandex, CalDAV & ICS calendars."""

    def __init__(
        self,
        feed: CalendarFeedConfig,
        lang: str = "ru",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.feed = CalendarFeedConfig.from_dict(feed.to_dict())
        self.lang = lang
        self.setWindowTitle(tr("cal_dlg_title", lang))
        self.setMinimumWidth(520)
        self.setStyleSheet(SETTINGS_QSS)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(9)

        self._cmb_provider = QComboBox(self)
        for pkey, lbl_key, _help_key, _def_name in CALENDAR_PROVIDERS:
            if pkey == "apple_local" and sys.platform != "darwin":
                continue
            self._cmb_provider.addItem(tr(lbl_key, lang), pkey)
        p_idx = self._cmb_provider.findData(self.feed.provider)
        if p_idx >= 0:
            self._cmb_provider.setCurrentIndex(p_idx)
        self._cmb_provider.currentIndexChanged.connect(self._on_provider_changed)
        form.addRow(tr("cal_provider", lang), self._cmb_provider)

        self._lbl_help = QLabel("", self)
        self._lbl_help.setWordWrap(True)
        self._lbl_help.setStyleSheet(
            "color: #93A0B8; font-size: 11px; background: rgba(255,255,255,9);"
            " border: 1px solid rgba(255,255,255,16); border-radius: 7px; padding: 7px 9px;"
        )
        form.addRow("", self._lbl_help)

        self._inp_name = QLineEdit(self.feed.name, self)
        self._inp_name.setPlaceholderText(tr("cal_name_ph", lang))
        form.addRow(tr("cal_name", lang), self._inp_name)

        self._url_row_w = QWidget(self)
        self._url_row_w.setStyleSheet("background: transparent;")
        url_row = QHBoxLayout(self._url_row_w)
        url_row.setContentsMargins(0, 0, 0, 0)
        url_row.setSpacing(6)
        self._inp_url = QLineEdit(self.feed.url, self._url_row_w)
        self._inp_url.setPlaceholderText(tr("cal_url_ph", lang))
        self._btn_browse_ics = QPushButton(tr("src_browse", lang), self._url_row_w)
        self._btn_browse_ics.clicked.connect(self._browse_ics)
        url_row.addWidget(self._inp_url, 1)
        url_row.addWidget(self._btn_browse_ics)
        self._lbl_url = QLabel(tr("cal_url", lang), self)
        form.addRow(self._lbl_url, self._url_row_w)

        self._lbl_user = QLabel(tr("cal_username", lang), self)
        self._inp_user = QLineEdit(self.feed.username, self)
        self._inp_user.setPlaceholderText("name@example.com")
        form.addRow(self._lbl_user, self._inp_user)

        self._lbl_pass = QLabel(tr("cal_password", lang), self)
        self._inp_pass = QLineEdit(self.feed.password, self)
        self._inp_pass.setEchoMode(QLineEdit.Password)
        self._inp_pass.setPlaceholderText("••••-••••-••••-••••")
        form.addRow(self._lbl_pass, self._inp_pass)

        color_row = QHBoxLayout()
        self._btn_color = ColorButton(self.feed.color, lang, self)
        color_row.addWidget(self._btn_color)
        for sw in CALENDAR_COLOR_PALETTE:
            sb = QPushButton("", self)
            sb.setFixedSize(18, 18)
            sb.setCursor(Qt.PointingHandCursor)
            sb.setStyleSheet(
                f"background: {sw}; border: 1px solid rgba(255,255,255,45); border-radius: 9px;"
            )
            sb.clicked.connect(lambda _=False, c=sw: self._btn_color.set_color(c))
            color_row.addWidget(sb)
        color_row.addStretch(1)
        form.addRow(tr("cal_color", lang), color_row)

        self._chk_enabled = QCheckBox(tr("cal_enabled", lang), self)
        self._chk_enabled.setChecked(self.feed.enabled)
        form.addRow("", self._chk_enabled)

        layout.addLayout(form)

        # Live connection test row
        test_row = QHBoxLayout()
        self._btn_test = QPushButton(tr("cal_test_btn", lang), self)
        self._btn_test.clicked.connect(self._run_test)
        test_row.addWidget(self._btn_test)
        self._lbl_test = QLabel("", self)
        self._lbl_test.setWordWrap(True)
        self._lbl_test.setStyleSheet("font-size: 11px; color: #8E98AB;")
        test_row.addWidget(self._lbl_test, 1)
        layout.addLayout(test_row)

        btns = QHBoxLayout()
        btns.addStretch(1)
        b_cancel = QPushButton(tr("qa_cancel", lang), self)
        b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton(tr("src_save", lang), self)
        b_ok.setObjectName("PrimaryBtn")
        b_ok.clicked.connect(self._save)
        btns.addWidget(b_cancel)
        btns.addWidget(b_ok)
        layout.addLayout(btns)

        self._on_provider_changed()

    def _on_provider_changed(self) -> None:
        pkey = str(self._cmb_provider.currentData() or "google")
        for k, _lk, hk, def_name in CALENDAR_PROVIDERS:
            if k == pkey:
                self._lbl_help.setText(tr(hk, self.lang))
                if not self._inp_name.text().strip():
                    self._inp_name.setText(def_name)
                break

        is_local_mac = pkey == "apple_local"
        is_local_file = pkey == "local_ics"
        show_auth = pkey in ("caldav", "icloud", "yandex")

        self._lbl_url.setVisible(not is_local_mac)
        self._url_row_w.setVisible(not is_local_mac)
        self._btn_browse_ics.setVisible(is_local_file)

        self._lbl_user.setVisible(show_auth)
        self._inp_user.setVisible(show_auth)
        self._lbl_pass.setVisible(show_auth)
        self._inp_pass.setVisible(show_auth)

        placeholders = {
            "google": "https://calendar.google.com/calendar/ical/.../basic.ics",
            "icloud": "webcal://p...-caldav.icloud.com/... или https://caldav.icloud.com/",
            "outlook": "https://outlook.live.com/owa/calendar/.../calendar.ics",
            "yandex": "https://calendar.yandex.ru/export/ical.ics?... или https://caldav.yandex.ru/",
            "caldav": "https://caldav.example.com/dav/calendars/",
            "ics": "https://.../calendar.ics",
            "local_ics": "C:/path/to/calendar.ics",
        }
        self._inp_url.setPlaceholderText(placeholders.get(pkey, tr("cal_url_ph", self.lang)))

    def _browse_ics(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("cal_prov_local_ics", self.lang),
            str(Path.home()),
            "iCalendar (*.ics);;All files (*.*)",
        )
        if path:
            self._inp_url.setText(path)
            if not self._inp_name.text().strip():
                self._inp_name.setText(Path(path).stem)

    def _collect_feed(self) -> CalendarFeedConfig:
        f = CalendarFeedConfig.from_dict(self.feed.to_dict())
        f.provider = str(self._cmb_provider.currentData() or "google")
        f.name = self._inp_name.text().strip() or "Calendar"
        f.url = self._inp_url.text().strip()
        f.username = self._inp_user.text().strip()
        f.password = self._inp_pass.text()
        f.color = self._btn_color.color_hex()
        f.enabled = self._chk_enabled.isChecked()
        return f

    def _run_test(self) -> None:
        self._lbl_test.setStyleSheet("font-size: 11px; color: #93A0B8;")
        self._lbl_test.setText(tr("cal_syncing", self.lang))
        self._btn_test.setEnabled(False)
        self.repaint()
        try:
            ok, count, err = test_calendar_feed(self._collect_feed())
            if ok:
                self._lbl_test.setStyleSheet("font-size: 11px; color: #86EFAC;")
                self._lbl_test.setText(tr("cal_test_ok", self.lang, n=count))
            else:
                self._lbl_test.setStyleSheet("font-size: 11px; color: #FDA4AF;")
                self._lbl_test.setText(tr("cal_test_err", self.lang, err=err[:110]))
        finally:
            self._btn_test.setEnabled(True)

    def _save(self) -> None:
        f = self._collect_feed()
        if f.provider != "apple_local" and not f.url:
            self._inp_url.setFocus()
            return
        self.feed = f
        self.accept()


class _SavePresetDialog(QDialog):
    """Minimalist dark-mode modal to name & save the current visual style as a custom preset."""

    def __init__(
        self, lang: str = "ru", initial_name: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("set_preset_save_title", lang))
        self.setMinimumWidth(360)
        self.setStyleSheet(SETTINGS_QSS)

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)

        lbl = QLabel(tr("set_preset_save_prompt", lang), self)
        v.addWidget(lbl)

        self._inp = QLineEdit(initial_name, self)
        self._inp.setPlaceholderText(tr("set_preset_save_ph", lang))
        self._inp.selectAll()
        self._inp.returnPressed.connect(self._accept_if_valid)
        v.addWidget(self._inp)

        btns = QHBoxLayout()
        btns.addStretch(1)
        b_cancel = QPushButton(tr("qa_cancel", lang), self)
        b_cancel.clicked.connect(self.reject)
        b_save = QPushButton(tr("src_save", lang), self)
        b_save.setObjectName("PrimaryBtn")
        b_save.clicked.connect(self._accept_if_valid)
        btns.addWidget(b_cancel)
        btns.addWidget(b_save)
        v.addLayout(btns)

    def _accept_if_valid(self) -> None:
        if self._inp.text().strip():
            self.accept()
        else:
            self._inp.setFocus()

    def preset_name(self) -> str:
        return self._inp.text().strip()


class SettingsDialog(QDialog):
    theme_changed = Signal()
    sources_changed = Signal()
    calendars_changed = Signal()
    calendar_sync_requested = Signal()
    window_settings_changed = Signal()
    language_changed = Signal()

    def __init__(
        self,
        config: AppConfig,
        parent: QWidget | None = None,
        initial_tab: int = 0,
        calendar_statuses: dict[str, dict] | None = None,
    ) -> None:
        super().__init__(parent)
        self.cfg = config
        self._syncing = False
        self._cal_statuses: dict[str, dict] = dict(calendar_statuses or {})

        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setMinimumSize(680, 700)
        self.setStyleSheet(SETTINGS_QSS)

        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(14, 14, 14, 14)
        self._root_layout.setSpacing(10)
        self._rebuild_all(active_tab=initial_tab)

    @property
    def lang(self) -> str:
        return self.cfg.window.language

    def update_calendar_statuses(self, statuses: dict[str, dict]) -> None:
        self._cal_statuses = dict(statuses)
        if hasattr(self, "_cal_list"):
            self._refresh_calendars_list()

    def _rebuild_all(self, active_tab: int = 0) -> None:
        while self._root_layout.count():
            item = self._root_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

        l = self.lang
        self.setWindowTitle(tr("set_window", l))

        self._tabs = QTabWidget(self)
        self._tabs.addTab(self._build_sources_tab(), tr("set_tab_sources", l))
        self._tabs.addTab(self._build_calendars_tab(), tr("set_tab_calendars", l))
        self._tabs.addTab(self._build_appearance_tab(), tr("set_tab_appearance", l))
        self._tabs.addTab(self._build_system_tab(), tr("set_tab_system", l))
        self._tabs.setCurrentIndex(max(0, min(active_tab, self._tabs.count() - 1)))
        self._root_layout.addWidget(self._tabs, 1)

        footer = QHBoxLayout()
        btn_guide = QPushButton(tr("set_guide", l), self)
        btn_guide.clicked.connect(self._open_markup_guide)
        footer.addWidget(btn_guide)
        footer.addStretch(1)
        btn_close = QPushButton(tr("set_done", l), self)
        btn_close.setObjectName("PrimaryBtn")
        btn_close.clicked.connect(self.accept)
        footer.addWidget(btn_close)
        self._root_layout.addLayout(footer)

        self._sync_ui_from_config()

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            child = layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
            elif child.layout():
                SettingsDialog._clear_layout(child.layout())

    def _build_sources_tab(self) -> QWidget:
        l = self.lang
        w = QWidget(self)
        v = QVBoxLayout(w)
        v.setSpacing(10)

        hint = QLabel(tr("set_sources_hint", l), w)
        hint.setWordWrap(True)
        v.addWidget(hint)

        self._src_list = QListWidget(w)
        self._src_list.itemDoubleClicked.connect(lambda _: self._edit_selected_source())
        v.addWidget(self._src_list, 1)

        btn_row = QHBoxLayout()
        b_add_file = QPushButton(tr("set_add_file", l), w)
        b_add_file.setObjectName("PrimaryBtn")
        b_add_file.clicked.connect(self._add_file_source)
        btn_row.addWidget(b_add_file)

        b_add_routine = QPushButton(tr("set_add_routine", l), w)
        b_add_routine.clicked.connect(self._add_routine_source)
        btn_row.addWidget(b_add_routine)

        b_add_dir = QPushButton(tr("set_add_folder", l), w)
        b_add_dir.clicked.connect(self._add_folder_source)
        btn_row.addWidget(b_add_dir)

        b_edit = QPushButton(tr("set_edit", l), w)
        b_edit.clicked.connect(self._edit_selected_source)
        btn_row.addWidget(b_edit)

        b_open = QPushButton(tr("set_open", l), w)
        b_open.clicked.connect(self._open_selected_source)
        btn_row.addWidget(b_open)

        b_del = QPushButton(tr("set_delete", l), w)
        b_del.setObjectName("DangerBtn")
        b_del.clicked.connect(self._delete_selected_source)
        btn_row.addWidget(b_del)

        v.addLayout(btn_row)
        return w

    def _refresh_sources_list(self) -> None:
        l = self.lang
        self._src_list.clear()
        for src in self.cfg.sources:
            tasks_cnt = len(load_all_tasks([src])) if src.enabled else 0
            if src.is_routine:
                win = format_routine_window(src.routine_start_time, src.routine_end_time)
                kind = (
                    f"{tr('set_kind_routine', l)} {win}".strip()
                    if win
                    else tr("set_kind_routine", l)
                )
            else:
                kind = tr("set_kind_folder", l) if src.is_folder else tr("set_kind_file", l)
            state = "" if src.enabled else tr("set_disabled_tag", l)
            text = f"{src.name}{state}  ·  {kind}, {tr('set_tasks_cnt', l)}: {tasks_cnt}\n{src.path}"
            item = QListWidgetItem(vector_icon("dot", src.color, 10, 1.0, 230), text)
            item.setData(Qt.UserRole, src.id)
            item.setForeground(QColor("#F2F4F8" if src.enabled else "#64748B"))
            self._src_list.addItem(item)

    def _default_browse_dir(self) -> str:
        vaults = Path.home() / "Documents" / "Vaults"
        return str(vaults) if vaults.exists() else str(Path.home() / "Documents")

    def _next_palette_color(self) -> str:
        return SOURCE_COLOR_PALETTE[len(self.cfg.sources) % len(SOURCE_COLOR_PALETTE)]

    def _add_file_source(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("src_title", self.lang), self._default_browse_dir(), "Markdown (*.md);;All files (*.*)"
        )
        if not path:
            return
        new_src = SourceConfig(
            id=uuid.uuid4().hex[:8],
            path=path,
            name=Path(path).stem.replace("Агенда_", "").replace("_", " "),
            color=self._next_palette_color(),
            icon="",
            is_folder=False,
        )
        dlg = SourceEditDialog(new_src, self.lang, self)
        if dlg.exec() == QDialog.Accepted:
            self.cfg.sources.append(dlg.source)
            self._refresh_sources_list()
            self.sources_changed.emit()

    def _add_routine_source(self) -> None:
        default_name = "Рутина_Вечерняя.md" if self.lang == "ru" else "Evening_Routine.md"
        start = str(Path(self._default_browse_dir()) / default_name)
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("set_add_routine", self.lang),
            start,
            "Markdown (*.md);;All files (*.*)",
            options=QFileDialog.DontConfirmOverwrite,
        )
        if not path:
            return
        p = Path(path)
        if not p.exists():
            starter = (
                "## Вечерняя рутина\n\n"
                "- [ ] Приглушить свет и убрать телефон\n"
                "- [ ] Проветрить комнату\n"
                "- [ ] Наметить 3 главные задачи на завтра\n"
                if self.lang == "ru"
                else "## Evening Routine\n\n"
                "- [ ] Dim lights and put phone away\n"
                "- [ ] Prep water & desk for tomorrow\n"
                "- [ ] Write top 3 priorities for tomorrow\n"
            )
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(starter, encoding="utf-8")
        new_src = SourceConfig(
            id=uuid.uuid4().hex[:8],
            path=str(p),
            name=p.stem.replace("Рутина_", "").replace("_", " "),
            color=self._next_palette_color(),
            icon="",
            is_folder=False,
            is_routine=True,
            routine_start_time="22:00",
            routine_end_time="02:00",
        )
        dlg = SourceEditDialog(new_src, self.lang, self)
        if dlg.exec() == QDialog.Accepted:
            self.cfg.sources.append(dlg.source)
            self._refresh_sources_list()
            self.sources_changed.emit()

    def _add_folder_source(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, tr("src_title", self.lang), self._default_browse_dir()
        )
        if not path:
            return
        new_src = SourceConfig(
            id=uuid.uuid4().hex[:8],
            path=path,
            name=Path(path).name,
            color=self._next_palette_color(),
            icon="",
            is_folder=True,
        )
        dlg = SourceEditDialog(new_src, self.lang, self)
        if dlg.exec() == QDialog.Accepted:
            self.cfg.sources.append(dlg.source)
            self._refresh_sources_list()
            self.sources_changed.emit()

    def _selected_source_index(self) -> int:
        row = self._src_list.currentRow()
        return row if 0 <= row < len(self.cfg.sources) else -1

    def _edit_selected_source(self) -> None:
        row = self._selected_source_index()
        if row < 0:
            return
        dlg = SourceEditDialog(self.cfg.sources[row], self.lang, self)
        if dlg.exec() == QDialog.Accepted:
            self.cfg.sources[row] = dlg.source
            self._refresh_sources_list()
            self.sources_changed.emit()

    def _open_selected_source(self) -> None:
        row = self._selected_source_index()
        if row < 0:
            return
        open_path_in_os(self.cfg.sources[row].path)

    def _delete_selected_source(self) -> None:
        row = self._selected_source_index()
        if row < 0:
            return
        self.cfg.sources.pop(row)
        self._refresh_sources_list()
        self.sources_changed.emit()

    # ------------------------------------------------------------------
    # Tab 2: Calendars (Google, Apple iCloud/macOS, Outlook, Yandex, CalDAV, ICS)
    # ------------------------------------------------------------------

    def _build_calendars_tab(self) -> QWidget:
        l = self.lang
        w = QWidget(self)
        v = QVBoxLayout(w)
        v.setSpacing(10)

        hint = QLabel(tr("cal_hint", l), w)
        hint.setWordWrap(True)
        v.addWidget(hint)

        self._cal_list = QListWidget(w)
        self._cal_list.itemDoubleClicked.connect(lambda _: self._edit_selected_calendar())
        v.addWidget(self._cal_list, 1)

        btn_row = QHBoxLayout()
        b_add = QPushButton(tr("cal_add", l), w)
        b_add.setObjectName("PrimaryBtn")
        b_add.clicked.connect(self._add_calendar_feed)
        btn_row.addWidget(b_add)

        b_edit = QPushButton(tr("set_edit", l), w)
        b_edit.clicked.connect(self._edit_selected_calendar)
        btn_row.addWidget(b_edit)

        b_del = QPushButton(tr("set_delete", l), w)
        b_del.setObjectName("DangerBtn")
        b_del.clicked.connect(self._delete_selected_calendar)
        btn_row.addWidget(b_del)

        btn_row.addStretch(1)

        b_sync = QPushButton(tr("cal_sync_now", l), w)
        b_sync.clicked.connect(self.calendar_sync_requested.emit)
        btn_row.addWidget(b_sync)

        v.addLayout(btn_row)

        opts = QHBoxLayout()
        self._chk_cal_tasks = QCheckBox(tr("cal_show_tasks", l), w)
        self._chk_cal_tasks.toggled.connect(self._on_calendar_options_changed)
        opts.addWidget(self._chk_cal_tasks, 1)

        opts.addWidget(QLabel(tr("cal_refresh_interval", l), w))
        self._spn_cal_refresh = QSpinBox(w)
        self._spn_cal_refresh.setRange(5, 120)
        self._spn_cal_refresh.setSuffix(tr("set_min_suffix", l))
        self._spn_cal_refresh.valueChanged.connect(self._on_calendar_options_changed)
        opts.addWidget(self._spn_cal_refresh)
        v.addLayout(opts)

        return w

    def _refresh_calendars_list(self) -> None:
        l = self.lang
        self._cal_list.clear()
        prov_labels = {k: tr(lk, l) for k, lk, _hk, _dn in CALENDAR_PROVIDERS}
        for feed in self.cfg.calendars:
            st = self._cal_statuses.get(feed.id)
            if st:
                if st.get("ok"):
                    st_str = f"{tr('cal_status_ok', l, n=st.get('count', 0))} ({st.get('synced_at', '')})"
                else:
                    st_str = f"{tr('cal_sync_error', l)}: {st.get('error', '')[:48]}"
            else:
                st_str = tr("cal_status_pending", l)
            state = "" if feed.enabled else tr("set_disabled_tag", l)
            p_lbl = prov_labels.get(feed.provider, feed.provider)
            sub = feed.url if feed.url else p_lbl
            text = f"{feed.name}{state}  ·  {p_lbl}  ·  {st_str}\n{sub}"
            item = QListWidgetItem(vector_icon("dot", feed.color, 10, 1.0, 235), text)
            item.setData(Qt.UserRole, feed.id)
            item.setForeground(QColor("#F2F4F8" if feed.enabled else "#64748B"))
            self._cal_list.addItem(item)

    def _selected_calendar_index(self) -> int:
        row = self._cal_list.currentRow()
        return row if 0 <= row < len(self.cfg.calendars) else -1

    def _add_calendar_feed(self) -> None:
        new_feed = CalendarFeedConfig(
            id=uuid.uuid4().hex[:8],
            name="",
            provider="google",
            url="",
            color=CALENDAR_COLOR_PALETTE[len(self.cfg.calendars) % len(CALENDAR_COLOR_PALETTE)],
            enabled=True,
        )
        dlg = CalendarFeedEditDialog(new_feed, self.lang, self)
        if dlg.exec() == QDialog.Accepted:
            self.cfg.calendars.append(dlg.feed)
            self._refresh_calendars_list()
            self.calendars_changed.emit()

    def _edit_selected_calendar(self) -> None:
        row = self._selected_calendar_index()
        if row < 0:
            return
        dlg = CalendarFeedEditDialog(self.cfg.calendars[row], self.lang, self)
        if dlg.exec() == QDialog.Accepted:
            self.cfg.calendars[row] = dlg.feed
            self._refresh_calendars_list()
            self.calendars_changed.emit()

    def _delete_selected_calendar(self) -> None:
        row = self._selected_calendar_index()
        if row < 0:
            return
        self.cfg.calendars.pop(row)
        self._refresh_calendars_list()
        self.calendars_changed.emit()

    def _on_calendar_options_changed(self, *_args) -> None:
        if self._syncing:
            return
        self.cfg.window.calendar_show_tasks = self._chk_cal_tasks.isChecked()
        self.cfg.window.calendar_refresh_minutes = self._spn_cal_refresh.value()
        self.calendars_changed.emit()

    # ------------------------------------------------------------------
    # Tab 3: Appearance
    # ------------------------------------------------------------------

    def _build_appearance_tab(self) -> QWidget:
        l = self.lang
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("background: transparent;")

        inner = QWidget(scroll)
        form = QFormLayout(inner)
        form.setSpacing(9)
        form.setContentsMargins(6, 6, 10, 10)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        self._cmb_preset = QComboBox(inner)
        self._cmb_preset.currentIndexChanged.connect(self._on_preset_selected)
        preset_row.addWidget(self._cmb_preset, 1)

        self._btn_save_preset = QPushButton(tr("set_preset_save", l), inner)
        self._btn_save_preset.clicked.connect(self._save_current_preset)
        preset_row.addWidget(self._btn_save_preset)

        self._btn_del_preset = QPushButton("", inner)
        self._btn_del_preset.setObjectName("DangerBtn")
        self._btn_del_preset.setIcon(vector_icon("close", "#EFA3AC", 12, 1.4, 220))
        self._btn_del_preset.setFixedSize(30, 28)
        self._btn_del_preset.setStyleSheet("padding: 0px;")
        self._btn_del_preset.setToolTip(tr("set_preset_delete_tip", l))
        self._btn_del_preset.clicked.connect(self._delete_selected_preset)
        preset_row.addWidget(self._btn_del_preset)

        form.addRow(tr("set_preset", l), preset_row)

        self._cmb_blur = QComboBox(inner)
        self._cmb_blur.addItem(tr("set_blur_frosted", l), "frosted")
        self._cmb_blur.addItem(tr("set_blur_dwm", l), "dwm_blur")
        self._cmb_blur.addItem(tr("set_blur_transparent", l), "transparent")
        self._cmb_blur.addItem(tr("set_blur_solid", l), "solid")
        self._cmb_blur.currentIndexChanged.connect(self._on_appearance_changed)
        form.addRow(tr("set_glass_mode", l), self._cmb_blur)

        blur_row = QHBoxLayout()
        self._sld_blur = QSlider(Qt.Horizontal, inner)
        self._sld_blur.setRange(0, 50)
        self._lbl_blur = QLabel("28 px", inner)
        self._lbl_blur.setFixedWidth(42)
        self._sld_blur.valueChanged.connect(lambda v: self._lbl_blur.setText(f"{v} px"))
        self._sld_blur.valueChanged.connect(self._on_appearance_changed)
        blur_row.addWidget(self._sld_blur, 1)
        blur_row.addWidget(self._lbl_blur)
        form.addRow(tr("set_blur_strength", l), blur_row)

        self._chk_grain = QCheckBox(tr("set_grain", l), inner)
        self._chk_grain.toggled.connect(self._on_appearance_changed)
        form.addRow("", self._chk_grain)

        # Custom background image + wallpaper blend & image blur
        img_row = QHBoxLayout()
        img_row.setSpacing(6)
        self._btn_bg_img = QPushButton(tr("set_bg_image_choose", l), inner)
        self._btn_bg_img.clicked.connect(self._choose_bg_image)
        self._lbl_bg_img = QLabel(tr("set_bg_image_none", l), inner)
        self._lbl_bg_img.setStyleSheet("color: #93A0B8; font-size: 11px;")
        self._btn_bg_img_clear = QPushButton("", inner)
        self._btn_bg_img_clear.setIcon(vector_icon("close", "#B4BDCD", 12, 1.4, 220))
        self._btn_bg_img_clear.setFixedSize(30, 28)
        self._btn_bg_img_clear.setStyleSheet("padding: 0px;")
        self._btn_bg_img_clear.setToolTip(tr("set_bg_image_clear", l))
        self._btn_bg_img_clear.clicked.connect(self._clear_bg_image)
        img_row.addWidget(self._btn_bg_img)
        img_row.addWidget(self._lbl_bg_img, 1)
        img_row.addWidget(self._btn_bg_img_clear)
        form.addRow(tr("set_bg_image", l), img_row)

        img_blend_row = QHBoxLayout()
        self._sld_img_opacity = QSlider(Qt.Horizontal, inner)
        self._sld_img_opacity.setRange(0, 100)
        self._lbl_img_opacity = QLabel("80%", inner)
        self._lbl_img_opacity.setFixedWidth(42)
        self._sld_img_opacity.valueChanged.connect(lambda v: self._lbl_img_opacity.setText(f"{v}%"))
        self._sld_img_opacity.valueChanged.connect(self._on_appearance_changed)
        img_blend_row.addWidget(self._sld_img_opacity, 1)
        img_blend_row.addWidget(self._lbl_img_opacity)
        form.addRow(tr("set_bg_image_blend", l), img_blend_row)

        img_blur_row = QHBoxLayout()
        self._sld_img_blur = QSlider(Qt.Horizontal, inner)
        self._sld_img_blur.setRange(0, 40)
        self._lbl_img_blur = QLabel("0 px", inner)
        self._lbl_img_blur.setFixedWidth(42)
        self._sld_img_blur.valueChanged.connect(lambda v: self._lbl_img_blur.setText(f"{v} px"))
        self._sld_img_blur.valueChanged.connect(self._on_appearance_changed)
        img_blur_row.addWidget(self._sld_img_blur, 1)
        img_blur_row.addWidget(self._lbl_img_blur)
        form.addRow(tr("set_bg_image_blur", l), img_blur_row)

        self._col_bg = ColorButton(self.cfg.theme.bg_color, l, inner)
        self._col_bg.color_changed.connect(self._on_appearance_changed)
        self._sld_bg_alpha, self._lbl_bg_alpha = self._make_slider_row(0, 255, inner)
        bg_row = QHBoxLayout()
        bg_row.addWidget(self._col_bg)
        bg_row.addWidget(self._sld_bg_alpha, 1)
        bg_row.addWidget(self._lbl_bg_alpha)
        form.addRow(tr("set_bg", l), bg_row)

        self._col_border = ColorButton(self.cfg.theme.border_color, l, inner)
        self._col_border.color_changed.connect(self._on_appearance_changed)
        self._sld_brd_alpha, self._lbl_brd_alpha = self._make_slider_row(0, 255, inner)
        brd_row = QHBoxLayout()
        brd_row.addWidget(self._col_border)
        brd_row.addWidget(self._sld_brd_alpha, 1)
        brd_row.addWidget(self._lbl_brd_alpha)
        form.addRow(tr("set_border", l), brd_row)

        colors_inline = QHBoxLayout()
        self._col_text = ColorButton(self.cfg.theme.text_color, l, inner)
        self._col_text.color_changed.connect(self._on_appearance_changed)
        self._col_muted = ColorButton(self.cfg.theme.muted_text_color, l, inner)
        self._col_muted.color_changed.connect(self._on_appearance_changed)
        self._col_accent = ColorButton(self.cfg.theme.accent_color, l, inner)
        self._col_accent.color_changed.connect(self._on_appearance_changed)
        colors_inline.addWidget(QLabel(tr("set_text", l)))
        colors_inline.addWidget(self._col_text)
        colors_inline.addWidget(QLabel(tr("set_muted", l)))
        colors_inline.addWidget(self._col_muted)
        colors_inline.addWidget(QLabel(tr("set_accent", l)))
        colors_inline.addWidget(self._col_accent)
        form.addRow(tr("set_palette", l), colors_inline)

        self._font_combo = QFontComboBox(inner)
        self._font_combo.currentFontChanged.connect(self._on_appearance_changed)
        form.addRow(tr("set_font", l), self._font_combo)

        sizes_row = QHBoxLayout()
        self._spn_font = QSpinBox(inner)
        self._spn_font.setRange(9, 22)
        self._spn_font.setSuffix(" px")
        self._spn_font.valueChanged.connect(self._on_appearance_changed)

        self._spn_hdr_font = QSpinBox(inner)
        self._spn_hdr_font.setRange(11, 24)
        self._spn_hdr_font.setSuffix(" px")
        self._spn_hdr_font.valueChanged.connect(self._on_appearance_changed)

        self._spn_badge_font = QSpinBox(inner)
        self._spn_badge_font.setRange(8, 14)
        self._spn_badge_font.setSuffix(" px")
        self._spn_badge_font.valueChanged.connect(self._on_appearance_changed)

        sizes_row.addWidget(QLabel(tr("set_rows", l)))
        sizes_row.addWidget(self._spn_font)
        sizes_row.addWidget(QLabel(tr("set_header", l)))
        sizes_row.addWidget(self._spn_hdr_font)
        sizes_row.addWidget(QLabel(tr("set_labels", l)))
        sizes_row.addWidget(self._spn_badge_font)
        form.addRow(tr("set_sizes", l), sizes_row)

        rad_row = QHBoxLayout()
        self._spn_win_rad = QSpinBox(inner)
        self._spn_win_rad.setRange(0, 32)
        self._spn_win_rad.setSuffix(" px")
        self._spn_win_rad.valueChanged.connect(self._on_appearance_changed)

        self._spn_card_rad = QSpinBox(inner)
        self._spn_card_rad.setRange(0, 16)
        self._spn_card_rad.setSuffix(" px")
        self._spn_card_rad.valueChanged.connect(self._on_appearance_changed)

        self._cmb_density = QComboBox(inner)
        self._cmb_density.addItem(tr("set_density_compact", l), "compact")
        self._cmb_density.addItem(tr("set_density_cozy", l), "cozy")
        self._cmb_density.addItem(tr("set_density_spacious", l), "spacious")
        self._cmb_density.currentIndexChanged.connect(self._on_appearance_changed)

        rad_row.addWidget(QLabel(tr("set_corners", l)))
        rad_row.addWidget(self._spn_win_rad)
        rad_row.addWidget(QLabel(tr("set_rows", l)))
        rad_row.addWidget(self._spn_card_rad)
        rad_row.addWidget(QLabel(tr("set_grid", l)))
        rad_row.addWidget(self._cmb_density)
        form.addRow(tr("set_geometry", l), rad_row)

        self._chk_badges = QCheckBox(tr("set_show_origin", l), inner)
        self._chk_badges.toggled.connect(self._on_appearance_changed)
        form.addRow("", self._chk_badges)

        self._chk_prog = QCheckBox(tr("set_show_progress", l), inner)
        self._chk_prog.toggled.connect(self._on_appearance_changed)
        form.addRow("", self._chk_prog)

        self._chk_next = QCheckBox(tr("set_show_next", l), inner)
        self._chk_next.toggled.connect(self._on_appearance_changed)
        form.addRow("", self._chk_next)

        self._chk_done = QCheckBox(tr("set_show_done", l), inner)
        self._chk_done.toggled.connect(self._on_appearance_changed)
        form.addRow("", self._chk_done)

        self._chk_auto_chrome = QCheckBox(tr("set_auto_hide_chrome", l), inner)
        self._chk_auto_chrome.toggled.connect(self._on_appearance_changed)
        form.addRow("", self._chk_auto_chrome)

        self._chk_shadow = QCheckBox(tr("set_window_shadow", l), inner)
        self._chk_shadow.toggled.connect(self._on_appearance_changed)
        form.addRow("", self._chk_shadow)

        mol_row = QHBoxLayout()
        self._sld_molasses = QSlider(Qt.Horizontal, inner)
        self._sld_molasses.setRange(0, 100)
        self._lbl_molasses = QLabel("65%", inner)
        self._lbl_molasses.setFixedWidth(42)
        self._sld_molasses.valueChanged.connect(lambda v: self._lbl_molasses.setText(f"{v}%"))
        self._sld_molasses.valueChanged.connect(self._on_appearance_changed)
        mol_row.addWidget(self._sld_molasses, 1)
        mol_row.addWidget(self._lbl_molasses)
        form.addRow(tr("set_molasses", l), mol_row)

        scroll.setWidget(inner)
        return scroll

    def _make_slider_row(self, mn: int, mx: int, parent: QWidget) -> tuple[QSlider, QLabel]:
        s = QSlider(Qt.Horizontal, parent)
        s.setRange(mn, mx)
        lbl = QLabel("0%", parent)
        lbl.setFixedWidth(36)
        s.valueChanged.connect(lambda v, l=lbl: l.setText(f"{int(v * 100 / 255)}%"))
        s.valueChanged.connect(self._on_appearance_changed)
        return s, lbl

    # ------------------------------------------------------------------
    # Tab 3: Window & System
    # ------------------------------------------------------------------

    def _build_system_tab(self) -> QWidget:
        l = self.lang
        w = QWidget(self)
        form = QFormLayout(w)
        form.setSpacing(12)
        form.setContentsMargins(10, 12, 10, 10)

        self._cmb_lang = QComboBox(w)
        self._cmb_lang.addItem("Русский", "ru")
        self._cmb_lang.addItem("English", "en")
        self._cmb_lang.currentIndexChanged.connect(self._on_language_changed)
        form.addRow(tr("set_language", l), self._cmb_lang)

        self._cmb_layer = QComboBox(w)
        self._cmb_layer.addItem(tr("set_layer_desktop", l), "desktop")
        self._cmb_layer.addItem(tr("set_layer_normal", l), "normal")
        self._cmb_layer.addItem(tr("set_layer_top", l), "top")
        self._cmb_layer.currentIndexChanged.connect(self._on_system_changed)
        form.addRow(tr("set_layer", l), self._cmb_layer)

        self._chk_lock = QCheckBox(tr("set_lock", l), w)
        self._chk_lock.toggled.connect(self._on_system_changed)
        form.addRow("", self._chk_lock)

        self._chk_snap = QCheckBox(tr("set_snap_edges", l), w)
        self._chk_snap.toggled.connect(self._on_system_changed)
        form.addRow("", self._chk_snap)

        self._chk_obsidian = QCheckBox(tr("set_obsidian", l), w)
        self._chk_obsidian.toggled.connect(self._on_system_changed)
        form.addRow("", self._chk_obsidian)

        self._chk_move_done = QCheckBox(tr("set_move_done", l), w)
        self._chk_move_done.toggled.connect(self._on_system_changed)
        form.addRow("", self._chk_move_done)

        self._spn_pomodoro = QSpinBox(w)
        self._spn_pomodoro.setRange(5, 120)
        self._spn_pomodoro.setSuffix(tr("set_min_suffix", l))
        self._spn_pomodoro.valueChanged.connect(self._on_system_changed)
        form.addRow(tr("set_pomodoro", l), self._spn_pomodoro)

        self._inp_hotkey = QLineEdit(w)
        self._inp_hotkey.setPlaceholderText("Ctrl+Alt+Space")
        self._inp_hotkey.editingFinished.connect(self._on_system_changed)
        form.addRow(tr("set_hotkey", l), self._inp_hotkey)

        self._chk_autostart = QCheckBox(tr("set_autostart", l), w)
        self._chk_autostart.toggled.connect(self._on_autostart_toggled)
        form.addRow("", self._chk_autostart)

        tip = QLabel(tr("set_tip", l), w)
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #7E8799; padding-top: 8px;")
        form.addRow(tip)

        return w

    def _sync_ui_from_config(self) -> None:
        self._syncing = True
        try:
            self._refresh_sources_list()
            self._refresh_calendars_list()
            t = self.cfg.theme
            w = self.cfg.window

            self._chk_cal_tasks.setChecked(w.calendar_show_tasks)
            self._spn_cal_refresh.setValue(max(5, min(120, w.calendar_refresh_minutes)))

            self._rebuild_preset_combo()
            idx = self._cmb_preset.findData(t.preset)
            if idx >= 0:
                self._cmb_preset.setCurrentIndex(idx)
            self._btn_del_preset.setEnabled(
                is_custom_preset_key(t.preset) and t.preset in self.cfg.custom_presets
            )
            idx = self._cmb_blur.findData(t.blur_mode)
            if idx >= 0:
                self._cmb_blur.setCurrentIndex(idx)

            self._sld_blur.setValue(t.blur_radius)
            self._lbl_blur.setText(f"{t.blur_radius} px")
            self._chk_grain.setChecked(t.glass_grain)
            self._update_bg_image_controls()
            self._sld_img_opacity.setValue(max(0, min(100, t.bg_image_opacity)))
            self._lbl_img_opacity.setText(f"{max(0, min(100, t.bg_image_opacity))}%")
            self._sld_img_blur.setValue(max(0, min(40, t.bg_image_blur)))
            self._lbl_img_blur.setText(f"{max(0, min(40, t.bg_image_blur))} px")

            self._col_bg.set_color(t.bg_color)
            self._sld_bg_alpha.setValue(t.bg_opacity)
            self._lbl_bg_alpha.setText(f"{int(t.bg_opacity * 100 / 255)}%")

            self._col_border.set_color(t.border_color)
            self._sld_brd_alpha.setValue(t.border_opacity)
            self._lbl_brd_alpha.setText(f"{int(t.border_opacity * 100 / 255)}%")

            self._col_text.set_color(t.text_color)
            self._col_muted.set_color(t.muted_text_color)
            self._col_accent.set_color(t.accent_color)

            self._font_combo.setCurrentFont(QFont(t.font_family))
            self._spn_font.setValue(t.font_size)
            self._spn_hdr_font.setValue(t.header_font_size)
            self._spn_badge_font.setValue(t.badge_font_size)
            self._spn_win_rad.setValue(t.corner_radius)
            self._spn_card_rad.setValue(t.card_radius)

            d_idx = self._cmb_density.findData(t.density)
            if d_idx >= 0:
                self._cmb_density.setCurrentIndex(d_idx)

            self._chk_badges.setChecked(t.show_category_badges)
            self._chk_prog.setChecked(t.show_progress_bars)
            self._chk_next.setChecked(t.show_next_step)
            self._chk_done.setChecked(t.show_completed)
            self._chk_auto_chrome.setChecked(t.auto_hide_chrome)
            self._chk_shadow.setChecked(t.window_shadow)
            self._sld_molasses.setValue(t.molasses)
            self._lbl_molasses.setText(f"{t.molasses}%")

            lg_idx = self._cmb_lang.findData(w.language)
            if lg_idx >= 0:
                self._cmb_lang.setCurrentIndex(lg_idx)
            l_idx = self._cmb_layer.findData(w.layer_mode)
            if l_idx >= 0:
                self._cmb_layer.setCurrentIndex(l_idx)
            self._chk_lock.setChecked(w.locked)
            self._chk_snap.setChecked(w.snap_to_edges)
            self._chk_obsidian.setChecked(w.open_in_obsidian)
            self._chk_move_done.setChecked(w.move_completed_to_done)
            self._spn_pomodoro.setValue(w.pomodoro_minutes)
            self._inp_hotkey.setText(w.global_hotkey)
            self._chk_autostart.setChecked(is_windows_autostart_enabled())
        finally:
            self._syncing = False

    def _rebuild_preset_combo(self) -> None:
        l = self.lang
        self._cmb_preset.blockSignals(True)
        try:
            self._cmb_preset.clear()
            for key, data in THEME_PRESETS.items():
                label = tr(data.get("label_key", key), l)
                self._cmb_preset.addItem(label, key)
            if self.cfg.custom_presets:
                self._cmb_preset.insertSeparator(self._cmb_preset.count())
                tag = tr("set_preset_custom_tag", l)
                for key, data in self.cfg.custom_presets.items():
                    name = str(data.get("name", key))
                    self._cmb_preset.addItem(f"{name} · {tag}", key)
        finally:
            self._cmb_preset.blockSignals(False)

    def _on_preset_selected(self) -> None:
        if self._syncing:
            return
        raw = self._cmb_preset.currentData()
        if not raw:
            return
        key = str(raw)
        apply_preset(self.cfg.theme, key, self.cfg.custom_presets)
        self._sync_ui_from_config()
        self.theme_changed.emit()

    def _save_current_preset(self) -> None:
        cur_key = self.cfg.theme.preset
        initial = ""
        if cur_key in self.cfg.custom_presets:
            initial = str(self.cfg.custom_presets[cur_key].get("name", ""))
        dlg = _SavePresetDialog(self.lang, initial_name=initial, parent=self)
        if dlg.exec() == QDialog.Accepted:
            name = dlg.preset_name()
            if name:
                save_custom_preset(self.cfg, name)
                self._sync_ui_from_config()
                self.theme_changed.emit()

    def _delete_selected_preset(self) -> None:
        raw = self._cmb_preset.currentData()
        key = str(raw) if raw else ""
        if is_custom_preset_key(key) and delete_custom_preset(self.cfg, key):
            self._sync_ui_from_config()
            self.theme_changed.emit()

    def _update_bg_image_controls(self) -> None:
        p = self.cfg.theme.bg_image_path.strip()
        has_img = bool(p)
        if has_img:
            name = Path(p).name
            short = name if len(name) <= 30 else name[:27] + "…"
            self._lbl_bg_img.setText(short)
            self._lbl_bg_img.setToolTip(p)
        else:
            self._lbl_bg_img.setText(tr("set_bg_image_none", self.lang))
            self._lbl_bg_img.setToolTip("")
        self._btn_bg_img_clear.setEnabled(has_img)
        self._sld_img_opacity.setEnabled(has_img)
        self._sld_img_blur.setEnabled(has_img)

    def _choose_bg_image(self) -> None:
        start_dir = (
            str(Path(self.cfg.theme.bg_image_path).parent)
            if self.cfg.theme.bg_image_path
            else str(Path.home() / "Pictures")
        )
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("set_bg_image_dialog", self.lang),
            start_dir,
            "Images (*.png *.jpg *.jpeg *.webp *.bmp);;All files (*.*)",
        )
        if not path:
            return
        self.cfg.theme.bg_image_path = path
        self._update_bg_image_controls()
        self.theme_changed.emit()

    def _clear_bg_image(self) -> None:
        self.cfg.theme.bg_image_path = ""
        self._update_bg_image_controls()
        self.theme_changed.emit()

    def _on_appearance_changed(self, *_args) -> None:
        if self._syncing:
            return
        t = self.cfg.theme
        t.blur_mode = str(self._cmb_blur.currentData())
        t.blur_radius = self._sld_blur.value()
        t.glass_grain = self._chk_grain.isChecked()
        t.bg_image_opacity = self._sld_img_opacity.value()
        t.bg_image_blur = self._sld_img_blur.value()
        t.bg_color = self._col_bg.color_hex()
        t.bg_opacity = self._sld_bg_alpha.value()
        t.border_color = self._col_border.color_hex()
        t.border_opacity = self._sld_brd_alpha.value()
        t.text_color = self._col_text.color_hex()
        t.muted_text_color = self._col_muted.color_hex()
        t.accent_color = self._col_accent.color_hex()
        t.font_family = self._font_combo.currentFont().family()
        t.font_size = self._spn_font.value()
        t.header_font_size = self._spn_hdr_font.value()
        t.badge_font_size = self._spn_badge_font.value()
        t.corner_radius = self._spn_win_rad.value()
        t.card_radius = self._spn_card_rad.value()
        t.density = str(self._cmb_density.currentData())
        t.show_category_badges = self._chk_badges.isChecked()
        t.show_progress_bars = self._chk_prog.isChecked()
        t.show_next_step = self._chk_next.isChecked()
        t.show_completed = self._chk_done.isChecked()
        t.auto_hide_chrome = self._chk_auto_chrome.isChecked()
        t.window_shadow = self._chk_shadow.isChecked()
        t.molasses = self._sld_molasses.value()
        self.theme_changed.emit()

    def _on_language_changed(self) -> None:
        if self._syncing:
            return
        new_lang = str(self._cmb_lang.currentData())
        if new_lang == self.cfg.window.language:
            return
        self.cfg.window.language = new_lang
        self.language_changed.emit()
        self._rebuild_all(active_tab=3)

    def _on_system_changed(self, *_args) -> None:
        if self._syncing:
            return
        w = self.cfg.window
        w.layer_mode = str(self._cmb_layer.currentData())
        w.locked = self._chk_lock.isChecked()
        w.snap_to_edges = self._chk_snap.isChecked()
        w.open_in_obsidian = self._chk_obsidian.isChecked()
        w.move_completed_to_done = self._chk_move_done.isChecked()
        w.pomodoro_minutes = self._spn_pomodoro.value()
        w.global_hotkey = self._inp_hotkey.text().strip()
        self.window_settings_changed.emit()

    def _on_autostart_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        self.cfg.window.autostart = checked
        set_windows_autostart(checked)
        self.window_settings_changed.emit()

    def _open_markup_guide(self) -> None:
        filename = "MARKUP_GUIDE_EN.md" if self.lang == "en" else "MARKUP_GUIDE.md"
        bases = [
            Path(__file__).resolve().parent.parent.parent,
            Path(sys.executable).resolve().parent,
            Path(sys.executable).resolve().parent / "_internal",
            Path(sys.executable).resolve().parent.parent,
        ]
        for base in bases:
            for name in (filename, "MARKUP_GUIDE.md"):
                guide = base / name
                if guide.exists():
                    if open_path_in_os(guide):
                        return
