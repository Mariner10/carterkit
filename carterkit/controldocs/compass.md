---
type: compass
depth: complete
label: Compass
icon: location.north.circle.fill
category: input
defaultSpan: [7, 3]
addIntent: change
pickerCategory: Inputs
friendlyName: Action ring
oneLiner: Turn a ring to pick an action
aliases: [heading, direction, bearing, north, orientation, navigation]
starterPreset: {"label": "Ring"}
io:
  - emits: pucks
    when: hold
    title: When you aim at a puck
    field: compassConfig.pucks
    type: id
    says: the id of the puck you are aiming at
    example: "door"
    also: It sends after the needle stays within Tolerance of the puck for the Hold time; with a hold of 0 it sends at once. Each puck carries its own action
    since: "2.0.1"
  - emits: place
    when: drop
    title: When you drop a puck
    field: compassConfig.events.place
    type: json
    tokens: {"item": "the puck's id", "x": "its place across the ring", "y": "its place down the ring", "bearing": "its bearing in degrees"}
    says: the puck you dropped and its new bearing
    example: {"item": "door", "x": 0, "y": 0, "bearing": 90}
    also: Only when Editable is on; a layout event with every puck follows
    since: "2.0.1"
  - receives: value
    role: show
    type: number
    from: [sensor, hub, mqtt, http, store, default]
    says: a heading in degrees, 0 for north, turning clockwise
    reacts: the needle turns to it, and a puck fires when it is aimed at long enough
    example: 90
    since: "2.0.1"
  - sample: 40
    next: 130
states:
  - state: noCompass
    by: {"status": "unavailable", "detail": "This device has no compass."}
    says: The device has no compass, so a heading bound to the sensor never arrives and the control says why.
    shows: This device has no compass.
  - state: locationOff
    by: {"status": "permissionDenied", "detail": "heading"}
    says: iOS reports Location as off and gives no heading, so the control says Location is off with an Open Settings button. The next heading clears it.
  - state: interference
    by: {"status": "unavailable", "detail": "Too much magnetic interference for a heading. Move away from metal and magnets."}
    says: Something magnetic is too close for the compass to read a heading; the control says so until a heading arrives again.
    shows: Too much magnetic interference for a heading. Move away from metal and magnets.
fields:
  - name: haptic
    edit: look
    depth: hold
    under: label
    tab: action
    type: enum
    values: [none, light, medium, heavy, soft, rigid, selection, success, warning, error]
    description: Touch feedback on interaction (supported hardware)
    summary: Buzz when you use the ring
    does: Plays this haptic when a puck is picked up, dropped or fires; the action firing uses medium when not set.
    valueHelp: {"none": "no haptic", "light": "a small light tap", "medium": "a medium tap and the default for firing", "heavy": "a strong tap", "soft": "a rounded cushioned tap", "rigid": "a sharp firm tap", "selection": "a tiny tick like scrolling a picker", "success": "a success pattern", "warning": "a warning pattern", "error": "an error pattern"}
  - name: label
    edit: inline
    depth: surface
    title: Label
    type: string
    description: Header label
    summary: Title above the ring
    does: Shows this text as the title above the ring.
  - name: controlHeight
    effect: behavior
    edit: scrub
    depth: surface
    title: Height
    min: 100
    max: 1200
    step: 10
    type: number
    default: 420
    description: Rendered height in points (required in flow-mode grids)
    summary: How tall the ring is
    does: Sets the ring's height in points, which also sets its size since it is square.
  - name: tolerance
    effect: behavior
    edit: scrub
    depth: hold
    under: pucks
    title: Tolerance
    min: 1
    max: 90
    step: 1
    type: number
    default: 15
    description: Half-angle (°) within which the needle counts as pointing at a puck
    summary: How close the needle must aim
    does: Counts the needle as pointing at a puck when it is within this many degrees of it.
    group: compassConfig
  - name: dwell
    edit: scrub
    depth: hold
    under: pucks
    title: Hold time
    min: 0
    max: 10
    step: 0.1
    type: number
    default: 1.2
    description: Seconds to hold on a puck before its action fires (0 = instant)
    summary: How long to hold aim
    does: Waits this many seconds of steady aim at a puck before its action fires; 0 fires at once.
    group: compassConfig
  - name: tint
    edit: color
    depth: surface
    since: "2.0.1"
    title: Color
    tab: style
    type: color
    description: "Needle and accent color (default the theme accent); pucks keep their own tint"
    summary: The color of the needle
    does: Colors the needle and the ring accents; unset follows the theme accent color, and a puck's own tint still wins for that puck.
  - name: showCardinals
    edit: part
    depth: hold
    title: Letters
    type: bool
    default: true
    description: Draw N/E/S/W ticks
    summary: Show the N E S W letters
    does: Draws the N, E, S and W letters around the ring when on.
    group: compassConfig
  - name: cardinalSize
    edit: scrub
    depth: hold
    under: cardinalColor
    title: Letter size
    tab: style
    min: 8
    max: 40
    step: 1
    type: number
    default: 13
    description: Cardinal glyph point size
    summary: Size of the compass letters
    does: Sets the size of the N, E, S and W letters in points.
    group: compassConfig
  - name: cardinalColor
    edit: color
    depth: surface
    title: Letter color
    tab: style
    type: color
    description: "E/S/W cardinal color (default the theme's faint tertiary grey; all four letters share it, N included)"
    summary: Color of the compass letters
    does: Colors the N, E, S and W letters; all four letters (N included) use the theme's faint grey when not set; the Color chip does not recolor them.
    group: compassConfig
  - name: editable
    effect: behavior
    edit: part
    depth: hold
    title: Editable
    type: bool
    default: true
    description: Allow dragging pucks to re-bearing them
    summary: Let people move the pucks
    does: Lets you drag pucks around the ring to change their direction when on; off locks them all.
    group: compassConfig
  - name: events
    tab: advanced
    type: object
    description: events
    summary: What happens when a puck is moved
    does: Runs these actions when a puck is picked up, dropped or the layout changes.
    group: compassConfig
  - name: pucks
    chip: Pucks
    depth: surface
    type: object
    edit: rows
    columns: [{"name": "id", "title": "Id", "type": "string", "edit": "inline", "required": true, "default": "puck{n}"}, {"name": "label", "title": "Label", "type": "string", "edit": "inline"}, {"name": "icon", "title": "Symbol", "type": "string", "edit": "symbol"}, {"name": "tint", "title": "Tint", "type": "color", "edit": "color"}, {"name": "bearing", "title": "Bearing", "type": "number", "edit": "scrub", "required": true, "min": 0, "max": 359, "step": 5, "default": 0}, {"name": "locked", "title": "Locked", "type": "bool", "edit": "part"}]
    description: pucks
    summary: The actions around the ring
    does: Places one puck on the ring per entry at its bearing; aiming at it fires its action.
    group: compassConfig
themeFields:
  - use: accentColor
    since: "2.0.1"
    does: Colors the needle when no Color is set, default a soft indigo.
  - use: tertiaryColor
    since: "2.0.1"
    does: Colors the N, E, S and W letters when no letter color is set, default a dim white.
  - use: surfacePrimary
    since: "2.0.1"
  - use: cornerRadius
    since: "2.0.1"
  - use: borderColor
    since: "2.0.1"
  - use: borderWidth
    since: "2.0.1"
  - use: controlPadding
    since: "2.0.1"
  - use: foregroundColor
    since: "2.0.1"
colorSlots:
  - slot: needle
    default: primary
    alias: tint
    since: "2.0.1"
    summary: The color of the needle
    does: Fills the needle; until the layout picks a color it follows the primary role.
  - slot: cardinal
    default: tertiaryColor
    alias: compassConfig.cardinalColor
    since: "2.0.1"
    summary: The color of N, E, S and W
    does: Colors the four cardinal letters; until set it keeps the theme's tertiary text color.
  - slot: puck
    default: primary
    since: "2.0.1"
    summary: The color of the pucks
    does: Colors each puck that has no tint of its own; until set it follows the primary role.
---

# Compass

A heading-driven **action ring**. The device's live heading rotates a needle; you
arrange action **pucks** around the ring; when the needle points at a puck (within
`tolerance`) for `dwell` seconds, that puck's `action` fires. Point your phone at a
thing to trigger it — no tapping. Pucks can be **dragged** around the ring to
re-bearing them (firing pickup/place/layout), so the same control authors and runs.

The first spatial (Pattern-3) drag control: puck placements ride a bearing coordinate
(see [[#Events]]) and the whole ring speaks the [[actions]] convention.

## Type
`"compass"`

## Heading (required)

The needle is driven by the control's **own value** — bind the compass sensor:

```json
"sync": [{ "method": "sensor", "sensor": "heading" }]
```

The bound value is the heading in degrees (0 = N, clockwise). The compass asks for no permission of its own, but
iOS gives no heading while Location Services are off: the control then says Location is off and offers Settings. No compass hardware (e.g. the simulator)? Set a `defaultValue` (a number) to render a static needle
for testing.

## Sizing

Square control. In a `mode: "flow"` grid set `controlHeight` (e.g. 420); in a 2-D grid
give it a real `span`. See [[grid-dimensions]].

## Config (`compassConfig`)

| Field | Type | Description |
|-------|------|-------------|
| `pucks` | array | The action pucks (below). |
| `tolerance` | number | Half-angle (°) the needle must be within to "point at" a puck (default 15). |
| `dwell` | number | Seconds to hold before firing (default 1.2; 0 = instant on entry). |
| `showCardinals` | bool | N/E/S/W ticks (default true). |
| `editable` | bool | Drag pucks to re-bearing them (default true). |
| `events` | object | `pickup` / `place` / `layout` fired on puck drag. |

### Puck `{ id, label?, icon?, tint?, bearing, action?, locked? }`

| Field | Type | Description |
|-------|------|-------------|
| `bearing` | number | Where it sits, degrees (0 = N, clockwise). |
| `action` | object | Fired on point-and-dwell. `{{value}}` = the puck id. |
| `locked` | bool | Can't be dragged (still activatable). |

## Events

Puck **drag** fires `place` `{ item, x, y, bearing }` and `layout`
`{ points: { id: {x,y,bearing} }, changed }`. Puck
**activation** fires that puck's own `action`.

## Examples

### Point-to-run scenes
A three-puck ring where aiming the phone at a puck for a second runs that scene.

```json
{
  "type": "compass",
  "id": "action-ring",
  "position": [0, 0],
  "span": [7, 4],
  "controlHeight": 420,
  "label": "Action Ring",
  "defaultValue": 5,
  "compassConfig": {
    "tolerance": 20,
    "dwell": 1.0,
    "pucks": [
      { "id": "lights", "label": "Lights", "icon": "lightbulb.fill", "tint": "#FF9500", "bearing": 0,
        "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply",
                    "payload": { "target_name": "home", "type": "scene", "payload": { "name": "{{value}}" } } } },
      { "id": "music", "label": "Music", "icon": "music.note", "tint": "#FF2D55", "bearing": 90,
        "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply",
                    "payload": { "target_name": "home", "type": "scene", "payload": { "name": "{{value}}" } } } },
      { "id": "lock", "label": "Lock", "icon": "lock.fill", "tint": "#34C759", "bearing": 180,
        "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply",
                    "payload": { "target_name": "home", "type": "scene", "payload": { "name": "{{value}}" } } } }
    ]
  },
  "sync": [{ "method": "sensor", "sensor": "heading" }]
}
```

### Fast ring with strong feedback
A tighter ring that fires the instant you aim, buzzes firmly, and keeps its pucks fixed in place.
```json
{
  "type": "compass",
  "id": "quick-ring",
  "position": [0, 0],
  "span": [7, 4],
  "controlHeight": 360,
  "label": "Quick Ring",
  "haptic": "heavy",
  "defaultValue": 100,
  "compassConfig": {
    "tolerance": 10,
    "dwell": 0,
    "editable": false,
    "pucks": [
      { "id": "door", "label": "Door", "icon": "door.left.hand.closed", "bearing": 90,
        "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply",
                    "payload": { "target_name": "home", "type": "scene", "payload": { "name": "{{value}}" } } } },
      { "id": "garage", "label": "Garage", "icon": "car.fill", "bearing": 270, "locked": true,
        "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply",
                    "payload": { "target_name": "home", "type": "scene", "payload": { "name": "{{value}}" } } } }
    ]
  },
  "sync": [{ "method": "sensor", "sensor": "heading" }]
}
```

### Custom letters
A plain ring with larger orange compass letters, a longer hold and one puck at north to test aiming.
```json
{
  "type": "compass",
  "id": "letters-ring",
  "position": [0, 0],
  "span": [7, 4],
  "controlHeight": 400,
  "label": "Heading",
  "defaultValue": 0,
  "compassConfig": {
    "dwell": 2.5,
    "tolerance": 25,
    "showCardinals": true,
    "cardinalSize": 20,
    "cardinalColor": "#FF9500",
    "pucks": [
      { "id": "north", "label": "North", "icon": "arrow.up", "bearing": 0,
        "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply",
                    "payload": { "target_name": "home", "type": "scene", "payload": { "name": "{{value}}" } } } }
    ]
  },
  "sync": [{ "method": "sensor", "sensor": "heading" }]
}
```

> **Try it:** the bundled **`compass-demo`** layout has this ring (seeded to 5° so a
> needle shows in the simulator).

## Accessibility

Under VoiceOver each puck reads its bearing, **double-tap fires its action** (no
pointing needed), and the adjustable action (swipe up/down) rotates it 15° per step.

## Related
- [[sensors]] — the `heading` pipeline
- [[actions]] — puck actions and `{{value}}`
- [[sync]] · [[grid-dimensions]]
