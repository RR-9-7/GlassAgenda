<div align="center">

<img src="assets/glass_agenda.png" width="84" alt="GlassAgenda icon" />

# GlassAgenda

**Apple-inspired, frosted-glass Markdown Agenda widget for Windows & macOS Desktop.**  
*Zero friction between your Obsidian vaults, Markdown task lists, and actually getting things done.*

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20%7C%20macOS-1e293b?style=flat-square)](#installation)
[![Python](https://img.shields.io/badge/Python-3.10%2B-334155?style=flat-square)](#run-from-source)
[![License: MIT](https://img.shields.io/badge/License-MIT-475569?style=flat-square)](LICENSE)
[![Obsidian](https://img.shields.io/badge/Obsidian-Compatible-64748b?style=flat-square)](MARKUP_GUIDE_EN.md)

**English** · [Русский](README_RU.md)

</div>

---

<div align="center">

| Liquid Glass (Seamless Idle on Desktop) | Obsidian Veil (Multi-Step Project & Molasses Hover) |
|:---:|:---:|
| <img src="docs/screenshots/widget_liquid_glass.png" width="420" alt="Liquid Glass preset" /> | <img src="docs/screenshots/widget_expanded.png" width="420" alt="Obsidian Veil preset" /> |

<br/>

<img src="docs/screenshots/crystal_calendar.png" width="840" alt="Crystal Calendar Popover with Event Dots & Daily Schedule" />

</div>

---

## Why GlassAgenda?

Digital task lists in Obsidian or Markdown folders often fail for one simple reason: **friction**. If you have to open an app, search for a note, and scan a wall of unstructured text, you stop looking at your tasks.

**GlassAgenda** embeds your `.md` task files from any number of vaults and project folders directly onto your desktop wallpaper as a fragile, minimalist frosted-glass widget — keeping every urgent task, multi-step mini-project, and daily routine effortlessly visible and interactive.

---

## Full Feature List

### Visual Craft & Native Desktop Integration
- **Zero-Artifact Live Frosted Glass & Custom Background Blending:** blurs your actual desktop wallpaper with customizable blur, subtle frosted grain, and a specular 1px glass rim — or lets you place **any custom background image** directly on the widget and smoothly blend it (`0–100%` opacity + `0–40 px` blur) with your live desktop wallpaper at 60 FPS.
- **Crystal Calendar Popover (Hover-Peek & Click-Pin) + Universal Calendar Hooks:** Hover the calendar icon next to today's date to peek (auto-closes on leave), or click to pin open. Every date shows exact colored event-count dots alongside a crisp chronological **Day Schedule** on the right, with built-in hooks for **Google Calendar**, **Apple iCloud & native macOS Calendar**, **Outlook / Office 365**, **Yandex Calendar**, **CalDAV** (Nextcloud, Fastmail, Proton), **Notion / `.ics` feeds**, and dated Markdown tasks.
- **Seamless Mode:** Sits flush on your wallpaper without floating window drop shadows. Toolbar icons, dropdown borders, and scrollbars fade out when your cursor leaves — leaving pure typography fused into your desktop.
- **"Molasses" Hover Physics:** Custom 60 FPS trajectory-following highlight that glides smoothly across list elements like warm molasses with zero layout jump/
- **6 Curated Glass Presets + Full Live Constructor:** Switch between minimalistic presets or tune every parameter live (blur radius, backdrop & rim colors/opacity, text/accent palette, corner radius, grid density, and even font).
- **Bundled Inter Variable Font:** Ships with official **Inter** (SIL OFL-1.1) for crisp Latin and Cyrillic typography out of the box.
- **True Desktop Layer + Magnetic Snap:**
  - **Windows 10/11:** stays under apps, survives `Win+D`, hidden from Taskbar & `Alt+Tab`, System Tray peek, global hotkey (`Ctrl+Alt+Space`), and Registry Autostart.
  - **Magnetic Grid Snap:** Gently snaps to screen edges and center lines while dragging (hold `Alt` for free placement), plus a one-click Position Lock.

### Productivity & Markdown Engine
- **Connect Any `.md` Files or Folders (No Forced Filenames):** Add individual Markdown files or entire project folders with auto-discovery. Every task automatically displays its source & category (`Product · Engineering`, `Life · Health`).
- **Dropdown-Driven Minimalist Navigation:** Clean single-row dropdowns for **Horizon** (`Focus / Upcoming / Later / All`), **Project filter**, and **Grouping** (`By project / Priority queue / By urgency`), plus collapsible section headers and instant search (`Ctrl+F`).
- **Multi-Step Projects ("Step Rule"):** Nested checkboxes render as collapsible dropdown cards with completion counters (`2/4`), hairline progress bars, clickable links, italic notes (`> ...`), and an inline `+ add step…` input. If any nested step is due today or marked `[/]`, the parent project rises into **Focus**.
- **Daily Routines with Scheduled Top-Pinning:** Mark any `.md` file as a **Daily Routine** with a time window (e.g., `22:00 – 02:00` with full overnight wrap-around support). When its window begins, the routine automatically rises to the very top of your widget with daily progress (`1/4`), can optionally hide outside its window, and cleanly resets all checkboxes `[x] → [ ]` every new logical day without wiping checkmarks mid-routine at midnight.
- **Two-Way Safe Sync + Auto-Archive to `## Completed` + Undo:**
  - Checking off a top-level task moves its entire block (including notes and substeps) to the bottom `## Completed` / `## Выполнено` section of your `.md` file (configurable toggle in Settings), while nested substeps and routines stay cleanly in place.
  - A 5-second **Undo** toast restores the exact file bit-for-bit on accidental clicks.
  - Live filesystem watcher reflects Obsidian / VS Code edits immediately.
- **Built-in Focus Timer (Pomodoro) & Global Quick Capture:** Click `▶` on any task to mark it `[/]` In Progress and run a minimal timer banner in the header. Press `Ctrl+Alt+Space` anywhere to capture tasks and multi-step chains into any connected file & section.
- **Bilingual Interface & Syntax (EN / RU):** Instant live language switcher in Settings, supporting both English and Russian date tokens (`@today`, `@tomorrow`, `@mon..@sun`, `@сегодня`, `@завтра`, `@пн..@вс`, `@30.12`, `📅 2026-12-30`).

---

## How to Use (3 Steps)

1. **Launch GlassAgenda** (from Releases or source). On first run, hover over the top-right corner of the widget and click the **Sliders** icon (or right-click the Tray / Menu Bar icon → **Settings**).
2. **Connect Your `.md` Files (`Settings → Sources`):**
   - Click **`+ File .md`** to attach any existing Markdown task list (or duplicate a starter template from [`assets/templates/`](assets/templates/)).
   - Click **`+ Routine`** to create or attach a daily routine checklist and set its active window (e.g. `22:00` to `02:00`).
   - Click **`+ Folder`** to auto-discover agenda files across a project folder.
3. **Customize Your Glass (`Settings → Appearance`):** Pick a preset (**Liquid Glass**, **Obsidian Veil**, etc.), dial in **Blur radius**, **Backdrop opacity**, **Molasses (`0–100%`)**, **Font**, and drag the widget anywhere onto your desktop.

<div align="center">
<img src="docs/screenshots/settings_appearance.png" width="580" alt="GlassAgenda Live Customization Settings" />
</div>

---

## Quick Markdown Syntax

Full guides: **[MARKUP_GUIDE_EN.md](MARKUP_GUIDE_EN.md)** · **[MARKUP_GUIDE.md (Русский)](MARKUP_GUIDE.md)** · Starter templates: [`assets/templates/`](assets/templates/)

```markdown
---
source: Product
color: "#A6B9D8"
---

## Today

### Engineering
- [ ] 🔴 Fix payment webhook retry bug @today 16:00 #backend
- [/] 🟠 Ship v1.0 release & docs @30.12
  > Double-check Windows & macOS release artifacts
  - [x] Write README & guides
  - [ ] Tag v1.0.0 on GitHub

## In Progress
- [ ] 🟡 Design onboarding tooltips @fri

## Someday
- [ ] ⚪ Explore Linux Wayland blur backend

## Completed
- [x] Initial prototype
```

| Feature | Syntax |
|---|---|
| Status | `- [ ]` Todo · `- [/]` In Progress · `- [x]` Done · `- [-]` Cancelled |
| Priority | `🔴` / `!1` Urgent · `🟠` / `!2` High · `🟡` / `!3` Medium · `⚪` / `!4` Low |
| Dates & Times | `@today`, `@tomorrow`, `@dayafter`, `@mon..@sun`, `@30.12`, `@2026-12-30`, `📅 2026-12-30`, `@today 15:00` |
| Multi-step | Indent child checkboxes by 2 or 4 spaces (or Tab) — arbitrary nesting supported |
| Context & Links | Indent `> Note text` beneath a task; any `https://...` URL becomes clickable |

---

## Controls & Shortcuts

| Action | Shortcut / Gesture |
|---|---|
| Global Quick Add (Windows) | `Ctrl + Alt + Space` (customizable) |
| New Task (when focused) | `Ctrl + N` or `+` button |
| Search tasks, projects, tags | `Ctrl + F` or Search icon |
| Reload `.md` files | `Ctrl + R` |
| Expand / collapse multi-step task | Single click on row |
| Open source `.md` (Obsidian / Editor) | Hover row → `↗` or double-click single task |
| Drag widget freely without snap | Hold `Alt` while dragging |
| Peek widget above open windows | Click System Tray / Menu Bar icon |
| Manual routine checkmark reset | Right-click routine section header |

---

## Installation

### Prebuilt Releases (Recommended)
Download the latest release from the **[GitHub Releases](../../releases)** page:
- **Windows 10 / 11:** Download standalone **`GlassAgenda.exe`** (single file, ready to run) or unzip `GlassAgenda-Windows.zip` for faster startup.
- **macOS (Apple Silicon):** Unzip `GlassAgenda-macOS.zip`, move **`GlassAgenda.app`** to `/Applications`, and open it (first launch: right-click → *Open* if unsigned).

### Run from Source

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

### Build Standalone Binaries Locally
- **Windows `.exe`:** run `.\build_exe.bat` → output in `dist\GlassAgenda\GlassAgenda.exe`
- **macOS `.app`:** run `chmod +x build_macos.sh && ./build_macos.sh` → output in `dist/GlassAgenda.app`

---

## Development & Tests

```bash
pytest -v
```

Configuration is stored locally at `~/.glass_agenda/config.json` and never modifies your Markdown files except when you explicitly toggle checkboxes, add tasks/steps, or trigger a daily routine reset.

---

## License

MIT License — see [LICENSE](LICENSE). Bundled **Inter** font is licensed under SIL Open Font License 1.1.
