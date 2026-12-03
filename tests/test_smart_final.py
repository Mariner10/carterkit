"""Final whole-branch review fixes (phase 1)."""
import ast
import asyncio
import os
import pathlib

import pytest

from carterkit import smart_run
from carterkit.script import LinkHub, RecordingLink
from carterkit.smart import Layout, LayoutError

ROOT = pathlib.Path(__file__).resolve().parents[1]


# ---- 1: the old builder's keywords and `with Layout(...)` -------------------------------------
def test_old_builder_keywords_say_where_it_went():
    for kw in ({"cols": 4}, {"rows": 6}, {"accent": "#FF0000"}, {"connection": "x"}):
        with pytest.raises(LayoutError, match=r"this is the new Layout; the builder you used is now "
                                              r"carterkit.layout.Layout \(from carterkit.layout import Layout\)"):
            Layout("T", **kw)


def test_with_layout_says_where_the_old_builder_went():
    with pytest.raises(LayoutError, match="carterkit.layout.Layout"):
        with Layout("T"):
            pass


# ---- 2 and 3: groups ---------------------------------------------------------------------------
def test_with_group_puts_controls_in_the_group():
    layout = Layout("T")
    with layout.ui.group("Weather") as g:
        t = layout.ui.statTile("Now", value=1)
    d = layout.to_dict()
    kids = d["tabs"][0]["children"]
    assert len(kids) == 1 and kids[0]["type"] == "group"
    assert [c["id"] for c in kids[0]["children"]] == [t.id]
    assert layout._open == []
    assert g.id == kids[0]["id"]


def test_group_grows_to_its_contents():
    layout = Layout("T")
    with layout.ui.group("Weather"):
        for n in "abc":
            layout.ui.statTile(n, value=1)
    g = layout.to_dict()["tabs"][0]["children"][0]
    assert g["span"][0] == 7 and g["grid"]["rows"] == 6      # six rows of controls plus the title row
    layout.ui.divider("After")               # flows below the grown group, no overlap
    assert layout.to_dict()["tabs"][0]["children"][1]["position"][0] >= 7


def test_group_with_rows_refuses_contents_that_do_not_fit():
    layout = Layout("T")
    with pytest.raises(LayoutError) as e:
        with layout.ui.group("Weather", rows=4, columns=2):
            for n in "abcdef":
                layout.ui.statTile(n, value=1)
    msg = str(e.value)
    assert 'group "Weather"' in msg and "rows=" in msg and "columns=" in msg


# ---- 10: web ---------------------------------------------------------------------------------
def test_web_takes_one_host_as_text():
    assert Layout("T", hosts="api.example.com").hosts == ("api.example.com",)
    assert Layout("T", hosts=["a.example", "*.b.example"]).hosts == ("a.example", "*.b.example")


def test_web_refuses_what_is_not_a_host():
    for bad in ("https://api.example.com/x", "api example", "", ["ok.example", "a/b"], 5):
        with pytest.raises(LayoutError, match=r'hosts=\["host"\]'):
            Layout("T", hosts=bad)


# ---- 13: hyphens in ids --------------------------------------------------------------------
def test_explicit_id_may_have_hyphens():
    ui = Layout("T").ui
    assert ui.toggle("A", id="sd-sky").id == "sd-sky"
    with pytest.raises(LayoutError, match="letters, digits"):
        ui.toggle("B", id="a.b")
    assert ui.toggle("Sd-sky").id == "sd_sky"          # generated ids stay as they were


# ---- 14: theme appearance as the JSON object ---------------------------------------------
def test_theme_appearance_object_form():
    layout = Layout("T")
    layout.theme(appearance={"colorScheme": "dark", "showHeader": False})
    assert layout.to_dict()["appearance"] == {"colorScheme": "dark", "showHeader": False}
    with pytest.raises(LayoutError, match="'system', 'dark' or 'light'"):
        Layout("T").theme(appearance={"colorScheme": "blue"})
    with pytest.raises(LayoutError, match="appearance"):
        Layout("T").theme(appearance=3)


# ---- minors: keep without value, label type ---------------------------------------------
def test_keep_needs_a_value_like_daily():
    with pytest.raises(LayoutError, match="keep needs a value to go back to: pass value="):
        Layout("T").ui.toggle("A", keep=True)


def test_label_must_be_text():
    with pytest.raises(LayoutError, match="label"):
        Layout("T").ui.toggle(5)


# ---- 4: live reload takes everything it put on the hub off again --------------------------------
def feed_layout():
    layout = Layout("Weather")
    g = layout.ui.gauge("Temp", value=0)
    s = layout.ui.statTile("Shared", value=0, shared=True)

    @layout.feed("https://api.open-meteo.com/v1/forecast?x=1", every=600, into=g)
    def temp(raw):
        return raw["t"]

    @layout.every(60)
    def tick():
        pass

    @layout.daily("07:30")
    def morning():
        pass

    @layout.on_day
    def newday(clock):
        pass

    @layout.on_wake
    def woke(reason):
        pass

    @layout.sensor("heading")
    def heading(reading):
        pass
    return layout


def mine(hub):
    """The wake handlers the layout added (the hub's own feed refresh is not one of them)."""
    return [f for f in hub._wake_handlers if f != hub._refresh_feeds]


def run(coro):
    async def bounded():
        await asyncio.wait_for(coro, 5)
    asyncio.run(bounded())


def test_reload_with_a_feed_does_not_raise_and_leaves_nothing_behind():
    async def go():
        link = RecordingLink()
        a = feed_layout()
        hub = LinkHub(a.to_dict(), link, fetch_hosts=["api.open-meteo.com"])
        await smart_run.attach(a, hub)
        assert hub._timers() and hub.feeds
        await smart_run.detach(a)
        assert hub._timers() == [] and hub.feeds == {}
        assert not mine(hub) and not any(hub._sensor_handlers.values())
        assert hub.shared._changed == []
        hub.reset_handlers()
        b = feed_layout()
        await smart_run.attach(b, hub)          # used to raise "there is already a feed named"
        assert list(hub.feeds) == ["feed_temp"]
        await smart_run.detach(b)
        await hub.close()
    run(go())


def test_attach_twice_without_detach_does_not_orphan():
    async def go():
        link = RecordingLink()
        a = feed_layout()
        hub = LinkHub(a.to_dict(), link, fetch_hosts=["api.open-meteo.com"])
        await smart_run.attach(a, hub)
        n = len(hub._timers())
        await smart_run.attach(a, hub)
        assert len(hub._timers()) == n and len(mine(hub)) == 1
        await smart_run.detach(a)
        assert hub._timers() == [] and not mine(hub) and hub.shared._changed == []
        await hub.close()
    run(go())


# ---- 11: one failing step does not strand the others ---------------------------------------
def kept_and_shared():
    layout = Layout("T")
    k = layout.ui.statTile("Kept", value=0, keep=True)
    s = layout.ui.statTile("Shared", value=0, shared=True)
    b = layout.ui.button("Go")

    @b.on
    def go():
        k.value = 1
        s.value = 2
    return layout, k, s, b


async def settle(turns=80):
    for _ in range(turns):
        await asyncio.sleep(0)


def test_failing_keep_save_does_not_stop_shared_values(monkeypatch, caplog):
    from carterkit.hubcore import Store
    monkeypatch.setattr(smart_run, "RETRY", ())              # this test is about one-shot behaviour: a failed step is retried by the next change
    real = Store.set
    fail = {"on": True}

    async def flaky(self, key, value):
        if fail["on"] and str(key).startswith("keep."):
            raise RuntimeError("disk full")
        return await real(self, key, value)
    monkeypatch.setattr(Store, "set", flaky)

    async def go():
        layout, k, s, b = kept_and_shared()
        hub = LinkHub(layout.to_dict(), RecordingLink(errors=True))
        await smart_run.attach(layout, hub)
        await hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}})
        await settle()
        assert hub.shared.get(s.id) == 2                     # still went out
        assert layout._runtime.dirty == {k.id}               # the keep save is put back, not lost
        fail["on"] = False
        s.value = 3                                          # the next change retries it
        await settle()
        assert layout._runtime.dirty == set()
        assert (await hub.store.get("keep." + k.id))["v"] == 1
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_failing_broadcast_puts_the_frame_back_and_the_rest_goes_on(monkeypatch):
    monkeypatch.setattr(smart_run, "RETRY", ())              # this test is about one-shot behaviour: a failed step is retried by the next change
    async def go():
        layout, k, s, b = kept_and_shared()
        hub = LinkHub(layout.to_dict(), RecordingLink(errors=True))
        await smart_run.attach(layout, hub)
        real = hub.broadcast
        fail = {"on": True}

        async def flaky(msg_type, data):
            if fail["on"]:
                raise RuntimeError("link down")
            return await real(msg_type, data)
        hub.broadcast = flaky
        await hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}})
        await settle()
        assert hub.shared.get(s.id) == 2 and (await hub.store.get("keep." + k.id))["v"] == 1
        assert layout._runtime.pending == {k.id: 1, s.id: 2}
        fail["on"] = False
        k.value = 5
        await settle()
        assert {k.id: 5, s.id: 2}.items() <= hub.link.frames("state")[-1].items()
        await smart_run.detach(layout)
        await hub.close()
    run(go())


# ---- 5: pyright over the start examples -----------------------------------------------------
def test_pyright_is_clean_on_the_start_examples(tmp_path):
    import json
    import shutil
    import subprocess
    import sys
    exe = shutil.which("pyright") or str(pathlib.Path(sys.executable).parent / "pyright")
    if not pathlib.Path(exe).exists():
        pytest.skip("pyright is not installed")
    (tmp_path / "pyrightconfig.json").write_text(json.dumps(
        {"extraPaths": [str(ROOT)], "reportMissingModuleSource": "none", "pythonVersion": "3.10"}))
    names = []
    for src in sorted((ROOT / "examples" / "start").glob("*.py")):
        (tmp_path / src.name).write_text(src.read_text())
        names.append(src.name)
    assert names
    r = subprocess.run([exe, "--outputjson"] + names, cwd=tmp_path, capture_output=True, text=True)
    errs = [d for d in json.loads(r.stdout)["generalDiagnostics"] if d["severity"] == "error"]
    assert errs == [], errs


# ---- 7: the history group is not flat ---------------------------------------------------------
def test_chart_has_no_history_keywords_but_keeps_history():
    from carterkit.smart_kinds import KINDS
    tree = ast.parse((ROOT / "carterkit" / "smart_ui.pyi").read_text())
    ui = next(c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "UI")
    chart = next(f for f in ui.body if isinstance(f, ast.FunctionDef) and f.name == "chart")
    kws = {a.arg for a in chart.args.kwonlyargs}
    assert "history" in kws and not ({"series", "limit", "default", "hub", "ranges"} & kws)
    assert "history" not in KINDS["chart"]["fold"].values()
    assert not [k for k, v in KINDS.items() if "history" in v["fold"].values()]


def test_shared_hover_says_the_app_part_is_not_there_yet():
    text = (ROOT / "carterkit" / "smart_ui.pyi").read_text()
    assert "Sharing between phones needs the app's part, which is not in the app yet" in text
    assert "letters, digits, _ and -" in text


# ---- 8: feed keyword typos --------------------------------------------------------------------
def test_feed_keyword_typo_names_the_valid_ones():
    layout = Layout("T")
    with pytest.raises(LayoutError) as e:
        layout.feed("https://api.example.com/x", evry=60)
    msg = str(e.value)
    assert "'evry'" in msg and all(k in msg for k in ("every", "name", "text", "headers", "empty", "into"))
    layout.feed("https://api.example.com/x", every=60, name="x", text=True, headers={}, empty={})


# ---- 9: a sensor handler makes the layout publish the sensor --------------------------------------
def test_sensor_decorator_adds_the_publisher():
    layout = Layout("T")
    layout.ui.compass("Heading", value=0)

    @layout.sensor("heading")
    def on_heading(reading):
        pass

    @layout.sensor("heading")
    def again(reading):
        pass

    layout.sensor("device")(lambda r: None)
    assert layout.to_dict()["publishers"] == [{"sensor": "heading"}, {"sensor": "device"}]
    with pytest.raises(LayoutError, match="heading, motion, barometer, device, audio, location"):
        layout.sensor("compas")


def test_sensor_layout_builds_clean_and_the_hub_finds_the_publisher(caplog):
    layout = Layout("T")
    layout.ui.compass("Heading", value=0)
    layout.sensor("heading")(lambda r: None)

    async def go():
        hub = LinkHub(layout.to_dict(), RecordingLink())
        await smart_run.attach(layout, hub)
        await smart_run.detach(layout)
        await hub.close()
    run(go())
    assert "does not publish it" not in caplog.text


def test_share_page_matches_the_code_on_limits_and_lost_presses():
    page = (ROOT / "docs" / "start" / "share-it-with-someone.md").read_text()
    assert "give each person their own value" not in page
    assert "refused when you set it" not in page
    assert "48 KB" in page and "put back" in page


# ---- minors ------------------------------------------------------------------------------------
def test_wake_of_a_smart_layout_without_on_wake_does_not_stall():
    import asyncio
    import time
    from carterkit.script import RecordingLink, Session
    src = open(ROOT / "examples" / "start" / "counter.py").read()

    async def go():
        link = RecordingLink()
        s = Session(src, link).start()
        await asyncio.sleep(0.05)
        t0 = time.monotonic()
        await s.handle({"t": "wake", "reason": "refresh", "id": 1})
        took = time.monotonic() - t0
        await s.stop()
        return took, link
    took, link = asyncio.run(asyncio.wait_for(go(), 10))
    assert took < 1.0, took
    assert {"t": "result", "id": 1, "value": {"handlers": 0}} in link.posted


def test_fetch_refusal_in_a_smart_layout_names_layout_web():
    import asyncio
    from carterkit.script import LinkHub, RecordingLink
    from carterkit import smart_run

    async def go():
        layout = Layout("T")
        hub = LinkHub(layout.to_dict(), RecordingLink(), fetch_hosts=["ok.test"])
        await smart_run.attach(layout, hub)
        try:
            await layout.fetch("https://other.test/x")
        except Exception as e:
            return str(e)
        finally:
            await smart_run.detach(layout)
    msg = asyncio.run(asyncio.wait_for(go(), 10))
    assert 'Layout(hosts=["other.test"])' in msg and "carter.toml" not in msg


def test_single_file_hub_check_loads_a_sibling_module_but_a_build_never_does(tmp_path):
    from carterkit import project
    (tmp_path / "helper.py").write_text("open(%r, 'w').write('ran')\n" % str(tmp_path / "marker"))
    f = tmp_path / "one.py"
    f.write_text("import helper\nfrom carterkit import Layout\nlayout = Layout('One')\n")
    with pytest.raises(project.ProjectError):
        project.build(str(f), str(tmp_path / "x.carter"))
    assert not (tmp_path / "marker").exists()
    found = project.check(str(f))            # a plain check runs no hub file: it says how to
    assert [x["severity"] for x in found] == ["info"] and "check --hub one.py" in found[0]["detail"]
    assert not (tmp_path / "marker").exists()
    found = project.check(str(f), hub=True)  # asked for: the author's own program, loaded as `carterkit run` does
    assert [x["severity"] for x in found] == ["info"] and "helper" in found[0]["detail"]
    assert (tmp_path / "marker").exists()


# ---- 6: hover text on the hand-written names -----------------------------------------------------
def _public_members():
    import ast
    out = []
    for fname, classes in (("smart.py", ("Layout", "Tab")), ("smart_ui.py", ("Group", "Control", "UI"))):
        tree = ast.parse((ROOT / "carterkit" / fname).read_text())
        for cls in [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name in classes]:
            out.append((cls.name, "(class)", cls, cls))
            for node in cls.body:
                setter = any(isinstance(d, ast.Attribute) and d.attr == "setter" for d in getattr(node, "decorator_list", []))
                if isinstance(node, ast.FunctionDef) and not setter and (not node.name.startswith("_") or (node.name == "__init__" and cls.name == "Layout")):
                    out.append((cls.name, node.name, node, cls))
    return out


def test_every_public_member_has_a_docstring_and_annotated_parameters():
    import ast
    bad = []
    for cname, name, node, cls in _public_members():
        doc = ast.get_docstring(node) or ""
        if not doc.strip() and name != "__init__":
            bad.append("%s.%s has no docstring" % (cname, name))
        if isinstance(node, ast.FunctionDef):
            a = node.args
            for arg in a.posonlyargs + a.args + a.kwonlyargs + [x for x in (a.vararg, a.kwarg) if x]:
                if arg.arg not in ("self", "cls") and arg.annotation is None:
                    bad.append("%s.%s: parameter %s has no annotation" % (cname, name, arg.arg))
            if name == "__init__":                    # the class docstring carries the Args
                cdoc = ast.get_docstring(cls) or ""
                for arg in a.args + a.kwonlyargs:
                    if arg.arg != "self" and (arg.arg + ":") not in cdoc:
                        bad.append("%s class docstring does not say what %s is" % (cname, arg.arg))
    assert not bad, bad
