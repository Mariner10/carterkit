"""examples/*.py run against a fake hub and make the pushes they promise."""

import asyncio
import importlib.util
import pathlib
import subprocess
import sys

import pytest

from carterkit import Hub
from test_hub import _FakeSock

EX = pathlib.Path(__file__).resolve().parent.parent / "examples"
NAMES = ["push_value", "button_tap", "live_tab", "island", "notification", "pager", "touchpad_remote", "wheel_dial", "music_folder", "phone_sensors"]


def _load(name):
    sys.path.insert(0, str(EX))
    try:
        spec = importlib.util.spec_from_file_location(f"ex_{name}", EX / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(EX))
    return mod


def _fake(hub):
    hub.client._sock = _FakeSock()
    calls = []

    async def record(name, *a, **kw):
        calls.append((name, a, kw))
        return {"ok": True}
    hub.notify = lambda *a, **kw: record("notify", *a, **kw)
    return calls


def _values(hub, key):
    """Values pushed under `key`, in order."""
    return [p[key] for t, p in hub.client._sock.sent
            if t == "broadcast_request" and key in p]


def test_push_value():
    mod = _load("push_value")
    hub = mod.ui.serve()
    _fake(hub)
    async def go():
        hub.push_layout = lambda: asyncio.sleep(0)
        await mod.run(hub)
    asyncio.run(go())
    assert _values(hub, "level") == [42]


def test_button_tap_counts():
    mod = _load("button_tap")
    hub = mod.ui.serve()
    _fake(hub)
    mod.taps = 0

    async def go():
        hub.push_layout = lambda: asyncio.sleep(0)
        await mod.run(hub, forever=False)
        for _ in range(2):
            await hub._dispatch({"msg_type": "tap"})
    asyncio.run(go())
    counts = _values(hub, "count")
    assert counts == [0, 1, 2]


def test_touchpad_remote_answers_gestures_with_a_status():
    mod = _load("touchpad_remote")
    hub = mod.ui.serve()
    _fake(hub)
    mod.state.update(track=0, playing=False)

    async def go():
        hub.push_layout = lambda: asyncio.sleep(0)
        await mod.run(hub, forever=False)
        await hub._dispatch({"msg_type": "play_pause", "value": '{"gesture":"doubleTap","x":0.5,"y":0.5}'})
        await hub._dispatch({"msg_type": "skip", "dir": "left", "step": 1})
        await hub._dispatch({"msg_type": "pad", "value": '{"gesture":"ring","step":1,"total":1}'})
        await hub._dispatch({"msg_type": "pad", "value": '{"gesture":"tap","x":0.3,"y":0.6}'})   # no reply
    asyncio.run(go())
    shown = _values(hub, "pad_status")
    assert [s["title"] for s in shown] == ["Blue in Green", "Blue in Green", "So What", "Flamenco Sketches"]
    assert [s["symbol"] for s in shown] == ["play.fill", "pause.fill", "pause.fill", "pause.fill"]
    assert all(0 < s["progress"] <= 1 for s in shown)
    pad = hub.layout["tabs"][0]["children"][0]
    assert set(pad["touchpadConfig"]["events"]) == {"doubleTap", "swipe"}
    assert pad["touchpadConfig"]["events"]["swipe"]["payload"]["dir"] == "{{dir}}"


def test_wheel_dial_keeps_values_and_snaps_tuning_to_a_station():
    mod = _load("wheel_dial")
    hub = mod.ui.serve()
    _fake(hub)
    mod.state.update(volume=35, tune=98.6)

    async def go():
        hub.push_layout = lambda: asyncio.sleep(0)
        await mod.run(hub, forever=False)
        await hub._dispatch({"msg_type": "volume", "value": 60})
        await hub._dispatch({"msg_type": "tune", "value": 100})      # a whole step: the nearest station
        await hub._dispatch({"msg_type": "tune", "value": 99.3})     # a fine step: kept as dialled
    asyncio.run(go())
    assert _values(hub, "volume") == [35]
    assert _values(hub, "tune") == [98.6, 101.1]
    assert mod.state == {"volume": 60.0, "tune": 99.3}
    tune = [c for c in hub.layout["tabs"][0]["children"] if c["id"] == "tune"][0]
    assert tune["style"] == "wheel" and tune["wheelFineStep"] == 0.1 and tune["continuous"] is False


def test_phone_sensors_shows_what_the_phone_publishes():
    mod = _load("phone_sensors")
    hub = mod.ui.serve(name=mod.HUB)
    _fake(hub)
    mod.seen.update(heading=None, battery=None)
    assert [p["sensor"] for p in hub.layout["publishers"]] == ["heading", "device"]
    assert hub.layout["batchPublishers"] is True
    assert hub.layout["background"] == [{"type": "sensors.device", "interval": 60,
                                         "send": {"hub": hub.name, "event": "phone_vitals"}}]

    async def go():
        hub.push_layout = lambda: asyncio.sleep(0)
        await mod.run(hub, forever=False)
        # One batched tick from the phone: both sensors in a single frame.
        await hub.client._dispatch_broadcast({"msg_type": "sensor_batch", "readings": [
            {"msg_type": "sensor", "sensor": "heading", "device": "phone", "value": 271.4},
            {"msg_type": "sensor", "sensor": "device", "device": "phone", "value": 80, "battery": 80}]})
    asyncio.run(go())
    assert mod.seen == {"heading": 271.4, "battery": 80}
    assert _values(hub, "heading") == [271] and _values(hub, "battery") == [80]


def test_music_folder_serves_the_folder_and_its_layout_is_clean(tmp_path, capsys):
    import wave
    for name in ("b.wav", "a.wav"):
        with wave.open(str(tmp_path / name), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(bytes(1600))
    mod = _load("music_folder")
    hub = mod.ui.serve(name=mod.HUB)
    _fake(hub)
    assert hub.layout["audio"]["hub"] == mod.HUB == hub.name
    assert [f for f in hub.validate() if f["severity"] == "error" or f["kind"] == "bad_audio"] == []

    async def go():
        hub.push_layout = lambda: asyncio.sleep(0)
        player = await mod.run(hub, tmp_path, forever=False)
        assert [t.item["title"] for t in player.library.tracks] == ["a", "b"]
        st = await hub.client.dispatch_request("audio_command", {"verb": "hello"}, {}, sealed=False)
        assert st["item"]["title"] == "a" and st["queue"]["count"] == 2
        r = await hub.client.dispatch_request(
            "audio_read", {"item": "t-0", "offset": 0, "length": 64}, {}, sealed=False)
        assert r["total"] == (tmp_path / "a.wav").stat().st_size and "error" not in r
    asyncio.run(go())
    assert "2 tracks" in capsys.readouterr().out
    assert mod.main(["--lan", str(tmp_path / "missing")]) == 1


def test_live_tab_adds_pushes_removes():
    mod = _load("live_tab")
    hub = mod.ui.serve()
    _fake(hub)
    before = [t.get("id") for t in hub.layout["tabs"]]

    async def go():
        hub.push_layout = lambda: asyncio.sleep(0)
        await mod.run(hub, seconds=0)
    asyncio.run(go())
    assert _values(hub, "temp") == [18, 21, 24]
    assert [t.get("id") for t in hub.layout["tabs"]] == before


def test_island_drives_activity():
    mod = _load("island")
    hub = mod.ui.serve()
    _fake(hub)
    seen = []

    async def rec(name):
        async def f(*a, **kw):
            seen.append(name)
            return {}
        return f

    async def go():
        hub.push_layout = lambda: asyncio.sleep(0)
        for name in ("start_activity", "update_activity", "end_activity"):
            setattr(hub.surfaces, name, await rec(name))
        await mod.run(hub, pause=0)
    asyncio.run(go())
    assert seen == ["start_activity"] + ["update_activity"] * 3 + ["end_activity"]
    assert _values(hub, "temp") == [20, 35, 60, 85]


def test_notification_sends():
    mod = _load("notification")
    hub = mod.ui.serve()
    calls = _fake(hub)
    asyncio.run(mod.run(hub, wait=0))
    (name, args, kw), = calls
    assert args == ("Hello from Python", "Tap Reply to answer")
    assert kw["actions"][0]["id"] == "demo.reply"


def test_pager_pages_and_returns_decision(tmp_path):
    mod = _load("pager")
    hub = Hub(mod.build_pager_layout())
    calls = _fake(hub)
    captured = []

    class Capture(mod.AgentPager):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            captured.append(self)
    mod.AgentPager = Capture

    async def go():
        task = asyncio.ensure_future(mod.run(
            hub, store_path=tmp_path / "p.json", refresh_interval=None))
        for _ in range(100):
            await asyncio.sleep(0.01)
            if calls and captured and captured[0]._active:
                break
        nonce = next(iter(captured[0]._active))
        captured[0].decide(nonce, "approve")
        return await task
    out = asyncio.run(go())
    assert out in ("allow", "deny")
    assert calls and calls[0][0] == "notify"


@pytest.mark.parametrize("name", NAMES)
def test_runs_and_prints_add_hub_hint(name, tmp_path):
    r = subprocess.run([sys.executable, str(EX / f"{name}.py")], cwd=tmp_path,
                       capture_output=True, text=True, timeout=60,
                       env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(EX.parent)})
    assert "Add Hub" in r.stdout, r.stderr
