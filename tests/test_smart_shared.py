"""shared=True: a control's value lives in layout.shared, the same on every copy."""
import asyncio

import pytest

from carterkit import phone, smart_run
from carterkit.script import LinkHub, RecordingLink, Session
from carterkit.smart import Layout
from carterkit.testing import PeerRoom

SRC = '''
from carterkit import Layout

layout = Layout("Tally")
tally = layout.ui.statTile("Tally", value=0, shared=True)
level = layout.ui.slider("Level", value=0, min=0, max=10, shared=True)
plus = layout.ui.button("+1")


@plus.on
def add():
    tally.value += 1
'''


def run(coro):
    asyncio.run(asyncio.wait_for(coro, 10))


async def settle(turns=60):
    for _ in range(turns):
        await asyncio.sleep(0)


def make():
    ns = {}
    exec(compile(SRC, "tally.py", "exec"), ns)
    return ns["layout"], ns["tally"], ns["level"], ns["plus"]


async def open_copy(room, who, stored=None):
    layout, tally, level, plus = make()
    hub = LinkHub(layout.to_dict(), room.link(who, stored), peers=room.identity(who))
    hub.peers.beat, hub.peers.gone = 0.05, 0.2
    await smart_run.attach(layout, hub)
    await settle()
    return layout, hub, tally, level, plus


async def until(cond, seconds=3.0):
    """Wait for ``cond()``: copies tell each other in tasks, and a busy machine is slow."""
    for _ in range(int(seconds / 0.01)):
        if cond():
            return
        await asyncio.sleep(0.01)


def shown(hub, key):
    return [f for f in hub.link.frames() if key in f][-1][key]


async def press(hub, ctl):
    await hub.handle({"t": "event", "frame": {"msg_type": ctl.id, "value": ""}})
    await settle()


def test_presses_on_either_copy_reach_both():
    async def go():
        room = PeerRoom()
        a = await open_copy(room, "a")
        b = await open_copy(room, "b")
        await room.settle()
        await press(a[1], a[4])
        await until(lambda: b[2].value == 1)
        await press(b[1], b[4])
        await until(lambda: a[2].value == 2)
        await press(a[1], a[4])
        await until(lambda: b[2].value == 3)
        await room.settle()
        for copy in (a, b):
            assert copy[2].value == 3 and shown(copy[1], "tally") == 3
        for copy in (a, b):
            await smart_run.detach(copy[0])
            await copy[1].close()
    run(go())


def test_a_person_moving_a_control_reaches_the_other_copy():
    async def go():
        room = PeerRoom()
        a = await open_copy(room, "a")
        b = await open_copy(room, "b")
        await room.settle()
        await a[1].handle({"t": "event", "frame": {"msg_type": a[3].id, "value": 7}})
        await settle()
        await until(lambda: b[3].value == 7)
        await room.settle()
        assert b[3].value == 7 and shown(b[1], "level") == 7
        for copy in (a, b):
            await smart_run.detach(copy[0])
            await copy[1].close()
    run(go())


def test_a_late_copy_starts_from_the_shared_value_and_offline_changes_meet_later():
    async def go():
        room = PeerRoom()
        a = await open_copy(room, "a")
        await press(a[1], a[4])
        await room.settle()
        b = await open_copy(room, "b")
        await room.settle()
        assert b[2].value == 1 and shown(b[1], "tally") == 1
        room.cut("b")
        await press(b[1], b[4])                              # offline: b works alone
        await asyncio.sleep(0.3)                             # long enough to be missed, as on a train
        await settle()
        assert b[2].value == 2 and a[2].value == 1
        room.heal("b")
        await until(lambda: a[2].value == 2 and b[2].value == 2)
        await room.settle()
        assert a[2].value == 2 and b[2].value == 2           # the newer change won, everywhere
        for copy in (a, b):
            await smart_run.detach(copy[0])
            await copy[1].close()
    run(go())


def test_a_copy_alone_keeps_the_value_over_a_restart():
    async def go():
        room = PeerRoom()
        a = await open_copy(room, "a")
        await press(a[1], a[4])
        await settle()
        stored = dict(a[1].link.stored)
        await smart_run.detach(a[0])
        await a[1].close()
        again = await open_copy(PeerRoom(), "a", stored)
        assert again[2].value == 1 and shown(again[1], "tally") == 1
        await smart_run.detach(again[0])
        await again[1].close()
    run(go())


ENGINE = phone.find_engine()


@pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")
def test_engine_keeps_a_shared_value_over_a_restart(tmp_path):
    p = tmp_path / "tally.py"
    p.write_text(SRC)
    store = str(tmp_path / "store.json")
    button = make()[3].id

    async def once(press_it):
        async with phone.PhoneRun(str(p), engine=ENGINE, store_path=store) as r:
            if press_it:
                await r.event({"msg_type": button, "value": ""})
                await asyncio.sleep(0.2)
            await asyncio.sleep(0.3)
            assert not r.errors, r.errors
            return r.frames("state")

    first = asyncio.run(asyncio.wait_for(once(True), 60))
    assert first[-1]["tally"] == 1
    second = asyncio.run(asyncio.wait_for(once(False), 60))
    assert second[0]["tally"] == 1


# ---- fix round 1: no lost presses, refuse what cannot be shared ---------------------------

def test_a_press_while_the_previous_write_is_in_flight_is_not_lost():
    async def go():
        layout = Layout("Tally")
        tally = layout.ui.statTile("Tally", value=0, shared=True)
        plus = layout.ui.button("+1")

        @plus.on
        def add():
            tally.value += 1
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await settle()
        from carterkit import hubcore
        orig, fired = hubcore.Store.set, []

        async def slow_set(self, key, value):
            if key == "_shared" and not fired:
                fired.append(1)
                await press(hub, plus)                       # the second press, mid-write
            return await orig(self, key, value)
        hubcore.Store.set = slow_set
        try:
            await press(hub, plus)
            await settle(2000)
        finally:
            hubcore.Store.set = orig
        assert fired
        assert tally.value == 2 and hub.shared.get(tally.id) == 2
        assert [f["tally"] for f in link.frames("state") if "tally" in f][-1] == 2
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_a_value_from_the_other_copy_does_not_replace_a_change_waiting_here():
    async def go():
        room = PeerRoom()
        a = await open_copy(room, "a")
        b = await open_copy(room, "b")
        await room.settle()
        a[0]._runtime.shared_dirty.add(a[2].id)             # a change here, not yet written
        a[2]._value = 5
        await b[1].shared.set(b[2].id, 9)
        await room.settle()
        assert a[2].value == 5
        a[0]._runtime.shared_dirty.discard(a[2].id)
        for copy in (a, b):
            await smart_run.detach(copy[0])
            await copy[1].close()
    run(go())


def test_a_value_too_big_to_share_is_refused_and_nothing_changes():
    from carterkit import peers
    from carterkit.smart import LayoutError

    async def go():
        layout = Layout("Shop")
        items = layout.ui.list("Items", value=[{"id": "r0", "name": "start"}], shared=True)
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await settle()
        before = len(link.frames("state"))
        big = [{"id": "r%d" % i, "name": "x" * 200} for i in range(100)]
        with pytest.raises(LayoutError, match=r"too big to share.*%d KB" % (peers.MAX_VALUE // 1024)):
            items.value = big
        await settle()
        assert items.value == [{"id": "r0", "name": "start"}] and len(link.frames("state")) == before
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_an_input_too_big_to_share_is_reported_and_the_shared_value_comes_back():
    async def go():
        layout = Layout("Note")
        note = layout.ui.textInput("Note", value="hi", shared=True)
        link = RecordingLink(errors=True)
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await settle()
        await hub.handle({"t": "event", "frame": {"msg_type": note.id, "value": "y" * 20000}})
        await settle()
        assert note.value == "hi" and link.frames("state")[-1]["note"] == "hi"
        assert link.of("error") and "too big to share" in link.of("error")[0]["text"]
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_a_shared_control_with_too_long_an_id_is_refused():
    from carterkit import peers
    from carterkit.smart import LayoutError
    layout = Layout("L")
    with pytest.raises(LayoutError, match=str(peers.MAX_KEY)):
        layout.ui.statTile("A", value=0, shared=True, id="x" * (peers.MAX_KEY + 1))
    layout.ui.statTile("A", value=0, shared=True, id="x" * peers.MAX_KEY)
