"""hub.now, hub.every, hub.daily: the device's clock and timers for a script."""
import asyncio
import time

import pytest

from carterkit.layout import Layout
from carterkit import HubError, outside, phone
from carterkit.script import LinkHub, RecordingLink


def make(answers=None, errors=False):
    with Layout("T", id="t", cols=1, rows=1) as ui:
        ui.label("n", listen="n")
    return LinkHub(ui, RecordingLink(answers, errors=errors))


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
        hub = make(errors=True)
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
from carterkit.layout import Layout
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


def test_day_numbers_and_back():
    import datetime
    from carterkit.script import LinkHub
    for y, m, d in ((1970, 1, 1), (2000, 2, 29), (2024, 12, 31), (2026, 11, 29), (2100, 3, 1), (1969, 12, 31)):
        n = LinkHub.day_number(y, m, d)
        assert n == (datetime.date(y, m, d) - datetime.date(1970, 1, 1)).days
        assert LinkHub.date_of(n) == (y, m, d, datetime.date(y, m, d).weekday())
    assert LinkHub.day_number({"year": 2026, "month": 11, "day": 29}) - LinkHub.day_number(2026, 11, 22) == 7


def test_on_day_fires_when_the_date_changes_also_late(monkeypatch):
    async def go():
        moment = [outside.clock(time.mktime((2026, 11, 28, 23, 59, 20, 0, 0, -1)))]
        real_sleep = asyncio.sleep
        jump = [0.0]

        async def sleep(seconds):                               # the clock moves when the script waits
            moment[0] = outside.clock(moment[0]["epoch"] + seconds + jump[0])
            jump[0] = 0.0
            await real_sleep(0)
        monkeypatch.setattr(asyncio, "sleep", sleep)
        hub = make({"time.now": lambda args: dict(moment[0])})
        days = []
        hub.on_day(lambda clock: days.append((clock["day"], clock["hour"])))
        for _ in range(60):
            await real_sleep(0)
            if days:
                break
        assert days == [(29, 0)]                                 # midnight passed while it ran
        jump[0] = 3 * 86400 + 5 * 3600                           # the phone slept for three days
        for _ in range(60):
            await real_sleep(0)
            if len(days) == 2:
                break
        assert len(days) == 2 and days[1][0] == 2                # told once, late, with the new date (2 December)
        await hub.close()
    asyncio.run(go())


def test_every_does_not_drift_when_a_run_takes_time():
    async def go():
        hub = make()
        from carterkit._compat import monotonic
        starts = []

        @hub.every(1)
        async def _():
            starts.append(monotonic())
            await asyncio.sleep(0.3)                             # each run takes a third of the interval

        await asyncio.sleep(3.6)
        await hub.close()
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        assert len(starts) == 3 and all(abs(g - 1.0) < 0.1 for g in gaps), gaps     # 1 s apart, not 1.3 s
    asyncio.run(go())
