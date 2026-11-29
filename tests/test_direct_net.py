"""Direct link, hub side: restart offers, what the hub knows about its network, session stats."""
import asyncio
import json

import pytest

import carterkit.direct as direct
from carterkit import Hub
from test_direct import _inject_rpc, _logs, _offer, _until, fake_bin  # noqa: F401


async def _frame(hub, frame):
    await hub._dx()["sidecar"].send({"op": "inject", "frame": frame})


async def _config(fake_bin):
    """The last config the sidecar logged. The fake sidecar is a separate process: right after `_direct_start`
    it may not have written the frame yet, so wait for it (reading at once failed about one run in four)."""
    def configs():
        return [e["h"] for e in _logs(fake_bin) if e["h"]["op"] == "config"]
    await _until(lambda: configs())
    return configs()[-1]


def _run(body, **hub_kw):
    async def go():
        hub = Hub(**hub_kw)
        await hub._direct_start()
        try:
            await body(hub)
        finally:
            await hub._direct_stop()
    asyncio.run(go())


def test_the_sidecar_gets_the_port_options_and_nothing_about_routers(fake_bin):
    async def body(hub):
        cfg = await _config(fake_bin)
        assert cfg["udp_port"] == direct.DEFAULT_PORT and cfg["tcp"] is True
        assert "port_map" not in cfg
    _run(body)
    fake_bin.write_text("")

    async def go():
        hub = Hub()
        hub.direct_options(port=50123, tcp=False)
        await hub._direct_start()
        try:
            cfg = await _config(fake_bin)
            assert cfg["udp_port"] == 50123 and cfg["tcp"] is False
        finally:
            await hub._direct_stop()
    asyncio.run(go())
    with pytest.raises(ValueError):
        Hub().direct_options(port=70000)
    with pytest.raises(TypeError):
        Hub().direct_options(port_map=True)          # there is no such thing


def test_hub_net_rides_in_hello_and_the_answer(fake_bin):
    async def body(hub):
        assert (await _offer(hub))["hubNet"] == {"ipv6": False, "tcp": False, "nat": "unknown"}
        await _frame(hub, {"op": "net", "ipv6": True, "tcp": True, "nat": "hard",
                           "udp_port": 47816, "external": "203.0.113.9:47816"})
        await _until(lambda: hub.direct_net.get("nat") == "hard")
        want = {"ipv6": True, "tcp": True, "nat": "hard"}
        assert (await _offer(hub, session="s2"))["hubNet"] == want
        assert hub.direct_capabilities()["net"] == want          # never the address itself
        assert "203.0.113.9" not in json.dumps(await _offer(hub, session="s3"))
    _run(body)


def test_a_restart_offer_keeps_the_session(fake_bin, monkeypatch):

    async def body(hub):
        await _offer(hub)
        await _until(lambda: hub.direct_sessions["s1"]["state"] == "connected")
        r = await _offer(hub, restart=True)
        assert r["sdp"] == "fake-answer-s1"
        assert hub.direct_sessions["s1"]["state"] == "connected"     # not back to "offered"
        assert hub.direct_sessions["s1"]["restarts"] == 1
        # another member cannot restart someone else's session
        assert (await _offer(hub, sender="intruder", restart=True))["error"] == "denied"
        assert hub.direct_sessions["s1"]["peer"] == "phone"
    _run(body)


def test_session_outcomes_are_logged_and_summed(fake_bin, tmp_path, monkeypatch):
    stats = tmp_path / "stats.jsonl"
    monkeypatch.setenv("CARTERKIT_DIRECT_STATS", str(stats))

    async def body(hub):
        await _offer(hub, session="a")
        await _until(lambda: hub.direct_sessions["a"]["state"] == "connected")
        await _offer(hub, session="b")
        await _frame(hub, {"op": "session", "session": "b", "state": "connected", "path": "internet",
                           "pair": "udp4 host-srflx"})
        await _offer(hub, session="never-c")
        await _frame(hub, {"op": "session", "session": "never-c", "state": "failed",
                           "reason": "checks_timed_out"})
        await _until(lambda: hub.direct_sessions["never-c"].get("reason") == "checks_timed_out")
        # a link that formed and dropped later still counts as formed
        await _frame(hub, {"op": "session", "session": "a", "state": "failed",
                           "reason": "checks_timed_out"})
        await _until(lambda: hub.direct_sessions["a"]["state"] == "failed")
    _run(body)
    rows = [json.loads(x) for x in stats.read_text().splitlines()]
    assert {r["session"] for r in rows} == {"a", "b", "never-c"}
    assert all("peer" not in r and "sdp" not in r for r in rows)     # outcomes only, nobody's identity
    s = direct.summarize_stats(stats)
    assert s["sessions"] == 3 and s["connected"] == 2 and s["failed"] == 1
    assert s["hit_rate"] == pytest.approx(2 / 3)
    assert s["reasons"] == {"checks_timed_out": 1}
    assert s["pairs"]["udp4 host-srflx"] == 1 and s["paths"] == {"lan": 1, "internet": 1}
    assert direct.summarize_stats(tmp_path / "none.jsonl")["sessions"] == 0


def test_a_session_takes_the_pair_the_phone_moves_to(fake_bin, tmp_path, monkeypatch):
    """An iPhone on a LAN nominates the TCP pair first and UDP about 150 ms later (seen on an
    iPhone 11 Pro): the session and the outcomes file carry the pair it settled on, one row per change."""
    stats = tmp_path / "stats.jsonl"
    monkeypatch.setenv("CARTERKIT_DIRECT_STATS", str(stats))

    async def body(hub):
        await _offer(hub, session="p")
        await _frame(hub, {"op": "session", "session": "p", "state": "connected", "path": "lan",
                           "pair": "tcp4 host-host"})
        await _until(lambda: hub.direct_sessions["p"].get("pair") == "tcp4 host-host")
        for _ in range(2):                              # the sidecar may say the same pair twice
            await _frame(hub, {"op": "session", "session": "p", "state": "connected", "path": "lan",
                               "pair": "udp4 host-host"})
        await _until(lambda: hub.direct_sessions["p"].get("pair") == "udp4 host-host")
    _run(body)
    rows = [json.loads(x) for x in stats.read_text().splitlines() if '"p"' in x]
    assert [r["pair"] for r in rows if r["pair"] != "udp4 host-host"][-1:] == ["tcp4 host-host"]
    assert [r["pair"] for r in rows][-1] == "udp4 host-host"
    assert sum(r["pair"] == "udp4 host-host" for r in rows) == 1
    assert direct.summarize_stats(stats)["pairs"] == {"udp4 host-host": 1}


def test_a_restart_the_sidecar_no_longer_holds_is_refused_and_forgotten(fake_bin, monkeypatch):
    """The sidecar was started again: the phone's ICE restart gets `session_gone` (it dials fresh
    at once) and the kit drops the session it still listed."""

    async def body(hub):
        await _offer(hub)
        await _until(lambda: hub.direct_sessions["s1"]["state"] == "connected")
        st = hub._dx()
        real = st["sidecar"].send

        async def send(msg, *a, **k):               # the new sidecar: it never had s1
            if msg.get("op") == "offer":
                assert msg["restart"] is True
                asyncio.get_running_loop().call_soon(lambda: asyncio.ensure_future(
                    _frame(hub, {"op": "error", "session": "s1", "code": "session_gone"})))
                return True
            return await real(msg, *a, **k)
        monkeypatch.setattr(st["sidecar"], "send", send)
        fut = asyncio.ensure_future(_offer(hub, restart=True))
        r = await fut
        assert r["error"] == "session_gone"
        assert "s1" not in hub.direct_sessions
    _run(body)


def test_hello_says_whether_the_phones_session_is_still_held(fake_bin, monkeypatch):
    """A phone that hears nothing asks. After the sidecar died the answer is no, at once (an iPhone
    11 Pro waited 20 s for video after a sidecar restart)."""

    async def hello(hub, sender="phone", **kw):
        return await hub.client.dispatch_request("direct_hello", {"v": 1, **kw}, {"_relayFrom": sender},
                                                 sealed=False)

    async def body(hub):
        await _offer(hub)
        await _until(lambda: hub.direct_sessions["s1"]["state"] == "connected")
        assert "session_live" not in await hello(hub)                 # the plain hello is unchanged
        assert (await hello(hub, session="s1"))["session_live"] is True
        assert (await hello(hub, session="s1"))["video"] == (await hello(hub))["video"]
        assert (await hello(hub, session="nobody-has-this"))["session_live"] is False
        assert (await hello(hub, sender="intruder", session="s1"))["session_live"] is False
        hub._dx_fail_all()                                            # what a sidecar exit does
        assert (await hello(hub, session="s1"))["session_live"] is False
    _run(body)
