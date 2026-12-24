---
type: touchpad
label: Touch Pad
icon: hand.draw
category: controls
since: "2.0.1"
defaultSpan: [4, 4]
addIntent: change
pickerCategory: Inputs
friendlyName: Touch pad
oneLiner: A touch surface that sends your gestures
aliases: [trackpad, remote, swipe, gesture, pointer, cursor, mouse, jog, scrub, dpad, apple tv, clicker]
depth: complete
starterPreset: {"label": "Remote"}
io:
  - emits: value
    when: change
    title: Each gesture
    type: json
    says: the gesture you made and its details, as one small object
    example: {"gesture": "swipe", "dir": "left", "step": 2, "speed": 640}
    also: Taps and steps send at once; move, drag, scroll, scrub, pinch and twist send at most once per send rate, with the travel in between added up
    since: "2.0.1"
  - emits: tap
    when: tap
    title: When you tap
    field: touchpadConfig.events.tap
    type: json
    tokens: {"x": "how far across, 0 to 1", "y": "how far down, 0 to 1"}
    says: a tap, with where it landed
    example: {"gesture": "tap", "x": 0.31, "y": 0.62}
    also: With double tap on, it waits a quarter of a second first
    since: "2.0.1"
  - emits: doubleTap
    when: tap
    title: When you double tap
    field: touchpadConfig.events.doubleTap
    type: json
    tokens: {"x": "how far across, 0 to 1", "y": "how far down, 0 to 1"}
    says: a double tap, with where it landed
    example: {"gesture": "doubleTap", "x": 0.5, "y": 0.5}
    also: No tap is sent for the two taps
    since: "2.0.1"
  - emits: longPress
    when: hold
    title: When you press and hold
    field: touchpadConfig.events.longPress
    type: json
    tokens: {"x": "how far across, 0 to 1", "y": "how far down, 0 to 1"}
    says: a long press, with where it landed
    example: {"gesture": "longPress", "x": 0.5, "y": 0.5}
    also: Sent when the hold time passes, while the finger is still down
    since: "2.0.1"
  - emits: longPressEnd
    when: release
    title: When a long press ends
    field: touchpadConfig.events.longPressEnd
    type: json
    tokens: {"x": "how far across, 0 to 1", "y": "how far down, 0 to 1", "duration": "how long the finger was down, in seconds"}
    says: the end of a long press, with how long it was held
    example: {"gesture": "longPressEnd", "x": 0.5, "y": 0.5, "duration": 1.2}
    also: Sent when the finger lifts after a long press; use it to stop what the long press started
    since: "2.0.1"
  - emits: swipe
    when: change
    title: When you swipe
    field: touchpadConfig.events.swipe
    type: json
    tokens: {"dir": "up, down, left or right", "step": "the step number in this touch", "repeat": "the repeat number while held", "speed": "finger speed in points per second"}
    says: one swipe step and its direction; use {{dir}} so one action covers all four
    example: {"gesture": "swipe", "dir": "left", "step": 2, "speed": 640}
    also: Remote mode; sent for every step of a long drag and for every repeat while the finger rests
    since: "2.0.1"
  - emits: flick
    when: release
    title: When you flick
    field: touchpadConfig.events.flick
    type: json
    tokens: {"dir": "up, down, left or right", "speed": "finger speed in points per second"}
    says: a quick flick and its direction; use {{dir}} so one action covers all four
    example: {"gesture": "flick", "dir": "up", "speed": 900}
    also: Remote mode; a fast lift before any swipe step was made
    since: "2.0.1"
  - emits: edgeTap
    when: tap
    title: When you tap an edge
    field: touchpadConfig.events.edgeTap
    type: json
    tokens: {"edge": "up, down, left or right", "repeat": "the repeat number while held"}
    says: the edge that was tapped; use {{edge}} so one action covers all four
    example: {"gesture": "edgeTap", "edge": "up"}
    also: With press repeat on, holding the edge sends it again and again
    since: "2.0.1"
  - emits: zoneTap
    when: tap
    title: When you tap a zone
    field: touchpadConfig.events.zoneTap
    type: json
    tokens: {"zone": "the zone's name", "x": "how far across, 0 to 1", "y": "how far down, 0 to 1"}
    says: the zone that was tapped; use {{zone}} so one action covers every zone
    example: {"gesture": "zoneTap", "zone": "menu", "x": 0.75, "y": 0.7}
    also: Sent in place of a tap when the touch lands inside a zone
    since: "2.0.1"
  - emits: twoFingerTap
    when: tap
    title: When you tap with two fingers
    field: touchpadConfig.events.twoFingerTap
    type: json
    says: a two-finger tap
    example: {"gesture": "twoFingerTap"}
    also: Two fingers down and up within a third of a second without travelling
    since: "2.0.1"
  - emits: threeFingerTap
    when: tap
    title: When you tap with three fingers
    field: touchpadConfig.events.threeFingerTap
    type: json
    says: a three-finger tap
    example: {"gesture": "threeFingerTap"}
    also: Only when three-finger tap is switched on in the pad's gestures
    since: "2.0.1"
  - emits: ring
    when: change
    title: When you circle the rim
    field: touchpadConfig.events.ring
    type: json
    tokens: {"step": "1 for a step clockwise, -1 for a step back", "total": "the steps of this touch, added up"}
    says: one step of a finger circling the rim; use {{step}} so one action covers both ways
    example: {"gesture": "ring", "step": 1, "total": 4}
    also: Only when ring is switched on in the pad's gestures; one step for every 15 degrees
    since: "2.0.1"
  - emits: scrub
    when: change
    title: When you scrub
    field: touchpadConfig.events.scrub
    type: json
    tokens: {"delta": "signed steps since the last event", "total": "the steps of this touch, added up", "fine": "1 on the line, towards 0 as the finger slides away"}
    says: scrub steps left or right; use {{delta}} to move by them
    example: {"gesture": "scrub", "delta": 2, "total": 7, "fine": 1}
    also: Scrub mode; at most once per send rate, with the steps in between added up
    since: "2.0.1"
  - emits: drag
    when: change
    title: When you press, hold and drag
    field: touchpadConfig.events.drag
    type: json
    tokens: {"phase": "began, changed or ended", "dx": "travel across since the last event", "dy": "travel down since the last event", "x": "how far across, 0 to 1", "y": "how far down, 0 to 1"}
    says: the travel of a press-and-drag and its phase; use {{phase}} to tell began, changed and ended apart
    example: {"gesture": "drag", "x": 0.42, "y": 0.5, "dx": 12, "dy": -3, "phase": "changed"}
    also: Pointer mode; follows a long press that then moves, at most once per send rate
    since: "2.0.1"
  - receives: status
    role: show
    type: json
    shape: {"title": "text?", "symbol": "text?", "hint": "text?", "x": "number?", "y": "number?", "progress": "number?"}
    from: [hub, mqtt, http, default]
    says: what the pad is controlling, a hint, a cursor position and a progress, all optional
    reacts: the title and symbol show at the top, the hint at the bottom, the cursor as a dot and the progress as a thin bar; keys a message leaves out are not shown
    example: {"title": "Living Room TV", "symbol": "tv", "hint": "swipe to browse"}
    since: "2.0.1"
  - sample: {"title": "Office lamp", "hint": "ready", "progress": 0.4}
    next: {"title": "Office lamp", "hint": "on", "progress": 0.8}
fields:
  - name: label
    edit: inline
    depth: surface
    title: Label
    type: string
    description: A name at the top of the pad, until the hub sends a title
    summary: The name on the pad
    does: Shows this text at the top of the pad in the label font size; a title from the hub takes its place.
  - name: mode
    group: touchpadConfig
    effect: behavior
    edit: look
    depth: surface
    title: Mode
    type: enum
    values: [remote, pointer, scrub]
    default: remote
    description: "What one finger's drag means: remote (swipe steps), pointer (a move stream) or scrub (left-right steps)"
    summary: What a drag does
    does: Chooses whether a drag sends swipe steps like a TV remote, a stream of movement for a cursor, or left-right steps for scrubbing.
    valueHelp: {"remote": "a drag sends one swipe per step distance, a hold after a swipe repeats it faster and faster, a quick short drag is a flick", "pointer": "a drag sends move events with the travel and speed, then moveEnd with the velocity; a long press that then moves sends drag events, for carrying something", "scrub": "left-right travel sends signed scrub steps; sliding the finger up or down away from the line makes it finer"}
    valueTitles: {"remote": "Remote", "pointer": "Pointer", "scrub": "Scrub"}
    valueSymbols: {"remote": "appletvremote.gen4", "pointer": "cursorarrow", "scrub": "slider.horizontal.below.rectangle"}
  - name: gestures
    group: touchpadConfig
    edit: choices
    depth: surface
    title: Gestures
    type: array
    values: [tap, doubleTap, longPress, swipe, flick, edgeTap, twoFingerTap, scroll, ring, pinch, twist, threeFingerTap, pressRepeat]
    default: [tap, doubleTap, longPress, swipe, flick, edgeTap, twoFingerTap, scroll]
    description: Which gestures the pad recognises; one that is off costs no delay
    summary: Which gestures are on
    does: Turns each gesture on or off; with double tap off a tap sends at once, and with every two-finger gesture off a second finger is ignored.
    valueHelp: {"tap": "a touch and lift", "doubleTap": "two quick taps; a single tap then waits a moment to see if a second comes", "longPress": "a still finger held down, with an end event on lift", "swipe": "remote mode's drag steps and their hold-to-repeat", "flick": "a quick short drag in remote mode", "edgeTap": "a tap in the band along an edge, like a hidden direction pad", "twoFingerTap": "a tap with two fingers", "scroll": "two fingers moving together", "ring": "circling the rim, like a click wheel", "pinch": "two fingers moving apart or together", "twist": "two fingers turning", "threeFingerTap": "a tap with three fingers", "pressRepeat": "holding an edge repeats its edge tap instead of a long press"}
    valueTitles: {"tap": "Tap", "doubleTap": "Double tap", "longPress": "Long press", "swipe": "Swipe", "flick": "Flick", "edgeTap": "Edge tap", "twoFingerTap": "Two-finger tap", "scroll": "Two-finger scroll", "ring": "Ring", "pinch": "Pinch", "twist": "Twist", "threeFingerTap": "Three-finger tap", "pressRepeat": "Hold edge to repeat"}
  - name: sensitivity
    group: touchpadConfig
    effect: behavior
    edit: scrub
    depth: hold
    under: mode
    title: Sensitivity
    min: 0.25
    max: 4
    step: 0.05
    type: number
    default: 1
    description: Multiplies finger travel before it is counted (0.25-4)
    summary: How far a little travel goes
    does: Multiplies every drag before it is turned into steps or movement, so 2 needs half the travel and 0.5 twice as much.
  - name: stepDistance
    group: touchpadConfig
    effect: behavior
    edit: scrub
    depth: hold
    under: mode
    unit: pt
    title: Step distance
    min: 16
    max: 200
    step: 2
    type: number
    default: 44
    description: Points of travel per swipe step in remote mode (16-200); a scrub step is a quarter of it
    summary: How far to drag for one step
    does: Sets how many points of drag make one swipe step; scrub mode steps every quarter of this distance.
  - name: repeatDelay
    group: touchpadConfig
    effect: behavior
    edit: scrub
    depth: hold
    under: gestures
    unit: s
    title: Repeat delay
    min: 0.15
    max: 3
    step: 0.05
    type: number
    default: 0.4
    description: Seconds a finger rests after a swipe step (or on an edge with pressRepeat) before repeats start
    summary: How long to hold before it repeats
    does: Waits this long with the finger resting after a swipe step before sending the first repeat.
  - name: repeatRate
    group: touchpadConfig
    effect: behavior
    edit: scrub
    depth: hold
    under: gestures
    unit: s
    title: Fastest repeat
    min: 0.03
    max: 2
    step: 0.01
    type: number
    default: 0.08
    description: The shortest gap between repeats in seconds; each repeat comes a little sooner than the last until this
    summary: How fast a hold ends up repeating
    does: Lets a held swipe speed up until its repeats are this many seconds apart.
  - name: longPressTime
    group: touchpadConfig
    effect: behavior
    edit: scrub
    depth: hold
    under: gestures
    unit: s
    title: Long press time
    min: 0.2
    max: 3
    step: 0.05
    type: number
    default: 0.5
    description: Seconds a still finger takes to become a long press (0.2-3)
    summary: How long a long press takes
    does: Sends the long press once a finger has stayed still this long.
  - name: doubleTapTime
    group: touchpadConfig
    effect: behavior
    edit: scrub
    depth: hold
    under: gestures
    unit: s
    title: Double tap time
    min: 0.15
    max: 0.6
    step: 0.05
    type: number
    default: 0.25
    description: Seconds a tap waits for a second one while double tap is on (0.15-0.6)
    summary: How quick a double tap must be
    does: Holds a single tap back this long in case a second tap follows; shorter feels snappier, longer is easier to hit.
  - name: edgeSize
    group: touchpadConfig
    effect: behavior
    edit: scrub
    depth: hold
    under: gestures
    title: Edge size
    min: 0.05
    max: 0.4
    step: 0.01
    type: number
    default: 0.16
    description: Width of the edge band as a fraction of the pad's shorter side (0.05-0.4)
    summary: How wide the edge bands are
    does: Sets how much of the pad along each edge counts as an edge tap.
  - name: invertScroll
    group: touchpadConfig
    effect: behavior
    edit: switch
    depth: hold
    under: gestures
    title: Invert scroll
    type: bool
    default: false
    description: Flip the sign of two-finger scroll and ring steps
    summary: Scroll the other way
    does: Flips the direction two-finger scroll and ring steps report.
  - name: sendRate
    effect: behavior
    edit: scrub
    depth: hold
    under: mode
    title: Send rate
    tab: action
    min: 0.02
    max: 10
    step: 0.01
    type: number
    default: 0.05
    description: Minimum seconds between events of a continuous gesture (move, scroll, scrub, pinch, twist)
    summary: How often a stream sends
    does: Sends a moving gesture at most this often, adding up the travel in between so none is lost (0.02-10, default 0.05).
  - name: zones
    group: touchpadConfig
    chip: Zones
    edit: rows
    depth: hold
    type: array
    columns: [{"name": "name", "title": "Name", "type": "string", "edit": "inline", "required": true, "default": "zone{n}"}, {"name": "label", "title": "Label", "type": "string", "edit": "inline"}, {"name": "symbol", "title": "Symbol", "type": "string", "edit": "symbol"}, {"name": "x", "title": "Left", "type": "number", "edit": "scrub", "required": true, "min": 0, "max": 1, "step": 0.05, "default": 0}, {"name": "y", "title": "Top", "type": "number", "edit": "scrub", "required": true, "min": 0, "max": 1, "step": 0.05, "default": 0}, {"name": "w", "title": "Width", "type": "number", "edit": "scrub", "required": true, "min": 0.05, "max": 1, "step": 0.05, "default": 0.5}, {"name": "h", "title": "Height", "type": "number", "edit": "scrub", "required": true, "min": 0.05, "max": 1, "step": 0.05, "default": 0.5}]
    description: Named rectangles on the pad, in fractions of its width and height; a tap inside one sends zoneTap with its name (up to 24)
    summary: Soft buttons on the pad
    does: Draws each zone as an outlined area with its label or symbol; a tap inside sends zoneTap with the zone's name instead of a tap.
  - name: events
    group: touchpadConfig
    tab: action
    type: object
    description: "Gesture name to its own action, sent as well as the control's action. Keys: a gesture (doubleTap, swipe) or, written in JSON, a gesture with its direction, edge or zone (swipe.left, edgeTap.up, zoneTap.menu, ring.cw, ring.ccw)"
    summary: An action for one gesture
    does: Sends the bound action when that gesture happens, with the gesture's details available as payload tokens such as {{dir}} and {{step}}.
  - name: showTrail
    group: touchpadConfig
    effect: behavior
    edit: part
    depth: hold
    tab: style
    title: Trail
    type: bool
    default: true
    description: Draw a short fading trail behind the finger
    summary: The line behind your finger
    does: Draws a short line behind the finger that fades when it lifts; Reduce Motion hides it.
  - name: showHints
    group: touchpadConfig
    edit: part
    depth: hold
    tab: style
    title: Edge hints
    type: bool
    default: true
    description: Draw faint chevrons at the edges while edge taps are on
    summary: The faint arrows at the edges
    does: Draws a faint chevron and a soft wash at each edge that takes an edge tap; the title and hint sit inside them.
  - name: glowColor
    group: touchpadConfig
    edit: color
    depth: surface
    tab: style
    title: Glow color
    type: color
    description: Color of the light under the finger, the trail and the gesture glyph; unset, the pad's own color
    summary: The color of the light under your finger
    does: Colors the light under the finger, the trail behind it, the glyph for the gesture and the pad's faint resting glow; until set they use the pad's color.
  - name: glowStrength
    group: touchpadConfig
    edit: scrub
    depth: surface
    tab: style
    title: Glow strength
    min: 0
    max: 1
    step: 0.05
    type: number
    default: 0.5
    description: How strong the glow is, 0 (none) to 1 (0.5 by default)
    summary: How bright the light is
    does: Brightens the resting rim light and sheen, the light under the finger, the trail and the glyph's halo as it rises; 0 removes the glow and leaves a plain surface and a flat glyph.
  - name: haptics
    group: touchpadConfig
    effect: behavior
    edit: look
    depth: hold
    tab: action
    title: Haptics
    type: enum
    values: [off, light, full]
    default: full
    description: "How much the pad says through touch: off, light (taps, long press, edges) or full (step ticks, repeats and detents too)"
    summary: How much you feel
    does: Chooses whether the pad plays nothing, only a tap for taps, long presses and edges, or also a tick for every step, repeat and detent.
    valueHelp: {"off": "no haptics", "light": "a tap for taps, zone and edge taps and long presses only", "full": "also a light tick per swipe, scrub and ring step, a softer one per repeat, and a faint one per pinch, twist and scroll detent"}
    valueTitles: {"off": "Off", "light": "Light", "full": "Full"}
    valueSymbols: {"off": "hand.raised.slash", "light": "hand.tap", "full": "waveform"}
  - name: tint
    edit: color
    depth: surface
    tab: style
    type: color
    description: Color of the hub's cursor and progress bar and a tapped zone, and of the glow until a glow color is set
    summary: The pad's highlight color
    does: Colors the hub's cursor and progress and a tapped zone, and the glow under the finger until a glow color is set.
  - name: controlHeight
    context: flow
    edit: scrub
    depth: hold
    tab: style
    unit: pt
    title: Height
    min: 120
    max: 600
    step: 10
    type: number
    description: Pad height in points; unset, the pad is a little wider than tall
    summary: How tall the pad is
    does: Sets the pad's height in a flow grid (in a 2-D grid the span sets it instead); keep it shorter than the screen so the page can still be scrolled from above or below it.
  - name: hideLabel
    edit: part
    depth: hold
    under: label
    title: Label shown
    type: bool
    default: false
    description: Hide the label at the top of the pad
    summary: Hide the name
    does: When on, hides the label; a title sent by the hub still shows.
  - name: hideBackground
    edit: part
    depth: hold
    tab: style
    title: No background card
    type: bool
    default: false
    description: Remove the card behind the pad
    summary: Whether the card behind it is drawn
    does: Removes the card so the pad's hints and light sit on the page.
  - name: defaultValue
    tab: data
    type: object
    description: The status shown before the hub sends one, written as the status itself (title, symbol, hint)
    summary: What the pad shows before data arrives
    does: Shows this title, symbol and hint until the first status arrives.
themeFields:
  - use: cornerRadius
    does: "Rounds the pad's corners from square (0) to 30 points."
  - use: controlPadding
    does: "Adds 0 to 24 points between the card's edge and the touch surface."
  - use: surfacePrimary
    summary: "The pad's surface"
    does: "Fills the pad's card with this color including transparency."
  - use: accentColor
    does: "Colors the highlight and the glow when no color is set."
  - use: secondaryColor
    summary: "The quieter text color"
    does: "Colors the label, the hub's title and hint, the edge hints and the zone outlines."
  - use: borderColor
    does: "Colors the outline around the pad."
  - use: borderWidth
    does: "Sets the outline thickness from 0 to 5 points."
  - use: labelFontSize
    does: "Sets the size of the label and the hub's title from 8 to 24 points."
colorSlots:
  - slot: fill
    default: primary
    alias: tint
    since: "2.0.1"
    summary: The pad's highlight
    does: Colors the hub's cursor and progress bar and a tapped zone, and the glow while no glow color is set; until set it follows the primary role.
  - slot: glow
    default: primary
    alias: touchpadConfig.glowColor
    since: "2.0.1"
    summary: The light under the finger
    does: Colors the light under the finger, the trail, the gesture glyph and the resting glow; until set it follows the pad's highlight.
---

# Touch Pad

A touch surface, like the pad on a TV remote, that tells your hub what the finger did: taps, swipes that step, a pointer stream, a jog, pinches and more. One pad can be a media remote, a cursor, a scrub wheel, a camera pan-tilt-zoom, a slide clicker or a game pad. The hub can write back a title, a hint, a cursor and a progress so the surface is never a blank box.

## Type
`"touchpad"`

## Relevant Fields
Inherits all [[shared-fields]]. The pad's own settings sit in `touchpadConfig`; `sendRate` and `label` are top-level.

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `touchpadConfig.mode` | string | `"remote"` | `"remote"` (swipe steps), `"pointer"` (move stream) or `"scrub"` (left-right steps) |
| `touchpadConfig.gestures` | array | tap, doubleTap, longPress, swipe, flick, edgeTap, twoFingerTap, scroll | Which gestures are on. Opt-in: `ring`, `pinch`, `twist`, `threeFingerTap`, `pressRepeat` |
| `touchpadConfig.sensitivity` | number | `1` | Multiplies finger travel (0.25-4) |
| `touchpadConfig.stepDistance` | number | `44` | Points per swipe step; a scrub step is a quarter of it |
| `touchpadConfig.repeatDelay` | number | `0.4` | Seconds of rest before a held swipe repeats |
| `touchpadConfig.repeatRate` | number | `0.08` | Shortest gap between repeats, in seconds |
| `touchpadConfig.longPressTime` | number | `0.5` | Seconds until a still finger is a long press |
| `touchpadConfig.doubleTapTime` | number | `0.25` | Seconds a tap waits for a second one |
| `touchpadConfig.edgeSize` | number | `0.16` | Edge band, as a fraction of the shorter side |
| `touchpadConfig.invertScroll` | bool | `false` | Flip scroll and ring direction |
| `touchpadConfig.zones` | array | none | Soft buttons: `{name, x, y, w, h, label, symbol}` in fractions of the pad |
| `touchpadConfig.events` | object | none | Gesture name to its own action |
| `touchpadConfig.showTrail` | bool | `true` | The fading line behind the finger |
| `touchpadConfig.showHints` | bool | `true` | Faint chevrons at the edges |
| `touchpadConfig.glowColor` | string | the pad's color | Color of the light under the finger, the trail and the gesture glyph |
| `touchpadConfig.glowStrength` | number | `0.5` | How strong that light is, 0 (none) to 1 |
| `touchpadConfig.haptics` | string | `"full"` | `"off"`, `"light"` or `"full"` |
| `sendRate` | number | `0.05` | Seconds between events of a moving gesture (floor 0.02) |

## What the hub receives

Every gesture goes to the control's `action` as one compact JSON string in `{{value}}`, the way the joystick sends its position. Positions are fractions of the pad (0,0 is the top left); travel is in points times `sensitivity`; speeds are points per second.

| Gesture | Payload | When | Haptic (`full`) |
|---------|---------|------|-----------------|
| `tap` | `{"gesture":"tap","x":0.31,"y":0.62}` | A touch and lift. With `doubleTap` on it waits `doubleTapTime` first | a firm, round tap on a short thud |
| `doubleTap` | `{"gesture":"doubleTap","x":0.5,"y":0.5}` | Two taps close together in time and place (no `tap` is sent) | two quick taps, the second firmer |
| `longPress` | `{"gesture":"longPress","x":0.5,"y":0.5}` | A still finger after `longPressTime` | a low swell that lands on a firm beat |
| `longPressEnd` | `{"gesture":"longPressEnd","x":0.5,"y":0.5,"duration":1.2}` | That finger lifts | a faint, dull release |
| `swipe` | `{"gesture":"swipe","dir":"left","step":2,"speed":640}` | Remote: every `stepDistance` of drag. `step` counts within one touch | a crisp click on a small thud, stronger with speed; a fast run keeps only the click |
| `swipe` (held) | `{"gesture":"swipe","dir":"left","step":3,"repeat":1}` | The finger rests after a step: repeats, faster and faster, until it lifts or moves on | a soft tick per repeat, easing over the first six, at the repeat's own pace |
| `flick` | `{"gesture":"flick","dir":"up","speed":900}` | Remote: a quick lift before any step was made | a heavier thud and click, stronger with speed |
| `edgeTap` | `{"gesture":"edgeTap","edge":"up"}` | A tap in an edge band (`up`, `down`, `left`, `right`). Never waits for a double tap. With `pressRepeat`, holding sends it again with `"repeat":n` | a soft low bump; a dull tick per repeat |
| `zoneTap` | `{"gesture":"zoneTap","zone":"menu","x":0.75,"y":0.7}` | A tap inside a zone | a key click: a sharp tap, then a faint return |
| `twoFingerTap` | `{"gesture":"twoFingerTap"}` | Two fingers down and up within 0.35 s, moving less than 20 points | a heavy, low tap |
| `threeFingerTap` | `{"gesture":"threeFingerTap"}` | The same with three fingers | the same, heavier |
| `scroll` | `{"gesture":"scroll","dx":0,"dy":18.5,"phase":"changed"}` | Two fingers moving together. `phase` is `began`, `changed`, then `ended` | the faintest tick every 48 points |
| `pinch` | `{"gesture":"pinch","scale":1.18,"phase":"changed"}` | Two fingers moving apart (`scale` above 1) or together | a faint tick every 10% |
| `twist` | `{"gesture":"twist","degrees":30,"phase":"changed"}` | Two fingers turning, clockwise positive | a faint tick every 15 degrees |
| `ring` | `{"gesture":"ring","step":1,"total":4}` | A finger circling the rim: one step per 15 degrees, `1` clockwise, `-1` back | a thin, crisp click, like a click wheel |
| `move` | `{"gesture":"move","dx":3.5,"dy":-1,"speed":210}` | Pointer: travel since the last event | none |
| `moveEnd` | `{"gesture":"moveEnd","vx":120,"vy":-40}` | Pointer: the finger lifts; the velocity lets a hub coast | none |
| `drag` | `{"gesture":"drag","x":0.42,"y":0.5,"dx":12,"dy":-3,"phase":"changed"}` | Pointer: a long press that then moves. `began` when it starts to move, `changed` with the travel since the last event, `ended` when the finger lifts (no `longPressEnd` follows) | a pull that comes free when it starts; a soft landing when it ends |
| `scrub` | `{"gesture":"scrub","delta":2,"total":7,"fine":1}` | Scrub: signed steps since the last event; `fine` drops towards 0 as the finger slides away from its line | a light tick, lighter and crisper the finer the scrub |
| `scrubEnd` | `{"gesture":"scrubEnd","total":7}` | Scrub: the finger lifts | none |

At `haptics: "light"` only the taps (zone and multi-finger taps too), the long press, the start of a drag and the edge bump play. Haptics are spaced at least 30 ms apart (45 ms for ticks), and ticks less than 90 ms apart soften, so a fast ring or scrub purrs instead of buzzing. Several steps recognised in the same instant play once. On a device without the Taptic Engine's fine control each one falls back to a standard impact of similar strength.

### One gesture owns a touch

- A finger that moves more than 10 points is a drag, never a tap or long press.
- In pointer mode a long press that then moves more than 10 points becomes a `drag`: the hub gets `longPress` (press), `drag` events (carry) and the `drag` with `ended` (drop). In the other modes a long press stays put until it lifts.
- Two fingers become a scroll, a pinch or a twist once one of them clearly leads; the other two are then ignored until the fingers lift.
- A finger that lands after a drag or a two-finger gesture began is ignored, and its lift ends nothing.
- Two or three fingers that travel more than 20 points are not a tap.
- A touch the system takes away (a call, a system gesture) sends no tap or flick; an open `move`, `scroll`, `pinch`, `twist`, `scrub`, `drag` or long press is closed with its end event.

### An action per gesture

`touchpadConfig.events` binds a gesture straight to its own action, so the hub needs no parsing. A key is a gesture name. In the app, the pad's Binding view has a card for tap, double tap, long press and its end, swipe, flick, edge tap, zone tap, two- and three-finger tap, ring, scrub and drag; one binding covers every direction, edge or zone through the `{{dir}}`, `{{edge}}` and `{{zone}}` tokens, and both ways round the ring through `{{step}}`. Written in JSON, any event can be a key (`pinch`, `twist`, `scroll`, `move`, `moveEnd`, `scrubEnd` have no card: they are streams, and the "Each gesture" card sends them), and a key may carry a direction, edge or zone: `swipe.left`, `edgeTap.up`, `zoneTap.menu`, `ring.cw`, `ring.ccw`. The more exact key wins. The action's `payload` can use any field of the event as a token (`{{dir}}`, `{{step}}`, `{{repeat}}`, `{{x}}`, `{{dx}}`, `{{scale}}`, ...) and `{{value}}` for the whole event. The control's own `action`, when it has one, is sent too.

## What the hub can show

Sync a small JSON object to the pad and it shows it. Every key is optional.

| Key | Shows |
|-----|-------|
| `title` | A line at the top (in place of the label) |
| `symbol` | An SF Symbol beside the title |
| `hint` | A quieter line at the bottom |
| `x`, `y` | A cursor dot, in fractions of the pad |
| `progress` | A thin bar along the bottom, 0 to 1 |

## Glow

The light under the finger, the trail behind it and the glyph for each gesture share one color and one strength. `touchpadConfig.glowColor` (or `colors.glow`) sets the color; unset, they use the pad's `tint`. At rest the same color gives the surface a rim light along its edge, a soft sheen, a faint wash in the middle and one in each edge band that takes a tap, so the pad reads as live before it is touched. `touchpadConfig.glowStrength` runs from 0 to 1: 0.5 is the default look, 1 is a wide bright light, and 0 turns the glow off, leaving a plain surface, a flat glyph and no light or trail. The hub's cursor, its progress bar and a tapped zone keep the pad's `tint`, so a pad can glow in one color and report in another.

## Scrolling the page

While a finger is on the pad the page does not scroll, so a swipe up never moves the layout. The pad only claims touches that start on it: drag from any other control, a gap or the header to scroll. Keep the pad shorter than the screen (`controlHeight`), so there is always something else to grab.

## VoiceOver

The pad is one element. Its actions menu offers every discrete gesture that is on: tap, double tap, long press, swipe up, down, left and right (step back and forward in scrub mode), each edge, each zone by its label, and the two- and three-finger taps. Each sends the same event the gesture would.

## Examples

### Media remote
Swipes step through a menu, a tap selects, the edges are a hidden direction pad and the hub shows what is playing.
```json
{
  "type": "touchpad",
  "id": "tv-remote",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Remote",
  "defaultValue": { "title": "Living Room TV", "symbol": "tv", "hint": "swipe to browse" },
  "touchpadConfig": {
    "mode": "remote",
    "events": {
      "doubleTap": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "tv", "type": "key", "payload": { "key": "home" } } },
      "longPress": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "tv", "type": "key", "payload": { "key": "menu" } } }
    }
  },
  "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "tv", "type": "pad", "payload": "{{value}}" } }
}
```

### Pointer
A cursor for a computer or a kiosk: movement streams 30 times a second, two fingers scroll, a pinch zooms.
```json
{
  "type": "touchpad",
  "id": "cursor-pad",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Pointer",
  "sendRate": 0.033,
  "touchpadConfig": {
    "mode": "pointer",
    "gestures": ["tap", "doubleTap", "twoFingerTap", "scroll", "pinch"],
    "sensitivity": 1.5,
    "showHints": false
  },
  "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "desk", "type": "pointer", "payload": "{{value}}" } }
}
```

### Scrub and jog
Left-right travel steps through a timeline, finer as the finger slides down; the rim is a jog ring and the hub draws the position.
```json
{
  "type": "touchpad",
  "id": "jog-pad",
  "position": [0, 0],
  "span": [3, 4],
  "label": "Scrub",
  "tint": "#FF9F0A",
  "defaultValue": { "hint": "slide down for fine", "progress": 0.4 },
  "touchpadConfig": {
    "mode": "scrub",
    "gestures": ["tap", "ring"],
    "stepDistance": 48,
    "events": {
      "ring": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "player", "type": "jog", "payload": { "frames": "{{step}}" } } }
    }
  },
  "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "player", "type": "scrub", "payload": "{{value}}" } }
}
```

### Zone map
Soft buttons drawn on the pad, each bound through one action that names the zone.
```json
{
  "type": "touchpad",
  "id": "zone-pad",
  "position": [0, 0],
  "span": [4, 4],
  "hideLabel": true,
  "touchpadConfig": {
    "gestures": ["tap", "swipe"],
    "showHints": false,
    "zones": [
      { "name": "back", "x": 0, "y": 0.7, "w": 0.33, "h": 0.3, "label": "Back", "symbol": "chevron.backward" },
      { "name": "home", "x": 0.335, "y": 0.7, "w": 0.33, "h": 0.3, "label": "Home", "symbol": "house" },
      { "name": "menu", "x": 0.67, "y": 0.7, "w": 0.33, "h": 0.3, "label": "Menu", "symbol": "line.3.horizontal" }
    ],
    "events": {
      "zoneTap": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "tv", "type": "key", "payload": { "key": "{{zone}}" } } },
      "swipe": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "tv", "type": "key", "payload": { "key": "{{dir}}", "repeat": "{{repeat}}" } } }
    }
  }
}
```

## Related
- [[shared-fields]] — Base fields
- [[actions]] — Action definition
- [[joystick]] — A stick for continuous x and y
- [[haptics]] — The app's haptic profiles
