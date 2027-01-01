<div align="center">

<img src="assets/glass_agenda.png" width="84" alt="GlassAgenda icon" />

# GlassAgenda

**Your tasks, routines, and calendar — fused straight onto your desktop.**  
*Built for people tired of juggling bloated planners and forgetting what’s buried inside their notes.*

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20%7C%20macOS-1e293b?style=flat-square)](#download)
[![License: MIT](https://img.shields.io/badge/License-MIT-475569?style=flat-square)](LICENSE)
[![Obsidian](https://img.shields.io/badge/Works%20with-Obsidian%20%26%20Markdown-64748b?style=flat-square)](MARKUP_GUIDE_EN.md)

**English** · [Русский](README_RU.md)

</div>

---

<div align="center">

| Liquid Glass — blends into your wallpaper | Obsidian Veil — multi-step projects & smooth hover |
|:---:|:---:|
| <img src="docs/screenshots/widget_liquid_glass.png" width="420" alt="Liquid Glass preset" /> | <img src="docs/screenshots/widget_expanded.png" width="420" alt="Obsidian Veil preset" /> |

<br/>

<img src="docs/screenshots/crystal_calendar.png" width="560" alt="Built-in Crystal Calendar with event dots and daily schedule" />

</div>

---

## Why GlassAgenda?

Most to-do apps fail for one stupid reason: **out of sight, out of mind**. When your tasks live inside an app you have to remember to open — or scattered across Obsidian notes and project folders — checking your list feels like a chore, so you stop doing it.

**GlassAgenda** puts your `.md` task lists, daily routines, and calendar right on your desktop wallpaper in a clean frosted-glass widget. No subscriptions, no cloud lock-in, no extra app to open — glance at your screen and immediately know what matters next.

---

## What It Does

### Feels Like Part of Your Desktop
- **Always there, never in the way:** Sits quietly on your desktop underneath open windows, stays put even when you minimize everything (`Win+D`), never clutters your taskbar or app switcher, and launches automatically on startup. Snap it neatly to screen edges and lock it in place.
- **Real frosted glass & your own background art:** Softly blurs your actual desktop wallpaper, or lets you pick **any custom image** as the widget background and blend it smoothly with your wallpaper.
- **Disappearing clutter:** When you're not hovering over the widget, buttons, borders, and scrollbars gently fade away — leaving only clean text on glass.
- **"Molasses" hover & full design constructor:** Calming, silky hover glow that glides between tasks without any cheap jumping. Pick from **6 curated glass themes** (*Liquid Glass*, *Obsidian Veil*, *Pure Mist*, *Crystal Frost*, *Champagne Smoke*, *Graphite Ink*), tune colors, transparency, blur, spacing, and fonts live (ships with crisp **Inter**), and **save your own custom presets** to switch looks anytime.

### Built-In Calendar & Daily Schedule
- **Peek on hover, pin on click:** Hover over the calendar icon next to today's date to quickly glance at the month right inside the widget — move your mouse away and you're back to your tasks. Click it to keep the calendar open.
- **At-a-glance dots & timeline:** Every date shows colored dots matching the exact number of events on that day, with your **day's schedule right beside it** — highlighting what's happening now and opening Google Meet, Zoom, or Teams links on double-click.
- **Connects to all popular calendars:** Works with **Google Calendar**, **Apple iCloud & native macOS Calendar**, **Outlook / Office 365**, **Yandex Calendar**, **Notion**, **CalDAV** (Nextcloud, Fastmail, Proton), local `.ics` files, and your own dated Markdown tasks.

### Tasks Without the Chaos
- **Use the `.md` files you already have:** Connect any Markdown files or entire Obsidian project folders — no forced file names. Every task automatically shows which project and category it belongs to.
- **Clean filters & instant search:** Switch views with simple dropdowns (*Focus / Upcoming / Later / All*, filter by project, group by project / priority / urgency), collapse sections, or hit `Ctrl+F` to find anything fast.
- **Break big tasks into small steps:** Nested checklists turn into tidy expandable cards with progress bars, notes, clickable links, and inline `+ add step…` right on your desktop. If even one step is due today, the whole project bubbles up into Focus.
- **Daily routines on autopilot:** Turn any checklist into a morning or evening routine. Set when it should appear (even overnight, like `22:00 – 02:00`), optionally hide it the rest of the day, and let it automatically reset checkmarks fresh every day.
- **Two-way sync & safety net:** Check off a task on your desktop and it updates your `.md` file immediately — neatly moving finished tasks down into `## Completed`, with a one-click **Undo** button if you slip. Edits made in Obsidian appear instantly.
- **Focus timer, quick capture & bilingual UI:** Start a built-in Pomodoro timer on any task, jot down new tasks or multi-step chains from anywhere with a global shortcut (`Ctrl+Alt+Space`), and switch freely between **English** and **Russian** (both UI and date words).

---

## Start in 2 Minutes

1. **[Download and open GlassAgenda](../../releases)** — hover the top-right corner of the widget and click the **Sliders** icon (or right-click the Tray / Menu Bar icon → **Settings**).
2. **Connect your stuff:**
   - **Sources:** Add existing `.md` files, folders, or create a daily **Routine** (starter templates are in [`assets/templates/`](assets/templates/)).
   - **Calendars:** Paste your Google, Apple iCloud, Outlook, Yandex, or `.ics` / CalDAV link and click **Test connection**.
3. **Make it yours (`Appearance`):** Choose a glass preset, blend in a custom background image if you want, tune blur and Molasses hover, and drag it wherever it feels right.

<div align="center">
<img src="docs/screenshots/settings_appearance.png" width="580" alt="GlassAgenda Live Settings" />
</div>

---

## Simple Markdown Format

Full guide: **[MARKUP_GUIDE_EN.md](MARKUP_GUIDE_EN.md)** · **[Русский](MARKUP_GUIDE.md)**

```markdown
## Today

### Work
- [ ] 🔴 Reply to design partner @today 16:00
- [/] 🟠 Ship v1.1 release @30.12
  > Double-check downloads before sharing
  - [x] Polish screenshots
  - [ ] Post release link

## Someday
- [ ] ⚪ Plan summer trip

## Completed
- [x] Set up GlassAgenda
```

| What you want | How to write it |
|---|---|
| Task status | `- [ ]` To do · `- [/]` In progress · `- [x]` Done · `- [-]` Cancelled |
| Priority | `🔴` / `!1` Urgent · `🟠` / `!2` High · `🟡` / `!3` Normal · `⚪` / `!4` Low |
| Dates & times | `@today`, `@tomorrow`, `@mon..@sun`, `@30.12`, `@today 15:00` (Russian dates work too) |
| Sub-steps & notes | Indent child checkboxes for steps; indent `> note` for notes; URLs become clickable |

### Handy Gestures & Shortcuts
- **Hover / click calendar icon** — peek or pin calendar & day schedule (`Esc` to return)
- **`Ctrl + Alt + Space`** — add a task from anywhere · **`Ctrl + F`** — search · **`Ctrl + N`** — new task
- **Click a multi-step task** — expand its steps · **Double-click a simple task** — open in Obsidian / editor
- **Hold `Alt` while dragging** — move freely without snapping · **Right-click a routine header** — reset checkmarks anytime

---

## Download

Grab the ready-to-run app from **[GitHub Releases](../../releases)**:
- **Windows 10 / 11:** Download **`GlassAgenda.exe`** and run it straight away (or grab `GlassAgenda-Windows.zip` for faster startup).
- **macOS:** Unzip **`GlassAgenda-macOS-arm64.zip`**, drag **`GlassAgenda.app`** into Applications, and open (first launch: right-click → *Open*).

<details>
<summary>Run from source or build locally (for developers)</summary>

**Windows (PowerShell):**
```powershell
git clone https://github.com/RR-9-7/GlassAgenda.git
cd GlassAgenda
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

**macOS (Terminal):**
```bash
git clone https://github.com/RR-9-7/GlassAgenda.git
cd GlassAgenda
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 run.py
```

- **Build Windows `.exe`:** `.\build_exe.bat`
- **Build macOS `.app`:** `chmod +x build_macos.sh && ./build_macos.sh`
- **Run tests:** `pytest -v`

Settings are saved locally in `~/.glass_agenda/config.json`. Your Markdown files are only touched when you check off a task, add a task/step, or reset a routine.

</details>

---

## License

MIT License — [LICENSE](LICENSE).
