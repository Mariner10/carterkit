---
id: readouts
title: Readouts
answers: ["how do I show one number", "gauge or stat tile or label", "how do I show how far along something is", "how do I show a list of things", "how do I show several readings about one thing", "how do I show a status light", "how do I show messages as they arrive", "how do I show a QR code", "how do I show an icon that moves"]
words: [control, card, value, accent, row, row template, span, hub]
see: [start, words, grid-and-sizes, groups, containers, colour-map, data, states, buttons, charts, inputs]
---
# Readouts

Readouts show what is true now and never change it: a number, a state, a list, a log, a code. They are the largest
family, and most layouts are mostly readouts. Pick by the shape of the thing you show (one number, a few numbers, rows,
lines), then by how it should look.

## Use it for

- One number that matters now: `statTile` (number, change and faint trend) or `gauge` (a dial between a low and a high).
- How far along something is: `progressRing` (a ring, or a bar in one row).
- A plain line of text, or a value with a caption: `label`.
- Several readings about one thing: `keyValue` (rows, chips or small cards from one object).
- A short list of things, or a table: `list`; the same rows as separate cards: `cardList`.
- A state you only read (on, busy, off, a word like "online"): `statusLight`.
- An icon that moves or changes with a state (rain, a fan, a heartbeat): `symbol`.
- Messages as they arrive: `logConsole`; messages back and forth between people or a bot: `chat`.
- A code a phone camera can scan (Wi-Fi, a link, a pairing code): `qrCode`.
- A number worked out from other readings (a total, a verdict): `statTile`, `statusLight` or `label`, fed by a derived value.

## Pick something else when

- **How a number moved over time.** Use a chart or a sparkline (see [[charts]]); a `statTile` only carries a faint trend.
- **The person should change the value.** A slider, stepper or toggle is an input (see [[inputs]]).
- **The person should do something once.** That is a `button` (see [[buttons]]).
- **Rows of the same shape that each need controls** (a plant, a device, a task). Use a `list` or `cardList` with a row
  template (see [[containers]]), not a pile of separate readouts.
- **A picture, a map or a camera.** That is Media (see [[media]]).
- **Two to six readouts that belong together.** Put them in a group so they share one card and one title (see [[groups]]).

## How it works

<!-- generated:members:Readouts -->
| Control | Type | What it is | Default span | Colours | Sends / shows |
|---|---|---|---|---|---|
| Card List | `cardList` | A stack of cards | 4 × 4 | icon, text | sends row (id); shows nodes (json), rows (json) |
| Chat | `chat` | Messages back and forth | 4 × 4 | bubble, text | sends message (string), action (json); shows lines (json), transcript (json) |
| Gauge | `gauge` | A number on a dial, from low to high | 2 × 2 | arc, track | sends nothing; shows value (number) |
| Key–Value | `keyValue` | Labeled readings from one object | 3 × 4 | text, key, value | sends row (json); shows items (json) |
| Label | `label` | A line of text, or a value with a caption | 1 × 2 | text | sends nothing; shows value (scalar) |
| List | `list` | Rows of information | 3 × 4 | title, text | sends row (id); shows rows (json) |
| Log Console | `logConsole` | Lines of messages as they arrive | 3 × 4 | text | sends nothing; shows lines (json) |
| Progress Ring | `progressRing` | How far along something is | 2 × 2 | fill, track | sends nothing; shows value (number) |
| QR Code | `qrCode` | A code a phone camera can scan | 2 × 2 | code, background | sends nothing; shows value (string) |
| Stat Tile | `statTile` | A big number, its change, and a faint trend | 3 × 2 | line | sends nothing; shows series (json), value (number) |
| Status Light | `statusLight` | A colored dot: OK, busy, or off | 2 × 1 | light | sends nothing; shows value (string) |
| Symbol | `symbol` | An icon that can animate | 2 × 2 | glyph, particles | sends value (string); shows value (scalar) |
<!-- /generated:members:Readouts -->

### One number: label, stat tile, gauge or progress ring

| Control | Shows | Pick it when | Size |
|---|---|---|---|
| `label` | the number as text, any size, with an optional caption | the number is one of many, or sits in a sentence | 1 row |
| `statTile` | big number, change against a reference, faint trend, coloured by thresholds | the number is the headline and "up or down?" matters | 2 × 2 or more |
| `gauge` | the number on a dial between `min` and `max`, in colour zones | there is a safe range and an edge to stay inside | 2 × 2 or more |
| `progressRing` | percent of a goal as a ring or a bar | it is "how far along", with a start and an end | ring 2 × 2, bar 1 row |

If it has no range or goal, it is a `statTile` or a `label`. If it has a goal, it is a `progressRing`. If it has a
safe range, it is a `gauge`. Don't show the same number twice on one tab in two shapes.

### A few readings: keyValue, list or separate stat tiles

- `keyValue` is one object drawn as labelled rows, chips or small cards. Use it for facts about one thing (a device,
  a trip). Every value is text or a plain number: no trend, no colour zones.
- `list` is an array of rows with the same fields (a table, or rows from a row template). Use it when there can be five
  rows or fifty.
- Separate `statTile`s are for two to four numbers that each need a trend or a colour. Give them the same span and put
  them in one group.

### Status light: dot or badge

A `statusLight` in its default `dot` look is a small coloured circle with the label beside it; it needs 2 rows when it
has a label. As a `badge` it is a pill that spells out the state word ("online") and fits one row, at half the width or
more. Use the dot for "just the colour" and the badge when the word matters. Map each state word to a colour in
`statusColors`.

### Log console, list or chat

- `logConsole`: lines that pile up in time order, each with a level colour and an optional time. New lines append.
- `list`: rows that are replaced as a set. Use it for "what is there now".
- `chat`: messages with people or a bot, where the person can reply. If nobody replies, it is a `logConsole`.
- For raw terminal output (colour codes, a mirrored pane) use a `label` with `style: "terminal"`.

## Works with

- A `statTile` or `gauge` beside a chart of the same number: the headline and its history.
- A `statusLight` badge inside a group, next to the reading it judges (a smoke alarm card with a "Clear" badge).
- Two or three `statTile`s of the same size in one group, so they read as a comparison.
- A `progressRing` bar under a `label` caption, or inside a group for the thing it measures.
- A `list` or `cardList` with an `itemTemplate` that holds a `label`, a `symbol` and a `button` per row.
- A `symbol` next to a `label` that gives the state in words.
- A `logConsole` under the buttons that start the jobs it reports on.
- A `qrCode` beside a `label` that says what the code opens.

## Where its colours show

All of them take their colour from the theme unless a layout sets one (see [[colour-map]]). One accent is plenty; colour
a readout differently only when the colour is the information.

- `statTile`: the `line` colour slot draws the trend; thresholds colour the whole card (green, amber, red). Those colours
  are information.
- `gauge`: `arc` is the value, `track` the empty part. `segments` colour the arc by zone: information, not accent.
- `progressRing`: `fill` and `track`. `colorByValue` makes the fill follow zones.
- `keyValue`: `key` (names), `value` and `text` (the rest). `colorMap` colours a value by what it says (true is green).
- `statusLight`: the `light` colour slot is set per state by `statusColors`. That is the point of the control.
- `label`: `text`; `colorMap` and `tint` colour it by value or by choice.
- `list` and `cardList`: `title`, `text`, `fill` (a list); `icon`, `text` (a card list).
- `symbol`: `glyph` and `particles` (rain, snow, sparkles).
- `logConsole`: `text` for lines with no level; `logColors` colours the levels (error red, warn amber).
- `chat`: `bubble` (your messages) and `text`.
- `qrCode`: `code` and `background`. Use a dark code on a white `qrBackground` so a camera reads it in dark mode.

## Sizes that work

- `label`: 1 row, 2 columns or more.
- `statTile`: 2 rows by 2 columns shows number and change; 3 rows gives the trend room. Go 4 columns wide for a longer trend.
- `gauge`: 2 × 2 half dial; 3 rows for a full circle. Three gauges in a row need a 12-column grid at `[3, 4]` each.
- `progressRing`: ring 2 × 2; the `bar` look fits 1 row, 4 columns.
- `keyValue`: 3 or 4 chips need 2 rows; a 2 × 2 grid of cards needs 3 rows; rows scroll inside, so 3 rows by 4 columns.
- `statusLight`: a labelled dot needs 2 rows. A badge fits 1 row, half the width at least: a quarter cuts the word.
- `list`, `logConsole`: they hug their content. About 36 pt a row plus the header; a log of 15 to 25 lines in 6 to 9 rows.
- `cardList`: 4 rows by 4 columns.
- `symbol`: 2 × 2 or the glyph is small. `qrCode`: 2 × 2 at least, or it is hard to scan.
- `chat`: 4 rows by 4 columns or more.

## Examples

### A boiler: one number, a dial and a bar

Flow temperature as a stat tile, pressure on a dial with a safe zone, and the water tank as a one-row bar.

```json
[
 {"type": "statTile", "id": "rd-flow", "position": [0, 0], "span": [2, 2], "label": "Flow, °C", "formatValue": "decimal:0",
  "defaultValue": [58, 60, 61, 60, 62], "statTileConfig": {"reference": 60}},
 {"type": "gauge", "id": "rd-pressure", "position": [0, 2], "span": [2, 2], "label": "Pressure, bar", "min": 0, "max": 4, "step": 0.1,
  "defaultValue": 1.6, "segments": [{"limit": 1, "color": "#FF453A"}, {"limit": 3, "color": "#34C759"}, {"limit": 4, "color": "#FF453A"}]},
 {"type": "progressRing", "id": "rd-tank", "position": [2, 0], "span": [1, 4], "label": "Tank", "min": 0, "max": 100,
  "progressStyle": "bar", "unit": "%", "defaultValue": 72}
]
```

Looks like: two cards side by side, the left a large 62 with its trend line, the right a half dial in the green zone
reading 1.6; under them a full-width bar labelled Tank at 72%.

### A device card: facts and a state word

A keyValue table of a thermostat's facts, and two badges that spell out its state.

```json
[
 {"type": "keyValue", "id": "rd-facts", "position": [0, 0], "span": [3, 4], "label": "Thermostat",
  "rows": [{"key": "room", "label": "Room", "icon": "thermometer.medium", "unit": "°C"}, {"key": "target", "label": "Target", "unit": "°C"},
           {"key": "mode", "label": "Mode"}, {"key": "since", "label": "Heating since"}],
  "defaultValue": {"room": 19.4, "target": 21, "mode": "Schedule", "since": "06:30"}},
 {"type": "statusLight", "id": "rd-heat", "position": [3, 0], "span": [1, 2], "label": "Heating", "style": "badge",
  "statusColors": {"on": "#34C759", "off": "#8E8E93"}, "defaultValue": "on"},
 {"type": "statusLight", "id": "rd-window", "position": [3, 2], "span": [1, 2], "label": "Window", "style": "badge",
  "statusColors": {"closed": "#34C759", "open": "#FF9500"}, "defaultValue": "closed"}
]
```

Looks like: a card titled Thermostat with four label and value rows, each with its unit; under it two pills, a green
"on" and a green "closed".

### An overnight log

A log console that starts with the night's lines, so it never shows empty.

```json
{"type": "logConsole", "id": "rd-night", "position": [0, 0], "span": [4, 4], "label": "Night log", "showTimestamps": false, "fontSize": 11,
 "logColors": {"warn": "#FF9500", "error": "#FF453A"},
 "defaultValue": ["22:10 Doors locked", "22:45 Heating to 17 °C", "01:12 Garage light on",
  {"text": "01:14 Garage door left open", "level": "warn"}, "01:20 Garage light off", "03:05 Boiler ran 9 min",
  {"text": "04:40 Back door sensor offline", "level": "error"}, "04:52 Back door sensor online", "06:30 Heating to 21 °C"]}
```

Looks like: a dark card with nine monospace lines; the garage door line is amber and the sensor line red.

## Mistakes models make

- **A `gauge` for a number with no range.** A dial between 0 and an invented 100 reads as empty. Use a `statTile`.
- **A `statTile` for "how far along".** It shows no goal. Use a `progressRing`.
- **A labelled `statusLight` dot in 1 row.** The label stacks over the dot and is cut. Give it 2 rows, or use the badge.
- **A badge in a quarter-width cell.** The state word is cut. Give it half the width.
- **Several `label`s where one `keyValue` would do.** A pile of text lines has no shared alignment. Use `keyValue`.
- **A `list` or `logConsole` with no `defaultValue`.** It shows empty until the hub speaks. Seed rows or lines.
- **A `statTile` for a unit a phone converts.** Put "°C" in the label ("Flow, °C"), not in `unit`, so the number never
  says °F beside a °C chart; `unit: "celsius"` is for when the person's units should win.

## Field depth

- [[cardList]]: a searchable stack of cards from nodes, rows or a row template.
- [[chat]]: peers, channels, assistant style, reactions, replies and clearing.
- [[gauge]]: arcs, segments, forecast, units and the bar and ring looks.
- [[key-value]]: `rows`, the three looks, `colorMap` and tapping a row.
- [[label]]: styles, value maps, formats, relative dates and the terminal style.
- [[list]]: columns, row templates, paging, search, card rows and the grid.
- [[log-console]]: levels, `logColors`, seed lines and timestamps.
- [[progress-ring]]: ring and bar, `colorByValue`, units and forecast.
- [[qr-code]]: text, error correction, colours and a live code.
- [[stat-tile]]: reference, thresholds, critical fills, delta modes and trend look.
- [[status-light]]: states, `statusColors`, size, glow and pulse.
- [[symbol]]: rendering modes, effects, particles, triggers and value maps.

## Through the connector

On the connector a model writes a spec for `build_layout`. A `readout` part makes a gauge (a number with a % unit), a stat tile (any other number), a status light (true or false) or a label (text); `ring` makes a progress ring, `log` a list, `list` a card list, and `text` or `header` a label. Any control can come from a spec part: give the part a `kind` and add `control` (the control's `type`, or a description such as "radial dial") and `options` (its documented fields), for example `{kind:'readout', label:'Battery health', control:'keyValue', options:{...}}`; the builder checks the options against the control doc. Change a control later with `change_layout` `{op:'set', id:'<id>', field:'<field>', value:...}`. `{op:'add_part', ...}` adds only a kind's default control, so add other controls through the spec.
