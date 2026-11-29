---
id: plan-and-keep-records
title: Plan and keep records
answers: ["how do I make a booking or schedule layout", "show tasks on a timeline", "keep a log of money or stays", "which control for a calendar of who is where", "how do I show a number worked out from others", "how many tabs for a planner", "list of arrivals or appointments", "totals and trends for the month"]
words: [layout, tab, control, group, card, static group, hub, accent, theme pack, pattern]
see: [start, tabs-and-header, groups, containers, data, readouts, charts, inputs, themes, house-rules, patterns]
tour: guest-house
---
# Plan and keep records

A planning layout is for something that happens over days and leaves a trail: stays at a guest house, appointments,
a rota, a month's takings. It is for the one person who runs it and needs three answers: what is coming, what needs
doing today, and how it is going over time. The records sit beside the plan so neither goes stale.

## In short

- Three tabs, by question: **Week** (what is happening now), **Arrivals** (what comes next, in detail), **Money** (how it went).
- The large control is a timeline (`gantt`) of the plan, with today marked, on the first tab.
- The controls that fit: a timeline, stat tiles for the few numbers that matter, status lights for states, a list for
  what comes next, a flip card for two sides of one thing, and charts for records.
- Look: a calm, paper-like theme pack with one accent for what you can tap. Each thing planned keeps its own colour on every tab.
- Numbers the hub sends raw can be worked out by the layout (`derive`), such as nights booked into a percentage.

<!-- generated:checklist -->
**Before you answer, check these.** They are the mistakes models still make with this guide (paths are inside
the guide folder):

- **Opens:** the top of the layout has `name`, `"version": 1` and `tabs`; without them the app won't open it.
- **Row first:** `position` is `[row, col]` and `span` is `[rows, cols]`, the opposite of x, y. A control in the
  right half of the third row is `"position": [2, 2], "span": [1, 2]`.
- **Inside the grid:** col + span cols is at most the grid's columns: 4 on a tab, the group's own `grid.columns`
  inside a group. Nothing starts below the last row.
- **Rows:** on every tab, add up the spans down each column: 10 rows at most on iPhone.
- **Labelled inputs:** with a label, a `toggle` (switch look), `stepper`, `picker`, `statusLight`, compact
  `datePicker`, `segmentedControl` or flat `slider` spans 2 rows: the label sits above it.
- **Before data:** every list, chart, log, map and stat tile has a `defaultValue` (shapes that work: "Seeds that
  work" in `compose/data.md`).
- **Restyle:** keep every tab, `position` and `span` as they are; a restyle changes `theme` and `appearance`, not the
  grid.
- **Labels:** every control has a `label` (set `hideLabel` when the options already say it all).
- **One accent:** set `theme.accentColor` once and leave `tint` off. A control may take a status colour that
  means something (a red Stop, an amber Hold, a green Go), or its item's own colour noted in `extensions`
  (`look/house-rules.md`); never two ordinary accents.
<!-- /generated:checklist -->

## How it works

### Tab plan

- **Week.** The plan on a timeline, the two numbers that matter now, and a card of states with the one job to do.
- **Arrivals.** The next event in detail (a flip card: what you need to know, what they need to know), the choices
  that only matter once, and the week's list in order.
- **Money.** The record: a chart of takings against last year, a donut of where they came from, and the latest feedback.
- Add a fourth tab only for a form that enters new records (see [[tabs-by-task]]). Never put records above the plan.

### Controls that fit

| You need | Use |
|---|---|
| Tasks or stays laid over dates | `gantt`, today marked, one colour per room or person (see [[charts]]) |
| One number that matters now | `statTile`, a large number with its trend (see [[readouts]]) |
| A number worked out from others | `statTile` fed by `derive` in the layout |
| A state you only read | `statusLight` badge, one per thing, in a group |
| A job to tick off | `button`, outlined, beside the thing it finishes (see [[buttons]]) |
| What comes next, in order | `list`, dense rows, a tap opens the entry |
| Two sides of one thing | `flipCard` (see [[containers]]) |
| A choice made once, a time to set | `picker` as a menu, `datePicker` compact (see [[inputs]]) |
| A change over weeks, parts of a whole | `chart` bars and a line, `pieChart` donut |

Wiring: one channel per tab (`house`, `arrivals`, `money`) keeps the hub's messages easy to read, and `derive` turns
a raw count into a share without another message.

### Key arrangements

Two stat tiles of the same size, side by side, so they compare at a glance.

```json
[
  {"type": "statTile", "id": "gh-nights", "position": [4, 0], "span": [2, 2], "label": "Nights booked of 21",
   "formatValue": "decimal:0", "valueSize": 40, "statTileConfig": {"reference": 16},
   "defaultValue": [13, 15, 14, 17, 16, 18]},
  {"type": "statTile", "id": "gh-occ", "position": [4, 2], "span": [2, 2], "label": "Rooms filled", "unit": "%",
   "formatValue": "decimal:0", "valueSize": 40,
   "statTileConfig": {"showSparkline": false,
                      "thresholds": [{"limit": 50, "color": "#8C8478"}, {"limit": 80, "color": "#C2922F"},
                                     {"limit": 101, "color": "#4E7D5B"}]},
   "defaultValue": 86}
]
```

Looks like: two big numbers, the first with its six-week trend behind it, the second turning grey, amber or green as the house fills.

A card of room states, with the one job beside the room it belongs to.

```json
{"type": "group", "id": "gh-keeping", "position": [6, 0], "span": [4, 4], "label": "Housekeeping",
 "grid": {"columns": 4, "rows": 3},
 "children": [
   {"type": "statusLight", "id": "gh-moss", "position": [0, 0], "span": [1, 2], "label": "Moss room", "style": "badge",
    "statusColors": {"ready": "#4E7D5B", "to clean": "#C2922F", "guests in": "#2B262280"}, "defaultValue": "to clean"},
   {"type": "button", "id": "gh-moss-done", "position": [0, 2], "span": [1, 2], "label": "Moss is clean",
    "icon": "checkmark", "style": "outlined"}]}
```

Looks like: one card titled Housekeeping; the room's amber badge on the left, a "Moss is clean" button on the right.

A timeline of stays, one colour per room.

```json
{"type": "gantt", "id": "gh-stays", "position": [1, 0], "span": [3, 4], "label": "Stays, 14 to 23 November",
 "ganttConfig": {"showProgress": false, "showToday": true, "rowHeight": 20, "showGrid": false},
 "defaultValue": {"tasks": [
   {"name": "Okafor", "start": "2026-11-14", "end": "2026-11-17", "color": "#8A5A3C", "progress": 0.0},
   {"name": "Haddad", "start": "2026-11-16", "end": "2026-11-19", "color": "#5E7A4A", "progress": 0.0}]}}
```

Looks like: a bar per stay on a shared date line, each room in its own colour, with a mark for today.

### A tour of Guest House

<!-- generated:tour:guest-house:0 -->
Bare file: `docs/samples-draft/guest-house.json`, tab 1 of 3 (Week); the tour leaves out wiring (`sync`, `action`) and iPad placements. The layout's own note: Kyoto washi: ink on paper, serif type, a slow drift of paper fibre, and one vermilion for what you can tap. Each room keeps its own colour on every tab. Tabs: the week, the arrivals, the money.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
  "title": "Week",
  "icon": "calendar",
  "grid": {"columns": 4, "rows": 10},
  "children": [
    {
      // A headline that says the week in one line: rooms, arrivals and the next deadline. Fed by the hub so it is never stale.
      "type": "label",
      "id": "gh-title",
      "position": [0, 0],
      "span": [1, 3],
      "text": "This week · 3 rooms",
      "subtitle": "Two arrivals · Moss by 15:00",
      "style": "headline"
    },
    {
      // A key that breathes slowly and wiggles when a guest lets themselves in: the moment a host waits for. A symbol, not a status light, because it is an event, not a state.
      "type": "symbol",
      "id": "gh-key",
      "position": [0, 3],
      "span": [1, 1],
      "label": "Front door",
      "hideLabel": true,
      "systemName": "key.fill",
      "tint": "#B7282E",
      "hideBackground": true,
      "symbolConfig": {
        "renderingMode": "hierarchical",
        "effect": "breathe",
        "loop": "continuous",
        "speed": 0.4,
        "triggers": [{"event": "broadcast", "filter": {"msg_type": "door", "event": "unlocked"}, "effect": "wiggle"}]
      },
      "defaultValue": "key.fill"
    },
    {
      // Stays are tasks laid over time, so a timeline shows who overlaps and where the gaps are. Each room keeps its own colour here and in the money tab; today is marked.
      "type": "gantt",
      "id": "gh-stays",
      "position": [1, 0],
      "span": [3, 4],
      "label": "Stays, 14 to 23 November",
      "ganttConfig": {
        "showProgress": false,
        "showToday": true,
        "rowHeight": 20,
        "barCornerRadius": 4,
        "showGrid": false,
        "taskAction": {
          "method": "meshsocket",
          "mode": "send",
          "event": "route_msg_noreply",
          "payload": {"target_name": "guest-house", "type": "open_stay", "payload": {"stay": "{{value}}"}}
        }
      },
      "defaultValue": {
        "tasks": [
          {"name": "Okafor", "start": "2026-11-14", "end": "2026-11-17", "color": "#8A5A3C", "progress": 0.0},
          {
            "name": "Lindqvist",
            "start": "2026-11-18",
            "end": "2026-11-21",
            "color": "#8A5A3C",
            "progress": 0.0
          },
          {"name": "Haddad", "start": "2026-11-16", "end": "2026-11-19", "color": "#5E7A4A", "progress": 0.0},
          {"name": "Brennan", "start": "2026-11-20", "end": "2026-11-23", "color": "#5E7A4A", "progress": 0.0},
          {"name": "Silva", "start": "2026-11-15", "end": "2026-11-18", "color": "#C2922F", "progress": 0.0},
          {"name": "Moreau", "start": "2026-11-19", "end": "2026-11-22", "color": "#C2922F", "progress": 0.0}
        ]
      }
    },
    {
      // One number that matters now, with six weeks behind it. Same size as Rooms filled beside it so the two compare at a glance; ink, not a status colour, because it is a count.
      "type": "statTile",
      "id": "gh-nights",
      "position": [4, 0],
      "span": [2, 2],
      "label": "Nights booked of 21",
      "formatValue": "decimal:0",
      "tint": "#2B2622",
      "valueSize": 40,
      "animation": "smooth",
      "statTileConfig": {"reference": 16},
      "defaultValue": [13, 15, 14] // first 3 of 6
    },
    {
      // The same nights as a share of the house, worked out by the layout from the hub's count. It turns grey, amber or green at set limits, so a quiet week shows without reading the number.
      "type": "statTile",
      "id": "gh-occ",
      "position": [4, 2],
      "span": [2, 2],
      "label": "Rooms filled",
      "unit": "%",
      "formatValue": "decimal:0",
      "valueSize": 40,
      "animation": "smooth",
      "statTileConfig": {
        "showSparkline": false,
        "thresholds": [
          {"limit": 50, "color": "#8C8478"},
          {"limit": 80, "color": "#C2922F"},
          {"limit": 101, "color": "#4E7D5B"}
        ]
      },
      "defaultValue": 86
    },
    {
      // One card for the three rooms, because housekeeping is one job done room by room. Static, since the rooms never change, and it pulses inward when a cleaner reports.
      "type": "group",
      "id": "gh-keeping",
      "position": [6, 0],
      "span": [4, 4],
      "label": "Housekeeping",
      "pulse": {
        "event": "broadcast",
        "filter": {"msg_type": "housekeeping"},
        "direction": "inward",
        "color": "#B7282E",
        "spread": 0.1,
        "duration": 1.1,
        "curve": "gentle"
      },
      "grid": {"columns": 4, "rows": 3},
      "children": [
        {
          // A room's state is one word, so a badge. Each state has its own colour (ready green, to clean amber, cleaning blue, guests in dim).
          "type": "statusLight",
          "id": "gh-cedar",
          "position": [0, 0],
          "span": [1, 2],
          "label": "Cedar room",
          "style": "badge",
          "glow": 0.3,
          "statusColors": {
            "ready": "#4E7D5B",
            "to clean": "#C2922F",
            "cleaning": "#3F6E8C",
            "guests in": "#2B262280",
            "closed": "#8C8478"
          },
          "defaultValue": "guests in"
        },
        {
          // A short caption for a room in use: who is there and until when. Text, not a control, because nothing here can be changed.
          "type": "label",
          "id": "gh-cedar-note",
          "position": [0, 2],
          "span": [1, 2],
          "text": "Okafor out Tuesday, 10:00",
          "style": "caption",
          "lines": 2
        },
        {
          // A room's state is one word, so a badge. Each state has its own colour (ready green, to clean amber, cleaning blue, guests in dim).
          "type": "statusLight",
          "id": "gh-moss",
          "position": [1, 0],
          "span": [1, 2],
          "label": "Moss room",
          "style": "badge",
          "glow": 0.3,
          "statusColors": {
            "ready": "#4E7D5B",
            "to clean": "#C2922F",
            "cleaning": "#3F6E8C",
            "guests in": "#2B262280",
            "closed": "#8C8478"
          },
          "defaultValue": "to clean"
        },
        {
          // The one job left before the next guest, one tap, beside the room it belongs to. Outlined in vermilion, the colour of what you can tap.
          "type": "button",
          "id": "gh-moss-done",
          "position": [1, 2],
          "span": [1, 2],
          "label": "Moss is clean",
          "icon": "checkmark",
          "style": "outlined",
          "tint": "#B7282E"
        },
        {
          // A room's state is one word, so a badge. Each state has its own colour (ready green, to clean amber, cleaning blue, guests in dim).
          "type": "statusLight",
          "id": "gh-lantern",
          "position": [2, 0],
          "span": [1, 2],
          "label": "Lantern room",
          "style": "badge",
          "glow": 0.3,
          "statusColors": {
            "ready": "#4E7D5B",
            "to clean": "#C2922F",
            "cleaning": "#3F6E8C",
            "guests in": "#2B262280",
            "closed": "#8C8478"
          },
          "defaultValue": "guests in"
        },
        {
          // A short caption for a room in use: who is there and until when. Text, not a control, because nothing here can be changed.
          "type": "label",
          "id": "gh-lantern-note",
          "position": [2, 2],
          "span": [1, 2],
          "text": "Silva until Wednesday",
          "style": "caption",
          "lines": 2
        }
      ]
    }
  ]
}
```
<!-- /generated:tour:guest-house:0 -->

### Patterns

- [[tabs-by-task]]: what goes on which tab (live, schedule, history).
- [[spending-log]]: a record of money in and out.
- [[sleep-log-table]]: a history of days as a table with a chart.
- [[group-cards]]: one card for several states.

## Mistakes models make

- Putting the records first. The plan (what is coming) goes on the first tab; the money goes last.
- Using a plain list for stays. Anything with dates that overlap belongs on a timeline.
- Giving each tab its own colours. Keep each room or person one colour everywhere, and one accent for taps.
- A group card around a single control. A chart or timeline already draws its own card.
- Writing a derived number (a percentage) into the file. Let the layout work it out from the hub's count with `derive`.
- Making the two stat tiles different sizes, so they no longer compare at a glance.

## Through the connector

A spec for `build_layout` is tabs → sections → parts. A part has a `kind` (header, text, readout, toggle, slider,
stepper, picker, button, entry, log, chart, map, ring, list, link) and may add `control` (any control type) and
`options` (its documented fields). A section is a header line, not a group card; add a group with `change_layout`
`{op:'add_part', tab:'<title>', part:{kind:'group', ...}}`. A planning layout mostly uses `header`, `readout`,
`list`, `chart`, `picker` and `button`, with `control: "gantt"` for the timeline.
