---
id: watch-a-machine
title: Watch a machine
answers: ["how do I show a live reading", "what goes on the first tab of a monitor", "which control for one number that matters", "how do I show where power or flow goes", "how do I show a state like on, idle or fault", "how do I show a trend", "how do I colour a gauge by danger", "where do the settings go on a monitoring layout"]
words: [layout, tab, control, group, hub, value, accent, theme pack, note]
see: [readouts, inputs, charts, data, states, colour-map, type-and-numbers, tabs-and-header, themes, house-rules]
tour: solar-day
---
# Watch a machine

A layout to watch a machine is for something that runs on its own and that you only look in on: a solar system, a
pool pump, a generator, a printer, a greenhouse. It answers one question on the first look, "is it fine?", and keeps
the detail one tab away. It is for the owner who glances at the phone a dozen times a day and wants the answer
without reading.

## In short

- Three tabs: **Now** (what it is doing), the part you can change (the battery, the pump settings), and **Day**
  (how it has gone).
- One large control per tab: a flow or a gauge on the first two, a chart on the last.
- The controls that fit are readouts: stat tiles, gauges, status lights, charts, a flow diagram. Settings are few
  and sit on their own tab.
- A gauge or stat tile changes colour by range, so danger is seen before it is read.
- Look: calm and dark, one accent, and one colour per source or part used the same way on every tab.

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

- **Now** answers "is it fine?". A pair of stat tiles at one size (made against used), the flow between the parts,
  one status light for the state, and a headline in words ("Sunny until four").
- **The part that wears or can be set** gets its own tab: a large gauge, then the few switches and sliders that
  change its behaviour. Keep settings off the first tab, so nothing is changed by a glance that became a tap.
- **Day** (or Week) answers "how has it gone?": one chart over time, one split of the total, and the totals as chips.

A header line in words, such as "Sunny until four", sits at the top of the first tab. It says in plain terms what
no number can: when something will run out, finish or need you.

### Controls that fit

| You need | Use |
|---|---|
| One number that matters now, with its direction | a stat tile with a faint trend ([[readouts]]) |
| One reading with a safe and a danger range | a gauge with `segments` ([[readouts]]) |
| A state you only read (running, idle, fault) | a status light, large as a badge ([[readouts]]) |
| Where amounts come from and go to | a sankey ([[charts]]) |
| How a number moved over the day | a chart: an area for what was made, a line for what was used ([[charts]]) |
| Parts of a whole | a pie chart as a donut ([[charts]]) |
| A figure the hub does not send | a stat tile fed by a `derive` ([[data]]) |
| A mode or a switch | a segmented control, a toggle ([[inputs]]) |
| Several small facts about one thing | key value chips ([[readouts]]) |

### Key arrangements

A pair of stat tiles at the same size, so two numbers compare at a glance:

```json
[
  {"type": "statTile", "id": "m-made", "position": [1, 0], "span": [2, 2], "label": "Making", "unit": "kilowatts",
   "formatValue": "decimal:1", "tint": "#FFD93D", "defaultValue": [0.4, 1.2, 2.1, 3.0, 3.6, 4.2]},
  {"type": "statTile", "id": "m-used", "position": [1, 2], "span": [2, 2], "label": "Using", "unit": "kilowatts",
   "formatValue": "decimal:1", "tint": "#8FB8FF", "defaultValue": [0.6, 0.7, 1.9, 0.8, 0.9, 1.4]}
]
```

Looks like: two equal cards side by side, each with a large figure and a thin line of recent values below it.

A gauge whose colour says whether to worry:

```json
{"type": "gauge", "id": "m-level", "position": [0, 0], "span": [4, 3], "label": "Battery", "unit": "%",
 "min": 0, "max": 100, "gaugeStyle": "full", "arcAngle": 280,
 "segments": [{"limit": 20, "color": "#FF6B6B"}, {"limit": 50, "color": "#FFD93D"}, {"limit": 100, "color": "#5CFFC1"}],
 "defaultValue": 78}
```

Looks like: a large open ring, filled to 78 per cent in mint; it would turn yellow under 50 and red under 20.

A state you only read:

```json
{"type": "statusLight", "id": "m-grid", "position": [2, 2], "span": [2, 2], "label": "Grid", "style": "badge",
 "size": "large", "statusColors": {"selling": "#5CFFC1", "idle": "#E6FFF566", "buying": "#B28DFF"},
 "defaultValue": "selling"}
```

Looks like: a rounded badge reading "selling" in mint, with the label above it.

Keep a gauge or stat tile's colour for meaning. Red under a limit, yellow in the middle and mint above say whether
to worry; a decorative colour on the same control would hide that.

### A tour of Solar Day

<!-- generated:tour:solar-day:0 -->
Bare file: `docs/samples-draft/solar-day.json`, tab 1 of 3 (Now); the tour leaves out wiring (`sync`, `action`) and iPad placements. The layout's own note: Nordic-aurora pack pinned to dark, with mint as the one accent. Sun yellow, house blue, battery mint and grid violet name the source on every tab, so the flow, the curve and the donut read as one story. Now, Battery, Day.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
  "title": "Now",
  "icon": "sun.max.fill",
  "grid": {"columns": 4, "rows": 10},
  "children": [
    {
      // A symbol, not a readout: the sun breathing slowly says the page is live without competing with the numbers. Yellow because yellow means the sun on every tab.
      "type": "symbol",
      "id": "sd-sky",
      "position": [0, 0],
      "span": [1, 1],
      "label": "Sky",
      "hideLabel": true,
      "systemName": "sun.max.fill",
      "tint": "#FFD93D",
      "hideBackground": true,
      "glowRadius": 10,
      "symbolConfig": {"renderingMode": "hierarchical", "effect": "breathe", "loop": "continuous", "speed": 0.5},
      "defaultValue": "sun.max.fill"
    },
    {
      // The day's verdict in words, which a number cannot give: when the sun will run out and when the battery is full. Headline style so it reads before the figures.
      "type": "label",
      "id": "sd-title",
      "position": [0, 1],
      "span": [1, 3],
      "text": "Sunny until four",
      "subtitle": "Battery full by 15:40",
      "style": "headline"
    },
    {
      // One number that matters now, with a faint trend so you see the sun still climbing. Same size as Using beside it so the two compare at a glance; sun yellow on every tab.
      "type": "statTile",
      "id": "sd-solar",
      "position": [1, 0],
      "span": [2, 2],
      "label": "Making",
      "unit": "kilowatts",
      "formatValue": "decimal:1",
      "tint": "#FFD93D",
      "statTileConfig": {"reference": 3.9},
      "defaultValue": [0.4, 1.2, 2.1] // first 3 of 10
    },
    {
      // What the house draws, set against what the sun makes. House blue, trend inverted so a rise reads as worse. Equal size to Making: the pair is the whole question.
      "type": "statTile",
      "id": "sd-load",
      "position": [1, 2],
      "span": [2, 2],
      "label": "Using",
      "unit": "kilowatts",
      "formatValue": "decimal:1",
      "tint": "#8FB8FF",
      "statTileConfig": {"reference": 1.1, "invertDelta": true},
      "defaultValue": [0.6, 0.7, 1.9] // first 3 of 10
    },
    {
      // A sankey, because the question is where the sun's power goes, and the width of each flow answers it at once. Source colours match the stat tiles beside it, so one glance ties sun, house, battery and grid.
      "type": "sankey",
      "id": "sd-flow",
      "position": [3, 0],
      "span": [5, 4],
      "label": "Where the power goes now, kW",
      "formatValue": "decimal:1",
      "sankeyConfig": {
        "showValues": true,
        "nodeWidth": 12,
        "nodeSpacing": 14,
        "linkOpacity": 0.4,
        "cellCornerRadius": 4,
        "nodeAction": {
          "method": "meshsocket",
          "mode": "broadcast",
          "event": "broadcast_request",
          "payload": {"msg_type": "inspect_node", "node": "{{value}}"}
        }
      },
      "defaultValue": {
        "nodes": [
          {"name": "Sun", "color": "#FFD93D"},
          {"name": "House", "color": "#8FB8FF"},
          {"name": "Battery", "color": "#5CFFC1"},
          {"name": "Grid", "color": "#B28DFF"}
        ],
        "links": [
          {"source": "Sun", "target": "House", "value": 1.3},
          {"source": "Sun", "target": "Battery", "value": 2.2},
          {"source": "Sun", "target": "Grid", "value": 0.9}
        ]
      }
    },
    {
      // Worked out on the phone from Making and Using (a derive), since the hub only sends what it measures. Violet below zero means buying from the grid; no trend line, one figure.
      "type": "statTile",
      "id": "sd-spare",
      "position": [8, 0],
      "span": [2, 2],
      "label": "To spare",
      "unit": "kilowatts",
      "formatValue": "decimal:1",
      "statTileConfig": {
        "thresholds": [{"limit": 0, "color": "#B28DFF"}, {"limit": 100, "color": "#5CFFC1"}],
        "showSparkline": false
      },
      "defaultValue": 3.1
    },
    {
      // Grid state is a word (selling, idle, buying, outage), not a number, so a large badge status light rather than a stat tile. Violet matches the grid in the flow.
      "type": "statusLight",
      "id": "sd-grid",
      "position": [8, 2],
      "span": [2, 2],
      "label": "Grid",
      "style": "badge",
      "size": "large",
      "statusColors": {"selling": "#5CFFC1", "idle": "#E6FFF566", "buying": "#B28DFF", "outage": "#FF6B6B"},
      "defaultValue": "selling"
    }
  ]
}
```
<!-- /generated:tour:solar-day:0 -->

### Patterns

[[live-power-draw]], [[single-gauge-readout]], [[climate-dials]], [[vehicle-live-gauges]], [[weather-now]],
[[live-event-console]] and [[tabs-by-task]] (live, schedule and history) all match. None covers a machine with a
settings tab and a flow diagram together; Solar Day is the nearest.

Pick the look last. A dark theme pack with one accent suits something you check in the evening; the colours that
name each part matter more than the pack ([[themes]], [[house-rules]]).

## Mistakes models make

- **Putting everything on one tab.** A monitor with twenty readings is read by nobody. Put the answer first and the
  detail and the settings on their own tabs ([[tabs-and-header]]).
- **Using a gauge for every number.** A gauge is for one reading with a good and a bad range. Plain figures that
  only need comparing are stat tiles ([[readouts]]).
- **A different colour for every control.** Give each source or part one colour and keep it on every tab, so the
  flow, the curve and the donut read as one story ([[colour-map]]).
- **Charting a state.** Whether the grid is selling or buying is a word, not a number. Use a status light.
- **Forgetting the values the hub does not send.** Work them out with a `derive` and give the control a
  `defaultValue`, so it reads at once and in offscreen pictures ([[data]]).
- **Large switches among the readings.** A toggle on the first tab invites a mistaken tap. Put it with the other
  settings, and show its state with a real switch.

## Through the connector

A spec for `build_layout` is tabs, then sections, then parts. A part has a `kind` and may add `control` (any control
type) and `options` (its documented fields). A section is a header line, not a group card; add a group with
`change_layout` `{op:'add_part', tab:'<title>', part:{kind:'group', ...}}`. A monitor mostly uses the kinds
`readout`, `chart`, `ring`, `toggle`, `slider`, `picker` and `text`; for a flow diagram or a donut give the part
`control: "sankey"` or `control: "pieChart"`.
