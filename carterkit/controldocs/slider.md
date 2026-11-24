---
type: slider
label: Slider
icon: slider.horizontal.3
category: controls
defaultSpan: [2, 2]
addIntent: change
pickerCategory: Inputs
depth: complete
friendlyName: Slider
oneLiner: Slide to pick a number
aliases: [range, dial, volume, brightness, scrub, level]
addRank: 3
starterPreset: {"label": "Slider","min": 0,"max": 100,"step": 1}
io:
  - emits: value
    when: change
    title: When you slide it
    type: number
    says: the number you slid to
    example: 42
    whenBy: {"continuous": {"false": "release"}}
    also: With Send while dragging off, it sends once, when you let go
    since: "2.0.1"
  - receives: value
    role: follow
    type: number
    from: [hub, mqtt, http, store, player, default]
    says: a number to move the handle to
    reacts: the handle glides to it; your next slide replaces it
    example: 42
    since: "2.0.1"
  - sample: 40
    next: 70
fields:
  - name: animation
    title: Motion
    tab: style
    type: enum
    values: [smooth, snappy, bouncy, gentle, instant]
    description: Motion profile for value changes
    summary: How the handle glides when the value changes
    does: "Sets how the handle and fill travel when the value changes, from instant jump to a soft glide."
    valueHelp: {"smooth": "an even, natural glide", "snappy": "a quick, firm move", "bouncy": "overshoots slightly, then settles", "gentle": "a slow, soft drift", "instant": "jumps with no travel"}
    valueTitles: {"smooth": "Smooth", "snappy": "Snappy", "bouncy": "Bouncy", "gentle": "Gentle", "instant": "Instant"}
    valueSymbols: {"smooth": "water.waves", "snappy": "bolt.fill", "bouncy": "arrow.up.and.down.circle", "gentle": "wind", "instant": "forward.end.fill"}
  - name: min
    chip: Range
    edit: range
    depth: surface
    title: Lowest value
    bounds: none
    type: number
    default: 0
    description: Minimum value
    summary: Where the slider starts
    does: "Sets the value at the left end (or arc start) of the slider, in the slider's own units."
  - name: max
    edit: range
    depth: hold
    under: min
    axis: max
    title: Highest value
    bounds: none
    type: number
    default: 100
    description: Maximum value
    summary: Where the slider ends
    does: "Sets the value at the right end (or arc end) of the slider, in the slider's own units."
  - name: step
    edit: range
    depth: hold
    under: min
    axis: step
    title: Step size
    bounds: none
    type: number
    default: 1
    description: Detent spacing measured from min; zero or negative allows continuous values
    summary: How coarsely the slider snaps
    does: "Makes the handle snap to values spaced this far apart from the lowest value; 0 or less slides smoothly."
  - name: continuous
    effect: behavior
    edit: switch
    depth: hold
    title: Send while dragging
    type: bool
    default: true
    description: Send actions while dragging; false previews locally and sends once on release
    summary: Whether the change is sent live or only when you let go
    does: "On, the new value is sent throughout the drag; off, it is sent once when you lift your finger."
  - name: hideValue
    edit: part
    depth: hold
    title: Hide the number
    type: bool
    default: false
    description: Hide numeric readouts in every slider style; keep the label and interaction
    summary: Takes the number off the slider
    does: "Removes the number readout from the header and the radial center; the title and dragging still work."
  - name: label
    edit: inline
    depth: surface
    title: Title
    type: string
    description: Header label
    summary: The name shown above the slider
    does: "Writes this text in the header above the slider."
  - name: defaultValue
    title: Starting value
    bounds: none
    type: number
    description: Initial value
    summary: Where the handle rests until something else sets it
    does: "Places the handle at this value (within lowest to highest) when the layout first appears."
  - name: tint
    edit: color
    depth: surface
    title: Color
    tab: style
    type: color
    default: "#667eea"
    description: Track fill color
    summary: The color of the filled part
    does: "Colors the filled portion of the track or arc with this color."
  - name: style
    edit: look
    depth: surface
    title: Look
    tab: style
    type: enum
    values: [default, scrubber, radial, { value: wheel, since: next }]
    default: default
    description: Display style
    summary: Which kind of slider it is
    does: "Switches between a bar with a big handle, a thin seek bar, a circular arc, or a ridged thumbwheel you roll."
    valueHelp: {"default": "a bar with a round handle and optional end symbols", "scrubber": "a thin progress line with a small draggable dot", "radial": "a circular arc you drag around", "wheel": "a ridged thumbwheel seen from its edge; drag to roll it, flick to spin it"}
    valueTitles: {"default": "Bar", "scrubber": "Scrubber", "radial": "Radial", "wheel": "Wheel"}
    valueSymbols: {"default": "slider.horizontal.3", "scrubber": "line.diagonal", "radial": "dial.medium", "wheel": "line.3.horizontal"}
  - name: formatValue
    title: Number format
    simple: hide
    tab: data
    type: string
    values: [decimal, time, percent, none]
    default: decimal
    description: "Value display format: one of the values below, or a pattern (decimal:N, suffix:X, prefix:X); control-def's Value Formatters lists each"
    summary: How the number is written
    does: "Changes how the readout is written, such as 72, 3:45 or 80%, or hides it."
    valueHelp: {"decimal": "a plain number like 72 or 3.5", "time": "minutes and seconds like 3:45, from a total in seconds", "percent": "a whole percentage like 80%", "none": "no number shown"}
    valueTitles: {"decimal": "Number", "time": "Time", "percent": "Percent", "none": "Hidden"}
    valueSymbols: {"decimal": "number", "time": "clock", "percent": "percent", "none": "eye.slash"}
  - name: minIcon
    title: Symbol at low end
    styles: [default]
    type: string
    description: SF Symbol at minimum end
    summary: A small picture at the left end
    does: "Shows this SF Symbol at the left end of the bar (default look only)."
  - name: maxIcon
    title: Symbol at high end
    styles: [default]
    type: string
    description: SF Symbol at maximum end
    summary: A small picture at the right end
    does: "Shows this SF Symbol at the right end of the bar (default look only)."
  - name: hideLabel
    edit: part
    depth: hold
    title: Hide the title
    type: bool
    default: false
    description: Hide the header
    summary: Takes the name off the top
    does: "Removes the header row so only the slider itself shows."
  - name: hideBackground
    edit: part
    depth: hold
    title: No background card
    tab: style
    type: bool
    default: false
    description: Remove glass background
    summary: Lets the slider sit directly on the page
    does: "Removes the frosted card behind the slider so it floats on the page."
  - name: arcAngle
    title: Arc length
    tab: style
    styles: [radial]
    min: 1
    max: 360
    step: 1
    type: number
    default: 270
    description: Arc sweep in degrees (radial style only)
    summary: How much of a circle the arc covers
    does: "Sets how far the arc sweeps, from 1 to 360 degrees (270 leaves a gap at the bottom)."
  - name: arcRotation
    title: Arc turn
    tab: style
    styles: [radial]
    min: -180
    max: 180
    step: 1
    type: number
    default: 0
    description: Arc start rotation (radial style only)
    summary: Where the arc begins
    does: "Turns the whole arc around its center by -180 to 180 degrees."
  - name: arcThickness
    edit: scrub
    depth: hold
    under: style
    unit: pt
    title: Arc thickness
    tab: style
    styles: [radial]
    min: 1
    max: 40
    step: 1
    type: number
    default: 8
    description: Track stroke width (radial style only)
    summary: How thick the arc line is
    does: "Sets the arc line width from 1 to 40 points."
  - name: orientation
    edit: look
    depth: hold
    under: style
    title: Direction
    tab: style
    type: enum
    values: [horizontal, vertical]
    default: horizontal
    description: Slide left to right, or bottom to top for EQ-style strips
    summary: Whether the slider lies flat or stands up
    does: "Stands the slider upright so you drag up and down, with the top as the highest value; the touch target stays at least 44 points wide."
    valueHelp: {"horizontal": "lies flat; drag left and right", "vertical": "stands upright; drag up and down, top is the highest value"}
    valueTitles: {"horizontal": "Flat", "vertical": "Upright"}
    valueSymbols: {"horizontal": "slider.horizontal.3", "vertical": "slider.vertical.3"}
    since: "2.0.1"
  - name: track
    edit: part
    depth: hold
    under: style
    title: Track
    tab: style
    type: enum
    values: [shown, hidden]
    default: shown
    description: Show or hide the drawn track on a vertical slider; the handle stays
    summary: Whether the bar behind the handle is drawn
    does: "Hides the drawn track and fill of an upright slider so only the handle shows; dragging works the same."
    valueHelp: {"shown": "the track and its fill are drawn", "hidden": "only the handle is drawn"}
    valueTitles: {"shown": "Shown", "hidden": "Hidden"}
    valueSymbols: {"shown": "slider.vertical.3", "hidden": "circle"}
    since: "2.0.1"
  - name: valueLabel
    edit: look
    depth: hold
    under: orientation
    title: Number position
    tab: style
    type: enum
    values: [above, below, none]
    default: above
    description: Where an upright slider writes its number
    summary: Where the number sits on an upright slider
    does: "Puts the number above or below an upright slider, or leaves it off."
    valueHelp: {"above": "the number sits over the slider", "below": "the number sits under the slider", "none": "no number is shown"}
    valueTitles: {"above": "Above", "below": "Below", "none": "None"}
    valueSymbols: {"above": "arrow.up.to.line", "below": "arrow.down.to.line", "none": "eye.slash"}
    since: "2.0.1"
  - name: wheelClick
    edit: look
    depth: hold
    under: style
    title: Wheel click
    styles: [wheel]
    type: enum
    values: [none, soft, firm]
    default: soft
    description: The tick felt at each step of a wheel; none also silences the bump at its ends
    summary: How each step of the wheel feels
    does: "Plays a tick in your hand at every step as the wheel turns, a little stronger the faster it spins, and a bump at each end; none is silent."
    valueHelp: {"none": "no ticks and no end bump", "soft": "a light tick at each step", "firm": "a sharp, mechanical click at each step"}
    valueTitles: {"none": "None", "soft": "Soft", "firm": "Firm"}
    valueSymbols: {"none": "nosign", "soft": "circle", "firm": "circle.fill"}
    since: next
  - name: wheelMagnet
    edit: scrub
    depth: hold
    under: style
    title: Wheel magnet
    styles: [wheel]
    min: 0
    max: 1
    step: 0.05
    type: number
    default: 0.5
    description: How strongly a stepped wheel pulls into the nearest step, from 0 to 1
    summary: How hard the wheel snaps to its steps
    does: "Sets how much a slow drag sticks at each step and how quickly the wheel snaps onto one when you let go; 0 only eases onto the step at the end."
    since: next
  - name: wheelWeight
    edit: scrub
    depth: hold
    under: style
    title: Wheel weight
    styles: [wheel]
    min: 0
    max: 1
    step: 0.05
    type: number
    default: 0.5
    description: How long a flicked wheel keeps turning, from 0 (stops dead) to 1 (a long spin)
    summary: How far a flick carries the wheel
    does: "Sets how long the wheel coasts after a flick; 0 stops the moment you lift your finger."
    since: next
  - name: wheelEnds
    edit: look
    depth: hold
    under: style
    title: Wheel ends
    styles: [wheel]
    type: enum
    values: [stop, soft, wrap]
    default: stop
    description: What a wheel does at its lowest and highest value
    summary: What happens at the ends of the wheel
    does: "Stops the wheel dead with one bump, lets it stretch a little and spring back, or lets it turn endlessly so the highest value meets the lowest."
    valueHelp: {"stop": "a hard stop with one firm bump", "soft": "stretches past the end, then springs back", "wrap": "endless; turning past the highest value comes round to the lowest"}
    valueTitles: {"stop": "Stop", "soft": "Soft", "wrap": "Endless"}
    valueSymbols: {"stop": "stop.fill", "soft": "arrow.left.and.right", "wrap": "arrow.triangle.2.circlepath"}
    since: next
  - name: wheelFace
    edit: look
    depth: hold
    under: style
    title: Wheel face
    tab: style
    styles: [wheel]
    type: enum
    values: [ridges, numbers, both]
    default: both
    description: What is on the wheel's surface
    summary: Ridges, numbers or both on the wheel
    does: "Covers the wheel in ridges, prints its values on a plain drum that rolls toward you, or prints the values on the ridged surface itself."
    valueHelp: {"ridges": "a ridged wheel with no numbers", "numbers": "a plain drum of values that grow as they reach the middle and fade as they turn away", "both": "the values printed on the ridged wheel, rolling with it"}
    valueTitles: {"ridges": "Ridges", "numbers": "Numbers", "both": "Both"}
    valueSymbols: {"ridges": "line.3.horizontal", "numbers": "number", "both": "list.number"}
    since: next
  - name: wheelTravel
    edit: scrub
    depth: hold
    under: style
    title: Wheel travel
    unit: pt
    styles: [wheel]
    min: 60
    max: 4000
    step: 10
    type: number
    description: Points of drag that turn the wheel through its whole range; for a wheel with no steps, or when wheelSpacing is left out (wheelSpacing wins on a stepped wheel)
    summary: How far you drag to cross the whole range
    does: "Sets how many points of dragging take a smooth wheel from its lowest to its highest value, from 60 to 4000; on a stepped wheel set the line spacing instead."
    since: next
  - name: wheelNumberStyle
    edit: look
    depth: hold
    under: style
    title: Wheel numbers
    tab: style
    styles: [wheel]
    type: enum
    values: [printed, engraved, lit]
    default: printed
    description: How the numbers on a wheel are made
    summary: Painted, engraved or glowing numbers
    does: "Draws the wheel's numbers as flat paint in the text color, as an engraving cut into the surface, or as light in the fill color with the one at the mark glowing."
    valueHelp: {"printed": "flat, high-contrast paint in the text color", "engraved": "cut into the surface, dark on a pale wheel and pale on a dark one", "lit": "glowing in the fill color, brightest at the mark"}
    valueTitles: {"printed": "Printed", "engraved": "Engraved", "lit": "Lit"}
    valueSymbols: {"printed": "textformat", "engraved": "square.and.pencil", "lit": "lightbulb.fill"}
    since: next
  - name: wheelFinish
    edit: look
    depth: hold
    under: style
    title: Wheel finish
    tab: style
    styles: [wheel]
    type: enum
    values: [ribbed, knurled, glass]
    default: ribbed
    description: The surface of a wheel
    summary: What the wheel is made of
    does: "Gives the wheel straight ribs, a cross-cut diamond knurl, or a smooth glass bar with hairline marks and a glowing step."
    valueHelp: {"ribbed": "straight ribs across the wheel", "knurled": "a cross-cut diamond grip", "glass": "a smooth glass bar with hairline marks; the current step glows"}
    valueTitles: {"ribbed": "Ribbed", "knurled": "Knurled", "glass": "Glass"}
    valueSymbols: {"ribbed": "line.3.horizontal", "knurled": "circle.grid.3x3.fill", "glass": "capsule"}
    since: next
  - name: wheelIndex
    edit: look
    depth: hold
    under: style
    title: Wheel mark
    tab: style
    styles: [wheel]
    type: enum
    values: [notch, line, window]
    default: notch
    description: The mark a wheel's value is read at
    summary: How the reading point is marked
    does: "Marks the middle of the wheel, where its value is read, with a notch on each side, a line across it, or a framed window."
    valueHelp: {"notch": "a small notch either side of the wheel", "line": "a thin line in from both rims, broken around the number", "window": "a framed window that shows the value"}
    valueTitles: {"notch": "Notches", "line": "Line", "window": "Window"}
    valueSymbols: {"notch": "arrow.right.to.line", "line": "minus", "window": "rectangle"}
    since: next
  - name: wheelWidth
    edit: scrub
    depth: hold
    under: style
    unit: pt
    title: Wheel width
    tab: style
    styles: [wheel]
    min: 24
    max: 120
    step: 1
    type: number
    description: How wide the wheel is across its travel, from 24 to 120 points; left out, it takes what the cell allows, up to 72
    summary: How wide the wheel is
    does: "Sets the wheel's width across its travel from 24 to 120 points, never wider than its cell."
    since: next
  - name: wheelSpacing
    edit: scrub
    depth: hold
    under: style
    unit: pt
    title: Line spacing
    tab: style
    styles: [wheel]
    min: 4
    max: 80
    step: 1
    type: number
    description: Points between adjacent steps of a wheel at its middle, from 4 to 80; times the number of steps, this is how far you drag to cross the range
    summary: How far apart the wheel's lines are
    does: "Sets the distance between the wheel's lines from 4 to 80 points: wider means fewer lines on screen and more finger travel for each step."
    since: next
  - name: wheelFine
    effect: behavior
    edit: switch
    depth: hold
    title: Fine dialing
    styles: [wheel]
    type: bool
    default: true
    description: Sliding the finger sideways off a wheel while dragging zooms in for fine dialing
    summary: Slide off the wheel's side to dial finely
    does: "On, sliding your finger away from the wheel's side while you drag spreads its lines and makes it turn up to five times more slowly; off, the wheel turns the same wherever your finger is."
    since: next
  - name: wheelFineStep
    title: Fine step
    bounds: none
    styles: [wheel]
    type: number
    description: A smaller step that appears between the wheel's steps while fine dialing; it must divide step a whole number of times (2 to 100)
    summary: The smaller step you can reach by fine dialing
    does: "Adds finer steps of this size between the wheel's steps, reachable only while fine dialing; the wheel then rests on them and sends their values."
    since: next
  - use: confirm
    does: "Shows a pill naming the change with an Undo button for 3 seconds after you set a value."
themeFields:
  - use: cornerRadius
    summary: How round the card corners are
    does: "Rounds the card corners from 0 (square) to 30 points."
  - use: controlPadding
    summary: Space between the card edge and the content
    does: "Sets the padding inside the card from 0 to 24 points."
  - use: surfacePrimary
    does: "Fills the card behind the slider with this color."
  - use: accentColor
    summary: The highlight color
    does: "Sets the accent used for highlights on the slider."
  - use: foregroundColor
    does: "Colors the title and value text."
  - use: borderColor
  - use: labelFontSize
  - name: trackColor
    edit: color
    depth: hold
    under: tint
    title: Track color
    type: color
    default: #48484A
    description: Track background color
    summary: The color of the empty part of the bar
    does: "Colors the unfilled part of the track."
  - name: trackHeight
    edit: scrub
    depth: hold
    under: style
    unit: pt
    title: Track height
    styles: [default]
    min: 4
    max: 60
    step: 1
    type: number
    default: 4
    description: Track height
    summary: How thick the bar is
    does: "Sets how tall the bar is, from 4 to 60 points."
  - name: thumbColor
    edit: color
    depth: hold
    under: tint
    title: Handle color
    styles: [default]
    type: color
    default: #FFFFFF
    description: Thumb fill color
    summary: The color of the grab handle
    does: "Fills the draggable handle with this color."
  - name: thumbRadius
    title: Handle roundness
    styles: [default]
    min: 0
    max: 30
    step: 1
    type: number
    default: 14
    description: Thumb corner radius
    summary: How round the handle is
    does: "Rounds the handle corners from 0 (square) to 30 points."
  - name: thumbSize
    edit: scrub
    depth: hold
    under: style
    unit: pt
    title: Handle size
    styles: [default]
    min: 12
    max: 50
    step: 1
    type: number
    default: 28
    description: Thumb diameter
    summary: How big the grab handle is
    does: "Sets the handle diameter from 12 to 50 points."
  - name: thumbShadow
    title: Handle shadow
    styles: [default]
    type: bool
    default: true
    description: Show thumb shadow
    summary: A soft shadow under the handle
    does: "Turns the shadow under the handle on or off."
  - use: borderWidth
    summary: How heavy the outline is
    does: "Sets the outline thickness from 0 to 5 points."
  - use: secondaryColor
    does: "Colors the quieter text such as the value readout."
  - name: trackRadius
    title: Track roundness
    min: 0
    max: 20
    step: 1
    type: number
    default: 2
    description: Track corner radius
    summary: How round the bar ends are
    does: "Rounds the track corners from 0 to 20 points."
colorSlots:
  - slot: fill
    default: primary
    alias: tint
    since: "2.0.1"
    summary: The color of the filled part
    does: Fills the done part of the bar, the radial arc and the mini scrubber; until the layout picks a color it follows the primary role.
  - slot: track
    default: "#48484A"
    alias: theme.trackColor
    since: "2.0.1"
    summary: The color of the empty part
    does: Paints the empty part of the bar; until set it keeps the slider theme's track color, the theme track color on the radial dial and a faint ink on the mini scrubber.
  - slot: thumb
    default: "#FFFFFF"
    alias: theme.thumbColor
    since: "2.0.1"
    summary: The color of the grab handle
    does: Fills the grab handle on every style; until set it keeps the slider theme's handle color, white.
---

# Slider

A numeric range input. Stores a `.number` value.

## Type
`"slider"`

## Relevant Fields
Inherits all [[shared-properties]]. Key fields:

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `min` | number | `0` | Minimum value |
| `max` | number | `100` | Maximum value |
| `step` | number | `1` | Step increment |
| `label` | string | — | Header label |
| `tint` | string | `"#667eea"` | Track fill color |
| `style` | string | `"default"` | `"default"`, `"scrubber"`, `"radial"`, or `"wheel"` |
| `formatValue` | string | `"decimal"` | Value display format |
| `minIcon` | string | — | SF Symbol at minimum end |
| `maxIcon` | string | — | SF Symbol at maximum end |
| `hideLabel` | bool | `false` | Hide the header with label and value |
| `hideBackground` | bool | `false` | Remove glass background |
| `arcAngle` | number | `270` | Arc sweep in degrees (radial style only) |
| `arcRotation` | number | `0` | Arc start rotation (radial style only) |
| `arcThickness` | number | `8` | Track stroke width (radial style only) |
| `orientation` | string | `"horizontal"` | `"horizontal"` or `"vertical"` (EQ strips) |
| `track` | string | `"shown"` | `"hidden"` draws only the handle |
| `valueLabel` | string | `"above"` | Vertical number position: `"above"`, `"below"`, `"none"` |
| `wheelClick` | string | `"soft"` | Wheel style: tick per step, `"none"`, `"soft"` or `"firm"` |
| `wheelMagnet` | number | `0.5` | Wheel style: pull into the nearest step, 0 to 1 |
| `wheelWeight` | number | `0.5` | Wheel style: how long a flick coasts, 0 to 1 |
| `wheelEnds` | string | `"stop"` | Wheel style: `"stop"`, `"soft"` (rubber band) or `"wrap"` (endless) |
| `wheelFace` | string | `"both"` | Wheel style: `"ridges"`, `"numbers"` or `"both"` |
| `wheelTravel` | number | from size | Wheel style: points of drag for the whole range, 60 to 4000 |
| `wheelNumberStyle` | string | `"printed"` | Wheel style: numbers `"printed"`, `"engraved"` or `"lit"` |
| `wheelFinish` | string | `"ribbed"` | Wheel style: `"ribbed"`, `"knurled"` or `"glass"` |
| `wheelIndex` | string | `"notch"` | Wheel style: reading mark `"notch"`, `"line"` or `"window"` |
| `wheelWidth` | number | from size | Wheel style: points across the wheel, 24 to 120 |
| `wheelSpacing` | number | about 10 | Wheel style: points between adjacent steps, 4 to 80; spacing x steps is the travel |
| `wheelFine` | bool | `true` | Wheel style: slide off the wheel's side to zoom in and dial finely |
| `wheelFineStep` | number | — | Wheel style: a finer step reachable while fine dialing; must divide `step` |

## What it sends and shows

The `io:` facts above are the machine-readable version: a slider sends its number while you drag (`continuous: false` sends once, on release), and it can follow a number set from outside, so the handle moves when your hub changes the value. The editor previews it at 40.

## Styles

### `"default"`
System `Slider` with optional min/max icons.

### `"scrubber"`
Custom thin progress bar with draggable dot. Used for seek bars, compact volume controls.

### `"radial"`
Circular arc slider. The user drags around an arc to set the value. Configure the arc geometry with `arcAngle`, `arcRotation`, and `arcThickness`.

### Vertical (`orientation: "vertical"`)
Drag runs up and down with the top as `max`; step, detents and `continuous` behave as in the flat slider. The look `"scrubber"` gives a thin compact strip. The drawn track may be thin, but the touch target stays at least 44 pt wide. It fits a 1-column, 3-4-row cell and scales with the group's `grid.scale`.

### `"wheel"`
A thumbwheel seen from its edge, like the volume wheel on the side of a radio: a ridged cylinder you drag to roll and flick to spin. Dragging up (or left, when it lies flat) raises the value, so the surface and its numbers follow your finger. The value is read at the two index marks in the middle, and the step the wheel is on is lit in the fill color.

- `step` sets the detents: the wheel ticks at each one and comes to rest exactly on one. With `step: 0` the wheel is smooth, with fine ridges that you feel as a faint texture instead of ticks.
- `wheelClick` is the tick you feel, `wheelMagnet` how firmly a slow drag sticks at each step and how fast the wheel snaps onto one, and `wheelWeight` how long a flick coasts.
- `wheelEnds` chooses a hard stop, a rubber band, or an endless wheel. On an endless wheel `max` is the same place as `min` (a hue wheel is `min: 0, max: 360` and never shows 360), so make the range a whole number of steps.
- How far you drag follows one rule: **line spacing x steps = travel**. `wheelSpacing` is the distance between adjacent steps at the middle of the wheel; raise it for fewer, wider-spaced lines and more finger travel per step. Left out, each step gets about 10 points (within 1.5 to 4 lengths of the wheel). `wheelTravel` (points for the whole range) is for a smooth wheel, which has no steps to space; on a stepped wheel `wheelSpacing` wins if both are set.
- `orientation: "vertical"` stands the wheel up so it rolls toward and away from you; it fits a 1-column cell 3 or more rows tall. Flat, it takes a 2-row cell with its title above, and fills a taller cell: the wheel grows up to `wheelWidth` (96 points without one) and sits centred.

#### Fine dialing
While dragging, slide your finger away from the wheel, sideways off an upright wheel or up or down off a flat one, and the wheel zooms in: its lines spread apart, the lines and numbers it had skipped fill in between, and each point of drag turns it less, down to a fifth. Slide back and it zooms out. Nothing happens within 36 points of the wheel, so ordinary dragging never triggers it; from there the zoom grows smoothly to 5x over the next 150 points.

With `wheelFineStep` (say `0.1` under `step: 1`) fine dialing also reaches finer values: the fine steps appear between the main lines as hairlines with their own numbers, each one is a light, tight tick while the main steps keep their full thud, and letting go while zoomed in rests the wheel on the nearest fine step and sends its value. Let go on the wheel itself and it rests on a main step as usual. A wheel left on a fine value keeps it until it is turned onto a main step. `wheelFineStep` must divide `step` a whole number of times, and the range must be a whole number of steps. `wheelFine: false` turns fine dialing off.

#### How it looks
The wheel is drawn from the layout's theme: its corners follow the theme's corner radius, its edge is the faint ink line the cards have, and its colors are the slider's own slots. `fill` lights the step the wheel is on, the reading mark and `lit` numbers; `track` is the cylinder; `thumb` is the ridges (the text color until set). Shadow toward both ends and one highlight that stays still while the surface passes under it are what make it read as round.

- `wheelFace`: `"ridges"` is a bare ridged wheel; `"both"` (the default) prints the values on the ridged surface itself, with the ridges fading out softly around each one and standing back under them, so the numbers read as printed on the surface and the rims do the counting; they roll with the wheel toward and away from you, full size at the mark and squeezed and dimmed as they turn away; `"numbers"` is a plain drum with only a tick at each edge. Numbers use the slider's `formatValue`, and thin out to every 2nd, 5th or 10th step rather than crowd.
- `wheelNumberStyle`: `"printed"` is flat paint in the text color; `"engraved"` is cut into the surface, a dark cut with a lit edge on a pale `track` and a pale cut with a shadowed edge on a dark one; `"lit"` glows in the fill color, brightest at the mark.
- `wheelFinish`: `"ribbed"` has a few round ribs, each with a lit and a shadowed side; `"knurled"` is a fine cross-cut diamond grip; `"glass"` is a smooth translucent pane with fine ticks etched at its rims, where the current step glows through.
- `wheelIndex`: the mark the value is read at: a `"notch"` outside each rim, a `"line"` in from both rims that breaks around the number under it, or a framed `"window"` that shows the value itself while the surface rolls behind it.
- `wheelWidth`: how wide the wheel is across its travel (24 to 120 points, never wider than its cell).

#### How it feels
The wheel is made to feel like it has weight. Each step is two things at once: a low, dull thud with a short click on top. `wheelWeight` sets the character as well as the coast: a light wheel is a crisp, thin click; a heavy one is mostly thud, lower and a little longer. `wheelClick: "firm"` makes the click sharper and stronger, and `"none"` is silent.

| What happens | What you feel |
|---|---|
| The wheel leaves rest | the first step is a little stronger: it breaks loose |
| It moves onto a step | a thud under a click, stronger the faster the wheel turns |
| It spins fast | the steps thin to a purr of light clicks, at most about 30 a second, never a buzz |
| It coasts after a flick | the clicks go on and fade as it slows; the thuds come back as the steps spread out |
| The magnet pulls it into a step and it stops | one soft, low settle |
| A smooth wheel (`step: 0`) turns | a very faint tap per ridge, a little stronger with speed |
| It moves onto a fine step while fine dialing | a light, tight tick with no thud; main steps still play in full and are never dropped for one |
| It meets an end (`wheelEnds: "stop"`) | one heavy bump; pushing on gives no more |
| It starts to stretch (`wheelEnds: "soft"`) | one soft, dull bump |
| A value arrives from outside | nothing; the wheel rolls to it silently |

On a phone without that haptic engine the same moments play as simple taps.

## Format Values

| Value | Output | Example |
|-------|--------|---------|
| `"decimal"` | `"72"` or `"3.5"` | Respects `step` for decimal places |
| `"time"` | `"3:45"` | Minutes:seconds from total seconds |
| `"percent"` | `"80%"` | Integer percentage |
| `"none"` | (hidden) | No value display |

## Examples

### Send a seek command only on release
Shows `continuous: false`: the thumb previews while you drag, and the value is sent once when you let go.


```json
{
  "type": "slider", "id": "seek", "position": [0, 0],
  "label": "Playback", "min": 0, "max": 300, "step": 1,
  "style": "scrubber", "formatValue": "time", "continuous": false
}
```


### Basic brightness slider
Shows the default look with an action: dragging sets a room's brightness from 0 to 100, sending the number each step.

```json
{
  "type": "slider",
  "id": "lr-brightness",
  "position": [1, 0],
  "span": [2, 3],
  "min": 0,
  "max": 100,
  "step": 1,
  "defaultValue": 80,
  "label": "Brightness",
  "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "hue-bridge", "type": "brightness", "payload": { "room": "living", "level": "{{value}}" } } }
}
```

### Volume slider with icons
Shows end symbols and a percent readout: a speaker icon at each end, with no header title, and the value written as a percentage.

```json
{
  "type": "slider",
  "id": "volume",
  "position": [0, 0],
  "span": [1, 4],
  "min": 0,
  "max": 1,
  "step": 0.01,
  "defaultValue": 0.5,
  "hideLabel": true,
  "minIcon": "speaker.fill",
  "maxIcon": "speaker.wave.3.fill",
  "formatValue": "percent",
  "tint": "#667eea"
}
```

### Seek scrubber with sync
Shows the thin scrubber look with a time readout that follows live elapsed time from the network and sends a seek when you drag.

```json
{
  "type": "slider",
  "id": "seek-slider",
  "position": [0, 0],
  "span": [1, 4],
  "min": 0,
  "max": 300,
  "step": 1,
  "defaultValue": 0,
  "label": "Position",
  "style": "scrubber",
  "tint": "#FF2D55",
  "formatValue": "time",
  "hideBackground": true,
  "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "player", "type": "command", "payload": { "command": "seek", "position": "{{value}}" } } },
  "sync": [{ "method": "meshsocket", "type": "listen", "event": "broadcast", "filter": { "msg_type": "player_state" }, "valuePath": "elapsed" }]
}
```

### Radial dial
Shows the radial look: a 270-degree arc you drag around, with a thicker line, rotated so the gap sits at the bottom.

```json
{
  "type": "slider", "id": "thermostat", "position": [0, 0], "span": [2, 2],
  "label": "Target", "min": 10, "max": 30, "step": 0.5, "defaultValue": 21,
  "style": "radial", "arcAngle": 270, "arcRotation": 0, "arcThickness": 14,
  "tint": "#FF9500"
}
```

### Quiet slider with undo
Shows `hideValue` and `confirm`: the number is hidden, and after each change a pill with Undo appears for 3 seconds.

```json
{
  "type": "slider", "id": "fan-speed", "position": [0, 0],
  "label": "Fan", "min": 0, "max": 5, "step": 1, "defaultValue": 2,
  "hideValue": true, "confirm": true, "animation": "snappy"
}
```

### EQ band
Shows a thin upright slider for a strip of EQ bands: one column wide, four rows tall, the number below and the track hidden for a clean look.

```json
{
  "type": "slider", "id": "eq-60hz", "position": [0, 0], "span": [4, 1],
  "label": "60", "min": -12, "max": 12, "step": 1, "defaultValue": 0,
  "orientation": "vertical", "style": "scrubber", "valueLabel": "below",
  "track": "shown", "hideBackground": true
}
```

### Volume wheel
Shows the wheel look with steps: an upright knurled thumbwheel, heavy in the hand, that clicks at each of 20 steps, pulls firmly into them and stops with a bump at both ends.

```json
{
  "type": "slider", "id": "amp-volume", "position": [0, 0], "span": [4, 1],
  "label": "Volume", "min": 0, "max": 100, "step": 5, "defaultValue": 35,
  "style": "wheel", "orientation": "vertical", "wheelClick": "firm", "wheelMagnet": 0.8, "wheelWeight": 0.8,
  "wheelFace": "ridges", "wheelFinish": "knurled", "wheelIndex": "line", "valueLabel": "below"
}
```

### Smooth fine-tuning wheel
Shows a wheel with no steps: `step: 0` makes it smooth, a long `wheelTravel` makes it fine, a low `wheelWeight` stops it soon after a flick, and the glass finish suits it.

```json
{
  "type": "slider", "id": "focus-trim", "position": [0, 0], "span": [2, 4],
  "label": "Focus", "min": 0, "max": 1, "step": 0, "defaultValue": 0.4,
  "style": "wheel", "wheelFace": "ridges", "wheelFinish": "glass", "wheelTravel": 1600, "wheelWeight": 0.2,
  "formatValue": "decimal:3"
}
```

### Endless hue wheel
Shows `wheelEnds: "wrap"`: the wheel turns forever through 0 to 359 degrees, a heavy `wheelWeight` lets a flick spin it a long way, and its numbers are lit in the fill color behind a window.

```json
{
  "type": "slider", "id": "lamp-hue", "position": [0, 0], "span": [2, 4],
  "label": "Hue", "min": 0, "max": 360, "step": 1, "defaultValue": 210,
  "style": "wheel", "wheelEnds": "wrap", "wheelWeight": 0.9, "wheelClick": "none",
  "wheelNumberStyle": "lit", "wheelIndex": "window",
  "formatValue": "suffix:°", "tint": "#FF9F0A"
}
```

### Number drum
Shows `wheelFace: "numbers"` with engraved numbers: the values are cut into a plain, pale drum and roll toward you, with a soft end that stretches and springs back.

```json
{
  "type": "slider", "id": "timer-minutes", "position": [0, 0], "span": [4, 1],
  "label": "Minutes", "min": 0, "max": 60, "step": 1, "defaultValue": 15,
  "style": "wheel", "orientation": "vertical", "wheelFace": "numbers", "wheelNumberStyle": "engraved",
  "wheelEnds": "soft", "wheelWidth": 56, "valueLabel": "none", "colors": { "track": "#C7C7CC" }
}
```

### Fine dialing wheel
Shows `wheelSpacing` and `wheelFineStep`: steps of 1 degree spaced 28 points apart, with tenths that appear when you slide your finger off the wheel's side while dragging.

```json
{
  "type": "slider", "id": "oven-probe", "position": [0, 0], "span": [3, 4],
  "label": "Probe target", "min": 40, "max": 90, "step": 1, "defaultValue": 63,
  "style": "wheel", "wheelSpacing": 28, "wheelFineStep": 0.1, "wheelFace": "both",
  "wheelNumberStyle": "printed", "wheelWidth": 64, "formatValue": "suffix:°"
}
```

### Themed slider
Shows `theme` overrides: a tall track, a large square-ish handle with no shadow, and a custom accent, for a bolder bar.

```json
{
  "type": "slider", "id": "bold-level", "position": [0, 0],
  "label": "Level", "min": 0, "max": 10, "step": 1, "formatValue": "decimal",
  "theme": { "trackHeight": 44, "thumbSize": 40, "thumbRadius": 8, "thumbShadow": false, "trackColor": "#2C2C2E", "thumbColor": "#FFFFFF", "cornerRadius": 20 }
}
```

## Behavior
- With `continuous: true` (default), all styles send actions as the dragged value changes, plus one final action on release. Repeated movement within the same detent does not send extra change actions.
- With `continuous: false`, the thumb and local value preview throughout the drag, but only release sends an action. Cancellation or removal restores the starting value without sending an action, unless a newer remote value has replaced the preview. VoiceOver adjustments remain immediate.
- `hideValue: true` hides header and radial readouts while retaining the label and spoken value.
- Positive `step` snaps relative to `min`; `step <= 0` is continuous. Values always stay within the range, and both endpoints are reachable even when the span is not a multiple of `step`.
- Reversed bounds are sorted; equal bounds produce a fixed value. Incoming values outside the range are clamped for display without writing back during rendering.
- All styles animate remote changes. Radial fill and thumb move together along the arc; dragging follows the finger immediately. Reduce Motion disables travel animation. Arc sweep clamps to 1–360° and thickness to 1–40 pt.
- Drag cancellation and removal end the editing session, allowing the attribute editor to close its undo group.
- Network-synced value updates animate smoothly unless the user is actively dragging
- No default haptic (system provides its own slider feedback). The wheel look is the exception: it plays its own ticks, set by `wheelClick` (`"none"` silences them).
- The wheel look sends by the same rules: each new value while it is dragged or coasting when `continuous` is on, and once when it comes to rest. Catching a coasting wheel stops it. Reduce Motion drops the coast and the glide: the wheel settles at once.

## Related
- [[shared-properties]] — Base fields
- [[#Relevant Fields]] — Full field reference
- [[actions]] — `{{value}}` substitution
- [[sync]] — Value sync from network
- [[haptics]] — The app's haptic profiles; the wheel style has its own
