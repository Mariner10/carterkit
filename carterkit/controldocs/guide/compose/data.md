---
id: data
title: Data, the minimum wiring
answers: ["how do I make a control show a value", "what is defaultValue", "how do I read a number from the hub", "how do I send a command when someone taps", "how do I use MQTT or a web address", "how do I show the phone's compass or battery", "how do I keep a log on the phone", "how do I add two readings together", "why is my control blank"]
words: [value, hub, control, layout]
see: [states, groups, containers, layout-tree, checking, readouts, inputs]
---
# Data, the minimum wiring

A layout is only a picture until each control has a value. This page is the least you write so that every control
shows something at once, follows live data when it arrives, and sends something back when it is touched.

## In short

1. Give every control a `defaultValue` (or a `sampleValues` entry): it shows something before data arrives.
2. Lists, charts, logs and keyValue controls take an array or an object as `defaultValue`; a gauge takes a number.
3. `sync` listens (hub, MQTT, a web address, the phone's own sensor, the local store, a derived value).
4. `action` sends (to the hub, MQTT, a web address or the local store). A control may have both.
5. Several controls can share one hub message type, each with its own `valuePath`.

## How it works

### Something before data

Every control shows something before data arrives. `defaultValue` is the value the control shows until its first
`sync` delivers one, written in the shape that sync delivers (see [[control-def]] for the table).

| The control | `defaultValue` |
|---|---|
| gauge, progressRing, slider, stepper, label, toggle, picker | one number, bool or string |
| sparkline, statTile trend | an array of numbers: `[41, 40, 39]` |
| list | an array of row objects |
| cardList | with an `itemTemplate`, an array of row objects; without one, `{"nodes": [...], "edges": []}` |
| logConsole | an array of lines |
| chart, pieChart, heatmap, radar, boxPlot, gantt, sankey, treemap, chord, graph, map, canvas, sortboard, pinboard, model3d | the dataset as JSON (`{"categories": [...], "series": [...]}`) |
| keyValue | an object (`{"cpu": 41}`) or an array of `{key, value}` pairs |

Keep a seed under 4096 bytes. When a layout may open on an older app, write an array or object `defaultValue` as a
string holding the JSON (see [[control-def]] "Which form to write").

`sampleValues` is the layout-level twin: a map from control id to a placeholder. It shows only on a control with no
`defaultValue` and no value of its own, it is never sent or saved, and the first real value replaces it. Use it when
the control's doc says its sample lives there (a keyValue's object), or to keep a layout file tidy. See
[[layout-config]] "Sample values".

### Seeds that work

One real `defaultValue` per control, the shortest structured one in the 170 checked samples (a list or object when the
control takes one, so the shape is shown). Copy the shape, put in your own values.

<!-- generated:seeds -->
| Control | A `defaultValue` that works (the shortest one in the samples) | From |
|---|---|---|
| `colorPicker` | `"#FFB45C"` | bedtime |
| `compass` | `112` | night-sky |
| `datePicker` | `"2026-11-20"` | dairy-barn |
| `picker` | `"5"` | tennis-club |
| `segmentedControl` | `"7"` | bowling-league |
| `slider` | `0` | dj-booth |
| `stepper` | `1` | bakery-board |
| `toggle` | `true` | air-quality |
| `gauge` | `8` | drone-race |
| `list` | `[{"id": "e1", "icon": "car.fill", "who": "Dad", "from": "from the airport", "eta": "18:40"}, {"id": "e2", "icon": "bicycle", "who": "Lu", "from": "from swim practice", "eta": "19:05"}]` | family-chat |
| `logConsole` | `[{"text": "_DSC0146  f/8  1/160  ISO 100", "level": "info"}, {"text": "_DSC0147  f/8  1/160  ISO 100  starred", "level": "keep"}, {"text": "_DSC0148  fill flash did not fire", "level": "warn"}, {"text": "_DSC0149  f/8  1/160  ISO 100", "level": "info"}]` | light-studio |
| `progressRing` | `0` | barbershop |
| `statTile` | `[17.62, 17.15]` | drone-race |
| `statusLight` | `"on"` | farmers-market |
| `symbol` | `true` | air-quality |
| `boxPlot` | `{"categories": ["Work nights", "Weekends"], "samples": [[6.6, 6.9, 7.1, 6.4, 7.0, 6.8, 7.3, 6.5, 6.9, 7.2, 6.7, 7.0], [7.6, 8.1, 7.9, 8.4, 7.4, 8.0, 7.8]]}` | rest |
| `chart` | `{"categories": ["8", "9", "10", "11", "12"], "series": [{"name": "Sales", "type": "bar", "color": "#2E7D4F", "values": [74, 131, 208, 199, null]}]}` | farmers-market |
| `chord` | `{"labels": ["Lou", "Kit", "Ana", "Tom", "Bea"], "matrix": [[0, 2, 1, 0, 0], [2, 0, 0, 1, 0], [1, 0, 0, 1, 1], [0, 1, 1, 0, 0], [0, 0, 1, 0, 0]]}` | karaoke-night |
| `gantt` | `{"tasks": [{"name": "IC 8 to Visp", "start": 9.03, "end": 10.93, "progress": 0}, {"name": "Change, 12 min", "start": 10.93, "end": 11.13, "progress": 0}, {"name": "R to Zermatt", "start": 11.13, "end": 12.22, "progress": 0}]}` | boarding-pass |
| `heatmap` | `{"rows": ["Left", "Right"], "cols": ["Front", "Middle", "Back"], "values": [[41, 44, 47], [43, 62, 49]]}` | robot-pit |
| `pieChart` | `{"slices": [{"label": "Pinot", "value": 11.2, "color": "#7A3570"}, {"label": "Gris", "value": 4.4, "color": "#B98EA7"}]}` | vineyard |
| `radar` | `{"axes": ["Bass", "Dialogue", "Treble", "Surround", "Height"], "max": 10, "series": [{"name": "Film", "values": [7, 8, 5, 7, 6]}]}` | movie-night |
| `sparkline` | `[19, 19, 12, 8, 8, 8, 8, 9, 14, 18]` | ev-at-home |
| `treemap` | `{"items": [{"label": "Walls · Blush", "value": 60, "color": "#EBC9C1"}, {"label": "Woodwork · Cream", "value": 30, "color": "#F4EDE1"}, {"label": "Cushions · Plum", "value": 10, "color": "#6E3B5A"}]}` | room-planner |
| `image` | `"guildhall"` | walking-tour |
| `accordion` | `0` | choir-rehearsal |
| `carousel` | `0` | bedtime |
| `flipCard` | `0` | bike-shop |
<!-- /generated:seeds -->

### Listening: sync

`sync` is an array of bindings; the first example below is the one to copy. `method` picks the wire:

| `method` | Reads | Key fields |
|---|---|---|
| `meshsocket` | the hub's broadcasts | `event: "broadcast"`, `filter: {"msg_type": ...}`, `valuePath` |
| `mqtt` | an MQTT topic | `topic`, `valuePath` (leave it out for a bare `23.5` payload) |
| `http` | a web address, polled | `url` or `path`, `interval`, `valuePath` |
| `sensor` | the phone's own hardware | `sensor: "heading"`, `"device.battery"`, `"motion.roll"` |
| `local` | the on-device store | `collection`, then `aggregate`, `groupBy`, `where`, `orderBy`, `limit` |
| `derive` | a value the phone works out | `from: "<derive id>"` |

`valuePath` is a dotted path into the message (`cpu`, `rooms.bath`, `items.0.name`). Controls that listen to the same
`msg_type` each take their own `valuePath`, so one hub message can feed a whole tab. See [[sync]] for filters, ages
and the rest.

### Sending: action

`action` runs when the control is touched. On the hub it broadcasts a message whose `payload.msg_type` names the
command, and `{{value}}` stands for what the control holds (a toggle's on or off, a slider's number). A button sends
its payload as written. The same block can publish to MQTT, call a web address or write the local store. See
[[actions]] for confirm dialogs, `request` mode and the local store's ops.

```json
{
  "type": "button",
  "id": "dt-fan-max",
  "position": [0, 0],
  "span": [2, 2],
  "label": "Fan to max",
  "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": { "msg_type": "set_fan", "speed": 100 }
  }
}
```

Use keys that read as plain data (`speed`, `piece`, `workout`). Names like `token`, `session` or `secret` look like
credentials and are refused.

### MQTT and web addresses

Declare the broker or API once at the top of the layout under `sources`; when there is one source of a kind, a
binding need not name it. Passwords and keys go in as `{{secret:name}}` placeholders and are filled in from the
phone's Keychain, never written into the file. See [[sources]].

### On the phone: sensors, the store and derive

- **Sensors.** `{"method": "sensor", "sensor": "heading"}` feeds a compass or gauge from the phone itself, with no
  hub. The catalogue is in [[sensors]]; the first use asks for permission and the control says so until it is given.
- **Local store.** A `local` source holds typed collections of rows on the phone (a reading log, a habit tracker).
  Controls read them with `sync` `method: "local"` and write with `action` `method: "local"`. It survives
  relaunches. See [[local-store]].
- **Derive.** The layout's top-level `derive` works out values from other controls: `mul`, `add`, `avg`, `clamp`,
  `band` and so on. A control shows one with `{"method": "derive", "from": "<id>"}`. Derived values are never sent.
  See [[derive]].

### Units

A `unit` on a gauge, label, progressRing or statTile names the unit the value arrives in (`celsius`,
`kilometersPerHour`); the readout converts for the phone's region and the stored value never changes. See [[values]].

## Works with

- [[states]]: what a control shows while there is no value, and when the value is old.
- [[groups]]: a dynamic group's children arrive as a hub message and need a placeholder in the file.
- [[checking]]: the check that opens every example the way the app does.

## Examples

### A reading that follows the hub

A gauge that shows 62 at once and then follows the hub's `soil` number.

```json
{
  "type": "gauge",
  "id": "dt-soil",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Soil moisture",
  "unit": "%",
  "min": 0,
  "max": 100,
  "defaultValue": 62,
  "sync": [
    {
      "method": "meshsocket",
      "type": "listen",
      "event": "broadcast",
      "filter": { "msg_type": "greenhouse" },
      "valuePath": "soil"
    }
  ]
}
```

Looks like: a large dial reading 62 % before the hub has said anything, then moving with each message.

### A control that sends and listens

A fan speed slider that tells the hub when it moves and follows the hub when someone else changes it.

```json
{
  "type": "slider",
  "id": "dt-fan",
  "position": [4, 0],
  "span": [2, 4],
  "label": "Fan speed",
  "min": 0,
  "max": 100,
  "defaultValue": 40,
  "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": { "msg_type": "set_fan", "speed": "{{value}}" }
  },
  "sync": [
    {
      "method": "meshsocket",
      "type": "listen",
      "event": "broadcast",
      "filter": { "msg_type": "fan" },
      "valuePath": "speed"
    }
  ]
}
```

Looks like: a labelled slider at 40, two rows tall because of its label.

### Power from MQTT and a derived number

Volts and amps come from a broker; the phone multiplies them. A sensor-free layout with no hub at all.

```json
{
  "name": "Power Meter",
  "headerTitle": "POWER · LIVE",
  "version": 1,
  "accentColor": "#5CFFC1",
  "appearance": { "colorScheme": "dark" },
  "theme": {
    "accentColor": "#5CFFC1",
    "cornerRadius": 16,
    "borderWidth": 1,
    "controlPadding": 10,
    "cardPadding": 12,
    "dark": {
      "pageBackground": "#0B1620",
      "surfacePrimary": "#FFFFFF14",
      "borderColor": "#FFFFFF1F",
      "foregroundColor": "#E6FFF5",
      "secondaryColor": "#E6FFF599",
      "tertiaryColor": "#E6FFF54D"
    }
  },
  "sources": {
    "broker": { "type": "mqtt", "url": "mqtt://192.168.1.10:1883" }
  },
  "derive": {
    "watts": { "mul": [ { "control": "pm-volts" }, { "control": "pm-amps" } ] }
  },
  "liveness": { "staleAfter": 60 },
  "tabs": [
    {
      "title": "Now",
      "icon": "bolt.fill",
      "grid": { "columns": 4, "rows": 10 },
      "children": [
        {
          "type": "gauge",
          "id": "pm-volts",
          "position": [0, 0],
          "span": [4, 2],
          "label": "Volts",
          "min": 200,
          "max": 260,
          "defaultValue": 230,
          "sync": [ { "method": "mqtt", "topic": "power/volts" } ]
        },
        {
          "type": "gauge",
          "id": "pm-amps",
          "position": [0, 2],
          "span": [4, 2],
          "label": "Amps",
          "min": 0,
          "max": 30,
          "defaultValue": 6,
          "sync": [ { "method": "mqtt", "topic": "power/amps" } ]
        },
        {
          "type": "gauge",
          "id": "pm-watts",
          "position": [4, 0],
          "span": [4, 4],
          "label": "Power",
          "min": 0,
          "max": 7500,
          "defaultValue": 1380,
          "sync": [ { "method": "derive", "from": "watts" } ]
        }
      ]
    }
  ]
}
```

Looks like: two small dials side by side over one large dial; the large one shows 1380 W, then volts times amps as
the broker sends them.

## Mistakes models make

- **A control with no `defaultValue`.** It opens blank or on a skeleton. Give every control a value, and a list or
  chart its rows or dataset.
- **A scalar where the control wants a dataset.** A chart with `"defaultValue": 5` draws nothing. Use the shape in
  the table above.
- **Inventing a path.** `valuePath` must match the message the hub really sends; copy it from the hub's docs or the
  layout it came from, and keep the sample numbers plausible.
- **`msg_type` on the wrong level.** The hub's broadcast frame is `event: "broadcast"`; the message type goes in
  `filter`, and in an action it goes in `payload.msg_type`.
- **Secrets in the file.** A broker password or API key is a `{{secret:name}}` placeholder, never the literal text.
- **Sending a derived value.** A `derive` result lives on the phone; send the inputs, not the result.
- **Rows on a card list with no row template.** A `cardList` reads an array of rows only through its
  `itemTemplate`; without one it reads nodes. Wrong:

```json wrong
{"type": "cardList", "id": "chores", "position": [0, 0], "span": [4, 4], "label": "Chores",
 "defaultValue": [{"id": "bins", "title": "Take out bins"}, {"id": "porch", "title": "Sweep porch"}]}
```

  Right, with no template:

```json
{"type": "cardList", "id": "chores", "position": [0, 0], "span": [4, 4], "label": "Chores",
 "defaultValue": {"nodes": [{"id": "bins", "label": "Take out bins", "group": "This week"},
                            {"id": "porch", "label": "Sweep porch", "group": "This week"}], "edges": []}}
```

## Field depth

- [[control-def]]: `defaultValue` for every control type, `sync` and `action` on a control.
- [[sync]]: every binding key, filters, `valuePath`, staleness and what the app remembers across launches.
- [[actions]]: transports, confirm dialogs, local-store ops.
- [[sources]]: MQTT brokers, HTTP APIs and secrets.
- [[local-store]]: collections, views, queries and tokens.
- [[derive]]: ops, arguments and nil rules.
- [[sensors]]: the keys and their units.
- [[values]]: value types and units.
- [[layout-config]]: `sampleValues`, `derive`, `sources`, `liveness`.

## Through the connector

A spec part gets its values from its `source`: a hub device, a store, a web source or a phone reading (use only ids that `find_sources` returns). The `data` snippet wires live data in one step. To point a control at other data later, `{op:'set', id:'<id>', field:'sync', value:[...]}` with the existing array copied and only what changes changed. `get_catalog('<control type>')` lists the fields a control takes, which are the ones `options` and `{op:'set', id:'<id>', field, value}` accept.
