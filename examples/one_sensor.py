"""Receive one phone sensor on a hub, whichever way it comes.  Run: python3 examples/one_sensor.py

The layout asks for the steps twice: while it is open (`publisher`) and while the app is behind
(`background`). `@hub.sensor("steps")` gets both, and the readings of the phone's own Steps service
if you turned that on, in one shape. The guide is docs/background.md, "One handler for a sensor"."""
import asyncio
import sys

from carterkit.layout import Layout
from _common import HINT, credential

HUB = "one-sensor"      # the name the background entry sends to; the hub below takes it

with Layout("One sensor", id="one-sensor", cols=4, rows=1) as ui:
    today = ui.label("today", label="Steps today", listen="today")
    ui.publisher("steps")
    ui.background("sensors.steps", hub=HUB, event="phone_steps")

seen = []


async def run(hub, forever=True):
    @hub.sensor("steps")
    async def steps(reading):
        # {"sensor": "steps", "value": 4120, "ts_ms": ..., "device": "...", "route": "publisher", "values": {...}}
        seen.append((reading["route"], reading["value"]))
        print(reading["route"], reading["value"], "steps")
        if reading["route"] == "publisher":        # the day so far; the background counts since its last reading
            await today.push(reading["value"])

    async with hub:
        await hub.push_layout()
        print("Open the layout and allow the rows in the top bar; Ctrl-C stops.")
        while forever:
            await asyncio.sleep(10)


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
