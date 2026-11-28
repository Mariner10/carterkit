"""hub.now, hub.every, hub.daily: the device's clock and timers for a script."""
import asyncio
import time

import pytest

from carterkit import HubError, Layout, outside, phone
from carterkit.script import LinkHub, RecordingLink


def make(answers=None):
    with Layout("T", id="t", cols=1, rows=1) as ui:
        ui.label("n", listen="n")
    return LinkHub(ui, RecordingLink(answers))


def test_now_is_the_clock_on_the_wall():
    async def go():
        hub = make()
        clock = await hub.now()
        local = time.localtime(clock["epoch"])
        assert (clock["hour"], clock["minute"], clock["weekday"]) == (local.tm_hour, local.tm_min, local.tm_wday)
        assert clock["offset"] == local.tm_gmtoff and abs(clock["epoch"] - time.time()) < 5
    asyncio.run(go())
    fixed = outside.clock(0)
    assert fixed["epoch"] == 0 and fixed["year"] in (1969, 1970)


def test_every_runs_again_and_again_and_survives_a_run_that_raises(monkeypatch):
    async def go():
        hub = make()
        ticks = []
        real_sleep = asyncio.sleep
        monkeypatch.setattr(asyncio, "sleep", lambda s: real_sleep(s / 100))     # a second lasts 10 ms here

        @hub.every(1, now=True)
        async def _():
            ticks.append(len(ticks))
            if len(ticks) == 2:
                raise ValueError("oops")

        with pytest.raises(HubError, match="at least 1 second"):
            hub.every(0.2, lambda: None)
        await real_sleep(0.08)
        assert len(ticks) >= 4                                   # went on after the one that raised
        assert [m["where"] for m in hub.link.of("error")] == ["timer"] and "oops" in hub.link.of("error")[0]["text"]
        await hub.close()
        n = len(ticks)
        await real_sleep(0.05)
        assert len(ticks) == n                                   # closed: no more runs
    asyncio.run(go())


def test_daily_runs_at_the_time_on_the_devices_clock(monkeypatch):
    async def go():
        moment = [outside.clock(time.mktime((2026, 11, 28, 7, 28, 30, 0, 0, -1)))]
        slept = []
        real_sleep = asyncio.sleep

        async def sleep(seconds):                               # the clock moves only when the script waits
            slept.append(seconds)
            moment[0] = outside.clock(moment[0]["epoch"] + seconds)
            await real_sleep(0)
        monkeypatch.setattr(asyncio, "sleep", sleep)
        hub = make({"time.now": lambda args: dict(moment[0])})
        ran = []
        hub.daily("07:30", lambda: ran.append((moment[0]["hour"], moment[0]["minute"], moment[0]["day"])))
        for _ in range(40000):                                  # a day is 1440 one-minute waits
            await real_sleep(0)
            if len(ran) == 2:
                break
        assert ran == [(7, 30, 28), (7, 30, 29)]                # today, then tomorrow: once each
        assert slept[0] == 60 and max(slept) <= 61              # never one long sleep: a set clock is noticed
        with pytest.raises(HubError, match="HH:MM"):
            hub.daily("7.30", lambda: None)
        with pytest.raises(HubError, match="HH:MM"):
            hub.daily("25:00", lambda: None)
        await hub.close()
    asyncio.run(go())


def test_the_engine_gets_the_clock_from_outside(tmp_path):
    if not phone.find_engine():
        pytest.skip("no MicroPython engine (CARTERKIT_MICROPYTHON)")
    (tmp_path / "main.py").write_text('''
from carterkit import Layout
with Layout("T", id="t", cols=1, rows=1) as ui:
    out = ui.label("out", listen="out")
async def run(hub):
    clock = await hub.now()
    n = [0]
    @hub.every(1, now=True)
    async def _():
        n[0] += 1
        await out.push({"hour": clock["hour"], "n": n[0]})
''')

    async def go():
        async with phone.PhoneRun(str(tmp_path / "main.py"), store_path=str(tmp_path / "s.json")) as r:
            for _ in range(150):
                if len(r.frames()) >= 2:
                    break
                await asyncio.sleep(0.02)
            assert not r.errors, r.errors
            return [f["out"] for f in r.frames()]
    outs = asyncio.run(go())
    assert outs[0]["hour"] == time.localtime().tm_hour and [o["n"] for o in outs[:2]] == [1, 2]
