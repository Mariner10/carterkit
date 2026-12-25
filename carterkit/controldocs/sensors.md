---
type: sensors
depth: complete
label: Sensors
icon: gyroscope
category: system
fields:
  - name: method
    tab: advanced
    type: string
    description: Set to "sensor" on a sync entry to bind local hardware
    summary: Where the value comes from
    does: Set to sensor on a sync entry so the control reads this phone's own hardware instead of a server.
  - name: sensor
    type: string
    description: Sensor and reading, e.g. "heading", "motion.roll", "device.battery", "steps"
    summary: Which reading to use
    does: Names the sensor and optional reading, e.g. heading, motion.roll or steps, that feeds the control live.
keys:
  - { sensor: heading, name: Heading, valueType: measurement, unit: degrees }
  - { sensor: heading.magnetic, name: Magnetic heading, valueType: measurement, unit: degrees }
  - { sensor: heading.trueHeading, name: True heading, valueType: measurement, unit: degrees }
  - { sensor: heading.accuracy, name: Heading accuracy, valueType: measurement, unit: degrees }
  - { sensor: heading.cardinal, name: Compass direction, valueType: string }
  - { sensor: motion, name: Tilt, valueType: measurement, unit: degrees }
  - { sensor: motion.pitch, name: Pitch, valueType: measurement, unit: degrees }
  - { sensor: motion.roll, name: Roll, valueType: measurement, unit: degrees }
  - { sensor: motion.yaw, name: Yaw, valueType: measurement, unit: degrees }
  - { sensor: motion.accel, name: Acceleration, valueType: measurement, unit: gravity }
  - { sensor: motion.rotation, name: Rotation rate, valueType: measurement, unit: "°/s" }
  - { sensor: motion.attitude, name: Attitude, valueType: json }
  - { sensor: barometer, name: Air pressure, valueType: measurement, unit: kilopascals }
  - { sensor: barometer.pressure, name: Air pressure (explicit), valueType: measurement, unit: kilopascals }
  - { sensor: barometer.altitude, name: Relative altitude, valueType: measurement, unit: meters }
  - { sensor: device, name: Battery, valueType: measurement, unit: percent }
  - { sensor: device.battery, name: Battery level, valueType: measurement, unit: percent }
  - { sensor: device.state, name: Charging state, valueType: string }
  - { sensor: device.thermal, name: Thermal state, valueType: string }
  - { sensor: device.lowPower, name: Low Power Mode, valueType: bool }
  - { sensor: device.brightness, name: Screen brightness, valueType: measurement, unit: percent }
  - { sensor: audio, name: Sound level, valueType: number }
  - { sensor: audio.level, name: Sound level (explicit), valueType: number }
  - { sensor: audio.dbfs, name: Loudness, valueType: measurement, unit: dBFS }
  - { sensor: audio.peak, name: Peak level, valueType: number }
  - { sensor: location, name: Speed, valueType: measurement, unit: kilometersPerHour }
  - { sensor: location.speedKmh, name: Speed (km/h), valueType: measurement, unit: kilometersPerHour }
  - { sensor: location.speedMph, name: Speed (mph), valueType: measurement, unit: milesPerHour }
  - { sensor: location.speed, name: Speed (m/s), valueType: measurement, unit: metersPerSecond }
  - { sensor: location.latitude, name: Latitude, valueType: measurement, unit: degrees }
  - { sensor: location.longitude, name: Longitude, valueType: measurement, unit: degrees }
  - { sensor: location.course, name: Course, valueType: measurement, unit: degrees }
  - { sensor: location.altitude, name: Altitude, valueType: measurement, unit: meters }
  - { sensor: location.accuracy, name: Location accuracy, valueType: measurement, unit: meters }
  - { sensor: location.timestamp_ms, name: Location time, valueType: date }
  - { sensor: activity, name: Activity, valueType: string }
  - { sensor: activity.activity, name: Activity (explicit), valueType: string }
  - { sensor: activity.confidence, name: Activity confidence, valueType: string }
  - { sensor: activity.stationary, name: Still, valueType: bool }
  - { sensor: activity.walking, name: Walking, valueType: bool }
  - { sensor: activity.running, name: Running, valueType: bool }
  - { sensor: activity.cycling, name: Cycling, valueType: bool }
  - { sensor: activity.automotive, name: Driving, valueType: bool }
  - { sensor: activity.started_at_ms, name: Activity since, valueType: date }
  - { sensor: steps, name: Steps today, valueType: number }
  - { sensor: steps.steps, name: Steps today (explicit), valueType: number }
  - { sensor: steps.distance_m, name: Distance today, valueType: measurement, unit: meters }
  - { sensor: steps.floors_up, name: Floors climbed today, valueType: number }
  - { sensor: steps.floors_down, name: Floors descended today, valueType: number }
  - { sensor: steps.from_ms, name: Counted from, valueType: date }
  - { sensor: steps.to_ms, name: Counted to, valueType: date }
  - { sensor: network, name: Online, valueType: bool }
  - { sensor: network.available, name: Online (explicit), valueType: bool }
  - { sensor: network.interface, name: Connection type, valueType: string }
  - { sensor: network.expensive, name: Metered connection, valueType: bool }
  - { sensor: network.constrained, name: Low Data Mode, valueType: bool }
  - { sensor: network.audio_output, name: Audio output, valueType: string }
  - { sensor: network.audio_outputs, name: Audio outputs, valueType: json }
  - { sensor: headphones, name: Headphones connected, valueType: bool }
  - { sensor: headphones.connected, name: Headphones connected (explicit), valueType: bool }
  - { sensor: headphones.pitch_deg, name: Head pitch, valueType: measurement, unit: degrees }
  - { sensor: headphones.roll_deg, name: Head roll, valueType: measurement, unit: degrees }
  - { sensor: headphones.yaw_deg, name: Head yaw, valueType: measurement, unit: degrees }
  - { sensor: headphones.quaternion, name: Head attitude, valueType: json }
  - { sensor: headphones.activity, name: Headphone activity, valueType: string }
  - { sensor: bluetooth, name: Accessory connected, valueType: bool }
  - { sensor: bluetooth.connected, name: Accessory connected (explicit), valueType: bool }
  - { sensor: bluetooth.heart_rate_bpm, name: Heart rate (bpm), valueType: number }
  - { sensor: bluetooth.battery_percent, name: Accessory battery, valueType: measurement, unit: percent }
  - { sensor: bluetooth.temperature_c, name: Accessory temperature, valueType: measurement, unit: celsius }
  - { sensor: bluetooth.humidity_percent, name: Accessory humidity, valueType: measurement, unit: percent }
  - { sensor: bluetooth.pressure_pa, name: Accessory pressure (Pa), valueType: number }
  - { sensor: presence, name: At the place, valueType: string }
  - { sensor: presence.state, name: At the place (explicit), valueType: string }
  - { sensor: presence.distance_m, name: Distance to the place, valueType: measurement, unit: meters }
  - { sensor: presence.accuracy_m, name: Presence accuracy, valueType: measurement, unit: meters }
---

Bind controls to this device's own sensors, with no server and no network: compass, motion,
barometer, device vitals, sound level, location, activity, steps, network, headphones, a
Bluetooth accessory and place presence. A `sync` entry with `method: "sensor"` feeds the control
live readings once the layout opens (a sensor that needs a permission you have not answered yet
waits until its page is on screen, then asks).

## Definition

```json
{
  "type": "gauge",
  "id": "compass",
  "min": 0, "max": 360,
  "sync": [{ "method": "sensor", "sensor": "heading" }]
}
```

The `sensor` string names a sensor, optionally dotted with one of its reading
keys: `"heading"` is shorthand for `"heading.value"`, and `"motion.roll"` picks
the roll angle. Any control that can listen — [[gauge]], [[label]],
[[sparkline]], [[progress-ring]], [[status-light]], [[graph]] — can bind.

## One sensor, one name, three uses

Every sensor is one entry in one table, and its name is the same wherever a layout uses it:

| To | Write | Where |
|---|---|---|
| show it on a control | `{ "method": "sensor", "sensor": "steps" }` | a control's `sync` (this page) |
| send it to your hub | `{ "sensor": "steps" }` | the layout's [[publishers]] |
| keep it going in the background | `{ "type": "sensors.steps" }` | the layout's [[background]] |

A reading that leaves the phone carries the same fields on every route, beside the sensor's own
keys from the table below:

| Field | What it is |
|---|---|
| `sensor` | The sensor's name. |
| `value` | The sensor's headline reading. Left out when this reading has none (a background location fix with no speed, an arrival at a place). |
| `device_id` | The phone's own id, the same on every route (since CAR-TER 2.0.4). Match one phone's readings by this. |
| `device` | In a publisher frame, the name this layout's hub knows the phone by. In a background or device-service reading, the phone's id. |
| `observed_at_ms` | When the reading was taken (Unix time, milliseconds). |
| `ts_ms` | In a publisher frame, when the frame was made: the same moment as `observed_at_ms` except for a location fix, which was taken a little earlier. In a background or device-service reading, the same as `observed_at_ms`. |

A background reading may carry more beside them (a location fix has its battery and motion
fields too; see [[background]]). A person sees and switches every sensor in one place:
Permissions, Sensors & Services.

## Examples

### Compass gauge
Demonstrates `method: "sensor"` with `sensor: "heading"`: a dial that follows the phone's compass.
```json
{ "type": "gauge", "id": "compass", "position": [0, 0], "min": 0, "max": 360, "label": "Heading", "sync": [{ "method": "sensor", "sensor": "heading" }] }
```

### Battery level
Demonstrates the dotted key `device.battery`: a gauge showing the phone's charge as 0 to 100.
```json
{ "type": "gauge", "id": "battery", "position": [0, 0], "min": 0, "max": 100, "label": "Battery", "sync": [{ "method": "sensor", "sensor": "device.battery" }] }
```

### Roll angle
Demonstrates `sensor: "motion.roll"`: a gauge that tilts with the phone's roll, in degrees.
```json
{ "type": "gauge", "id": "roll", "position": [0, 0], "min": -90, "max": 90, "label": "Roll", "sync": [{ "method": "sensor", "sensor": "motion.roll" }] }
```

### Steps today
Demonstrates `sensor: "steps"`: a label with today's step count, read again every few seconds.
```json
{ "type": "label", "id": "steps-today", "position": [0, 0], "label": "Steps today", "icon": "shoeprints.fill", "sync": [{ "method": "sensor", "sensor": "steps" }] }
```

### Online or not
Demonstrates `sensor: "network.interface"`: a light that names how the phone is connected and changes with it.
```json
{ "type": "statusLight", "id": "link", "position": [0, 0], "label": "Network", "statusColors": { "wifi": "#34C759", "cellular": "#FF9500", "other": "#8E8E93" }, "sync": [{ "method": "sensor", "sensor": "network.interface" }] }
```

## Sensors & keys

| Sensor | `value` means | Other keys | Asks for | In the background |
|---|---|---|---|---|
| `heading` | Magnetic heading, 0–360° | `magnetic`, `trueHeading`, `accuracy`, `cardinal` | nothing | `sensors.heading` |
| `motion` | Pitch, degrees | `pitch`, `roll`, `yaw`, `accel`, `rotation`, `attitude` | nothing | `sensors.motion` |
| `barometer` | Pressure, kPa | `pressure`, `altitude` | Motion & Fitness | `sensors.barometer` |
| `device` | Battery, 0–100 | `battery`, `state`, `thermal`, `lowPower`, `brightness` | nothing | `sensors.device` |
| `audio` | Loudness, 0–100 rel. dB | `level`, `dbfs`, `peak` | Microphone | no |
| `location` | Speed, km/h | `speedKmh`, `speedMph`, `speed`, `latitude`, `longitude`, `course`, `altitude`, `accuracy`, `timestamp_ms` | Location While Using | `location.live` |
| `activity` | What you are doing: `stationary`, `walking`, `running`, `cycling`, `automotive` | `activity`, `confidence`, `stationary`, `walking`, `running`, `cycling`, `automotive`, `started_at_ms` | Motion & Fitness | `sensors.activity` |
| `steps` | Steps from `from_ms` to `to_ms`: since midnight on a control | `steps`, `distance_m`, `floors_up`, `floors_down`, `from_ms`, `to_ms` | Motion & Fitness | `sensors.steps` |
| `network` | Online, true or false | `available`, `interface`, `expensive`, `constrained`, `audio_output`, `audio_outputs` | nothing | `sensors.network` |
| `headphones` | Headphones connected, true or false | `connected`, `pitch_deg`, `roll_deg`, `yaw_deg`, `quaternion`, `activity` | Motion & Fitness | `sensors.headphones` |
| `bluetooth` | Accessory connected, true or false | `connected`, `heart_rate_bpm`, `battery_percent`, `temperature_c`, `humidity_percent`, `pressure_pa` | Bluetooth | no |
| `presence` | `inside`, `outside` or `uncertain` for the place you chose | `state`, `distance_m`, `accuracy_m` | Location While Using | no |

- `activity`, `steps`, `network`, `headphones`, `bluetooth` and `presence` need CAR-TER 2.0.4. An
  older app does not know them: a control bound to one stays empty there.
- `heading`: `cardinal` is the wind name ("WNW").
- `motion`: `accel` in g, `rotation` in °/s, `attitude` a quaternion.
- `barometer`: `altitude` is relative, in m.
- `location`: `speed` in m/s. A fix with no speed reads 0 on a control and in a publisher frame; a
  background fix leaves the speed keys and `value` out.
- `activity`: `confidence` is `low`, `medium` or `high`.
- `steps`: `distance_m`, `floors_up` and `floors_down` where the device measures them.
- `network`: `interface` is `wifi`, `cellular`, `ethernet` or `other`; `audio_output` names where sound plays.
- `headphones`: head angles and `activity` from AirPods that report them.
- `bluetooth`: only what the chosen accessory reports.
- `presence`: `distance_m` to the place. It has no background type. To be woken when the phone
  arrives at or leaves a place, a layout names its own places with `location.places`
  ([[background]]); those arrive as `location` readings with `event` `enter` or `exit` and no
  `value`, not as `presence`.

`motion.attitude` is the phone's whole turn as a quaternion `[x, y, z, w]` (Z up,
the frame [[model3d]] uses), so `{ "method": "sensor", "sensor": "motion.attitude" }`
turns a 3D model with the phone. It is a JSON array, not a number: a [[model3d]]
reads it, a gauge or label does not.

`steps` is always the count between `from_ms` and `to_ms`. On a control and in [[publishers]]
that is the day so far (`from_ms` is midnight). In a [[background]] block each reading covers
the stretch since the one before it, so add them up for a total.

Every key's friendly name, value type and unit is the `keys` table in this
page's front matter (see [[values]]). It is the app's one sensor table written out: the app
checks the two against each other, so a sensor or a reading added in code without a row
here fails the tests.

## Permissions & battery

- `heading`, `motion`, `device` and `network` need no permission.
- `barometer`, `activity`, `steps` and `headphones` ask for Motion & Fitness; `audio` for the
  microphone; `location` and `presence` for location; `bluetooth` for Bluetooth. iOS prompts
  once, on first use.
- A refused permission shows on the bound control: "Location is off — Open Settings",
  "Microphone is off", or "Motion is off". The compass needs no
  permission, but if iOS stops it because Location is refused it shows "Location is off" too.
  A device without the hardware says so ("This device has no barometer."), and a barometer
  that stops answering says "The barometer isn't answering right now."
- `location` reads while the Location source is on in Sensors & Services. `presence` needs that
  and a place chosen under Place Presence; `bluetooth` needs an accessory chosen under
  Bluetooth Accessory. Until then the control says which is missing.
- Hardware runs while a bound layout is on screen. When the app goes to the
  background, a sensor keeps running only if the layout registered its background type (the
  last column above) in a [[background]] block and the user allowed it. `sensors.*` types run
  only while a keeper (such as `audio.playback`, `location.continuous` or `location.live`) is
  active. Otherwise every sensor stops when the app is backgrounded. `audio` and `bluetooth`
  never run there, and `presence` has no background type for a layout to register.
- `audio` measures loudness only. Samples never leave the audio tap. While the phone plays hub
  audio (see [[audio]]) the meter rests and says so, and starts again when the music stops:
  recording at the same time would lower the sound quality on AirPods and stop AirPlay.

## Sent by the person: device services

A person can also turn a sensor on in Sensors & Services and send it to a receiver of their
choosing, with no layout involved. Those readings are messages of
`msg_type: "carter_telemetry"`. They carry the fields above and the sensor's keys, and beside
them `event_id` (the reading's own id, the same each time it is sent), `service_id`,
`queued_at_ms` and `schema_version`.

The phone keeps each of them until a receiver says it has stored it:

```json
{ "msg_type": "telemetry_ack", "status": "committed", "event_ids": ["<event_id>", "<event_id>"] }
```

Broadcast that only for readings you have saved. A reading nobody acknowledges is sent again,
so a receiver remembers the `event_id`s it has taken and ignores a repeat. Publisher frames and
background readings need no answer.

Sent to a relay, these readings are not end-to-end encrypted. The phone opens its own connection
to that relay without a layout's room key, so the connection itself (TLS on a `wss://` relay)
and the relay's token are what protect them, and the relay that carries them can read them.

## Notes

- On-screen bindings stay on the device. To stream readings to your server or
  another CAR-TER device, add a [[publishers]] block — that path is consent-gated.
- The simulator has no compass/barometer and reports battery as unknown; test
  sensors on hardware.
- Multiple controls can bind the same sensor; it runs once.
- A name that is not in the table is not bound. The layout's connection log says which control
  and which name ("This phone has no sensor named gps"), and the same for a name in
  `publishers`.
