"""Universal calendar sync engine: ICS (Google, iCloud, Outlook, Yandex, Notion),
CalDAV (Apple iCloud, Yandex, Nextcloud, Fastmail, Proton), native macOS Calendar,
local .ics files, and GlassAgenda Markdown dated-task bridge.
"""

from __future__ import annotations

import base64
import calendar as pycal
import json
import logging
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from .config import APP_DATA_DIR
from .models import CalendarEvent, CalendarFeedConfig, TaskItem

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]

log = logging.getLogger("GlassAgenda.Calendar")

CACHE_FILE = APP_DATA_DIR / "calendar_cache.json"

# Common Microsoft / Windows TZID -> IANA timezone names (Outlook / Exchange ICS)
WINDOWS_TZ_TO_IANA: dict[str, str] = {
    "UTC": "UTC",
    "GMT Standard Time": "Europe/London",
    "Greenwich Standard Time": "Etc/GMT",
    "W. Europe Standard Time": "Europe/Berlin",
    "Central Europe Standard Time": "Europe/Budapest",
    "Romance Standard Time": "Europe/Paris",
    "Central European Standard Time": "Europe/Warsaw",
    "GTB Standard Time": "Europe/Bucharest",
    "FLE Standard Time": "Europe/Kiev",
    "Russian Standard Time": "Europe/Moscow",
    "Belarus Standard Time": "Europe/Minsk",
    "Turkey Standard Time": "Europe/Istanbul",
    "Arabian Standard Time": "Asia/Dubai",
    "Ekaterinburg Standard Time": "Asia/Yekaterinburg",
    "Central Asia Standard Time": "Asia/Almaty",
    "N. Central Asia Standard Time": "Asia/Novosibirsk",
    "North Asia Standard Time": "Asia/Krasnoyarsk",
    "North Asia East Standard Time": "Asia/Irkutsk",
    "Vladivostok Standard Time": "Asia/Vladivostok",
    "India Standard Time": "Asia/Kolkata",
    "China Standard Time": "Asia/Shanghai",
    "Tokyo Standard Time": "Asia/Tokyo",
    "Korea Standard Time": "Asia/Seoul",
    "AUS Eastern Standard Time": "Australia/Sydney",
    "Eastern Standard Time": "America/New_York",
    "Central Standard Time": "America/Chicago",
    "Mountain Standard Time": "America/Denver",
    "Pacific Standard Time": "America/Los_Angeles",
    "Alaskan Standard Time": "America/Anchorage",
    "Hawaiian Standard Time": "Pacific/Honolulu",
}

# Fixed UTC offset fallbacks when OS lacks IANA tzdata (e.g., minimal Windows Python)
TZ_FALLBACK_OFFSETS: dict[str, int] = {
    "UTC": 0,
    "Etc/UTC": 0,
    "Etc/GMT": 0,
    "Europe/London": 0,
    "Europe/Berlin": 1,
    "Europe/Paris": 1,
    "Europe/Warsaw": 1,
    "Europe/Budapest": 1,
    "Europe/Bucharest": 2,
    "Europe/Kiev": 2,
    "Europe/Kyiv": 2,
    "Europe/Moscow": 3,
    "Europe/Minsk": 3,
    "Europe/Istanbul": 3,
    "Asia/Dubai": 4,
    "Asia/Yekaterinburg": 5,
    "Asia/Almaty": 5,
    "Asia/Novosibirsk": 7,
    "Asia/Krasnoyarsk": 7,
    "Asia/Irkutsk": 8,
    "Asia/Shanghai": 8,
    "Asia/Tokyo": 9,
    "Asia/Seoul": 9,
    "Asia/Vladivostok": 10,
    "America/New_York": -5,
    "America/Chicago": -6,
    "America/Denver": -7,
    "America/Los_Angeles": -8,
}

WEEKDAY_MAP = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
RE_URL = re.compile(r"https?://[^\s<>\"'\\)]+", re.IGNORECASE)
RE_DURATION = re.compile(
    r"^(?P<sign>[+-])?P(?:(?P<weeks>\d+)W)?(?:(?P<days>\d+)D)?"
    r"(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)
RE_BYDAY_TOKEN = re.compile(r"^(?P<ord>[+-]?\d+)?(?P<day>MO|TU|WE|TH|FR|SA|SU)$")


def _local_tz():
    return datetime.now().astimezone().tzinfo or timezone.utc


def _resolve_tz(tzid: str):
    cleaned = (tzid or "").strip().strip('"')
    if not cleaned:
        return _local_tz()
    iana = WINDOWS_TZ_TO_IANA.get(cleaned, cleaned)
    if ZoneInfo is not None:
        try:
            return ZoneInfo(iana)
        except Exception:
            pass
    if iana in TZ_FALLBACK_OFFSETS:
        return timezone(timedelta(hours=TZ_FALLBACK_OFFSETS[iana]))
    if cleaned in TZ_FALLBACK_OFFSETS:
        return timezone(timedelta(hours=TZ_FALLBACK_OFFSETS[cleaned]))
    return _local_tz()


def _to_local_naive(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(_local_tz()).replace(tzinfo=None)


def _unescape_ics(text: str) -> str:
    if not text:
        return ""
    return (
        text.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
        .strip()
    )


def _unfold_ics_lines(raw_text: str) -> list[str]:
    """Unfold RFC 5545 folded lines (CRLF/LF followed by a single space or tab)."""
    lines: list[str] = []
    for raw_line in raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw_line.startswith((" ", "\t")) and lines:
            lines[-1] += raw_line[1:]
        else:
            lines.append(raw_line)
    return lines


def _parse_ics_prop(line: str) -> tuple[str, dict[str, str], str]:
    """Split an ICS property line into (NAME_UPPER, params_dict, value)."""
    in_quotes = False
    colon_idx = -1
    for i, ch in enumerate(line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == ":" and not in_quotes:
            colon_idx = i
            break
    if colon_idx < 0:
        return "", {}, ""
    head = line[:colon_idx]
    val = line[colon_idx + 1 :]
    parts = head.split(";")
    name = parts[0].strip().upper()
    params: dict[str, str] = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.strip().upper()] = v.strip().strip('"')
    return name, params, val


def _parse_ics_datetime(val: str, params: dict[str, str]) -> tuple[Optional[datetime], bool]:
    """Return (local_naive_datetime, is_all_day)."""
    s = (val or "").strip()
    if not s:
        return None, False
    is_date = params.get("VALUE", "").upper() == "DATE" or (len(s) == 8 and s.isdigit())
    if is_date:
        try:
            d = datetime.strptime(s[:8], "%Y%m%d")
            return d, True
        except ValueError:
            return None, True

    is_utc = s.endswith("Z")
    core = s[:-1] if is_utc else s
    try:
        if "T" in core:
            if len(core) >= 15:
                dt = datetime.strptime(core[:15], "%Y%m%dT%H%M%S")
            else:
                dt = datetime.strptime(core[:13], "%Y%m%dT%H%M")
        else:
            dt = datetime.strptime(core[:8], "%Y%m%d")
            return dt, True
    except ValueError:
        return None, False

    if is_utc:
        dt = dt.replace(tzinfo=timezone.utc)
        return _to_local_naive(dt), False

    tzid = params.get("TZID", "")
    if tzid:
        dt = dt.replace(tzinfo=_resolve_tz(tzid))
        return _to_local_naive(dt), False

    return dt, False


def _parse_duration(val: str) -> Optional[timedelta]:
    m = RE_DURATION.match((val or "").strip().upper())
    if not m:
        return None
    weeks = int(m.group("weeks") or 0)
    days = int(m.group("days") or 0)
    hours = int(m.group("hours") or 0)
    minutes = int(m.group("minutes") or 0)
    seconds = int(m.group("seconds") or 0)
    td = timedelta(weeks=weeks, days=days, hours=hours, minutes=minutes, seconds=seconds)
    return -td if m.group("sign") == "-" else td


def _extract_meeting_url(*texts: str) -> str:
    # Prefer conferencing URLs (Google Meet, Zoom, Teams, Telemost, Jitsi)
    priority_hosts = (
        "meet.google.com",
        "zoom.us",
        "teams.microsoft.com",
        "telemost.yandex",
        "meet.jit.si",
        "webex.com",
        "discord.gg",
    )
    first_url = ""
    for txt in texts:
        if not txt:
            continue
        for m in RE_URL.finditer(txt):
            u = m.group(0).rstrip(".,;]")
            if not first_url:
                first_url = u
            low = u.lower()
            if any(h in low for h in priority_hosts):
                return u
    return first_url


def _add_months(year: int, month: int, delta: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta
    return total // 12, (total % 12) + 1


def _nth_weekday_of_month(year: int, month: int, weekday: int, ordinal: int) -> Optional[date]:
    days_in_m = pycal.monthrange(year, month)[1]
    matches = [
        date(year, month, d)
        for d in range(1, days_in_m + 1)
        if date(year, month, d).weekday() == weekday
    ]
    if not matches:
        return None
    if ordinal > 0:
        idx = ordinal - 1
        return matches[idx] if idx < len(matches) else None
    if ordinal < 0:
        idx = len(matches) + ordinal
        return matches[idx] if 0 <= idx < len(matches) else None
    return None


def _expand_rrule(
    dtstart: datetime,
    rrule_str: str,
    window_start: date,
    window_end: date,
    exdates: set[date],
    override_dates: set[date],
) -> list[datetime]:
    """Expand an RFC 5545 RRULE cleanly within [window_start, window_end]."""
    parts: dict[str, str] = {}
    for item in rrule_str.split(";"):
        if "=" in item:
            k, v = item.split("=", 1)
            parts[k.strip().upper()] = v.strip().upper()

    freq = parts.get("FREQ", "")
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        return [dtstart] if window_start <= dtstart.date() <= window_end else []

    try:
        interval = max(1, int(parts.get("INTERVAL", "1")))
    except ValueError:
        interval = 1

    count: Optional[int] = None
    if "COUNT" in parts:
        try:
            count = max(1, int(parts["COUNT"]))
        except ValueError:
            count = None

    until_dt: Optional[datetime] = None
    if "UNTIL" in parts:
        u_dt, u_all_day = _parse_ics_datetime(parts["UNTIL"], {})
        if u_dt is not None:
            until_dt = u_dt.replace(hour=23, minute=59, second=59) if u_all_day else u_dt

    effective_end_dt = datetime.combine(window_end, time(23, 59, 59))
    if until_dt is not None and until_dt < effective_end_dt:
        effective_end_dt = until_dt

    byday_tokens = [t.strip() for t in parts.get("BYDAY", "").split(",") if t.strip()]
    bymonthday = [
        int(x) for x in parts.get("BYMONTHDAY", "").split(",") if x.strip().lstrip("+-").isdigit()
    ]
    bymonth = [int(x) for x in parts.get("BYMONTH", "").split(",") if x.strip().isdigit()]

    results: list[datetime] = []
    emitted_total = 0
    max_iters = 5000

    def _accept(cand: datetime) -> bool:
        nonlocal emitted_total
        if cand < dtstart:
            return True
        if cand > effective_end_dt:
            return False
        emitted_total += 1
        d = cand.date()
        if (
            window_start <= d <= window_end
            and d not in exdates
            and d not in override_dates
        ):
            results.append(cand)
        if count is not None and emitted_total >= count:
            return False
        return True

    t_part = dtstart.time()

    if freq == "DAILY":
        cur = dtstart
        # Fast-forward safely when no COUNT limit is present
        if count is None and cur.date() < window_start:
            days_diff = (window_start - cur.date()).days
            steps = max(0, (days_diff // interval) - 1)
            cur += timedelta(days=steps * interval)
        for _ in range(max_iters):
            if not _accept(cur):
                break
            cur += timedelta(days=interval)

    elif freq == "WEEKLY":
        target_wds = sorted(
            {
                WEEKDAY_MAP[m.group("day")]
                for tok in byday_tokens
                if (m := RE_BYDAY_TOKEN.match(tok))
            }
        ) or [dtstart.weekday()]
        week_monday = dtstart.date() - timedelta(days=dtstart.weekday())
        if count is None and week_monday < window_start - timedelta(days=7):
            weeks_diff = (window_start - week_monday).days // 7
            steps = max(0, (weeks_diff // interval) - 1)
            week_monday += timedelta(weeks=steps * interval)
        stopped = False
        for _ in range(max_iters):
            for wd in target_wds:
                cand_d = week_monday + timedelta(days=wd)
                if not _accept(datetime.combine(cand_d, t_part)):
                    stopped = True
                    break
            if stopped:
                break
            week_monday += timedelta(weeks=interval)

    elif freq == "MONTHLY":
        yr, mo = dtstart.year, dtstart.month
        if count is None and date(yr, mo, 1) < date(window_start.year, window_start.month, 1):
            months_diff = (window_start.year - yr) * 12 + (window_start.month - mo)
            steps = max(0, (months_diff // interval) - 1)
            yr, mo = _add_months(yr, mo, steps * interval)
        stopped = False
        for _ in range(max_iters):
            cand_dates: list[date] = []
            days_in_m = pycal.monthrange(yr, mo)[1]
            if byday_tokens:
                for tok in byday_tokens:
                    m = RE_BYDAY_TOKEN.match(tok)
                    if not m:
                        continue
                    wd = WEEKDAY_MAP[m.group("day")]
                    ord_str = m.group("ord")
                    if ord_str:
                        nd = _nth_weekday_of_month(yr, mo, wd, int(ord_str))
                        if nd:
                            cand_dates.append(nd)
                    else:
                        cand_dates.extend(
                            date(yr, mo, d)
                            for d in range(1, days_in_m + 1)
                            if date(yr, mo, d).weekday() == wd
                        )
            elif bymonthday:
                for md in bymonthday:
                    day_num = md if md > 0 else (days_in_m + 1 + md)
                    if 1 <= day_num <= days_in_m:
                        cand_dates.append(date(yr, mo, day_num))
            else:
                if dtstart.day <= days_in_m:
                    cand_dates.append(date(yr, mo, dtstart.day))

            for cd in sorted(set(cand_dates)):
                if not _accept(datetime.combine(cd, t_part)):
                    stopped = True
                    break
            if stopped or date(yr, mo, 1) > window_end:
                break
            yr, mo = _add_months(yr, mo, interval)

    elif freq == "YEARLY":
        yr = dtstart.year
        months = sorted(set(m for m in bymonth if 1 <= m <= 12)) or [dtstart.month]
        if count is None and yr < window_start.year:
            years_diff = window_start.year - yr
            steps = max(0, (years_diff // interval) - 1)
            yr += steps * interval
        stopped = False
        for _ in range(max_iters):
            for mo in months:
                days_in_m = pycal.monthrange(yr, mo)[1]
                day_list = bymonthday or [dtstart.day]
                for md in sorted(set(day_list)):
                    day_num = md if md > 0 else (days_in_m + 1 + md)
                    if 1 <= day_num <= days_in_m:
                        if not _accept(datetime.combine(date(yr, mo, day_num), t_part)):
                            stopped = True
                            break
                if stopped:
                    break
            if stopped or yr > window_end.year + 1:
                break
            yr += interval

    return results


def parse_ics_events(
    raw_ics: str,
    feed: CalendarFeedConfig,
    window_start: Optional[date] = None,
    window_end: Optional[date] = None,
) -> list[CalendarEvent]:
    """Parse VEVENT blocks from an RFC 5545 iCalendar string."""
    today = date.today()
    w_start = window_start or (today - timedelta(days=60))
    w_end = window_end or (today + timedelta(days=180))

    lines = _unfold_ics_lines(raw_ics)
    raw_events: list[dict] = []
    cur: Optional[dict] = None
    in_subcomponent = 0

    for line in lines:
        up = line.strip().upper()
        if up == "BEGIN:VEVENT":
            cur = {"exdates": set()}
            in_subcomponent = 0
            continue
        if up == "END:VEVENT":
            if cur is not None:
                raw_events.append(cur)
            cur = None
            continue
        if cur is None:
            continue
        if up.startswith("BEGIN:"):
            in_subcomponent += 1
            continue
        if up.startswith("END:"):
            in_subcomponent = max(0, in_subcomponent - 1)
            continue
        if in_subcomponent > 0:
            # Ignore VALARM properties inside VEVENT
            continue

        name, params, val = _parse_ics_prop(line)
        if not name:
            continue
        if name == "UID":
            cur["uid"] = val.strip()
        elif name == "SUMMARY":
            cur["summary"] = _unescape_ics(val)
        elif name == "LOCATION":
            cur["location"] = _unescape_ics(val)
        elif name == "DESCRIPTION":
            cur["description"] = _unescape_ics(val)
        elif name in ("URL", "X-GOOGLE-CONFERENCE"):
            cur.setdefault("urls", []).append(val.strip())
        elif name == "STATUS":
            cur["status"] = val.strip().upper()
        elif name == "DTSTART":
            dt, all_day = _parse_ics_datetime(val, params)
            cur["dtstart"] = dt
            cur["all_day"] = all_day
        elif name == "DTEND":
            dt, _ = _parse_ics_datetime(val, params)
            cur["dtend"] = dt
        elif name == "DURATION":
            cur["duration"] = _parse_duration(val)
        elif name == "RRULE":
            cur["rrule"] = val.strip()
        elif name == "RECURRENCE-ID":
            rdt, _ = _parse_ics_datetime(val, params)
            if rdt is not None:
                cur["recurrence_id"] = rdt.date()
        elif name == "EXDATE":
            for item in val.split(","):
                edt, _ = _parse_ics_datetime(item.strip(), params)
                if edt is not None:
                    cur["exdates"].add(edt.date())

    # Collect RECURRENCE-ID overrides per UID so base RRULE skips overridden dates
    overrides_by_uid: dict[str, set[date]] = {}
    for ev in raw_events:
        if "recurrence_id" in ev and ev.get("uid"):
            overrides_by_uid.setdefault(ev["uid"], set()).add(ev["recurrence_id"])

    events: list[CalendarEvent] = []
    for idx, ev in enumerate(raw_events):
        if ev.get("status") == "CANCELLED":
            continue
        dtstart: Optional[datetime] = ev.get("dtstart")
        if dtstart is None:
            continue
        all_day = bool(ev.get("all_day", False))
        dtend: Optional[datetime] = ev.get("dtend")
        if dtend is None:
            dur: Optional[timedelta] = ev.get("duration")
            if dur is not None:
                dtend = dtstart + dur
            elif all_day:
                dtend = dtstart + timedelta(days=1)
            else:
                dtend = dtstart + timedelta(hours=1)
        if dtend < dtstart:
            dtend = dtstart

        span = dtend - dtstart
        uid = ev.get("uid") or f"{feed.id}_{idx}"
        title = ev.get("summary") or "(Untitled)"
        location = ev.get("location", "")
        url = _extract_meeting_url(
            " ".join(ev.get("urls", [])),
            location,
            ev.get("description", ""),
        )

        rrule = ev.get("rrule", "")
        if rrule and "recurrence_id" not in ev:
            starts = _expand_rrule(
                dtstart,
                rrule,
                w_start,
                w_end,
                ev.get("exdates", set()),
                overrides_by_uid.get(uid, set()),
            )
            for occ_start in starts:
                occ_end = occ_start + span
                events.append(
                    CalendarEvent(
                        uid=f"{uid}@{occ_start.isoformat()}",
                        title=title,
                        start=occ_start,
                        end=occ_end,
                        all_day=all_day,
                        calendar_id=feed.id,
                        calendar_name=feed.name,
                        color=feed.color,
                        location=location,
                        url=url,
                    )
                )
        else:
            # Check if event overlaps [w_start, w_end]
            s_day = dtstart.date()
            e_day = dtend.date()
            if e_day >= w_start and s_day <= w_end:
                events.append(
                    CalendarEvent(
                        uid=f"{uid}@{dtstart.isoformat()}",
                        title=title,
                        start=dtstart,
                        end=dtend,
                        all_day=all_day,
                        calendar_id=feed.id,
                        calendar_name=feed.name,
                        color=feed.color,
                        location=location,
                        url=url,
                    )
                )

    return events


# ----------------------------------------------------------------------
# Network / CalDAV / Native macOS / Local File Fetchers
# ----------------------------------------------------------------------


def _build_auth_headers(username: str, password: str) -> dict[str, str]:
    headers = {"User-Agent": "GlassAgenda/1.1 (+https://github.com/RR-9-7/GlassAgenda)"}
    if username or password:
        token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    return headers


def _http_request(
    url: str,
    method: str = "GET",
    headers: Optional[dict[str, str]] = None,
    body: Optional[bytes] = None,
    timeout: float = 15.0,
) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return int(getattr(resp, "status", 200)), resp.read()


def _normalize_url(url: str) -> str:
    u = (url or "").strip()
    if u.lower().startswith("webcal://"):
        return "https://" + u[9:]
    if u.lower().startswith("webcals://"):
        return "https://" + u[10:]
    return u


def _caldav_propfind_href(
    url: str, headers: dict[str, str], body_xml: str, target_tag: str
) -> list[str]:
    h = dict(headers)
    h["Content-Type"] = "application/xml; charset=utf-8"
    h["Depth"] = "0"
    try:
        _, data = _http_request(url, method="PROPFIND", headers=h, body=body_xml.encode("utf-8"))
    except Exception:
        return []
    return _extract_xml_hrefs(data, url, target_tag)


def _extract_xml_hrefs(xml_bytes: bytes, base_url: str, container_local: str) -> list[str]:
    hrefs: list[str] = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag == container_local.lower():
            for sub in elem.iter():
                if sub.tag.split("}")[-1].lower() == "href" and sub.text:
                    hrefs.append(urllib.parse.urljoin(base_url, sub.text.strip()))
    return hrefs


def _fetch_caldav_events(
    feed: CalendarFeedConfig, window_start: date, window_end: date
) -> list[CalendarEvent]:
    """Fetch VCALENDAR items via standard CalDAV PROPFIND + REPORT calendar-query."""
    base_url = _normalize_url(feed.url)
    if not base_url:
        raise ValueError("CalDAV URL is empty")
    headers = _build_auth_headers(feed.username, feed.password)

    # Try discovering calendar collections from root URL; also test base_url directly
    collections: list[str] = []
    principal_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<D:propfind xmlns:D="DAV:"><D:prop><D:current-user-principal/></D:prop></D:propfind>'
    )
    principals = _caldav_propfind_href(base_url, headers, principal_xml, "current-user-principal")
    home_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<D:propfind xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav">'
        "<D:prop><C:calendar-home-set/></D:prop></D:propfind>"
    )
    homes: list[str] = []
    for p_url in principals or [base_url]:
        homes.extend(_caldav_propfind_href(p_url, headers, home_xml, "calendar-home-set"))

    list_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<D:propfind xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav">'
        "<D:prop><D:resourcetype/><D:displayname/></D:prop></D:propfind>"
    )
    for home in homes:
        h = dict(headers)
        h["Content-Type"] = "application/xml; charset=utf-8"
        h["Depth"] = "1"
        try:
            _, data = _http_request(home, method="PROPFIND", headers=h, body=list_xml.encode("utf-8"))
            root = ET.fromstring(data)
            for resp in root.iter():
                if resp.tag.split("}")[-1].lower() != "response":
                    continue
                is_cal = any(
                    el.tag.split("}")[-1].lower() == "calendar" for el in resp.iter()
                )
                if not is_cal:
                    continue
                for el in resp:
                    if el.tag.split("}")[-1].lower() == "href" and el.text:
                        collections.append(urllib.parse.urljoin(home, el.text.strip()))
                        break
        except Exception:
            pass

    if not collections:
        collections = [base_url]

    start_utc = f"{window_start.strftime('%Y%m%d')}T000000Z"
    end_utc = f"{window_end.strftime('%Y%m%d')}T235959Z"
    report_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<C:calendar-query xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav">'
        "<D:prop><D:getetag/><C:calendar-data/></D:prop>"
        "<C:filter><C:comp-filter name=\"VCALENDAR\">"
        f'<C:comp-filter name="VEVENT"><C:time-range start="{start_utc}" end="{end_utc}"/>'
        "</C:comp-filter></C:comp-filter></C:filter>"
        "</C:calendar-query>"
    ).encode("utf-8")

    all_events: list[CalendarEvent] = []
    seen_uids: set[str] = set()
    last_err: Optional[Exception] = None
    any_ok = False

    for col_url in collections[:12]:
        h = dict(headers)
        h["Content-Type"] = "application/xml; charset=utf-8"
        h["Depth"] = "1"
        try:
            _, data = _http_request(col_url, method="REPORT", headers=h, body=report_xml)
            any_ok = True
            root = ET.fromstring(data)
            for elem in root.iter():
                if elem.tag.split("}")[-1].lower() == "calendar-data" and elem.text:
                    for ev in parse_ics_events(elem.text, feed, window_start, window_end):
                        if ev.uid not in seen_uids:
                            seen_uids.add(ev.uid)
                            all_events.append(ev)
        except Exception as exc:
            last_err = exc

    if not any_ok and last_err is not None:
        raise last_err
    return all_events


def _fetch_macos_calendar_events(
    feed: CalendarFeedConfig, window_start: date, window_end: date
) -> list[CalendarEvent]:
    """Read native Apple Calendar.app events on macOS via JXA (osascript)."""
    if sys.platform != "darwin":
        raise RuntimeError("Native Apple Calendar is only available on macOS")

    jxa = f"""
    const app = Application("Calendar");
    const start = new Date("{window_start.isoformat()}T00:00:00");
    const end = new Date("{window_end.isoformat()}T23:59:59");
    const out = [];
    for (const cal of app.calendars()) {{
      const cname = cal.name();
      let evs = [];
      try {{
        evs = cal.events.whose({{
          _and: [
            {{ startDate: {{ _lessThanEquals: end }} }},
            {{ endDate: {{ _greaterThanEquals: start }} }}
          ]
        }})();
      }} catch (e) {{ continue; }}
      for (const ev of evs) {{
        try {{
          out.push({{
            uid: String(ev.uid()),
            title: String(ev.summary() || "(Untitled)"),
            start: ev.startDate().toISOString(),
            end: ev.endDate().toISOString(),
            allDay: Boolean(ev.alldayEvent()),
            calendar: cname,
            location: String(ev.location() || ""),
            url: String(ev.url() || "")
          }});
        }} catch (e) {{}}
      }}
    }}
    JSON.stringify(out);
    """
    proc = subprocess.run(
        ["osascript", "-l", "JavaScript", "-e", jxa],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "Apple Calendar access denied")
    raw_list = json.loads(proc.stdout.strip() or "[]")
    events: list[CalendarEvent] = []
    for item in raw_list:
        try:
            s_dt = _to_local_naive(datetime.fromisoformat(item["start"].replace("Z", "+00:00")))
            e_dt = _to_local_naive(datetime.fromisoformat(item["end"].replace("Z", "+00:00")))
        except Exception:
            continue
        events.append(
            CalendarEvent(
                uid=item.get("uid", ""),
                title=item.get("title", "(Untitled)"),
                start=s_dt,
                end=e_dt,
                all_day=bool(item.get("allDay", False)),
                calendar_id=feed.id,
                calendar_name=item.get("calendar") or feed.name,
                color=feed.color,
                location=item.get("location", ""),
                url=item.get("url", ""),
            )
        )
    return events


def fetch_feed_events(
    feed: CalendarFeedConfig,
    window_start: Optional[date] = None,
    window_end: Optional[date] = None,
) -> list[CalendarEvent]:
    """Fetch and parse events for any supported calendar provider."""
    today = date.today()
    w_start = window_start or (today - timedelta(days=45))
    w_end = window_end or (today + timedelta(days=150))

    prov = (feed.provider or "ics").lower()
    if prov == "apple_local":
        return _fetch_macos_calendar_events(feed, w_start, w_end)

    url = _normalize_url(feed.url)
    if prov == "local_ics" or (url and not url.lower().startswith(("http://", "https://"))):
        p = Path(url).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"ICS file not found: {p}")
        raw_ics = p.read_bytes().decode("utf-8-sig", errors="replace")
        return parse_ics_events(raw_ics, feed, w_start, w_end)

    use_caldav = (
        prov == "caldav"
        or (prov in ("icloud", "yandex") and bool(feed.username and feed.password) and not url.lower().endswith(".ics"))
    )
    if use_caldav:
        return _fetch_caldav_events(feed, w_start, w_end)

    if not url:
        raise ValueError("Calendar URL is empty")
    headers = _build_auth_headers(feed.username, feed.password)
    _, raw_bytes = _http_request(url, method="GET", headers=headers, timeout=15.0)
    raw_ics = raw_bytes.decode("utf-8-sig", errors="replace")
    if "BEGIN:VCALENDAR" not in raw_ics.upper():
        # Some CalDAV URLs return XML/HTML on GET; fall back gracefully if credentials present
        if feed.username and feed.password:
            return _fetch_caldav_events(feed, w_start, w_end)
        raise ValueError("Response is not a valid iCalendar (.ics) feed")
    return parse_ics_events(raw_ics, feed, w_start, w_end)


def test_calendar_feed(feed: CalendarFeedConfig) -> tuple[bool, int, str]:
    """Synchronously test a feed configuration; returns (ok, event_count, error_message)."""
    try:
        evs = fetch_feed_events(feed)
        return True, len(evs), ""
    except urllib.error.HTTPError as exc:
        return False, 0, f"HTTP {exc.code}: {exc.reason}"
    except Exception as exc:
        return False, 0, str(exc)


# ----------------------------------------------------------------------
# Markdown Tasks Bridge + Event Grouping Helpers
# ----------------------------------------------------------------------


def tasks_to_calendar_events(tasks: list[TaskItem]) -> list[CalendarEvent]:
    """Convert dated active Markdown tasks into CalendarEvents so the calendar works immediately."""
    events: list[CalendarEvent] = []
    for t in tasks:
        if t.status.is_completed or t.due_date is None:
            continue
        if t.due_time:
            try:
                hh, mm = [int(x) for x in t.due_time.split(":", 1)]
                start_dt = datetime.combine(t.due_date, time(hh, mm))
                end_dt = start_dt + timedelta(minutes=30)
                all_day = False
            except Exception:
                start_dt = datetime.combine(t.due_date, time(0, 0))
                end_dt = start_dt + timedelta(days=1)
                all_day = True
        else:
            start_dt = datetime.combine(t.due_date, time(0, 0))
            end_dt = start_dt + timedelta(days=1)
            all_day = True

        events.append(
            CalendarEvent(
                uid=f"md_task:{t.uid}",
                title=t.title,
                start=start_dt,
                end=end_dt,
                all_day=all_day,
                calendar_id=f"md:{t.source_id}",
                calendar_name=t.badge_text or t.source_name,
                color=t.source_color or "#7C9EE8",
                location="",
                url=t.links[0] if t.links else "",
                is_task=True,
            )
        )
    return events


def events_for_day(events: list[CalendarEvent], day: date) -> list[CalendarEvent]:
    """Return events occurring on `day`, sorted: all-day first, then chronological start time."""
    matched = [ev for ev in events if ev.occurs_on(day)]
    matched.sort(
        key=lambda e: (
            0 if e.all_day else 1,
            1 if e.is_task else 0,
            e.start.hour * 60 + e.start.minute,
            e.title.lower(),
        )
    )
    return matched


def event_dots_by_day(
    events: list[CalendarEvent], year: int, month: int
) -> dict[date, list[str]]:
    """Return mapping {date: [color_hex, ...]} with 1 dot color per event on each date."""
    days_in_m = pycal.monthrange(year, month)[1]
    first_d = date(year, month, 1)
    last_d = date(year, month, days_in_m)
    # Include adjacent grid days (up to 7 days before/after month edges)
    grid_start = first_d - timedelta(days=7)
    grid_end = last_d + timedelta(days=14)

    mapping: dict[date, list[str]] = {}
    for ev in events:
        s_day = max(grid_start, ev.start.date())
        e_day = ev.end.date()
        if (ev.all_day or (ev.end.hour == 0 and ev.end.minute == 0 and ev.end.second == 0)) and e_day > ev.start.date():
            e_day = e_day - timedelta(days=1)
        e_day = min(grid_end, e_day)
        cur = s_day
        while cur <= e_day:
            mapping.setdefault(cur, []).append(ev.color or "#7C9EE8")
            cur += timedelta(days=1)
    return mapping


# ----------------------------------------------------------------------
# Disk Cache + Background Async Sync Manager
# ----------------------------------------------------------------------


def _serialize_event(ev: CalendarEvent) -> dict:
    return {
        "uid": ev.uid,
        "title": ev.title,
        "start": ev.start.isoformat(),
        "end": ev.end.isoformat(),
        "all_day": ev.all_day,
        "calendar_id": ev.calendar_id,
        "calendar_name": ev.calendar_name,
        "color": ev.color,
        "location": ev.location,
        "url": ev.url,
        "is_task": ev.is_task,
    }


def _deserialize_event(d: dict) -> Optional[CalendarEvent]:
    try:
        return CalendarEvent(
            uid=str(d.get("uid", "")),
            title=str(d.get("title", "")),
            start=datetime.fromisoformat(d["start"]),
            end=datetime.fromisoformat(d["end"]),
            all_day=bool(d.get("all_day", False)),
            calendar_id=str(d.get("calendar_id", "")),
            calendar_name=str(d.get("calendar_name", "")),
            color=str(d.get("color", "#7C9EE8")),
            location=str(d.get("location", "")),
            url=str(d.get("url", "")),
            is_task=bool(d.get("is_task", False)),
        )
    except Exception:
        return None


def save_calendar_cache(
    events: list[CalendarEvent], statuses: dict[str, dict], cache_path: Path = CACHE_FILE
) -> None:
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": datetime.now().isoformat(),
            "statuses": statuses,
            "events": [_serialize_event(e) for e in events if not e.is_task],
        }
        cache_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:
        log.warning("Failed to save calendar cache: %s", exc)


def load_calendar_cache(cache_path: Path = CACHE_FILE) -> tuple[list[CalendarEvent], dict[str, dict]]:
    if not cache_path.exists():
        return [], {}
    try:
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
        evs = [e for item in raw.get("events", []) if (e := _deserialize_event(item)) is not None]
        return evs, dict(raw.get("statuses", {}))
    except Exception:
        return [], {}


class _CalendarSyncWorker(QThread):
    finished_sync = Signal(list, dict)

    def __init__(self, feeds: list[CalendarFeedConfig]) -> None:
        super().__init__()
        self._feeds = [CalendarFeedConfig.from_dict(f.to_dict()) for f in feeds]

    def run(self) -> None:
        all_events: list[CalendarEvent] = []
        statuses: dict[str, dict] = {}
        now_iso = datetime.now().strftime("%H:%M")
        for feed in self._feeds:
            if not feed.enabled:
                continue
            try:
                evs = fetch_feed_events(feed)
                all_events.extend(evs)
                statuses[feed.id] = {
                    "ok": True,
                    "count": len(evs),
                    "error": "",
                    "synced_at": now_iso,
                }
            except Exception as exc:
                log.warning("Calendar sync failed for %s: %s", feed.name, exc)
                statuses[feed.id] = {
                    "ok": False,
                    "count": 0,
                    "error": str(exc),
                    "synced_at": now_iso,
                }
        self.finished_sync.emit(all_events, statuses)


class CalendarSyncManager(QObject):
    """Non-blocking background calendar synchronizer with disk cache & periodic timer."""

    events_updated = Signal()
    sync_state_changed = Signal(bool)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._feeds: list[CalendarFeedConfig] = []
        self._events, self._statuses = load_calendar_cache()
        self._worker: Optional[_CalendarSyncWorker] = None
        self._syncing: bool = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.sync_now)

    @property
    def events(self) -> list[CalendarEvent]:
        return list(self._events)

    @property
    def statuses(self) -> dict[str, dict]:
        return dict(self._statuses)

    @property
    def is_syncing(self) -> bool:
        return self._syncing

    def configure(self, feeds: list[CalendarFeedConfig], refresh_minutes: int = 15) -> None:
        self._feeds = list(feeds)
        enabled_ids = {f.id for f in self._feeds if f.enabled}
        # Drop cached events from removed/disabled feeds immediately
        self._events = [e for e in self._events if e.calendar_id in enabled_ids]
        mins = max(2, min(240, int(refresh_minutes or 15)))
        if enabled_ids:
            self._timer.start(mins * 60 * 1000)
        else:
            self._timer.stop()
        self.events_updated.emit()

    def sync_now(self) -> None:
        if self._syncing:
            return
        active_feeds = [f for f in self._feeds if f.enabled]
        if not active_feeds:
            self._events = []
            self._statuses = {}
            self.events_updated.emit()
            return
        self._syncing = True
        self.sync_state_changed.emit(True)
        self._worker = _CalendarSyncWorker(active_feeds)
        self._worker.finished_sync.connect(self._on_sync_done)
        self._worker.start()

    def _on_sync_done(self, fetched_events: list, statuses: dict) -> None:
        # Preserve cached events for feeds that temporarily failed offline
        ok_ids = {fid for fid, st in statuses.items() if st.get("ok")}
        enabled_ids = {f.id for f in self._feeds if f.enabled}
        kept_prev = [
            e
            for e in self._events
            if e.calendar_id in enabled_ids and e.calendar_id not in ok_ids
        ]
        self._events = list(fetched_events) + kept_prev
        self._statuses = statuses
        save_calendar_cache(self._events, self._statuses)
        self._syncing = False
        self._worker = None
        self.sync_state_changed.emit(False)
        self.events_updated.emit()

    def shutdown(self) -> None:
        self._timer.stop()
        if self._worker is not None and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait(1500)
