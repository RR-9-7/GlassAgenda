"""Queue sorting, filtering, daily routine scheduling, and multi-source aggregation."""

from __future__ import annotations

import fnmatch
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from .models import Horizon, SourceConfig, TaskItem, TaskStatus
from .parser import parse_markdown_file
from .routines import format_routine_window, is_routine_active_now


def resolve_source_files(source: SourceConfig) -> list[Path]:
    """Expand a SourceConfig into concrete Markdown file paths."""
    p = Path(source.path)
    if not p.exists():
        return []
    if not source.is_folder:
        return [p] if p.is_file() else []

    patterns = [pat.strip() for pat in source.folder_pattern.split(";") if pat.strip()]
    if not patterns:
        patterns = ["*.md"]

    matched: list[Path] = []
    skip_dirs = {"node_modules", ".git", ".obsidian", ".trash", ".venv", "venv", "dist", "build"}
    for candidate in p.rglob("*.md"):
        if any(part in skip_dirs for part in candidate.parts):
            continue
        if any(fnmatch.fnmatch(candidate.name.lower(), pat.lower()) for pat in patterns):
            matched.append(candidate)
    matched.sort(key=lambda x: str(x).lower())
    return matched


def load_all_tasks(
    sources: list[SourceConfig],
    today: Optional[date] = None,
    now: Optional[datetime] = None,
) -> list[TaskItem]:
    """Parse all enabled sources and apply daily routine scheduling metadata."""
    ref_now = now or datetime.now()
    ref_today = today or ref_now.date()
    all_tasks: list[TaskItem] = []
    seen_paths: set[str] = set()

    for src in sources:
        if not src.enabled:
            continue

        routine_active = is_routine_active_now(src, ref_now) if src.is_routine else False
        if src.is_routine and src.routine_hide_outside and not routine_active:
            continue
        routine_win = (
            format_routine_window(src.routine_start_time, src.routine_end_time)
            if src.is_routine
            else ""
        )

        files = resolve_source_files(src)
        for fp in files:
            norm = str(fp.resolve()).lower()
            if norm in seen_paths:
                continue
            seen_paths.add(norm)
            effective_src = src
            if src.is_folder and fp.parent.resolve() != Path(src.path).resolve():
                effective_src = SourceConfig(
                    id=src.id,
                    path=str(fp),
                    name=f"{src.name} / {fp.parent.name}" if src.name else fp.parent.name,
                    color=src.color,
                    icon=src.icon,
                    enabled=True,
                    is_folder=False,
                    default_horizon=src.default_horizon,
                    parse_plain_lines=src.parse_plain_lines,
                    is_routine=src.is_routine,
                    routine_start_time=src.routine_start_time,
                    routine_end_time=src.routine_end_time,
                    routine_hide_outside=src.routine_hide_outside,
                )
            tasks = parse_markdown_file(fp, effective_src, today=ref_today)
            if src.is_routine:
                for t in tasks:
                    t.is_routine = True
                    t.routine_active_now = routine_active
                    t.routine_window = routine_win
                    # When routine is inside its scheduled time window, bring it into Focus!
                    if routine_active and not t.status.is_completed:
                        t.horizon = Horizon.TODAY
            all_tasks.extend(tasks)

    return all_tasks


def sort_key(task: TaskItem, today: date) -> tuple:
    """Deterministic priority queue sort key.

    Order:
    1. Active before completed
    2. Active Daily Routine currently in its scheduled window -> VERY TOP!
    3. Horizon (OVERDUE -> TODAY -> UPCOMING -> SCHEDULED -> SOMEDAY)
    4. Within TODAY: IN_PROGRESS (`[/]`) gets a slight boost, then Priority (P1..P4)
    5. Earlier due_date / due_time / line order
    """
    completed_rank = 1 if task.status.is_completed else 0
    routine_top_rank = (
        0 if (task.is_routine and task.routine_active_now and not task.status.is_completed) else 1
    )
    in_progress_rank = 0 if task.status == TaskStatus.IN_PROGRESS else 1
    due_ord = task.due_date.toordinal() if task.due_date else 999_999_999
    time_str = task.due_time or "99:99"

    if routine_top_rank == 0:
        # Preserve the exact sequential order of routine steps from the file!
        return (
            completed_rank,
            routine_top_rank,
            0,
            task.source_name.lower(),
            task.line_index,
            int(task.priority),
            time_str,
        )

    if task.horizon == Horizon.OVERDUE:
        return (
            completed_rank,
            routine_top_rank,
            int(task.horizon),
            int(task.priority),
            due_ord,
            time_str,
            task.line_index,
        )

    if task.horizon == Horizon.TODAY:
        return (
            completed_rank,
            routine_top_rank,
            int(task.horizon),
            in_progress_rank,
            int(task.priority),
            time_str,
            task.line_index,
        )

    if task.horizon in (Horizon.UPCOMING, Horizon.SCHEDULED):
        return (
            completed_rank,
            routine_top_rank,
            int(task.horizon),
            due_ord,
            int(task.priority),
            time_str,
            task.line_index,
        )

    return (
        completed_rank,
        routine_top_rank,
        int(task.horizon),
        int(task.priority),
        due_ord,
        time_str,
        task.line_index,
    )


def filter_and_sort_tasks(
    tasks: list[TaskItem],
    tab: str = "focus",
    source_filter: str = "all",
    search_query: str = "",
    show_completed: bool = False,
    today: Optional[date] = None,
) -> list[TaskItem]:
    """Filter tasks by tab, source, search text, completion, and sort in queue order."""
    ref_today = today or date.today()
    q = search_query.strip().lower()
    result: list[TaskItem] = []

    for t in tasks:
        if not show_completed and t.status.is_completed:
            continue

        if source_filter != "all" and t.source_id != source_filter:
            continue

        if tab == "focus":
            is_active_routine = t.is_routine and t.routine_active_now
            if (
                not is_active_routine
                and t.horizon not in (Horizon.OVERDUE, Horizon.TODAY)
                and t.status != TaskStatus.IN_PROGRESS
            ):
                continue
        elif tab == "upcoming":
            if t.horizon not in (Horizon.UPCOMING, Horizon.SCHEDULED):
                continue
        elif tab == "someday":
            if t.horizon != Horizon.SOMEDAY:
                continue

        if q:
            haystack = " ".join(
                [
                    t.title,
                    t.source_name,
                    t.category,
                    " ".join(t.tags),
                    " ".join(t.notes),
                    " ".join(st.title for st in t.subtasks),
                ]
            ).lower()
            if q not in haystack:
                continue

        result.append(t)

    result.sort(key=lambda item: sort_key(item, ref_today))
    return result


def compute_counts(
    tasks: list[TaskItem],
    source_filter: str = "all",
    show_completed: bool = False,
) -> dict[str, int]:
    """Compute badge counts for tabs and overdue highlight."""
    counts = {"focus": 0, "upcoming": 0, "someday": 0, "all": 0, "overdue": 0}
    for t in tasks:
        if not show_completed and t.status.is_completed:
            continue
        if source_filter != "all" and t.source_id != source_filter:
            continue
        counts["all"] += 1
        if t.horizon == Horizon.OVERDUE:
            counts["overdue"] += 1
            counts["focus"] += 1
        elif (
            t.horizon == Horizon.TODAY
            or t.status == TaskStatus.IN_PROGRESS
            or (t.is_routine and t.routine_active_now)
        ):
            counts["focus"] += 1
        elif t.horizon in (Horizon.UPCOMING, Horizon.SCHEDULED):
            counts["upcoming"] += 1
        else:
            counts["someday"] += 1
    return counts


def compute_routine_progress(tasks: list[TaskItem]) -> dict[str, tuple[int, int]]:
    """Return {source_id: (done_count, total_count)} across all tasks of each routine source."""
    totals: dict[str, list[int]] = {}
    for t in tasks:
        if not t.is_routine:
            continue
        pair = totals.setdefault(t.source_id, [0, 0])
        pair[1] += 1
        if t.status.is_completed:
            pair[0] += 1
    return {sid: (v[0], v[1]) for sid, v in totals.items()}
