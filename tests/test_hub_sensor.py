"""hub.sensor: a script gets the readings of the phone it runs on."""
import asyncio

from carterkit.layout import Layout
from carterkit.script import LinkHub, RecordingLink


def test_readings_reach_the_handler_single_and_batched(caplog):
    async def go():
        with Layout("Compass", id="c", cols=1, rows=1) as ui:
            ui.label("dir", listen="dir")
            ui.publisher("heading")
        hub = LinkHub(ui, RecordingLink())
        got, raw = [], []

        @hub.sensor("heading")
        async def _(reading):
            got.append(reading["value"])
            await hub.push("dir", reading.get("cardinal"))

        hub.on("sensor", lambda frame: raw.append(frame["sensor"]))      # the plain way still sees everything
        hub.sensor("motion", lambda r: got.append("motion"))             # not published by this layout
        one = {"msg_type": "sensor", "sensor": "heading", "device": "phone", "ts_ms": 1, "value": 274.5, "cardinal": "W"}
        await hub.handle({"t": "event", "frame": one})
        batch = {"msg_type": "sensor_batch", "device": "phone", "count": 2, "readings": [
            dict(one, value=10.0, cardinal="N"), {"msg_type": "sensor", "sensor": "barometer", "value": 1013}, "junk"]}
        await hub.handle({"t": "event", "frame": batch})
        assert got == [274.5, 10.0] and raw == ["heading", "heading", "barometer"]
        assert hub.readings["heading"]["value"] == 10.0 and hub.readings["barometer"]["value"] == 1013
        assert [f["dir"] for f in hub.link.frames()] == ["W", "N"]
    asyncio.run(go())
    assert "hub.sensor('motion'): the layout does not publish it" in caplog.text
