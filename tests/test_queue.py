"""Tests for priority queue ordering and real vault test agenda files."""

from datetime import date
from pathlib import Path

from glass_agenda.config import build_default_sources
from glass_agenda.models import Horizon, Priority, SourceConfig, TaskStatus
from glass_agenda.queue_engine import compute_counts, filter_and_sort_tasks, load_all_tasks


def test_queue_ordering(tmp_path: Path):
    md = tmp_path / "q.md"
    md.write_text(
        """## 🔥 Сегодня
- [ ] ⚪ Низкий сегодня
- [ ] 🔴 Критичный сегодня
- [/] 🟠 В работе сейчас
- [ ] 🟡 Просроченная @2026-12-26

## 🎯 На неделе
- [ ] 🔴 Через два дня @2026-12-31

## 📦 Как-нибудь
- [ ] Долгий ящик
""",
        encoding="utf-8",
    )
    src = SourceConfig(id="a", path=str(md), name="Тест")
    today = date(2026, 12, 29)
    all_t = load_all_tasks([src], today=today)

    focus = filter_and_sort_tasks(all_t, tab="focus", today=today)
    titles = [t.title for t in focus]
    assert titles == [
        "Просроченная",       # OVERDUE first
        "В работе сейчас",    # TODAY + IN_PROGRESS boosted
        "Критичный сегодня",  # TODAY + P1
        "Низкий сегодня",     # TODAY + P4
    ]

    counts = compute_counts(all_t)
    assert counts["overdue"] == 1
    assert counts["focus"] == 4
    assert counts["upcoming"] == 1
    assert counts["someday"] == 1
    assert counts["all"] == 6


def test_bundled_templates_parse_cleanly():
    root = Path(__file__).resolve().parent.parent
    routine_tpl = root / "assets" / "templates" / "Routine_Example.md"
    assert routine_tpl.exists()
    src = SourceConfig(
        id="tpl_r",
        path=str(routine_tpl),
        name="Вечерняя рутина",
        is_routine=True,
    )
    tasks = load_all_tasks([src], today=date(2026, 12, 29))
    assert len(tasks) >= 4
    assert all(t.is_routine for t in tasks)

    for blank_name in ("Agenda_Template.md", "Agenda_Template_EN.md"):
        blank_p = root / "assets" / "templates" / blank_name
        assert blank_p.exists()
        blank_src = SourceConfig(id="blank", path=str(blank_p), name="Blank")
        assert load_all_tasks([blank_src], today=date(2026, 12, 29)) == []
