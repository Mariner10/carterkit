"""hub.on_wake: the app runs a script in the background while its layout is closed."""
import asyncio
import json

import pytest

from carterkit import Session, phone, project
from carterkit.script import RecordingLink

SCRIPT = '''
from carterkit.layout import Layout

with Layout("Today", id="today", cols=1, rows=1) as ui:
    out = ui.label("out", text="0", listen="out")

async def run(hub):
    await out.push(await hub.store.get("woken", 0))

    @hub.on_wake
    async def _(reason):
        await hub.store.set("woken", await hub.store.get("woken", 0) + 1)
        await hub.store.set("reason", reason)

    @hub.on_wake
    def broken(reason):
        raise ValueError("oops")
'''


def test_wake_runs_the_handlers_and_says_when_they_are_done():
    async def go():
        link = RecordingLink(errors=True)
        s = Session(SCRIPT, link).start()
        await s.finished.wait()
        await s.handle({"t": "wake", "reason": "refresh", "id": 7})
        assert link.of("result")[-1] == {"t": "result", "id": 7, "value": {"handlers": 2}}
        assert link.stored == {"woken": 1, "reason": "refresh"}
        assert [m["where"] for m in link.of("error")] == ["wake"]        # the broken one is reported, the other ran
        await s.stop()
    asyncio.run(go())


def test_the_same_in_the_engine_and_wake_is_checked(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "main.py").write_text(SCRIPT)
    toml = '[package]\nid = "net.example.today"\nname = "Today"\nversion = "1.0.0"\n[script]\nwake = ["%s"]\n'
    (root / "carter.toml").write_text(toml % "at-noon")
    assert any(f["where"] == "script.wake" and "refresh" in f["detail"] for f in project.check(str(root)))
    (root / "carter.toml").write_text(toml % "refresh")
    assert not [f for f in project.check(str(root)) if f["severity"] == "error"]
    from carterkit import bundle
    manifest = json.loads(dict(bundle.read_zip(project.build_bytes(str(root)))[0])["carter.json"])
    assert manifest["project"]["script"]["wake"] == ["refresh"]
    if not phone.find_engine():
        pytest.skip("no MicroPython engine (CARTERKIT_MICROPYTHON)")

    async def go():
        async with phone.PhoneRun(str(root), store_path=str(tmp_path / "s.json")) as r:
            first = await r.wake()
            second = await r.wake()
            return first, second, json.loads((tmp_path / "s.json").read_text())
    first, second, stored = asyncio.run(go())
    assert first == second == {"handlers": 2} and stored == {"woken": 2, "reason": "refresh"}


def test_a_hub_runs_the_same_handlers_when_a_sleeping_phone_says_it_woke():
    """The layout's `background` refresh entry names the message; `on_wake` answers it."""
    from carterkit.layout import Layout
    from carterkit.script import LinkHub

    async def go():
        with Layout("Hall", id="hall", cols=1, rows=1) as ui:
            ui.label("temp", listen="temp")
        ui.layout["background"] = [{"type": "refresh", "send": {"hub": "pi", "event": "phone_awake"}},
                                   {"type": "location.visits", "send": {"hub": "pi", "event": "visit"}}]
        hub = LinkHub(ui, RecordingLink())
        seen = []

        @hub.on_wake
        async def _(reason):
            seen.append(reason)
            await hub.push("temp", 21.5)

        await hub.handle({"t": "event", "routed": "phone_awake", "frame": {"reason": "refresh"}, "id": 1})
        await hub.handle({"t": "event", "frame": {"msg_type": "phone_awake"}})          # also as a broadcast
        await hub.handle({"t": "event", "routed": "visit", "frame": {"place": "home"}})  # another entry: not a wake
        assert seen == ["refresh", "refresh"] and hub.link.frames()[-1]["temp"] == 21.5
        assert hub.link.of("result")[-1]["value"] == {"ok": True, "handlers": 1}
    asyncio.run(go())
