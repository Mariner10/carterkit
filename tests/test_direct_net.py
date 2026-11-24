"""Direct link, hub side: restart offers, what the hub knows about its network, session stats."""
import asyncio
import json

import pytest

import carterkit.direct as direct
from carterkit import Hub
from test_direct import _inject_rpc, _logs, _offer, _until, fake_bin  # noqa: F401


async def _frame(hub, frame):
    await hub._dx()["sidecar"].send({"op": "inject", "frame": frame})


def _run(body, **hub_kw):
    async def go():
        hub = Hub(**hub_kw)
        await hub._direct_start()
        try:
            await body(hub)
        finally:
            await hub._direct_stop()
    asyncio.run(go())


def test_the_sidecar_gets_the_port_and_mapping_options(fake_bin, monkeypatch):

    async def body(hub):
        cfg = [e["h"] for e in _logs(fake_bin) if e["h"]["op"] == "config"][-1]
        assert cfg["udp_port"] == direct.DEFAULT_PORT and cfg["tcp"] is True and cfg["port_map"] is True
    monkeypatch.delenv("CARTERKIT_DIRECT_PORTMAP", raising=False)      # the default: ask the router
    _run(body)
    monkeypatch.setenv("CARTERKIT_DIRECT_PORTMAP", "0")
    assert Hub()._dx()["opts"]["port_map"] is False

    async def off(hub):
        cfg = [e["h"] for e in _logs(fake_bin) if e["h"]["op"] == "config"][-1]
        assert cfg["udp_port"] == 50123 and cfg["tcp"] is False and cfg["port_map"] is False
    fake_bin.write_text("")

    async def go():
        hub = Hub()
        hub.direct_options(port=50123, tcp=False, port_map=False)
        await hub._direct_start()
        try:
            await off(hub)
        finally:
            await hub._direct_stop()
    asyncio.run(go())
    with pytest.raises(ValueError):
        Hub().direct_options(port=70000)


def test_hub_net_rides_in_hello_and_the_answer(fake_bin, monkeypatch):

    async def body(hub):
        assert (await _offer(hub))["hubNet"] == {"ipv6": False, "mapped": None, "tcp": False,
                                                 "nat": "unknown"}
        await _frame(hub, {"op": "net", "ipv6": True, "mapped": "upnp", "tcp": True, "nat": "hard",
                           "udp_port": 47816, "external": "203.0.113.9:47816",
                           "tried": {"natpmp": "no reply", "pcp": "no reply", "upnp": ""}})
        await _until(lambda: hub.direct_net.get("mapped") == "upnp")
        want = {"ipv6": True, "mapped": "upnp", "tcp": True, "nat": "hard"}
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
