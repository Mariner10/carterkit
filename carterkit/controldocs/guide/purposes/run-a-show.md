---
id: run-a-show
title: Run a show
answers: ["how do I make a control desk for a live event", "how big should the GO button be", "how do I show what is coming next", "how do I show who is standing by", "how do I keep a layout readable in the dark", "how do I log what happened", "how do I show how far through something we are", "how do I stop a wrong tap"]
words: [layout, tab, control, group, card, hub, value, accent]
see: [buttons, readouts, charts, inputs, house-rules, states, motion, themes, colour-map]
tour: stage-manager
---
# Run a show

A show layout is a call desk for something that runs once, in order, with people waiting on you: a theatre cue list, a
live stream, a wedding schedule, a conference. It is for the one person who says "go". They look at it in poor light,
for a second at a time, and a wrong tap costs more than a slow one.

## In short

- Three tabs: the next thing (and GO), the show so far (order and log), and the crew (who is where).
- One large control on the first tab: the number of the next cue as a stat tile, the biggest thing on the page.
- One large filled button for GO. Everything else that can act is outlined, smaller or behind a switch.
- Status lights for who is standing by, in three shades of one colour, with a pulse when a standby arrives.
- A dark layout with one accent. Colours that mean standby, go and clear are shades of the accent; a hold is the one
  warning colour.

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

- **Cues.** What comes next: its number, the line it goes on, who is standing by and GO. Hold and back one cue sit
  beside GO, outlined. Nothing else lives here.
- **Show.** The whole evening on a gantt, how far through the act the calls are, and a log of every call with its time.
  This is read between cues and written up afterwards.
- **Crew.** Who calls whom as a graph, the headset channels as chips, and the two switches that are set once a night.

### Controls that fit

- The one number read before the call: a stat tile with a large `valueSize` ([[readouts]]).
- Who is ready: large status lights, one per department ([[readouts]]).
- The call itself: a large filled button; the others outlined ([[buttons]]).
- Which part of the show it is: a segmented control, because there are only a few and all should show ([[inputs]]).
- How far through: a progress ring in its bar style ([[readouts]]).
- The running order over time: a gantt; the cues called: a log console ([[charts]], [[readouts]]).
- Who calls whom: a graph; who is on which channel: key value chips ([[charts]], [[readouts]]).
- Two things switched once: a toggle each ([[inputs]]).

### Key arrangements

A group of three standby lights that pulses inward when any standby arrives:

```json
{
  "type": "group", "id": "sm-standby", "position": [5, 0], "span": [3, 4], "label": "Standing by",
  "pulse": {"event": "broadcast", "filter": {"msg_type": "standby"}, "direction": "inward", "color": "#FF2A1A",
            "spread": 0.1, "duration": 0.9, "curve": "snappy"},
  "grid": {"columns": 3, "rows": 2},
  "children": [
    {"type": "statusLight", "id": "sm-lx", "position": [0, 0], "span": [2, 1], "label": "Lighting",
     "size": "large", "pulse": true, "defaultValue": "standby",
     "statusColors": {"standby": "#FF2A1A", "go": "#FFD0C8", "clear": "#FF9C8F40"}},
    {"type": "statusLight", "id": "sm-snd", "position": [0, 1], "span": [2, 1], "label": "Sound",
     "size": "large", "pulse": true, "defaultValue": "standby",
     "statusColors": {"standby": "#FF2A1A", "go": "#FFD0C8", "clear": "#FF9C8F40"}},
    {"type": "statusLight", "id": "sm-fly", "position": [0, 2], "span": [2, 1], "label": "Fly",
     "size": "large", "pulse": true, "defaultValue": "clear",
     "statusColors": {"standby": "#FF2A1A", "go": "#FFD0C8", "clear": "#FF9C8F40"}}
  ]
}
```

Looks like: one card with three large dots in a row. Lighting and sound glow red, fly is dim, and the card gives a
quick pulse inwards when a department answers.

GO beside two smaller buttons, in their own columns:

```json
[
  {"type": "button", "id": "sm-go", "position": [8, 0], "span": [1, 4], "label": "GO", "icon": "play.fill",
   "style": "filled", "size": "large", "haptic": "heavy"},
  {"type": "button", "id": "sm-hold", "position": [9, 0], "span": [1, 2], "label": "Hold", "icon": "pause.fill",
   "style": "outlined"},
  {"type": "button", "id": "sm-back", "position": [9, 2], "span": [1, 2], "label": "Back one cue",
   "icon": "backward.end.fill", "style": "outlined"}
]
```

Looks like: a full-width filled GO button with a heavy tap, and under it two half-width outlined buttons that are
clearly second to it.

### A tour of Stage Manager

<!-- generated:tour:stage-manager:0 -->
Bare file: `docs/samples-draft/stage-manager.json`, tab 1 of 3 (Cues); the tour leaves out wiring (`sync`, `action`) and iPad placements. The layout's own note: Darkroom-safelight pack, pinned to dark, so eyes stay used to the wings. Safelight red is the one accent; shades of red mean standby, go and clear, and amber is only a hold. Tabs: the next cue, the show so far, the crew.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
  "title": "Cues",
  "icon": "light.beacon.max.fill",
  "grid": {"columns": 4, "rows": 10},
  "children": [
    {
      // A segmented control, not a picker, because there are only three parts of the show and all three should be visible at once. It sets which cue list is live.
      "type": "segmentedControl",
      "id": "sm-act",
      "position": [0, 0],
      "span": [1, 4],
      "label": "Part of the show",
      "hideLabel": true,
      "options": ["act1", "interval", "act2"],
      "optionLabels": ["Act 1", "Interval", "Act 2"],
      "defaultValue": "act2"
    },
    {
      // A stat tile at 64 point, the biggest thing on the page: the one number read before saying go. No trend line; the red glow is the safelight accent.
      "type": "statTile",
      "id": "sm-next",
      "position": [1, 0],
      "span": [3, 4],
      "label": "Next cue · lighting",
      "formatValue": "decimal:0",
      "valueSize": 64,
      "tint": "#FF2A1A",
      "glowRadius": 10,
      "statTileConfig": {"showSparkline": false},
      "defaultValue": 47
    },
    {
      // The line the cue goes on, with the other cues on it underneath. A headline label because it is read, not watched.
      "type": "label",
      "id": "sm-line",
      "position": [4, 0],
      "span": [1, 4],
      "text": "“Then let it be tonight.”",
      "subtitle": "LX 47, Sound 22 on Juliet's exit · page 58",
      "style": "headline"
    },
    {
      // A group so the three departments share one card that pulses inward whenever a standby arrives. Three columns, one per department.
      "type": "group",
      "id": "sm-standby",
      "position": [5, 0],
      "span": [3, 4],
      "label": "Standing by",
      "pulse": {
        "event": "broadcast",
        "filter": {"msg_type": "standby"},
        "direction": "inward",
        "color": "#FF2A1A",
        "spread": 0.1,
        "duration": 0.9,
        "curve": "snappy"
      },
      "grid": {"columns": 3, "rows": 2},
      "children": [
        {
          // A large status light that pulses. Three shades of red say standing by, go and clear, so nobody in the dark wings learns a new colour. The same size for all three departments so they read together.
          "type": "statusLight",
          "id": "sm-lx",
          "position": [0, 0],
          "span": [2, 1],
          "label": "Lighting",
          "size": "large",
          "pulse": true,
          "statusColors": {"standby": "#FF2A1A", "go": "#FFD0C8", "clear": "#FF9C8F40"},
          "defaultValue": "standby"
        },
        {
          // A large status light that pulses. Three shades of red say standing by, go and clear, so nobody in the dark wings learns a new colour. The same size for all three departments so they read together.
          "type": "statusLight",
          "id": "sm-snd",
          "position": [0, 1],
          "span": [2, 1],
          "label": "Sound",
          "size": "large",
          "pulse": true,
          "statusColors": {"standby": "#FF2A1A", "go": "#FFD0C8", "clear": "#FF9C8F40"},
          "defaultValue": "standby"
        },
        {
          // A large status light that pulses. Three shades of red say standing by, go and clear, so nobody in the dark wings learns a new colour. The same size for all three departments so they read together.
          "type": "statusLight",
          "id": "sm-fly",
          "position": [0, 2],
          "span": [2, 1],
          "label": "Fly",
          "size": "large",
          "pulse": true,
          "statusColors": {"standby": "#FF2A1A", "go": "#FFD0C8", "clear": "#FF9C8F40"},
          "defaultValue": "clear"
        }
      ]
    },
    {
      // The widest button on the page, large and filled, with a heavy tap, because GO is the one action that matters. Hold and back are outlined so they never compete with it.
      "type": "button",
      "id": "sm-go",
      "position": [8, 0],
      "span": [1, 4],
      "label": "GO",
      "icon": "play.fill",
      "style": "filled",
      "size": "large",
      "tint": "#FF2A1A",
      "haptic": "heavy"
    },
    {
      // Outlined, so it is clearly second to GO. Half height, sitting above back one cue in the same column.
      "type": "button",
      "id": "sm-hold",
      "position": [9, 0],
      "span": [1, 2],
      "label": "Hold",
      "icon": "pause.fill",
      "style": "outlined",
      "tint": "#FF2A1A"
    },
    {
      // Outlined and half height under hold: back one cue is rare and must be hard to hit by mistake.
      "type": "button",
      "id": "sm-back",
      "position": [9, 2],
      "span": [1, 2],
      "label": "Back one cue",
      "icon": "backward.end.fill",
      "style": "outlined",
      "tint": "#FF2A1A"
    }
  ]
}
```
<!-- /generated:tour:stage-manager:0 -->

### Patterns

- [[live-event-console]]: a log of lines as they arrive, the model for the log of cues.
- [[session-timer]]: start, stop and progress, when the show is a timed session.
- [[split-tab-per-job]] and [[tabs-by-task]]: why the next cue, the log and the crew are three tabs.

## Mistakes models make

- **Two filled buttons.** If GO and Hold are both filled, the eye has to choose. One filled button; the rest outlined.
- **GO the same size as everything else.** The one action that matters is the widest thing that can be tapped.
- **A bright layout.** A desk read in the dark must not dazzle. Pin the layout to dark and keep the colours low.
- **A different colour for every state.** Standby, go and clear are three shades of one colour, so nobody has to learn
  a palette in the wings. Keep a second colour for the one real warning, a hold.
- **The next cue as a small label.** It is the thing read before the call. Make it the biggest number on the page.
- **Putting the crew switches next to GO.** Things switched once a night go on their own tab, where they cannot be
  hit by mistake.

## Through the connector

A spec for `build_layout` is tabs, then sections, then parts. A part has a `kind` (header, text, readout, toggle,
slider, stepper, picker, button, entry, log, chart, map, ring, list, link) and may add `control` (any control type)
and `options` (its documented fields). A section is a header line, not a group card: add a group with
`change_layout` `{op:'add_part', tab:'<title>', part:{kind:'group', ...}}`. A show desk mostly uses `button`,
`readout`, `log`, `ring`, `chart` and `toggle`.
