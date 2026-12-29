"""Debounced filesystem watcher for live Markdown reload."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from .models import SourceConfig


class _Handler(FileSystemEventHandler):
    def __init__(self, watched_files: set[str], watched_dirs: set[str], callback) -> None:
        super().__init__()
        self._watched_files = watched_files
        self._watched_dirs = watched_dirs
        self._callback = callback

    def _matches(self, path_str: str) -> bool:
        if not path_str:
            return False
        low = path_str.lower()
        if not low.endswith(".md"):
            return False
        try:
            norm = str(Path(path_str).resolve()).lower()
        except Exception:
            norm = low
        if norm in self._watched_files:
            return True
        for d in self._watched_dirs:
            if norm.startswith(d):
                return True
        return False

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        src = getattr(event, "src_path", "") or ""
        dst = getattr(event, "dest_path", "") or ""
        if self._matches(src) or self._matches(dst):
            self._callback()


class AgendaFileWatcher(QObject):
    """Watches all configured Markdown files & folders with debounce."""

    files_changed = Signal()
    _internal_trigger = Signal()

    def __init__(self, parent: QObject | None = None, debounce_ms: int = 350) -> None:
        super().__init__(parent)
        self._observer: Observer | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(debounce_ms)
        self._timer.timeout.connect(self.files_changed.emit)
        self._internal_trigger.connect(self._timer.start)
        self._muted = False

    def mute_briefly(self, ms: int = 600) -> None:
        """Ignore self-triggered filesystem events right after widget writes to .md."""
        self._muted = True
        QTimer.singleShot(ms, self._unmute)

    def _unmute(self) -> None:
        self._muted = False

    def _on_fs_event(self) -> None:
        if not self._muted:
            self._internal_trigger.emit()

    def update_sources(self, sources: list[SourceConfig]) -> None:
        self.stop()
        watched_files: set[str] = set()
        watched_dirs: set[str] = set()
        dirs_to_observe: dict[str, bool] = {}  # dir_path -> recursive

        for src in sources:
            if not src.enabled or not src.path:
                continue
            p = Path(src.path)
            if not p.exists():
                continue
            if src.is_folder and p.is_dir():
                norm_dir = str(p.resolve()).lower()
                watched_dirs.add(norm_dir)
                dirs_to_observe[str(p.resolve())] = True
            elif p.is_file():
                watched_files.add(str(p.resolve()).lower())
                parent = str(p.parent.resolve())
                if parent not in dirs_to_observe:
                    dirs_to_observe[parent] = False

        if not dirs_to_observe:
            return

        observer = Observer()
        handler = _Handler(watched_files, watched_dirs, self._on_fs_event)
        for d_path, recursive in dirs_to_observe.items():
            try:
                observer.schedule(handler, d_path, recursive=recursive)
            except Exception:
                pass
        try:
            observer.start()
            self._observer = observer
        except Exception:
            self._observer = None

    def stop(self) -> None:
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=1.5)
            except Exception:
                pass
            self._observer = None
