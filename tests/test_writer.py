"""Tests for surgical non-destructive Markdown writer."""

from pathlib import Path

from glass_agenda.models import Priority, TaskStatus
from glass_agenda.writer import (
    add_substep,
    add_task,
    move_task_to_completed,
    restore_file_content,
    restore_line,
    set_task_status,
)


def test_toggle_status_preserves_formatting_and_undo(tmp_path: Path):
    md = tmp_path / "tasks.md"
    original = (
        "## 🔥 Сегодня\r\n"
        "- [ ] 🔴 Важная задача @30.12 #тег\r\n"
        "  > Контекст\r\n"
        "- [ ] Вторая задача\r\n"
    )
    md.write_bytes(original.encode("utf-8"))

    ok, old_line = set_task_status(
        md, 1, TaskStatus.DONE, expected_raw="- [ ] 🔴 Важная задача @30.12 #тег"
    )
    assert ok
    assert old_line == "- [ ] 🔴 Важная задача @30.12 #тег"

    updated_bytes = md.read_bytes()
    assert b"\r\n" in updated_bytes
    updated_text = updated_bytes.decode("utf-8")
    assert "- [x] 🔴 Важная задача @30.12 #тег\r\n" in updated_text
    assert "  > Контекст\r\n" in updated_text
    assert "- [ ] Вторая задача\r\n" in updated_text

    # Undo restores bit-for-bit
    assert restore_line(
        md, 1, old_line, current_expected="- [x] 🔴 Важная задача @30.12 #тег"
    )
    assert md.read_bytes().decode("utf-8") == original


def test_add_task_into_specific_section_with_substeps(tmp_path: Path):
    md = tmp_path / "agenda.md"
    md.write_text(
        "## 🔥 Сегодня\n- [ ] Старая задача\n\n## 📦 Как-нибудь\n- [ ] Потом\n",
        encoding="utf-8",
    )

    ok = add_task(
        md,
        title="Запустить акцию",
        priority=Priority.HIGH,
        due_token="сегодня",
        section_heading="🔥 Сегодня",
        subtasks=["Узнать цены", "Сделать макет"],
        note="Бюджет до 10к",
    )
    assert ok
    lines = md.read_text(encoding="utf-8").splitlines()
    assert lines[1] == "- [ ] Старая задача"
    assert lines[2] == "- [ ] 🟠 Запустить акцию @сегодня"
    assert lines[3] == "  > Бюджет до 10к"
    assert lines[4] == "  - [ ] Узнать цены"
    assert lines[5] == "  - [ ] Сделать макет"
    assert "## 📦 Как-нибудь" in lines


def test_add_substep_appends_to_existing_chain(tmp_path: Path):
    md = tmp_path / "proj.md"
    md.write_text(
        "- [ ] Большой проект\n"
        "  - [x] Шаг 1\n"
        "  - [ ] Шаг 2\n"
        "- [ ] Следующая задача\n",
        encoding="utf-8",
    )
    ok = add_substep(md, 0, "Шаг 3", expected_parent_raw="- [ ] Большой проект")
    assert ok
    lines = md.read_text(encoding="utf-8").splitlines()
    assert lines == [
        "- [ ] Большой проект",
        "  - [x] Шаг 1",
        "  - [ ] Шаг 2",
        "  - [ ] Шаг 3",
        "- [ ] Следующая задача",
    ]


def test_move_single_task_creates_done_section_and_undo(tmp_path: Path):
    md = tmp_path / "agenda.md"
    original = (
        "## Сегодня\r\n"
        "- [ ] 🔴 Задача 1\r\n"
        "- [ ] 🟡 Задача 2\r\n"
        "\r\n"
        "## Как-нибудь\r\n"
        "- [ ] Потом\r\n"
    )
    md.write_bytes(original.encode("utf-8"))

    ok, prev = move_task_to_completed(
        md, 1, expected_raw="- [ ] 🔴 Задача 1", done_heading="Выполнено"
    )
    assert ok
    assert prev == original

    text = md.read_bytes().decode("utf-8")
    assert "\r\n" in text
    lines = text.splitlines()
    assert lines == [
        "## Сегодня",
        "- [ ] 🟡 Задача 2",
        "",
        "## Как-нибудь",
        "- [ ] Потом",
        "",
        "## Выполнено",
        "- [x] 🔴 Задача 1",
    ]

    # Undo restores original file bit-for-bit
    assert restore_file_content(md, prev)
    assert md.read_bytes().decode("utf-8") == original


def test_move_multistep_project_appends_to_existing_done_section(tmp_path: Path):
    md = tmp_path / "proj.md"
    md.write_text(
        "## Сегодня\n"
        "- [/] 🟠 Большой проект\n"
        "  > Заметка к проекту\n"
        "  - [x] Шаг 1\n"
        "  - [ ] Шаг 2\n"
        "- [ ] Другая задача\n"
        "\n"
        "## Выполнено\n"
        "- [x] Ранее сделанная\n"
        "\n"
        "---\n"
        "```markdown\n"
        "- [ ] Шпаргалка\n"
        "```\n",
        encoding="utf-8",
    )

    ok, _ = move_task_to_completed(md, 1, expected_raw="- [/] 🟠 Большой проект")
    assert ok
    lines = md.read_text(encoding="utf-8").splitlines()
    done_i = lines.index("## Выполнено")
    sep_i = lines.index("---")
    done_slice = lines[done_i + 1 : sep_i]
    assert "- [x] Ранее сделанная" in done_slice
    assert "- [x] 🟠 Большой проект" in done_slice
    assert "  > Заметка к проекту" in done_slice
    assert "  - [x] Шаг 1" in done_slice
    assert "  - [ ] Шаг 2" in done_slice
    assert lines.count("## Выполнено") == 1
    assert "- [ ] Другая задача" in lines[:done_i]

