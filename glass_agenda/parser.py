"""Resilient Markdown task parser for GlassAgenda.

Supports:
- Optional YAML frontmatter (`source`, `color`, `icon`, `default_horizon`)
- Hierarchical Markdown headings (`#`..`######`) separating Horizon & Category
- Standard checkboxes (`- [ ]`, `- [/]`, `- [x]`, `- [-]`)
- Nested multi-step projects (any depth of indented checkboxes)
- Notes (`> ...` or indented context lines) and clickable URLs
- Priorities (`🔴`/`!1`, `🟠`/`!2`, `🟡`/`!3`, `⚪`/`🟢`/`!4`, Obsidian `==...==`)
- Dates (`@сегодня`, `@завтра`, `@послезавтра`, `@пн..@вс`, `@30.12`, `@30.12.2026`,
  `@2026-12-30`, `📅 2026-12-30`, optional time `14:30`)
- Inline tags (`#звонок`, `#15мин`)
- Optional legacy mode for plain-text task lists without checkboxes
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from .models import Horizon, Priority, SourceConfig, TaskItem, TaskStatus

# Regexes
RE_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
RE_CHECKBOX = re.compile(r"^(\s*)[-*+]\s+\[([ xX/\-])\]\s+(.*)$")
RE_PLAIN_BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
RE_BOLD_NUMBERED = re.compile(r"^\*\*(\d+\..*?)\*\*\s*$")
RE_HIGHLIGHT = re.compile(r"==(.+?)==")
RE_URL = re.compile(r"https?://[^\s<>)\]]+")
RE_TAG = re.compile(r"(?:^|\s)#([A-Za-zА-Яа-яЁё0-9_/-]+)")

# Dates
RE_ISO_DATE = re.compile(
    r"(?:@|📅\s*)(\d{4})-(\d{2})-(\d{2})(?:\s+(\d{1,2}:\d{2}))?"
)
RE_DMY_DATE = re.compile(
    r"(?:@|📅\s*)(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4}))?(?:\s+(\d{1,2}:\d{2}))?"
)
RE_WORD_DATE = re.compile(
    r"@(сегодня|завтра|послезавтра|today|tomorrow|dayafter|пн|вт|ср|чт|пт|сб|вс|mon|tue|wed|thu|fri|sat|sun)(?:\s+(\d{1,2}:\d{2}))?(?=$|\s|[,.;)!?])",
    re.IGNORECASE,
)
RE_TIME_EMOJI = re.compile(r"⏰\s*(\d{1,2}:\d{2})")

# Priorities
PRIORITY_TOKENS: list[tuple[re.Pattern[str], Priority]] = [
    (re.compile(r"(?:🔴|🔺)"), Priority.CRITICAL),
    (re.compile(r"(?:^|\s)!1(?=$|\s)"), Priority.CRITICAL),
    (re.compile(r"(?:🟠|⏫)"), Priority.HIGH),
    (re.compile(r"(?:^|\s)!2(?=$|\s)"), Priority.HIGH),
    (re.compile(r"(?:🟡|🔼)"), Priority.MEDIUM),
    (re.compile(r"(?:^|\s)!3(?=$|\s)"), Priority.MEDIUM),
    (re.compile(r"(?:⚪|🟢|🔵|🔽)"), Priority.LOW),
    (re.compile(r"(?:^|\s)!4(?=$|\s)"), Priority.LOW),
]

WEEKDAY_MAP = {
    "пн": 0,
    "вт": 1,
    "ср": 2,
    "чт": 3,
    "пт": 4,
    "сб": 5,
    "вс": 6,
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}

TODAY_KEYWORDS = (
    "сегодня",
    "срочно",
    "фокус",
    "сейчас",
    "горит",
    "today",
    "urgent",
    "focus",
    "now",
    "must",
)
UPCOMING_KEYWORDS = (
    "в работе",
    "на неделе",
    "неделя",
    "скоро",
    "ближайш",
    "в процессе",
    "upcoming",
    "this week",
    "in progress",
    "next",
)
SOMEDAY_KEYWORDS = (
    "как-нибудь",
    "как нибудь",
    "долгий ящик",
    "бэклог",
    "когда-нибудь",
    "потом",
    "идеи",
    "someday",
    "backlog",
    "later",
    "wishlist",
)

# Leading decorative emojis/numbers to strip when extracting clean category names
RE_STRIP_HEADING_PREFIX = re.compile(
    r"^(?:[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]+\s*|\d+[.)]\s*)+"
)


def _indent_width(ws: str) -> int:
    return len(ws.replace("\t", "    "))


def _parse_frontmatter(lines: list[str]) -> tuple[dict[str, str], int]:
    """Parse simple YAML frontmatter if present at start of file."""
    if not lines or lines[0].strip() != "---":
        return {}, 0
    meta: dict[str, str] = {}
    for idx in range(1, min(len(lines), 40)):
        line = lines[idx].strip()
        if line == "---":
            return meta, idx + 1
        if ":" in line and not line.startswith("#"):
            key, val = line.split(":", 1)
            key = key.strip().lower()
            val = val.strip().strip('"').strip("'")
            if key:
                meta[key] = val
    return {}, 0


def classify_heading_horizon(heading_text: str) -> Optional[Horizon]:
    low = heading_text.lower()
    if any(k in low for k in TODAY_KEYWORDS):
        return Horizon.TODAY
    if any(k in low for k in UPCOMING_KEYWORDS):
        return Horizon.UPCOMING
    if any(k in low for k in SOMEDAY_KEYWORDS):
        return Horizon.SOMEDAY
    return None


def _clean_category_name(heading_text: str) -> str:
    text = heading_text.strip().rstrip(":").strip()
    text = RE_STRIP_HEADING_PREFIX.sub("", text).strip()
    return text


def _is_pure_horizon_heading(heading_text: str) -> bool:
    """Return True if heading ONLY names a time horizon (like '🔥 Сегодня (Срочно)')."""
    cleaned = _clean_category_name(heading_text).lower()
    # Remove parenthetical clarifications like "(срочно)" or "(долгий ящик)"
    cleaned_no_paren = re.sub(r"\([^)]*\)", "", cleaned).strip()
    cleaned_no_sep = re.split(r"[·/|—–-]", cleaned_no_paren)
    all_horizon_words = (
        TODAY_KEYWORDS + UPCOMING_KEYWORDS + SOMEDAY_KEYWORDS + ("задачи", "дела", "агенда", "agenda", "tasks")
    )
    for part in cleaned_no_sep:
        p = part.strip()
        if not p:
            continue
        if not any(kw in p for kw in all_horizon_words):
            return False
    return True


def _resolve_dmy(day: int, month: int, year_str: Optional[str], today: date) -> Optional[date]:
    try:
        if year_str:
            yr = int(year_str)
            if yr < 100:
                yr += 2000
            return date(yr, month, day)
        candidate = date(today.year, month, day)
        # If date is > 60 days in the past (e.g., Dec 29 seeing @05.01), roll to next year
        if (today - candidate).days > 60:
            candidate = date(today.year + 1, month, day)
        return candidate
    except ValueError:
        return None


def extract_inline_metadata(
    raw_text: str, today: date
) -> tuple[str, Optional[Priority], Optional[date], Optional[str], list[str], list[str]]:
    """Extract priority, due_date, due_time, tags, links, and return cleaned title."""
    text = raw_text.strip()
    had_highlight = False
    if "==" in text:
        text = RE_HIGHLIGHT.sub(r"\1", text)
        had_highlight = True

    # Extract URLs before tag parsing so #fragment doesn't become a tag
    links = RE_URL.findall(text)

    # Extract Priority
    priority: Optional[Priority] = None
    for pat, prio in PRIORITY_TOKENS:
        if pat.search(text):
            priority = prio
            text = pat.sub(" ", text)
            break
    if priority is None and had_highlight:
        priority = Priority.HIGH

    # Extract Dates & Time
    due_date: Optional[date] = None
    due_time: Optional[str] = None

    m_iso = RE_ISO_DATE.search(text)
    if m_iso:
        try:
            due_date = date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
            if m_iso.group(4):
                due_time = m_iso.group(4)
            text = text[: m_iso.start()] + " " + text[m_iso.end() :]
        except ValueError:
            pass

    if due_date is None:
        m_dmy = RE_DMY_DATE.search(text)
        if m_dmy:
            parsed = _resolve_dmy(
                int(m_dmy.group(1)), int(m_dmy.group(2)), m_dmy.group(3), today
            )
            if parsed:
                due_date = parsed
                if m_dmy.group(4):
                    due_time = m_dmy.group(4)
                text = text[: m_dmy.start()] + " " + text[m_dmy.end() :]

    if due_date is None:
        m_word = RE_WORD_DATE.search(text)
        if m_word:
            word = m_word.group(1).lower()
            if word in ("сегодня", "today"):
                due_date = today
            elif word in ("завтра", "tomorrow"):
                due_date = today + timedelta(days=1)
            elif word in ("послезавтра", "dayafter"):
                due_date = today + timedelta(days=2)
            elif word in WEEKDAY_MAP:
                target_wd = WEEKDAY_MAP[word]
                delta = (target_wd - today.weekday()) % 7
                if delta == 0:
                    delta = 7
                due_date = today + timedelta(days=delta)
            if m_word.group(2):
                due_time = m_word.group(2)
            text = text[: m_word.start()] + " " + text[m_word.end() :]

    if due_time is None:
        m_time = RE_TIME_EMOJI.search(text)
        if m_time:
            due_time = m_time.group(1)
            text = text[: m_time.start()] + " " + text[m_time.end() :]

    # Extract inline #tags (mask URLs first)
    text_no_urls = RE_URL.sub("", text)
    tags = [m.group(1) for m in RE_TAG.finditer(text_no_urls)]
    if tags:
        # Remove matched #tags from visible title for cleaner cards
        def _strip_tag(match: re.Match[str]) -> str:
            return " "

        # Only strip tags outside URLs
        parts = RE_URL.split(text)
        urls_found = RE_URL.findall(text)
        rebuilt: list[str] = []
        for idx, part in enumerate(parts):
            rebuilt.append(RE_TAG.sub(_strip_tag, part))
            if idx < len(urls_found):
                rebuilt.append(urls_found[idx])
        text = "".join(rebuilt)

    # Collapse whitespace
    clean_title = re.sub(r"\s+", " ", text).strip()
    return clean_title, priority, due_date, due_time, tags, links


def _default_horizon_from_source(source: SourceConfig, file_path: Path, frontmatter: dict[str, str]) -> Optional[Horizon]:
    fm_h = frontmatter.get("default_horizon", "").lower()
    src_h = source.default_horizon.lower()
    chosen = fm_h if fm_h in ("today", "upcoming", "someday") else src_h
    if chosen == "today":
        return Horizon.TODAY
    if chosen == "upcoming":
        return Horizon.UPCOMING
    if chosen == "someday":
        return Horizon.SOMEDAY
    # Auto-detect from filename
    stem_h = classify_heading_horizon(file_path.stem)
    return stem_h


def _resolve_task_horizon(
    task: TaskItem,
    fallback_horizon: Optional[Horizon],
    today: date,
) -> Horizon:
    if task.due_date is not None:
        delta = (task.due_date - today).days
        if delta < 0:
            return Horizon.OVERDUE
        if delta == 0:
            return Horizon.TODAY
        if delta <= 7:
            return Horizon.UPCOMING
        return Horizon.SCHEDULED

    if task.status == TaskStatus.IN_PROGRESS:
        return Horizon.TODAY

    if task.section_horizon is not None:
        return task.section_horizon

    if fallback_horizon is not None:
        return fallback_horizon

    if task.explicit_priority and task.priority in (Priority.CRITICAL, Priority.HIGH):
        return Horizon.TODAY

    return Horizon.SOMEDAY


def _propagate_subtask_urgency(task: TaskItem, today: date) -> None:
    """Bubble urgent subtask horizons up to their parent project card."""
    if not task.subtasks:
        return
    most_urgent = task.horizon
    for sub in task.subtasks:
        _propagate_subtask_urgency(sub, today)
        if sub.status.is_active:
            if sub.horizon < most_urgent:
                most_urgent = sub.horizon
            if sub.status == TaskStatus.IN_PROGRESS and most_urgent > Horizon.TODAY:
                most_urgent = Horizon.TODAY
    task.horizon = most_urgent


def _make_uid(file_path: str, line_index: int, title: str) -> str:
    raw = f"{file_path}:{line_index}:{title}".encode("utf-8", errors="ignore")
    return hashlib.sha1(raw).hexdigest()[:12]


def parse_markdown_file(
    file_path: str | Path,
    source: SourceConfig,
    today: Optional[date] = None,
) -> list[TaskItem]:
    """Parse a Markdown file into top-level TaskItem objects (with nested subtasks)."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return []

    ref_today = today or date.today()
    try:
        content = path.read_text(encoding="utf-8-sig")
    except Exception:
        try:
            content = path.read_text(encoding="cp1251", errors="replace")
        except Exception:
            return []

    lines = content.splitlines()
    frontmatter, start_idx = _parse_frontmatter(lines)

    # Resolve source display properties (frontmatter can supply defaults; explicit UI config wins if customized)
    source_name = source.name.strip() or frontmatter.get("source") or frontmatter.get("name") or path.stem
    source_color = source.color or frontmatter.get("color") or "#B8C4D4"
    source_icon = source.icon.strip()
    fallback_horizon = _default_horizon_from_source(source, path, frontmatter)

    # Heading stack: list of (level, raw_heading, horizon_or_none, category_or_none)
    heading_stack: list[tuple[int, str, Optional[Horizon], Optional[str]]] = []

    def current_context() -> tuple[Optional[Horizon], str, str]:
        active_h: Optional[Horizon] = None
        active_cat: str = ""
        active_section: str = ""
        for _lvl, raw_h, h_val, cat_val in heading_stack:
            active_section = raw_h
            if h_val is not None:
                active_h = h_val
            if cat_val:
                active_cat = cat_val
        return active_h, active_cat, active_section

    top_tasks: list[TaskItem] = []
    # Stack of (indent_width, TaskItem)
    task_stack: list[tuple[int, TaskItem]] = []
    in_code_fence = False

    # Check if file has any checkbox lines at all (for legacy_mode awareness)
    has_checkboxes = any(RE_CHECKBOX.match(ln) for ln in lines[start_idx:])
    allow_plain = source.parse_plain_lines and not has_checkboxes

    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        stripped = line.strip()

        if stripped.startswith("```"):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence:
            continue

        if not stripped:
            # Blank line closes plain-text continuation, keeps task_stack only if next line is indented subtask
            continue

        # 1. Heading
        m_head = RE_HEADING.match(stripped)
        if m_head:
            level = len(m_head.group(1))
            raw_h = m_head.group(2).strip()
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            h_val = classify_heading_horizon(raw_h)
            cat_val = None if _is_pure_horizon_heading(raw_h) else _clean_category_name(raw_h)
            heading_stack.append((level, raw_h, h_val, cat_val))
            task_stack.clear()
            continue

        # 2. Checkbox task
        m_chk = RE_CHECKBOX.match(line)
        if m_chk:
            indent = _indent_width(m_chk.group(1))
            mark = m_chk.group(2).lower()
            raw_text = m_chk.group(3)
            status = {
                " ": TaskStatus.TODO,
                "/": TaskStatus.IN_PROGRESS,
                "x": TaskStatus.DONE,
                "-": TaskStatus.CANCELLED,
            }.get(mark, TaskStatus.TODO)

            sec_h, category, sec_title = current_context()
            clean_title, prio, due_d, due_t, tags, links = extract_inline_metadata(
                raw_text, ref_today
            )

            # Determine effective priority
            eff_horizon_hint = sec_h or fallback_horizon
            if prio is not None:
                final_prio = prio
                explicit_prio = True
            else:
                explicit_prio = False
                if eff_horizon_hint == Horizon.SOMEDAY:
                    final_prio = Priority.LOW
                else:
                    final_prio = Priority.MEDIUM

            task = TaskItem(
                uid=_make_uid(str(path), idx, clean_title),
                title=clean_title or raw_text.strip(),
                raw_line=line,
                file_path=str(path),
                line_index=idx,
                indent=indent,
                status=status,
                priority=final_prio,
                explicit_priority=explicit_prio,
                section_horizon=sec_h,
                due_date=due_d,
                due_time=due_t,
                source_id=source.id,
                source_name=source_name,
                source_color=source_color,
                source_icon=source_icon,
                category=category,
                section_title=sec_title,
                tags=tags,
                links=links,
            )
            task.horizon = _resolve_task_horizon(task, fallback_horizon, ref_today)

            while task_stack and task_stack[-1][0] >= indent:
                task_stack.pop()

            if task_stack:
                parent = task_stack[-1][1]
                task.parent_line_index = parent.line_index
                parent.subtasks.append(task)
            else:
                top_tasks.append(task)

            task_stack.append((indent, task))
            continue

        # 3. Blockquote note or indented context line under current task
        if task_stack:
            line_indent = _indent_width(line[: len(line) - len(line.lstrip())])
            cur_indent, cur_task = task_stack[-1]
            if stripped.startswith(">") and line_indent >= cur_indent:
                note_text = stripped.lstrip(">").strip()
                if note_text:
                    cur_task.notes.append(note_text)
                    cur_task.links.extend(
                        u for u in RE_URL.findall(note_text) if u not in cur_task.links
                    )
                continue
            if line_indent > cur_indent and not allow_plain:
                note_text = stripped.lstrip("-*+ ").strip()
                if note_text:
                    cur_task.notes.append(note_text)
                    cur_task.links.extend(
                        u for u in RE_URL.findall(note_text) if u not in cur_task.links
                    )
                continue

        # 4. Optional legacy plain-line support (only if enabled & file has no checkboxes)
        if allow_plain:
            sec_h, category, sec_title = current_context()
            m_b = RE_PLAIN_BULLET.match(line)
            if m_b:
                indent = _indent_width(m_b.group(1))
                raw_text = m_b.group(2)
            else:
                indent = _indent_width(line[: len(line) - len(line.lstrip())])
                raw_text = stripped
                m_bold = RE_BOLD_NUMBERED.match(raw_text)
                if m_bold:
                    raw_text = m_bold.group(1)

            clean_title, prio, due_d, due_t, tags, links = extract_inline_metadata(
                raw_text, ref_today
            )
            if not clean_title:
                continue
            eff_horizon_hint = sec_h or fallback_horizon
            final_prio = prio or (
                Priority.LOW if eff_horizon_hint == Horizon.SOMEDAY else Priority.MEDIUM
            )
            task = TaskItem(
                uid=_make_uid(str(path), idx, clean_title),
                title=clean_title,
                raw_line=line,
                file_path=str(path),
                line_index=idx,
                indent=indent,
                status=TaskStatus.TODO,
                priority=final_prio,
                explicit_priority=prio is not None,
                section_horizon=sec_h,
                due_date=due_d,
                due_time=due_t,
                source_id=source.id,
                source_name=source_name,
                source_color=source_color,
                source_icon=source_icon,
                category=category,
                section_title=sec_title,
                tags=tags,
                links=links,
            )
            task.horizon = _resolve_task_horizon(task, fallback_horizon, ref_today)
            while task_stack and task_stack[-1][0] >= indent:
                task_stack.pop()
            if task_stack:
                parent = task_stack[-1][1]
                task.parent_line_index = parent.line_index
                parent.subtasks.append(task)
            else:
                top_tasks.append(task)
            task_stack.append((indent, task))

    # Propagate subtask urgency to parent cards
    for t in top_tasks:
        _propagate_subtask_urgency(t, ref_today)

    return top_tasks


def get_file_sections(file_path: str | Path) -> list[str]:
    """Return list of Markdown headings inside a file (for Quick-Add section selector)."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return []
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except Exception:
        return []
    _, start_idx = _parse_frontmatter(lines)
    sections: list[str] = []
    in_fence = False
    for line in lines[start_idx:]:
        s = line.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = RE_HEADING.match(s)
        if m:
            sections.append(m.group(2).strip())
    return sections
