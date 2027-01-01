"""Tests for bilingual i18n parity and custom presets."""

from datetime import date

from glass_agenda.config import (
    THEME_PRESETS,
    apply_preset,
    delete_custom_preset,
    is_custom_preset_key,
    save_custom_preset,
)
from glass_agenda.i18n import STRINGS, format_header_date, tr
from glass_agenda.models import AppConfig, ThemeConfig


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


def test_custom_presets_save_overwrite_apply_persist_and_delete():
    cfg = AppConfig()
    cfg.theme.blur_radius = 12
    cfg.theme.bg_color = "#112233"
    cfg.theme.bg_opacity = 90
    cfg.theme.bg_image_path = "C:/wallpapers/mist.png"
    cfg.theme.bg_image_opacity = 60
    cfg.theme.bg_image_blur = 8
    cfg.theme.accent_color = "#4455AA"
    cfg.theme.molasses = 80
    cfg.theme.font_family = "Inter"

    key = save_custom_preset(cfg, "Мой Зимний")
    assert is_custom_preset_key(key)
    assert cfg.theme.preset == key
    assert key in cfg.custom_presets

    # Overwriting with the same name (case-insensitive) updates the same key
    cfg.theme.blur_radius = 18
    key2 = save_custom_preset(cfg, "мой зимний")
    assert key2 == key
    assert len(cfg.custom_presets) == 1
    assert cfg.custom_presets[key]["blur_radius"] == 18

    # Persist through AppConfig JSON dict roundtrip
    restored = AppConfig.from_dict(cfg.to_dict())
    assert key in restored.custom_presets

    # Switch to built-in preset, then switch back to custom preset
    apply_preset(restored.theme, "obsidian_veil", restored.custom_presets)
    assert restored.theme.bg_color == "#0C0F16"
    assert restored.theme.blur_radius == 28

    apply_preset(restored.theme, key, restored.custom_presets)
    assert restored.theme.preset == key
    assert restored.theme.blur_radius == 18
    assert restored.theme.bg_color == "#112233"
    assert restored.theme.bg_image_path == "C:/wallpapers/mist.png"
    assert restored.theme.bg_image_opacity == 60
    assert restored.theme.bg_image_blur == 8
    assert restored.theme.molasses == 80

    # Delete custom preset
    assert delete_custom_preset(restored, key) is True
    assert key not in restored.custom_presets
    assert restored.theme.preset == ""
    assert delete_custom_preset(restored, "liquid_glass") is False
