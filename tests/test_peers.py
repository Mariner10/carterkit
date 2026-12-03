"""Peers: copies of one package on several devices (carterkit.peers), on CPython.

The app's side of the pipe is tested in the app (ScriptPeerTests, with the real engine).
"""
import asyncio
import json

import pytest

from carterkit.layout import Layout
from carterkit import Session
from carterkit import peers as P
from carterkit.script import LinkHub, RecordingLink
from carterkit.testing import PeerRoom


def run(coro):
    return asyncio.run(coro)


def ui():
    with Layout("T", id="t", cols=2, rows=2) as layout:
        layout.label("score", text="0", listen="score")
    return layout


def copy(room, id, *, stored=None, build=None, fast=True):
    hub = LinkHub(ui(), room.link(id, stored), peers=room.identity(id, build=build))
    if fast:
        hub.peers.beat, hub.peers.gone = 0.05, 0.2
    return hub


def test_a_layout_that_is_not_shared_works_alone():
    async def go():
        link = RecordingLink()
        hub = LinkHub(ui(), link)
        assert not hub.peers.available and hub.peers.is_host
        assert [p["me"] for p in hub.peers.present] == [True]
        assert await hub.peers.send("wave", {}) == 0
        hub.shared.bind("score", "score", 0)
        await hub.shared.set("score", 3)
        await asyncio.sleep(0.02)
        assert hub.shared.get("score") == 3 and link.frames()[-1]["score"] == 3
        assert not link.of("peer")                            # nothing leaves the device
        assert link.stored["_shared"]["score"][0] == 3        # and it is kept
        again = LinkHub(ui(), RecordingLink())
        again.link.stored.update(link.stored)
        await again.shared.load()
        assert again.shared.get("score") == 3
        await hub.close()
    run(go())


def test_copies_find_each_other_and_exchange_messages():
    async def go():
        room = PeerRoom()
        a, b, c = copy(room, "a"), copy(room, "b"), copy(room, "c")
        got, joined, left = [], [], []
        b.peers.on("wave")(lambda data, sender: got.append((data, sender)))
        a.peers.on_join(lambda p: joined.append(p["id"]))
        a.peers.on_leave(lambda p: left.append(p["id"]))
        c.peers.on("wave")(lambda data, sender: got.append("c"))
        await room.settle()
        assert [p["id"] for p in a.peers.present] == ["a", "b", "c"] and sorted(joined) == ["b", "c"]
        assert a.peers.host == b.peers.host == c.peers.host == "a" and a.peers.is_host and not b.peers.is_host
        assert await a.peers.send("wave", {"n": 1}, to="b") == 1
        await room.settle()
        assert got == [({"n": 1}, {"id": "a", "name": "A"})]   # only b, and it knows who
        assert await a.peers.send("wave", {"n": 2}) == 2
        await room.settle()
        assert "c" in got
        await c.close()                                        # a goodbye is heard at once
        await room.settle()
        assert left == ["c"] and [p["id"] for p in b.peers.present] == ["a", "b"]
        await a.close(), await b.close()
    run(go())


def test_the_host_moves_on_when_it_goes_silent():
    async def go():
        room = PeerRoom()
        a, b, c = copy(room, "a"), copy(room, "b"), copy(room, "c")
        hosts = []
        b.peers.on_host(hosts.append)
        await room.settle()
        assert b.peers.host == "a"
        room.cut("a")                                          # no goodbye: the battery died
        await asyncio.sleep(0.5)
        assert b.peers.host == c.peers.host == "b" and b.peers.is_host and hosts[-1] == "b"
        assert a.peers.is_host                                 # alone, a is its own host
        room.heal("a")
        await asyncio.sleep(0.3)
        assert b.peers.host == c.peers.host == "a" and hosts[-1] == "a"
        for h in (a, b, c):
            await h.close()
    run(go())


def test_shared_values_end_up_the_same_everywhere():
    async def go():
        room = PeerRoom()
        a, b = copy(room, "a"), copy(room, "b")
        changes = []
        b.shared.on_change(lambda key, value, by: changes.append((key, value, by)))
        b.shared.bind("score", "score", 0)
        await a.shared.set("score", 3)
        await a.shared.set("players", ["ann", "bo"])
        await room.settle()
        assert b.shared.items() == [("players", ["ann", "bo"]), ("score", 3)]
        assert ("score", 3, "a") in changes and b.link.frames()[-1]["score"] == 3
        # both change the same value at the same moment: one of them wins, on both
        await asyncio.gather(a.shared.set("score", 10), b.shared.set("score", 20))
        await room.settle()
        assert a.shared.get("score") == b.shared.get("score") == 20     # same counter: the higher id
        await b.shared.delete("players")
        await room.settle()
        assert a.shared.keys() == ["score"] and a.shared.get("players", "gone") == "gone"
        assert a.shared.fingerprint() == b.shared.fingerprint()
        await a.close(), await b.close()
    run(go())


def test_a_copy_that_was_away_catches_up_and_brings_what_it_changed():
    async def go():
        room = PeerRoom()
        a, b = copy(room, "a"), copy(room, "b")
        await a.shared.set("list", ["milk"])
        await room.settle()
        room.cut("b")
        await a.shared.set("list", ["milk", "eggs"])           # a goes on
        await a.shared.set("note", "from a")
        await b.shared.set("b-only", 1)                        # b changes things on the train
        await asyncio.sleep(0.3)
        assert b.shared.get("list") == ["milk"] and [p["id"] for p in b.peers.present] == ["b"]
        room.heal("b")
        await asyncio.sleep(0.4)
        await room.settle()
        for hub in (a, b):
            assert hub.shared.items() == [("b-only", 1), ("list", ["milk", "eggs"]), ("note", "from a")]
        # a late copy with an empty store gets everything; one that restarts still has it
        c = copy(room, "c")
        await c.shared.load()
        await asyncio.sleep(0.3)
        await room.settle()
        assert c.shared.items() == a.shared.items()
        kept = dict(c.link.stored)
        await c.close()
        room.leave("c")
        alone = LinkHub(ui(), RecordingLink())
        alone.link.stored.update(kept)
        await alone.shared.load()
        assert alone.shared.items() == a.shared.items()
        await a.close(), await b.close()
    run(go())


def test_only_the_same_build_is_listened_to():
    async def go():
        room = PeerRoom()
        a, b = copy(room, "a"), copy(room, "b")
        old = copy(room, "old", build="build-0")
        other = LinkHub(ui(), room.link("x"), peers=dict(room.identity("x"), package="net.example.other"))
        seen, got = [], []
        a.peers.on_version(seen.append)
        a.peers.on("wave")(lambda d, s: got.append(s["id"]))
        for hub in (b, old, other):
            await hub.peers.send("wave", {})
            await hub.shared.set("who", hub.peers.me)
        await room.settle()
        assert got == ["b"] and a.shared.get("who") == "b"
        assert [p["id"] for p in a.peers.present] == ["a", "b"]
        assert seen == [{"id": "old", "name": "OLD", "version": "1.0.0", "build": "build-0", "newer": False}]   # once
        ahead = LinkHub(ui(), room.link("n"), peers=room.identity("n", build="build-2", version="1.10.0"))
        await ahead.peers.send("wave", {})
        await room.settle()
        assert seen[-1]["newer"] is True and seen[-1]["version"] == "1.10.0"      # 1.10 is after 1.9, and after 1.0.0
        await ahead.close()
        # the pipe says who sent it; what a message claims about itself does not matter
        await a.peers.receive("b", {"v": 1, "p": room.package, "b": room.build, "k": "msg", "t": "wave", "n": "A"})
        await a.peers.receive("", {"v": 1, "p": room.package, "b": room.build, "k": "msg", "t": "wave"})
        await a.peers.receive("b", "not a message")
        await a.peers.receive("b", {"v": 99, "p": room.package, "b": room.build, "k": "msg", "t": "wave"})
        assert got == ["b", "b"]
        for hub in (a, b, old, other):
            await hub.close()
    run(go())


def test_limits_and_a_handler_that_raises():
    async def go():
        room = PeerRoom()
        a, b = copy(room, "a"), copy(room, "b")
        a.link.errors = b.link.errors = True             # this test is about the error a handler reports
        with pytest.raises(P.PeerError, match="at most 12 KB"):
            await a.peers.send("big", "x" * P.MAX_MESSAGE)
        with pytest.raises(P.PeerError, match="JSON"):
            await a.peers.send("bad", {1, 2})
        with pytest.raises(P.PeerError, match="one shared value"):
            await a.shared.set("big", "x" * P.MAX_MESSAGE)
        with pytest.raises(P.PeerError, match="1 to 64"):
            await a.shared.set("", 1)
        for i in range(5):
            await a.shared.set(f"k{i}", "x" * 9000)
        with pytest.raises(P.PeerError, match="48 KB together"):
            await a.shared.set("k5", "x" * 9000)
        assert a.shared.keys() == [f"k{i}" for i in range(5)]
        await room.settle()
        assert b.shared.keys() == a.shared.keys()              # more than one message's worth arrived whole

        def broken(data, sender):
            raise ValueError("oops")
        b.peers.on("wave")(broken)
        heard = []
        b.peers.on("wave")(lambda d, s: heard.append(d))
        await a.peers.send("wave", 1)
        await room.settle()
        assert heard == [1]                                    # the next handler still ran
        assert any(m.get("where") == "peers" and "oops" in m["text"] for m in b.link.of("error"))
        await a.close(), await b.close()
    run(go())


def test_sending_is_paced():
    async def go():
        room = PeerRoom()
        a, b = copy(room, "a"), copy(room, "b")
        await room.settle()
        start = asyncio.get_running_loop().time()
        for i in range(P.BURST + 5):
            await a.peers.send("n", i)
        assert asyncio.get_running_loop().time() - start >= 0.3   # the burst is free, the rest waits its turn
        await a.close(), await b.close()
    run(go())


def test_a_script_uses_peers_and_shared_through_its_session():
    source = '''
from carterkit.layout import Layout

with Layout("Score", id="score", cols=2, rows=2) as ui:
    score = ui.label("score", text="0", listen="score")
    more = ui.button("more", label="+1", send="more")

async def run(hub):
    hub.shared.bind("score", score, 0)

    @more.on
    async def _(frame):
        await hub.shared.set("score", hub.shared.get("score", 0) + 1)
'''
    async def go():
        room = PeerRoom()
        a = Session(source, room.link("a"), peers=room.identity("a")).start()
        b = Session(source, room.link("b"), peers=room.identity("b")).start()
        await room.settle()
        await a.handle({"t": "event", "frame": {"msg_type": "more"}})
        await room.settle()
        await b.handle({"t": "event", "frame": {"msg_type": "more"}})
        await room.settle()
        assert a.hub.shared.get("score") == b.hub.shared.get("score") == 2
        assert a.link.frames()[-1]["score"] == b.link.frames()[-1]["score"] == 2
        # shared while it runs: a copy that was alone gets its identity later
        solo = Session(source, room.link("s")).start()
        await asyncio.sleep(0.02)
        await solo.handle({"t": "event", "frame": {"msg_type": "more"}})
        assert solo.hub.shared.get("score") == 1
        await solo.handle({"t": "peers", "identity": room.identity("s")})
        await asyncio.sleep(0.1)
        await room.settle()
        assert solo.hub.shared.get("score") == 2               # the others' value is newer
        for s in (a, b, solo):
            await s.stop()
    run(go())


def test_a_change_made_while_the_kept_values_are_still_being_read_is_not_lost():
    async def go():
        link = RecordingLink()
        link.stored["_shared"] = {"score": [5, 7, "zz", False]}      # kept from last time, counter 7
        hub = LinkHub(ui(), link)
        hub.shared.bind("score", "score", 0)                         # starts reading
        await hub.shared.set("score", 9)                             # the person is faster than the store
        assert hub.shared.get("score") == 9 and link.stored["_shared"]["score"][:2] == [9, 8]
        await hub.close()
    run(go())


SCORE = '''
from carterkit.layout import Layout

with Layout("Score", id="score", cols=2, rows=2) as ui:
    score = ui.label("score", text="0", listen="score")
    more = ui.button("more", label="+1", send="more")

async def run(hub):
    hub.shared.bind("score", score, 0)

    @more.on
    async def _(frame):
        await hub.shared.set("score", hub.shared.get("score", 0) + 1)
'''


def test_two_copies_in_the_phone_engine_share_their_values(tmp_path):
    """The same thing in the engine the app runs (one engine process per copy)."""
    from carterkit import phone
    if not phone.find_engine():
        pytest.skip("no MicroPython engine (CARTERKIT_MICROPYTHON)")

    async def go():
        room = PeerRoom()
        runs = {}

        def carry(sender):
            def out(to, data):
                for name, other in runs.items():
                    if name != sender and (to is None or to == name):
                        asyncio.get_running_loop().create_task(other.peer(sender, data))
            return out

        for name in ("ann", "bo"):
            folder = tmp_path / name
            folder.mkdir()
            (folder / "main.py").write_text(SCORE)
            runs[name] = phone.PhoneRun(str(folder / "main.py"), store_path=str(folder / "store.json"),
                                        peers=room.identity(name), on_peer=carry(name))
        for r in runs.values():
            await r.start()
        try:
            for name in ("ann", "bo", "ann"):
                await runs[name].event({"msg_type": "more", "value": 1}, wait=False)
                await asyncio.sleep(0.4)
            scores = {name: [f["score"] for f in r.frames() if "score" in f] for name, r in runs.items()}
            assert scores["ann"][-1] == scores["bo"][-1] == 3, scores
            assert not runs["ann"].errors and not runs["bo"].errors
        finally:
            for r in runs.values():
                await r.stop()
    run(go())


def test_a_copy_that_only_reads_shared_values_still_receives_them():
    async def go():
        room = PeerRoom()
        writer, reader = copy(room, "a"), copy(room, "b")
        seen = []
        reader.shared.on_change(lambda key, value, by: seen.append((key, value)))     # never sets, never awaits load()
        await asyncio.sleep(0.05)
        await writer.shared.set("status", "running")
        await room.settle()
        assert reader.shared.get("status") == "running" and seen == [("status", "running")]
        assert [p["id"] for p in writer.peers.present] == ["a", "b"]                 # the reader said hello
        await writer.close(), await reader.close()
    run(go())


def test_values_that_do_not_fit_change_nothing_and_are_not_asked_for_again():
    async def go():
        room = PeerRoom()
        small, big = copy(room, "a"), copy(room, "b")
        room.cut("b")                                                 # they fill up apart
        await small.shared.set("keep", "mine")
        for i in range(5):
            await small.shared.set(f"a{i}", "x" * 8000)               # a holds 40 KB
        await big.shared.set("keep", "theirs" + "z" * 10000)           # wins over a's (same counter, higher id), if it fits
        for i in range(4):
            await big.shared.set(f"b{i}", "y" * 9000)                 # b holds 40 KB of its own
        room.heal("b")
        await asyncio.sleep(0.4)
        await room.settle()
        # neither can take the other's values on top of its own: each keeps exactly what it had
        assert small.shared.get("keep") == "mine" and small.shared.keys() == ["a0", "a1", "a2", "a3", "a4", "keep"]
        assert big.shared.keys() == ["b0", "b1", "b2", "b3", "keep"]
        assert any(m.get("where") == "shared" for m in small.link.of("error"))
        sent = len([c for c in room.carried if c[2].get("k") == "set"])
        await asyncio.sleep(0.5)
        assert len([c for c in room.carried if c[2].get("k") == "set"]) == sent      # no endless resending
        await small.close(), await big.close()
    run(go())


def test_two_phones_used_alone_and_shared_later_agree():
    async def go():
        room = PeerRoom()
        a, b = LinkHub(ui(), room.link("a")), LinkHub(ui(), room.link("b"))       # not shared: no identity
        await a.shared.set("title", "Alien")
        await b.shared.set("title", "Arrival")                                   # same key, same counter
        assert a.link.stored["_shared"]["title"][2] != b.link.stored["_shared"]["title"][2]   # their own writer ids
        told = []
        a.peers.on_shared(told.append)
        for hub, name in ((a, "a"), (b, "b")):
            await hub.handle({"t": "peers", "identity": room.identity(name)})
            hub.peers.beat, hub.peers.gone = 0.05, 0.2
        await asyncio.sleep(0.3)
        await room.settle()
        assert a.shared.get("title") == b.shared.get("title") and told == [True]
        assert a.shared.fingerprint() == b.shared.fingerprint()
        await a.close(), await b.close()
    run(go())


def test_shared_values_are_measured_in_bytes_the_same_way_in_both_engines(tmp_path):
    """A Japanese title measured twice as large on CPython (escaped) as in the engine (characters)."""
    from carterkit import phone
    value = {"t": "Amélie", "j": "千と千尋の神隠し", "n": [1, 2]}
    assert P._size(value) == 56 == len(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode())

    async def go():
        hub = LinkHub(ui(), RecordingLink())
        before = hub.shared.used
        await hub.shared.set("film", value)
        assert hub.shared.limit == P.MAX_SHARED and hub.shared.used > before
        assert hub.shared.room == P.MAX_SHARED - hub.shared.used
        return hub.shared.used
    computer = run(go())
    if not phone.find_engine():
        pytest.skip("no MicroPython engine (CARTERKIT_MICROPYTHON)")
    (tmp_path / "main.py").write_text("""
from carterkit.layout import Layout
with Layout("T", id="t", cols=1, rows=1) as ui:
    out = ui.label("out", listen="out")
async def run(hub):
    await hub.shared.set("film", {"t": "Amélie", "j": "千と千尋の神隠し", "n": [1, 2]})
    await out.push({"used": hub.shared.used, "room": hub.shared.room})
""")

    async def engine():
        async with phone.PhoneRun(str(tmp_path / "main.py"), store_path=str(tmp_path / "s.json")) as r:
            for _ in range(150):
                if r.frames():
                    break
                await asyncio.sleep(0.02)
            assert not r.errors, r.errors
            return r.frames()[-1]["out"]
    got = run(engine())
    assert got["used"] == computer and got["room"] == P.MAX_SHARED - computer


def test_a_delete_is_taken_even_when_the_values_are_already_over_the_limit():
    async def go():
        hub = LinkHub(ui(), RecordingLink())
        await hub.shared.load()
        for i in range(5):                                   # kept from before: over the limit as measured now
            hub.shared._data[f"k{i}"] = ["x" * 10500, i + 1, "a", False]
        hub.shared._clock = 5
        assert hub.shared.used > hub.shared.limit
        with pytest.raises(P.PeerError, match="48 KB together"):
            await hub.shared.set("new", "y")                 # growing is refused
        await hub.shared.delete("k0")                        # freeing room is not
        await hub.shared.set("k1", "short")                  # nor is shrinking
        assert hub.shared.keys() == ["k1", "k2", "k3", "k4"] and hub.shared.get("k1") == "short"
        await hub.shared.set("new", "y")                     # now there is room again
        assert hub.shared.used <= hub.shared.limit
    run(go())
