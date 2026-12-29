"""macOS native NSWindow desktop-level pinning and vibrancy via ctypes ObjC runtime.

Zero third-party dependencies (no pyobjc needed): talks directly to libobjc.dylib
so GlassAgenda works cleanly out of the box on macOS Apple Silicon & Intel.
"""

from __future__ import annotations

import ctypes
import sys

IS_MAC = sys.platform == "darwin"

# macOS CGWindowLevel constants
K_CG_DESKTOP_WINDOW_LEVEL = -2147483623
K_CG_DESKTOP_ICON_WINDOW_LEVEL = -2147483603
NS_NORMAL_WINDOW_LEVEL = 0
NS_FLOATING_WINDOW_LEVEL = 3

# NSWindowCollectionBehavior flags
NS_WINDOW_COLLECTION_BEHAVIOR_CAN_JOIN_ALL_SPACES = 1 << 0
NS_WINDOW_COLLECTION_BEHAVIOR_STATIONARY = 1 << 4
NS_WINDOW_COLLECTION_BEHAVIOR_IGNORES_CYCLE = 1 << 6

if IS_MAC:
    try:
        _objc = ctypes.cdll.LoadLibrary("/usr/lib/libobjc.A.dylib")
        _objc.sel_registerName.argtypes = [ctypes.c_char_p]
        _objc.sel_registerName.restype = ctypes.c_void_p

        _msg_id = _objc.objc_msgSend
        _msg_id.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        _msg_id.restype = ctypes.c_void_p

        _msg_void_long = ctypes.CFUNCTYPE(
            None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long
        )(("objc_msgSend", _objc))

        _msg_void_ulong = ctypes.CFUNCTYPE(
            None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong
        )(("objc_msgSend", _objc))

        _msg_void_bool = ctypes.CFUNCTYPE(
            None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool
        )(("objc_msgSend", _objc))
    except Exception:
        _objc = None
else:
    _objc = None


def _sel(name: bytes) -> ctypes.c_void_p:
    return _objc.sel_registerName(name)


def _nswindow_from_winid(win_id: int) -> int:
    """In Qt on macOS, widget.winId() returns an NSView*; call [view window]."""
    if not IS_MAC or _objc is None or not win_id:
        return 0
    try:
        ns_win = _msg_id(ctypes.c_void_p(win_id), _sel(b"window"))
        return int(ns_win or 0)
    except Exception:
        return 0


def apply_macos_window_layer(win_id: int, layer_mode: str, peeking: bool = False) -> None:
    """Pin widget cleanly onto the macOS desktop layer (under apps, visible in all Spaces & Exposé)."""
    ns_win = _nswindow_from_winid(win_id)
    if not ns_win:
        return
    try:
        # Remove native rectangular window shadow so our flush liquid glass blends seamlessly
        _msg_void_bool(ctypes.c_void_p(ns_win), _sel(b"setHasShadow:"), False)

        if peeking or layer_mode == "top":
            _msg_void_long(ctypes.c_void_p(ns_win), _sel(b"setLevel:"), NS_FLOATING_WINDOW_LEVEL)
            behavior = NS_WINDOW_COLLECTION_BEHAVIOR_CAN_JOIN_ALL_SPACES
            _msg_void_ulong(ctypes.c_void_p(ns_win), _sel(b"setCollectionBehavior:"), behavior)
        elif layer_mode == "desktop":
            # Sits right on the desktop layer above wallpaper/icons, below all regular apps,
            # persists across Spaces and survives Show Desktop / Exposé!
            level = K_CG_DESKTOP_ICON_WINDOW_LEVEL + 1
            _msg_void_long(ctypes.c_void_p(ns_win), _sel(b"setLevel:"), level)
            behavior = (
                NS_WINDOW_COLLECTION_BEHAVIOR_CAN_JOIN_ALL_SPACES
                | NS_WINDOW_COLLECTION_BEHAVIOR_STATIONARY
                | NS_WINDOW_COLLECTION_BEHAVIOR_IGNORES_CYCLE
            )
            _msg_void_ulong(ctypes.c_void_p(ns_win), _sel(b"setCollectionBehavior:"), behavior)
        else:
            _msg_void_long(ctypes.c_void_p(ns_win), _sel(b"setLevel:"), NS_NORMAL_WINDOW_LEVEL)
            _msg_void_ulong(ctypes.c_void_p(ns_win), _sel(b"setCollectionBehavior:"), 0)
    except Exception:
        pass
