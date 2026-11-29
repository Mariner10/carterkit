"""Watch your phone's compass and battery from a hub, live.  Run: python3 examples/phone_sensors.py

The layout asks the phone to publish two sensors while it is open (`publishers`), and to keep
sending its vitals when the app is behind, while music plays (`background`). The phone asks
you to allow each one the first time. Readings arrive here as `sensor` frames."""
import asyncio
import sys

from carterkit.layout import Layout
from _common import HINT, credential

HUB = "phone-sensors"      # the name the background entry sends to; the hub below takes it

with Layout("Phone sensors", id="phone-sensors", cols=4, rows=2) as ui:
    heading = ui.gauge("heading", label="Heading", min=0, max=360, listen="heading")
    battery = ui.gauge("battery", label="Battery", min=0, max=100, listen="battery")
    ui.publisher("heading", interval=0.5)       # compass, twice a second, while the layout is open
    ui.publisher("device", interval=10)         # battery and thermal state
    ui.batch_publishers()                       # one frame per tick instead of one per sensor
    # Behind the app: vitals every minute, as `phone_vitals` frames. A sensor runs in the
    # background only while music plays or live location is on (see background.md).
    ui.background("sensors.device", hub=HUB, event="phone_vitals", interval=60)

seen = {"heading": None, "battery": None}


async def run(hub, forever=True):
    @hub.on("sensor")
    async def reading(frame):
        # {"msg_type": "sensor", "sensor": "heading", "device": "...", "value": 271.4, ...}
        if frame.get("sensor") == "heading":
            seen["heading"] = frame.get("value")
            await heading.push(round(frame.get("value") or 0))
        elif frame.get("sensor") == "device":
            seen["battery"] = frame.get("battery", frame.get("value"))
            await battery.push(round(seen["battery"] or 0))

    @hub.on("phone_vitals")
    async def vitals(frame):
        print("background vitals:", {k: frame[k] for k in ("battery", "thermal") if k in frame})

    async with hub:
        await hub.push_layout()
        print("Open the layout and allow the sensors in the top bar; Ctrl-C stops.")
        while forever:
            await asyncio.sleep(1)
            print("heading", seen["heading"], "battery", seen["battery"])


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
