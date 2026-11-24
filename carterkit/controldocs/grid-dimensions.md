---
type: grid-dimensions
depth: complete
label: Grid Dimensions
icon: square.grid.3x3
category: models
fields:
  - name: columns
    edit: scrub
    depth: surface
    min: 1
    max: 50
    step: 1
    type: number
    description: Number of columns the grid is divided into (required)
    summary: How many columns
    does: Divides the width of the tab or group into this many equal columns, 1 to 50.
  - name: rows
    min: 1
    max: 50
    step: 1
    type: number
    description: Number of rows the grid is divided into (required)
    summary: How many rows
    does: Divides the grid into this many rows, 1 to 50.
  - name: mode
    type: enum
    values: [{ value: grid, since: "2.0.1" }, { value: flow, since: "2.0.1" }]
    default: grid
    valueHelp: {"grid": "the true 2-D grid: each child takes a block of rows and columns", "flow": "the older layout that stacks children in row bands at their natural height"}
    description: "'grid' (2-D, default) or 'flow' (legacy row-banded)"
    summary: Grid or flow layout
    does: Chooses a true 2-D grid (the default) or the older flow layout that stacks children in row bands.
  - name: rowHeight
    min: 12
    max: 200
    step: 1
    type: number
    description: "Points per row-unit in 2-D mode (default 56). The word \"auto\" sizes each row to its content instead (a list itemTemplate grid: compact rows)"
    summary: How tall one row is
    does: Sets the points one row-unit takes in 2-D mode, default 56; auto makes each row as tall as its content needs.
  - name: spacing
    edit: scrub
    depth: hold
    under: columns
    unit: pt
    min: 0
    max: 32
    step: 1
    default: 8
    type: number
    description: "Points between neighbouring cells, across and down (default 8, the theme's grid gap). Shrinks and grows with the grid's scale"
    summary: The gap between controls
    does: "Sets the gap between the grid's cells, 0 to 32 points; 0 butts the controls together, and Default goes back to the theme's 8. A scaled grid's gaps shrink with its controls."
  - name: scale
    min: 0.3
    max: 1.5
    step: 0.05
    type: number
    description: "Size the grid's controls draw at: a number from 0.3 to 1.5 or \"auto\" (from the group's shape: the smaller of span rows / grid rows and span columns / grid columns, at most 1; rowHeight / 56 when a rowHeight is set); default 1. See group-def Scale"
    summary: Shrink or grow the controls
    does: "Draws this grid's controls proportionally smaller or larger, 0.3 to 1.5; auto follows the group's shape, so a 1 by 5 group holding a 3 by 15 grid draws them at a third."
  - name: reflow
    type: enum
    values: [{ value: auto, since: "2.0.1" }, { value: stretch, since: "2.0.1" }]
    default: auto
    valueHelp: {"auto": "landscape doubles the columns and re-packs the children", "stretch": "landscape keeps the portrait cells and makes them wider"}
    description: "Landscape policy for a tab's grid: 'auto' (default; columns double and children re-pack) or 'stretch' (keep the portrait cells, wider)"
    summary: How landscape re-packs the tab
    does: Auto doubles the columns and re-packs the children in landscape; stretch keeps the portrait cells and makes them wider.
  - name: scroll
    type: enum
    values: [none, horizontal]
    default: none
    valueHelp: {"none": "the children fit inside the columns", "horizontal": "the children run past the right edge and the group scrolls sideways"}
    since: "2.0.1"
    description: "'horizontal' lets the group hold more children than its columns and scroll them sideways; each child keeps its own span. 'vertical' is reserved"
    summary: Scroll the group sideways
    does: Lays the children out left to right past the right edge and scrolls the group sideways, instead of squeezing them into the columns.
  - name: snap
    type: enum
    values: [none, item, page]
    default: none
    valueHelp: {"none": "a scroll rests anywhere", "item": "a scroll rests on an item's start", "page": "a scroll advances one viewport at a time"}
    since: "2.0.1"
    description: "With scroll: 'none' (default), 'item' (rest on an item's start) or 'page' (advance one viewport)"
    summary: Where scrolling comes to rest
    does: Makes a scrolling group settle on an item start or advance a whole viewport at a time; none lets it rest anywhere.
  - name: peek
    min: 0
    max: 0.3
    step: 0.05
    type: number
    since: "2.0.1"
    description: "With scroll: the fraction of the viewport (0 to 0.3) the neighbouring item shows; default 0"
    summary: How much of the next item shows
    does: Insets a scrolling group so a sliver of the neighbouring item peeks in, 0 to 0.3 of its width.
  - name: edge
    type: enum
    values: [soft, none]
    valueHelp: {"soft": "items fade as they leave the group's bounds (the default when the group scrolls)", "none": "items are cut off at the bounds (the default otherwise)"}
    since: "2.0.1"
    description: "'soft' fades items as they leave the group's own bounds, 'none' cuts them off. Default soft when scroll is set, none otherwise"
    summary: Soft edges
    does: Softens items at the group's own edge instead of cutting them off; Reduce Motion fades only.
  - name: edgeSize
    min: 0
    max: 80
    step: 1
    unit: pt
    type: number
    since: "2.0.1"
    description: "With edge soft: the fade distance from the bound inward in points (default 28)"
    summary: How wide the soft edge is
    does: Sets how far in from the bound items start to fade, 0 to 80 points.
---

Every tab and every [[group-def|group]] lays its children out on a **grid** of
`columns` × `rows`. A child declares where it sits with `position: [row, col]`
and how many cells it covers with `span: [rowSpan, colSpan]` (see [[control-def]]).

```json
"grid": { "columns": 4, "rows": 6 }
```

## Modes

| `mode` | Layout | Best for |
|--------|--------|----------|
| `"grid"` *(default)* | **True 2-D.** Each child occupies a real `row × col` rectangle. Columns divide the width evenly; rows are a fixed `rowHeight` unit. A child can span **both** axes, so a tall control can sit **beside** two stacked shorter ones (masonry / L-shapes). | Dashboards and mixed screens — gauges, rings, inputs, maps together. |
| `"flow"` | **Legacy row-banded.** Children are grouped by their row index into horizontal bands; `colSpan` sets proportional width but heights are natural (or `controlHeight`). `rowSpan` is ignored. | Full-page content (a single `map` / `chat` / `cardList` filling the tab) and pure forms where natural heights read best. |

`mode` is optional — omit it for the default 2-D grid. Set `"flow"` to opt a tab
or group out.

```json
"grid": { "columns": 4, "rows": 8, "mode": "flow" }
```

## How spans map to size

| | 2-D (`"grid"`) | `"flow"` |
|--|----------------|----------|
| **`colSpan`** (width) | `colSpan / columns` of the row width | `colSpan / columns` of the row width |
| **`rowSpan`** (height) | `rowSpan × rowHeight` points | ignored — height is natural / `controlHeight` |

So in 2-D a 1×1 cell is genuinely small, and you make a control bigger by spanning
more cells. Visual controls scale all of their internals (stroke, glyph, font) to
the cell they're given — a small ring is tight and legible, a large ring is bold.

## `rowHeight`

The height of one row-unit, in points (2-D mode only; default **56**). One unit is
a comfortable input row, so:

- inputs (`slider`, `toggle`, `segmentedControl`, …) sit in **1 row**,
- a square control (`progressRing`, full `gauge`) wants **~3 rows** to read square,
- tall content (`map`, `list`, `graph`, `image`) spans **as many rows as you give it**.

```json
"grid": { "columns": 4, "rows": 10, "rowHeight": 64 }
```

### `rowHeight: "auto"`

Instead of a number, `"rowHeight": "auto"` makes every row as tall as the tallest
one-row child that starts in it needs (each child measured at its column width, capped
at two row-units). A taller multi-row child grows its last row to fit. Rows nothing
starts in take no height. Use it on a list `itemTemplate` grid so a one-row card (icon,
a label with a `subtitle`, a button) stays compact instead of using fixed 56-pt units:

```json
"itemTemplate": { "grid": { "columns": 4, "rows": 1, "rowHeight": "auto" }, "children": [ … ] }
```

## `spacing`

The gap between neighbouring cells, across and down, in points (default **8**, the theme's
grid gap). It applies to every grid: a tab, a [[group-def|group]], a container's page, a list
`itemTemplate` row and an expanded group. A child spanning several cells also covers the gaps
between them, so with the default a 2-row control is `2 × rowHeight + 8` tall (the `64n - 8`
rule in [[style-rules]]). `0` butts the controls together; a grid with a `scale` draws its gaps
at that scale too, so a miniature keeps its proportions.

```json
"grid": { "columns": 4, "rows": 6, "spacing": 12 }
```

## `scale`

`scale` draws the controls on this grid as proportional miniatures: fonts, padding, spacing,
corners, icons and control sizes shrink (or grow) together through the theme, and touch
targets stay 44 pt. A number is the factor (0.3 to 1.5). `"auto"` follows the group's shape:
the smaller of its span rows / grid rows and span columns / grid columns, at most 1, and each
row is that factor times the page's row. A group 1 × 5 on its page with a 3 × 15 grid draws at
1/3, so three 1 × 1 controls stack in its one row and each looks like a 1 × 1 outside at a third
of the size. A list row counts as one row cell. With a `rowHeight` number `"auto"` keeps
`rowHeight / 56`; with `rowHeight: "auto"` it is 1. A grid nested in a scaled grid scales with
it. Details and an example: [[group-def#Scale]].

```json
"grid": { "columns": 15, "rows": 3, "scale": "auto" }
```

## Scrolling a group sideways

`scroll: "horizontal"` makes a group hold more children than `columns` allows. `columns` is
then the **viewport**: one column is a share of the group's width, so a child with `span: [1, 1]`
is one viewport column wide wherever it sits. Children keep their own `position` and `span`; any
placed past the last column scroll into view. `snap` is `none` (default), `item` or `page`, and
`peek` (0 to 0.3) shows a sliver of the neighbour. With `edge` soft (the default for a scrolling
group) items soften at the group's own bounds, not the screen's; Reduce Motion fades only.
Pair it with `hideBackground: true` on the group for a strip that sits on the page.

```json
"grid": { "columns": 4, "rows": 1, "scroll": "horizontal", "snap": "item", "peek": 0.1, "edgeSize": 28 }
```

See `SampleLayouts/side-strip-demo.json`.

## Sizing a control

You usually don't set a height at all — in 2-D the cell (`rowSpan × rowHeight`)
*is* the height, and in flow shaped controls auto-size to their natural aspect.
`controlHeight` (see [[control-def]]) is an **override** for the rare case you want
an exact point height regardless of the grid.

## Example — a 2-D dashboard with an L-shape

```json
{
  "grid": { "columns": 4, "rows": 5 },
  "children": [
    { "type": "progressRing", "id": "cpu", "position": [0, 0], "span": [3, 2], "label": "CPU" },
    { "type": "gauge",        "id": "mem", "position": [0, 2], "span": [2, 2], "label": "Memory" },
    { "type": "statusLight",  "id": "net", "position": [2, 2], "span": [1, 2], "label": "Uplink" }
  ]
}
```

The CPU ring is a tall 2×2-plus block on the left; Memory and the Uplink light
stack to its right — placement that the flow renderer can't express.

## Landscape and iPad

A page picks its **presentation** from the size classes:

| Presentation | When | What renders |
|---|---|---|
| default | a phone held upright, a narrow iPad tile | each child's `position` / `span` — always exactly as authored |
| `landscape` | compact height (any iPhone on its side) | the tab re-packs (below), then any `landscape` variant |
| `regular` | regular width and height (iPad full screen or a wide tile) | the declared cells, then any `regular` variant |

**`reflow: "auto"`** (the default) makes landscape use the extra width for *more
of the dashboard* instead of stretched slabs: the tab's grid doubles its columns
(two portrait pages side by side) and every child is re-packed in reading order
(`row`, then `col`), spans kept, first free cell from the top-left. A child that
spanned the whole portrait width and has nothing to its right widens to the new
edge. **`reflow: "stretch"`** keeps the portrait cells, only wider — right for a
page that is one big map or list.

An author overrides one child per presentation with a variant — inline on the
child or in the document's `placements` section (see [[document-contract]]):

```json
"placements": {
  "map":  { "landscape": { "position": [0, 4], "span": [5, 4] } },
  "hint": { "landscape": { "hidden": true } },
  "ring": { "regular":   { "position": [1, 2], "span": [2, 2] } }
}
```

- A variant with `position` is placed exactly there (its `span`, else the default
  span). In landscape auto, its coordinates are in the doubled grid and the other
  children pack around it.
- `span` alone keeps the child's packed slot (landscape auto) or its declared
  position (stretch / `regular`) and changes its size.
- `hidden: true` leaves the child out of that presentation.
- Only a tab's own grid re-packs; groups and `mode: "flow"` grids keep their
  cells (variants on a group's children still apply, flow grids ignore them).
- The default presentation never reads a variant, so portrait is unchanged.

## Examples

### Compact list card with auto rows
Demonstrates `rowHeight: "auto"` with `scale: "auto"`: a one-row card whose rows size to their content.
```json
{ "grid": { "columns": 15, "rows": 3, "rowHeight": "auto", "scale": "auto" },
  "children": [
    { "type": "label", "id": "title", "position": [0, 0], "span": [1, 10], "label": "Water pump" },
    { "type": "button", "id": "go", "position": [0, 10], "span": [1, 5], "label": "Run" }
  ] }
```

### Roomier gaps on a card row
Demonstrates `spacing: 16`: the same three cards with twice the theme's gap between them.
```json
{ "grid": { "columns": 3, "rows": 2, "spacing": 16 },
  "children": [
    { "type": "statTile", "id": "in", "position": [0, 0], "span": [2, 1], "label": "Inside" },
    { "type": "statTile", "id": "out", "position": [0, 1], "span": [2, 1], "label": "Outside" },
    { "type": "statTile", "id": "hum", "position": [0, 2], "span": [2, 1], "label": "Humidity" }
  ] }
```

### Flow mode for a full-page map
Demonstrates `mode: "flow"`: children stack in row bands and `controlHeight` sets the height.
```json
{ "grid": { "columns": 4, "rows": 2, "mode": "flow" },
  "children": [
    { "type": "map", "id": "site", "position": [0, 0], "span": [1, 4], "controlHeight": 480 }
  ] }
```

### Landscape stretch with a taller row unit
Demonstrates `rowHeight: 64` and `reflow: "stretch"`: the portrait cells stay and only grow wider when the phone turns sideways.
```json
{ "grid": { "columns": 4, "rows": 6, "rowHeight": 64, "reflow": "stretch" },
  "children": [
    { "type": "map", "id": "area", "position": [0, 0], "span": [6, 4] }
  ] }
```

## Related
- [[control-def]] — `position`, `span`, `controlHeight`, `hideValue`, `hideBackground`
- [[group-def]] — a group has its own grid (and its own `mode`)
- [[layout-config]] — the top-level structure
