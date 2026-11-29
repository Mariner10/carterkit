"""shared=True: a control's value lives in layout.shared, the same on every copy."""
import asyncio

import pytest

from carterkit import phone, smart_run
from carterkit.script import LinkHub, Session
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
