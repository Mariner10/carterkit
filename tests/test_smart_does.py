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
    assert l.ui.gauge("G", value=0, keep=True, source=s)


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
    ns = build(tmp_path, "g = layout.ui.gauge('G', value=0, keep=True, source=layout.web('https://a.example/x', path='a'))\n")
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
        assert ("source: Any" in sig) == bool(k["receives"]), name
        assert ("does: Any" in sig) == bool(k["emits"]), name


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
