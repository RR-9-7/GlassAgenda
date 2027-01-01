"""Configuration persistence, built-in themes, and Windows autostart helpers."""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

from .models import AppConfig, SourceConfig, ThemeConfig, WindowConfig
from .platform_utils import is_macos_autostart_enabled, set_macos_autostart

APP_DATA_DIR = Path.home() / ".glass_agenda"
CONFIG_FILE = APP_DATA_DIR / "config.json"

THEME_PRESETS: dict[str, dict] = {
    "liquid_glass": {
        "label_key": "preset_liquid_glass",
        "blur_mode": "frosted",
        "blur_radius": 4,
        "glass_grain": True,
        "bg_color": "#AFAFAF",
        "bg_opacity": 41,          # 16%
        "card_color": "#FFFFFF",
        "card_opacity": 28,
        "text_color": "#000000",
        "muted_text_color": "#000000",
        "accent_color": "#00007F",
        "border_color": "#FFF4F2",
        "border_opacity": 49,      # 19%
    },
    "obsidian_veil": {
        "label_key": "preset_obsidian_veil",
        "blur_mode": "frosted",
        "blur_radius": 28,
        "glass_grain": True,
        "bg_color": "#0C0F16",
        "bg_opacity": 152,
        "card_color": "#FFFFFF",
        "card_opacity": 12,
        "text_color": "#F4F6FA",
        "muted_text_color": "#BDC6D6",
        "accent_color": "#D7E0F2",
        "border_color": "#FFFFFF",
        "border_opacity": 44,
    },
    "pure_mist": {
        "label_key": "preset_pure_mist",
        "blur_mode": "frosted",
        "blur_radius": 34,
        "glass_grain": True,
        "bg_color": "#0F131C",
        "bg_opacity": 82,
        "card_color": "#FFFFFF",
        "card_opacity": 14,
        "text_color": "#FFFFFF",
        "muted_text_color": "#C5CEDE",
        "accent_color": "#E2E8F0",
        "border_color": "#FFFFFF",
        "border_opacity": 54,
    },
    "crystal_frost": {
        "label_key": "preset_crystal_frost",
        "blur_mode": "frosted",
        "blur_radius": 30,
        "glass_grain": True,
        "bg_color": "#F3F5F9",
        "bg_opacity": 158,
        "card_color": "#0F172A",
        "card_opacity": 10,
        "text_color": "#111827",
        "muted_text_color": "#525D70",
        "accent_color": "#1E293B",
        "border_color": "#FFFFFF",
        "border_opacity": 140,
    },
    "champagne_smoke": {
        "label_key": "preset_champagne_smoke",
        "blur_mode": "frosted",
        "blur_radius": 26,
        "glass_grain": True,
        "bg_color": "#141210",
        "bg_opacity": 148,
        "card_color": "#F5ECE0",
        "card_opacity": 12,
        "text_color": "#F5F1EB",
        "muted_text_color": "#ADA59A",
        "accent_color": "#DFC9A8",
        "border_color": "#F5ECE0",
        "border_opacity": 38,
    },
    "graphite_ink": {
        "label_key": "preset_graphite_ink",
        "blur_mode": "frosted",
        "blur_radius": 22,
        "glass_grain": False,
        "bg_color": "#090B10",
        "bg_opacity": 205,
        "card_color": "#FFFFFF",
        "card_opacity": 10,
        "text_color": "#EEF2F7",
        "muted_text_color": "#8E98AB",
        "accent_color": "#C7D2FE",
        "border_color": "#FFFFFF",
        "border_opacity": 32,
    },
}

SOURCE_COLOR_PALETTE = [
    "#A7C4BC",  # Muted Sage
    "#A6B9D8",  # Muted Steel Blue
    "#D6B89A",  # Warm Sand
    "#C8B6D8",  # Soft Lavender Mist
    "#B8C4D4",  # Platinum Silver
    "#D4A5A5",  # Dusty Rose
    "#9DB8C2",  # Pale Slate Teal
    "#C9C2B2",  # Champagne Stone
]


CUSTOM_PRESET_FIELDS: tuple[str, ...] = (
    "blur_mode",
    "blur_radius",
    "glass_grain",
    "bg_image_path",
    "bg_image_opacity",
    "bg_image_blur",
    "bg_color",
    "bg_opacity",
    "card_color",
    "card_opacity",
    "text_color",
    "muted_text_color",
    "accent_color",
    "border_color",
    "border_opacity",
    "font_family",
    "font_size",
    "header_font_size",
    "badge_font_size",
    "corner_radius",
    "card_radius",
    "density",
    "auto_hide_chrome",
    "window_shadow",
    "molasses",
)


def is_custom_preset_key(preset_key: str) -> bool:
    return bool(preset_key) and preset_key.startswith("custom:")


def snapshot_theme_preset(theme: ThemeConfig, name: str) -> dict:
    """Capture all visual parameters from a ThemeConfig into a serializable preset dict."""
    data: dict = {"name": name.strip()}
    for fld in CUSTOM_PRESET_FIELDS:
        data[fld] = getattr(theme, fld)
    return data


def save_custom_preset(cfg: AppConfig, name: str) -> str:
    """Save current theme as a user preset (updates existing preset with the same name)."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Preset name cannot be empty")
    target_key: str | None = None
    low = clean_name.lower()
    for k, v in cfg.custom_presets.items():
        if str(v.get("name", "")).strip().lower() == low:
            target_key = k
            break
    if not target_key:
        target_key = f"custom:{uuid.uuid4().hex[:8]}"
    cfg.custom_presets[target_key] = snapshot_theme_preset(cfg.theme, clean_name)
    cfg.theme.preset = target_key
    return target_key


def delete_custom_preset(cfg: AppConfig, preset_key: str) -> bool:
    """Delete a saved user preset by key; returns True if removed."""
    if preset_key not in cfg.custom_presets:
        return False
    del cfg.custom_presets[preset_key]
    if cfg.theme.preset == preset_key:
        cfg.theme.preset = ""
    return True


def apply_preset(
    theme: ThemeConfig,
    preset_key: str,
    custom_presets: dict[str, dict] | None = None,
) -> ThemeConfig:
    if custom_presets and preset_key in custom_presets:
        preset = custom_presets[preset_key]
        theme.preset = preset_key
        for k, v in preset.items():
            if k not in ("name", "label", "label_key") and hasattr(theme, k):
                setattr(theme, k, v)
        return theme
    if preset_key not in THEME_PRESETS:
        return theme
    preset = THEME_PRESETS[preset_key]
    theme.preset = preset_key
    for k, v in preset.items():
        if k not in ("label", "label_key") and hasattr(theme, k):
            setattr(theme, k, v)
    return theme


def build_default_sources() -> list[SourceConfig]:
    """Return clean starter source list for fresh installations."""
    return []


def load_config(config_path: Path | None = None) -> AppConfig:
    path = config_path or CONFIG_FILE
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            cfg = AppConfig.from_dict(raw)
            return cfg
        except Exception:
            pass
    cfg = AppConfig(
        sources=build_default_sources(),
        theme=ThemeConfig(),
        window=WindowConfig(),
    )
    save_config(cfg, path)
    return cfg


def save_config(cfg: AppConfig, config_path: Path | None = None) -> None:
    path = config_path or CONFIG_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def set_windows_autostart(enabled: bool, project_root: Path | None = None) -> bool:
    """Register or remove GlassAgenda autostart on Windows (Registry) or macOS (LaunchAgents)."""
    root = project_root or Path(__file__).resolve().parent.parent
    if sys.platform == "darwin":
        return set_macos_autostart(enabled, root)
    if sys.platform != "win32":
        return False
    try:
        import winreg

        if getattr(sys, "frozen", False):
            cmd = f'"{sys.executable}"'
        else:
            exe_candidate = root / "dist" / "GlassAgenda" / "GlassAgenda.exe"
            if exe_candidate.exists():
                cmd = f'"{exe_candidate}"'
            else:
                pythonw = Path(sys.executable).with_name("pythonw.exe")
                if not pythonw.exists():
                    pythonw = Path(sys.executable)
                script = root / "GlassAgenda.pyw"
                cmd = f'"{pythonw}" "{script}"'

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, "GlassAgenda", 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, "GlassAgenda")
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def is_windows_autostart_enabled() -> bool:
    if sys.platform == "darwin":
        return is_macos_autostart_enabled()
    if sys.platform != "win32":
        return False
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, "GlassAgenda")
            return True
    except Exception:
        return False
