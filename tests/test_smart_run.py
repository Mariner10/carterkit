"""smart_run: handlers one at a time, one frame per turn, keep and daily."""
import asyncio
import time

import pytest

from carterkit import bind, outside
from carterkit.script import LinkHub, RecordingLink
from carterkit.smart import Layout, LayoutError
from carterkit import smart_run


def water(keep=False, daily=False, store_seed=0):
    layout = Layout("Water")
    t = layout.ui.statTile("Glasses today", value=store_seed, keep=keep, daily=daily)
    b = layout.ui.button("Plus one")

    @b.on
    def add():
        t.value = t.value + 1
    return layout, t, b


async def start(layout, stored=None, answers=None):
    link = RecordingLink(answers)
    if stored:
        link.stored.update(stored)
    hub = LinkHub(layout.to_dict(), link)
    await smart_run.attach(layout, hub)
    await settle()
    return hub, link


async def settle(turns=40):
    for _ in range(turns):
        await asyncio.sleep(0)


async def press(hub, ctl, value=""):
    await hub.handle({"t": "event", "frame": {"msg_type": ctl.id, "value": value}})
    await settle()


def run(coro):
    asyncio.run(coro)


def states(link):
    return link.frames("state")


def test_press_changes_value_one_frame():
    async def go():
        layout, t, b = water()
        hub, link = await start(layout)
        n = len(states(link))
        await press(hub, b)
        assert states(link)[n:] == [{"msg_type": "state", "glasses_today": 1}]
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_first_frame_carries_the_values():
    async def go():
        layout, t, b = water()
        hub, link = await start(layout)
        assert states(link)[0] == {"msg_type": "state", "glasses_today": 0}
        await smart_run.detach(layout)
    run(go())


def test_loop_of_assignments_is_one_frame():
    async def go():
        layout = Layout("Loop")
        t = layout.ui.statTile("Total", value=0)
        b = layout.ui.button("Go")

        @b.on
        def go_():
            for i in range(1000):
                t.value = i
        hub, link = await start(layout)
        n = len(states(link))
        await press(hub, b)
        assert states(link)[n:] == [{"msg_type": "state", "total": 999}]
        await smart_run.detach(layout)
    run(go())


def test_presses_do_not_lose_updates():
    async def go():
        layout = Layout("Race")
        t = layout.ui.statTile("Count", value=0)
        b = layout.ui.button("Add")

        @b.on
        async def add():
            x = t.value
            await asyncio.sleep(0)
            t.value = x + 1
        hub, link = await start(layout)
        await asyncio.gather(hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}}),
                             hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}}))
        await settle()
        assert t.value == 2
        assert states(link)[-1]["count"] == 2
        await smart_run.detach(layout)
    run(go())


def test_together_runs_side_by_side():
    async def go():
        layout = Layout("Tog")
        a = layout.ui.button("A")
        b = layout.ui.button("B")
        ea, eb = asyncio.Event(), asyncio.Event()
        done = []

        @a.on(together=True)
        async def fa():
            ea.set()
            await eb.wait()
            done.append("a")

        @b.on(together=True)
        async def fb():
            eb.set()
            await ea.wait()
            done.append("b")
        hub, link = await start(layout)
        await asyncio.gather(press(hub, a), press(hub, b))
        assert sorted(done) == ["a", "b"]
        await smart_run.detach(layout)
    run(go())


def test_input_handler_gets_value_and_does_not_echo():
    async def go():
        layout = Layout("Lamp")
        lamp = layout.ui.toggle("Lamp")
        seen = []

        @lamp.on
        def changed(v):
            seen.append(v)
        hub, link = await start(layout)
        n = len(states(link))
        await press(hub, lamp, True)
        await press(hub, lamp, "false")
        assert seen == [True, False]
        assert lamp.value is False
        assert states(link)[n:] == []
        await smart_run.detach(layout)
    run(go())


def test_number_values_arrive_as_strings():
    async def go():
        layout = Layout("S")
        s = layout.ui.slider("Level")
        seen = []
        s.on(lambda v: seen.append(v))
        hub, link = await start(layout)
        await press(hub, s, "3")
        await press(hub, s, "2.5")
        assert seen == [3, 2.5] and isinstance(seen[0], int)
        await smart_run.detach(layout)
    run(go())


def test_unconvertible_value_is_reported_and_not_called():
    async def go():
        layout = Layout("S")
        s = layout.ui.slider("Level")
        seen = []
        s.on(lambda v: seen.append(v))
        hub, link = await start(layout)
        await press(hub, s, "abc")
        assert seen == []
        assert len(link.of("error")) == 1
        await smart_run.detach(layout)
    run(go())


def test_keep_restores():
    async def go():
        layout, t, b = water(keep=True)
        hub, link = await start(layout)
        await press(hub, b)
        await press(hub, b)
        assert link.stored["keep.glasses_today"]["v"] == 2
        assert isinstance(link.stored["keep.glasses_today"]["day"], int)
        await smart_run.detach(layout)
        await hub.close()
        layout2, t2, b2 = water(keep=True)
        hub2, link2 = await start(layout2, stored=dict(link.stored))
        assert states(link2)[0] == {"msg_type": "state", "glasses_today": 2}
        assert t2.value == 2
        await smart_run.detach(layout2)
    run(go())


def test_daily_resets_at_midnight_and_on_stale_day(monkeypatch):
    async def go():
        real_sleep = asyncio.sleep
        moment = [outside.clock(time.mktime((2026, 11, 28, 23, 59, 0, 0, 0, -1)))]

        async def sleep(seconds):
            await real_sleep(0)
        layout, t, b = water(keep=True, daily=True)
        monkeypatch.setattr(asyncio, "sleep", sleep)
        answers = {"time.now": lambda args: dict(moment[0])}
        hub, link = await start(layout, answers=answers)
        await press(hub, b)
        await press(hub, b)
        assert t.value == 2
        n = len(states(link))
        moment[0] = outside.clock(moment[0]["epoch"] + 120)         # past midnight
        await settle(200)
        assert t.value == 0
        assert states(link)[n:] == [{"msg_type": "state", "glasses_today": 0}]
        await smart_run.detach(layout)
        await hub.close()

        # a store holding yesterday's count opens at the seed
        layout2, t2, b2 = water(keep=True, daily=True)
        yesterday = hub.day_number(moment[0]) - 1
        hub2, link2 = await start(layout2, stored={"keep.glasses_today": {"v": 7, "day": yesterday}},
                                  answers=answers)
        assert t2.value == 0
        assert states(link2)[0] == {"msg_type": "state", "glasses_today": 0}
        await smart_run.detach(layout2)
        await hub2.close()

        layout3, t3, b3 = water(keep=True, daily=True)
        today = hub.day_number(moment[0])
        hub3, link3 = await start(layout3, stored={"keep.glasses_today": {"v": 7, "day": today}},
                                  answers=answers)
        assert t3.value == 7
        await smart_run.detach(layout3)
        await hub3.close()
    run(go())


def test_handler_error_keeps_running():
    async def go():
        layout = Layout("E")
        t = layout.ui.statTile("Count", value=0)
        b = layout.ui.button("Add")
        calls = []

        @b.on
        def add():
            calls.append(1)
            if len(calls) == 1:
                raise ValueError("boom")
            t.value = t.value + 1
        hub, link = await start(layout)
        await press(hub, b)
        await press(hub, b)
        assert t.value == 1
        errs = link.of("error")
        assert len(errs) == 1 and "add" in errs[0]["text"] and "boom" in errs[0]["text"]
        await smart_run.detach(layout)
    run(go())


def test_same_error_is_reported_once():
    async def go():
        layout = Layout("E")
        b = layout.ui.button("Add")

        @b.on
        def add():
            raise ValueError("boom")
        hub, link = await start(layout)
        await press(hub, b)
        await press(hub, b)
        assert len(link.of("error")) == 1
        await smart_run.detach(layout)
    run(go())


def test_surface_before_run_raises():
    layout = Layout("S")
    for call in (lambda: layout.fetch("https://x"), lambda: layout.state, lambda: layout.toast("hi"),
                 lambda: layout.now(), lambda: layout.peers, lambda: layout.files,
                 lambda: layout.shared, lambda: layout.progress("p"), lambda: layout.confirm("t"),
                 lambda: layout.feed("https://x", lambda r: {}), lambda: layout.sensor("heading")):
        with pytest.raises(LayoutError, match="works once the layout runs"):
            call()


def test_surface_delegates_while_running():
    async def go():
        layout, t, b = water()
        hub, link = await start(layout)
        assert layout.state is not None and layout.state._hub is hub
        assert layout.peers is hub.peers
        assert (await layout.now())["epoch"]
        await smart_run.detach(layout)
        with pytest.raises(LayoutError):
            layout.fetch("https://x")
    run(go())


def test_every_registers():
    async def go():
        layout, t, b = water()
        ran = []

        @layout.every(60)
        def tick():
            ran.append(1)
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        seen = []
        real = hub.every
        hub.every = lambda seconds, fn=None, **kw: seen.append((seconds, kw, fn)) or real(seconds, fn, **kw)
        await smart_run.attach(layout, hub)
        assert [s[0] for s in seen] == [60] and seen[0][1] == {"now": False}
        await seen[0][2]()                                          # the registered wrapper runs the function
        assert ran == [1]
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_every_rejects_a_bad_interval():
    layout = Layout("E")
    with pytest.raises(LayoutError, match="at least 1 second"):
        layout.every(0.5)
    with pytest.raises(LayoutError, match="HH:MM"):
        layout.daily("7.30")


def test_daily_and_wake_and_day_register_with_together():
    async def go():
        layout, t, b = water()
        got = []
        layout.daily("07:30", together=True)(lambda: got.append("d"))

        @layout.on_wake
        def woke(reason):
            got.append(reason)
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await hub._wake("refresh")
        assert got == ["refresh"]
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_hand_written_action_cannot_receive():
    async def go():
        layout = Layout("H")
        b = layout.ui.button("Mine")
        b._d["action"] = bind.command("other")          # what a hand-written action looks like

        @b.on
        def f():
            pass
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        with pytest.raises(LayoutError, match="Mine: its action was written by hand, so .on cannot receive it"):
            await smart_run.attach(layout, hub)
        assert layout._runtime is None
    run(go())
