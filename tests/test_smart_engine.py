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


MIXED = '''
from carterkit import Layout

layout = Layout("Mixed")
fast = layout.ui.statTile("Fast", value=0, keep=True)
plus = layout.ui.button("Plus", does=fast.add(1))
slow = layout.ui.statTile("Slow", value=0)
go = layout.ui.button("Go")


@go.on
def bump():
    slow.value = slow.value + 1
'''


def _mixed(tmp_path):
    p = tmp_path / "mixed.py"
    p.write_text(MIXED)
    return str(p)


def _session_run(layout):
    async def go_():
        link = RecordingLink()
        s = Session(MIXED, link, layout=layout).start()
        assert link.of("layout")                          # announced at once, no file reads
        await s.handle({"t": "event", "frame": {"msg_type": "go", "value": ""}})
        await s.handle({"t": "event", "frame": {"msg_type": "plus", "value": ""}})
        await asyncio.sleep(0.1)
        await s.stop()
        assert not link.of("call")
        return link.of("layout")[0]["layout"], link.frames("state")
    return asyncio.run(asyncio.wait_for(go_(), 20))


def test_the_plan_is_read_from_the_built_layout(tmp_path):
    from carterkit import project
    built = project.layout_of(_mixed(tmp_path))
    layout, frames = _session_run(built)
    assert layout["tabs"] == built["tabs"]
    assert any("slow" in str(f) for f in frames)
    assert not any("fast" in str(f) for f in frames)


def test_stripped_wiring_means_the_app_runs_it(tmp_path):
    import json
    from carterkit import project
    plain = Script(MIXED).namespace["layout"].to_dict()           # everything wired for logic
    by_id = {c["id"]: c for c in plain["tabs"][0]["children"]}
    for cid in ("fast", "plus"):
        by_id[cid].pop("sync", None)
        by_id[cid].pop("action", None)
    layout, frames = _session_run(json.loads(json.dumps(plain)))
    assert not [c for c in layout["tabs"][0]["children"] if c["id"] == "fast" and "meshsocket" in str(c)]
    assert any("slow" in str(f) for f in frames)
    assert not any("fast" in str(f) for f in frames)           # treated as app: logic never writes it


def test_no_built_layout_means_everything_runs_as_logic(tmp_path):
    async def go_():
        link = RecordingLink()
        s = Session(MIXED, link).start()
        await asyncio.sleep(0.1)
        await s.stop()
        return link.of("layout")[0]["layout"]

    layout = asyncio.run(asyncio.wait_for(go_(), 20))
    assert all(c.get("sync") for c in layout["tabs"][0]["children"] if c["id"] in ("fast", "slow"))


@needs_new_engine
def test_engine_runs_a_package_with_one_fast_and_one_logic_control(tmp_path):
    path = _mixed(tmp_path)

    async def engine():
        async with phone.PhoneRun(path, engine=ENGINE) as r:
            by_id = {c["id"]: c for c in r.layout["tabs"][0]["children"]}
            assert not [x for x in by_id["fast"].get("sync", []) if x.get("method") == "meshsocket"]
            for _ in range(2):
                await r.event({"msg_type": "go", "value": ""})
                await r.event({"msg_type": "plus", "value": ""})
                await asyncio.sleep(0.1)
            assert not r.errors, r.errors
            return r.frames("state")

    frames = asyncio.run(asyncio.wait_for(engine(), 60))
    text = [str(f) for f in frames]
    assert any("slow" in t for t in text)
    assert not any("fast" in t for t in text)          # the app counts it; logic never writes it


@needs_new_engine
def test_engine_checks_and_reads_the_web_host_the_same(tmp_path):
    src = ("from carterkit import Layout\nlayout = Layout('W')\n"
           "g = layout.ui.gauge('G', value=0, source=layout.web('https://Api.Example.com:8443/x?y=1', path='a'))\n"
           "b = layout.ui.button('B')\nc = layout.ui.statTile('C', value=0)\n"
           "try:\n    layout.web('https://[::1]:8080/x', path='a')\n    bad = 'none'\n"
           "except Exception as e:\n    bad = str(e)\n"
           "c2 = layout.ui.label('L', value=bad + '|' + ','.join(layout.hosts))\n\n\n"
           "@b.on\ndef go():\n    c.value = 1\n")
    p = tmp_path / "w.py"
    p.write_text(src)

    async def engine():
        async with phone.PhoneRun(str(p), engine=ENGINE) as r:
            await asyncio.sleep(0.1)
            assert not r.errors, r.errors
            return r.layout

    lay = asyncio.run(asyncio.wait_for(engine(), 60))
    by_id = {c["id"]: c for c in lay["tabs"][0]["children"]}
    assert by_id["g"]["sync"][0]["method"] == "http"
    ns = {"__file__": str(p)}
    exec(compile(src, str(p), "exec"), ns)
    assert by_id["l"]["defaultValue"] == ns["bad"] + "|api.example.com"
    assert "IPv6" in ns["bad"]


# ---- M3: --use on a button the app runs by itself ------------------------------------------------
def test_sent_by_says_an_app_button_runs_in_the_app():
    from carterkit import smart_static
    from carterkit.hubcore import HubError
    layout = Layout_counter()
    doc = layout.to_dict(smart_static.planned(layout))
    with pytest.raises(HubError) as e:
        phone._Index(doc).sent_by("button_1")
    assert "runs in the app by itself" in str(e.value) and "no action binding" not in str(e.value)


def Layout_counter():
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "examples", "start", "counter.py")
    ns = {"__file__": path, "__name__": "counter"}
    exec(compile(open(path).read(), path, "exec"), ns)
    return ns["layout"]


@needs_new_engine
@pytest.mark.parametrize("name", ["counter", "mixed"])
def test_run_phone_use_on_an_app_button_says_phone_runs_only_layout_logic(tmp_path, capsys, name):
    import os
    from carterkit import cli
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "examples", "start", "counter.py")
    if name == "mixed":
        path = str(tmp_path / "mixed.py")
        with open(path, "w") as f:
            f.write("from carterkit import Layout\nlayout = Layout('Mixed')\n"
                    "count = layout.ui.statTile('Count', value=0, keep=True)\n"
                    "plus = layout.ui.button('+1', does=count.add(1))\nslow = layout.ui.statTile('Slow', value=0)\n"
                    "go = layout.ui.button('Go')\n\n\n@go.on\ndef went():\n    slow.value += 1\n")
    rc = cli.main(["run", "--phone", path, "--use", "button_1", "--seconds", "0.3"])
    out = capsys.readouterr().out
    assert rc == 2 and "'+1' runs in the app by itself" in out and "--phone runs only layout logic" in out, out
    assert "no action binding" not in out


@needs_new_engine
def test_use_names_the_control_by_its_label(tmp_path):
    p = tmp_path / "paren.py"
    p.write_text("from carterkit import Layout\nlayout = Layout('P')\n"
                 "count = layout.ui.statTile('Count', value=0, keep=True)\n"
                 "plus = layout.ui.button('Add (one)', id='plus', does=count.add(1))\n"
                 "go = layout.ui.button('Go')\n\n\n@go.on\ndef went():\n    pass\n")

    async def go():
        async with phone.PhoneRun(str(p), engine=ENGINE) as r:
            with pytest.raises(phone.PhoneError) as e:
                await r.use("plus")
            return str(e.value)

    text = asyncio.run(asyncio.wait_for(go(), 60))
    assert text.startswith("'Add (one)' runs in the app by itself: ") and "--phone runs only layout logic" in text


def test_the_engine_is_never_handed_a_carterkit_from_the_project_folder(tmp_path):
    (tmp_path / "carterkit").mkdir()
    (tmp_path / "carterkit" / "__init__.py").write_text("X = 1\n")
    (tmp_path / "helper.py").write_text("Y = 1\n")
    assert phone.own_modules(str(tmp_path)) == ["helper"]
