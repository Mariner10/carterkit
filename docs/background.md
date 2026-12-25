# Background: readings while the app is behind

`ui.background(type, ...)` asks the phone to keep doing one thing while the CAR-TER app is closed
or behind: follow its location, read a sensor, keep music playing. Each call adds one entry to the
layout's `background` block. The phone asks the person once, in the top bar when the layout opens,
and each entry is allowed separately. The app side, type by type, is in the ControlDocs
(`carterkit doc background`).

```python
import asyncio
from carterkit.layout import Layout

with Layout("Tracker", id="tracker", cols=4, rows=2) as ui:
    moving = ui.label("moving", label="Moving", listen="moving")
    ui.background("location.live", hub="tracker", event="live_location")
    ui.background("sensors.activity", hub="tracker", event="phone_activity")
    ui.background("sensors.steps", hub="tracker", event="phone_steps", store="steps")

async def main():
    hub = ui.serve("secrets/hub.json", name="tracker")     # the name the entries send to

    @hub.on("live_location")
    async def fix(reading):
        print(reading["motion_state"], reading["latitude"], reading["longitude"], reading.get("speed"))
        await moving.push(reading["motion_state"])

    @hub.on("phone_steps")
    async def steps(reading):
        print(reading["steps"], "steps since the batch before")

    async with hub:                                        # connects and serves
        await hub.push_layout()
        await asyncio.Event().wait()                       # until Ctrl-C

asyncio.run(main())
```

Complete, runnable versions: [`examples/live_location.py`](../examples/live_location.py) (location,
activity and steps, kept in a file), [`examples/phone_sensors.py`](../examples/phone_sensors.py)
(battery and compass) and [`examples/one_sensor.py`](../examples/one_sensor.py) (one handler, below).

## One handler for a sensor

A sensor has one name wherever you use it, and three ways to reach a hub:

| Way | You write | It arrives as |
|---|---|---|
| While the layout is open | `ui.publisher("steps")` | a `sensor` broadcast (or one of a `sensor_batch`) |
| While the app is behind too | `ui.background("sensors.steps", hub=, event=)` | a message of the type `event` names |
| The person's own collection | nothing: a device service in the app, Permissions, Sensors & Services | a `carter_telemetry` broadcast |

`@hub.sensor(name)` receives all three, in one shape:

```python
@hub.sensor("steps")
async def steps(reading):
    print(reading["value"], reading["values"].get("distance_m"), reading["observed_at_ms"], reading["route"])
```

| Key | Meaning |
|---|---|
| `sensor` | The sensor's name |
| `value` | Its main reading: the step count, the battery, km/h. `None` when this reading has none, as in a visit |
| `values` | All of the sensor's own fields |
| `observed_at_ms` | When it was taken (Unix time, milliseconds) |
| `ts_ms` | The same, except in a publisher's location frame: when the frame was made |
| `device_id` | The phone's own id, the same on every route. Match one phone's readings by this. `None` from a publisher on CAR-TER 2.0.3 and older |
| `device` | From a publisher, the layout's name for the phone; from the other two, the phone's id |
| `route` | `"publisher"`, `"background"` or `"service"` |

The fields the phone sent are there under their own names as well.

- The names are the twelve on the sensors page (`carterkit doc sensors`): `heading`, `motion`, `barometer`,
  `device`, `audio`, `location`, `activity`, `steps`, `network`, `headphones`, `bluetooth`, `presence`.
  Every `location.*` background type is `location`, visits and places too. `audio` and `bluetooth` have no
  background type.
- `presence` has no background type. Arriving and leaving with the app behind is `location.places`, which
  sends `location` readings with `event` `enter` or `exit` and no `value`.
- `steps` is always the count between `from_ms` and `to_ms`: the day so far from a publisher, the stretch
  since the reading before from the background. Add up the background's; do not add the publisher's.
- A reading that comes by two routes, or is sent again, is handed over once while the hub runs. To keep
  readings across restarts, keep them by `event_id` (a publisher frame has none).
- `@hub.on(event)` still gets its message, untouched and every time; use either or both.
- CAR-TER 2.0.3 and older does not say in a background message which sensor it is, so those reach only
  `@hub.on(event)`. Their other two routes work.
- `hub.readings["steps"]` is the newest reading with a value.

Without a `Hub`, `carterkit.sensors.receive(frame)` turns one frame into the same dict, or None.

### Device-service readings need a receipt

The phone keeps every device-service reading until a receiver says it has stored it, and **sends again
those nobody answered for**. carterkit never answers by itself: the answer means "stored", and the phone
then drops its copy. If you save them, answer once they are saved:

```python
from carterkit import sensors

@hub.on("carter_telemetry")
async def keep(frame):
    reading = sensors.receive(frame)
    if reading:
        save(reading["event_id"], reading)                # yours: a second save of the same id changes nothing
        await hub.broadcast("telemetry_ack", sensors.receipt([reading]))
```

Do this in `@hub.on("carter_telemetry")`, not in `@hub.sensor`. A repeat means the phone has no receipt yet,
and it needs one also when you saved the reading the first time; `@hub.sensor` skips repeats, so it could
not answer. It skips them by the last 8192 ids, in memory: after a restart, or that many readings later, an
unanswered reading reaches `@hub.sensor` once more. Publisher frames and background messages need no answer.

## Where a reading goes

- `hub=` and `event=` (together) send each reading to the hub of that name, as a message of that
  type. `@hub.on(event)` receives it.
- `store=` writes each reading into a local-store collection on the phone, at once, open or not.
- Give either or both. An entry with neither is accepted with a warning: its readings go nowhere.

Pick an `event` that is not the id of a control in the layout. `hub.on("steps")` in a layout with
a control `steps` means that control's action, not the message.

## The types

| Type | What you get | Runs |
|---|---|---|
| `location.visits` | A place the phone stayed, with arrival and departure | Always, also after the app is closed |
| `location.travel` | A reading when the phone has moved a long way | Always, also after the app is closed |
| `location.places` | Arriving at and leaving the places in `places=` (20 across the phone) | Always, also after the app is closed |
| `location.continuous` | Every location reading; iOS shows the location pill | While the app runs; keeps it running |
| `location.live` | The readings Smart tracking keeps, with `motion_state` and `keep_reason`; no pill | While the Location device service is set to Smart tracking; keeps the app running |
| `audio.playback` | Nothing to receive: the layout's music keeps playing | While music plays; keeps the app running |
| `sensors.motion`, `sensors.barometer`, `sensors.heading`, `sensors.device` | That sensor every `interval=` seconds (1 to 3600, 30 without one) | In front, and behind while something keeps the app running |
| `sensors.activity` | What iOS recorded: walking, running, cycling, driving, stationary | The same; in batches about every 5 minutes |
| `sensors.steps` | Steps, distance and floors | The same; in batches about every 5 minutes |
| `sensors.network` | Network type and audio output | In front only |
| `sensors.headphones` | Head motion, connection and activity from compatible AirPods | In front only |

Three of them keep the app running while they are active: `location.continuous`, `location.live`
and `audio.playback`. A `sensors.*` entry reads behind the app only while one of those does, so a
layout that wants steps through the day asks for `location.live` too.

`keep_alive=True` keeps `audio.playback` or a sensor entry going after the layout is closed
(Connect+).

## What a reading carries

An `@hub.on(event)` handler gets one dict: the reading's own fields, and these the app adds.

| Field | Meaning |
|---|---|
| `sensor`, `value`, `device`, `device_id`, `ts_ms` | As above. From CAR-TER 2.0.4 |
| `event_id` | The id of this reading. A reading can arrive twice, when the phone could not tell that the first send got through; keep by this id |
| `service_id` | The entry it came from: `<layout id>#<type>` |
| `schema_version` | `1` |
| `observed_at_ms` | When the phone took the reading (Unix time, milliseconds). Use this, not the time it arrived |
| `queued_at_ms` | When the phone queued it for sending |

The three new ones in full; every other type is listed in `carterkit doc background`, "What a
reading carries".

```python
# location.live
{"latitude": 0.0, "longitude": 0.0, "coordinate_decimals": 8, "horizontal_accuracy_m": 6.2,
 "speed": 13.4, "course": 271.0, "motion_state": "driving", "keep_reason": "interval",
 "batteryLevel": 82, "app_state": "background", "observed_at_ms": 1700000000000, "event_id": "..."}

# sensors.activity: what iOS recorded between from_ms and to_ms
{"activities": [{"activity": "walking", "confidence": "high", "started_at_ms": 1700000000000,
                 "walking": True, "running": False, "cycling": False, "automotive": False,
                 "stationary": False, "unknown": False}],
 "from_ms": 1699999700000, "to_ms": 1700000000000, "event_id": "..."}

# sensors.steps: the steps between from_ms and to_ms
{"steps": 412, "distance_m": 301.5, "floors_up": 1, "floors_down": 0,
 "from_ms": 1699999700000, "to_ms": 1700000000000, "event_id": "..."}
```

- `motion_state` is `still`, `walking` or `driving`. `keep_reason` says why Smart tracking kept
  this reading: `first`, `trip start`, `trip end`, `turn`, `interval`, `distance` or `idle`.
- `speed` is metres per second, or `None` when iOS has none.
- The person chooses whether coordinates are exact. `coordinate_decimals` says what this reading
  keeps: 8 when exact, otherwise 4 (about 11 metres).

## When readings arrive

- With the layout open in the app, readings go to the hub over the layout's own connection, oldest
  first.
- Behind or closed, they wait on the phone until the layout is open again. With Connect+ a
  background refresh sends them too, through the relay; iOS picks the moment, often hours apart.
- The phone keeps the last day of them, at most 500 for each entry. Older ones are dropped.
- A layout in an end-to-end encrypted room sends only while it is open.

So a hub sees a drive as it happens only while the layout is open. Otherwise it gets the drive
later, in order, each reading with the time it was taken.

## What the person does on the phone

- Allows each entry in the top bar the first time the layout opens. Location types need Always
  access (`location.continuous` also runs with While Using); activity, steps and headphones need
  Motion & Fitness.
- For `location.live`: sets the Location device service to Smart tracking. That needs iOS 18 or
  later. Until then the entry waits, and its row says "needs Smart tracking".

## Phones on an older app

Each type came in with a CAR-TER version (`since`, in `carterkit doc background`). CAR-TER 2.0.1
to 2.0.3 cannot open a layout that names a type they do not know. Later versions open it and leave
that entry alone: it is not asked about and not run, and it stays in the layout when the layout is
saved. The hub guards the two ways it hands a layout to a phone:

- `hub.push_layout()` leaves out the entries the paired phone's app cannot read and logs a
  warning that names them. The rest of the layout arrives.
- `hub.save_layout()` raises `HubError` and saves nothing.

A layout file handed over any other way has no such guard: leave a new type out of a layout meant
for phones you cannot check.
