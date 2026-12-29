"""Tests for bilingual i18n parity and custom presets."""

from datetime import date

from glass_agenda.config import THEME_PRESETS, apply_preset
from glass_agenda.i18n import STRINGS, format_header_date, tr
from glass_agenda.models import ThemeConfig


def test_i18n_ru_en_key_parity():
    ru_keys = set(STRINGS["ru"].keys())
    en_keys = set(STRINGS["en"].keys())
    assert ru_keys == en_keys, f"Mismatch: only_ru={ru_keys - en_keys}, only_en={en_keys - ru_keys}"


def test_header_date_bilingual():
    d = date(2026, 12, 29)  # Tuesday
    assert format_header_date(d, "ru") == "29 декабря · Вт"
    assert format_header_date(d, "en") == "Dec 29 · Tue"
    assert tr("tab_focus", "en") == "Focus"
    assert tr("tab_focus", "ru") == "Фокус"


def test_liquid_glass_preset_exact_values():
    assert "liquid_glass" in THEME_PRESETS
    t = apply_preset(ThemeConfig(), "liquid_glass")
    assert t.blur_mode == "frosted"
    assert t.blur_radius == 4
    assert t.bg_color.upper() == "#AFAFAF"
    assert int(t.bg_opacity * 100 / 255) == 16
    assert t.border_color.upper() == "#FFF4F2"
    assert int(t.border_opacity * 100 / 255) == 19
    assert t.text_color.upper() == "#000000"
    assert t.muted_text_color.upper() == "#000000"
    assert t.accent_color.upper() == "#00007F"
    assert 0 <= t.molasses <= 100
    assert t.molasses == 65
