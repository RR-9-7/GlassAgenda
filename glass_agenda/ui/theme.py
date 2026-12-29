"""Minimalist Apple-grade luxury glass stylesheet generator from ThemeConfig."""

from __future__ import annotations

from ..models import ThemeConfig


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return (12, 15, 22)
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return (12, 15, 22)


def rgba_str(hex_color: str, alpha: int) -> str:
    r, g, b = hex_to_rgb(hex_color)
    a = max(0, min(255, int(alpha)))
    return f"rgba({r}, {g}, {b}, {a})"


def is_light_color(hex_color: str) -> bool:
    r, g, b = hex_to_rgb(hex_color)
    luminance = 0.299 * r + 0.587 * g + 0.114 * b
    return luminance > 155


def is_light_glass_theme(theme: ThemeConfig) -> bool:
    """Detect light glass mode reliably from dark text color (works even at 16% opacity!)."""
    return not is_light_color(theme.text_color)


def density_metrics(density: str) -> dict[str, int]:
    if density == "compact":
        return {"row_pad_v": 3, "row_pad_h": 6, "list_gap": 1, "sub_pad_v": 2}
    if density == "spacious":
        return {"row_pad_v": 7, "row_pad_h": 10, "list_gap": 3, "sub_pad_v": 4}
    return {"row_pad_v": 5, "row_pad_h": 8, "list_gap": 2, "sub_pad_v": 3}


def build_widget_stylesheet(theme: ThemeConfig) -> str:
    light = is_light_glass_theme(theme)
    hairline = "rgba(0, 0, 0, 22)" if light else "rgba(255, 255, 255, 18)"
    subtle_fill = "rgba(255, 255, 255, 42)" if light else "rgba(255, 255, 255, 13)"
    hover_fill = "rgba(255, 255, 255, 76)" if light else "rgba(255, 255, 255, 22)"
    active_fill = "rgba(0, 0, 0, 20)" if light else "rgba(255, 255, 255, 30)"
    scroll_handle = "rgba(0, 0, 0, 52)" if light else "rgba(255, 255, 255, 45)"
    scroll_hover = "rgba(0, 0, 0, 95)" if light else "rgba(255, 255, 255, 95)"
    menu_bg = "rgba(244, 245, 248, 244)" if light else "rgba(15, 18, 26, 244)"
    menu_border = "rgba(0, 0, 0, 26)" if light else "rgba(255, 255, 255, 34)"
    border_soft = rgba_str(theme.border_color, min(255, max(24, theme.border_opacity)))
    card_hover = (
        "rgba(255, 255, 255, 64)"
        if light
        else rgba_str(theme.card_color, min(255, max(14, theme.card_opacity + 10)))
    )

    ff = theme.font_family.replace('"', "")
    fs = theme.font_size
    hfs = theme.header_font_size
    bfs = theme.badge_font_size

    return f"""
    QWidget {{
        font-family: "{ff}", "Inter", "Segoe UI Variable", "Segoe UI", sans-serif;
        color: {theme.text_color};
        font-size: {fs}px;
    }}

    #HeaderDate {{
        font-size: {hfs}px;
        font-weight: 600;
        letter-spacing: -0.1px;
        color: {theme.text_color};
        background: transparent;
    }}

    #HeaderCount {{
        font-size: {max(9, fs - 2)}px;
        font-weight: 500;
        color: {theme.muted_text_color};
        background: transparent;
    }}

    #HairlineSep {{
        background: {hairline};
        max-height: 1px;
        min-height: 1px;
    }}

    QPushButton#GlassIconBtn {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        min-width: 22px;
        min-height: 22px;
        max-width: 22px;
        max-height: 22px;
        padding: 0px;
    }}
    QPushButton#GlassIconBtn:hover {{
        background: {hover_fill};
        border-color: {hairline};
    }}
    QPushButton#GlassIconBtn[active="true"] {{
        background: {active_fill};
        border-color: {border_soft};
    }}

    QPushButton#DropdownBtn {{
        background: {subtle_fill};
        border: 1px solid {hairline};
        border-radius: 6px;
        color: {theme.text_color};
        font-size: {max(10, fs - 1)}px;
        font-weight: 500;
        padding: 2px 7px;
        text-align: left;
    }}
    QPushButton#DropdownBtn[idle="true"] {{
        background: transparent;
        border-color: transparent;
        color: {theme.muted_text_color};
    }}
    QPushButton#DropdownBtn:hover {{
        background: {hover_fill};
        border-color: {border_soft};
        color: {theme.text_color};
    }}

    QPushButton#SectionDropdownBtn {{
        background: transparent;
        border: none;
        border-radius: 5px;
        color: {theme.muted_text_color};
        font-size: {max(9, bfs - 1)}px;
        font-weight: 600;
        letter-spacing: 0.7px;
        padding: 3px 4px 1px 4px;
        text-align: left;
    }}
    QPushButton#SectionDropdownBtn:hover {{
        color: {theme.text_color};
    }}

    QLineEdit#SearchInput {{
        background: {subtle_fill};
        border: 1px solid {hairline};
        border-radius: 6px;
        padding: 3px 8px;
        color: {theme.text_color};
        font-size: {max(11, fs - 1)}px;
        selection-background-color: {active_fill};
    }}
    QLineEdit#SearchInput:focus {{
        border-color: {theme.accent_color};
        background: {hover_fill};
    }}

    QFrame#FocusBanner {{
        background: {subtle_fill};
        border: 1px solid {border_soft};
        border-radius: 8px;
    }}

    QFrame#TaskRow {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: {theme.card_radius}px;
    }}
    QFrame#TaskRow[in_progress="true"] {{
        background: {subtle_fill};
        border-color: {hairline};
    }}
    QFrame#TaskRow[expanded="true"] {{
        background: {subtle_fill};
        border-color: {hairline};
    }}

    QLabel#TaskTitle {{
        font-size: {fs}px;
        font-weight: 400;
        color: {theme.text_color};
        background: transparent;
    }}
    QLabel#TaskTitle[in_progress="true"] {{
        font-weight: 500;
    }}
    QLabel#TaskTitle[completed="true"] {{
        color: {theme.muted_text_color};
        text-decoration: line-through;
    }}

    QLabel#MetaQuiet {{
        font-size: {bfs}px;
        color: {theme.muted_text_color};
        background: transparent;
    }}

    QPushButton#RowActionBtn {{
        background: transparent;
        border: none;
        border-radius: 5px;
        min-width: 19px;
        min-height: 19px;
        max-width: 19px;
        max-height: 19px;
        padding: 0px;
    }}
    QPushButton#RowActionBtn:hover {{
        background: {hover_fill};
    }}

    QLineEdit#InlineStepInput {{
        background: transparent;
        border: none;
        border-bottom: 1px solid {hairline};
        padding: 2px 2px;
        color: {theme.text_color};
        font-size: {max(10, fs - 1)}px;
    }}
    QLineEdit#InlineStepInput:focus {{
        border-bottom-color: {theme.accent_color};
    }}

    QProgressBar#ThinProgress {{
        background: {hairline};
        border: none;
        border-radius: 1px;
        max-height: 2px;
        min-height: 2px;
    }}
    QProgressBar#ThinProgress::chunk {{
        background: {theme.accent_color};
        border-radius: 1px;
    }}

    QFrame#UndoToast {{
        background: {menu_bg};
        border: 1px solid {menu_border};
        border-radius: 7px;
    }}

    QScrollArea#TaskScroll {{
        background: transparent;
        border: none;
    }}
    QScrollArea#TaskScroll > QWidget > QWidget {{
        background: transparent;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 4px;
        margin: 2px 0px 2px 0px;
    }}
    QScrollBar::handle:vertical {{
        background: {scroll_handle};
        border-radius: 2px;
        min-height: 22px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {scroll_hover};
    }}
    QScrollArea#TaskScroll[idle="true"] QScrollBar::handle:vertical {{
        background: transparent;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}

    QMenu {{
        background: {menu_bg};
        border: 1px solid {menu_border};
        border-radius: 8px;
        padding: 4px;
        color: {theme.text_color};
        font-size: {max(11, fs)}px;
    }}
    QMenu::item {{
        padding: 5px 11px;
        border-radius: 5px;
    }}
    QMenu::item:selected {{
        background: {active_fill};
        color: {theme.text_color};
    }}
    QMenu::separator {{
        height: 1px;
        background: {hairline};
        margin: 3px 8px;
    }}
    """
