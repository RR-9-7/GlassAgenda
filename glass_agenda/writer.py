"""Surgical, non-destructive two-way Markdown writer for GlassAgenda."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from .models import Priority, TaskStatus

RE_CHECKBOX_SUB = re.compile(r"^(\s*[-*+]\s+\[)([ xX/\-])(\]\s+.*)$")
RE_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def _read_lines_preserving_eol(path: Path) -> tuple[list[str], str, bool]:
    raw = path.read_bytes().decode("utf-8-sig")
    eol = "\r\n" if "\r\n" in raw else "\n"
    ends_with_newline = raw.endswith("\n")
    lines = raw.splitlines()
    return lines, eol, ends_with_newline


def _write_lines_preserving_eol(
    path: Path, lines: list[str], eol: str, ends_with_newline: bool
) -> None:
    content = eol.join(lines)
    if ends_with_newline or (lines and not content.endswith(eol)):
        content += eol
    path.write_bytes(content.encode("utf-8"))


def _locate_line(
    lines: list[str], line_index: int, expected_raw: Optional[str]
) -> Optional[int]:
    """Safely find target line even if the file shifted by a few lines."""
    if 0 <= line_index < len(lines):
        if expected_raw is None or lines[line_index] == expected_raw:
            return line_index
    if expected_raw is not None:
        # Search outward from line_index
        for offset in range(1, max(len(lines), 1)):
            for cand in (line_index - offset, line_index + offset):
                if 0 <= cand < len(lines) and lines[cand] == expected_raw:
                    return cand
    if 0 <= line_index < len(lines) and RE_CHECKBOX_SUB.match(lines[line_index]):
        return line_index
    return None


def set_task_status(
    file_path: str | Path,
    line_index: int,
    new_status: TaskStatus,
    expected_raw: Optional[str] = None,
) -> tuple[bool, Optional[str]]:
    """Update a single checkbox token (`[ ]`, `[/]`, `[x]`, `[-]`) in place.

    Returns (success, previous_line_content) so callers can support Undo.
    """
    path = Path(file_path)
    if not path.exists():
        return False, None

    lines, eol, ends_nl = _read_lines_preserving_eol(path)
    idx = _locate_line(lines, line_index, expected_raw)
    if idx is None:
        return False, None

    old_line = lines[idx]
    m = RE_CHECKBOX_SUB.match(old_line)
    if not m:
        return False, None

    new_line = f"{m.group(1)}{new_status.value}{m.group(3)}"
    if new_line == old_line:
        return True, old_line

    lines[idx] = new_line
    _write_lines_preserving_eol(path, lines, eol, ends_nl)
    return True, old_line


def restore_line(
    file_path: str | Path,
    line_index: int,
    original_line: str,
    current_expected: Optional[str] = None,
) -> bool:
    """Restore an exact line (used for Undo toast)."""
    path = Path(file_path)
    if not path.exists():
        return False
    lines, eol, ends_nl = _read_lines_preserving_eol(path)
    idx = _locate_line(lines, line_index, current_expected)
    if idx is None:
        return False
    lines[idx] = original_line
    _write_lines_preserving_eol(path, lines, eol, ends_nl)
    return True


def add_task(
    file_path: str | Path,
    title: str,
    priority: Optional[Priority] = None,
    due_token: str = "",
    section_heading: str = "",
    subtasks: Optional[list[str]] = None,
    note: str = "",
    status: TaskStatus = TaskStatus.TODO,
) -> bool:
    """Append a properly formatted Markdown task into a chosen section (or end of file)."""
    path = Path(file_path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")

    lines, eol, ends_nl = _read_lines_preserving_eol(path)

    parts = [f"- [{status.value}]"]
    if priority is not None:
        parts.append(priority.emoji)
    parts.append(title.strip())
    if due_token.strip():
        tok = due_token.strip()
        if not tok.startswith("@") and not tok.startswith("📅"):
            tok = f"@{tok}"
        parts.append(tok)

    new_block = [" ".join(parts)]
    if note.strip():
        new_block.append(f"  > {note.strip()}")
    if subtasks:
        for st in subtasks:
            s = st.strip()
            if s:
                new_block.append(f"  - [ ] {s}")

    if section_heading.strip():
        target = section_heading.strip()
        sec_idx: Optional[int] = None
        sec_level: int = 2
        for i, ln in enumerate(lines):
            m = RE_HEADING.match(ln.strip())
            if m and m.group(2).strip() == target:
                sec_idx = i
                sec_level = len(m.group(1))
                break

        if sec_idx is not None:
            # Find end of section (before next heading of <= sec_level)
            insert_at = len(lines)
            for j in range(sec_idx + 1, len(lines)):
                m = RE_HEADING.match(lines[j].strip())
                if m and len(m.group(1)) <= sec_level:
                    insert_at = j
                    break
            # Walk back past trailing blank lines inside the section
            while insert_at > sec_idx + 1 and not lines[insert_at - 1].strip():
                insert_at -= 1
            lines[insert_at:insert_at] = new_block
            _write_lines_preserving_eol(path, lines, eol, True)
            return True
        else:
            # Create the section at bottom
            if lines and lines[-1].strip():
                lines.append("")
            lines.append(f"## {target}")
            lines.extend(new_block)
            _write_lines_preserving_eol(path, lines, eol, True)
            return True

    # Append at end of file
    if lines and lines[-1].strip():
        pass
    lines.extend(new_block)
    _write_lines_preserving_eol(path, lines, eol, True)
    return True


def add_substep(
    file_path: str | Path,
    parent_line_index: int,
    substep_title: str,
    expected_parent_raw: Optional[str] = None,
) -> bool:
    """Insert a new nested `- [ ] substep` under an existing task."""
    path = Path(file_path)
    if not path.exists() or not substep_title.strip():
        return False

    lines, eol, ends_nl = _read_lines_preserving_eol(path)
    idx = _locate_line(lines, parent_line_index, expected_parent_raw)
    if idx is None:
        return False

    parent_line = lines[idx]
    parent_ws = parent_line[: len(parent_line) - len(parent_line.lstrip())]
    parent_indent = len(parent_ws.replace("\t", "    "))

    # Find the end of this parent's existing children/notes block
    insert_at = idx + 1
    child_ws = parent_ws + "  "
    while insert_at < len(lines):
        cur = lines[insert_at]
        if not cur.strip():
            # Look ahead: if next non-empty line is still deeper indented, stay inside block
            nxt = insert_at + 1
            while nxt < len(lines) and not lines[nxt].strip():
                nxt += 1
            if nxt < len(lines):
                nxt_indent = len(
                    lines[nxt][: len(lines[nxt]) - len(lines[nxt].lstrip())].replace("\t", "    ")
                )
                if nxt_indent > parent_indent:
                    insert_at += 1
                    continue
            break
        cur_ws = cur[: len(cur) - len(cur.lstrip())]
        cur_indent = len(cur_ws.replace("\t", "    "))
        if cur_indent > parent_indent or (cur.strip().startswith(">") and cur_indent >= parent_indent):
            if RE_CHECKBOX_SUB.match(cur) and cur_indent > parent_indent:
                child_ws = cur_ws
            insert_at += 1
        else:
            break

    lines.insert(insert_at, f"{child_ws}- [ ] {substep_title.strip()}")
    _write_lines_preserving_eol(path, lines, eol, ends_nl)
    return True


def reset_routine_file(file_path: str | Path) -> int:
    """Surgically reset all `[x]` / `[/]` checkboxes in a daily routine file back to `[ ]`.

    Preserves all headings, notes, indentation, and line endings bit-for-bit.
    Returns number of checkboxes reset.
    """
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return 0
    lines, eol, ends_nl = _read_lines_preserving_eol(path)
    changed = 0
    in_fence = False
    for idx, line in enumerate(lines):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = RE_CHECKBOX_SUB.match(line)
        if m and m.group(2).lower() in ("x", "/"):
            lines[idx] = f"{m.group(1)} {m.group(3)}"
            changed += 1
    if changed > 0:
        _write_lines_preserving_eol(path, lines, eol, ends_nl)
    return changed


_DONE_HEADING_KEYWORDS = ("выполнен", "сделано", "completed", "done")


def _find_block_end(lines: list[str], start_idx: int) -> int:
    """Return exclusive end index of a task block (task line + nested substeps/notes)."""
    parent_line = lines[start_idx]
    parent_ws = parent_line[: len(parent_line) - len(parent_line.lstrip())]
    parent_indent = len(parent_ws.replace("\t", "    "))

    end_idx = start_idx + 1
    while end_idx < len(lines):
        cur = lines[end_idx]
        if not cur.strip():
            # Stay inside block only if next non-empty line is still deeper indented
            nxt = end_idx + 1
            while nxt < len(lines) and not lines[nxt].strip():
                nxt += 1
            if nxt < len(lines):
                nxt_line = lines[nxt]
                nxt_ws = nxt_line[: len(nxt_line) - len(nxt_line.lstrip())]
                nxt_indent = len(nxt_ws.replace("\t", "    "))
                if nxt_indent > parent_indent:
                    end_idx += 1
                    continue
            break
        cur_ws = cur[: len(cur) - len(cur.lstrip())]
        cur_indent = len(cur_ws.replace("\t", "    "))
        if cur_indent > parent_indent or (
            cur.strip().startswith(">") and cur_indent >= parent_indent
        ):
            end_idx += 1
        else:
            break
    return end_idx


def _find_done_section(lines: list[str]) -> tuple[Optional[int], int]:
    """Locate an existing '## Выполнено' / '## Выполненные' / '## Completed' heading outside code fences."""
    in_fence = False
    found_idx: Optional[int] = None
    found_level = 2
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = RE_HEADING.match(s)
        if m:
            title_low = m.group(2).strip().lower()
            if any(kw in title_low for kw in _DONE_HEADING_KEYWORDS):
                found_idx = i
                found_level = len(m.group(1))
    return found_idx, found_level


def move_task_to_completed(
    file_path: str | Path,
    line_index: int,
    expected_raw: Optional[str] = None,
    done_heading: str = "Выполнено",
) -> tuple[bool, Optional[str]]:
    """Mark a top-level task `[x]` and move its entire block to the bottom `## Выполнено` section.

    Returns `(success, original_full_text)` so Undo can restore the exact previous state.
    """
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return False, None

    original_text = path.read_bytes().decode("utf-8-sig")
    eol = "\r\n" if "\r\n" in original_text else "\n"
    lines = original_text.splitlines()

    idx = _locate_line(lines, line_index, expected_raw)
    if idx is None:
        return False, None

    m = RE_CHECKBOX_SUB.match(lines[idx])
    if not m:
        return False, None

    # Extract full task block (task + indented notes/substeps)
    end_idx = _find_block_end(lines, idx)
    block = lines[idx:end_idx]
    block[0] = f"{m.group(1)}x{m.group(3)}"

    # Check if already inside the done section — if so, just update checkbox in place
    done_idx, _ = _find_done_section(lines)
    if done_idx is not None and idx > done_idx:
        lines[idx] = block[0]
        _write_lines_preserving_eol(path, lines, eol, True)
        return True, original_text

    # Remove block from original position
    del lines[idx:end_idx]
    # Avoid double blank lines left behind at removal spot
    if 0 < idx < len(lines) and not lines[idx - 1].strip() and not lines[idx].strip():
        del lines[idx]

    # Locate (or create) bottom Completed section
    done_idx, done_level = _find_done_section(lines)
    if done_idx is not None:
        insert_at = len(lines)
        in_fence = False
        for j in range(done_idx + 1, len(lines)):
            s = lines[j].strip()
            if s.startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            mh = RE_HEADING.match(s)
            if (mh and len(mh.group(1)) <= done_level) or s == "---":
                insert_at = j
                break
        while insert_at > done_idx + 1 and not lines[insert_at - 1].strip():
            insert_at -= 1
        lines[insert_at:insert_at] = block
    else:
        # Append a new ## Выполнено section cleanly at the very bottom
        while lines and not lines[-1].strip():
            lines.pop()
        if lines:
            lines.append("")
        lines.append(f"## {done_heading}")
        lines.extend(block)

    _write_lines_preserving_eol(path, lines, eol, True)
    return True, original_text


def restore_file_content(file_path: str | Path, original_text: str) -> bool:
    """Restore full file content (used for bit-for-bit Undo after moving a task)."""
    path = Path(file_path)
    if not path.parent.exists():
        return False
    path.write_bytes(original_text.encode("utf-8"))
    return True


