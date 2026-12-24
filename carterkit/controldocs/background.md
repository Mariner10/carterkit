---
type: background
depth: complete
since: "2.0.1"
label: Background
icon: moon.stars.fill
category: system
fields:
  - name: type
    since: "2.0.1"
    type: string
    description: "Catalog type to register for, e.g. location.visits, sensors.motion, audio.playback (see the catalog below)"
    summary: What to run in the background
    does: Names the background event type the layout asks for; the user allows each one.
  - name: send
    since: "2.0.1"
    type: object
    description: "Where readings go: { hub: the hub's target_name, event: the msg_type }"
    summary: Where readings are sent
    does: Sends each reading to a hub with the given message type, the next time this layout is open in CAR-TER, or in a background refresh with Connect+.
  - name: store
    since: "2.0.1"
    type: string
    description: Local-store collection to write each reading into (alone or with send)
    summary: Where readings are kept
    does: Writes each reading into a collection on this phone.
  - name: interval
    since: "2.0.1"
    type: number
    min: 1
    max: 3600
    step: 1
    description: Seconds between readings, for sensor types (low power and heat can slow it)
    summary: Seconds between readings
    does: Sets how often a sensor reading is taken while it runs.
  - name: keepAlive
    since: "2.0.1"
    type: bool
    description: "Connect+: keep audio.playback or a sensor registration running after the layout is closed"
    summary: Keep going after close
    does: Keeps that channel running after the layout is closed (needs Connect+).
  - name: places
    since: "2.0.1"
    type: object[]
    description: "For location.places: [{ name, latitude, longitude, radius }]; 20 regions app-wide"
    summary: Places to watch
    does: Lists the places to watch for arrivals and departures, within the 20-place limit across the app.
eventTypes:
  - { type: location.visits, since: "2.0.1" }
  - { type: location.travel, since: "2.0.1" }
  - { type: location.places, since: "2.0.1" }
  - { type: location.continuous, since: "2.0.1" }
  - { type: location.live, since: next }
  - { type: audio.playback, since: "2.0.1" }
  - { type: sensors.motion, since: "2.0.1" }
  - { type: sensors.barometer, since: "2.0.1" }
  - { type: sensors.heading, since: "2.0.1" }
  - { type: sensors.device, since: "2.0.1" }
  - { type: sensors.activity, since: next }
  - { type: sensors.steps, since: next }
  - { type: sensors.network, since: next }
  - { type: sensors.headphones, since: next }
  - { type: hub.push, since: "2.0.1", deprecated: "2.0.1" }
  - { type: refresh, since: "2.0.1", deprecated: "2.0.1" }
---

A layout asks for background work in a top-level `background` block. It replaces
`sensorSetup`, which still works and is read as the same thing. Nothing runs until the
user allows it: the request appears in the top bar when the layout opens, and each
decision is remembered per layout and destination.

## Definition

```json
"background": [
  { "type": "location.visits", "send": { "hub": "tracker", "event": "visit" } },
  { "type": "audio.playback", "keepAlive": true }
]
```

`send` delivers to a hub (`hub` is the `target_name`, `event` the `msg_type`); `store`
writes to a local-store collection; either or both. Each source runs once, in the
lightest mode that satisfies every registration, and fans readings out to each layout.

Readings for a hub are sent the next time this layout is open in CAR-TER, over its own
connection, oldest first. With Connect+, a background refresh sends them too, through the
relay, one request per hub (iOS picks the moment, often hours apart). Until one of those
happens they wait on the phone: the last day of them, at most 500 per registration; older
ones are dropped, not sent. A layout in an end-to-end encrypted room sends only while it is
open. `store` writes at once, whether the app is open or not.

## The catalog

| Type | iOS mechanism | Kind | Survives close | Location pill | Needs |
|---|---|---|---|---|---|
| `location.visits` | visit monitoring | wake | yes (relaunch) | no | Always |
| `location.travel` | significant-change monitoring | wake | yes (relaunch) | no | Always |
| `location.places` | region monitoring, 20 regions app-wide | wake | yes (relaunch) | no | Always |
| `location.continuous` | live updates + background activity session | keeper | no | **yes** | While Using or Always |
| `location.live` | live updates held by a location service session | keeper | no | no | Always |
| `audio.playback` | audio background mode | keeper | no | no | none |
| `sensors.motion`, `.barometer`, `.heading`, `.device` | CoreMotion, altimeter, heading, device | passenger | no | no (heading needs location) | per sensor |
| `sensors.activity`, `.steps`, `.network`, `.headphones` | motion history, pedometer, network path, headphone motion | passenger | no | no | Motion (network: none) |

- **wake:** iOS wakes or relaunches the app for seconds; it collects, delivers, sleeps.
- **keeper:** keeps the app running while active.
- **passenger:** runs only while a keeper is active, or in the foreground.

## Examples

### Tracker with motion

A tracker that logs visits and trips, and keeps the phone's motion while music plays:

```json
"background": [
  { "type": "location.visits", "send": { "hub": "tracker", "event": "visit" } },
  { "type": "location.travel", "send": { "hub": "tracker", "event": "location" }, "store": "trips" },
  { "type": "sensors.motion", "interval": 30, "send": { "hub": "tracker", "event": "motion" } }
]
```

### Music after close

Music that keeps playing after the layout is closed (Connect+):

```json
"background": [{ "type": "audio.playback", "keepAlive": true }]
```

### Visits stored on the phone

Keep visits in a local-store collection only, with nothing sent to a hub:

```json
"background": [{ "type": "location.visits", "store": "visits" }]
```

## Notes

- `interval` is held to 1–3600 seconds; without one a sensor reads every 30 seconds.
- `keepAlive` applies to `audio.playback` and the `sensors.*` types; on any other type it is ignored.
- A place that two layouts both list counts once toward the 20. A registration that would pass
  20 is refused whole, with the reason shown on its row; the others keep running.
- `location.live` runs while the Location device service is set to Smart tracking (its Collection
  mode). It delivers only the readings Smart tracking keeps, each with `motion_state` (still, walking,
  driving) and `keep_reason`. Any number of layouts can register for it.
- `sensors.activity` delivers the activities iOS recorded (walking, running, cycling, driving,
  stationary) and `sensors.steps` the steps, distance and floors. Both arrive in batches about every
  5 minutes, each covering the time since the one before. `sensors.network` delivers the network
  type and the audio output. `sensors.headphones` delivers head motion, connection and activity from
  compatible AirPods. Network and headphones stop while the app is in the background.

## Not shipped

- `hub.push` (silent push from the hub) and `refresh` (background app refresh): a layout that
  names them still loads, but the app does not ask about them and runs nothing for them.
- Keeping the microphone sensor off while `audio.playback` runs: not enforced.
- Low Power Mode slows passengers; a serious thermal state stops them.
- Readings wait on this iPhone until the hub can be reached.
- See [[sensors]] and [[publishers]] for on-screen and streaming sensor use.
