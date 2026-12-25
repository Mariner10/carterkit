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
  - { type: location.live, since: "2.0.4" }
  - { type: audio.playback, since: "2.0.1" }
  - { type: sensors.motion, since: "2.0.1" }
  - { type: sensors.barometer, since: "2.0.1" }
  - { type: sensors.heading, since: "2.0.1" }
  - { type: sensors.device, since: "2.0.1" }
  - { type: sensors.activity, since: "2.0.4" }
  - { type: sensors.steps, since: "2.0.4" }
  - { type: sensors.network, since: "2.0.4" }
  - { type: sensors.headphones, since: "2.0.4" }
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

### Live location to a hub

Send the readings Smart tracking keeps to a hub, and keep a copy on the phone. It runs while
the Location device service is set to Smart tracking, and shows no location pill:

```json
"background": [
  { "type": "location.live", "send": { "hub": "tracker", "event": "live_location" }, "store": "trail" }
]
```

### Activity and steps with live location

A day's movement: where the phone went, what it was doing and how many steps. `location.live`
is the keeper, so the two sensors keep reporting while the app is behind:

```json
"background": [
  { "type": "location.live", "send": { "hub": "tracker", "event": "live_location" } },
  { "type": "sensors.activity", "send": { "hub": "tracker", "event": "activity" } },
  { "type": "sensors.steps", "send": { "hub": "tracker", "event": "steps" } }
]
```

### Network and headphones while the layout is open

What the phone is connected to and how the head moves, once a minute for the network and
once a second for the headphones. Both stop while the app is in the background:

```json
"background": [
  { "type": "sensors.network", "interval": 60, "send": { "hub": "tracker", "event": "network" } },
  { "type": "sensors.headphones", "interval": 1, "store": "head_motion" }
]
```

## What a reading carries

A reading sent to a hub arrives as one message of the type named in `event`. Its payload is
the reading's own fields plus these the app adds:

| Field | Meaning |
|---|---|
| `sensor` | Which sensor this is, by its name on the [[sensors]] page. Every `location.*` type is `location`, `location.places` too: an arrival is a location reading, not a `presence` one. Since 2.0.4 |
| `value` | The sensor's headline reading, when this reading has it: a visit, an arrival or a fix with no speed has none. For `sensors.steps` it is the steps of this reading's own stretch (`from_ms` to `to_ms`), where a control shows the day so far. Since 2.0.4 |
| `device` | This phone's id. Since 2.0.4 |
| `device_id` | This phone's id again, under the name a [[publishers]] frame has it too (there `device` is the layout's name). Match one phone's readings by this. Since 2.0.4 |
| `ts_ms` | The same time as `observed_at_ms`, under the name a [[publishers]] frame uses. Since 2.0.4 |
| `event_id` | The id of this reading |
| `service_id` | The id of the registration it came from |
| `schema_version` | `1` |
| `observed_at_ms` | When the phone took the reading (Unix time, milliseconds) |
| `queued_at_ms` | When the phone queued it for sending |

A reading written with `store` is one entry with the reading's fields and `observed_at_ms`.

The reading's own fields, by type. A field marked "when known" is left out when the phone has
no value for it:

| Type | Fields |
|---|---|
| `location.visits` | `event` (`visit`), `latitude`, `longitude`, `horizontal_accuracy_m`; when known `arrival_ms`, `departure_ms` |
| `location.places` | `event` (`enter` or `exit`), `place` (its name, when given), `latitude`, `longitude`, `radius_m` |
| `location.travel`, `location.continuous`, `location.live` | The location fields below |
| `location.live` also | `motion_state` (`still`, `walking` or `driving`), `keep_reason` (`first`, `trip start`, `trip end`, `turn`, `interval`, `distance` or `idle`) |
| `sensors.motion`, `.barometer`, `.heading`, `.device` | That sensor's keys (see [[sensors]]) |
| every `location.*` type with a position, also | `accuracy`, `altitude`, `speedKmh`, `speedMph`: the names a control binds, beside the fields below. Since 2.0.4 |
| `sensors.activity` | `activities` (a list), `from_ms`, `to_ms`, and the newest activity's own fields at the top too (since 2.0.4). Each activity: `activity` (`walking`, `running`, `cycling`, `automotive`, `stationary` or `unknown`), `confidence` (`low`, `medium` or `high`), `started_at_ms`, and one true/false field per activity name |
| `sensors.steps` | `steps`, `from_ms`, `to_ms`; when known `distance_m`, `floors_up`, `floors_down` |
| `sensors.network` | `available`, `interface` (`wifi`, `cellular`, `ethernet` or `other`), `expensive`, `constrained`, `audio_outputs` (a list of `{ name, type }`) |
| `sensors.headphones` | `event` (`connection`, `activity` or `motion`) and `connected`. An `activity` reading adds `activity`, `confidence` and `started_at_ms`. A `motion` reading adds `pitch_deg`, `roll_deg`, `yaw_deg`, `quaternion` (`[x, y, z, w]`), `gravity_g`, `acceleration_g` and `rotation_rad_s` (each `[x, y, z]`) |

The location fields:

- Position: `latitude`, `longitude`, `coordinate_decimals`, `horizontal_accuracy_m`, `altitude_m`,
  `vertical_accuracy_m`, `timestamp_ms`. The person chooses in the Location device service
  whether coordinates are exact; `coordinate_decimals` says how many decimals this reading keeps
  (8 when exact, otherwise 4, about 11 metres).
- Movement: `speed` (metres per second, or null when iOS has none), `speed_accuracy`,
  `course_accuracy`; when known `course`, `heading_deg`, `activity` with `activity_confidence`.
- Phone: `batteryLevel` (0 to 100, or -1 when unknown), `batteryStatus` (`Charging` or
  `NotCharging`), `lowPowerMode`, `network`, `thermal_state`, `app_state` (`foreground` or
  `background`).
- The day so far, when known: `steps_today`, `distance_today_m`, `floors_up_today`,
  `floors_down_today`, `pressure_kpa`, `relative_altitude_m`.
- `timezone`, `audio_route` and `cellular_radio` are included only when the person turned on
  environment context for the Location device service.

A `location.live` reading on a hub:

```json
{
  "latitude": 0.0, "longitude": 0.0, "coordinate_decimals": 8,
  "horizontal_accuracy_m": 6.2, "speed": 13.4, "course": 271.0, "timestamp_ms": 1700000000000,
  "motion_state": "driving", "keep_reason": "interval",
  "batteryLevel": 82, "batteryStatus": "NotCharging", "app_state": "background",
  "sensor": "location", "value": 48.24, "speedKmh": 48.24, "speedMph": 29.98, "accuracy": 6.2,
  "device": "carter-…", "device_id": "carter-…", "ts_ms": 1700000000000,
  "event_id": "…", "service_id": "…", "schema_version": 1,
  "observed_at_ms": 1700000000000, "queued_at_ms": 1700000000250
}
```

## Notes

- `interval` is held to 1–3600 seconds; without one a sensor reads every 30 seconds.
- `keepAlive` applies to `audio.playback` and the `sensors.*` types; on any other type it is ignored.
- A place that two layouts both list counts once toward the 20. A registration that would pass
  20 is refused whole, with the reason shown on its row; the others keep running.
- `location.live` runs while the Location device service is set to Smart tracking (its Collection
  mode). It delivers only the readings Smart tracking keeps, each with `motion_state` (still, walking,
  driving) and `keep_reason`. Any number of layouts can register for it. Smart tracking needs iOS 18
  or later; until it is on, the entry waits and its row says "needs Smart tracking".
- `sensors.activity` delivers the activities iOS recorded (walking, running, cycling, driving,
  stationary) and `sensors.steps` the steps, distance and floors. Both arrive in batches about every
  5 minutes, each covering the time since the one before. `sensors.network` delivers the network
  type and the audio output. `sensors.headphones` delivers head motion, connection and activity from
  compatible AirPods. Network and headphones stop while the app is in the background.

- A type has a first CAR-TER version (`since` in `eventTypes`, in this page's front matter). A
  version that does not know a type leaves that entry alone: it is not asked about and not run,
  and it stays in the layout when the layout is saved. CAR-TER 2.0.1 to 2.0.3 are stricter: they
  cannot open a layout that names a type they do not know, so name a new type only for phones on
  a version that has it.

## Not shipped

- `hub.push` (silent push from the hub) and `refresh` (background app refresh): a layout that
  names them still loads, but the app does not ask about them and runs nothing for them.
- Keeping the microphone sensor off while `audio.playback` runs: not enforced.
- Low Power Mode slows passengers; a serious thermal state stops them.
- Readings wait on this iPhone until the hub can be reached.
- [[sensors]] is the one page for every sensor: its keys, what it asks for, and its name on a
  control, in [[publishers]] and here.
