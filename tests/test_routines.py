"""Tests for Daily Routines (overnight windows, top-pinning, daily auto-reset) & macOS safety."""

from datetime import date, datetime
from pathlib import Path

from glass_agenda.macos_effects import apply_macos_window_layer
from glass_agenda.models import SourceConfig
from glass_agenda.queue_engine import (
    compute_routine_progress,
    filter_and_sort_tasks,
    load_all_tasks,
)
from glass_agenda.routines import (
    check_and_reset_routines,
    is_routine_active_now,
    routine_logical_day,
)
from glass_agenda.writer import reset_routine_file


def test_overnight_routine_window_and_logical_day():
    src = SourceConfig(
        id="r1",
        path="evening.md",
        name="Вечерняя рутина",
        is_routine=True,
        routine_start_time="22:00",
        routine_end_time="02:00",
    )
    assert not is_routine_active_now(src, datetime(2026, 12, 29, 21, 59))
    assert is_routine_active_now(src, datetime(2026, 12, 29, 22, 0))
    assert is_routine_active_now(src, datetime(2026, 12, 29, 23, 45))
    assert is_routine_active_now(src, datetime(2026, 12, 30, 0, 30))
    assert is_routine_active_now(src, datetime(2026, 12, 30, 2, 0))
    assert not is_routine_active_now(src, datetime(2026, 12, 30, 2, 1))

    # At 00:30 during 22:00-02:00 window, logical day is still Dec 29 (does NOT wipe mid-routine!)
    assert routine_logical_day(src, datetime(2026, 12, 29, 22, 15)) == date(2026, 12, 29)
    assert routine_logical_day(src, datetime(2026, 12, 30, 0, 45)) == date(2026, 12, 29)
    # After 02:00, logical day flips to Dec 30
    assert routine_logical_day(src, datetime(2026, 12, 30, 8, 0)) == date(2026, 12, 30)


def test_routine_daily_auto_reset_preserves_formatting(tmp_path: Path):
    md = tmp_path / "evening.md"
    md.write_bytes(
        (
            "## Вечерняя рутина\r\n"
            "- [x] Шаг 1\r\n"
            "- [/] Шаг 2\r\n"
            "- [ ] Шаг 3\r\n"
            "  > Заметка\r\n"
        ).encode("utf-8")
    )
    src = SourceConfig(
        id="r1",
        path=str(md),
        name="Вечерняя рутина",
        is_routine=True,
        routine_start_time="22:00",
        routine_end_time="02:00",
        routine_last_reset="2026-12-29",
    )

    # At 01:00 on Dec 30 (still inside Dec 29 evening cycle) -> NO reset yet
    assert check_and_reset_routines([src], now=datetime(2026, 12, 30, 1, 0)) == []
    assert "- [x] Шаг 1" in md.read_text(encoding="utf-8")

    # At 09:00 on Dec 30 -> new logical day -> resets [x] and [/] cleanly!
    assert check_and_reset_routines([src], now=datetime(2026, 12, 30, 9, 0)) == ["r1"]
    assert src.routine_last_reset == "2026-12-30"
    raw = md.read_bytes().decode("utf-8")
    assert "\r\n" in raw
    assert "- [ ] Шаг 1\r\n- [ ] Шаг 2\r\n- [ ] Шаг 3\r\n  > Заметка\r\n" in raw


def test_routine_pins_to_very_top_at_scheduled_time_and_hides_outside(tmp_path: Path):
    urgent_md = tmp_path / "urgent.md"
    urgent_md.write_text(
        "## 🔥 Сегодня\n- [ ] 🔴 Критичная просрочка @2026-12-25\n", encoding="utf-8"
    )
    routine_md = tmp_path / "evening.md"
    routine_md.write_text(
        "## Вечер\n- [x] Выпить магний\n- [ ] Проветрить комнату\n- [ ] Почитать книгу\n",
        encoding="utf-8",
    )

    src_urgent = SourceConfig(id="u1", path=str(urgent_md), name="Проекты")
    src_routine = SourceConfig(
        id="r1",
        path=str(routine_md),
        name="Вечерняя рутина",
        is_routine=True,
        routine_start_time="22:00",
        routine_end_time="02:00",
        routine_hide_outside=True,
    )

    # At 15:00 -> routine hidden outside its window
    t_day = load_all_tasks([src_urgent, src_routine], now=datetime(2026, 12, 29, 15, 0))
    focus_day = filter_and_sort_tasks(t_day, tab="focus", today=date(2026, 12, 29))
    assert [t.title for t in focus_day] == ["Критичная просрочка"]

    # At 22:15 -> evening routine automatically rises to VERY TOP above urgent overdue!
    t_night = load_all_tasks([src_urgent, src_routine], now=datetime(2026, 12, 29, 22, 15))
    prog = compute_routine_progress(t_night)
    assert prog["r1"] == (1, 3)

    focus_night = filter_and_sort_tasks(t_night, tab="focus", today=date(2026, 12, 29))
    assert [t.title for t in focus_night] == [
        "Проветрить комнату",
        "Почитать книгу",
        "Критичная просрочка",
    ]


def test_manual_reset_and_macos_noop_safety(tmp_path: Path):
    md = tmp_path / "r.md"
    md.write_text("- [x] Done step\n- [ ] Todo step\n", encoding="utf-8")
    assert reset_routine_file(md) == 1
    assert md.read_text(encoding="utf-8") == "- [ ] Done step\n- [ ] Todo step\n"
    # Safe no-op on non-macOS
    apply_macos_window_layer(0, "desktop")
