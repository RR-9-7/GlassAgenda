"""Data models for GlassAgenda."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum, IntEnum
from typing import Optional


class TaskStatus(str, Enum):
    TODO = " "
    IN_PROGRESS = "/"
    DONE = "x"
    CANCELLED = "-"

    @property
    def is_completed(self) -> bool:
        return self in (TaskStatus.DONE, TaskStatus.CANCELLED)

    @property
    def is_active(self) -> bool:
        return self in (TaskStatus.TODO, TaskStatus.IN_PROGRESS)


class Priority(IntEnum):
    CRITICAL = 1  # 🔴 / !1
    HIGH = 2      # 🟠 / !2
    MEDIUM = 3    # 🟡 / !3
    LOW = 4       # ⚪ / !4

    @property
    def emoji(self) -> str:
        return {
            Priority.CRITICAL: "🔴",
            Priority.HIGH: "🟠",
            Priority.MEDIUM: "🟡",
            Priority.LOW: "⚪",
        }[self]

    @property
    def label_ru(self) -> str:
        return {
            Priority.CRITICAL: "Срочно",
            Priority.HIGH: "Важно",
            Priority.MEDIUM: "Обычно",
            Priority.LOW: "Когда-нибудь",
        }[self]

    @property
    def color(self) -> str:
        return {
            Priority.CRITICAL: "#E56B7A",
            Priority.HIGH: "#D8A366",
            Priority.MEDIUM: "#B8C4D4",
            Priority.LOW: "#64748B",
        }[self]


class Horizon(IntEnum):
    OVERDUE = 0
    TODAY = 1
    UPCOMING = 2
    SCHEDULED = 3
    SOMEDAY = 4

    @property
    def label_ru(self) -> str:
        return {
            Horizon.OVERDUE: "Просрочено",
            Horizon.TODAY: "Сегодня · Фокус",
            Horizon.UPCOMING: "На этой неделе",
            Horizon.SCHEDULED: "Запланировано",
            Horizon.SOMEDAY: "Как-нибудь",
        }[self]


@dataclass
class TaskItem:
    uid: str
    title: str
    raw_line: str
    file_path: str
    line_index: int
    indent: int
    status: TaskStatus = TaskStatus.TODO
    priority: Priority = Priority.MEDIUM
    explicit_priority: bool = False
    horizon: Horizon = Horizon.TODAY
    section_horizon: Optional[Horizon] = None
    due_date: Optional[date] = None
    due_time: Optional[str] = None
    source_id: str = ""
    source_name: str = ""
    source_color: str = "#6C8CFF"
    source_icon: str = "📌"
    category: str = ""
    section_title: str = ""
    tags: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    subtasks: list[TaskItem] = field(default_factory=list)
    parent_line_index: Optional[int] = None
    is_routine: bool = False
    routine_active_now: bool = False
    routine_window: str = ""

    @property
    def is_project(self) -> bool:
        return len(self.subtasks) > 0

    @property
    def badge_text(self) -> str:
        parts = []
        if self.source_name:
            parts.append(self.source_name)
        if self.category and self.category.lower() != self.source_name.lower():
            parts.append(self.category)
        return " · ".join(parts)

    def progress(self) -> tuple[int, int]:
        """Return (completed_steps, total_steps) recursively across leaf subtasks."""
        if not self.subtasks:
            return (1 if self.status.is_completed else 0, 1)
        done = 0
        total = 0
        for sub in self.subtasks:
            if sub.subtasks:
                sd, st = sub.progress()
                done += sd
                total += st
            else:
                total += 1
                if sub.status.is_completed:
                    done += 1
        return done, total

    def next_step(self) -> Optional[TaskItem]:
        """Find the next actionable leaf step ('Правило ступенек').

        Prefers IN_PROGRESS steps first, then the first TODO leaf step in order.
        """
        if not self.subtasks:
            return None

        def _collect_leaves(items: list[TaskItem]) -> list[TaskItem]:
            leaves: list[TaskItem] = []
            for item in items:
                if item.status.is_completed:
                    continue
                if item.subtasks:
                    child_leaves = _collect_leaves(item.subtasks)
                    if child_leaves:
                        leaves.extend(child_leaves)
                    else:
                        leaves.append(item)
                else:
                    leaves.append(item)
            return leaves

        leaves = _collect_leaves(self.subtasks)
        for leaf in leaves:
            if leaf.status == TaskStatus.IN_PROGRESS:
                return leaf
        return leaves[0] if leaves else None

    def is_overdue(self, today: Optional[date] = None) -> bool:
        ref = today or date.today()
        return (
            self.due_date is not None
            and self.due_date < ref
            and not self.status.is_completed
        )

    def days_delta(self, today: Optional[date] = None) -> Optional[int]:
        if self.due_date is None:
            return None
        ref = today or date.today()
        return (self.due_date - ref).days


@dataclass
class SourceConfig:
    id: str
    path: str
    name: str
    color: str = "#6C8CFF"
    icon: str = "📌"
    enabled: bool = True
    is_folder: bool = False
    folder_pattern: str = "*Агенда*.md;*Сегодня*.md;*Как*нибудь*.md;*Задачи*.md"
    default_horizon: str = "auto"  # "auto" | "today" | "upcoming" | "someday"
    parse_plain_lines: bool = False
    is_routine: bool = False
    routine_start_time: str = ""   # e.g. "22:00" (pin to very top starting at this time)
    routine_end_time: str = ""     # e.g. "02:00" (supports overnight wrap-around!)
    routine_hide_outside: bool = False
    routine_last_reset: str = ""   # ISO logical cycle date "YYYY-MM-DD"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "path": self.path,
            "name": self.name,
            "color": self.color,
            "icon": self.icon,
            "enabled": self.enabled,
            "is_folder": self.is_folder,
            "folder_pattern": self.folder_pattern,
            "default_horizon": self.default_horizon,
            "parse_plain_lines": self.parse_plain_lines,
            "is_routine": self.is_routine,
            "routine_start_time": self.routine_start_time,
            "routine_end_time": self.routine_end_time,
            "routine_hide_outside": self.routine_hide_outside,
            "routine_last_reset": self.routine_last_reset,
        }

    @classmethod
    def from_dict(cls, data: dict) -> SourceConfig:
        return cls(
            id=str(data.get("id", "")),
            path=str(data.get("path", "")),
            name=str(data.get("name", "Источник")),
            color=str(data.get("color", "#6C8CFF")),
            icon=str(data.get("icon", "")),
            enabled=bool(data.get("enabled", True)),
            is_folder=bool(data.get("is_folder", False)),
            folder_pattern=str(
                data.get(
                    "folder_pattern",
                    "*Агенда*.md;*Сегодня*.md;*Как*нибудь*.md;*Задачи*.md",
                )
            ),
            default_horizon=str(data.get("default_horizon", "auto")),
            parse_plain_lines=bool(data.get("parse_plain_lines", False)),
            is_routine=bool(data.get("is_routine", False)),
            routine_start_time=str(data.get("routine_start_time", "")),
            routine_end_time=str(data.get("routine_end_time", "")),
            routine_hide_outside=bool(data.get("routine_hide_outside", False)),
            routine_last_reset=str(data.get("routine_last_reset", "")),
        )


@dataclass
class ThemeConfig:
    preset: str = "obsidian_veil"
    blur_mode: str = "frosted"  # "frosted" | "dwm_blur" | "transparent" | "solid"
    blur_radius: int = 28       # 0..50 px silky Gaussian blur for frosted wallpaper glass
    glass_grain: bool = True
    bg_color: str = "#0C0F16"
    bg_opacity: int = 152       # 0..255 delicate translucent glass tint
    card_color: str = "#FFFFFF"
    card_opacity: int = 12      # 0..255 subtle glass hover/drawer highlight
    text_color: str = "#F4F6FA"
    muted_text_color: str = "#BDC6D6"
    accent_color: str = "#D7E0F2"
    border_color: str = "#FFFFFF"
    border_opacity: int = 42
    font_family: str = "Inter"
    font_size: int = 12
    header_font_size: int = 13
    badge_font_size: int = 10
    corner_radius: int = 18
    card_radius: int = 7
    density: str = "compact"    # "compact" | "cozy" | "spacious"
    show_progress_bars: bool = True
    show_next_step: bool = False
    show_category_badges: bool = True
    show_completed: bool = False
    auto_hide_chrome: bool = True   # Hide toolbar icons, button frames & scrollbar at rest
    window_shadow: bool = False     # Flush on desktop by default (no floating window shadow)
    molasses: int = 65              # 0..100% viscous hover trail smoothness
    bg_image_path: str = ""         # Optional custom background artwork path
    bg_image_opacity: int = 80      # 0..100% blend with live desktop wallpaper (100% = full replace)
    bg_image_blur: int = 0          # 0..40 px Gaussian blur applied to custom image

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, data: dict) -> ThemeConfig:
        valid = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in data.items() if k in valid}
        return cls(**filtered)


@dataclass
class WindowConfig:
    x: int = -1
    y: int = -1
    width: int = 396
    height: int = 640
    layer_mode: str = "desktop"  # "desktop" | "normal" | "top"
    locked: bool = False
    snap_to_edges: bool = True   # Magnetic snap to screen edges & center when dragging
    active_tab: str = "focus"  # "focus" | "upcoming" | "all" | "someday"
    active_source_filter: str = "all"
    group_by: str = "project"  # "queue" | "project" | "horizon"
    language: str = "ru"       # "ru" | "en"
    open_in_obsidian: bool = True
    move_completed_to_done: bool = True  # Move top-level [x] tasks to bottom ## Выполнено / ## Completed
    pomodoro_minutes: int = 25
    global_hotkey: str = "Ctrl+Alt+Space"
    autostart: bool = False
    calendar_show_tasks: bool = True
    calendar_refresh_minutes: int = 15

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, data: dict) -> WindowConfig:
        valid = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in data.items() if k in valid}
        return cls(**filtered)


@dataclass
class CalendarFeedConfig:
    id: str
    name: str
    provider: str = "google"  # "google" | "icloud" | "outlook" | "yandex" | "caldav" | "apple_local" | "local_ics" | "ics"
    url: str = ""             # .ics URL, webcal:// URL, CalDAV URL, or local .ics file path
    username: str = ""        # Optional CalDAV username / email
    password: str = ""        # Optional CalDAV app-specific password
    color: str = "#7C9EE8"
    enabled: bool = True

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "provider": self.provider,
            "url": self.url,
            "username": self.username,
            "password": self.password,
            "color": self.color,
            "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, data: dict) -> CalendarFeedConfig:
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "Calendar")),
            provider=str(data.get("provider", "ics")),
            url=str(data.get("url", "")),
            username=str(data.get("username", "")),
            password=str(data.get("password", "")),
            color=str(data.get("color", "#7C9EE8")),
            enabled=bool(data.get("enabled", True)),
        )


@dataclass
class CalendarEvent:
    uid: str
    title: str
    start: datetime
    end: datetime
    all_day: bool = False
    calendar_id: str = ""
    calendar_name: str = ""
    color: str = "#7C9EE8"
    location: str = ""
    url: str = ""
    is_task: bool = False

    def occurs_on(self, day: date) -> bool:
        s_day = self.start.date()
        e_day = self.end.date()
        if self.all_day:
            # All-day end is exclusive when end > start (RFC 5545), inclusive if equal
            if e_day > s_day and self.end.hour == 0 and self.end.minute == 0:
                return s_day <= day < e_day
            return s_day <= day <= e_day
        if e_day > s_day and self.end.hour == 0 and self.end.minute == 0 and self.end.second == 0:
            return s_day <= day < e_day
        return s_day <= day <= e_day


@dataclass
class AppConfig:
    sources: list[SourceConfig] = field(default_factory=list)
    calendars: list[CalendarFeedConfig] = field(default_factory=list)
    theme: ThemeConfig = field(default_factory=ThemeConfig)
    window: WindowConfig = field(default_factory=WindowConfig)
    custom_presets: dict[str, dict] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "sources": [s.to_dict() for s in self.sources],
            "calendars": [c.to_dict() for c in self.calendars],
            "theme": self.theme.to_dict(),
            "window": self.window.to_dict(),
            "custom_presets": dict(self.custom_presets),
        }

    @classmethod
    def from_dict(cls, data: dict) -> AppConfig:
        sources = [SourceConfig.from_dict(s) for s in data.get("sources", [])]
        calendars = [CalendarFeedConfig.from_dict(c) for c in data.get("calendars", [])]
        theme = ThemeConfig.from_dict(data.get("theme", {}))
        window = WindowConfig.from_dict(data.get("window", {}))
        raw_presets = data.get("custom_presets", {})
        custom_presets = (
            {str(k): dict(v) for k, v in raw_presets.items() if isinstance(v, dict)}
            if isinstance(raw_presets, dict)
            else {}
        )
        return cls(
            sources=sources,
            calendars=calendars,
            theme=theme,
            window=window,
            custom_presets=custom_presets,
        )
