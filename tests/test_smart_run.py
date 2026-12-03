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


async def start(layout, stored=None, answers=None, errors=False):
    link = RecordingLink(answers, errors=errors)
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
    async def bounded():
        await asyncio.wait_for(coro, 5)        # a regression hangs: fail instead
    asyncio.run(bounded())


def states(link):
    return link.frames("state")


def test_press_changes_value_one_frame():
    async def go():
        layout = Layout("Water")
        glasses = layout.ui.statTile("Glasses today", value=0)

        @layout.ui.button("+1").on
        def add():
            glasses.value += 1
        hub, link = await start(layout)
        button = layout._controls[1]
        n = len(states(link))
        await press(hub, button)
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
        hub, link = await start(layout, errors=True)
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


def test_handler_error_keeps_running(caplog):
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
        hub, link = await start(layout, errors=True)
        await press(hub, b)
        await press(hub, b)
        assert t.value == 1
        errs = link.of("error")
        assert len(errs) == 1 and "add" in errs[0]["text"] and "boom" in errs[0]["text"]
        await smart_run.detach(layout)
    with caplog.at_level("ERROR", logger="carterkit.smart"):
        run(go())
    recs = [r for r in caplog.records if r.name == "carterkit.smart"]
    assert len(recs) == 1 and "add" in recs[0].getMessage() and "boom" in recs[0].getMessage()


def test_same_error_is_reported_once():
    async def go():
        layout = Layout("E")
        b = layout.ui.button("Add")

        @b.on
        def add():
            raise ValueError("boom")
        hub, link = await start(layout, errors=True)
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
                 ):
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
        with pytest.raises(LayoutError, match="Mine: its action was written by hand, so .on cannot receive it; remove the handler or the hand-written action"):
            await smart_run.attach(layout, hub)
        assert layout._runtime is None
    run(go())


def _sample(ctype):
    from carterkit.smart_kinds import KINDS
    return KINDS[ctype]["sample"]


def test_on_works_on_nested_emit_controls():
    from carterkit.smart_kinds import KINDS
    async def go():
        layout = Layout("N")
        seen = []
        for ctype in ("chart", "pieChart"):
            assert "." in KINDS[ctype]["emits"]["field"]
            kw = {"value": _sample(ctype)} if KINDS[ctype]["needs_seed"] else {}
            c = getattr(layout.ui, ctype)(ctype, **kw)
            c.on(lambda v=None, ctype=ctype: seen.append(ctype))
        hub, link = await start(layout)
        for c in layout._controls:
            await press(hub, c, "x")
        assert seen == ["chart", "pieChart"]
        await smart_run.detach(layout)
    run(go())


def test_tap_on_a_display_control_keeps_its_value():
    async def go():
        layout = Layout("L")
        lst = layout.ui.list("Things", value=[{"id": "a", "title": "A"}])
        got = []
        lst.on(lambda row: got.append(row))
        hub, link = await start(layout)
        await press(hub, lst, "a")
        assert got == ["a"]
        assert lst.value == [{"id": "a", "title": "A"}]
        await smart_run.detach(layout)
    run(go())


def test_kept_input_is_saved_without_a_frame():
    async def go():
        layout = Layout("K")
        lamp = layout.ui.toggle("Lamp", value=False, keep=True)
        hub, link = await start(layout)
        n = len(states(link))
        await press(hub, lamp, True)
        assert link.stored["keep.lamp"]["v"] is True
        assert states(link)[n:] == []
        await smart_run.detach(layout)
    run(go())


def test_input_without_handler_tracks_its_value():
    async def go():
        layout = Layout("S")
        s = layout.ui.slider("Level")
        hub, link = await start(layout)
        await press(hub, s, "7")
        assert s.value == 7
        await smart_run.detach(layout)
    run(go())


def test_detach_keeps_the_last_save():
    async def go():
        layout, t, b = water(keep=True)
        hub, link = await start(layout)
        await hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}})
        await smart_run.detach(layout)                     # no settle: the save is still in flight
        assert link.stored["keep.glasses_today"]["v"] == 1
    run(go())


def test_feed_and_sensor_register_at_attach():
    async def go():
        layout, t, b = water()

        @layout.feed("https://x.test/a", every=120)
        def parse(raw):
            return {"glasses_today": raw["n"]}

        @layout.sensor("heading")
        def heading(reading):
            pass
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        got = []
        hub.feed = lambda url, fn=None, **kw: got.append(("feed", url, kw)) or fn
        hub.sensor = lambda name, fn=None: got.append(("sensor", name)) or fn
        await smart_run.attach(layout, hub)
        assert got == [("feed", "https://x.test/a", {"every": 120}), ("sensor", "heading")]
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_on_day_handlers_run_before_the_daily_reset(monkeypatch):
    async def go():
        real_sleep = asyncio.sleep
        moment = [outside.clock(time.mktime((2026, 11, 28, 23, 59, 0, 0, 0, -1)))]

        async def sleep(seconds):
            await real_sleep(0)
        layout, t, b = water(daily=True)
        archived = []

        @layout.on_day
        def archive(clock):
            archived.append(t.value)
        monkeypatch.setattr(asyncio, "sleep", sleep)
        hub, link = await start(layout, answers={"time.now": lambda args: dict(moment[0])})
        await press(hub, b)
        await press(hub, b)
        moment[0] = outside.clock(moment[0]["epoch"] + 120)
        await settle(200)
        assert archived == [2] and t.value == 0
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_late_events_after_detach_are_ignored():
    async def go():
        layout = Layout("S")
        s = layout.ui.slider("Level", value=3)
        s.on(lambda v: None)
        hub, link = await start(layout)
        await smart_run.detach(layout)
        await press(hub, s, "9")
        assert s.value == 3 and s._d["defaultValue"] == 3
    run(go())


def test_same_name_on_two_buttons_reports_both():
    async def go():
        layout = Layout("E")
        a = layout.ui.button("A")
        b = layout.ui.button("B")
        for ctl in (a, b):
            def add():
                raise ValueError("boom")
            ctl.on(add)
        hub, link = await start(layout, errors=True)
        await press(hub, a)
        await press(hub, b)
        assert len(link.of("error")) == 2
        await smart_run.detach(layout)
    run(go())


def test_detach_timeout_is_reported():
    class Silent(RecordingLink):
        async def _reply(self, call):
            if call.get("op") != "store.set":
                await RecordingLink._reply(self, call)      # the store never answers a save

    async def go(monkeypatch_wait):
        layout, t, b = water(keep=True)
        link = Silent(errors=True)
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await settle()
        await hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}})
        await settle()
        await smart_run.detach(layout)
        errs = link.of("error")
        assert len(errs) == 1 and "did not finish" in errs[0]["text"]
    old = smart_run.DETACH_WAIT
    smart_run.DETACH_WAIT = 0.05
    try:
        run(go(None))
    finally:
        smart_run.DETACH_WAIT = old


def _gated_layout():
    layout = Layout("G")
    t = layout.ui.statTile("Count", value=0)
    b = layout.ui.button("Hold")
    gate = asyncio.Event()
    ran = []

    @b.on
    async def hold():
        await gate.wait()
        ran.append("hold")
        t.value = 99
    return layout, t, b, gate, ran


def test_queued_handler_does_not_run_after_detach():
    async def go():
        layout, t, b, gate, ran = _gated_layout()

        @layout.every(60)
        def tick():
            ran.append("tick")
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        seen = []
        hub.every = lambda seconds, fn=None, **kw: seen.append(fn)
        await smart_run.attach(layout, hub)
        first = asyncio.create_task(hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}}))
        await settle()
        queued = asyncio.create_task(seen[0]())            # waits on the lock behind "hold"
        await settle()
        await smart_run.detach(layout)
        gate.set()
        await first
        await queued
        assert "tick" not in ran
    run(go())


def test_running_handler_cannot_rewrite_the_seed_after_detach():
    async def go():
        layout, t, b, gate, ran = _gated_layout()
        hub, link = await start(layout)
        n = len(states(link))
        first = asyncio.create_task(hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}}))
        await settle()
        await smart_run.detach(layout)
        gate.set()
        await first
        await settle()
        assert ran == ["hold"]                              # it was already running: it finishes
        assert t._d["defaultValue"] == 0 and len(states(link)) == n
    run(go())


def test_feed_error_reaches_the_feed():
    async def go():
        layout, t, b = water()

        @layout.feed("https://x.test/a", every=120)
        def parse(raw):
            raise KeyError("n")
        link = RecordingLink({"fetch": {"status": 200, "headers": {}, "text": "{}"}}, errors=True)
        hub = LinkHub(layout.to_dict(), link, fetch_hosts=["x.test"])
        await smart_run.attach(layout, hub)
        for _ in range(200):
            await asyncio.sleep(0)
            if hub.feeds["feed"].frame is not None:
                break
        frame = hub.feeds["feed"].frame
        assert frame["status"] == "UNAVAILABLE"
        assert "KeyError" in frame["failure_reason"] and "must return a dict" not in frame["failure_reason"]
        assert len(link.of("error")) == 1 and "parse" in link.of("error")[0]["text"]
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_raising_on_day_handler_still_lets_the_reset_run(monkeypatch):
    async def go():
        real_sleep = asyncio.sleep
        moment = [outside.clock(time.mktime((2026, 11, 28, 23, 59, 0, 0, 0, -1)))]

        async def sleep(seconds):
            await real_sleep(0)
        layout, t, b = water(daily=True)

        @layout.on_day
        def archive(clock):
            raise ValueError("nope")
        monkeypatch.setattr(asyncio, "sleep", sleep)
        hub, link = await start(layout, answers={"time.now": lambda args: dict(moment[0])}, errors=True)
        await press(hub, b)
        moment[0] = outside.clock(moment[0]["epoch"] + 120)
        await settle(200)
        assert t.value == 0
        assert len(link.of("error")) == 1
        await smart_run.detach(layout)
        await hub.close()
    run(go())


# ---- on_start, shared=True, feed(into=) ----------------------------------------------------

def test_on_start_runs_once_after_restore_and_before_the_first_frame():
    async def go():
        layout, t, b = water(keep=True)
        seen = []

        @layout.on_start
        async def begin():
            seen.append(t.value)                       # the kept value is back
            t.value = t.value + 10
        hub, link = await start(layout, stored={"keep.glasses_today": {"v": 5, "day": 0}})
        assert seen == [5]
        assert states(link)[0] == {"msg_type": "state", "glasses_today": 15}
        assert len(states(link)) == 1                  # nothing went out before the first frame
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_on_start_runs_under_the_lock_and_together_does_not_wait():
    async def go():
        layout, t, b = water()
        order = []

        @layout.on_start(together=True)
        def one():
            order.append("together")

        @layout.on_start
        def two():
            order.append("alone")
        hub, link = await start(layout)
        assert order == ["together", "alone"]
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_on_start_error_is_reported_not_raised():
    async def go():
        layout, t, b = water()

        @layout.on_start
        def boom():
            raise KeyError("x")
        hub, link = await start(layout, errors=True)
        assert len(link.of("error")) == 1 and "boom" in link.of("error")[0]["text"]
        assert states(link)[0]["glasses_today"] == 0
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_shared_refuses_keep_daily_and_inputs_only_controls():
    layout = Layout("S")
    with pytest.raises(LayoutError, match="drop keep=True"):
        layout.ui.statTile("A", value=0, shared=True, keep=True)
    with pytest.raises(LayoutError, match="do not combine"):
        layout.ui.statTile("B", value=0, shared=True, daily=True)
    with pytest.raises(LayoutError, match="nothing to share"):
        layout.ui.spacer(shared=True)


def test_feed_into_wires_the_control_and_shows_the_value():
    async def go():
        layout = Layout("Oslo")
        g = layout.ui.gauge("Oslo now", value=0, min=-20, max=40)

        @layout.feed("https://x.test/a", every=900, into=g)
        def parse(raw):
            return raw["t"]
        sync = layout.to_dict()["tabs"][0]["children"][0]["sync"]
        assert sync == [{"method": "meshsocket", "type": "listen", "event": "broadcast", "valuePath": "value",
                         "filter": {"msg_type": "feed_oslo_now"}, "timestampPath": "fetched_at",
                         "staleAfter": 2700}]
        link = RecordingLink({"fetch": {"status": 200, "headers": {}, "text": '{"t": 7.5}'}})
        hub = LinkHub(layout.to_dict(), link, fetch_hosts=["x.test"])
        await smart_run.attach(layout, hub)
        for _ in range(300):
            await asyncio.sleep(0)
            if hub.feeds["feed_oslo_now"].frame is not None:
                break
        frame = hub.feeds["feed_oslo_now"].frame
        assert frame["value"] == 7.5 and frame["status"] == "LIVE" and frame["fetched_at"]
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_feed_into_needs_a_control_that_shows_a_value():
    layout = Layout("O")
    b = layout.ui.spacer()
    with pytest.raises(LayoutError, match="into="):
        layout.feed("https://x.test/a", lambda raw: 1, into=b)
    with pytest.raises(LayoutError, match="into="):
        layout.feed("https://x.test/a", lambda raw: 1, into="gauge")


def test_failed_feed_into_marks_unavailable_and_keeps_the_last_frame():
    async def go():
        layout = Layout("O")
        g = layout.ui.gauge("G", value=0, min=0, max=10)

        @layout.feed("https://x.test/a", every=900, into=g)
        def parse(raw):
            return raw["t"]
        link = RecordingLink({"fetch": {"status": 503, "headers": {}, "text": ""}})
        hub = LinkHub(layout.to_dict(), link, fetch_hosts=["x.test"])
        await smart_run.attach(layout, hub)
        for _ in range(300):
            await asyncio.sleep(0)
            if hub.feeds["feed_g"].frame is not None:
                break
        assert hub.feeds["feed_g"].frame["status"] == "UNAVAILABLE"
        assert "value" not in hub.feeds["feed_g"].frame        # nothing invented
        await smart_run.detach(layout)
        await hub.close()
    run(go())
