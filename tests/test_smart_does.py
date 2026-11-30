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
    assert p["plus"]["runs"] == "app"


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
