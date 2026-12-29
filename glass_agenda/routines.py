"""Daily Routine scheduling, overnight window matching, and automatic daily reset."""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import Optional

from .models import SourceConfig
from .writer import reset_routine_file

RE_HHMM = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*$")


def parse_hhmm(value: str) -> Optional[time]:
    m = RE_HHMM.match(value or "")
    if not m:
        return None
    h, mn = int(m.group(1)), int(m.group(2))
    if 0 <= h <= 23 and 0 <= mn <= 59:
        return time(h, mn)
    return None


def format_routine_window(start_str: str, end_str: str) -> str:
    st = parse_hhmm(start_str)
    en = parse_hhmm(end_str)
    if st and en:
        return f"{st.strftime('%H:%M')}–{en.strftime('%H:%M')}"
    if st:
        return f"{st.strftime('%H:%M')}+"
    return ""


def is_routine_active_now(source: SourceConfig, now: Optional[datetime] = None) -> bool:
    """Return True if a routine source is currently inside its scheduled top-pinning window.

    Supports overnight wrap-around windows (e.g., 22:00 -> 02:00).
    If no start time is set, the routine is active all day.
    """
    if not source.is_routine:
        return False
    ref = now or datetime.now()
    cur_t = ref.time().replace(second=0, microsecond=0)
    st = parse_hhmm(source.routine_start_time)
    en = parse_hhmm(source.routine_end_time)

    if st is None and en is None:
        return True
    if st is not None and en is None:
        return cur_t >= st
    if st is None and en is not None:
        return cur_t <= en
    assert st is not None and en is not None
    if st <= en:
        return st <= cur_t <= en
    # Overnight window (e.g., 22:00 -> 02:00)
    return cur_t >= st or cur_t <= en


def routine_logical_day(source: SourceConfig, now: Optional[datetime] = None) -> date:
    """Compute the logical routine date so overnight routines (22:00-02:00) don't wipe at 00:00."""
    ref = now or datetime.now()
    st = parse_hhmm(source.routine_start_time)
    en = parse_hhmm(source.routine_end_time)
    if st is not None and en is not None and st > en:
        cur_t = ref.time().replace(second=0, microsecond=0)
        if cur_t <= en:
            return ref.date() - timedelta(days=1)
    return ref.date()


def check_and_reset_routines(
    sources: list[SourceConfig], now: Optional[datetime] = None
) -> list[str]:
    """Reset routine files whose logical day has advanced. Returns list of reset source IDs."""
    ref = now or datetime.now()
    reset_ids: list[str] = []
    for src in sources:
        if not src.enabled or not src.is_routine or src.is_folder:
            continue
        logical = routine_logical_day(src, ref).isoformat()
        if not src.routine_last_reset:
            # First activation: initialize baseline without wiping existing checkmarks
            src.routine_last_reset = logical
            continue
        if src.routine_last_reset != logical:
            reset_routine_file(src.path)
            src.routine_last_reset = logical
            reset_ids.append(src.id)
    return reset_ids
