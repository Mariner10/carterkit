---
id: grid-and-sizes
title: Grid and sizes
answers: ["how big should a control be", "how many rows does a tab have", "how many columns", "why is my toggle cut off", "how tall is a cell", "what span should a gauge have", "how do I lay out for iPad or landscape"]
words: [grid, cell, position, span, row]
see: [layout-tree, groups, readouts, inputs]
---
# Grid and sizes

How big things should be: the grid every tab and group lays out on, how tall a span really is, and the smallest size
at which each control reads well. Most layouts that look unfinished have controls one row too short or a tab with
more than fits.

## In short

- A phone tab is **4 columns by at most 10 rows**. A row is 56 pt with an 8 pt gap, so a cell **n rows tall is
  64n − 8 pt**.
- A labelled toggle, stepper, picker, slider, segmented control, date picker, colour picker, text input or status
  dot is **2 rows tall**: its label sits above it.
- **Buttons are 1 row.** Big readouts (a gauge, a chart) are 3 to 5 rows; one of them per tab.
- **Things you compare get the same span**, side by side.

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

**Columns.** Use 4 on a phone (halves and quarters). Use 12 when a row needs thirds (three gauges at `[3, 4]` each)
or a finer split; 2 makes every control half the width. A group has its own columns, set by what it holds.

**Rows.** `rowHeight` is 56 by default and `spacing` 8, so heights add up like this:

| Rows | Height |
|---|---|
| 1 | 56 pt |
| 2 | 120 pt |
| 3 | 184 pt |
| 4 | 248 pt |
| 5 | 312 pt |
| 6 | 376 pt |
| 7 | 440 pt |
| 8 | 504 pt |
| 9 | 568 pt |
| 10 | 632 pt |

Ten rows is all an iPhone shows without scrolling; a longer tab hides its bottom. Split it into two tabs or move the
extra into a container (see [[containers]]).

**Grid or flow.** `mode: "grid"` (the default) places each control at its `position`. `"flow"` is the older
row-banded mode; don't use it for new layouts.

**Scale.** A group can draw its controls smaller or larger than the tab's with `grid.scale` (0.3 to 1.5, or
`"auto"`); see [[groups]].

**iPad and landscape.** In landscape a tab's columns double and its controls re-pack (`reflow: "auto"`); set
`reflow: "stretch"` to keep the portrait cells, wider. To place one control differently on an iPad-width page or
on a phone on its side, give it `regular` or `landscape` `{position, span}` (or `{hidden: true}`).

**Default sizes.** What each control gets when the editor adds it; a starting point, not a rule:

<!-- generated:sizes -->
| Control | Family | Default span | Height |
|---|---|---|---|
| `button` | Buttons | 1 row × 1 column | 56 pt |
| `canvas` | Inputs | 10 rows × 4 columns | 632 pt |
| `colorPicker` | Inputs | 1 row × 1 column | 56 pt |
| `compass` | Inputs | 7 rows × 3 columns | 440 pt |
| `datePicker` | Inputs | 2 rows × 2 columns | 120 pt |
| `joystick` | Inputs | 3 rows × 3 columns | 184 pt |
| `picker` | Inputs | 2 rows × 2 columns | 120 pt |
| `pinboard` | Inputs | 10 rows × 4 columns | 632 pt |
| `segmentedControl` | Inputs | 2 rows × 2 columns | 120 pt |
| `slider` | Inputs | 2 rows × 2 columns | 120 pt |
| `sortboard` | Inputs | 10 rows × 4 columns | 632 pt |
| `stepper` | Inputs | 2 rows × 2 columns | 120 pt |
| `textInput` | Inputs | 1 row × 2 columns | 56 pt |
| `toggle` | Inputs | 2 rows × 1 column | 120 pt |
| `touchpad` | Inputs | 4 rows × 4 columns | 248 pt |
| `cardList` | Readouts | 4 rows × 4 columns | 248 pt |
| `chat` | Readouts | 4 rows × 4 columns | 248 pt |
| `gauge` | Readouts | 2 rows × 2 columns | 120 pt |
| `keyValue` | Readouts | 3 rows × 4 columns | 184 pt |
| `label` | Readouts | 1 row × 2 columns | 56 pt |
| `list` | Readouts | 3 rows × 4 columns | 184 pt |
| `logConsole` | Readouts | 3 rows × 4 columns | 184 pt |
| `progressRing` | Readouts | 2 rows × 2 columns | 120 pt |
| `qrCode` | Readouts | 2 rows × 2 columns | 120 pt |
| `statTile` | Readouts | 3 rows × 2 columns | 184 pt |
| `statusLight` | Readouts | 2 rows × 1 column | 120 pt |
| `symbol` | Readouts | 2 rows × 2 columns | 120 pt |
| `boxPlot` | Charts | 3 rows × 4 columns | 184 pt |
| `chart` | Charts | 3 rows × 4 columns | 184 pt |
| `chord` | Charts | 3 rows × 3 columns | 184 pt |
| `gantt` | Charts | 3 rows × 4 columns | 184 pt |
| `graph` | Charts | 4 rows × 4 columns | 248 pt |
| `heatmap` | Charts | 3 rows × 4 columns | 184 pt |
| `pieChart` | Charts | 3 rows × 3 columns | 184 pt |
| `radar` | Charts | 3 rows × 3 columns | 184 pt |
| `sankey` | Charts | 3 rows × 4 columns | 184 pt |
| `sparkline` | Charts | 2 rows × 2 columns | 120 pt |
| `treemap` | Charts | 3 rows × 4 columns | 184 pt |
| `airplay` | Media | 1 row × 1 column | 56 pt |
| `arPosition` | Media | 4 rows × 2 columns | 248 pt |
| `camera` | Media | 3 rows × 4 columns | 184 pt |
| `image` | Media | 2 rows × 2 columns | 120 pt |
| `map` | Media | 4 rows × 4 columns | 248 pt |
| `model3d` | Media | 4 rows × 4 columns | 248 pt |
| `video` | Media | 4 rows × 3 columns | 248 pt |
| `webView` | Media | 4 rows × 4 columns | 248 pt |
| `accordion` | Layout | 3 rows × 2 columns | 184 pt |
| `carousel` | Layout | 3 rows × 2 columns | 184 pt |
| `divider` | Layout | 1 row × 4 columns | 56 pt |
| `flipCard` | Layout | 2 rows × 2 columns | 120 pt |
| `group` | Layout | 3 rows × 2 columns | 184 pt |
| `spacer` | Layout | 1 row × 1 column | 56 pt |
<!-- /generated:sizes -->

## Sizes that work

Measured in real-app renders of the sample layouts:

- If a labelled one-row control (segmented, switch toggle, stepper, flat slider, picker, date picker, colour picker,
  text input) has its own label, give it **2 rows**, or set `hideLabel` when its options say it all (Week / Month /
  Year). A status light as a dot stacks the same way; as a badge it fits one row. A progress ring in its bar look
  fits one row.
- If you need an on/off switch, use the **real switch at 2 rows** (half width is fine), never the toggle's button
  look: a small card with a tiny label and no visible on or off reads as broken.
- If you need a button, give it **1 row**: a 2-row button only floats a 36 pt pill in a taller cell.
- If a control hugs its content (a flip card, gantt, a collapsed accordion, a carousel page, a sortboard, a short
  list or log), **size the cell to the content**: about 26 pt a gantt task plus the axis, about 36 pt a list row
  plus the header; or give it more content (a log of 15 to 25 lines in a 6 to 9 row card).
- If you need a status badge with a word, give it **at least half the width**; a quarter cuts the word.
- If you need key-value chips, 3 or 4 chips need **2 rows**; a 2 × 2 grid of them needs **3 rows**.
- If you need three gauges in a row, use a **12-column grid at `[3, 4]` each**; radial sliders `[3, 2]` to `[4, 2]`
  or `[3, 4]` on 12 columns.
- If an accordion or form panel holds labelled controls, set **`rowHeight` 76** on the panel's grid.

## Examples

### Sized to read

A kitchen tab: two readings compared at the same size, a switch and a stepper at 2 rows each, a slider across the
full width, one button.

```json
{
 "title": "Kitchen",
 "icon": "fork.knife",
 "grid": {
  "columns": 4,
  "rows": 10
 },
 "children": [
  {
   "type": "statTile",
   "id": "kt-oven",
   "position": [
    0,
    0
   ],
   "span": [
    2,
    2
   ],
   "label": "Oven, °C",
   "formatValue": "decimal:0",
   "defaultValue": [
    20,
    90,
    150,
    180,
    180
   ],
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "kitchen"
     },
     "valuePath": "oven_c"
    }
   ]
  },
  {
   "type": "statTile",
   "id": "kt-fridge",
   "position": [
    0,
    2
   ],
   "span": [
    2,
    2
   ],
   "label": "Fridge, °C",
   "formatValue": "decimal:1",
   "defaultValue": [
    3.9,
    4.1,
    4.0,
    3.8,
    3.9
   ],
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "kitchen"
     },
     "valuePath": "fridge_c"
    }
   ]
  },
  {
   "type": "toggle",
   "id": "kt-fan",
   "position": [
    2,
    0
   ],
   "span": [
    2,
    2
   ],
   "label": "Extractor fan",
   "defaultValue": false,
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "fan",
     "on": "{{value}}"
    }
   },
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "kitchen"
     },
     "valuePath": "fan"
    }
   ]
  },
  {
   "type": "stepper",
   "id": "kt-timer",
   "position": [
    2,
    2
   ],
   "span": [
    2,
    2
   ],
   "label": "Timer, min",
   "min": 0,
   "max": 120,
   "step": 5,
   "defaultValue": 25,
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "timer",
     "minutes": "{{value}}"
    }
   },
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "kitchen"
     },
     "valuePath": "timer"
    }
   ]
  },
  {
   "type": "slider",
   "id": "kt-lights",
   "position": [
    4,
    0
   ],
   "span": [
    2,
    4
   ],
   "label": "Lights, %",
   "min": 0,
   "max": 100,
   "step": 5,
   "formatValue": "decimal",
   "defaultValue": 70,
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "lights",
     "level": "{{value}}"
    }
   },
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "kitchen"
     },
     "valuePath": "lights"
    }
   ]
  },
  {
   "type": "button",
   "id": "kt-off",
   "position": [
    6,
    0
   ],
   "span": [
    1,
    4
   ],
   "label": "Everything off",
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "all_off"
    }
   }
  }
 ]
}
```

Looks like: two equal cards across the top, the fan switch and the timer stepper side by side under them, each with
its title above, a full-width lights slider, and a one-row button at the bottom; seven of ten rows used.

### Too cramped

The same tab squeezed: the switch and the stepper are one row, so their titles push them out of their cells, and
the two readings are no longer the same size.

```json wrong
{
 "title": "Kitchen",
 "icon": "fork.knife",
 "grid": {
  "columns": 4,
  "rows": 10
 },
 "children": [
  {
   "type": "statTile",
   "id": "kt-oven",
   "position": [
    0,
    0
   ],
   "span": [
    1,
    1
   ],
   "label": "Oven, °C",
   "formatValue": "decimal:0",
   "defaultValue": [
    20,
    90,
    150,
    180,
    180
   ],
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "kitchen"
     },
     "valuePath": "oven_c"
    }
   ]
  },
  {
   "type": "statTile",
   "id": "kt-fridge",
   "position": [
    0,
    1
   ],
   "span": [
    1,
    3
   ],
   "label": "Fridge, °C",
   "formatValue": "decimal:1",
   "defaultValue": [
    3.9,
    4.1,
    4.0,
    3.8,
    3.9
   ],
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "kitchen"
     },
     "valuePath": "fridge_c"
    }
   ]
  },
  {
   "type": "toggle",
   "id": "kt-fan",
   "position": [
    2,
    0
   ],
   "span": [
    1,
    2
   ],
   "label": "Extractor fan",
   "defaultValue": false,
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "fan",
     "on": "{{value}}"
    }
   },
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "kitchen"
     },
     "valuePath": "fan"
    }
   ]
  },
  {
   "type": "stepper",
   "id": "kt-timer",
   "position": [
    2,
    2
   ],
   "span": [
    1,
    2
   ],
   "label": "Timer, min",
   "min": 0,
   "max": 120,
   "step": 5,
   "defaultValue": 25,
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "timer",
     "minutes": "{{value}}"
    }
   },
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "kitchen"
     },
     "valuePath": "timer"
    }
   ]
  },
  {
   "type": "slider",
   "id": "kt-lights",
   "position": [
    4,
    0
   ],
   "span": [
    2,
    4
   ],
   "label": "Lights, %",
   "min": 0,
   "max": 100,
   "step": 5,
   "formatValue": "decimal",
   "defaultValue": 70,
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "lights",
     "level": "{{value}}"
    }
   },
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "kitchen"
     },
     "valuePath": "lights"
    }
   ]
  },
  {
   "type": "button",
   "id": "kt-off",
   "position": [
    6,
    0
   ],
   "span": [
    1,
    4
   ],
   "label": "Everything off",
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "all_off"
    }
   }
  }
 ]
}
```

## Mistakes models make

- **Labelled inputs one row tall.** The label sits above the control and pushes it out of the cell. Give them 2 rows.
- **More than 10 rows on a tab.** The bottom is hidden on iPhone. Split the tab.
- **Comparable readings at different sizes.** Two numbers someone compares belong side by side at the same span.
- **Every control at its default size.** Defaults are a start; the large control of the tab gets 3 to 5 rows and
  the rest fit around it.
- **A 2-row button.** It floats a small pill in a tall empty cell; buttons are one row.

## Field depth

- [[grid-dimensions]]: `columns`, `rows`, `mode`, `rowHeight`, `spacing`, `scale`, `reflow`.
- [[control-def]]: `position`, `span`, `regular`, `landscape`, `hideLabel`.
- [[style-rules]]: the measured rules (`one-row-outgrow`, `max-rows-iphone`, `cell-height-64n-8`).

## Through the connector

The builder picks every span from the part's kind; a part has no size in the spec. To resize one control afterwards,
use `change_layout` `{op:'set', id:'<control id>', field:'span', value:[2, 4]}`, and to move it,
`{op:'move_part', ...}`. The connector's warnings name controls whose size hides their content; apply the option
they give.
