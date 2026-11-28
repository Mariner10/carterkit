---
type: model3d
label: 3D Model
icon: cube
category: display
since: "2.0.1"
defaultSpan: [4, 4]
addIntent: show
pickerCategory: Media
friendlyName: 3D model
oneLiner: A model or scan that turns with live data
aliases: [3d, model, stl, usdz, ply, las, cad, orientation, imu, attitude, quaternion, point cloud, lidar, scan]
depth: complete
starterPreset: {"label": "Model"}
io:
  - emits: none
  - receives: pose
    role: follow
    type: json
    shape: {"q?": ["number"], "euler?": ["number"], "position?": ["number"], "scale": "number?", "vectors?": [{"from?": ["number"], "dir": ["number"], "color": "color?", "label": "text?", "frame": "model|world?"}], "samples?": [{"t": "number", "q?": ["number"], "euler?": ["number"]}], "points?": ["number"], "pointColors?": ["number"]}
    from: [hub, mqtt, http, sensor, default]
    says: how the model is turned (a quaternion or roll, pitch and yaw), where it sits, how big it is, which arrows to draw and any live points (a LiDAR sweep)
    reacts: the model eases to each new orientation every frame, the arrows redraw and new points replace the last frame's; keys a frame leaves out keep what is shown
    example: {"euler": [0, 20, 45]}
    since: "2.0.1"
  - sample: {"euler": [20, -15, 30], "vectors": [{"from": [0, 0, 0], "dir": [0, 0, 0.6], "label": "Wind"}]}
    next: {"euler": [0, 30, 120]}
states:
  - state: loading
    by: {"phase": "loading"}
    says: Fetching and opening the model file, with a spinner until it is ready.
  - state: noModel
    by: {"set": {"model": ""}}
    says: No model file is set, so the control shows a cube and says so (live points still draw).
    shows: No model
  - state: hubNotYet
    by: {"set": {"model": "hub://item"}}
    says: The model is a file on the hub, which this version can't fetch yet.
    shows: Hub files aren’t available yet
  - state: offline
    by: {"phase": "failedOffline"}
    says: The phone has no connection, so a model at a web address can't download; it says so rather than blame the file.
    shows: You’re offline, so the model can’t download
  - state: unreachable
    by: {"phase": "failedUnreachable"}
    says: The phone is online but the model's server did not answer (no such host, timed out, or a secure connection failed).
    shows: Couldn’t reach the model’s server
  - state: refused
    by: {"phase": "failedRefused"}
    says: The server answered with an error, such as 404 for a file that is not there; the control names the code.
  - state: tooLarge
    by: {"phase": "failedTooLarge"}
    says: The file is over the 64 MB a model may be.
  - state: badFile
    by: {"phase": "failedBadFile"}
    says: The file arrived but is not a model this app reads (or the address is not one it can fetch).
    shows: Couldn’t read the model file
fields:
  - name: label
    edit: inline
    depth: surface
    title: Title
    type: string
    description: Header label above the model
    summary: The heading above the model
    does: Shows this text above the model in the title text size; with no text there is no header line.
  - name: hideLabel
    edit: part
    title: Label
    depth: hold
    under: label
    type: bool
    default: false
    description: Hide the title
    summary: The model without a caption
    does: Removes the title line when on so the model takes the whole card.
  - name: model
    category: content
    edit: inline
    depth: surface
    title: Model file
    type: string
    description: "URL of a model (STL binary or ASCII, PLY, USDZ) or a point cloud (PLY without faces, XYZ/PTS/CSV text, uncompressed LAS): https, data: (up to 512 KB) or file:. hub:// files are accepted and show as not available yet"
    summary: Which 3D file or scan to show
    does: Loads this model or point cloud, centres it and scales it to fit the card; a download is kept on the phone by its URL. A scan over 300,000 points is thinned evenly.
  - name: tint
    edit: color
    title: Model color
    tab: style
    type: color
    description: Colour of the model (unset = clay grey); a USDZ model and a coloured PLY keep their own colours
    summary: The color of the model
    does: Paints the model in this color under the scene's lights; a USDZ model and a PLY with colours keep the colors they were made with.
  - name: finish
    group: model3dConfig
    category: look
    tab: style
    title: Finish
    type: enum
    values: [matte, satin, gloss, metal]
    default: satin
    description: How the model's surface takes the light; a USDZ model keeps its own materials
    summary: How shiny the model is
    does: Sets the surface from chalky (matte) through a soft sheen (satin) and a lacquer (gloss) to polished metal that reflects the studio light.
    valueHelp: {"matte": "no shine, like chalk or raw plastic", "satin": "a soft sheen", "gloss": "a clear lacquer with a sharp highlight", "metal": "polished metal"}
    valueTitles: {"matte": "Matte", "satin": "Satin", "gloss": "Gloss", "metal": "Metal"}
    valueSymbols: {"matte": "circle.fill", "satin": "circle.lefthalf.filled", "gloss": "sparkle", "metal": "cylinder.split.1x2"}
  - name: pointColor
    group: model3dConfig
    category: look
    tab: style
    title: Point color
    type: enum
    values: [auto, height, intensity, solid]
    default: auto
    description: How points are coloured; auto uses the scan's own colours, else height
    summary: How a point cloud is colored
    does: Colors each point by the scan's own colors (auto, falling back to height), by height from low to high, by the scanner's return intensity, or all in the model color.
    valueHelp: {"auto": "the scan's own colors, else by height", "height": "dark blue low through green to yellow high", "intensity": "grey by how strongly each point reflected", "solid": "every point in the model color"}
    valueTitles: {"auto": "Auto", "height": "Height", "intensity": "Intensity", "solid": "Solid"}
    valueSymbols: {"auto": "wand.and.stars", "height": "mountain.2", "intensity": "light.max", "solid": "paintpalette"}
  - name: pointSize
    group: model3dConfig
    category: look
    tab: style
    edit: scrub
    title: Point size
    min: 0.25
    max: 4
    step: 0.25
    type: number
    default: 1
    description: Point size as a multiple of the automatic size
    summary: How big each point is drawn
    does: Draws each point this many times its automatic size, from a quarter to four times; dense scans start with finer points than sparse ones.
  - name: extent
    group: model3dConfig
    category: content
    edit: scrub
    title: Live range
    min: 0.1
    max: 1000
    step: 0.5
    type: number
    description: With no model file, the half-width of the space live points are shown in, in their units (a LiDAR's range); unset fits the points
    summary: How much space live points are shown in
    does: Keeps the view centred on the origin and this many units out to each side, so a sensor's sweep never resizes the view; unset, the view fits the points and only grows.
  - name: hideBackground
    tab: style
    type: bool
    default: false
    description: Remove the card behind the model
    summary: The card behind the model
    does: Removes the card fill when on so the model floats on the layout.
  - name: camera
    group: model3dConfig
    category: behaviour
    title: View
    type: enum
    values: [orbit, fixed]
    default: orbit
    description: orbit lets a drag turn the view and a pinch zoom; fixed keeps the starting view
    summary: Whether people can turn the view
    does: With orbit one finger turns the view around the model, two fingers slide it, a pinch zooms and a double tap goes back to the start; fixed never moves.
    valueHelp: {"orbit": "drag to turn the view, two fingers to slide it, pinch to zoom, double tap to go back", "fixed": "the view stays where the start angle and height put it"}
    valueTitles: {"orbit": "Orbit", "fixed": "Fixed"}
    valueSymbols: {"orbit": "rotate.3d", "fixed": "camera"}
  - name: azimuth
    group: model3dConfig
    category: look
    edit: scrub
    unit: deg
    title: Start angle
    min: -180
    max: 180
    step: 5
    type: number
    default: 30
    description: Where the view starts around the up axis, in degrees
    summary: Which side of the model faces you first
    does: Turns the starting view around the model's up axis by this many degrees, from -180 to 180.
  - name: elevation
    group: model3dConfig
    category: look
    edit: scrub
    unit: deg
    title: Start height
    min: -85
    max: 85
    step: 5
    type: number
    default: 20
    description: How far above the horizon the view starts, in degrees
    summary: How far above the model the view starts
    does: Raises the starting view this many degrees above the horizon, from -85 (from below) to 85 (from the top).
  - name: upAxis
    group: model3dConfig
    category: content
    title: File up axis
    type: enum
    values: [auto, y, z]
    default: auto
    description: The file's up axis; auto reads STL, LAS and XYZ as Z-up and USDZ and PLY as Y-up
    summary: Which way is up in the file
    does: Stands the model upright by naming the axis that points up in the file; auto treats STL, LAS and XYZ as Z-up and USDZ and PLY (phone scans) as Y-up.
    valueHelp: {"auto": "STL, LAS and XYZ are Z-up; USDZ and PLY (phone scans) are Y-up, as their tools write them", "y": "the file's Y axis points up", "z": "the file's Z axis points up"}
    valueTitles: {"auto": "Auto", "y": "Y up", "z": "Z up"}
    valueSymbols: {"auto": "wand.and.stars", "y": "arrow.up", "z": "arrow.up.square"}
  - name: defaultValue
    since: "2.0.1"
    tab: data
    type: object
    description: The pose drawn before the first data arrives, written as the data itself (euler angles, vectors)
    summary: The pose shown before data arrives
    does: Draws the model in this pose until the first real data replaces it.
themeFields:
  - use: cornerRadius
    does: "Rounds the card's corners from square (0) to 30 points."
  - use: controlPadding
    does: "Adds 0 to 24 points between the card's edge and the model."
  - use: surfacePrimary
    summary: "The fill behind the model"
    does: "Paints the card behind the model in this color including transparency."
  - use: accentColor
    does: "Colors the arrows wherever no color is set directly."
  - use: foregroundColor
    does: "Colors the arrow labels wherever no color is set directly."
  - use: secondaryColor
    summary: "The quieter text color"
    does: "Colors the title above the model."
  - use: borderColor
    does: "Draws the card's outline in this color."
  - use: borderWidth
  - use: labelFontSize
    does: "Sets the title's text size from 8 to 24 points."
colorSlots:
  - slot: model
    default: neutral
    alias: tint
    since: "2.0.1"
    summary: The color of the model
    does: Paints the model (and points set to solid); until set it follows the neutral role when the palette sets one, else clay grey. A USDZ model and a coloured PLY keep their own colours.
  - slot: arrow
    default: primary
    since: "2.0.1"
    summary: The color of arrows with no color of their own
    does: Draws every arrow whose vector names no color; until set it follows the primary role, the accent.
---

# 3D Model

A 3D model on a card **(Pro)**: an STL, PLY or USDZ file, or a scan's point cloud, lit,
framed and turned by live data. A hub with an IMU sends a quaternion and the model turns with the
object; a printer hub serves the print's STL and draws the toolhead as an arrow; a LiDAR
hub sends each sweep as points; bound to the phone's own attitude it turns with the phone,
no network involved. Drag to look around it, two fingers to slide, pinch to zoom.

## Type
`"model3d"`

## Relevant Fields
Inherits all [[shared-properties]]. Key fields:

| Field | Type | Default | Description |
|---|---|---|---|
| `model` | string | — | A model (STL binary or ASCII, PLY, USDZ) or a point cloud (PLY without faces, XYZ/PTS/CSV text, uncompressed LAS): `https://…`, `data:…` (a small file inline, up to 512 KB) or `file:…`. `hub://…` (a file a hub serves) is accepted and shows "not available yet" until hubs can send files. Compressed LAZ isn't read |
| `label` | string | — | Title above the model |
| `tint` | color | clay grey | Color of the model (a USDZ and a coloured PLY keep their own) |
| `model3dConfig.finish` | string | `"satin"` | `matte`, `satin`, `gloss` or `metal` |
| `model3dConfig.pointColor` | string | `"auto"` | Points by the scan's own colors (`auto`, else height), `height`, `intensity` (LAS/PTS) or `solid` (the model color) |
| `model3dConfig.pointSize` | number | `1` | Point size as a multiple of the automatic one |
| `model3dConfig.extent` | number | — | With no file, live points show in this half-width around the origin (a sensor's range); unset fits them and only grows |
| `model3dConfig.camera` | string | `"orbit"` | `orbit`: one finger turns the view, two slide it, pinch zooms, double tap goes back. `fixed`: the view never moves |
| `model3dConfig.azimuth` | number | `30` | Starting view angle around the up axis, degrees |
| `model3dConfig.elevation` | number | `20` | Starting view height above the horizon, degrees |
| `model3dConfig.upAxis` | string | `"auto"` | The file's up axis: `auto` (STL, LAS, XYZ Z; USDZ, PLY Y), `y` or `z` |

The model is centred and scaled so it spans about one unit, whatever the file's units, and
the view frames it. Downloads are kept on the phone by URL. A scan over 300,000 points is
thinned evenly; each point draws as a small unlit dot, sized to the cloud's density.

## Data shape

The control holds one JSON document (a [[sync]] payload, or `defaultValue`). Every key is
optional, and **a key a frame leaves out keeps what is shown**: a 20 Hz orientation feed
need not resend its arrows. `"vectors": []` removes them.

| Key | Shape | Meaning |
|---|---|---|
| `q` | `[x, y, z, w]` | Orientation as a quaternion (normalized on arrival) |
| `euler` | `[roll, pitch, yaw]` | Orientation in degrees, when there is no `q`: roll about X, pitch about Y, yaw about Z, applied yaw first |
| `position` | `[x, y, z]` | Where the model sits, in model units (the model spans about 1) |
| `scale` | number | Size multiplier, default 1 |
| `vectors` | `[{from, dir, color, label, frame}]` | Arrows from `from` along `dir` (its length is the arrow's). `color` is any color (`primary`, `#FF9500`, `$name`; `accent` = the arrow slot). `frame: "world"` keeps the arrow still while the model turns; otherwise it turns with the model |
| `samples` | `[{t, q}]` | A batch of timed orientations (`t` in seconds), played back in time order: five 100 Hz readings in one 20 Hz frame look like 100 Hz. Used instead of `q` when present |
| `points` | `[x, y, z, x, y, z, …]` or `[[x, y, z], …]` | Live points in the model file's units (with no file, `extent` or their own bounds frame them). Each frame's points replace the last; `[]` clears them. Up to 30,000 a frame; a relay frame holds about 8,000 |
| `pointColors` | `[r, g, b, …]` or `[[r, g, b], …]` | One 0-255 color per live point; without it they follow `pointColor` |

A bare `[x, y, z, w]` array is a `q` on its own: the shape of the phone's
`motion.attitude` reading ([[sensors]]).

**Axes.** Z is up, right-handed (X right, Y away): the frame IMUs and the phone report in,
so their quaternions apply as they arrive. STL files are Z-up by convention; USDZ files are
Y-up and are stood upright to match (`upAxis` overrides either).

## Examples

### Part from a URL
Demonstrates `model`: an STL file fetched once, kept on the phone and shown lit and framed; drag to look around it.
```json
{
  "type": "model3d",
  "id": "part",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Bracket",
  "model": "https://example.com/models/bracket.stl"
}
```

### Turned by a hub's IMU
Demonstrates a live `pose`: the hub sends how the model is turned 20 times a second and the model eases to each one. Each message is `{"pose": {"q": [x, y, z, w]}}`.
```json
{
  "type": "model3d",
  "id": "board",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Sensor board",
  "model": "https://example.com/models/board.stl",
  "sync": [{ "method": "meshsocket", "type": "listen", "event": "broadcast", "filter": { "msg_type": "imu" }, "valuePath": "pose" }]
}
```

### Turned by this phone
Demonstrates `sensor: "motion.attitude"`: the model turns with the phone, with no network.
```json
{
  "type": "model3d",
  "id": "phone",
  "position": [0, 0],
  "span": [4, 4],
  "label": "This phone",
  "model": "https://example.com/models/phone.stl",
  "sync": [{ "method": "sensor", "sensor": "motion.attitude" }]
}
```

### Fixed tilt with arrows
Demonstrates `defaultValue` with `euler` and two `vectors`: the model rests tilted, one arrow turns with it and a green one stays upright in the world.
```json
{
  "type": "model3d",
  "id": "forces",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Forces",
  "model": "https://example.com/models/arm.stl",
  "defaultValue": {
    "euler": [15, -20, 35],
    "vectors": [
      { "from": [0, 0.4, 0], "dir": [0, 0.25, 0], "label": "F" },
      { "from": [0, 0, 0], "dir": [0, 0, 0.6], "frame": "world", "color": "#34C759", "label": "Up" }
    ]
  }
}
```

### A LiDAR scan
Demonstrates a point cloud: a PLY exported from a phone scanner app (Y-up, with colours) shown as dots in its own colours; LAS and XYZ files work the same way.
```json
{
  "type": "model3d",
  "id": "yard",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Yard scan",
  "model": "https://example.com/scans/yard.ply",
  "model3dConfig": { "elevation": 35, "pointSize": 1.5 }
}
```

### Live LiDAR sweep
Demonstrates live `points` and `extent`: a hub with a spinning 2D LiDAR sends each sweep in metres; the view stays 6 m out from the sensor and draws the points in green. Each message is `{"scan": {"points": [x, y, 0, …]}}`.
```json
{
  "type": "model3d",
  "id": "lidar",
  "position": [0, 0],
  "span": [4, 4],
  "label": "LiDAR",
  "model3dConfig": { "extent": 6, "elevation": 60, "pointColor": "solid" },
  "tint": "#34C759",
  "sync": [{ "method": "meshsocket", "type": "listen", "event": "broadcast", "filter": { "msg_type": "lidar" }, "valuePath": "scan" }]
}
```

### Fixed view of a USDZ
Demonstrates `model3dConfig`: the view starts straight on and a little above, and never moves; the USDZ keeps its own materials.
```json
{
  "type": "model3d",
  "id": "statue",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Statue",
  "model": "https://example.com/models/statue.usdz",
  "model3dConfig": { "camera": "fixed", "azimuth": 0, "elevation": 10 }
}
```

### Colored model, no card
Demonstrates `tint` and `hideBackground`: an orange STL floating on the layout without a title.
```json
{ "type": "model3d", "id": "gear", "position": [0, 0], "span": [3, 3], "model": "https://example.com/models/gear.stl", "tint": "#FF9500", "hideBackground": true, "hideLabel": true }
```

## Behavior
- Every display frame the model eases toward the newest orientation, position and scale,
  so a 20 Hz feed looks smooth. A change under 0.2° is ignored so a model at rest stays still.
- Under Reduce Motion the model jumps to each new pose instead of easing.
- A soft studio light (bright above, darker below) and three lights that follow the view
  keep the side facing you lit; curved surfaces shade smoothly while edges sharper than
  35° stay crisp. The card and colors follow the layout's theme in light and dark.
- Points are unlit, so a scan's colors read as captured.
- A fast feed redraws this control alone, not the rest of the grid.
- `hub://` files show "Hub files aren't available yet". A file that fails to load says why: the phone is offline,
  the server could not be reached, the server refused it (with its error code), it is over 64 MB, or it is not a
  model file this app reads.
- VoiceOver reads the title and "3D model".

## Related
- [[sensors]] — `motion.attitude`, the phone's own turn
- [[sync]] — where a pose comes from
- [[image]] — a flat picture instead
