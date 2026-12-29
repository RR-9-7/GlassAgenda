"""Tests for GlassAgenda Markdown parser."""

from datetime import date
from pathlib import Path

from glass_agenda.models import Horizon, Priority, SourceConfig, TaskStatus
from glass_agenda.parser import get_file_sections, parse_markdown_file


def _src(path: Path, name: str = "Тест") -> SourceConfig:
    return SourceConfig(id="s1", path=str(path), name=name, color="#7C9CFF", icon="🚀")


def test_hierarchical_headings_and_frontmatter(tmp_path: Path):
    md = tmp_path / "agenda.md"
    md.write_text(
        """---
source: Жизнь
color: "#34D399"
icon: "🌿"
---

## 🔥 Сегодня (Срочно)

### Обязательства
- [ ] 🔴 Продлить сертификат @2026-12-28
- [/] 🟠 Проверить налоги @сегодня 15:00 #финансы

### Бытовые
- [ ] Купить лампу

## 📦 Как-нибудь (Долгий ящик)

### Личное
- [ ] Посмотреть видео https://example.com/v1
  > Интересный разбор
""",
        encoding="utf-8",
    )

    today = date(2026, 12, 29)
    tasks = parse_markdown_file(md, _src(md, name=""), today=today)
    assert len(tasks) == 4

    t0, t1, t2, t3 = tasks
    assert t0.source_name == "Жизнь"
    assert t0.category == "Обязательства"
    assert t0.priority == Priority.CRITICAL
    assert t0.horizon == Horizon.OVERDUE
    assert t0.is_overdue(today)

    assert t1.status == TaskStatus.IN_PROGRESS
    assert t1.horizon == Horizon.TODAY
    assert t1.due_date == today
    assert t1.due_time == "15:00"
    assert t1.tags == ["финансы"]

    assert t2.category == "Бытовые"
    assert t2.horizon == Horizon.TODAY
    assert t2.priority == Priority.MEDIUM

    assert t3.category == "Личное"
    assert t3.horizon == Horizon.SOMEDAY
    assert t3.priority == Priority.LOW
    assert t3.links == ["https://example.com/v1"]
    assert t3.notes == ["Интересный разбор"]


def test_multistep_progress_next_step_and_urgency_propagation(tmp_path: Path):
    md = tmp_path / "project.md"
    md.write_text(
        """## 📦 Как-нибудь

### Медийка
- [ ] 🟠 Видео-портфолио
  - [x] Прогнать фото через нейронку
  - [ ] Написать тексты @сегодня
  - [ ] Озвучить
    - [ ] Подобрать микрофон
    - [ ] Записать голос
""",
        encoding="utf-8",
    )

    today = date(2026, 12, 29)
    tasks = parse_markdown_file(md, _src(md, "Проекты"), today=today)
    assert len(tasks) == 1
    proj = tasks[0]
    assert proj.is_project
    # Leaf steps: 1 done ("Прогнать фото"), 3 remaining ("Написать тексты", "Подобрать микрофон", "Записать голос")
    assert proj.progress() == (1, 4)
    nxt = proj.next_step()
    assert nxt is not None
    assert nxt.title == "Написать тексты"
    # Subtask due today bubbles TODAY urgency up to parent card!
    assert proj.horizon == Horizon.TODAY


def test_date_rollover_and_weekday_parsing(tmp_path: Path):
    md = tmp_path / "dates.md"
    md.write_text(
        """## Задачи
- [ ] Новогодняя задача @05.01
- [ ] Просроченная @25.12
- [ ] На завтра @завтра 10:30
- [ ] В пятницу @пт
- [ ] С приоритетом кодом !1
- [ ] ==🔴Выделенная в Obsidian==
- [ ] English Friday task @fri 09:00
- [ ] Day after tomorrow @dayafter
""",
        encoding="utf-8",
    )
    today = date(2026, 12, 29)  # Tuesday
    tasks = parse_markdown_file(md, _src(md), today=today)
    assert tasks[0].due_date == date(2027, 1, 5)
    assert tasks[0].horizon == Horizon.UPCOMING
    assert tasks[1].due_date == date(2026, 12, 25)
    assert tasks[1].horizon == Horizon.OVERDUE
    assert tasks[2].due_date == date(2026, 12, 30)
    assert tasks[2].due_time == "10:30"
    assert tasks[3].due_date == date(2027, 1, 1)  # Next Friday
    assert tasks[4].priority == Priority.CRITICAL
    assert tasks[4].title == "С приоритетом кодом"
    assert tasks[5].priority == Priority.CRITICAL
    assert tasks[5].title == "Выделенная в Obsidian"
    assert tasks[6].due_date == date(2027, 1, 1)
    assert tasks[6].due_time == "09:00"
    assert tasks[7].due_date == date(2026, 12, 31)


def test_get_file_sections(tmp_path: Path):
    md = tmp_path / "sec.md"
    md.write_text("# Заголовок\n## 🔥 Сегодня\n### Личное\n- [ ] Тест\n", encoding="utf-8")
    assert get_file_sections(md) == ["Заголовок", "🔥 Сегодня", "Личное"]
