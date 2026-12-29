"""Main application controller: font loader, single-instance guard, localized tray, watcher."""

from __future__ import annotations

import logging
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QColor,
    QFontDatabase,
    QIcon,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .calendar_sync import CalendarSyncManager
from .config import APP_DATA_DIR, load_config, save_config
from .i18n import tr
from .ui.main_widget import AgendaMainWidget
from .ui.quick_add import QuickAddDialog
from .ui.settings_dialog import SettingsDialog
from .watcher import AgendaFileWatcher

SINGLE_INSTANCE_KEY = "GlassAgenda_SingleInstance_v1"


def load_bundled_fonts() -> None:
    """Load bundled Inter variable font (Cyrillic + Latin) in dev and PyInstaller builds."""
    candidates = [
        Path(__file__).resolve().parent.parent / "assets" / "fonts",
        Path(sys.executable).resolve().parent / "assets" / "fonts",
        Path(sys.executable).resolve().parent / "_internal" / "assets" / "fonts",
    ]
    if hasattr(sys, "_MEIPASS"):
        candidates.insert(0, Path(sys._MEIPASS) / "assets" / "fonts")  # type: ignore[attr-defined]

    loaded: set[str] = set()
    for folder in candidates:
        if not folder.exists():
            continue
        for ttf in folder.glob("*.ttf"):
            key = ttf.name.lower()
            if key not in loaded:
                QFontDatabase.addApplicationFont(str(ttf))
                loaded.add(key)


def create_app_icon() -> QIcon:
    """Render a sleek monochrome obsidian-crystal app icon."""
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)

    grad = QLinearGradient(4, 4, 60, 60)
    grad.setColorAt(0.0, QColor("#252B38"))
    grad.setColorAt(1.0, QColor("#0E1118"))
    p.setBrush(grad)
    rim = QLinearGradient(4, 4, 60, 60)
    rim.setColorAt(0.0, QColor(255, 255, 255, 160))
    rim.setColorAt(1.0, QColor(255, 255, 255, 45))
    p.setPen(QPen(rim, 2.2))
    p.drawRoundedRect(4, 4, 56, 56, 16, 16)

    pen = QPen(QColor("#F4F6FA"), 4.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.drawLine(19, 33, 28, 42)
    p.drawLine(28, 42, 46, 22)
    p.end()
    return QIcon(pm)


class GlassAgendaApp:
    """Orchestrates main desktop widget, system tray, file watcher, and dialogs."""

    def __init__(self, qt_app: QApplication) -> None:
        self.app = qt_app
        self.app.setQuitOnLastWindowClosed(False)
        load_bundled_fonts()
        self.icon = create_app_icon()
        self.app.setWindowIcon(self.icon)

        self.cfg = load_config()
        self.widget = AgendaMainWidget(self.cfg)
        self.watcher = AgendaFileWatcher()
        self.calendar_sync = CalendarSyncManager(self.app)
        self._settings_dlg: SettingsDialog | None = None
        self._quick_add_dlg: QuickAddDialog | None = None
        self._server: QLocalServer | None = None
        self._tray_menu: QMenu | None = None

        self._wire_signals()
        self._setup_tray()
        self.watcher.update_sources(self.cfg.sources)
        self.calendar_sync.configure(
            self.cfg.calendars, self.cfg.window.calendar_refresh_minutes
        )
        self.widget.show()
        QTimer.singleShot(500, self.calendar_sync.sync_now)
        # Stay cleanly embedded on the desktop layer at startup (never jumps over apps);
        # clicking the tray icon or re-launching peeks it to front on demand.
        if self.cfg.window.layer_mode != "desktop":
            QTimer.singleShot(120, self.widget.peek_to_front)

    def _wire_signals(self) -> None:
        self.widget.settings_requested.connect(lambda: self.open_settings(initial_tab=0))
        self.widget.calendar_settings_requested.connect(lambda: self.open_settings(initial_tab=1))
        self.widget.calendar_refresh_requested.connect(self.calendar_sync.sync_now)
        self.widget.quick_add_requested.connect(self.open_quick_add)
        self.widget.config_changed.connect(self._save_config)
        self.widget.files_written_by_us.connect(lambda: self.watcher.mute_briefly(700))
        self.watcher.files_changed.connect(self.widget.reload_tasks)
        self.calendar_sync.events_updated.connect(self._on_calendar_events_updated)
        self.calendar_sync.sync_state_changed.connect(self.widget.set_calendar_syncing)

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.icon, self.app)
        self.tray.setToolTip("GlassAgenda")
        self._rebuild_tray_menu()
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _rebuild_tray_menu(self) -> None:
        l = self.cfg.window.language
        menu = QMenu()
        act_add = QAction(tr("tray_add", l), menu)
        act_add.triggered.connect(self.open_quick_add)
        menu.addAction(act_add)

        act_toggle = QAction(tr("tray_toggle", l), menu)
        act_toggle.triggered.connect(self._toggle_visible)
        menu.addAction(act_toggle)

        act_reload = QAction(tr("tray_reload", l), menu)
        act_reload.triggered.connect(self.widget.reload_tasks)
        menu.addAction(act_reload)

        menu.addSeparator()

        self._act_lock = QAction(tr("tray_lock", l), menu)
        self._act_lock.setCheckable(True)
        self._act_lock.setChecked(self.cfg.window.locked)
        self._act_lock.triggered.connect(self._toggle_lock_from_tray)
        menu.addAction(self._act_lock)

        layer_menu = menu.addMenu(tr("tray_layer", l))
        self._layer_actions: dict[str, QAction] = {}
        for mode, key in [
            ("desktop", "tray_layer_desktop"),
            ("normal", "tray_layer_normal"),
            ("top", "tray_layer_top"),
        ]:
            a = QAction(tr(key, l), layer_menu)
            a.setCheckable(True)
            a.setChecked(self.cfg.window.layer_mode == mode)
            a.triggered.connect(lambda _=False, m=mode: self._set_layer_mode(m))
            layer_menu.addAction(a)
            self._layer_actions[mode] = a

        act_settings = QAction(tr("tray_settings", l), menu)
        act_settings.triggered.connect(self.open_settings)
        menu.addAction(act_settings)

        menu.addSeparator()

        act_quit = QAction(tr("tray_quit", l), menu)
        act_quit.triggered.connect(self.quit)
        menu.addAction(act_quit)

        self._tray_menu = menu
        self.tray.setContextMenu(menu)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.widget.peek_to_front()

    def _toggle_visible(self) -> None:
        if self.widget.isVisible():
            self.widget.hide()
        else:
            self.widget.peek_to_front()

    def _toggle_lock_from_tray(self) -> None:
        self.widget.toggle_lock()
        self._act_lock.setChecked(self.cfg.window.locked)

    def _set_layer_mode(self, mode: str) -> None:
        self.cfg.window.layer_mode = mode
        for m, act in self._layer_actions.items():
            act.setChecked(m == mode)
        self.widget.apply_layer_mode()
        self._save_config()

    def open_settings(self, initial_tab: int = 0) -> None:
        if self._settings_dlg is not None and self._settings_dlg.isVisible():
            self._settings_dlg._tabs.setCurrentIndex(initial_tab)
            self._settings_dlg.raise_()
            self._settings_dlg.activateWindow()
            return
        dlg = SettingsDialog(
            self.cfg,
            initial_tab=initial_tab,
            calendar_statuses=self.calendar_sync.statuses,
        )
        dlg.theme_changed.connect(self._on_theme_changed)
        dlg.sources_changed.connect(self._on_sources_changed)
        dlg.calendars_changed.connect(self._on_calendars_changed)
        dlg.calendar_sync_requested.connect(self.calendar_sync.sync_now)
        dlg.window_settings_changed.connect(self._on_window_settings_changed)
        dlg.language_changed.connect(self._on_language_changed)
        self._settings_dlg = dlg
        dlg.exec()
        self._save_config()

    def open_quick_add(self) -> None:
        if self._quick_add_dlg is not None and self._quick_add_dlg.isVisible():
            self._quick_add_dlg.raise_()
            self._quick_add_dlg.activateWindow()
            return
        dlg = QuickAddDialog(self.cfg)
        dlg.task_created.connect(self._on_task_created)
        self._quick_add_dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _on_task_created(self) -> None:
        self.watcher.mute_briefly(700)
        self.widget.reload_tasks()

    def _on_theme_changed(self) -> None:
        self.widget.apply_theme()
        self._save_config()

    def _on_sources_changed(self) -> None:
        self.watcher.update_sources(self.cfg.sources)
        self.widget.reload_tasks()
        self._save_config()

    def _on_calendars_changed(self) -> None:
        self._save_config()
        self.calendar_sync.configure(
            self.cfg.calendars, self.cfg.window.calendar_refresh_minutes
        )
        self.calendar_sync.sync_now()
        self._on_calendar_events_updated()

    def _on_calendar_events_updated(self) -> None:
        has_feeds = any(c.enabled for c in self.cfg.calendars)
        self.widget.set_external_calendar_events(self.calendar_sync.events, has_feeds)
        if self._settings_dlg is not None and self._settings_dlg.isVisible():
            self._settings_dlg.update_calendar_statuses(self.calendar_sync.statuses)

    def _on_language_changed(self) -> None:
        self.widget.refresh_localization()
        self.widget.apply_theme()
        self._rebuild_tray_menu()
        self._save_config()

    def _on_window_settings_changed(self) -> None:
        self._act_lock.setChecked(self.cfg.window.locked)
        self.widget.sync_lock_button()
        for m, act in self._layer_actions.items():
            act.setChecked(m == self.cfg.window.layer_mode)
        self.widget.apply_layer_mode()
        self.widget.register_hotkeys()
        self._save_config()

    def _save_config(self) -> None:
        save_config(self.cfg)

    def start_ipc_server(self) -> None:
        QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
        server = QLocalServer(self.app)
        if server.listen(SINGLE_INSTANCE_KEY):
            server.newConnection.connect(self._on_second_instance)
            self._server = server

    def _on_second_instance(self) -> None:
        if not self._server:
            return
        sock = self._server.nextPendingConnection()
        if sock:
            sock.close()
        self.widget.peek_to_front()

    def quit(self) -> None:
        self._save_config()
        self.calendar_sync.shutdown()
        self.watcher.stop()
        self.widget.cleanup_native()
        self.tray.hide()
        if self._server:
            self._server.close()
        self.app.quit()


def _setup_logging() -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    log_file = APP_DATA_DIR / "glass_agenda.log"
    logging.basicConfig(
        filename=str(log_file),
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        encoding="utf-8",
    )

    def _excepthook(exc_type, exc_value, exc_tb):
        logging.error(
            "Unhandled exception:\n%s",
            "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
        )
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _excepthook


def main() -> int:
    _setup_logging()
    probe = QLocalSocket()
    probe.connectToServer(SINGLE_INSTANCE_KEY)
    if probe.waitForConnected(250):
        probe.disconnectFromServer()
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName("GlassAgenda")
    controller = GlassAgendaApp(app)
    controller.start_ipc_server()
    return app.exec()
