"""does= / source=: the closed set, and where each control runs."""
import pytest

from carterkit import smart_static
from carterkit.smart import Layout, LayoutError


def build(tmp_path, body, name="lay.py"):
    p = tmp_path / name
    p.write_text("from carterkit import Layout\nlayout = Layout('T')\n" + body)
    ns = {"__file__": str(p)}
    exec(compile(p.read_text(), str(p), "exec"), ns)
    ns["plan"] = lambda: ns["layout"].plan(used=smart_static.check(ns["layout"]))
    return ns


def test_actions_describe():
    l = Layout("T")
    c = l.ui.statTile("Glasses", value=0)
    t = l.ui.toggle("Lamp", value=False)
    assert "Glasses" in c.add(2).describe() and "2" in c.add(2).describe()
    assert "Glasses" in c.sub(3).describe() and "3" in c.sub(3).describe()
    assert "Glasses" in c.set(5).describe() and "5" in c.set(5).describe()
    assert "Lamp" in t.toggle().describe()


def test_does_must_be_an_action():
    l = Layout("T")
    for bad in (lambda: 1, "add"):
        with pytest.raises(LayoutError) as e:
            l.ui.button("Go", does=bad)
        assert "add, sub, set, toggle" in str(e.value)


def test_does_on_display_control_refused():
    l = Layout("T")
    c = l.ui.statTile("S", value=0)
    with pytest.raises(LayoutError, match="only shows a value"):
        l.ui.statTile("U", value=0, does=c.add(1))


def test_add_only_on_numbers_toggle_only_on_bool():
    l = Layout("T")
    t = l.ui.toggle("Lamp", value=False)
    n = l.ui.statTile("N", value=0)
    with pytest.raises(LayoutError):
        t.add(1)
    with pytest.raises(LayoutError):
        n.toggle()
    with pytest.raises(LayoutError):
        n.set("x")


def test_source_closed_set():
    l = Layout("T")
    with pytest.raises(LayoutError):
        l.ui.gauge("G", value=0, source=lambda: 1)
    with pytest.raises(LayoutError):
        l.web("https://a.example/x", path="a", every=5)
    s = l.web("https://a.example/x", path="a.b")
    assert l.ui.gauge("G", value=0, source=s)


def test_plan_fast_path(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\n")
    p = ns["plan"]()
    assert p["c"]["runs"] == "app" and p["plus"]["runs"] == "app"


def test_plan_handler_reads_it(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\n"
                         "@layout.every(60)\ndef tick():\n    print(c.value)\n")
    p = ns["plan"]()
    assert p["c"]["runs"] == "logic" and "tick" in p["c"]["why"]
    assert p["plus"]["runs"] == "logic" and "needs layout logic" in p["plus"]["why"]
    assert ns["b"]._does[0].fast(ns["b"], p) is None


def test_plan_not_kept(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0)\nb = layout.ui.button('Plus', does=c.add(1))\n")
    p = ns["plan"]()
    assert p["c"]["runs"] == "logic" and "add keep=True" in p["c"]["why"]


def test_plan_shared_is_logic(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, shared=True)\nb = layout.ui.button('Plus', does=c.add(1))\n")
    p = ns["plan"]()
    assert p["c"]["runs"] == "logic" and "shared" in p["c"]["why"]


def test_plan_set_on_daily_and_list_are_logic(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True, daily=True)\n"
                         "layout.ui.button('r', does=c.set(0))\nlayout.ui.button('a', does=c.add(1))\n")
    assert ns["plan"]()["c"]["runs"] == "logic"
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True, daily=True)\nlayout.ui.button('a', does=c.add(1))\n", "b.py")
    assert ns["plan"]()["c"]["runs"] == "app"
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nd = layout.ui.statTile('D', value=0, keep=True)\n"
                         "layout.ui.button('x', does=[c.add(1), d.add(1)])\n", "c.py")
    p = ns["plan"]()
    assert p["c"]["runs"] == "logic" and p["d"]["runs"] == "logic"


def test_plan_unknown_source_with_handler_is_logic():
    l = Layout("T")
    c = l.ui.statTile("C", value=0, keep=True)

    @l.every(60)
    def tick():
        c.value += 1
    p = l.plan()
    assert p["c"]["runs"] == "logic"


def test_plan_web_source(tmp_path):
    ns = build(tmp_path, "g = layout.ui.gauge('G', value=0, source=layout.web('https://a.example/x', path='a'))\n")
    assert ns["plan"]()["g"]["runs"] == "app"
    ns = build(tmp_path, "g = layout.ui.gauge('G', value=0, source=layout.web('https://a.example/x', path='a'))\n", "n.py")
    assert ns["plan"]()["g"]["runs"] == "app"        # no keep needed


def test_value_control_does_says_why(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\ns = layout.ui.stepper('S', value=0, does=c.add(1))\n")
    p = ns["plan"]()
    assert p["c"]["runs"] == "logic" and "stepper's does= runs as layout logic in this version" in p["c"]["why"]


def test_old_web_keyword_refused():
    with pytest.raises(LayoutError, match="hosts="):
        Layout("T", web=["a.example"])


def test_fast_and_plan_agree(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nd = layout.ui.statTile('D', value=0, keep=True)\n"
                         "a = layout.ui.button('A', does=[c.add(1), d.add(1)])\nb = layout.ui.button('B', does=c.add(1))\n")
    p = ns["plan"]()
    assert p["c"]["runs"] == "logic" and p["b"]["runs"] == "logic" and p["a"]["runs"] == "logic"
    assert ns["b"]._does[0].fast(ns["b"], p) is None
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0)\nb = layout.ui.button('B', does=c.add(1))\n", "n.py")
    p = ns["plan"]()
    assert p["b"]["runs"] == "logic" and ns["b"]._does[0].fast(ns["b"], p) is None
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('B', does=c.add(1))\n", "o.py")
    p = ns["plan"]()
    assert ns["b"]._does[0].fast(ns["b"], p) == {"do": "add", "control": "c", "n": 1}


def test_own_change_forms(tmp_path):
    body = ("t = layout.ui.toggle('T', value=False, keep=True)\ns = layout.ui.slider('S', value=0, keep=True)\n"
            "x = layout.ui.textInput('X', value='', keep=True)\n")
    p = build(tmp_path, body)["plan"]()
    assert all(p[i]["runs"] == "app" for i in ("t", "s", "x"))
    p = build(tmp_path, "s = layout.ui.slider('S', value=0, keep=True, daily=True)\n", "d.py")["plan"]()
    assert p["s"]["runs"] == "logic" and "resets daily" in p["s"]["why"]
    p = build(tmp_path, "d = layout.ui.datePicker('D', value='2026-01-01T09:00:00Z', keep=True)\n"
                        "s = layout.ui.segmentedControl('G', value='a', keep=True)\n", "e.py")["plan"]()
    assert p["d"]["runs"] == "logic" and "own change" in p["d"]["why"]
    p = build(tmp_path, "d = layout.ui.datePicker('D', value='2026-01-01T09:00:00Z')\n", "f.py")["plan"]()
    assert p["d"]["runs"] == "app"


def test_own_change_list_matches_kinds():
    from carterkit.smart_does import OWN_CHANGE_FAST
    from carterkit.smart_kinds import KINDS
    for t in OWN_CHANGE_FAST:
        e = KINDS[t]["emits"]
        assert e["field"] == "action" and e["what"] == "value"
        assert e["type"] == {"toggle": "bool", "textInput": "string"}.get(t, "number")


def test_builders_refused_at_run_time():
    l = Layout("T")
    c = l.ui.statTile("Glasses", value=0)
    t = l.ui.toggle("Lamp", value=False)
    l._runtime = object()
    for call, text in ((lambda: c.add(1), "glasses.value += 1"), (lambda: c.sub(1), "glasses.value -= 1"),
                       (lambda: c.set(0), "glasses.value = 0"), (lambda: t.toggle(), "lamp.value = not lamp.value")):
        with pytest.raises(LayoutError, match="builds an action for does=") as e:
            call()
        assert text in str(e.value)


def test_trip_wires_make_every_control_logic(tmp_path):
    for i, code in enumerate(["globals()['c']", "for x in layout._controls:\n    pass",
                              "import sys\nsys.modules.get('m')", "getattr(layout, 'ui')",
                              "alias = layout\nalias.ui", "import functools\nfunctools.partial(print, layout)"]):
        ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\n"
                             "b = layout.ui.button('Plus', does=c.add(1))\n" + code + "\n", "w%d.py" % i)
        p = ns["plan"]()
        assert p["c"]["runs"] == "logic" and p["plus"]["runs"] == "logic", code
        assert "could reach any control" in p["c"]["why"] and "line " in p["c"]["why"], code


def test_does_keyword_skipped_only_in_declarations(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\n"
                         "def f(does=None):\n    pass\nf(does=c)\n")
    assert ns["plan"]()["c"]["runs"] == "logic"


def test_refused_does_leaves_no_control():
    l = Layout("T")
    with pytest.raises(LayoutError):
        l.ui.button("Go", does="nope")
    with pytest.raises(LayoutError):
        l.ui.gauge("G", value=0, source="nope")
    assert l._controls == [] and l.to_dict()["tabs"][0]["children"] == []
    l.ui.button("Go")
    assert l.to_dict()["tabs"][0]["children"][0]["position"] == [0, 0]


def test_stub_and_runtime_agree_on_source_and_does():
    import re
    from pathlib import Path
    from carterkit.smart_kinds import KINDS
    import carterkit
    stub = (Path(carterkit.__file__).parent / "smart_ui.pyi").read_text()
    head = stub[:stub.index("class Group")]
    assert head.count("def set(") == 1
    for name, k in KINDS.items():
        i = stub.index("    def %s(\n" % name)
        sig = stub[i:stub.index('"""', i)]
        assert ("source: WebSource" in sig) == bool(k["receives"]), name
        assert ("does: Action" in sig) == bool(k["emits"]), name


def test_why_does_not_repeat(tmp_path):
    ns = build(tmp_path, "b = layout.ui.button('Plus')\n@b.on\ndef pressed():\n    pass\n")
    why = ns["plan"]()["plus"]["why"]
    assert why.count("pressed") == 1


def test_keep_hint_only_when_alone(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, shared=True)\nb = layout.ui.button('B', does=c.add(1))\n")
    assert "keep=True" not in ns["plan"]()["c"]["why"]


def test_set_nan_and_bad_path_refused():
    l = Layout("T")
    c = l.ui.statTile("C", value=0)
    with pytest.raises(LayoutError):
        c.set(float("nan"))
    with pytest.raises(LayoutError):
        l.web("https://a.example/x", path="a..b")


def test_button_logic_pushes_to_its_target(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\n"
                         "@b.on\ndef pressed():\n    pass\n")
    p = ns["plan"]()
    assert p["plus"]["runs"] == "logic" and p["c"]["runs"] == "logic"
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\n"
                         "@layout.every(60)\ndef tick():\n    b.value = 'x'\n", "t.py")
    p = ns["plan"]()
    assert p["plus"]["runs"] == "logic" and p["c"]["runs"] == "logic"


def test_chains_settle_both_ways(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nm = layout.ui.button('M', value='a', keep=True, does=c.add(1))\n"
                         "a = layout.ui.button('A', does=m.set('b'))\n@m.on\ndef h():\n    pass\n")
    p = ns["plan"]()
    assert p["m"]["runs"] == "logic" and p["c"]["runs"] == "logic" and p["a"]["runs"] == "logic"
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0)\nm = layout.ui.button('M', value='a', keep=True, does=c.add(1))\n"
                         "a = layout.ui.button('A', does=m.set('b'))\n", "u.py")
    p = ns["plan"]()
    assert p["m"]["runs"] == "logic" and p["a"]["runs"] == "logic" and p["c"]["why"] == "add keep=True to run it on every phone"


def test_unkept_daily_inputs_are_logic(tmp_path):
    p = build(tmp_path, "s = layout.ui.slider('S', value=0, daily=True)\nt = layout.ui.toggle('T', value=False, daily=True)\n")["plan"]()
    assert p["s"]["runs"] == "logic" and p["t"]["runs"] == "logic" and "resets daily" in p["s"]["why"]


def test_taps_are_not_value_changes(tmp_path):
    p = build(tmp_path, "c = layout.ui.chart('C', value=[[1, 2]], keep=True)\n")["plan"]()
    assert p["c"]["runs"] == "app"


@pytest.mark.parametrize("code", [
    "def wrap(l):\n    return l\nwrap(layout)",
    "def f(x=layout):\n    pass",
    "box = [layout]",
    "def g(ls):\n    return ls._controls\n",
    "import sys as s\ns.modules.get('m')",
    "from sys import modules",
    "import sibling",
    "from sibling import thing",
])
def test_wider_trip_wires(tmp_path, code, monkeypatch):
    monkeypatch.syspath_prepend(str(tmp_path))
    (tmp_path / "sibling.py").write_text("thing = 1\n")
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\n"
                         + code + "\n", "w.py")
    p = ns["plan"]()
    assert p["c"]["runs"] == "logic" and p["plus"]["runs"] == "logic", code
    assert p["c"]["why"].count("line ") == 1


def test_fast_controls_are_guarded_at_run_time():
    l = Layout("T")
    c = l.ui.statTile("Glasses today", value=0, keep=True)
    l.ui.button("Plus", does=c.add(1))
    c.value = 3                                   # before the run: the seed, always allowed
    l.apply_plan(l.plan(used={}))                 # a check that found nothing
    assert l._controls[0]._on_app
    l._runtime = type("R", (), {"changed": lambda *a: None})()
    with pytest.raises(LayoutError, match="Glasses today.*own store"):
        c.value
    with pytest.raises(LayoutError, match="own store"):
        c.value = 1


def test_registered_handlers_always_count():
    l = Layout("T")
    c = l.ui.button("B")

    @c.on
    def go():
        pass
    p = l.plan(used={})
    assert p["b"]["runs"] == "logic" and "go" in p["b"]["why"]


def test_unkept_button_passes_logic_on(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nm = layout.ui.button('M', value='a', does=c.add(1))\n"
                         "a = layout.ui.button('A', does=m.set('b'))\n")
    p = ns["plan"]()
    assert p["m"]["runs"] == "logic" and p["a"]["runs"] == "logic" and p["c"]["runs"] == "logic"
    assert ns["m"]._does[0].fast(ns["m"], p) is None


def test_private_trip_is_narrow(tmp_path):
    helper = ("class Box:\n    def __init__(self):\n        self._value = 1\n        self._file = 2\n"
              "    def get(self):\n        return self._value + self._file\n")
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\n" + helper, "n.py")
    assert ns["plan"]()["c"]["runs"] == "app"
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\nc._d\n", "o.py")
    assert ns["plan"]()["c"]["runs"] == "logic"
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\nlayout.ui._layout\n", "q.py")
    assert ns["plan"]()["c"]["runs"] == "logic"


def test_sibling_folder_without_init_is_not_a_module(tmp_path):
    (tmp_path / "json").mkdir()
    ns = build(tmp_path, "import json\nc = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\n")
    assert ns["plan"]()["c"]["runs"] == "app"


def test_button_why_does_not_copy_the_trip_line(tmp_path):
    ns = build(tmp_path, "c = layout.ui.statTile('C', value=0, keep=True)\nb = layout.ui.button('Plus', does=c.add(1))\nglobals()\n")
    p = ns["plan"]()
    assert p["plus"]["why"].count("line ") <= 1 and "globals" in p["plus"]["why"] + p["c"]["why"]
    assert p["plus"]["why"].count("globals") <= 1


def test_guard_message_fits_the_control():
    l = Layout("T")
    lone = l.ui.label("Note", value="x")
    c = l.ui.statTile("Glasses", value=0, keep=True)
    l.ui.button("Plus", does=c.add(1))
    l.apply_plan(l.plan(used={}))
    l._runtime = type("R", (), {"changed": lambda *a: None})()
    with pytest.raises(LayoutError) as e:
        lone.value
    assert "does=" not in str(e.value)
    with pytest.raises(LayoutError, match="does="):
        c.value


# ---- the fast path written into the layout (Layout.to_dict(plan)) ----
import glob
import json
import os
import re

import carterkit
from carterkit import smart_does

FIXTURES = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "fixtures", "does", "*.json")))
#: Records are the app's own: there is no layout-logic form of them in this version, so nothing to run as logic.
AS_LOGIC = [f for f in FIXTURES if not json.load(open(f)).get("app_only")]
FIELD = re.compile(r"^[a-z][A-Za-z0-9_]{0,63}$")
COLLECTION = re.compile(r"^[a-z][A-Za-z0-9_]{0,47}$")


def built(tmp_path, python, name="fx.py"):
    p = tmp_path / name
    p.write_text(python)
    ns = {"__file__": str(p)}
    exec(compile(python, str(p), "exec"), ns)
    layout = ns["layout"]
    plan = smart_static.planned(layout)
    return layout, layout.to_dict(plan), plan


def control(doc, cid):
    def walk(nodes):
        for n in nodes:
            if n.get("id") == cid and "type" in n:
                return n
            got = walk(n.get("children") or [])
            if got:
                return got
    for tab in doc["tabs"]:
        got = walk(tab["children"])
        if got:
            return got
    raise KeyError(cid)


def fixture(name):
    with open(os.path.join(os.path.dirname(__file__), "fixtures", "does", name + ".json")) as f:
        return json.load(f)


def test_fixtures_exist_for_every_row():
    names = set(os.path.basename(f)[:-5] for f in FIXTURES)
    assert {"kept_add", "kept_sub", "kept_set", "kept_toggle", "kept_text_input", "kept_number_input",
            "daily_add", "web_source", "value_is_a_number", "record_add", "record_form", "record_view",
            "daily_history", "record_value"} <= names


@pytest.mark.parametrize("path", FIXTURES, ids=[os.path.basename(f)[:-5] for f in FIXTURES])
def test_fixture_layouts(tmp_path, path):
    with open(path) as f:
        fx = json.load(f)
    layout, doc, plan = built(tmp_path, fx["python"])
    assert doc.get("sources") == fx["layout"].get("sources")
    assert sorted(fx["layout"]["controls"]) == sorted(c.id for c in layout._controls)     # every control is in the fixture
    for cid, want in fx["layout"]["controls"].items():
        assert control(doc, cid) == want, cid                                              # the whole control, not some keys
    for gid, want in fx["layout"].get("groups", {}).items():                              # a form sits on its group
        got = dict(control(doc, gid))
        got.pop("children")
        assert got == want, gid
    assert "meshsocket" not in json.dumps(doc)
    for h in fx.get("hosts", []):
        assert h in layout.hosts
    assert isinstance(fx["presses"], list) and isinstance(fx["values"], list)


@pytest.mark.parametrize("path", FIXTURES, ids=[os.path.basename(f)[:-5] for f in FIXTURES])
def test_fast_layout_validates(tmp_path, path):
    with open(path) as f:
        fx = json.load(f)
    layout, doc, plan = built(tmp_path, fx["python"])
    findings = carterkit.validate_layout(json.loads(json.dumps(doc)))
    assert [f for f in findings if f["severity"] in ("error", "warn")] == []
    out = tmp_path / "layout.json"
    out.write_text(json.dumps(doc))
    from carterkit import cli
    assert cli._check_layout_file(str(out)) == 0


def test_to_dict_without_a_plan_is_all_logic(tmp_path):
    fx = fixture("kept_add")
    p = tmp_path / "a.py"
    p.write_text(fx["python"])
    ns = {"__file__": str(p)}
    exec(compile(fx["python"], str(p), "exec"), ns)
    doc = ns["layout"].to_dict()
    assert "sources" not in doc
    assert control(doc, "plus")["action"]["payload"]["msg_type"] == "plus"
    assert control(doc, "glasses")["sync"][0]["method"] == "meshsocket"
    # all logic, except a web source: the app always reads that itself (I1)
    lay = ns["layout"]
    lay.ui.gauge("Temp", value=0, source=lay.web("https://api.example.com/t", path="main.temp", every=600))
    doc = lay.to_dict()
    assert control(doc, "temp")["sync"] == [{"method": "http", "url": "https://api.example.com/t", "interval": 600,
                                             "valuePath": "main.temp", "staleAfter": 1800}]
    assert control(doc, "glasses")["sync"][0]["method"] == "meshsocket" and "sources" not in doc


def test_the_hub_layout_of_a_web_source_has_the_http_sync():
    from carterkit import livefile
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "examples", "start", "web_gauge.py")
    ns = {"__file__": path, "__name__": "web_gauge"}
    exec(compile(open(path).read(), path, "exec"), ns)
    doc = livefile.smart_hub_layout(ns["layout"])
    node = control(doc, ns["now"].id)
    assert node["sync"] == [ns["oslo"].lower()] and node["sync"][0]["method"] == "http"
    assert doc["id"].endswith(".hub")


def test_logic_controls_keep_their_wiring(tmp_path):
    body = ("from carterkit import Layout\nlayout = Layout('T', id='t')\n"
            "c = layout.ui.statTile('C', value=0, keep=True)\nd = layout.ui.statTile('D', value=0, keep=True)\n"
            "b = layout.ui.button('B', does=c.add(1))\ne = layout.ui.button('E', does=d.add(1))\n"
            "@layout.every(60)\ndef tick():\n    d.value = 0\n")
    layout, doc, plan = built(tmp_path, body)
    assert plan["c"]["runs"] == "app" and plan["d"]["runs"] == "logic"
    assert control(doc, "c")["sync"][0]["method"] == "local"
    assert control(doc, "d")["sync"][0]["method"] == "meshsocket"
    assert control(doc, "e")["action"]["payload"]["msg_type"] == "e"
    assert list(doc["sources"]["kept"]["collections"]["kept"]["fields"]) == ["c"]


def test_no_fast_values_writes_no_source(tmp_path):
    layout, doc, plan = built(tmp_path, "from carterkit import Layout\nlayout = Layout('T')\nc = layout.ui.statTile('C', value=0)\n")
    assert "sources" not in doc
    layout, doc, plan = built(tmp_path, fixture("web_source")["python"], "w.py")
    assert "sources" not in doc


def test_number_value_is_a_number(tmp_path):
    layout, doc, plan = built(tmp_path, fixture("value_is_a_number")["python"])
    kept = doc["sources"]["kept"]["collections"]["kept"]
    assert kept["fields"]["cups"] == "number"                  # never integer: it rejects 1.5
    assert control(doc, "cups")["action"]["set"]["cups"] == "{{value}}"      # an exact token keeps its type: a number
    assert kept["defaults"]["cups"] == 1


def test_field_names():
    f = smart_does.field_name
    assert f("my-water") == "my_water"
    assert f("2fast") == "f_2fast"
    assert f("Glasses") == "f_Glasses"
    for reserved in ("count", "id", "total", "rows", "first", "value", "createdAt", "updatedAt"):
        assert f(reserved) == reserved + "_kept"
    assert f("_hlc") == "f__hlc"
    long_a = "a" * 80
    long_b = "a" * 79 + "b"
    assert len(f(long_a)) <= 64 and f(long_a) != f(long_b) and f(long_a) == f(long_a)
    for cid in ("my-water", "2fast", "count", "id", long_a, long_b, "x", "a-b-c", "Z_9", "_hlc"):
        assert FIELD.match(f(cid)), cid
    assert f("a-b") != f("b-a")
    assert smart_does.log_name("glasses") == "glasses_log"
    cut = smart_does.log_name("w" * 60)
    assert len(cut) == 48 and COLLECTION.match(cut) and cut.endswith("_log")
    assert smart_does.log_name("w" * 60) == cut and smart_does.log_name("w" * 59 + "v") != cut


def test_field_collision_is_refused(tmp_path):
    body = ("from carterkit import Layout\nlayout = Layout('T')\n"
            "a = layout.ui.statTile('A', id='my-water', value=0, keep=True)\nb = layout.ui.statTile('B', id='my_water', value=0, keep=True)\n")
    p = tmp_path / "c.py"
    p.write_text(body)
    ns = {"__file__": str(p)}
    exec(compile(body, str(p), "exec"), ns)
    plan = smart_static.planned(ns["layout"])
    with pytest.raises(LayoutError, match="my_water"):
        ns["layout"].to_dict(plan)


def test_daily_log_view(tmp_path):
    layout, doc, plan = built(tmp_path, fixture("daily_add")["python"])
    log = doc["sources"]["kept"]["collections"]["glasses_today_log"]
    assert log == {"fields": {"by": "number", "at": "date"}}
    assert "kept" not in doc["sources"]["kept"]["collections"]            # a daily value is not also kept
    sync = control(doc, "glasses_today")["sync"][0]
    assert sync["where"] == {"at": {"gte": "{{today}}"}}
    assert sync["aggregate"] == {"op": "sum", "field": "by"} and "valuePath" not in sync
    assert control(doc, "plus")["action"]["set"] == {"by": 1, "at": "{{now}}"}
    assert control(doc, "minus")["action"]["set"] == {"by": -1, "at": "{{now}}"}


def test_daily_not_from_zero_and_set_run_as_logic(tmp_path):
    layout, doc, plan = built(tmp_path, "from carterkit import Layout\nlayout = Layout('T')\n"
                              "g = layout.ui.statTile('G', value=5, keep=True, daily=True)\nb = layout.ui.button('B', does=g.add(1))\n")
    assert plan["g"]["runs"] == "logic" and "0" in plan["g"]["why"]
    assert "sources" not in doc


def test_web_source_sync(tmp_path):
    layout, doc, plan = built(tmp_path, fixture("web_source")["python"])
    sync = control(doc, "temp")["sync"]
    assert sync == [{"method": "http", "url": "https://api.example.com/now", "interval": 600, "valuePath": "main.temp",
                     "staleAfter": 1800}]
    assert "api.example.com" in layout.hosts
    layout, doc, plan = built(tmp_path, "from carterkit import Layout\nlayout = Layout('T')\n"
                              "g = layout.ui.gauge('G', value=0, source=layout.web('https://Api.Example.com:8443/x?y=1', path='a'))\n", "p.py")
    assert "api.example.com" in layout.hosts
    assert control(doc, "g")["sync"][0]["staleAfter"] == 2700


def test_hyphen_id_field_name(tmp_path):
    label = "w" * 60
    body = ("from carterkit import Layout\nlayout = Layout('T')\n"
            "a = layout.ui.statTile('Water', id='my-water', value=0, keep=True)\nb = layout.ui.button('Plus', does=a.add(1))\n"
            "d = layout.ui.statTile('%s', value=0, keep=True, daily=True)\ne = layout.ui.button('Up', does=d.add(1))\n" % label)
    layout, doc, plan = built(tmp_path, body)
    cols = doc["sources"]["kept"]["collections"]
    assert list(cols["kept"]["fields"]) == ["my_water"]
    log = [n for n in cols if n != "kept"][0]
    assert len(log) == 48 and COLLECTION.match(log)
    assert smart_does.field_name(label) == label and len(label) == 60          # the field fits 64
    assert control(doc, label)["sync"][0]["collection"] == log
    for name in cols:
        assert COLLECTION.match(name)
    assert FIELD.match("my_water")
    assert [f for f in carterkit.validate_layout(json.loads(json.dumps(doc))) if f["severity"] == "error"] == []


def test_add_zero_refused():
    l = Layout("T")
    c = l.ui.statTile("S", value=0)
    with pytest.raises(LayoutError, match="not 0"):
        c.add(0)


def test_set_text_with_a_token_runs_as_logic(tmp_path):
    layout, doc, plan = built(tmp_path, "from carterkit import Layout\nlayout = Layout('T')\n"
                              "n = layout.ui.textInput('N', value='', keep=True)\nb = layout.ui.button('B', does=n.set('{{now}}'))\n")
    assert plan["b"]["runs"] == "logic" and "token" in plan["b"]["why"]


WEB = "g = layout.ui.gauge('Outside', id='g', value=0, source=layout.web('https://a.example/x', path='a'))\n"
HEAD = "from carterkit import Layout\nlayout = Layout('T')\n"


def test_web_source_used_by_a_handler_is_an_error(tmp_path):
    p = tmp_path / "h.py"
    body = HEAD + WEB + "@layout.every(60)\ndef tick():\n    print(g.value)\n"
    p.write_text(body)
    ns = {"__file__": str(p)}
    exec(compile(body, str(p), "exec"), ns)
    plan = smart_static.planned(ns["layout"])
    assert plan["g"]["runs"] == "app"
    errs = smart_does.plan_errors(plan)
    assert errs and errs[0][0] == "g" and "gets its number from the web by itself" in errs[0][1]
    assert "@layout.feed(url, every=..., into=...)" in errs[0][1] and "tick" in errs[0][1]
    assert "(" not in errs[0][1].replace("(url, every=..., into=...)", "").replace("(line", "")
    assert errs[0][1].count("tick") == 1
    with pytest.raises(LayoutError, match="Outside"):
        ns["layout"].to_dict(plan)


def test_web_source_targeted_by_does_is_an_error(tmp_path):
    p = tmp_path / "d.py"
    body = HEAD + WEB + "b = layout.ui.button('Reset', does=g.set(0))\n"
    p.write_text(body)
    ns = {"__file__": str(p)}
    exec(compile(body, str(p), "exec"), ns)
    plan = smart_static.planned(ns["layout"])
    assert plan["g"]["runs"] == "app" and plan["reset"]["runs"] == "app"
    assert "Reset" in smart_does.plan_errors(plan)[0][1]
    with pytest.raises(LayoutError, match="by itself"):
        ns["layout"].to_dict(plan)


def test_web_source_alone_has_no_error_and_run_is_unreachable(tmp_path):
    layout, doc, plan = built(tmp_path, HEAD + WEB)
    assert smart_does.plan_errors(plan) == []
    with pytest.raises(LayoutError, match="feed"):
        layout._controls[0]._source.run(layout._controls[0])
    with pytest.raises(LayoutError, match="shared"):
        Layout("T").ui.gauge("G", value=0, shared=True, source=Layout("U").web("https://a.example/x", path="a"))


def test_app_controls_carry_no_logic_wiring(tmp_path):
    body = (HEAD + "s = layout.ui.statTile('Static', value=1)\nl = layout.ui.label('Words', value='hi')\n"
            "b = layout.ui.button('Idle')\nk = layout.ui.button('Kept press', value='x', keep=True)\n"
            "c = layout.ui.statTile('C', value=0, keep=True)\nm = layout.ui.button('Plus', does=c.add(1))\n"
            "u = layout.ui.slider('Free', value=2)\n")
    layout, doc, plan = built(tmp_path, body)
    assert all(v["runs"] == "app" for v in plan.values())
    assert "meshsocket" not in json.dumps(doc) and "broadcast_request" not in json.dumps(doc)
    for cid in ("static", "words", "idle", "kept_press", "plus", "free"):
        node = control(doc, cid)
        assert "meshsocket" not in json.dumps(node), cid
    assert "sync" not in control(doc, "plus")


def test_mixed_layout_strips_only_app_controls(tmp_path):
    body = (HEAD + "a = layout.ui.statTile('A', value=0)\nb = layout.ui.statTile('B', value=0)\nbtn = layout.ui.button('Go')\n"
            "idle = layout.ui.button('Idle')\n"
            "@btn.on\ndef go():\n    b.value += 1\n")
    layout, doc, plan = built(tmp_path, body)
    assert plan["a"]["runs"] == "app" and plan["b"]["runs"] == "logic" and plan["go"]["runs"] == "logic"
    assert "sync" not in control(doc, "a") and "action" not in control(doc, "idle") and "sync" not in control(doc, "idle")
    assert control(doc, "b")["sync"][0]["method"] == "meshsocket"
    assert control(doc, "go")["action"]["method"] == "meshsocket"


def test_web_source_not_used_by_code_is_no_error(tmp_path):
    body = (HEAD + "layout.ui.gauge('Outside', id='g', value=0, source=layout.web('https://a.example/x', path='a'))\n"
            "n = layout.ui.statTile('N', value=0)\n@layout.every(60)\ndef tick():\n    n.value += 1\n")
    layout, doc, plan = built(tmp_path, body)
    assert plan["g"]["runs"] == "app" and "error" not in plan["g"]
    assert control(doc, "g")["sync"][0]["method"] == "http"
    body = (HEAD + WEB + "x = globals()\n")
    layout, doc, plan = built(tmp_path, body, "w2.py")
    assert "error" not in plan["g"] and plan["g"]["runs"] == "app"


def test_web_source_suspected_use_caught_at_run_time(tmp_path):
    body = HEAD + WEB + "x = globals()\n"
    layout, doc, plan = built(tmp_path, body)
    layout._runtime = object()
    with pytest.raises(LayoutError, match="app's own store"):
        layout._controls[0].value


def test_set_of_another_type_runs_as_logic(tmp_path):
    layout, doc, plan = built(tmp_path, HEAD + "l = layout.ui.label('L', value=0, keep=True)\nb = layout.ui.button('B', does=l.set('hi'))\n")
    assert plan["b"]["runs"] == "logic" and plan["l"]["runs"] == "logic"
    assert "starts as a number" in plan["b"]["why"] and "sources" not in doc
    layout, doc, plan = built(tmp_path, HEAD + "l = layout.ui.label('L', value=0, keep=True)\nb = layout.ui.button('B', does=l.set(4.5))\n", "o.py")
    assert plan["b"]["runs"] == "app"


def test_add_to_a_non_number_is_refused():
    l = Layout("T")
    c = l.ui.statTile("S", value=[1, 2], keep=True)
    with pytest.raises(LayoutError, match="value=0"):
        c.add(1)
    with pytest.raises(LayoutError, match="value=0"):
        c.sub(1)


def test_daily_hint_only_for_numbers(tmp_path):
    layout, doc, plan = built(tmp_path, HEAD + "g = layout.ui.statTile('G', value=5, keep=True, daily=True)\n")
    assert "value=0" in plan["g"]["why"]
    layout, doc, plan = built(tmp_path, HEAD + "g = layout.ui.label('G', value='x', keep=True, daily=True)\n", "s.py")
    assert plan["g"]["runs"] == "logic" and "value=0" not in plan["g"]["why"] and "number" in plan["g"]["why"]


def test_web_every_capped():
    with pytest.raises(LayoutError, match="86400"):
        Layout("T").web("https://a.example/x", path="a", every=90000)
    assert Layout("T").web("https://a.example/x", path="a", every=86400)


def test_web_source_refuses_keep_and_daily():
    l = Layout("T")
    s = l.web("https://a.example/x", path="a")
    for kw in ({"keep": True}, {"daily": True}):
        with pytest.raises(LayoutError, match="by itself"):
            l.ui.gauge("G", value=0, source=s, **kw)


def test_host_added_only_when_a_control_uses_the_source():
    l = Layout("T")
    l.web("https://a.example/x", path="a")
    assert "a.example" not in l.hosts
    l.ui.gauge("G", value=0, source=l.web("https://a.example/x", path="a"))
    assert "a.example" in l.hosts
    assert "keep=True" not in Layout.web.__doc__ and "Layout(hosts=" not in Layout.web.__doc__


def test_field_and_log_names_are_separate_namespaces(tmp_path):
    body = (HEAD + "k = layout.ui.statTile('Glasses log', value=0, keep=True)\n"
            "d = layout.ui.statTile('Glasses', value=0, keep=True, daily=True)\nb = layout.ui.button('Up', does=d.add(1))\n")
    layout, doc, plan = built(tmp_path, body)
    cols = doc["sources"]["kept"]["collections"]
    assert "glasses_log" in cols["kept"]["fields"] and "glasses_log" in cols
    assert [f for f in carterkit.validate_layout(json.loads(json.dumps(doc))) if f["severity"] == "error"] == []


def test_collection_limit_message(tmp_path):
    lines = "".join("d%d = layout.ui.statTile('D%d', value=0, keep=True, daily=True, rows=1, cols=1)\n" % (i, i) for i in range(32))
    with pytest.raises(LayoutError, match="one for kept values"):
        built(tmp_path, HEAD + "k = layout.ui.statTile('K', value=0, keep=True, rows=1, cols=1)\n" + lines)


def test_web_fixture_proves_the_seed():
    fx = fixture("web_source")
    assert fx["presses"] == [] and fx["values"] == [{"control": "temp", "value": 0}]


# ---- the same actions as layout logic ----
import asyncio

from carterkit import phone
from carterkit.script import RecordingLink, Session

ENGINE = phone.find_engine()


def _merged(frames):
    out = {}
    for f in frames:
        for k, v in f.items():
            if k != "msg_type":
                out[k] = v
    return out


ALL_LOGIC = "\nlayout.apply_plan({c.id: {'runs': 'logic'} for c in layout._controls})\n"


def _presses(fx):
    return [{"msg_type": p["control"], "value": p.get("value", "")} for p in fx["presses"]]


def _check_values(fx, state, kept):
    """A value control sends no frame back (the app already shows it), so its value is what was kept."""
    pressed = set(p["control"] for p in fx["presses"])
    for want in fx["values"]:
        if want["control"] not in pressed:                   # driven by a button: its own frame must say so
            assert state.get(want["control"]) == want["value"], (want, state)
            continue
        rec = kept("keep." + want["control"])
        got = rec["v"] if isinstance(rec, dict) else state[want["control"]]
        assert got == want["value"], (want, state, rec)


@pytest.mark.parametrize("path", AS_LOGIC, ids=[os.path.basename(f)[:-5] for f in AS_LOGIC])
def test_fixture_behaviour_as_logic(path):
    with open(path) as f:
        fx = json.load(f)

    async def go():
        link = RecordingLink()
        s = Session(fx["python"] + ALL_LOGIC, link).start()
        await asyncio.sleep(0.05)
        for p in _presses(fx):
            await s.handle({"t": "event", "frame": p})
            await asyncio.sleep(0.05)
        assert not link.of("error")
        await s.stop()
        return _merged(link.frames("state")), link.stored.get
    _check_values(fx, *asyncio.run(asyncio.wait_for(go(), 10)))


@pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")
@pytest.mark.parametrize("path", AS_LOGIC, ids=[os.path.basename(f)[:-5] for f in AS_LOGIC])
def test_fixture_behaviour_as_logic_in_engine(tmp_path, path):
    with open(path) as f:
        fx = json.load(f)
    p = tmp_path / "main.py"
    p.write_text(fx["python"] + ALL_LOGIC)

    async def go():
        run = phone.PhoneRun(str(p), engine=ENGINE)
        run.target["layout"] = None                   # no built layout: the whole file runs as logic, on purpose
        async with run as r:
            await asyncio.sleep(0.5)                  # the first frame
            for fr in _presses(fx):
                await r.event(fr)
                await asyncio.sleep(0.05)
            assert not r.errors, r.errors
            return _merged(r.frames("state")), lambda k: r.store.call("store.get", {"key": k}).get("value")
    _check_values(fx, *asyncio.run(asyncio.wait_for(go(), 60)))


def test_does_list_runs_all_in_order_then_author_handlers():
    body = (HEAD + "a = layout.ui.statTile('A', value=1)\n"
            "b = layout.ui.button('Go', does=[a.add(2), a.set(10)])\n"
            "@b.on\ndef after():\n    a.value = a.value * 2\n")

    async def go():
        link = RecordingLink()
        s = Session(body, link).start()
        await asyncio.sleep(0.05)
        n = len(link.frames("state"))
        await s.handle({"t": "event", "frame": {"msg_type": "go", "value": ""}})
        await asyncio.sleep(0.05)
        assert not link.of("error")
        got = link.frames("state")[n:]
        await s.stop()
        return got
    got = asyncio.run(asyncio.wait_for(go(), 10))
    assert _merged(got)["a"] == 20 and len(got) == 1      # does= first (set 10), then the author's (x2); one frame


def _attach(layout):
    from carterkit import smart_run
    from carterkit.script import LinkHub
    link = RecordingLink()
    hub = LinkHub(layout.to_dict(), link)
    return smart_run, hub, link


def test_kept_fast_counter_is_never_written_or_sent(tmp_path):
    body = (HEAD + "c = layout.ui.statTile('C', value=4, keep=True)\nm = layout.ui.button('Plus', does=c.add(1))\n"
            "o = layout.ui.statTile('O', value=0, keep=True)\nb = layout.ui.button('Go')\n"
            "@b.on\ndef go():\n    o.value += 1\n")
    layout, doc, plan = built(tmp_path, body)
    assert plan["c"]["runs"] == "app" and plan["o"]["runs"] == "logic"
    layout.apply_plan(plan)

    async def go():
        smart_run, hub, link = _attach(layout)
        link.stored["keep.c"] = {"v": 99, "day": 0}            # an old kept value the runtime must not restore
        await smart_run.attach(layout, hub)
        await asyncio.sleep(0.05)
        assert "c" not in _merged(link.frames("state"))        # no first frame for the app's control
        await hub.handle({"t": "event", "frame": {"msg_type": "go", "value": ""}})
        await asyncio.sleep(0.05)
        assert layout._controls[0]._value == 4                  # not restored
        await smart_run.detach(layout)
        await hub.close()
        return link
    link = asyncio.run(asyncio.wait_for(go(), 10))
    assert "keep.c" in link.stored and link.stored["keep.c"] == {"v": 99, "day": 0}   # untouched
    assert link.stored["keep.o"]["v"] == 1                                              # the logic one was written
    assert all("c" not in f for f in link.frames("state"))


def test_mixed_layout_each_written_by_one_path(tmp_path):
    body = (HEAD + "c = layout.ui.statTile('C', value=0, keep=True)\nm = layout.ui.button('Plus', does=c.add(1))\n"
            "o = layout.ui.statTile('O', value=0)\nb = layout.ui.button('Go', does=o.add(5))\n")
    body += "x = layout.ui.button('X')\n@x.on\ndef xx():\n    o.value += 0\n"
    layout, doc, plan = built(tmp_path, body)
    assert plan["c"]["runs"] == "app" and plan["plus"]["runs"] == "app"
    assert plan["o"]["runs"] == "logic" and plan["go"]["runs"] == "logic"
    layout.apply_plan(plan)
    assert control(doc, "plus")["action"]["op"] == "increment" and "sync" in control(doc, "c")    # app: in the JSON
    assert "increment" not in json.dumps(control(doc, "go"))                                      # logic: not

    async def go():
        smart_run, hub, link = _attach(layout)
        await smart_run.attach(layout, hub)
        await asyncio.sleep(0.05)
        await hub.handle({"t": "event", "frame": {"msg_type": "go", "value": ""}})
        await asyncio.sleep(0.05)
        await hub.handle({"t": "event", "frame": {"msg_type": "plus", "value": ""}})     # no handler: the app does it
        await asyncio.sleep(0.05)
        await smart_run.detach(layout)
        await hub.close()
        return link
    link = asyncio.run(asyncio.wait_for(go(), 10))
    state = _merged(link.frames("state"))
    assert state["o"] == 5 and "c" not in state


NOSEED = "from carterkit.smart import Layout\nlayout = Layout('T')\nn = layout.ui.statTile('N')\nb = layout.ui.button('Minus', does=n.sub(1))\n"


def test_sub_without_a_starting_value_counts_from_zero():
    async def go():
        link = RecordingLink()
        s = Session(NOSEED, link).start()
        await asyncio.sleep(0.05)
        await s.handle({"t": "event", "frame": {"msg_type": "minus", "value": ""}})
        await asyncio.sleep(0.05)
        assert not link.of("error")
        await s.stop()
        return _merged(link.frames("state"))
    assert asyncio.run(asyncio.wait_for(go(), 10))["n"] == -1


@pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")
def test_sub_without_a_starting_value_in_engine(tmp_path):
    p = tmp_path / "main.py"
    p.write_text(NOSEED)

    async def go():
        async with phone.PhoneRun(str(p), engine=ENGINE) as r:
            await asyncio.sleep(0.5)
            await r.event({"msg_type": "minus", "value": ""})
            await asyncio.sleep(0.05)
            assert not r.errors, r.errors
            return _merged(r.frames("state"))
    assert asyncio.run(asyncio.wait_for(go(), 60))["n"] == -1


def test_failing_action_does_not_stop_the_rest_and_names_the_control():
    body = ("from carterkit.smart import Layout\nlayout = Layout('T')\na = layout.ui.statTile('A', value=1)\n"
            "t = layout.ui.statTile('T', value=0)\nbad = layout.ui.button('Bad', does=[a.add(1), t.add(1)])\n"
            "@bad.on\ndef after():\n    a.value = a.value * 10\n")

    async def go():
        link = RecordingLink(errors=True)
        s = Session(body, link).start()
        await asyncio.sleep(0.05)
        a = s.script.namespace["a"]
        def boom(control=None):
            raise ValueError("nope")
        s.script.namespace["bad"]._does[0].run = boom
        await s.handle({"t": "event", "frame": {"msg_type": "bad", "value": ""}})
        await asyncio.sleep(0.05)
        errs = link.of("error")
        await s.stop()
        return _merged(link.frames("state")), errs
    state, errs = asyncio.run(asyncio.wait_for(go(), 10))
    assert state["t"] == 1 and state["a"] == 10            # the second action and the author's handler still ran
    assert errs and "does on Bad" in json.dumps(errs)


def test_hand_written_action_with_does_is_refused(tmp_path):
    layout = Layout("T")
    c = layout.ui.statTile("C", value=0, keep=True)
    layout.ui.boxPlot("Box", value={"categories": ["a"], "samples": [[1, 2]]}, boxAction={"method": "x"}, does=c.add(1))
    from carterkit import smart_run
    from carterkit.script import LinkHub
    hub = LinkHub(layout.to_dict(), RecordingLink())
    with pytest.raises(LayoutError, match="written by hand"):
        asyncio.run(smart_run.attach(layout, hub))


# ---- I2: a control that reads the web has no does= ----------------------------------------------
@pytest.mark.parametrize("make", [
    lambda l, w, t: l.ui.slider("S", value=0, source=w, does=t.set(1)),
    lambda l, w, t: l.ui.button("Go", source=w, does=t.add(1)),
])
def test_source_and_does_together_are_refused_before_placement(make):
    l = Layout("T")
    t = l.ui.statTile("T", value=0, keep=True)
    w = l.web("https://api.example.com/x", path="a.b", every=600)
    with pytest.raises(LayoutError) as e:
        make(l, w, t)
    assert "a control that reads the web can't also have does=; put does= on a separate button" in str(e.value)
    assert [c.id for c in l._controls] == ["t"] and len(l.to_dict()["tabs"][0]["children"]) == 1
    assert "api.example.com" not in l.hosts


# ---- T1: the web address's host is checked by web(), before anything is placed --------------------
@pytest.mark.parametrize("url,says", [
    ("https://", "has no host"),
    ("https:///x", "has no host"),
    ("https://user@/x", "has no host"),
    ("http://:8080/x", "has no host"),
    ("https://[2001:db8::1]:8443/x", "IPv6"),
    ("https://[::1]/x", "IPv6"),
    ("https://exa_mple.com/x", "not a host name"),
    ("https://a..example/x", "not a host name"),
    ("https://evil.example\\@good.example/x", "backslash"),
    ("https://api.example.com /x", "space"),
])
def test_web_checks_the_host_first(url, says):
    l = Layout("T")
    with pytest.raises(LayoutError) as e:
        l.ui.gauge("G", value=0, source=l.web(url, path="a"))
    text = str(e.value)
    assert text.startswith("web: ") and says in text and "hosts" not in text, text
    assert l._controls == [] and l.to_dict()["tabs"][0]["children"] == [] and l.hosts == ()


@pytest.mark.parametrize("url,host", [
    ("https://Api.Example.com:8443/x?y=1", "api.example.com"),
    ("https://u:p@api.example.com/x", "api.example.com"),
    ("http://203.0.113.7:8080/x", "203.0.113.7"),
    ("https://api.example.com?x=1", "api.example.com"),
])
def test_web_host_of_a_good_address(url, host):
    l = Layout("T")
    l.ui.gauge("G", value=0, source=l.web(url, path="a"))
    assert l.hosts == (host,)


# ---- M2: what the static check counts as a declaration ---------------------------------------------
TICK = "other = layout.ui.statTile('Other', value=0)\n\n\n@layout.every(60)\ndef tick():\n    other.value = 1\n"


def test_a_ui_alias_declares_controls(tmp_path):
    ns = build(tmp_path, "ui = layout.ui\ncount = ui.statTile('Count', value=0, keep=True)\n"
                         "plus = ui.button('+1', does=count.add(1))\n" + TICK)
    p = ns["plan"]()
    assert p["count"]["runs"] == "app" and p["button_1"]["runs"] == "app", p


def test_a_group_ui_alias_declares_controls(tmp_path):
    ns = build(tmp_path, "g = layout.ui.group('G')\ngu = g.ui\ncount = gu.statTile('Count', value=0, keep=True)\n"
                         "plus = gu.button('+1', does=count.add(1))\n" + TICK)
    p = ns["plan"]()
    assert p["count"]["runs"] == "app" and p["button_1"]["runs"] == "app", p


def test_a_module_level_action_is_a_declaration(tmp_path):
    ns = build(tmp_path, "count = layout.ui.statTile('Count', value=0, keep=True)\nadd_one = count.add(1)\n"
                         "plus = layout.ui.button('+1', does=add_one)\n" + TICK)
    p = ns["plan"]()
    assert p["count"]["runs"] == "app" and p["button_1"]["runs"] == "app", p


def test_a_module_level_action_used_by_code_is_a_use(tmp_path):
    ns = build(tmp_path, "count = layout.ui.statTile('Count', value=0, keep=True)\nadd_one = count.add(1)\n"
                         "plus = layout.ui.button('+1', does=add_one)\n\n\n@layout.every(60)\ndef tick():\n"
                         "    add_one.run()\n")
    used = smart_static.check(ns["layout"])
    assert "tick" in used["count"] and "add_one" in used["count"], used


def test_a_controls_own_declaration_line_is_never_a_use(tmp_path):
    ns = build(tmp_path, "ui = layout.ui\nc = ui.statTile('C', value=0)\n"
                         "a, b = layout.ui.statTile('A', value=0), layout.ui.statTile('B', value=0)\n"
                         "d: object = layout.ui.statTile('D', value=0)\n"
                         "with layout.ui.group('G') as g:\n    pass\n" + TICK)
    used = smart_static.check(ns["layout"])
    for cid in ("c", "a", "b", "d", "g"):
        assert cid not in used, (cid, used)
