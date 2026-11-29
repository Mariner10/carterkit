"""A file with a smart Layout and no run(hub) runs through script.Session, on CPython and in the engine."""
import asyncio

import pytest

from carterkit import phone
from carterkit.script import RecordingLink, Script, ScriptError, Session, find_layout

WATER = '''
from carterkit.smart import Layout

layout = Layout("Water")
glasses = layout.ui.statTile("Glasses today", value=0)
plus = layout.ui.button("+1")


@plus.on
def add():
    glasses.value = glasses.value + 1
'''

ENGINE = phone.find_engine()
needs_engine = pytest.mark.skipif(
    not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")


def _engine_has_smart():
    """The frozen modules' names are in the binary; an engine built before they moved to CORE lacks them."""
    if not ENGINE:
        return False
    with open(ENGINE, "rb") as f:
        return b"smart_run" in f.read()


needs_new_engine = pytest.mark.skipif(
    not ENGINE or not _engine_has_smart(),
    reason="the MicroPython engine in CARTERKIT_MICROPYTHON predates the smart modules; "
           "rebuild it with scripts/phone_engine/build-engine.sh")



def test_session_runs_smart_layout():
    async def go():
        link = RecordingLink()
        s = Session(WATER, link).start()
        await asyncio.sleep(0.05)
        assert link.of("layout")[0]["layout"]["name"] == "Water"
        before = len(link.frames("state"))
        btn = s.script.namespace["plus"]
        await s.handle({"t": "event", "frame": {"msg_type": btn.id, "value": ""}})
        await asyncio.sleep(0.05)
        assert len(link.frames("state")) == before + 1
        await s.stop()
        assert not link.of("error")
    asyncio.run(asyncio.wait_for(go(), 10))


def test_smart_layout_with_run_is_refused():
    with pytest.raises(ScriptError, match="needs no run"):
        Script(WATER + "\nasync def run(hub):\n    pass\n")


def test_old_and_smart_layout_together_are_refused():
    with pytest.raises(ScriptError, match="keep one"):
        Script(WATER + "\nfrom carterkit.layout import Layout as Old\nwith Old('x') as ui:\n    pass\n")


def test_stop_detaches_so_a_restart_works():
    async def go():
        link = RecordingLink()
        s = Session(WATER, link).start()
        await asyncio.sleep(0.05)
        layout = s.script.ui
        await s.stop()
        from carterkit import smart_run
        from carterkit.script import LinkHub
        hub = LinkHub(layout.to_dict(), RecordingLink())
        await smart_run.attach(layout, hub)          # would raise or orphan if stop had not detached
        await smart_run.detach(layout)
    asyncio.run(asyncio.wait_for(go(), 10))


def test_project_layout_of_a_smart_file(tmp_path):
    from carterkit import project
    (tmp_path / "main.py").write_text(WATER)
    raw = project._run_layout_py(str(tmp_path), "main.py", as_main=False)
    import json
    assert json.loads(raw)["name"] == "Water"


@needs_new_engine
def test_engine_matches_cpython(tmp_path):
    p = tmp_path / "main.py"
    p.write_text(WATER)
    plus = Script(WATER).namespace["plus"].id

    async def cpython():
        link = RecordingLink()
        s = Session(WATER, link).start()
        await asyncio.sleep(0.05)
        for _ in range(2):
            await s.handle({"t": "event", "frame": {"msg_type": plus, "value": ""}})
            await asyncio.sleep(0.05)
        await s.stop()
        return link.frames("state")

    async def engine():
        async with phone.PhoneRun(str(p), engine=ENGINE) as r:
            for _ in range(2):
                await r.event({"msg_type": plus, "value": ""})
                await asyncio.sleep(0.05)
            assert not r.errors, r.errors
            return r.frames("state")

    want = asyncio.run(asyncio.wait_for(cpython(), 20))
    got = asyncio.run(asyncio.wait_for(engine(), 60))
    assert len(want) >= 3
    assert got == want
