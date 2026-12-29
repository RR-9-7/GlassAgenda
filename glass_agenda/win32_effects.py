"""Windows 10/11 native DWM Acrylic/Blur, rounded HRGN, desktop pinning, and global hotkeys."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

IS_WIN = sys.platform == "win32"

if IS_WIN:
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    dwmapi = ctypes.windll.dwmapi

    class ACCENT_POLICY(ctypes.Structure):
        _fields_ = [
            ("AccentState", ctypes.c_int),
            ("AccentFlags", ctypes.c_int),
            ("GradientColor", ctypes.c_uint32),
            ("AnimationId", ctypes.c_int),
        ]

    class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
        _fields_ = [
            ("Attribute", ctypes.c_int),
            ("Data", ctypes.POINTER(ACCENT_POLICY)),
            ("SizeOfData", ctypes.c_size_t),
        ]

    class WINDOWPOS(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("hwndInsertAfter", wintypes.HWND),
            ("x", ctypes.c_int),
            ("y", ctypes.c_int),
            ("cx", ctypes.c_int),
            ("cy", ctypes.c_int),
            ("flags", ctypes.c_uint),
        ]

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    WCA_ACCENT_POLICY = 19
    ACCENT_DISABLED = 0
    ACCENT_ENABLE_GRADIENT = 1
    ACCENT_ENABLE_TRANSPARENTGRADIENT = 2
    ACCENT_ENABLE_BLURBEHIND = 3
    ACCENT_ENABLE_ACRYLICBLURBEHIND = 4

    HWND_BOTTOM = 1
    HWND_TOP = 0
    HWND_TOPMOST = -1
    HWND_NOTOPMOST = -2

    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOZORDER = 0x0004
    SWP_NOACTIVATE = 0x0010
    SWP_FRAMECHANGED = 0x0020

    GWL_EXSTYLE = -20
    GWLP_HWNDPARENT = -8
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_APPWINDOW = 0x00040000
    WS_EX_NOACTIVATE = 0x08000000

    SetWindowLongPtrW = (
        user32.SetWindowLongPtrW
        if ctypes.sizeof(ctypes.c_void_p) == 8
        else user32.SetWindowLongW
    )
    SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    SetWindowLongPtrW.restype = ctypes.c_void_p

    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    WM_WINDOWPOSCHANGING = 0x0046
    WM_HOTKEY = 0x0312

    MOD_ALT = 0x0001
    MOD_CONTROL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_WIN = 0x0008
    MOD_NOREPEAT = 0x4000

    SetWindowCompositionAttribute = user32.SetWindowCompositionAttribute
    SetWindowCompositionAttribute.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(WINDOWCOMPOSITIONATTRIBDATA),
    ]
    SetWindowCompositionAttribute.restype = ctypes.c_bool

    SetWindowRgn = user32.SetWindowRgn
    SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
    SetWindowRgn.restype = ctypes.c_int

    CreateRoundRectRgn = gdi32.CreateRoundRectRgn
    CreateRoundRectRgn.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
    ]
    CreateRoundRectRgn.restype = wintypes.HRGN


def _hex_to_abgr(hex_color: str, alpha: int) -> int:
    """Convert #RRGGBB + alpha (0..255) to Win32 0xAABBGGRR."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        r, g, b = 17, 21, 32
    else:
        r = int(h[0:2], 16)
        g = int(h[2:4], 16)
        b = int(h[4:6], 16)
    a = max(0, min(255, int(alpha)))
    return (a << 24) | (b << 16) | (g << 8) | r


def apply_window_blur(
    hwnd: int,
    blur_mode: str,
    bg_color: str,
    bg_opacity: int,
    dragging: bool = False,
) -> None:
    """Apply real Windows 10/11 Acrylic or BlurBehind effect on HWND."""
    if not IS_WIN or not hwnd:
        return

    policy = ACCENT_POLICY()
    policy.AnimationId = 0

    if blur_mode == "dwm_blur":
        policy.AccentState = ACCENT_ENABLE_BLURBEHIND
        policy.AccentFlags = 0
        policy.GradientColor = 0
    else:
        # "frosted" uses our zero-artifact Qt antialiased blurred wallpaper;
        # disable Win32 DWM acrylic so Windows 10 NEVER draws square corner artifacts!
        policy.AccentState = ACCENT_DISABLED
        policy.AccentFlags = 0
        policy.GradientColor = 0

    data = WINDOWCOMPOSITIONATTRIBDATA()
    data.Attribute = WCA_ACCENT_POLICY
    data.Data = ctypes.pointer(policy)
    data.SizeOfData = ctypes.sizeof(policy)
    try:
        SetWindowCompositionAttribute(wintypes.HWND(hwnd), ctypes.byref(data))
    except Exception:
        pass


def apply_rounded_region(hwnd: int, radius_px: int, blur_mode: str) -> None:
    """Apply rounded HRGN only when using legacy DWM blur; clear for Qt antialiased glass."""
    if not IS_WIN or not hwnd:
        return
    try:
        if blur_mode == "dwm_blur" and radius_px > 0:
            rect = RECT()
            if user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
                w = rect.right - rect.left
                h = rect.bottom - rect.top
                diam = max(2, int(radius_px) * 2)
                hrgn = CreateRoundRectRgn(0, 0, w + 1, h + 1, diam, diam)
                SetWindowRgn(wintypes.HWND(hwnd), hrgn, True)
        else:
            SetWindowRgn(wintypes.HWND(hwnd), None, True)
    except Exception:
        pass


def find_desktop_defview() -> int:
    """Find Windows SHELLDLL_DefView handle so desktop widgets survive Win+D."""
    if not IS_WIN:
        return 0
    try:
        progman = user32.FindWindowW("Progman", None)
        if progman:
            defview = user32.FindWindowExW(progman, 0, "SHELLDLL_DefView", None)
            if defview:
                return int(defview)
        found = [0]

        def _cb(hwnd, _lparam):
            dv = user32.FindWindowExW(hwnd, 0, "SHELLDLL_DefView", None)
            if dv:
                found[0] = int(dv)
                return False
            return True

        cb = EnumWindowsProc(_cb)
        user32.EnumWindows(cb, 0)
        return found[0]
    except Exception:
        return 0


def attach_owner_to_desktop(hwnd: int, attach: bool) -> None:
    """Set SHELLDLL_DefView as owner (keeps Acrylic + input AND survives Win+D)."""
    if not IS_WIN or not hwnd:
        return
    try:
        owner = find_desktop_defview() if attach else 0
        SetWindowLongPtrW(wintypes.HWND(hwnd), GWLP_HWNDPARENT, ctypes.c_void_p(owner))
    except Exception:
        pass


def send_to_desktop_bottom(hwnd: int) -> None:
    """Push window to the bottom of the Z-order (desktop widget layer)."""
    if not IS_WIN or not hwnd:
        return
    try:
        user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(HWND_BOTTOM),
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception:
        pass


def set_topmost(hwnd: int, topmost: bool) -> None:
    if not IS_WIN or not hwnd:
        return
    try:
        flag = HWND_TOPMOST if topmost else HWND_NOTOPMOST
        user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(flag),
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception:
        pass


def enforce_bottom_on_pos_changing(lparam: int) -> None:
    """Called inside WM_WINDOWPOSCHANGING when layer_mode == 'desktop'."""
    if not IS_WIN or not lparam:
        return
    try:
        pos = ctypes.cast(lparam, ctypes.POINTER(WINDOWPOS)).contents
        pos.hwndInsertAfter = wintypes.HWND(HWND_BOTTOM)
    except Exception:
        pass


def set_toolwindow_style(hwnd: int, hide_from_taskbar: bool) -> None:
    """Hide window from Windows Taskbar and Alt+Tab when pinned to desktop."""
    if not IS_WIN or not hwnd:
        return
    try:
        ex_style = user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
        if hide_from_taskbar:
            ex_style = (ex_style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
        else:
            ex_style = (ex_style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
        user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE, ex_style)
        user32.SetWindowPos(
            wintypes.HWND(hwnd),
            0,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
    except Exception:
        pass


_VK_SPECIAL = {
    "SPACE": 0x20,
    "TAB": 0x09,
    "ENTER": 0x0D,
    "RETURN": 0x0D,
    "ESC": 0x1B,
    "INSERT": 0x2D,
    "HOME": 0x24,
    "END": 0x23,
    "F1": 0x70,
    "F2": 0x71,
    "F3": 0x72,
    "F4": 0x73,
    "F5": 0x74,
    "F6": 0x75,
    "F7": 0x76,
    "F8": 0x77,
    "F9": 0x78,
    "F10": 0x79,
    "F11": 0x7A,
    "F12": 0x7B,
}


def parse_hotkey_string(hotkey: str) -> tuple[int, int] | None:
    """Parse 'Ctrl+Alt+Space' into (win32_modifiers, vk_code)."""
    if not IS_WIN or not hotkey:
        return None
    parts = [p.strip().upper() for p in hotkey.split("+") if p.strip()]
    mods = MOD_NOREPEAT
    vk = 0
    for p in parts:
        if p in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif p == "ALT":
            mods |= MOD_ALT
        elif p == "SHIFT":
            mods |= MOD_SHIFT
        elif p in ("WIN", "META", "SUPER"):
            mods |= MOD_WIN
        elif p in _VK_SPECIAL:
            vk = _VK_SPECIAL[p]
        elif len(p) == 1 and p.isalnum():
            vk = ord(p)
    if vk == 0:
        return None
    return mods, vk


def register_global_hotkey(hwnd: int, hotkey_id: int, hotkey_str: str) -> bool:
    if not IS_WIN or not hwnd:
        return False
    unregister_global_hotkey(hwnd, hotkey_id)
    parsed = parse_hotkey_string(hotkey_str)
    if not parsed:
        return False
    mods, vk = parsed
    try:
        return bool(user32.RegisterHotKey(wintypes.HWND(hwnd), hotkey_id, mods, vk))
    except Exception:
        return False


def unregister_global_hotkey(hwnd: int, hotkey_id: int) -> None:
    if not IS_WIN or not hwnd:
        return
    try:
        user32.UnregisterHotKey(wintypes.HWND(hwnd), hotkey_id)
    except Exception:
        pass
