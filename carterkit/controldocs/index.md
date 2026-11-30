---
type: index
label: CAR-TER Guide
icon: book.fill
category: system
fields:
  - name: overview
    type: string
    description: What CAR-TER is and how it works
---

# CAR-TER

**Customizable Adaptive Remote & Telemetry Enabled Reporting**

Your phone becomes any remote. Design your own interface with JSON, connect over MeshSocket, and control anything — smart home, music, IoT, dev tools — all from one app.

---

## How It Works

CAR-TER renders **layouts** — JSON files that describe a grid of interactive controls. Each control can send commands and receive live data over a persistent WebSocket mesh.

![](control-preview://controls-showcase)

A layout defines **tabs**, each containing a **grid** of controls. Controls range from simple buttons and toggles to live gauges, sparklines, maps, and graphs. Everything is driven by data — what you see on screen is exactly what the JSON describes.

---

## The Control System

Every control in CAR-TER is declared as a JSON object with a `type`, `id`, and grid `position`. The system supports **51 control types** across three categories:

### Input Controls
Buttons, toggles, sliders (a bar, a scrubber, a radial dial or a weighted thumbwheel), steppers, pickers, date pickers, text inputs, color pickers, and segmented controls. These send user actions to your server. The **camera** control scans QR codes, barcodes, and text live — detections are on the mesh the moment they're seen. Container controls — **carousels**, **flip cards**, and **accordions** — arrange sets of groups into swipeable pages, flippable faces, and collapsible sections.

The **drag pack** makes arrangement itself the input: [[sortboard|sortboards]] drag items between bound zones (kanban, seating, triage), [[pinboard|pinboards]] place markers anywhere on a freeform surface (floor plans, maps, photos), and the [[compass|compass ring]] mixes drag with the device's heading sensor — point the needle at a puck to fire its action. The [[canvas]] goes structural: a pan/zoom freeform surface hosting whole *working* controls at any position and size, rearrangeable in place. Every drop emits `pickup`/`place`/`layout` events, and the whole arrangement round-trips as synced state a server can seed or rearrange.

The [[touchpad|touch pad]] is a whole remote in one control: a surface that recognises taps, swipes that step and repeat, edge taps, two-finger scrolls, pinches and a click-wheel ring, sends each as one small message, and shows what the hub says it is controlling.

The [[ar-position|AR position]] card sends where this phone is in your home to your hub, from the phone's AR tracking: positions only, never camera images, and only at home or over the direct link; the hub calibrates it to your own floor plan from marks you tap.

### Audio and background

Any hub can stream music to the phone: the [[audio]] block, the `player` readings and actions, and the [[airplay]] control turn a layout into a music system that plays on the lock screen, in Control Center and over AirPlay. A [[background]] block says what may keep running when the layout is not on screen; nothing runs until the user allows it.

### Display Controls
Gauges, progress rings, sparklines, labels, images, maps, and graphs. These visualize incoming telemetry data in real time. The [[stat-tile|stat tile]] is a whole KPI in one card — the number, its change against a reference, a threshold tint, and a faint trend. The [[model3d|3D model]] shows an STL or USDZ file turned by live data: a hub's IMU, a printer's toolhead as an arrow, or the phone's own attitude. The [[symbol]] control is the glyph itself — SF Symbols with native rendering modes, variable layers, and looping effects, plus custom rain, snow, and sparkles, animated on the phone with no server frames.

The **chart pack** blurs the line: [[chart|charts]] (bar/line/area/scatter/histogram/waterfall) with tappable datums, [[pie-chart|pie charts]] that double as spin-to-select wheels and radial menus, [[heatmap|heatmaps]] you can paint like an LED matrix or weekly scheduler, and [[radar|radar profiles]] whose vertices drag like a multi-parameter tuner. The statistical wing goes further: [[box-plot|box/violin plots]] that compute quartiles and densities on-device, [[gantt|gantt timelines]] whose bars drag like progress sliders, [[sankey|sankey flows]] and [[chord|chord matrices]] that spotlight on tap, and [[treemap|treemaps]] with Files-style drill-down. Every one displays live data *and* talks back.

The [[key-value|key–value table]] closes the last shape gap: a feed that returns an *object* rather than an array renders as labeled rows, chips, or cards without unrolling it into one label per key.

![](control-preview://gauge-demo)

### Data Flow
Every control can **sync** with a backend. Input controls fire **actions**; display controls **listen** for incoming data and update automatically. The connection block is standardized: the same `filter`/`valuePath`/`{{value}}` vocabulary works over a MeshSocket server, an **MQTT broker**, a polled **HTTP API** ([[sources]]), or the on-device [[local-store]] — `method` just picks the wire, so you know exactly what a control accepts and emits no matter the backend. A layout can also [[derive]] values on the phone (watts = volts × amps) from what its controls show, with no server code.

![](control-preview://sparkline-demo)

---

## MeshSocket Protocol

CAR-TER communicates through **MeshSocket** — a lightweight WebSocket mesh networking protocol. Devices connect to a central server and join **channels** with assigned **roles**.

![](control-preview://mesh-diagram)

### How Devices Connect

1. Each device opens a WebSocket to the MeshSocket server
2. The device sends an `identify` message with its name, channel, and role
3. The server routes messages between devices in the same channel
4. Controls fire events that flow through the mesh to all listeners

### Message Types

- **emit** — fire-and-forget broadcast to the channel
- **request** — send a message and await a response
- **broadcast** — server pushes data to all channel members
- **identify** — authenticate and join a channel

### Sync Configuration

Controls declare their data bindings in a `sync` array:

```json
{
  "type": "gauge",
  "id": "cpu-gauge",
  "sync": [{
    "method": "meshsocket",
    "type": "listen",
    "event": "broadcast",
    "filter": { "msg_type": "telemetry" },
    "valuePath": "cpu"
  }]
}
```

When the server broadcasts `{"msg_type": "telemetry", "cpu": 73}` (a `broadcast_request`, which the relay delivers to every channel member as a `broadcast` frame), the gauge updates to 73 automatically. The `filter` keeps frames with other `msg_type`s from touching it.

---

## Chat

CAR-TER includes a built-in **chat** control powered by MeshSocket. Messages flow through the mesh in real time and are persisted locally with SwiftData.

![](control-preview://chat-demo)

Chat uses the same channel and identity system as all other controls — your display name comes from the connection config, and messages are routed through the mesh to all channel members.

---

## Layout Structure

A layout JSON file has this shape:

```json
{
  "name": "My Layout",
  "headerTitle": "Dashboard",
  "accentColor": "#667eea",
  "tabs": [
    {
      "title": "Controls",
      "icon": "slider.horizontal.3",
      "grid": { "columns": 4, "rows": 6 },
      "children": [ ... ]
    }
  ],
  "connection": {
    "url": "ws://192.168.1.100:4444",
    "identity": {
      "name": "My Phone",
      "channel": "home",
      "role": "controller"
    }
  }
}
```

Each tab lays its children out on a **2-D grid** — a control's `position` and `span`
place it in a `row × col` rectangle, so a tall control can sit beside two stacked
shorter ones. Set a grid's `mode` to `"flow"` for the simpler row-banded layout
(full-page content, plain forms). See [[grid-dimensions]].

Tap any node in the graph to explore the full documentation for each control type, system feature, and data model.

---

## Get Started

1. **Explore the docs** — tap nodes in the graph to learn about each control
2. **Write a layout** — create a JSON file following the [[layout-config]] schema
3. **Bind your data** — point controls at an MQTT broker or HTTP API you already
   run ([[sources]], zero server code), or run a server: drive your layout from
   Python with `pip install carterkit`, or speak the MeshSocket protocol directly
   from any language
4. **Connect** — load your layout and watch it come alive

Full developer docs — building servers, the wire protocol, and the `carterkit`
library — live at **carterbeaudoin.net/CAR-TER**.

## Control doc schema: depth keys

Each field in a control doc's frontmatter may carry these authored keys:

- `summary` — plain-language subtitle shown in Simple mode.
- `does` — one sentence: what visibly changes on the phone when the field is set
  (e.g. "Rounds the card behind the text; 0 is square"). Hold and scrub rows show it
  as their help text. (`effect:` is taken: it is the look/behavior category.)
- `demo` — the situation a control page stages when someone taps this option, so its effect shows on the
  hero (aif-8whty.44): `push` (push the next sample value in: animations, transitions), `press` (simulate the
  interaction), `empty`, `stale` or `loading` (set that state), `none` (the look shows as it is). Write it only
  where it can't be derived from the field's `effect:`, `category:` and name (`OptionDemo.situation`).
- `valueHelp` — enum fields only; one-line JSON mapping each value to one line of
  help, e.g. `valueHelp: {"half": "a 180-degree arc", "full": "a closed ring"}`.
  The editor shows it under the options. Write one clause per value, in plain words, with no
  "and the default" (the default is marked by the editor).
- `valueTitles` — enum fields; one-line JSON mapping a value to its display name, where the key spelled
  out reads wrong (`{"ean13": "EAN-13"}`); a value without one is the key spelled out as words.
- `valueSymbols` — enum fields; one-line JSON mapping a value to a real SF Symbol name
  (`{"half": "circle.lefthalf.filled"}`), drawn over the title on a choice chip and on the hold dial.
  The doc lint (`ControlDocHintTests`) checks every name is a real symbol and every key is a value.

A doc may declare `depth: complete` at the top level of its frontmatter. The depth
lint (`ControlDocDepthTests`) then requires `summary` and `does` on every field, a
`valueHelp` line for every value of every enum field, at least three `### ` examples
under `## Examples`, and no `summary`/`does` that just repeats the field title.
