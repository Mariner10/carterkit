---
id: control-a-room
title: Control a room
answers: ["how do I make a light switch panel", "which control for on and off", "how do I show a door is open", "how do I pick a scene", "how do I lay out a house with rooms", "how do I show where the lights are", "what goes on the first tab of a home control layout", "how do I add an all off button", "how do I log what changed"]
words: [layout, tab, control, group, hub, value, accent, theme pack, note]
see: [buttons, inputs, readouts, states, groups, containers, tabs-and-header, colour-map, house-rules]
tour: home-hub
---
# Control a room

A layout to control a room is for the person standing in the house, or on the sofa, who wants to see what is on, what
is open and what is locked, and to change it with one tap. It covers lights, doors, a fan, a thermostat, a garage
door. The first tab shows state; the controls follow; a log says what happened while you were out.

## In short

- Three tabs: **House** (the state of everything, with the scene), **Lights** (one switch per room) and
  **Log** (what changed and when).
- The large control is the state view: a pinboard over a plan of the floor, one pin for each light and door.
- The controls that fit are toggles for things that are on or off, a segmented control for scenes, status lights for
  doors, and one button for the last job of the night.
- Colour means state: one bright colour for a light that is on, one warning colour for a door left open, and
  nothing else bright.
- Look: a calm page where the accent appears only on what is active.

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

- **House** answers "is everything as I left it?". A headline in words (how many lights are on, what is open), the
  plan with its pins, the scene control, and the two or three numbers or doors that matter now.
- **Lights** (or Rooms) is the control tab: one toggle for each room, and a full-width button for "everything off".
  Group by room only when a room holds more than one device ([[groups]]).
- **Log** is the history: a chart of the evening's power and a log console of lights, doors and scenes.

### Controls that fit

| You need | Use |
|---|---|
| Something on or off, that you can change | a toggle as a real switch, half width and two rows ([[inputs]]) |
| Where a light or a door is | a pinboard over a plan, pins locked ([[layout]]) |
| One of a few scenes or modes | a segmented control, always visible ([[inputs]]) |
| A state you only read (locked, open) | a status light as a badge; pulse it for a fault ([[readouts]]) |
| Something to do once (all off) | a full-width filled button ([[buttons]]) |
| Raise or lower a figure (heat) | a stepper, or a thermostat control ([[inputs]]) |
| What changed, in order | a log console ([[readouts]]) |
| The house's power | a stat tile with a trend ([[readouts]]) |

### Key arrangements

A switch for each room, two across:

```json
[
  {"type": "toggle", "id": "r-kitchen", "position": [1, 0], "span": [2, 2], "label": "Kitchen",
   "icon": "frying.pan.fill", "defaultValue": true},
  {"type": "toggle", "id": "r-living", "position": [1, 2], "span": [2, 2], "label": "Living room",
   "icon": "sofa.fill", "defaultValue": true}
]
```

Looks like: two cards side by side, each with a room's icon, its name and a switch that is lit when the light is on.

Scenes as one control with the labels hidden:

```json
{"type": "segmentedControl", "id": "r-scene", "position": [7, 0], "span": [1, 4], "hideLabel": true,
 "label": "Scene", "options": ["morning", "away", "evening", "night"],
 "optionLabels": ["Morning", "Away", "Evening", "Night"],
 "optionIcons": ["sunrise", "figure.walk", "sunset", "moon.stars"], "defaultValue": "evening"}
```

Looks like: a full-width bar of four icons with words, the evening one picked.

Doors as badges, the open one pulsing:

```json
[
  {"type": "statusLight", "id": "r-front", "position": [8, 2], "span": [1, 2], "label": "Front", "style": "badge",
   "statusColors": {"locked": "#B9CCE8", "unlocked": "#FFE08A", "open": "#FFB547"}, "defaultValue": "locked"},
  {"type": "statusLight", "id": "r-back", "position": [9, 2], "span": [1, 2], "label": "Back", "style": "badge",
   "pulse": true, "statusColors": {"locked": "#B9CCE8", "unlocked": "#FFE08A", "open": "#FFB547"},
   "defaultValue": "open"}
]
```

Looks like: two small badges, "locked" in pale blue and "open" in amber, the second slowly pulsing.

Send every tap to one device name on the hub, so the hub can decide what a tap means. The layout only reports what
was pressed (a light, a door, a scene) and shows what the hub sends back.

### A tour of Home

<!-- generated:tour:home-hub:0 -->
Bare file: `docs/samples-draft/home-hub.json`, tab 1 of 3 (House); the tour leaves out wiring (`sync`, `action`) and iPad placements. The layout's own note: Its own blueprint look, pinned to dark: white lines on navy, square corners, monospaced type. Cyan is the one accent and means a light on; amber, pale yellow and pale blue appear only as a door's state. House, Lights, Log.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
  "title": "House",
  "icon": "house.fill",
  "grid": {"columns": 4, "rows": 10},
  "children": [
    {
      // The evening in one line: how many lights are on and what is open, so the plan below only has to confirm it. Headline style.
      "type": "label",
      "id": "hh-title",
      "position": [0, 0],
      "span": [1, 4],
      "text": "Thursday, 7:42 pm",
      "subtitle": "Five lights on · the back door is open",
      "style": "headline"
    },
    {
      // A pinboard over a faint plan, because where a light is matters as much as whether it is on. Pins are locked so a tap never moves one; cyan is on, amber an open door.
      "type": "pinboard",
      "id": "hh-plan",
      "position": [1, 0],
      "span": [6, 4],
      "label": "Downstairs · tap a light or a door",
      "pinboardConfig": {
        "background": "square.split.2x2",
        "surfaceAspect": 1.15,
        "hidePalette": true,
        "items": [
          {
            "id": "light-kitchen",
            "label": "Kitchen",
            "icon": "lightbulb.fill",
            "tint": "#3DD6FF",
            "x": 0.24,
            "y": 0.26,
            "locked": true
          },
          {
            "id": "light-living",
            "label": "Living",
            "icon": "lightbulb.fill",
            "tint": "#3DD6FF",
            "x": 0.74,
            "y": 0.24,
            "locked": true
          },
          {
            "id": "light-hall",
            "label": "Hall",
            "icon": "lightbulb.fill",
            "tint": "#3DD6FF",
            "x": 0.26,
            "y": 0.7,
            "locked": true
          },
          {
            "id": "light-dining",
            "label": "Dining",
            "icon": "lightbulb",
            "tint": "#E8F1FF59",
            "x": 0.74,
            "y": 0.7,
            "locked": true
          },
          {
            "id": "light-porch",
            "label": "Porch",
            "icon": "lightbulb.fill",
            "tint": "#3DD6FF",
            "x": 0.5,
            "y": 0.95,
            "locked": true
          },
          {
            "id": "door-back",
            "label": "Back door",
            "icon": "door.left.hand.open",
            "tint": "#FFB547",
            "x": 0.1,
            "y": 0.06,
            "locked": true
          },
          {
            "id": "door-patio",
            "label": "Patio",
            "icon": "door.sliding.left.hand.closed",
            "tint": "#B9CCE8",
            "x": 0.9,
            "y": 0.06,
            "locked": true
          },
          {
            "id": "door-garage",
            "label": "Garage",
            "icon": "door.garage.closed",
            "tint": "#B9CCE8",
            "x": 0.06,
            "y": 0.48,
            "locked": true
          },
          {
            "id": "door-front",
            "label": "Front",
            "icon": "door.left.hand.closed",
            "tint": "#B9CCE8",
            "x": 0.26,
            "y": 0.95,
            "locked": true
          }
        ]
      }
    },
    {
      // Four scenes, always visible, one tap each, so a segmented control rather than a picker. The icons carry the meaning, so the label is hidden.
      "type": "segmentedControl",
      "id": "hh-scene",
      "position": [7, 0],
      "span": [1, 4],
      "label": "Scene",
      "hideLabel": true,
      "options": ["morning", "away", "evening", "night"],
      "optionLabels": ["Morning", "Away", "Evening", "Night"],
      "optionIcons": ["sunrise", "figure.walk", "sunset", "moon.stars"],
      "defaultValue": "evening"
    },
    {
      // One number that matters now, with a trend so the oven and the dryer show as steps. Cyan, the accent, since power is the one reading here that is not a state.
      "type": "statTile",
      "id": "hh-power",
      "position": [8, 0],
      "span": [2, 2],
      "label": "House now",
      "unit": "kW",
      "formatValue": "decimal:1",
      "tint": "#3DD6FF",
      "statTileConfig": {"reference": 1.2, "invertDelta": true},
      "defaultValue": [0.4, 0.5, 1.6] // first 3 of 10
    },
    {
      // A door is a word (locked, unlocked, open), so a badge status light, not a stat tile. Pale blue locked, pale yellow unlocked, amber open, as on the plan.
      "type": "statusLight",
      "id": "hh-front",
      "position": [8, 2],
      "span": [1, 2],
      "label": "Front",
      "style": "badge",
      "statusColors": {"locked": "#B9CCE8", "unlocked": "#FFE08A", "open": "#FFB547"},
      "defaultValue": "locked"
    },
    {
      // Same badge as Front, but it pulses: a door left open is the one thing here that should catch the eye from across the room.
      "type": "statusLight",
      "id": "hh-back",
      "position": [9, 2],
      "span": [1, 2],
      "label": "Back",
      "style": "badge",
      "pulse": true,
      "statusColors": {"locked": "#B9CCE8", "unlocked": "#FFE08A", "open": "#FFB547"},
      "defaultValue": "open"
    }
  ]
}
```
<!-- /generated:tour:home-hub:0 -->

### Patterns

[[thermostat-stepper]], [[ceiling-fan-remote]], [[garage-door-remote]], [[doorbell-intercom]],
[[control-center-switches]], [[dense-four-column-deck]], [[nested-groups]] (rooms and devices) and [[group-cards]]
match. Home is the one worked example of a whole house.

## Mistakes models make

- **A button for each light.** A light is on or off and its state must show. Use a toggle, and keep buttons for
  something you do once ([[buttons]], [[inputs]]).
- **A row of unlabelled switches.** Each switch needs its room's name and an icon, or the page is a list of
  guesses.
- **Several bright colours.** If every device has its own colour, the one that matters (a door left open) is lost.
  Use one colour for "on" and one for "wrong" ([[colour-map]]).
- **State shown only as text.** A door's state belongs in a status light, with the open one pulsing, not in a label.
- **Putting the plan on a tab of its own.** The plan is the answer to "is everything fine?", so it belongs on the
  first tab with the headline ([[tabs-and-header]]).
- **Moveable pins.** On a plan that you tap, lock the pins, so a tap never drags one.

## Through the connector

A spec for `build_layout` is tabs, then sections, then parts. A part has a `kind` and may add `control` (any control
type) and `options` (its documented fields). A section is a header line, not a group card; add a group with
`change_layout` `{op:'add_part', tab:'<title>', part:{kind:'group', ...}}`. A room layout mostly uses the kinds
`toggle`, `picker`, `button`, `readout`, `log`, `stepper` and `text`; use `control: "pinboard"` on a part for the
plan.
