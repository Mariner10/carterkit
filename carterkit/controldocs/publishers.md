---
type: publishers
depth: complete
label: Publishers
icon: dot.radiowaves.left.and.right
category: system
fields:
  - name: sensor
    type: string
    description: Sensor to stream, by its name in the sensors page (heading, motion, barometer, device, audio, location, activity, steps, network, headphones, bluetooth, presence)
    summary: "Which reading to share"
    does: "Names the sensor this entry streams to the hub: any sensor on the sensors page, by the same name."
  - name: interval
    min: 0.1
    max: 3600
    step: 0.1
    type: number
    description: Seconds between frames (defaults per sensor; clamped to a safe floor)
    summary: "How often to send"
    does: "Seconds between readings; each sensor has its own default and a minimum so a typo cannot flood the relay."
---

Turn this device into a telemetry source: a layout-level `publishers` array
streams [[sensors]] readings over the layout's connection, so a hub device — or
your server — can watch this phone's compass, speed, or sound level live. Every sensor
on the [[sensors]] page can be sent, by the same name and with the same keys a control binds.

## Definition

```json
"publishers": [
  { "sensor": "heading", "interval": 0.25 },
  { "sensor": "device" }
]
```

## The wire frame

Each reading is broadcast with the pipeline's keys flattened alongside the
routing fields:

```json
{ "msg_type": "sensor", "sensor": "heading", "device": "example-phone",
  "device_id": "carter-00000000-0000-0000-0000-000000000000",
  "ts_ms": 1782000000000, "observed_at_ms": 1782000000000,
  "value": 274.5, "cardinal": "W", "accuracy": 12.0 }
```

`sensor`, `value`, `device_id` and `observed_at_ms` are on every reading this phone sends,
whichever way it leaves: a publisher frame, a [[background]] registration or a device service
(both since CAR-TER 2.0.4; the table of fields is on [[sensors]]). `device_id` is the phone's
own id. `observed_at_ms` is when the reading was taken, in Unix milliseconds. `ts_ms` is when
this frame was made: the same moment, except for a location fix, which was taken a little
earlier (its `timestamp_ms` says when, and so does `observed_at_ms`).

A hub layout subscribes with ordinary [[sync]] — no server code required:

```json
"sync": [{
  "method": "meshsocket", "type": "listen", "event": "broadcast",
  "filter": { "msg_type": "sensor", "sensor": "heading", "device": "example-phone" },
  "valuePath": "value"
}]
```

`device` is the publishing layout's identity name (suffixed per device in a
`room`), so several phones can stream side by side and the hub tells them apart
by filter. It is a name for this layout's hub only: a [[background]] reading from the same
phone has the phone's id there. `device_id` is that id on both.

## Batched publishing

```json
"batchPublishers": true,
"publishers": [
  { "sensor": "motion",   "interval": 0.1 },
  { "sensor": "location", "interval": 3 }
]
```

One frame per reading keeps the radio awake at the sum of every cadence. With the
top-level `batchPublishers: true`, the phone instead sends **one `sensor_batch`
frame per tick of the fastest declared interval**, carrying every sensor whose own
interval is due on that tick: 29 ticks of motion alone, then one of motion +
location when location's 3 s comes round. Each kind's cadence is exactly what it
declared; only the number of frames changes.

```json
{ "msg_type": "sensor_batch", "device": "example-phone", "ts_ms": 1782000003000,
  "count": 2,
  "readings": [
    { "msg_type": "sensor", "sensor": "motion",   "device": "example-phone", "ts_ms": 1782000002990, "value": 12.4, "pitch": 12.4, "roll": -3.1, "yaw": 88.0, "accel": 0.02, "rotation": 1.1 },
    { "msg_type": "sensor", "sensor": "location", "device": "example-phone", "ts_ms": 1782000002400, "value": 41.2, "latitude": 12.34, "longitude": 56.78, "speed": 11.4 }
  ]
}
```

Every element of `readings` is a complete single-reading frame, so a receiver
unbatches by handing each one to whatever already handles `msg_type: "sensor"`.
CAR-TER itself does this (a hub layout's `filter: {"msg_type": "sensor", …}`
bindings work unchanged) and so does `carterkit`'s client; a hand-written server
must loop over `readings`. A tick with nothing new sends no frame at all.

Batched mode also idles on its own: a reading that hasn't moved past its kind's
noise floor (1° heading, 0.5° motion, 2 levels audio, 0.02 kPa, 1 % battery,
0.5 km/h) rides an ×8 heartbeat (120 s at most) instead of its full cadence, so a
phone at rest in a mount sends a fraction of the traffic and cools down. A sensor
tuned to `adaptive` keeps its own idle rule instead.

## Examples

### Compass only
Streams the phone's compass heading about four times a second.
```json
{ "publishers": [
  { "sensor": "heading", "interval": 0.25 }
] }
```

### Device status at its default pace
Shares the device pipeline using its default cadence.
```json
{ "publishers": [
  { "sensor": "device" }
] }
```

### Motion and location, batched
Sends motion every 0.1 s and location every 3 s, grouped into one frame per tick.
```json
{
  "batchPublishers": true,
  "publishers": [
    { "sensor": "motion",   "interval": 0.1 },
    { "sensor": "location", "interval": 3 }
  ]
}
```

## Consent — always

Layouts are untrusted JSON, so a `publishers` block never starts silently. The
first time a layout wants to broadcast, CAR-TER asks from the top bar, naming
each sensor and the destination, with a switch per sensor; nothing is sent
before you answer. Every decision, allow or don't allow, is remembered per
layout and can be changed on the layout's page (Send readings from this phone)
or reset in Settings → Permissions → While-Viewing Sensor Grants. While streaming, a radiating
pill in the header opens the live activity view — see what's flowing, pause a
stream, stop everything. Layouts pushed by a live-edit session (an AI editor)
get session-only consent: they ask again next session.

## Keeping the screen on

Streaming stops when iOS locks the screen. The user can hold the screen awake
while publishers run (Permissions → Data Pipe), and a layout that *is* the
display can ask for it itself with the top-level `keepAwake: true` field — see
[[layout-config]].

## Notes

- Streams run while the layout is open and connected. Backgrounding pauses them,
  unless the layout registers the sensor in a [[background]] block with a `send`
  destination: the user allows each registration, and it then runs in the
  background under the rules there (passengers only while a keeper is active).
- Frames ride the layout's E2EE cipher when a key is set, like all traffic.
- The identity should keep `can_broadcast: true` (role defaults usually do).
- `interval` is clamped to a per-sensor floor so a typo can't flood the relay:
  0.1 s for heading, motion and audio, 0.2 s for headphones, 0.5 s for location, 1 s for
  barometer, device and bluetooth, 5 s for activity, network and presence, 10 s for steps.
  Left out, it is 0.25 s for heading and motion, 0.5 s for audio, 1 s for headphones, 2 s for
  location, 5 s for barometer and bluetooth, 10 s for device, 30 s for activity, network and
  presence, 60 s for steps.
- `activity`, `steps`, `network`, `headphones`, `bluetooth` and `presence` are sent from CAR-TER 2.0.4.
  An older CAR-TER skips a publisher it does not know and sends the rest.
- `activity`, `network` and `presence` are states: each is sent when it changes and again every
  `interval`, so a hub that connects later learns the state without waiting for a change. A change
  that comes sooner than `interval` after the last send goes out when the interval is up.
- `bluetooth` sends what the accessory chosen in Sensors & Services reports, and `presence` the
  state for the place chosen there. Until one is chosen the publisher sends nothing.
- See [[privacy]] — readings go to your server, never to the developer.
