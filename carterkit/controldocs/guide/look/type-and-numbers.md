---
id: type-and-numbers
title: Type and numbers
answers: ["how big should a number be", "how do I format a number", "how do I show units", "why does my ring say 70.0%", "which font should a layout use", "how do I show a time or a date", "how do I show bytes or durations"]
words: [value, card, theme pack]
see: [colour-map, themes, readouts, grid-and-sizes]
---
# Type and numbers

How text and numbers should read: one type voice, sizes that come from the grid, numbers formatted for people and
units in the place a phone won't convert them.

## In short

- **One voice:** one `fontDesign` (`default`, `rounded`, `serif`, `monospaced`) or `fontFamily` for the whole layout.
- **Big numbers come from the span,** not the font size: a stat tile 2 rows tall reads larger than one with a huge
  `valueSize` crammed into 1 row.
- **Format every number** with `formatValue`: `decimal:1`, `duration`, `bytes`, `relative`, ...
- **Units a phone converts** (°C, km, kg, m/s) go in the label ("Inside, °C"), not in `unit`.

## How it works

### Type

The theme sets the voice and the sizes: `fontDesign` or `fontFamily`, `valueFontWeight`, `labelFontSize` (12),
`valueFontSize` (14), `readoutFontSize` (17, gauge and stat values), `captionFontSize` (11 to 12). A pack sets them;
leave them unless the subject asks for a different voice (monospaced for a terminal, serif for paper). A stat tile's
big number has its own `valueSize` (14 to 80, default 34).

### Numbers

`formatValue` writes a control's numbers. The common ones:

| Format | 3725 or 3.14159 becomes | Use for |
|---|---|---|
| `decimal` | 3.1 (whole numbers stay whole) | most readings; the default |
| `decimal:N` | `decimal:2` → 3.14 | a fixed number of places |
| `percent` | 50.8 → 50.8% (not multiplied by 100) | values already 0 to 100 |
| `suffix:X`, `prefix:X` | `prefix:$` → $160 | money and made-up units |
| `duration` | 1h 2m | seconds of running time |
| `time` | 2:05 | a clock or a timer |
| `bytes`, `bps` | 1.00 MB, 1.50 Mbps | storage and network |
| `relative`, `relative:day` | 4 days ago, Yesterday | when something happened |
| `date`, `date:time` | Sep 25, 2026 at 2:03 PM | a date itself |
| `none` | (hidden) | when the number would repeat the picture |

### Units

`unit` is written beside the number and may be converted by the phone (°C to °F). Put units a phone converts in the
label instead ("Beans, °C"), so a gauge never shows °F beside a °C chart. `mph`, `knots`, `%`, `kW`, `bpm`, `Hz` and
made-up words are fine as `unit`. A ring that counts things takes `unit: "of 20"` (otherwise it shows 70.0%).
A percent slider takes `formatValue: "decimal"` and "%" in its label (otherwise it shows 65.0%).

### Words

Labels say what, in a person's words: "Making", "Using", "Battery health", not "solar_kw". A label's second line is
`subtitle`. Values should look like life: real-sounding names, times that vary, a missed day, weekends heavier. Use made-up
tickers and brands, never a real company's look.

## Examples

### Numbers that read right

```json
[
 {
  "type": "statTile",
  "id": "nm-temp",
  "position": [
   0,
   0
  ],
  "span": [
   2,
   2
  ],
  "label": "Inside, °C",
  "formatValue": "decimal:1",
  "valueSize": 44,
  "defaultValue": [
   20.4,
   20.9,
   21.3,
   21.6
  ],
  "sync": [
   {
    "method": "meshsocket",
    "type": "listen",
    "event": "broadcast",
    "filter": {
     "msg_type": "home"
    },
    "valuePath": "temp_c"
   }
  ]
 },
 {
  "type": "progressRing",
  "id": "nm-pages",
  "position": [
   0,
   2
  ],
  "span": [
   2,
   2
  ],
  "label": "Pages read",
  "min": 0,
  "max": 20,
  "unit": "of 20",
  "defaultValue": 14,
  "sync": [
   {
    "method": "meshsocket",
    "type": "listen",
    "event": "broadcast",
    "filter": {
     "msg_type": "reading"
    },
    "valuePath": "pages"
   }
  ]
 },
 {
  "type": "slider",
  "id": "nm-vol",
  "position": [
   2,
   0
  ],
  "span": [
   2,
   4
  ],
  "label": "Volume, %",
  "min": 0,
  "max": 100,
  "step": 5,
  "formatValue": "decimal",
  "defaultValue": 35,
  "action": {
   "method": "meshsocket",
   "mode": "broadcast",
   "event": "broadcast_request",
   "payload": {
    "msg_type": "volume",
    "level": "{{value}}"
   }
  }
 },
 {
  "type": "statTile",
  "id": "nm-run",
  "position": [
   4,
   0
  ],
  "span": [
   2,
   2
  ],
  "label": "Running for",
  "formatValue": "duration",
  "defaultValue": 3725,
  "sync": [
   {
    "method": "meshsocket",
    "type": "listen",
    "event": "broadcast",
    "filter": {
     "msg_type": "machine"
    },
    "valuePath": "uptime_s"
   }
  ]
 },
 {
  "type": "label",
  "id": "nm-seen",
  "position": [
   4,
   2
  ],
  "span": [
   2,
   2
  ],
  "label": "Last seen",
  "formatValue": "relative",
  "defaultValue": "2026-11-28T08:15:00Z",
  "sync": [
   {
    "method": "meshsocket",
    "type": "listen",
    "event": "broadcast",
    "filter": {
     "msg_type": "machine"
    },
    "valuePath": "seen"
   }
  ]
 }
]
```

Looks like: "Inside, °C 21.6" in a large rounded number with its trend, a ring "14 of 20" beside it, a volume slider
reading 35, "Running for 1h 2m" and "Last seen 4 hours ago".

## Mistakes models make

- **Two fonts.** A rounded readout beside a serif label reads as a mistake; one voice.
- **Huge font sizes to make a number important.** Give it a bigger span instead.
- **Raw numbers.** 21.583333 and 3725 seconds; format them.
- **°C in `unit`.** A US phone shows °F beside a chart in °C; put it in the label.
- **A counting ring with no `unit`.** It says 70.0% for 14 of 20.

## Field depth

- [[control-def]]: `formatValue` and the Value Formatters table, `unit`, `label`, `subtitle`.
- [[theming]]: the font keys and the size ladder.
- [[stat-tile]]: `valueSize`.

## Through the connector

A `readout` part takes its unit from the source (`source.unit`); the builder picks the control and its format. Change
one afterwards with `change_layout` `{op:'set', id:'<id>', field:'formatValue', value:'decimal:1'}` or
`field:'label'`.
