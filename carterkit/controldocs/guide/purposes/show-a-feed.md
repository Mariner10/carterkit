---
id: show-a-feed
title: Show a feed
answers: ["how do I show a live feed of readings", "what goes on the first tab of a feed", "how do I show a warning level", "how do I show how fast something is changing", "gauge or stat tile for a reading", "how do I show a forecast", "how do I show a short list of notices", "how do I make a number the phone works out"]
words: [layout, tab, control, group, card, hub, value, accent]
see: [readouts, charts, data, states, colour-map, type-and-numbers, house-rules, tabs-and-header]
tour: river-gauge
---
# Show a feed

A feed layout shows numbers that arrive from a hub and change while you watch: a river level, a power draw, a queue, a
sensor. It is for someone who looks at it, often in a hurry, to answer one question: is it all right, and how long do
I have? Nothing here is typed in; most of it is read.

## In short

- Three tabs: the thing now, what is behind it (the cause or the forecast), and how it has been (the past).
- One large control on the first tab: a gauge or a stat tile with the number that matters, read against known limits.
- Next to it, two small stat tiles: how fast it is changing, and a number the phone works out from the others.
- One status light as a badge for the warning in force, and a chart for today and tomorrow at the bottom.
- One accent. Colours that mean something (ok, watch, danger, rain) keep that meaning on every tab.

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

- **Now.** The level on a gauge with its limits drawn as colour segments. Under it, the rate of change and the time
  left, then the warning, then a chart that puts measured and forecast on one scale.
- **Behind it.** The cause: a chart of what happened upstream, a sankey of where the amounts come from. This is the
  tab that explains the first one.
- **Past.** A calendar heatmap of bad days, a box plot of the spread by month, and a short list of notices. Read once
  in a while, never in a hurry.

### Controls that fit

- One number that matters now, read against limits: a gauge with `segments` ([[readouts]]).
- Its rate, with a trend: a stat tile with a sparkline ([[readouts]]).
- A number the phone works out from two others: a stat tile fed by a `derive` ([[data]]).
- A warning in force, shown in the authority's own words: a status light with `style: "badge"` ([[readouts]]).
- A number over time, with its forecast and its limit: a chart with an area, a line and a flat line ([[charts]]).
- Amounts that flow from sources to one place: a sankey ([[charts]]).
- A short list of notices in plain words: a list ([[readouts]]).

### Key arrangements

A dial in a group that pulses each time a reading arrives. The group is a card for the dial and nothing else:

```json
{
  "type": "group", "id": "rg-gauge-card", "position": [1, 0], "span": [3, 4], "hideBackground": true,
  "pulse": {"event": "broadcast", "filter": {"msg_type": "river"}, "color": "#8FA3E8", "direction": "outward",
            "spread": 0.04, "duration": 1.4, "curve": "gentle"},
  "grid": {"columns": 1, "rows": 3},
  "children": [
    {"type": "gauge", "id": "rg-level", "position": [0, 0], "span": [3, 1], "label": "At the bridge, m",
     "min": 0, "max": 3.6, "step": 0.01, "gaugeStyle": "half", "defaultValue": 2.31,
     "segments": [{"limit": 1.8, "color": "#8FA3E8"}, {"limit": 2.4, "color": "#E8B04A"},
                  {"limit": 3.0, "color": "#F08A4B"}, {"limit": 3.6, "color": "#E5484D"}]}
  ]
}
```

Looks like: a half-arc dial, blue at low water and amber, orange and red towards flood, with the whole card giving a
soft pulse outwards on every new reading.

Two stat tiles side by side, the same size so they compare at a glance:

```json
[
  {"type": "statTile", "id": "rg-rate", "position": [4, 0], "span": [2, 2], "label": "Rising, cm an hour",
   "formatValue": "decimal:0", "tint": "#E8B04A", "defaultValue": [0, 1, 2, 3, 4, 5, 5, 4]},
  {"type": "statTile", "id": "rg-eta", "position": [4, 2], "span": [2, 2], "label": "To minor flood, hours",
   "formatValue": "decimal:1", "defaultValue": 2.3,
   "statTileConfig": {"showSparkline": false}}
]
```

Looks like: two matching cards, one big amber number with a small trend line, the other a single number with no
trend.

The warning in force, as a full-width badge:

```json
{"type": "statusLight", "id": "rg-warning", "position": [6, 0], "span": [1, 4], "label": "Flood warnings",
 "style": "badge", "pulse": true, "defaultValue": "flood alert",
 "statusColors": {"none in force": "#7FB59A", "flood alert": "#E8B04A", "flood warning": "#F08A4B", "severe": "#E5484D"}}
```

Looks like: one wide rounded badge reading "flood alert" in amber, breathing slowly. It turns red if the hub sends
"severe".

### A tour of River Gauge

<!-- generated:tour:river-gauge:0 -->
Bare file: `docs/samples-draft/river-gauge.json`, tab 1 of 3 (River); the tour leaves out wiring (`sync`, `action`) and iPad placements. The layout's own note: Paper-and-ink at night: a navy page drifting like slow water, cream serif type, periwinkle as the one accent. Amber, orange and red are flood stages and blue is rain, the same everywhere. Tabs: river now, rain upstream, the year.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
  "title": "River",
  "icon": "water.waves",
  "grid": {"columns": 4, "rows": 10},
  "children": [
    {
      // An arrow over waves, breathing slowly in amber, so it says rising before any number is read. One cell with no card, so it sits quietly beside the title.
      "type": "symbol",
      "id": "rg-mark",
      "position": [0, 0],
      "span": [1, 1],
      "label": "Rising",
      "hideLabel": true,
      "hideBackground": true,
      "systemName": "water.waves.and.arrow.up",
      "tint": "#E8B04A",
      "glowRadius": 6,
      "symbolConfig": {"renderingMode": "hierarchical", "effect": "breathe", "loop": "continuous", "speed": 0.4},
      "defaultValue": "water.waves.and.arrow.up"
    },
    {
      // The place and the one line of news: the rate and the time of the peak. A headline label because this needs a name and a sentence, not a number.
      "type": "label",
      "id": "rg-title",
      "position": [0, 1],
      "span": [1, 3],
      "text": "River Hale at Millbrook",
      "subtitle": "Rising 4 cm an hour · highest about 03:00",
      "style": "headline"
    },
    {
      // A group so the dial can pulse on every new reading without the page pulsing. Three rows tall because the level is the first thing read and the biggest thing here.
      "type": "group",
      "id": "rg-gauge-card",
      "position": [1, 0],
      "span": [3, 4],
      "hideBackground": true,
      "pulse": {
        "event": "broadcast",
        "filter": {"msg_type": "river"},
        "color": "#8FA3E8",
        "direction": "outward",
        "spread": 0.04,
        "duration": 1.4,
        "curve": "gentle"
      },
      "grid": {"columns": 1, "rows": 3},
      "children": [
        {
          // A half-arc gauge rather than a bar because the level is read against the flood stages. Four colour segments match the stages used on every page; the glow makes it the brightest thing.
          "type": "gauge",
          "id": "rg-level",
          "position": [0, 0],
          "span": [3, 1],
          "label": "At the bridge, m  ·  flood stages",
          "icon": "ruler",
          "min": 0,
          "max": 3.6,
          "step": 0.01,
          "gaugeStyle": "half",
          "arcThickness": 18,
          "lineCap": "butt",
          "colorBlend": 0.25,
          "glowRadius": 10,
          "animation": "gentle",
          "segments": [
            {"limit": 1.8, "color": "#8FA3E8"},
            {"limit": 2.4, "color": "#E8B04A"},
            {"limit": 3.0, "color": "#F08A4B"},
            {"limit": 3.6, "color": "#E5484D"}
          ],
          "defaultValue": 2.31
        }
      ]
    },
    {
      // Stat tile for how fast the river is rising, with the afternoon's trend under it. Same size as the next one so the two compare at a glance; amber because rising is the warning.
      "type": "statTile",
      "id": "rg-rate",
      "position": [4, 0],
      "span": [2, 2],
      "label": "Rising, cm an hour",
      "formatValue": "decimal:0",
      "tint": "#E8B04A",
      "glowRadius": 4,
      "statTileConfig": {"reference": 2, "invertDelta": true, "deltaMode": "absolute"},
      "defaultValue": [0, 1, 1] // first 3 of 10
    },
    {
      // Worked out on the phone from the level and the rate, so nobody does the sum at midnight. Turns orange under three hours; no trend line because it is one answer, not a history.
      "type": "statTile",
      "id": "rg-eta",
      "position": [4, 2],
      "span": [2, 2],
      "label": "To minor flood, hours",
      "formatValue": "decimal:1",
      "statTileConfig": {
        "showSparkline": false,
        "thresholds": [
          {"limit": 3, "color": "#F08A4B"},
          {"limit": 12, "color": "#E8B04A"},
          {"limit": 1000, "color": "#7FB59A"}
        ]
      },
      "defaultValue": 2.3
    },
    {
      // A status light as a full-width badge, because the warning is a word from the authorities and shown as they say it. It pulses; its colours are the flood stage colours.
      "type": "statusLight",
      "id": "rg-warning",
      "position": [6, 0],
      "span": [1, 4],
      "label": "Flood warnings",
      "style": "badge",
      "pulse": true,
      "glow": 0.5,
      "statusColors": {
        "none in force": "#7FB59A",
        "flood alert": "#E8B04A",
        "flood warning": "#F08A4B",
        "severe": "#E5484D"
      },
      "defaultValue": "flood alert"
    },
    {
      // One chart for measured, forecast and the minor flood line, so where the forecast crosses the line is the time that matters. The measured part is an area; the forecast is a line.
      "type": "chart",
      "id": "rg-next",
      "position": [7, 0],
      "span": [3, 4],
      "label": "Today and tomorrow, m  ·  measured, forecast, minor flood",
      "chartConfig": {
        "showLegend": true,
        "showGrid": false,
        "smooth": true,
        "lineWidth": 2,
        "scrub": true,
        "yMin": 1.0,
        "yMax": 3.0
      },
      "defaultValue": {
        "categories": ["12", "15", "18"], // first 3 of 9
        "series": [
          {
            "name": "Measured",
            "type": "area",
            "color": "#8FA3E8",
            "values": [1.62, 1.88, 2.1] // first 3 of 9
          },
          {
            "name": "Forecast",
            "type": "line",
            "color": "#E8B04A",
            "values": [null, null, null] // first 3 of 9
          },
          {
            "name": "Minor flood",
            "type": "line",
            "color": "#F08A4B",
            "values": [2.4, 2.4, 2.4] // first 3 of 9
          }
        ]
      }
    }
  ]
}
```
<!-- /generated:tour:river-gauge:0 -->

### Patterns

- [[storm-alert-board]]: a status light that shows a danger level at a glance.
- [[weather-now]]: conditions as live readings, the closest small version of the first tab.
- [[live-event-console]]: a feed of text lines, when the feed is events rather than numbers.

## Mistakes models make

- **Too many gauges.** Three gauges side by side say nothing. One gauge for the number that matters, stat tiles for
  the rest.
- **Colours that change meaning.** If amber is "action level" on the dial it must be the same on the chart, the
  calendar and the warning. Pick the meaning colours once and use the accent for touchable things only.
- **A bare number with no limits.** A level of 2.3 means nothing until it is read against the stages. Use `segments`
  or a flat line on the chart.
- **Writing the sum into the hub.** A time left that is worked out from two readings is a `derive` on the phone, so it
  never disagrees with what is on screen ([[data]]).
- **Everything on one tab.** The cause and the history are read at a different time from the level. Give them their
  own tabs ([[tabs-and-header]]).
- **A warning as a coloured dot with no word.** Warning levels are words from someone else. Show the word.

## Through the connector

A spec for `build_layout` is tabs, then sections, then parts. A part has a `kind` (header, text, readout, toggle,
slider, stepper, picker, button, entry, log, chart, map, ring, list, link) and may add `control` (any control type)
and `options` (its documented fields). A section is a header line, not a group card: add a group with
`change_layout` `{op:'add_part', tab:'<title>', part:{kind:'group', ...}}`. A feed mostly uses `readout`, `chart`, `ring`
and `list`, with `control` set to `gauge`, `statTile` or `statusLight` and `text` for the headline.
