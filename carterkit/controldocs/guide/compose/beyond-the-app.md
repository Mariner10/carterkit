---
id: beyond-the-app
title: Beyond the app
answers: ["how do I make a home screen widget", "how do I put progress on the lock screen", "how do I use the Dynamic Island", "what is a live activity", "can a slider go in Control Center", "what is the glance block", "how many rows fit in a widget", "which controls does the lock screen show", "why is my island clipped", "how often do widgets update"]
words: [layout, control, hub, value, accent]
see: [data, states, house-rules, checking, readouts, buttons]
---
# Beyond the app

A layout can reach the places a person looks without opening the app: home-screen widgets, the lock screen, the Dynamic
Island and Control Center. They all come from one `glance` block on the layout, which points at controls by id and
keeps their values live while the app is closed. This page says what each surface can show and where it stops.

## In short

1. Design the surface first when the need is "tell me without opening the app": one number, one status, one verb.
2. A `glance` block is optional: a layout with none still gets a best-effort widget and Control Center buttons. Write
   one to choose what shows.
3. Every surface entry names a control by its `id` in `control`; an id that does not exist is dropped without a warning.
   Keep the ids in step with the layout.
4. Widgets and the island are small and cannot scroll: at most three rows in a widget, two in the island's expanded
   bottom, one `tile` in each compact region.
5. Control Center takes only a toggle and a button. Turn a slider into `step` or `set` buttons, and a picker into a
   `cycle`. Keep to three controls.

## How it works

### The glance block

`glance` sits beside `tabs` on the layout. Every field is optional.

| Field | What it does |
|---|---|
| `title`, `icon`, `tint` | Name, SF Symbol and accent of the surfaces (the layout's own by default). |
| `hero`, `slots` | The one control that stands for the layout on the smallest surfaces, and up to three more readings. |
| `widgets` | Home and lock-screen widgets, each a scene: rows of entries. |
| `liveActivity`, `island`, `lockScreen` | The Dynamic Island and the lock-screen banner of a running live activity. |
| `controls` | Control Center, lock-screen corner and Action button controls. |
| `live` | How live each surface is: `tier` (`realtime`, `fresh`, `periodic`, `manual`) and cadences. |

A scene is `{"rows": [[entry, entry], [entry]]}`. An entry is `{"tile": "<kind>", "control": "<control id>"}` with
optional `label`, `icon`, `tint`, `format` and `span`. The kinds are `value`, `gauge`, `ring`, `bar`, `light`,
`sparkline`, `text`, `icon`, `spacer`, `timer`, `freshness`, `toggle`, `button`, `step`, `open` and `image`. An entry
reads the control's own `label`, `unit`, `formatValue`, `min`, `max` and `statusColors`, so format the control well
first. A `gauge`, `ring`, `bar`, `sparkline` or `timer` needs a numeric control.

### Home-screen widgets

Declare each widget in `glance.widgets[]` with an `id`, `title`, `icon`, optional `families` and a `scene`. Leave out
`families` to offer every size. One scene serves every size; give a size its own scene under its name when the
re-flow is not what you want.

| Family | What a base scene draws | Presses |
|---|---|---|
| `systemSmall` | the first row only | yes |
| `systemMedium`, `systemLarge`, `systemExtraLarge` | the scene as written, up to 12 columns | yes |
| `accessoryRectangular` | the first row as plain values, monochrome | no |
| `accessoryCircular` | one entry: the first `gauge` or `ring`, else the first bound `value` | no |
| `accessoryInline` | one entry as "label value" | no |

Put the entries that matter most in the first row, because that is all the small widget shows. Widgets do not scroll
and refresh on iOS's budget: a `periodic` tier is almost free, `realtime` burns the budget.

### Live activities: the island

A live activity starts only when `"liveActivity": true` (or `live.activity.start` is `onConnect` or `remote`). The
relay keeps it updating while the app is closed. Limits from iOS: 4 KB of state per update, 8 hours a session, and a
person can turn live activities off per app.

| Region | Takes | Use |
|---|---|---|
| `compactLeading` | one entry | the icon (default) |
| `compactTrailing` | one entry, about 56 pt wide | a `ring`, `light`, `icon`, `timer` or short `value`; never a labelled gauge |
| `minimal` | one entry | a `light` or `ring`; it shows when another app shares the island |
| `expanded.leading`, `.trailing`, `.center` | one entry | an icon, `freshness`, a `timer` |
| `expanded.bottom` | a scene, at most two rows | two gauges and two controls |

Bind a `timer` entry to a unix-seconds time so it ticks on the device with no updates. Custom animation is ignored on
every surface; the entry's `effect` (`bounce`, `pulse`, `wiggle`, `rotate`, `breathe`, `variableColor`) and the rolling
numbers are the motion that works. Pick one `hero` for the compact trailing region and keep the rest for the expanded
view.

### The lock screen

Three things live there, in three places: the banner of a running live activity (`lockScreen`, a scene, defaulting to
`expanded.bottom`), accessory widgets (`widgets[]` with `accessory*` families), and corner controls (`controls[]`,
placed by the person). Write `lockScreen` when the banner should show more than the island can: two or three rows fit.
Pressable entries (`toggle`, `button`, `step`) show on the banner only for controls you declared in `glance.controls`.
Accessory widgets are monochrome, so a number reads and an arc smudges; put the meaning in a word or a number.

### Control Center

Apple gives Control Center two templates, a toggle and a button. Declare them in `glance.controls[]`:

| Kind | Shows | A press sends |
|---|---|---|
| `toggle` | on or off, styled by `on` and `off` (`label`, `icon`, `tint`) | the opposite state |
| `button` | a label and icon | the bound control's action, or an `event` and `payload` |
| `cycle` | the current entry of `states` | the next state |
| `step` | the bound control's value | its value plus `delta`, within `min` and `max` |
| `set` | a label | one fixed `value` |

The person places every control by hand; the app can only offer it. Presses work with the app closed and queue for 24
hours when offline. Give a toggle on and off labels and icons so it reads without colour.

## Works with

- [[data]]: the controls a surface binds need a `defaultValue` and a `sync`, so the surface has a value on its first
  frame.
- [[states]]: a surface greys a value that goes stale; set `live.activity.stale` so a quiet feed does not look safe.
- [[readouts]] and [[buttons]]: the controls a surface mirrors.

## Where its colours show

`glance.tint` (the layout's `accentColor` if left out) colours the surfaces. A `light` entry takes the control's
`statusColors`. Entries draw in the app's glass look; lock-screen accessories are drawn in the system's monochrome.

## Examples

### A home-screen widget

A room's temperature: a medium widget with a trend, a small one with one dial.

```json
{
 "name": "Living room", "version": 1, "headerTitle": "LIVING · ROOM",
 "accentColor": "#5AC8FA",
 "theme": { "accentColor": "#5AC8FA" },
 "appearance": { "colorScheme": "dark" },
 "tabs": [
  { "title": "Now", "icon": "thermometer.medium", "grid": { "columns": 4, "rows": 4 },
    "children": [
     { "type": "gauge", "id": "room-temp", "position": [0, 0], "span": [2, 2], "label": "Temperature, °C",
       "min": 10, "max": 30, "formatValue": "decimal:1", "defaultValue": 21.4 },
     { "type": "gauge", "id": "room-hum", "position": [0, 2], "span": [2, 2], "label": "Humidity, %",
       "min": 0, "max": 100, "formatValue": "decimal", "defaultValue": 46 },
     { "type": "sparkline", "id": "room-trend", "position": [2, 0], "span": [2, 4], "label": "Temperature today, °C",
       "defaultValue": [20.2, 20.6, 21.0, 21.4, 21.8, 21.4] }
    ] }
 ],
 "glance": {
  "title": "Living room", "icon": "thermometer.medium", "hero": "room-temp",
  "live": { "tier": "periodic" },
  "widgets": [
   { "id": "room", "title": "Room", "icon": "thermometer.medium", "families": ["systemSmall", "systemMedium"],
     "scene": { "rows": [
      [ { "tile": "gauge", "control": "room-temp" }, { "tile": "gauge", "control": "room-hum" } ],
      [ { "tile": "sparkline", "control": "room-trend", "span": 2 } ] ] },
     "systemSmall": { "rows": [ [ { "tile": "gauge", "control": "room-temp" } ] ] } }
  ]
 }
}
```

Looks like: a medium widget with two dials over a day's trend line; the small widget is one temperature dial, not a
cropped medium.

### A live activity on the island and lock screen

A print job: a progress ring on the island, a state dot when another app shares it, two gauges and a count-down below.

```json
{
 "name": "Printer", "version": 1, "headerTitle": "PRINTER · MK4",
 "accentColor": "#FF9F0A",
 "theme": { "accentColor": "#FF9F0A" },
 "appearance": { "colorScheme": "dark" },
 "tabs": [
  { "title": "Job", "icon": "printer.fill", "grid": { "columns": 4, "rows": 4 },
    "children": [
     { "type": "progressRing", "id": "progress", "position": [0, 0], "span": [2, 2], "label": "Done",
       "min": 0, "max": 100, "unit": "%", "defaultValue": 42 },
     { "type": "gauge", "id": "nozzle", "position": [0, 2], "span": [2, 2], "label": "Nozzle, °C",
       "min": 0, "max": 300, "formatValue": "decimal", "defaultValue": 215 },
     { "type": "gauge", "id": "bed", "position": [2, 0], "span": [2, 2], "label": "Bed, °C",
       "min": 0, "max": 120, "formatValue": "decimal", "defaultValue": 60 },
     { "type": "statusLight", "id": "state", "position": [2, 2], "span": [2, 2], "label": "State",
       "statusColors": { "printing": "#30D158", "paused": "#FFD60A" }, "defaultValue": "printing" }
    ] }
 ],
 "glance": {
  "title": "Printer", "icon": "printer.fill", "hero": "progress", "liveActivity": true,
  "live": { "tier": "fresh", "activity": { "stale": 120 } },
  "island": {
   "compactLeading": { "tile": "icon" },
   "compactTrailing": { "tile": "ring", "control": "progress" },
   "minimal": { "tile": "light", "control": "state" },
   "expanded": { "bottom": { "rows": [ [ { "tile": "gauge", "control": "nozzle" }, { "tile": "gauge", "control": "bed" } ] ] } }
  },
  "lockScreen": { "rows": [
   [ { "tile": "ring", "control": "progress" }, { "tile": "gauge", "control": "nozzle" }, { "tile": "gauge", "control": "bed" } ]
  ] }
 }
}
```

Looks like: a small ring beside the camera cut-out, a coloured dot when another app takes the island; pressed open, two
temperature dials; on the lock screen a banner with the ring and both dials.

### Control Center switches

A garage door: a button and a light switch, each placed by the person in Control Center or on the lock screen.

```json
{
 "name": "Garage", "version": 1, "headerTitle": "GARAGE · DOOR",
 "accentColor": "#FFB340",
 "theme": { "accentColor": "#FFB340" },
 "appearance": { "colorScheme": "dark" },
 "tabs": [
  { "title": "Door", "icon": "door.garage.closed", "grid": { "columns": 4, "rows": 4 },
    "children": [
     { "type": "button", "id": "door-open", "position": [0, 0], "span": [2, 4], "label": "Open or close",
       "action": { "method": "meshsocket", "mode": "broadcast", "event": "broadcast_request",
                   "payload": { "msg_type": "garage_door", "toggle": true } } },
     { "type": "toggle", "id": "door-light", "position": [2, 0], "span": [2, 4], "label": "Garage light",
       "defaultValue": false,
       "action": { "method": "meshsocket", "mode": "broadcast", "event": "broadcast_request",
                   "payload": { "msg_type": "garage_light", "on": "{{value}}" } } }
    ] }
 ],
 "glance": {
  "title": "Garage", "icon": "door.garage.closed",
  "controls": [
   { "id": "door", "kind": "button", "label": "Door", "icon": "door.garage.open", "control": "door-open" },
   { "id": "light", "kind": "toggle", "label": "Light", "control": "door-light",
     "on": { "label": "Lit", "icon": "lightbulb.fill", "tint": "#FFB340" },
     "off": { "label": "Dark", "icon": "lightbulb" } }
  ]
 }
}
```

Looks like: two controls in the Control Center gallery, a Door button and a Light switch that reads Lit or Dark; the
same two can sit in the lock screen's corners.

## Mistakes models make

- **A slider or text field as a Control Center control.** iOS has only a toggle and a button. Use `step`, `set` or
  `cycle` buttons.
- **A gauge with a label in a compact region.** It is about 56 pt wide and clips. Use a `ring`, a `light` or a short `value`.
- **Three rows in the island's expanded bottom.** The island has a hard height and clips. Keep two rows.
- **One scene cropped to every widget size.** The small widget shows only the first row: write its own scene.
- **Entries naming ids that are not in the layout.** They are dropped, so the widget is blank. Copy the ids.
- **`realtime` for a slow reading.** It burns the live-activity and widget budget. Use `fresh`, or `periodic` for a
  reading that changes slowly.

## Field depth

- [[glance]]: the whole block, entry kinds and fields, liveness tiers.
- [[widgets]]: families, per-size scenes, validation rules.
- [[live-activity]]: island regions, liveness tiers and floors, remote start.
- [[lock-screen]]: the banner, accessory families, corner controls.
- [[control-center]]: control kinds, value display, delivery.
- Worked layouts: [[home-screen-widget-readout]], [[storm-alert-board]], [[control-center-switches]],
  [[ev-charge-live-activity]], [[printer-job-live-activity]], [[eta-countdown-live-activity]].

## Through the connector

A spec's `surfaces` (home-screen widgets, the Live Activity, Control Center controls) becomes the layout's `glance` block; the builder checks each against the surface's limits, and an error names the limit (a small widget's rows, the island's room). `get_catalog('surfaces')` lists the surfaces, sizes and limits, and `render` with a surface size (`widget_s`, `widget_m`, `widget_l`, `lock`, `island`, `control`) shows it.
