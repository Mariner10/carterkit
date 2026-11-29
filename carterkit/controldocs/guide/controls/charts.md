---
id: charts
title: Charts
answers: ["how do I show a trend", "chart or sparkline", "pie chart or treemap", "how do I show a calendar of activity", "how do I show a schedule", "how do I show where money goes", "how do I compare several scores", "how do I show how things connect", "how big should a chart be", "what does a chart show before data arrives"]
words: [control, grid, span, value, accent, colour slot, hub]
see: [start, words, grid-and-sizes, colour-map, readouts, inputs, data]
---
# Charts

Charts draw a set of numbers as a picture: lines and bars over time, parts of a whole, flows, links, spread, a
schedule. They read data from the hub (`sync`) or from a `defaultValue`, and most can send what a person taps. Pick by
the question the numbers answer, then give the chart room: a chart is one big thing on a tab, not four small ones.

## Use it for

- How a number moved over time: `chart` (lines, bars, areas) or `sparkline` for a small trend.
- How much happened on each day: `heatmap` in `calendar` mode, or `chart` with bars.
- How a number changes with two things at once (hour by weekday): `heatmap`.
- A grid you fill in by tapping (a weekly schedule, an LED panel): `heatmap` with `editable`.
- How one number follows another: `chart` with a `scatter` series.
- How a total was built up, step by step: `chart` with a `waterfall` series.
- Parts of a whole: `pieChart`; with the parts inside them, `treemap`.
- One pick at random, or a choice as a ring: `pieChart` in `wheel` or `menu` style.
- Where amounts come from and where they go: `sankey`.
- How things are connected: `graph`.
- How much passes between each pair of things: `chord`.
- Several scores at once, as one shape: `radar`.
- How a set of numbers is spread out: `boxPlot`.
- Tasks laid out over time: `gantt`.

## Pick something else when

- **One number.** A gauge, a progress ring or a stat tile shows it faster (see [[readouts]]).
- **Two or three numbers in a sentence.** A key-value readout (see [[readouts]]).
- **Four rows of text.** A list. A chart of four bars is a list that costs more.
- **A number the person sets.** A slider or a stepper (see [[inputs]]).
- **Parts of a whole that are 2 or 3 and obvious.** Two progress rings or a label; a pie of two slices says little.
- **Your own drawing.** A canvas hosts live controls; none of the charts draw freehand.

## How it works

<!-- generated:members:Charts -->
| Control | Type | What it is | Default span | Colours | Sends / shows |
|---|---|---|---|---|---|
| Box Plot | `boxPlot` | How a set of numbers spreads out | 3 × 4 | main, series | sends box (json); shows series (json) |
| Chart | `chart` | Lines or bars over time | 3 × 4 | main, series, positive, negative, total | sends datum (json); shows series (json) |
| Chord | `chord` | How things connect to each other | 3 × 3 | main, series | sends arc (json); shows cells (json) |
| Gantt | `gantt` | Tasks laid out over time | 3 × 4 | main, series, today | sends task (json); shows rows (json) |
| Graph | `graph` | Dots joined by lines | 4 × 4 | main, node, highlight, border, edge, particles, label, background, glow | sends node (id); shows nodes (json) |
| Heatmap | `heatmap` | Colored squares that show how much | 3 × 4 | main | sends cell (json); shows cells (json) |
| Pie Chart | `pieChart` | Parts of a whole | 3 × 3 | main, series | sends slice (string); shows slices (json) |
| Radar | `radar` | Several scores on one shape | 3 × 3 | main, series | sends value (json); shows series (json) |
| Sankey | `sankey` | Where amounts flow from and to | 3 × 4 | main, series | sends node (json); shows nodes (json) |
| Sparkline | `sparkline` | A little line that shows how a number changes | 2 × 2 | line | sends nothing; shows series (json), value (number) |
| Treemap | `treemap` | Sizes compared as blocks | 3 × 4 | main, series | sends item (json); shows items (json) |
<!-- /generated:members:Charts -->

### Change over time: chart, sparkline or heatmap

| Need | Use | Why |
|---|---|---|
| A trend with an axis, a legend, several series | `chart` | Lines, bars and areas on one plot; tap or drag to read a value. |
| A trend that sits beside a number, no axis | `sparkline` | One line, no chrome: it fits a 2 by 2 cell and `colorByValue` can colour its zones. |
| How much happened on each day for months | `heatmap` with `"calendar": true` | One square a day, a week to a column. |
| An hour-by-weekday pattern | `heatmap` | Rows and columns of squares; the colour is the amount. |
| A live value that appends | `sparkline` or `chart` | Both take appended points; `maxPoints` and `sparklinePoints` keep the window. |

`sparkline` has one series. For two lines on one plot use `chart`.

### Parts of a whole: pieChart, treemap or sankey

| Need | Use | Why |
|---|---|---|
| 3 to 6 shares of one total | `pieChart` (`pie` or `donut`) | The eye reads angles for a few big parts. |
| Many parts, or parts inside parts | `treemap` | Blocks sized by value; tap a block to drill in. |
| One total split in stages (income to bills to savings) | `sankey` | Links show what flows where. |
| Pick one at random | `pieChart` in `wheel` style | You spin it; the slice that stops is the value. |
| A round menu of actions | `pieChart` in `menu` style | Slices are buttons with icons. |

### Relationships: graph or chord

| Need | Use | Why |
|---|---|---|
| Things and the links between them (a network, a family) | `graph` | Dots you drag and zoom, with lines. |
| How much passes between every pair in a small set | `chord` | A ring with ribbons; the matrix is the data. |
| One direction only, from sources to sinks | `sankey` | Flows read left to right. |

### Spread and schedules

- **Spread.** `boxPlot` shows the range, the middle half and the median of each set of samples; `boxStyle: "violin"`
  shows the shape. Use it to compare several sets, not to show one number.
- **Schedules.** `gantt` shows tasks as bars over time, with progress. A date range makes a calendar axis; plain
  numbers make any unit.
- **Scores.** `radar` shows 4 to 8 axes as one shape; two overlaid series compare two things.

## Works with

- A `chart` or `sparkline` next to a stat tile or gauge with the current reading (see [[readouts]]).
- A `heatmap` calendar with a progress ring for this week's total.
- A `datePicker` or `segmentedControl` above a `chart` to choose the range (see [[inputs]]).
- A `pieChart` beside a list of the same parts with their exact amounts.
- A `treemap` or `sankey` with a key-value readout of the total.
- A `gantt` with a stepper or text input to add a task (see [[inputs]]).
- A `graph` with a log console of the events that change it.
- One big chart per tab, with small readouts around it.

## Where its colours show

The `tint` key is the first series' colour and the seed for the rest; leave it off to take the accent (see
[[colour-map]]). A chart's own `colors` list sets the cycle. Colour is information here: a series, a rise or a fall,
a zone. Keep the accent for the layout's controls and let the data choose the chart's colours.

- [[chart]]: `main`, `series` (taken in turn), and for a waterfall `positive`, `negative` and `total`: green rise,
  red fall, a neutral total.
- [[sparkline]]: `line`. `colorByValue` colours its zones by how high the line is, the one place a threshold colours
  a trend.
- [[heatmap]]: `main`; the cell colour is the amount, so the colour ramp (`colors`) is the data.
- [[pie-chart]], [[radar]], [[treemap]], [[sankey]], [[chord]] and [[box-plot]]: `main` and `series`, the colours the
  slices, shapes, blocks, nodes, groups or boxes take in turn.
- [[gantt]]: `main`, `series` for the task bars, and `today` for the line that marks now.
- [[graph]]: `node`, `highlight` (the dot you touch), `border`, `edge`, `particles` and `label`; groups can have
  their own colours (`groupColors`).

## Sizes that work

- **`chart`: 3 rows by the full width** (`[3, 4]`) at least; 4 or 5 when it has a legend or a long x axis. One per tab.
- **`sparkline`: `[2, 2]`**, or `[1, 3]` as a bare line beside a number.
- **`heatmap`:** `[3, 4]`; a calendar of 12 weeks needs the full width.
- **`pieChart`, `radar`, `chord`:** `[3, 3]`; a 3-row cell is square enough for the circle.
- **`treemap`, `sankey`, `boxPlot`:** `[3, 4]`; they need width for labels.
- **`graph`:** `[4, 4]`.
- **`gantt`:** about 26 pt a task plus the axis. Five tasks fit in 3 rows; set `rowHeight` to 24 to 36 for the card
  to hug its bars, or it floats in a taller cell.
- Leave room for the longest bar's label on a bar chart (set `yMax` a little above the largest value).
- A chart with `showValues` needs a wider cell; 12 bars in a half-width cell overlap.

## Examples

### A week of steps

Each day's step count as bars, with a small trend of the last two weeks beside the title.

```json
[
  {
    "type": "chart",
    "id": "steps-bars",
    "position": [0, 0],
    "span": [3, 4],
    "label": "Steps this week",
    "chartConfig": { "showValues": true, "barCornerRadius": 6, "yMax": 14000 },
    "defaultValue": "{\"categories\":[\"Mon\",\"Tue\",\"Wed\",\"Thu\",\"Fri\",\"Sat\",\"Sun\"],\"series\":[{\"values\":[8200,10400,6900,9700,7600,12800,11300]}]}"
  },
  {
    "type": "sparkline",
    "id": "steps-trend",
    "position": [3, 0],
    "span": [2, 2],
    "label": "Two weeks",
    "sparklinePoints": 14,
    "sparklineFill": true,
    "defaultValue": [7800, 9100, 6400, 8800, 10200, 12100, 9900, 8200, 10400, 6900, 9700, 7600, 12800, 11300]
  }
]
```

Looks like: seven bars with the count above each, the weekend ones taller, and a small filled line of the fortnight
under them.

### Where the money goes

Monthly spending as shares of one total.

```json
{
  "type": "pieChart",
  "id": "spend-split",
  "position": [0, 0],
  "span": [3, 3],
  "label": "March spending",
  "pieStyle": "donut",
  "pieConfig": { "showLegend": true, "percent": true, "centerText": "${{total}}" },
  "defaultValue": "{\"slices\":[{\"label\":\"Rent\",\"value\":1450},{\"label\":\"Food\",\"value\":520},{\"label\":\"Travel\",\"value\":240},{\"label\":\"Fun\",\"value\":180}]}"
}
```

Looks like: a ring in four colours with the total in the middle, and a legend with each share as a percentage.

### A week-long plan

Tasks as bars over dates, with progress on each.

```json
{
  "type": "gantt",
  "id": "move-plan",
  "position": [0, 0],
  "span": [3, 4],
  "label": "Moving week",
  "ganttConfig": { "showToday": false, "rowHeight": 30 },
  "defaultValue": "{\"tasks\":[{\"name\":\"Pack books\",\"start\":\"2026-06-01\",\"end\":\"2026-06-03\",\"progress\":1},{\"name\":\"Book the van\",\"start\":\"2026-06-02\",\"end\":\"2026-06-04\",\"progress\":0.6},{\"name\":\"Pack kitchen\",\"start\":\"2026-06-04\",\"end\":\"2026-06-07\",\"progress\":0.2},{\"name\":\"Move day\",\"start\":\"2026-06-08\",\"end\":\"2026-06-09\",\"progress\":0}]}"
}
```

Looks like: four bars stepping across the dates, the first one full and the last one empty.

## Mistakes models make

- **A `pieChart` with ten slices.** Thin slivers nobody can compare. Use a `treemap` or a bar `chart`.
- **A `chart` for one number.** A single bar in a big card. Use a gauge or stat tile (see [[readouts]]).
- **A `sparkline` with a title, an axis and a legend in mind.** It has none of them. Use a `chart` when the person
  must read values.
- **No `defaultValue`.** The chart is blank until the hub speaks. Give every chart a small believable seed.
- **A chart in a 1 or 2 row cell.** It squeezes to a smudge. Give a `chart` 3 rows or more; a `sparkline` 2.
- **Negative bars.** A bar never goes below 0 (it draws a 1 pt sliver). Use a `waterfall` series or a line.
- **Points written as two lists.** A scatter's `points` are `[x, y]` pairs.
- **Gains and losses as negative bars.** Draw two stacked series, green and red, both positive amounts, with `null` where a series has nothing.
- **A 0 in a labelled stack.** It prints "0" over its neighbour's label; leave that value out (`null`).
- **A different colour for every chart.** The tab looks noisy. Let `series` colours differ only where the series
  differ, and keep the accent for controls.
- **A `heatmap` for a handful of days.** Use `calendar` mode only for weeks of data; for 7 values use a bar `chart`.

## Field depth

- [[box-plot]]: `samples` per category, `boxStyle` (`box`, `violin`), whiskers, `showMean`, `boxAction`.
- [[chart]]: series types, `stacked`, `horizontal`, `smooth`, `waterfall`, `histogram`, `scrub`, `history`.
- [[chord]]: `labels` and `matrix`, `pad`, `ribbonOpacity`, `scrub`, `arcAction`.
- [[gantt]]: tasks and milestones, dates or numbers, `editable`, `rowHeight`, `taskAction`.
- [[graph]]: `nodes` and `edges`, the physics keys, `groupColors`, `nodeAction`, glow and particles.
- [[heatmap]]: `rows`, `cols` and `values`, `calendar` and `weeks`, `discrete`, `editable`, `cellAction`.
- [[pie-chart]]: `pieStyle` (`pie`, `donut`, `wheel`, `menu`), `slices`, `centerText`, `sliceAction`.
- [[radar]]: `axes` and `series`, `editable`, `rings`, `curved`, `fillOpacity`.
- [[sankey]]: `nodes` and `links`, `showValues`, `scrub`, `nodeAction`.
- [[sparkline]]: `sparklinePoints`, `sparklineFill`, `colorByValue`, `history`, HTTP sync.
- [[treemap]]: rows of `label` and `value`, `drillDown`, `scrub`, `itemAction`.

## Through the connector

On the connector a model writes a spec for `build_layout`. A `chart` part makes a chart; `chart: 'bar'` (or line, area, scatter, histogram, waterfall) picks its look. The other charts (`heatmap`, `pieChart`, `treemap`, `sankey`, `graph`, `chord`, `radar`, `boxPlot`, `gantt`, `sparkline`) come from a part with `control`. Any control can come from a spec part: give the part a `kind` and add `control` (the control's `type`, or a description such as "radial dial") and `options` (its documented fields), for example `{kind:'readout', label:'Battery health', control:'keyValue', options:{...}}`; the builder checks the options against the control doc. Change a control later with `change_layout` `{op:'set', id:'<id>', field:'<field>', value:...}`. `{op:'add_part', ...}` adds only a kind's default control, so add other controls through the spec.
