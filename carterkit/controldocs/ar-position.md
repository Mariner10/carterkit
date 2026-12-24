---
type: arPosition
label: AR Position
icon: location.viewfinder
category: controls
since: "2.0.2"
defaultSpan: [4, 2]
addIntent: show
pickerCategory: Media
friendlyName: Position in your home
oneLiner: Sends where this phone is in your home to your hub
aliases: [lidar, ar, position, location indoors, room position, tracking, pose]
depth: complete
starterPreset: {"label": "Where am I"}
io:
  - emits: none
  - receives: none
states:
  - state: needsStart
    by: {"phase": "needsStart"}
    says: The first time on a layout the card says what it sends and waits for Start; nothing runs before that tap.
    shows: Share this phone's position
  - state: paused
    by: {"phase": "paused"}
    says: Paused from the card; nothing is tracked or sent until Start.
    shows: Paused
  - state: starting
    by: {"phase": "starting"}
    says: AR tracking is starting; moving the phone slowly helps it lock on.
    shows: Starting…
  - state: findingYou
    by: {"phase": "relocalizing"}
    says: The phone is matching the room to the map it saved last time, so the hub's calibration still applies.
    shows: Finding where you are
  - state: tooFast
    by: {"phase": "excessiveMotion"}
    says: The phone moved too fast to track; it recovers when you slow down.
    shows: Slow down
  - state: cantSee
    by: {"phase": "insufficientFeatures"}
    says: The room is too dark or too blank to track.
    shows: Can't see enough
  - state: needsCalibration
    by: {"phase": "needsCalibration"}
    says: Poses reach the hub, but in the phone's own frame; the hub's marks are listed to tap.
    shows: Needs calibration
  - state: tracking
    by: {"phase": "tracking"}
    says: Calibrated and sending; the line under it is the hub's estimate of how close the calibration is.
    shows: Tracking
  - state: notAtHome
    by: {"phase": "relayOnly"}
    says: The layout reaches its hub only through Connect+, and positions are never sent that way; it works on the hub's own network or over a direct link. A tap tries the direct link again.
    shows: Works at home
  - state: noHub
    by: {"phase": "noHub"}
    says: No hub is on the layout's channel to send to.
    shows: No hub yet
  - state: unsupported
    by: {"phase": "unsupported"}
    says: This device has no AR tracking (a Mac, or an old phone).
    shows: AR isn't available on this device
fields:
  - name: label
    since: "2.0.2"
    edit: inline
    depth: surface
    title: Title
    type: string
    description: Header label
    summary: The name shown above the status
    does: Shows this text above the card in the label font size (8-24 pt, default 12); with no label no header row appears.
  - name: sendRate
    since: "2.0.2"
    effect: behavior
    edit: scrub
    depth: hold
    title: Send every
    type: number
    min: 0.034
    max: 2
    default: 0.1
    description: Seconds between positions sent (0.1 = 10 a second)
    summary: How often the position is sent
    does: Sends one position every this many seconds while tracking (0.1 = ten a second), never faster than the hub allows; a change in tracking is sent at once.
  - name: hub
    since: "2.0.2"
    edit: part
    depth: hold
    title: Hub
    type: string
    description: The hub that receives the position (its target_name). Left empty, the layout's audio hub, else the only hub on the channel
    summary: Which hub gets the position
    does: Names the hub to send to. Left empty it uses the layout's audio hub, else the one hub on the channel.
  - name: hideLabel
    since: "2.0.2"
    edit: part
    depth: hold
    title: Hide title
    type: bool
    default: false
    description: Hide the header label
    summary: Show the card without its title row
    does: On hides the title row above the card even when a label is set; off shows it.
themeFields:
  - use: cornerRadius
    summary: How round the card corners are
    does: Rounds the control's card corners from 0 to 30 pt (default 12).
  - use: controlPadding
    summary: The gap between card edge and status
    does: Sets the space inside the card around the status and marks from 0 to 24 pt (default 8).
  - use: surfacePrimary
    does: Fills the card behind the status with this color, default a faint white wash.
  - use: foregroundColor
    summary: The color of the status and mark names
    does: Colors the status line and each mark's name, default white.
  - use: accentColor
    summary: The color of Start and tapped marks
    does: Colors the Start button and the tick beside each mark you have tapped.
  - use: borderColor
    summary: The card's outline color
    does: Draws the card's outline in this color, default a faint white.
  - use: borderWidth
    does: Sets the outline thickness from 0 to 5 pt (default 1).
  - use: secondaryColor
    summary: The color of the title
    does: Colors the label above the card, default a soft white.
  - use: labelFontSize
    does: Sets the label text size from 8 to 24 pt (default 12).
colorSlots:
  - slot: label
    default: secondaryColor
    since: "2.0.2"
    summary: The color of the title
    does: Colors the label above the card; until set it keeps the theme's secondary text color.
---

# AR Position

Sends where this phone is in your home to your hub, from the phone's AR tracking (LiDAR where the phone has it; other phones track too, a little less steadily in dim or bare rooms). Use it to give a home system ground truth: a presence setup can pair the phone's exact spot with what its sensors heard at that moment.

The card shows the tracking, the path to the hub and the calibration; there is no camera picture. Only numbers leave the phone (position in metres, which way it faces, the tracking state, the time), only to the layout's own hub, and never camera images. The map of the room that lets the phone find itself again stays on the phone and is not backed up.

It runs only while the card is on screen and the app is open: it stops when you leave the layout, lock the phone or switch apps. The first time on a layout it waits for **Start**, then starts by itself when shown; **Pause** on the card stops it.

## The hub
A carterkit hub receives the positions: `hub.ar_position(marks=[...])`. The hub owns the calibration. It lists marks (spots with a known place in your home, like "Hold the phone against the TV's top-left corner"); you hold the phone at a mark and tap it on the card. Two marks calibrate it, more make it better; the hub shows how far off each mark is and names one that disagrees, so you can tap it again. After that the hub has the phone's position in your home's own coordinates. Calibration is kept per saved room map: next time the phone finds itself in the room again ("Finding where you are") and the calibration still applies.

Positions go over the direct link, or the hub's own network. They never go through Connect+: if the layout reaches its hub only that way, the card says **Works at home**.

## Type
`"arPosition"`

## Relevant Fields
Inherits all [[shared-fields]]. Key fields:

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `label` | string | — | Header label |
| `sendRate` | number | `0.1` | Seconds between positions sent |
| `hub` | string | the layout's audio hub, else the only hub | The hub that receives the position |
| `hideLabel` | bool | `false` | Hide the header label |

## States
- **Share this phone's position**, with what it sends and a Start button, the first time on a layout.
- **Starting…** "Move the phone slowly." while tracking locks on.
- **Finding where you are** "Look around the room you calibrated in." while the phone matches its saved room map.
- **Slow down** "Moving too fast to track." and **Can't see enough** "Too dark or blank: point the phone at the room." when tracking is limited.
- **Needs calibration** with the hub's own line, such as "Hold the phone at a mark and tap it. 2 more needed."
- **Tracking** with the hub's line, such as "Calibrated, about 4 cm."
- **Works at home** "On the hub's Wi-Fi or a direct link." when only Connect+ reaches the hub. Tap to try the direct link again.
- **No hub yet** when no hub is on the layout's channel.
- **AR isn't available on this device** on a Mac or a phone without AR tracking.

## Examples

### Walk the house
The card sends this phone's position ten times a second to the layout's hub, under the title Where am I.
```json
{
  "type": "arPosition",
  "id": "where",
  "position": [0, 0],
  "span": [4, 2],
  "label": "Where am I"
}
```

### A slower stream to a named hub
Two positions a second to the hub called house, when more than one hub is on the channel.
```json
{
  "type": "arPosition",
  "id": "survey",
  "position": [0, 0],
  "span": [4, 2],
  "label": "Survey",
  "hub": "house",
  "sendRate": 0.5
}
```

### Just the card, five a second
The status and marks with no title row, on a deep green card, sending five positions a second.
```json
{
  "type": "arPosition",
  "id": "walk",
  "position": [0, 0],
  "span": [4, 2],
  "hideLabel": true,
  "sendRate": 0.2,
  "backgroundColor": "#14532D"
}
```

## Related
- [[shared-fields]] — Base fields
- [[video]] — A live camera from the hub, over the same direct link
- [[publishers]] — Other readings this phone can send
