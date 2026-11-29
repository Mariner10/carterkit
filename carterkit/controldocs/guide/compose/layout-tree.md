---
id: layout-tree
title: The layout tree
answers: ["how is a layout put together", "what goes at the top of a layout", "how do tabs, grids and groups nest", "do positions inside a group count from the tab", "what ids should controls have", "what does a whole layout look like"]
words: [layout, tab, grid, cell, position, span, control, group]
see: [grid-and-sizes, groups, containers, colour-map]
---
# The layout tree

What a layout is made of, from the top of the file down to a control inside a group, and the few keys at each level
that decide how it looks.

## In short

```text
layout                 name, headerTitle, accentColor, appearance, theme
└── tabs[]             title, icon, grid {columns, rows}
    └── children[]     controls, each at a position [row, col] with a span [rows, cols]
        └── group      a control that is a card with its own grid
            └── children[]   controls placed on the group's grid (and groups, one level more at most)
```

Two other places hold groups: containers (a carousel's or accordion's panels, a list's row template; see
[[containers]]) and an expanded group (see [[groups]]).

## How it works

**The top of the file** carries the name and the look:

- `name`: what the app's list of layouts shows.
- `headerTitle`: the title above every tab. The house style is `WORD · QUALIFIER` in capitals, 14 to 18 characters.
- `theme`: every colour the controls draw, with the one accent as `theme.accentColor` (see [[colour-map]]). Start
  the theme from a pack (see [[packs]]). The top-level `accentColor` only tints the layout's card in the app's
  library and switcher; set it to the same colour.
- `appearance`: pin `{"colorScheme": "dark"}` (or light) when the theme only has one set of colours; leave it out
  only when the theme sets both `light` and `dark`.

[[layout-config]] lists every top-level key, including the hub connection, sources, derive and alerts.

**A tab** is one page with its own grid: `grid` says how many columns (4 on a phone) and rows (at most 10 on iPhone)
it has, `icon` is an SF Symbol name for the tab bar. Give each tab one job; two to five tabs (see [[tabs-and-header]]).

**A control** sits on its tab's grid at `position: [row, col]`, counted from 0 at the top left, covering
`span: [rows, cols]`. Two controls never share a cell. [[grid-and-sizes]] says how big each control should be.

**A group** is a control with `"type": "group"`: one card, with its own `grid` and its own `children`. Positions
inside a group count from the group's top left, not the tab's. The group's `span` on the tab and its own grid are
separate: a group 3 rows tall can hold a 2-row grid. See [[groups]].

**Ids** are unique across the whole layout and stable: the hub, `derive`, visibility rules and the connector's
`change_layout` all address controls by id. Give them a short prefix per layout and a word for the thing
(`gh-soil`, `gh-air`), never `control1`.

## Examples

### A whole layout, read top to bottom

A greenhouse: the soil moisture large at the top, three air readings in one group, the vent mode to choose, and a
second tab for the week.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
  // the name in the app's list of layouts
  "name": "Greenhouse",
  // the title above every tab: WORD · QUALIFIER in capitals, 14 to 18 characters
  "headerTitle": "GREENHOUSE · NOW",
  "version": 1,
  // tints this layout's card in the app's library; theme.accentColor colours the controls
  "accentColor": "#5CFFC1",
  // pinned to dark, so the theme needs only dark colours
  "appearance": {"colorScheme": "dark"},
  // the nordic-aurora theme pack's colours, copied in; colour-map says where each one shows
  "theme": {
    // the one accent every control draws with
    "accentColor": "#5CFFC1",
    "cornerRadius": 18,
    "fontDesign": "rounded",
    "borderWidth": 1,
    "controlPadding": 10,
    "cardPadding": 12,
    "blurEnabled": true,
    "tabBarTint": "#5CFFC1",
    "dark": {"pageBackground": "#0B2233", "pageBackgroundGradient": ["#050B14", "#0B2233", "#0E3B3A"], "surfacePrimary": "#FFFFFF14", "surfaceSecondary": "#FFFFFF0A", "borderColor": "#FFFFFF1F", "foregroundColor": "#E6FFF5", "secondaryColor": "#E6FFF599", "tertiaryColor": "#E6FFF54D"},
    "segmented": {"trackColor": "#FFFFFF12", "selectedColor": "#5CFFC1", "textColor": "#E6FFF599", "selectedTextColor": "#04121A"}
  },
  // two tabs, one job each: what is happening now, and the week
  "tabs": [
    // a tab: its own grid of 4 columns and 10 rows, the most an iPhone shows
    {"title": "Now", "icon": "leaf.fill", "grid": {"columns": 4, "rows": 10}, "children": [
      // the one large control on the tab, 4 rows by the full width, at the top; defaultValue makes it read before data
      {"type": "gauge", "id": "gh-soil", "position": [0, 0], "span": [4, 4], "label": "Soil moisture", "unit": "%", "min": 0, "max": 100, "defaultValue": 62, "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "soil"}]},
      // a group: one card with its own grid (3 columns, 2 rows); positions inside it count from the group
      {"type": "group", "id": "gh-air", "position": [4, 0], "span": [3, 4], "label": "Air", "grid": {"columns": 3, "rows": 2}, "children": [
        // three readings about the air, the same size so they compare at a glance
        {"type": "statTile", "id": "gh-temp", "position": [0, 0], "span": [2, 1], "label": "Inside, °C", "formatValue": "decimal:1", "defaultValue": [21.0, 21.4, 22.1, 22.8, 23.1], "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "temp_c"}]},
        {"type": "statTile", "id": "gh-hum", "position": [0, 1], "span": [2, 1], "label": "Humidity", "unit": "%", "formatValue": "decimal:0", "defaultValue": [58, 60, 61, 63, 64], "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "humidity"}]},
        {"type": "statTile", "id": "gh-co2", "position": [0, 2], "span": [2, 1], "label": "CO₂", "unit": "ppm", "formatValue": "decimal:0", "defaultValue": [420, 455, 480, 510, 530], "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "co2"}]}
      ]},
      // 2 rows tall because its label sits above it; its action sends the choice to the hub
      {"type": "segmentedControl", "id": "gh-vents", "position": [7, 0], "span": [2, 4], "label": "Vents", "options": ["auto", "open", "closed"], "optionLabels": ["Auto", "Open", "Closed"], "defaultValue": "auto", "action": {"method": "meshsocket", "mode": "broadcast", "event": "broadcast_request", "payload": {"msg_type": "vents", "mode": "{{value}}"}}, "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "vents"}]}
    ]},
    // the history gets its own tab
    {"title": "Week", "icon": "chart.xyaxis.line", "grid": {"columns": 4, "rows": 10}, "children": [
      // one series over the week, as a line
      {"type": "chart", "id": "gh-week", "position": [0, 0], "span": [4, 4], "label": "Soil moisture this week, %", "chartConfig": {"smooth": true, "showGrid": false, "lineWidth": 2}, "defaultValue": {"categories": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "series": [{"name": "Soil", "type": "line", "values": [70, 64, 58, 75, 69, 63, 62]}]}, "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "soil_week"}]},
      // a badge with a word; its colours are information (running, idle, fault), not decoration
      {"type": "statusLight", "id": "gh-pump", "position": [4, 0], "span": [2, 2], "label": "Pump", "style": "badge", "statusColors": {"running": "#5CFFC1", "idle": "#E6FFF566", "fault": "#FF6B6B"}, "defaultValue": "idle", "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "pump"}]}
    ]}
  ]
}
```

The same layout without the notes, ready to use:

```json
{
  "name": "Greenhouse",
  "headerTitle": "GREENHOUSE · NOW",
  "version": 1,
  "accentColor": "#5CFFC1",
  "appearance": {"colorScheme": "dark"},
  "theme": {
    "accentColor": "#5CFFC1",
    "cornerRadius": 18,
    "fontDesign": "rounded",
    "borderWidth": 1,
    "controlPadding": 10,
    "cardPadding": 12,
    "blurEnabled": true,
    "tabBarTint": "#5CFFC1",
    "dark": {"pageBackground": "#0B2233", "pageBackgroundGradient": ["#050B14", "#0B2233", "#0E3B3A"], "surfacePrimary": "#FFFFFF14", "surfaceSecondary": "#FFFFFF0A", "borderColor": "#FFFFFF1F", "foregroundColor": "#E6FFF5", "secondaryColor": "#E6FFF599", "tertiaryColor": "#E6FFF54D"},
    "segmented": {"trackColor": "#FFFFFF12", "selectedColor": "#5CFFC1", "textColor": "#E6FFF599", "selectedTextColor": "#04121A"}
  },
  "tabs": [
    {"title": "Now", "icon": "leaf.fill", "grid": {"columns": 4, "rows": 10}, "children": [
      {"type": "gauge", "id": "gh-soil", "position": [0, 0], "span": [4, 4], "label": "Soil moisture", "unit": "%", "min": 0, "max": 100, "defaultValue": 62, "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "soil"}]},
      {"type": "group", "id": "gh-air", "position": [4, 0], "span": [3, 4], "label": "Air", "grid": {"columns": 3, "rows": 2}, "children": [
        {"type": "statTile", "id": "gh-temp", "position": [0, 0], "span": [2, 1], "label": "Inside, °C", "formatValue": "decimal:1", "defaultValue": [21.0, 21.4, 22.1, 22.8, 23.1], "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "temp_c"}]},
        {"type": "statTile", "id": "gh-hum", "position": [0, 1], "span": [2, 1], "label": "Humidity", "unit": "%", "formatValue": "decimal:0", "defaultValue": [58, 60, 61, 63, 64], "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "humidity"}]},
        {"type": "statTile", "id": "gh-co2", "position": [0, 2], "span": [2, 1], "label": "CO₂", "unit": "ppm", "formatValue": "decimal:0", "defaultValue": [420, 455, 480, 510, 530], "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "co2"}]}
      ]},
      {"type": "segmentedControl", "id": "gh-vents", "position": [7, 0], "span": [2, 4], "label": "Vents", "options": ["auto", "open", "closed"], "optionLabels": ["Auto", "Open", "Closed"], "defaultValue": "auto", "action": {"method": "meshsocket", "mode": "broadcast", "event": "broadcast_request", "payload": {"msg_type": "vents", "mode": "{{value}}"}}, "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "vents"}]}
    ]},
    {"title": "Week", "icon": "chart.xyaxis.line", "grid": {"columns": 4, "rows": 10}, "children": [
      {"type": "chart", "id": "gh-week", "position": [0, 0], "span": [4, 4], "label": "Soil moisture this week, %", "chartConfig": {"smooth": true, "showGrid": false, "lineWidth": 2}, "defaultValue": {"categories": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "series": [{"name": "Soil", "type": "line", "values": [70, 64, 58, 75, 69, 63, 62]}]}, "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "soil_week"}]},
      {"type": "statusLight", "id": "gh-pump", "position": [4, 0], "span": [2, 2], "label": "Pump", "style": "badge", "statusColors": {"running": "#5CFFC1", "idle": "#E6FFF566", "fault": "#FF6B6B"}, "defaultValue": "idle", "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "greenhouse"}, "valuePath": "pump"}]}
    ]}
  ]
}
```

Looks like: a dark teal page; on Now, a full-width gauge across the top four rows, a card titled Air with three
equal readings below it, and a three-way Vents switch at the bottom; on Week, a line chart across the top half and
a small Pump badge under it.

## Mistakes models make

- **Positions inside a group counted from the tab.** A child at `[4, 0]` inside a group whose grid has 2 rows is
  off the group's grid. Count from the group's own top left.
- **A group's grid copied from the tab** (4 × 10) for three readouts. Give the group the grid its content needs
  (3 × 2 here) and the span on the tab that fits that content.
- **Reused or meaningless ids** (`control1`, the same id on two tabs). The hub and later edits can't tell them apart.
- **Everything on one tab.** Eleven controls do not fit in 10 rows; split by job, not by control type.

## Field depth

- [[layout-config]]: every top-level key.
- [[grid-dimensions]]: the grid of a tab or a group.
- [[control-def]]: the keys every control has (`id`, `position`, `span`, `label`, `defaultValue`, `sync`, `action`).
- [[group-def]]: everything a group can do.

## Through the connector

`build_layout` takes a spec, not this JSON: `tabs` → `sections` → `parts`. Each tab in the spec becomes a tab; each
section becomes a header line (its `title`) followed by its parts on the tab's grid; each part becomes one control,
chosen by its `kind` (`readout`, `chart`, `toggle`, `slider`, ...; `get_catalog('parts')` lists them); a part can also name any control with `control` and set its
documented fields with `options`. The builder picks positions and spans. A spec section does not make a group card: to put controls in one card, add a group with
`change_layout` `{op:'add_part', tab:'Now', part:{kind:'group', label:'Air', span:[3, 4], grid:{columns:3, rows:2},
children:[...]}}`, or add parts into an existing group with `{op:'add_part', into:'<group id>', part:{...}}`. Change a
tab's icon with `{op:'set_tab', ...}` and the header title with `{op:'set_layout', field:'headerTitle', value:'...'}`.
