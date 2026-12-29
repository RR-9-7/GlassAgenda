# GlassAgenda — Task System & Markdown Specification

GlassAgenda reads plain `.md` files (Obsidian-compatible, with zero strict filename requirements) and surfaces your tasks as a single prioritized, frosted-glass desktop agenda.

---

## 1. Architecture: 1 File = 1 Sphere or Project

Connect any `.md` files (or project folders) in **Settings → Sources**. Each file represents a life sphere or major project:

- `Life.md` — personal, health, admin, errands
- `Projects.md` — content, clients, product work
- `Work.md` — operations, launches, marketing

Inside each file, organize by **Urgency Horizons** (`##`) and **Categories** (`###`):

```markdown
---
source: Projects
color: "#A6B9D8"
---

## Today (Urgent)

### Clients
- [ ] 🔴 Prepare training & nutrition plan @today

## In Progress (Multi-step Projects)

### Media
- [/] 🟠 Story portfolio video @30.12
  > Keep intro punchy under 5 seconds
  - [x] Enhance photos
  - [ ] Write copy
  - [ ] Record voiceover
  - [ ] Edit & publish

## Someday (Backlog)

### Ideas
- [ ] ⚪ Build client web dashboard
```

---

## 2. Syntax Cheat Sheet

### Task Status
| Syntax | Meaning | Widget Behavior |
|---|---|---|
| `- [ ]` | To do | Active task |
| `- [/]` | **In Progress** | Highlighted and pinned near the top of Focus |
| `- [x]` | Completed | Leaves active queue (clickable directly on desktop with Undo) |
| `- [-]` | Cancelled | Hidden from queue |

### Priority (anywhere on the line)
| Emoji | Code | Level |
|---|---|---|
| `🔴` or `🔺` | `!1` | **P1 — Urgent / Critical** |
| `🟠` or `⏫` | `!2` | **P2 — High** |
| `🟡` or `🔼` | `!3` | **P3 — Medium** (default in Today) |
| `⚪` / `🟢` / `🔽` | `!4` | **P4 — Low** (default in Someday) |

*(Obsidian highlight syntax `==🔴Text==` is also supported.)*

### Dates & Times
- Relative words: `@today`, `@tomorrow`, `@dayafter` (or Russian `@сегодня`, `@завтра`, `@послезавтра`)
- Weekdays: `@mon`, `@tue`, `@wed`, `@thu`, `@fri`, `@sat`, `@sun` (or `@пн..@вс`)
- Short dates: `@30.12` (year rolls over automatically across New Year)
- Full dates: `@2026-12-30`, `@30.12.2026`, or Obsidian Tasks `📅 2026-12-30`
- Optional time: `@today 15:00`, `@30.12 18:30`, or `⏰ 14:30`

### Multi-Step Projects ("Step Rule")
Any task with nested checkboxes (2 or 4 spaces / Tab) becomes a collapsible **dropdown project row** showing completion count (`2/7`), a hairline progress bar, and interactive nested steps directly on your desktop. If any nested step is due `@today` or marked `[/]`, the parent project automatically rises into **Focus**.

### Notes, Links & Tags
- Add context below any task using `  > Note text` — visible when expanding the row.
- Any `https://...` URL in a task or note becomes a clickable link.
- Inline `#tags` are parsed cleanly and searchable via `Ctrl+F`.
