"""Zero-artifact frosted wallpaper glass backdrop engine for Windows 10/11.

Reads the live Windows desktop wallpaper (TranscodedWallpaper / Registry),
scales it to match the exact desktop screen geometry, applies silky Gaussian
blur + optional organic micro-grain ONCE, and serves 0.1ms live-cropped slices
so Qt can paint sub-pixel antialiased rounded corners with ZERO DWM square bugs.
"""

from __future__ import annotations

import os
import random
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPixmap

try:
    from PIL import Image, ImageFilter, ImageOps

    HAS_PIL = True
except Exception:
    HAS_PIL = False


def _read_windows_wallpaper_info() -> tuple[Optional[Path], int, int]:
    """Return (wallpaper_path, style, tile).

    Prefers TranscodedWallpaper (Windows' own exact current image, including
    Spotlight / Slideshow), falling back to Registry WallPaper path.
    """
    style = 10  # Fill
    tile = 0
    reg_path: Optional[Path] = None

    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as k:
                try:
                    wp, _ = winreg.QueryValueEx(k, "WallPaper")
                    if wp and Path(wp).exists():
                        reg_path = Path(wp)
                except OSError:
                    pass
                try:
                    style = int(winreg.QueryValueEx(k, "WallpaperStyle")[0])
                except Exception:
                    pass
                try:
                    tile = int(winreg.QueryValueEx(k, "TileWallpaper")[0])
                except Exception:
                    pass
        except Exception:
            pass

        appdata = os.environ.get("APPDATA", "")
        if appdata:
            transcoded = Path(appdata) / "Microsoft" / "Windows" / "Themes" / "TranscodedWallpaper"
            if transcoded.exists() and transcoded.stat().st_size > 100:
                return transcoded, style, tile

    return reg_path, style, tile


def _read_macos_wallpaper_info() -> tuple[Optional[Path], int, int]:
    """Read current desktop wallpaper path on macOS (Ventura / Sonoma / Sequoia)."""
    try:
        out = subprocess.check_output(
            [
                "osascript",
                "-e",
                'tell application "System Events" to get picture of current desktop',
            ],
            stderr=subprocess.DEVNULL,
            timeout=2.0,
        ).decode("utf-8", errors="ignore").strip()
        if out:
            p = Path(out).expanduser()
            if p.exists() and p.is_file():
                return p, 10, 0
    except Exception:
        pass

    # Fallback: Dock desktoppicture.db SQLite
    db_path = Path.home() / "Library" / "Application Support" / "Dock" / "desktoppicture.db"
    if db_path.exists():
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cur = conn.execute("SELECT value FROM data ORDER BY rowid DESC LIMIT 5")
            for (val,) in cur.fetchall():
                if isinstance(val, str):
                    cand = Path(val).expanduser()
                    if cand.exists() and cand.is_file():
                        conn.close()
                        return cand, 10, 0
            conn.close()
        except Exception:
            pass
    return None, 10, 0


def _read_desktop_wallpaper_info() -> tuple[Optional[Path], int, int]:
    if sys.platform == "darwin":
        return _read_macos_wallpaper_info()
    return _read_windows_wallpaper_info()
def _fit_wallpaper(img: "Image.Image", target_w: int, target_h: int, style: int, tile: int) -> "Image.Image":
    """Replicate Windows/macOS desktop wallpaper scaling modes accurately."""
    img = img.convert("RGB")
    if style == 2:  # Stretch
        return img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    if style == 6:  # Fit
        canvas = Image.new("RGB", (target_w, target_h), (12, 15, 22))
        contained = ImageOps.contain(img, (target_w, target_h), Image.Resampling.LANCZOS)
        ox = (target_w - contained.width) // 2
        oy = (target_h - contained.height) // 2
        canvas.paste(contained, (ox, oy))
        return canvas
    if style == 0 and tile == 0:  # Center
        canvas = Image.new("RGB", (target_w, target_h), (12, 15, 22))
        ox = (target_w - img.width) // 2
        oy = (target_h - img.height) // 2
        canvas.paste(img, (ox, oy))
        return canvas
    # Default: Fill (style 10 or 22)
    return ImageOps.fit(img, (target_w, target_h), Image.Resampling.LANCZOS)


class FrostedWallpaperBackdrop:
    """Caches a blurred desktop wallpaper & fine glass grain tile for 60fps glass painting."""

    def __init__(self) -> None:
        self._blurred_pixmap: Optional[QPixmap] = None
        self._screen_rect: QRect = QRect(0, 0, 1920, 1080)
        self._dpr: float = 1.0
        self._cached_key: tuple | None = None
        self._grain_tile: Optional[QPixmap] = None
        self._grain_dpr: float = 1.0
        self._custom_img_key: tuple | None = None
        self._custom_img_pixmap: Optional[QPixmap] = None

    def grain_tile(self) -> QPixmap:
        """Return a 128x128 ultra-subtle monochrome glass texture tile."""
        screen = QGuiApplication.primaryScreen()
        dpr = max(1.0, float(screen.devicePixelRatio())) if screen else 1.0
        if self._grain_tile is not None and abs(self._grain_dpr - dpr) < 0.01:
            return self._grain_tile
        size = 128
        img = QImage(size, size, QImage.Format_ARGB32)
        rng = random.Random(42)
        for y in range(size):
            for x in range(size):
                v = rng.randint(0, 255)
                a = 8 if v > 128 else 5
                lum = 255 if v > 128 else 0
                argb = (a << 24) | (lum << 16) | (lum << 8) | lum
                img.setPixel(x, y, argb)
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(dpr)
        self._grain_tile = pm
        self._grain_dpr = dpr
        return self._grain_tile

    def ensure_ready(self, blur_radius: int) -> bool:
        """Prepare or refresh the cached blurred wallpaper if needed."""
        if not HAS_PIL:
            return False
        screen = QGuiApplication.primaryScreen()
        if not screen:
            return False
        geom = screen.geometry()
        dpr = max(1.0, float(screen.devicePixelRatio()))
        phys_w = max(1, round(geom.width() * dpr))
        phys_h = max(1, round(geom.height() * dpr))
        wp_path, style, tile = _read_desktop_wallpaper_info()
        if not wp_path or not wp_path.exists():
            return False
        try:
            mtime = int(wp_path.stat().st_mtime)
        except OSError:
            mtime = 0

        radius = max(0, min(60, int(blur_radius)))
        key = (str(wp_path), mtime, phys_w, phys_h, round(dpr, 2), style, tile, radius)
        if key == self._cached_key and self._blurred_pixmap is not None:
            return True

        try:
            with Image.open(wp_path) as raw:
                fitted = _fit_wallpaper(raw, phys_w, phys_h, style, tile)
                phys_radius = radius * dpr
                if phys_radius > 0:
                    # Downscale 2x -> blur -> upscale for ultra-creamy fast Gaussian blur
                    if phys_radius >= 10:
                        half = fitted.resize(
                            (max(1, phys_w // 2), max(1, phys_h // 2)),
                            Image.Resampling.BILINEAR,
                        )
                        blurred_half = half.filter(ImageFilter.GaussianBlur(radius=phys_radius / 2.0))
                        blurred = blurred_half.resize(
                            (phys_w, phys_h), Image.Resampling.BICUBIC
                        )
                    else:
                        blurred = fitted.filter(ImageFilter.GaussianBlur(radius=phys_radius))
                else:
                    blurred = fitted

                rgba = blurred.convert("RGBA")
                data = rgba.tobytes("raw", "RGBA")
                qimg = QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format_RGBA8888)
                pm = QPixmap.fromImage(qimg.copy())
                pm.setDevicePixelRatio(dpr)
                self._blurred_pixmap = pm
                self._screen_rect = geom
                self._dpr = dpr
                self._cached_key = key
                return True
        except Exception:
            return False

    def get_cropped_pixmap(self, global_rect: QRect, blur_radius: int) -> Optional[QPixmap]:
        """Return exact wallpaper-aligned blurred slice for a widget's screen rectangle."""
        if not self.ensure_ready(blur_radius) or self._blurred_pixmap is None:
            return None
        ox = round((global_rect.x() - self._screen_rect.x()) * self._dpr)
        oy = round((global_rect.y() - self._screen_rect.y()) * self._dpr)
        cw = max(1, round(global_rect.width() * self._dpr))
        ch = max(1, round(global_rect.height() * self._dpr))
        cropped = self._blurred_pixmap.copy(ox, oy, cw, ch)
        cropped.setDevicePixelRatio(self._dpr)
        return cropped

    def get_custom_image_pixmap(
        self, image_path: str, logical_size: QSize, blur_radius: int = 0
    ) -> Optional[QPixmap]:
        """Return a cover-fitted, HiDPI-crisp (and optionally blurred) custom background image."""
        if not HAS_PIL or not image_path:
            return None
        p = Path(image_path)
        if not p.exists() or not p.is_file():
            return None
        w_log = max(1, logical_size.width())
        h_log = max(1, logical_size.height())
        screen = QGuiApplication.primaryScreen()
        dpr = max(1.0, float(screen.devicePixelRatio())) if screen else max(1.0, self._dpr)
        phys_w = max(1, round(w_log * dpr))
        phys_h = max(1, round(h_log * dpr))
        radius = max(0, min(50, int(blur_radius)))
        try:
            mtime = int(p.stat().st_mtime)
        except OSError:
            mtime = 0

        key = (str(p), mtime, phys_w, phys_h, round(dpr, 2), radius)
        if key == self._custom_img_key and self._custom_img_pixmap is not None:
            return self._custom_img_pixmap

        try:
            with Image.open(p) as raw:
                fitted = ImageOps.fit(
                    raw.convert("RGBA"), (phys_w, phys_h), Image.Resampling.LANCZOS
                )
                phys_r = radius * dpr
                if phys_r > 0:
                    if phys_r >= 10:
                        half = fitted.resize(
                            (max(1, phys_w // 2), max(1, phys_h // 2)),
                            Image.Resampling.BILINEAR,
                        )
                        blurred_half = half.filter(ImageFilter.GaussianBlur(radius=phys_r / 2.0))
                        fitted = blurred_half.resize(
                            (phys_w, phys_h), Image.Resampling.BICUBIC
                        )
                    else:
                        fitted = fitted.filter(ImageFilter.GaussianBlur(radius=phys_r))
                data = fitted.tobytes("raw", "RGBA")
                qimg = QImage(
                    data, fitted.width, fitted.height, fitted.width * 4, QImage.Format_RGBA8888
                )
                pm = QPixmap.fromImage(qimg.copy())
                pm.setDevicePixelRatio(dpr)
                self._custom_img_pixmap = pm
                self._custom_img_key = key
                return pm
        except Exception:
            return None
