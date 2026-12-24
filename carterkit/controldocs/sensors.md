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
    description: Pipeline and key, e.g. "heading", "motion.roll", "device.battery"
    summary: Which reading to use
    does: Names the hardware pipeline and optional key, e.g. heading or motion.roll, that feeds the control live.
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
---

Bind controls to this device's own hardware — compass, motion, barometer, vitals,
sound level, location — with no server and no network. A `sync` entry with
`method: "sensor"` feeds the control live readings once the layout opens (a sensor that needs a
permission you have not answered yet waits until its page is on screen, then asks).

## Definition

```json
{
  "type": "gauge",
  "id": "compass",
  "min": 0, "max": 360,
  "sync": [{ "method": "sensor", "sensor": "heading" }]
}
```

The `sensor` string names a pipeline, optionally dotted with one of its reading
keys: `"heading"` is shorthand for `"heading.value"`, and `"motion.roll"` picks
the roll angle. Any control that can listen — [[gauge]], [[label]],
[[sparkline]], [[progress-ring]], [[status-light]], [[graph]] — can bind.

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

## Pipelines & keys

| Pipeline | `value` means | Other keys |
|---|---|---|
| `heading` | Magnetic heading, 0–360° | `magnetic`, `trueHeading`, `accuracy`, `cardinal` ("WNW") |
| `motion` | Pitch, degrees | `pitch`, `roll`, `yaw`, `accel` (g), `rotation` (°/s), `attitude` (quaternion) |
| `barometer` | Pressure, kPa | `pressure`, `altitude` (relative m) |
| `device` | Battery, 0–100 | `battery`, `state`, `thermal`, `lowPower`, `brightness` |
| `audio` | Loudness, 0–100 rel. dB | `level`, `dbfs`, `peak` |
| `location` | Speed, km/h | `latitude`, `longitude`, `speed` (m/s), `speedKmh`, `speedMph`, `course`, `altitude`, `accuracy`, `timestamp_ms` |

`motion.attitude` is the phone's whole turn as a quaternion `[x, y, z, w]` (Z up,
the frame [[model3d]] uses), so `{ "method": "sensor", "sensor": "motion.attitude" }`
turns a 3D model with the phone. It is a JSON array, not a number: a [[model3d]]
reads it, a gauge or label does not.

Every key's friendly name, value type and unit is the `keys` table in this
page's front matter (see [[values]]); the app's capability catalog is checked
against it, so a key added in code without a row here fails the tests.

## Permissions & battery

- `heading`, `motion`, and `device` need no permission.
- `barometer` asks for Motion & Fitness; `audio` for the microphone; `location`
  for While-Using access. iOS prompts once, on first use.
- A refused permission shows on the bound control: "Location is off — Open Settings",
  "Microphone is off", or "Motion is off" for the barometer. The compass needs no
  permission, but if iOS stops it because Location is refused it shows "Location is off" too.
  A device without the hardware says so ("This device has no barometer."), and a barometer
  that stops answering says "The barometer isn't answering right now."
- Hardware runs while a bound layout is on screen. When the app goes to the
  background, a sensor keeps running only if the layout registered it in a
  [[background]] block (`sensors.motion`, `.barometer`, `.heading`, `.device`)
  and the user allowed it, and then only while a keeper (such as
  `audio.playback`, `location.continuous` or `location.live`) is active. Otherwise every
  pipeline stops when the app is backgrounded. The block's other passenger types
  (`sensors.activity`, `.steps`, `.network`, `.headphones`) are background readings only:
  there is no sensor to bind for them here.
- `audio` measures loudness only. Samples never leave the audio tap. While the phone plays hub
  audio (see [[audio]]) the meter rests and says so, and starts again when the music stops:
  recording at the same time would lower the sound quality on AirPods and stop AirPlay.

## Notes

- On-screen bindings stay on the device. To stream readings to your server or
  another CAR-TER device, add a [[publishers]] block — that path is consent-gated.
- The simulator has no compass/barometer and reports battery as unknown; test
  sensors on hardware.
- Multiple controls can bind the same pipeline; it runs once.
