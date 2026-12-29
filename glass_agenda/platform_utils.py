"""Cross-platform OS helpers (Windows, macOS, Linux) for opening files and autostart."""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

MAC_LAUNCH_AGENT = Path.home() / "Library" / "LaunchAgents" / "com.glassagenda.app.plist"


def open_path_in_os(path: str | Path) -> bool:
    """Open a file or folder with the OS default application."""
    p = str(path)
    if not p or not os.path.exists(p):
        return False
    try:
        if IS_WIN:
            os.startfile(p)  # type: ignore[attr-defined]
            return True
        if IS_MAC:
            subprocess.Popen(["open", p])
            return True
        subprocess.Popen(["xdg-open", p])
        return True
    except Exception:
        return False


def _macos_program_arguments(project_root: Path) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, str(project_root / "run.py")]


def set_macos_autostart(enabled: bool, project_root: Path) -> bool:
    """Create or remove ~/Library/LaunchAgents/com.glassagenda.app.plist on macOS."""
    if not IS_MAC:
        return False
    try:
        if enabled:
            MAC_LAUNCH_AGENT.parent.mkdir(parents=True, exist_ok=True)
            plist_data = {
                "Label": "com.glassagenda.app",
                "ProgramArguments": _macos_program_arguments(project_root),
                "RunAtLoad": True,
                "KeepAlive": False,
            }
            with MAC_LAUNCH_AGENT.open("wb") as f:
                plistlib.dump(plist_data, f)
        else:
            if MAC_LAUNCH_AGENT.exists():
                MAC_LAUNCH_AGENT.unlink()
        return True
    except Exception:
        return False


def is_macos_autostart_enabled() -> bool:
    return IS_MAC and MAC_LAUNCH_AGENT.exists()
