"""Two thumbwheels: a clicking volume wheel and a tuning wheel with fine dialing.
Run: python3 examples/wheel_dial.py

`style="wheel"` turns a slider into a ridged wheel you roll and flick. Volume has 20 firm steps and a
heavy feel. Tuning has steps of 1 MHz spaced 28 points apart, and tenths that appear when the finger
slides off the wheel's side while dragging (`wheelFineStep`); its numbers are printed on the wheel.
The hub keeps both values, snaps tuning to the nearest station when the wheel comes to rest on a
whole step, and pushes the result back: the wheel rolls there on its own."""
import asyncio
import sys

from carterkit.layout import Layout
from _common import main

STATIONS = [88.5, 91.3, 94.9, 98.6, 101.1, 104.3, 107.9]
state = {"volume": 35, "tune": 98.6}

with Layout("Wheels", id="wheels", cols=4, rows=6) as ui:
    volume = ui.slider("volume", label="Volume", span=(4, 1), style="wheel", orientation="vertical",
                       min=0, max=100, step=5, defaultValue=35, valueLabel="below",
                       wheelClick="firm", wheelMagnet=0.8, wheelWeight=0.8, wheelFace="ridges",
                       wheelFinish="knurled", wheelIndex="line", send="volume", listen="volume")
    tune = ui.slider("tune", label="Tuning", position=(4, 0), span=(2, 4), style="wheel",
                     min=88, max=108, step=1, defaultValue=98.6, formatValue="decimal:1",
                     wheelSpacing=28, wheelFineStep=0.1, wheelNumberStyle="lit", wheelIndex="window",
                     continuous=False, send="tune", listen="tune")


def nearest_station(mhz):
    return min(STATIONS, key=lambda s: abs(s - mhz))


async def run(hub, forever=True):
    @volume.on
    async def volume_moved(frame):
        state["volume"] = float(frame["value"])        # sent at every step while the wheel turns
        return {"ok": True}

    @tune.on
    async def tuned(frame):
        mhz = float(frame["value"])                    # continuous=False: sent once, when it rests
        if mhz == round(mhz):                          # rested on a whole step: go to the station
            mhz = nearest_station(mhz)
            await tune.push(mhz)                       # the wheel rolls to it
        state["tune"] = mhz
        return {"ok": True}

    async with hub:
        await hub.push_layout()
        await volume.push(state["volume"])
        await tune.push(state["tune"])
        print("Roll the wheels on the phone; slide off Tuning's side for tenths. Ctrl-C stops.")
        while forever:
            await asyncio.sleep(1)


if __name__ == "__main__":
    sys.exit(main(run, ui))
