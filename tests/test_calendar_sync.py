"""Unit tests for universal calendar sync engine (ICS, RRULE, tasks bridge, cache, config)."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from glass_agenda.calendar_sync import (
    event_dots_by_day,
    events_for_day,
    fetch_feed_events,
    load_calendar_cache,
    parse_ics_events,
    save_calendar_cache,
    tasks_to_calendar_events,
    test_calendar_feed as probe_calendar_feed,
)
from glass_agenda.models import (
    AppConfig,
    CalendarFeedConfig,
    TaskItem,
    TaskStatus,
    ThemeConfig,
)


SAMPLE_ICS = """BEGIN:VCALENDAR\r
VERSION:2.0\r
PRODID:-//GlassAgenda Test//EN\r
BEGIN:VEVENT\r
UID:ev-standup@test\r
DTSTART:20261229T100000\r
DTEND:20261229T104500\r
SUMMARY:Design Sync\\, Q1\r
LOCATION:Studio A\r
DESCRIPTION:Join here: https://meet.google.com/abc-defg-hij\r
  and check deck\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:ev-allday@test\r
DTSTART;VALUE=DATE:20261229\r
DTEND;VALUE=DATE:20261231\r
SUMMARY:Winter Retreat\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:ev-cancelled@test\r
DTSTART:20261229T130000\r
DTEND:20261229T140000\r
STATUS:CANCELLED\r
SUMMARY:Cancelled Meeting\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:ev-weekly@test\r
DTSTART:20261228T090000\r
DURATION:PT30M\r
RRULE:FREQ=WEEKLY;BYDAY=MO,TU,TH;COUNT=4\r
EXDATE:20261231T090000\r
SUMMARY:Morning Standup\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:ev-weekly@test\r
RECURRENCE-ID:20261229T090000\r
DTSTART:20261229T093000\r
DTEND:20261229T100000\r
SUMMARY:Morning Standup (Moved)\r
END:VEVENT\r
END:VCALENDAR\r
"""


def test_parse_ics_folding_meeting_url_multiday_and_rrule():
    feed = CalendarFeedConfig(id="g1", name="Google", provider="google", color="#7C9EE8")
    evs = parse_ics_events(
        SAMPLE_ICS, feed, window_start=date(2026, 12, 25), window_end=date(2027, 1, 15)
    )

    # Cancelled event must be skipped
    assert all("Cancelled" not in e.title for e in evs)

    # Dec 29 should have 3 events: Winter Retreat (all-day), Morning Standup (Moved 09:30), Design Sync, Q1 (10:00)
    dec29 = events_for_day(evs, date(2026, 12, 29))
    assert len(dec29) == 3
    assert dec29[0].all_day is True
    assert dec29[0].title == "Winter Retreat"
    assert dec29[1].title == "Morning Standup (Moved)"
    assert dec29[1].start.strftime("%H:%M") == "09:30"
    assert dec29[2].title == "Design Sync, Q1"
    assert dec29[2].url == "https://meet.google.com/abc-defg-hij"

    # Dec 30 has the 2nd day of multi-day Winter Retreat
    dec30 = events_for_day(evs, date(2026, 12, 30))
    assert [e.title for e in dec30] == ["Winter Retreat"]

    # Dec 31 had EXDATE on the weekly standup AND all-day DTEND is exclusive -> 0 events
    dec31 = events_for_day(evs, date(2026, 12, 31))
    assert dec31 == []

    # Exact dot count mapping per day
    dots = event_dots_by_day(evs, 2026, 12)
    assert len(dots[date(2026, 12, 29)]) == 3
    assert len(dots[date(2026, 12, 30)]) == 1
    assert date(2026, 12, 31) not in dots
    assert len(dots[date(2026, 12, 28)]) == 1  # Monday standup


def test_local_ics_file_and_cache_roundtrip(tmp_path: Path):
    ics_file = tmp_path / "work.ics"
    ics_file.write_text(SAMPLE_ICS, encoding="utf-8")

    feed = CalendarFeedConfig(
        id="loc1", name="Work Local", provider="local_ics", url=str(ics_file), color="#78B9A6"
    )
    ok, count, err = probe_calendar_feed(feed)
    assert ok is True
    assert err == ""
    assert count >= 4

    evs = fetch_feed_events(feed, window_start=date(2026, 12, 25), window_end=date(2027, 1, 10))
    cache_path = tmp_path / "cache.json"
    save_calendar_cache(evs, {"loc1": {"ok": True, "count": len(evs)}}, cache_path=cache_path)
    loaded_evs, loaded_status = load_calendar_cache(cache_path=cache_path)
    assert len(loaded_evs) == len(evs)
    assert loaded_status["loc1"]["ok"] is True


def test_tasks_to_calendar_events_and_config_persistence():
    tasks = [
        TaskItem(
            uid="t1",
            title="Call designer",
            raw_line="- [ ] Call designer @2026-12-29 16:00",
            file_path="a.md",
            line_index=1,
            indent=0,
            status=TaskStatus.TODO,
            due_date=date(2026, 12, 29),
            due_time="16:00",
            source_id="s1",
            source_name="Product",
            source_color="#A6B9D8",
        ),
        TaskItem(
            uid="t2",
            title="Done task",
            raw_line="- [x] Done task @2026-12-29",
            file_path="a.md",
            line_index=2,
            indent=0,
            status=TaskStatus.DONE,
            due_date=date(2026, 12, 29),
        ),
    ]
    evs = tasks_to_calendar_events(tasks)
    assert len(evs) == 1
    assert evs[0].is_task is True
    assert evs[0].all_day is False
    assert evs[0].start == datetime(2026, 12, 29, 16, 0)

    cfg = AppConfig(
        calendars=[
            CalendarFeedConfig(
                id="c1",
                name="Google",
                provider="google",
                url="https://calendar.google.com/calendar/ical/demo/basic.ics",
                color="#7C9EE8",
            )
        ],
        theme=ThemeConfig(
            bg_image_path="C:/art/bg.png",
            bg_image_opacity=65,
            bg_image_blur=6,
        ),
    )
    restored = AppConfig.from_dict(cfg.to_dict())
    assert len(restored.calendars) == 1
    assert restored.calendars[0].provider == "google"
    assert restored.theme.bg_image_path == "C:/art/bg.png"
    assert restored.theme.bg_image_opacity == 65
    assert restored.theme.bg_image_blur == 6
