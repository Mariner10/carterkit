"""Follow your phone from a hub: where it is, what it is doing and its steps.
Run: python3 examples/live_location.py

The layout's `background` block asks the phone for three things: the readings Smart tracking
keeps (`location.live`), the activities iOS recorded (`sensors.activity`) and the steps
(`sensors.steps`). The phone asks you to allow each one the first time, in the top bar.
`location.live` runs while the Location device service is set to Smart tracking. It shows no
location pill, and it keeps the two sensors reporting while the app is behind.

Readings arrive here as `live_location`, `phone_activity` and `phone_steps` messages and are added to
trail.jsonl, one line each. That file says where the phone has been: keep it where you would
keep that. Every field: `carterkit doc background`, "What a reading carries"; the guide is
docs/background.md."""
import asyncio
import json
import pathlib
import sys

from carterkit.layout import Layout
from _common import HINT, credential

HUB = "trail"                          # the name the background entries send to; the hub below takes it
TRAIL = pathlib.Path("trail.jsonl")    # in the folder you run this from

with Layout("Live location", id="live-location", cols=4, rows=2) as ui:
    state = ui.label("state", label="Moving", listen="state")
    speed = ui.gauge("speed", label="km/h", min=0, max=130, listen="speed")
    steps = ui.label("steps", label="Steps", listen="steps")
    ui.background("location.live", hub=HUB, event="live_location")
    ui.background("sensors.activity", hub=HUB, event="phone_activity")
    ui.background("sensors.steps", hub=HUB, event="phone_steps")      # not "steps": that is the label's id

seen = {"state": None, "speed": None, "steps": 0, "activity": None}
_ids = set()


def keep(kind, reading):
    """Add one reading to the trail. False when it is already there (the same `event_id`)."""
    key = reading.get("event_id")
    if key is not None:
        if key in _ids:
            return False
        _ids.add(key)
    with TRAIL.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"kind": kind, **reading}) + "\n")
    return True


async def run(hub, forever=True):
    @hub.on("live_location")
    async def fix(reading):
        # {"latitude": ..., "longitude": ..., "speed": 13.4, "motion_state": "driving",
        #  "keep_reason": "interval", "observed_at_ms": ..., "event_id": "...", ...}
        if not keep("location", reading):
            return
        seen["state"] = reading.get("motion_state")
        seen["speed"] = round((reading.get("speed") or 0) * 3.6)      # metres a second to km/h
        await state.push(seen["state"])
        await speed.push(seen["speed"])

    @hub.on("phone_activity")
    async def activity(reading):
        # {"activities": [{"activity": "walking", "confidence": "high", "started_at_ms": ...}],
        #  "from_ms": ..., "to_ms": ...}: what iOS recorded since the batch before
        if keep("activity", reading) and reading.get("activities"):
            seen["activity"] = reading["activities"][-1].get("activity")

    @hub.on("phone_steps")
    async def counted(reading):
        # {"steps": 412, "distance_m": 301.5, "from_ms": ..., "to_ms": ...}: the steps since the batch before
        if keep("steps", reading):
            seen["steps"] += int(reading.get("steps") or 0)
            await steps.push(seen["steps"])

    async with hub:
        await hub.push_layout()
        print("Open the layout and allow the three rows in the top bar; Ctrl-C stops.")
        while forever:
            await asyncio.sleep(10)
            print(seen)


def main():
    if not credential():
        print(HINT)
        return 1
    hub = ui.serve(credential(), name=HUB)
    try:
        asyncio.run(run(hub))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
