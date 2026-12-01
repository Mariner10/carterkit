"""The surfaces outside the app, from a smart layout: a Home or Lock Screen widget, the Live Activity, the
lock-screen banner and Control Center tiles, named by control handle and written as the app's `glance` block."""
import json
import os
import re

import pytest

import carterkit
from carterkit import Layout, phone, project, smart
from carterkit.smart import LayoutError, WIDGET_SIZES, LIVE_ROWS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = phone.find_engine()


@pytest.fixture
def presses(monkeypatch):
    """The day CAR-TER runs a smart layout's buttons from a surface: one switch."""
    monkeypatch.setattr(smart, "SURFACE_PRESSES", True)


def says(fn, *parts):
    with pytest.raises(LayoutError) as e:
        fn()
    for part in parts:
        assert part in str(e.value), str(e.value)


def make():
    layout = Layout("Oven", id="oven")
    layout.theme(accent="#FF9F0A")
    temp = layout.ui.gauge("Temp", value=20, min=0, max=300)
    done = layout.ui.progressRing("Done", value=0, min=0, max=100)
    state = layout.ui.statusLight("State", value="online")
    light = layout.ui.toggle("Light", value=False, keep=True)
    start = layout.ui.button("Start")
    target = layout.ui.stepper("Target", value=180, min=50, max=250, step=10, keep=True)
    return layout, temp, done, state, light, start, target


def test_widgets(presses):
    layout, temp, done, state, light, start, target = make()
    layout.widget(temp, size="small")
    layout.widget([temp, done], state, [light, target], title="Oven now", size="large", icon="flame")
    layout.widget([temp, done], size="lock")
    g = layout.to_dict()["glance"]
    assert g["title"] == "Oven" and g["tint"] == "#FF9F0A" and g["hero"] == "temp"
    assert g["widgets"] == [
        {"id": "oven_small", "title": "Oven", "families": ["systemSmall"],
         "scene": {"rows": [[{"tile": "gauge", "control": "temp"}]]}},
        {"id": "oven_now_large", "title": "Oven now", "icon": "flame", "families": ["systemLarge"],
         "scene": {"rows": [[{"tile": "gauge", "control": "temp"}, {"tile": "ring", "control": "done"}],
                            [{"tile": "light", "control": "state"}],
                            [{"tile": "toggle", "control": "light"}, {"tile": "step", "control": "target", "delta": 10}]]}},
        {"id": "oven_lock", "title": "Oven", "families": ["accessoryRectangular"],
         "scene": {"rows": [[{"tile": "value", "control": "temp"}, {"tile": "value", "control": "done"}]]}}]
    found = carterkit.validate_layout(json.loads(json.dumps(layout.to_dict())))
    assert [f for f in found if f["severity"] in ("error", "warn")] == []


def test_widget_refusals():
    layout, temp, done, state, light, start, target = make()
    says(lambda: layout.widget(), "at least one control", "layout.widget(")
    says(lambda: layout.widget(temp, size="huge"), "small, medium, large, lock, circle, inline")
    says(lambda: layout.widget(temp, done, size="small"), "one row", "medium")
    says(lambda: layout.widget(temp, done, size="circle"), "one control")
    says(lambda: layout.widget("temp"), "control", "'temp'")
    says(lambda: layout.widget(temp, colour="red"), "title, size, id, icon")
    other = Layout("Other")
    says(lambda: other.widget(temp), "another layout")
    with layout.ui.group("G") as g:
        pass
    says(lambda: layout.widget(g), "group")
    layout.widget(temp, size="small")
    says(lambda: layout.widget(done, size="small"), "already", "id=")
    layout.widget(done, size="small", id="done_small")


def test_live_activity_and_lock_screen(presses):
    layout, temp, done, state, light, start, target = make()
    layout.live_activity(done, buttons=[start, light])
    layout.lock_screen([temp, done], state)
    g = layout.to_dict()["glance"]
    assert g["liveActivity"] is True and g["hero"] == "done"
    assert g["island"] == {"compactLeading": {"tile": "icon"}, "compactTrailing": {"tile": "ring", "control": "done"},
                           "minimal": {"tile": "ring", "control": "done"},
                           "expanded": {"bottom": {"rows": [[{"tile": "ring", "control": "done"}],
                                                            [{"tile": "button", "control": "start"},
                                                             {"tile": "toggle", "control": "light"}]]}}}
    assert g["lockScreen"] == {"rows": [[{"tile": "gauge", "control": "temp"}, {"tile": "ring", "control": "done"}],
                                        [{"tile": "light", "control": "state"}]]}
    found = carterkit.validate_layout(json.loads(json.dumps(layout.to_dict())))
    assert [f for f in found if f["severity"] in ("error", "warn")] == []
    layout, temp, done, state, light, start, target = make()
    says(lambda: layout.live_activity(temp, done, state), "%d rows" % LIVE_ROWS)
    says(lambda: layout.live_activity(temp, buttons=[done]), "buttons=", "button, toggle, stepper or slider")
    says(lambda: layout.live_activity(), "at least one control")
    layout.live_activity(temp, tier="realtime")
    says(lambda: layout.live_activity(done), "once")
    assert layout.to_dict()["glance"]["live"] == {"tier": "realtime"}
    says(lambda: Layout("T").live_activity(temp, tier="fast"), "realtime, fresh, periodic, manual")
    alone = Layout("Alone")
    n = alone.ui.statTile("N", value=0)
    alone.lock_screen(n)                                # the banner is the Live Activity's: it turns it on
    assert alone.to_dict()["glance"]["liveActivity"] is True


def test_control_center(presses):
    layout, temp, done, state, light, start, target = make()
    layout.control_center(light, icon="lightbulb")
    layout.control_center(start, label="Start oven")
    layout.control_center(target, step=10)
    layout.control_center(target, step=-10, label="Cooler")
    assert layout.to_dict()["glance"]["controls"] == [
        {"id": "light", "kind": "toggle", "label": "Light", "icon": "lightbulb", "control": "light"},
        {"id": "start", "kind": "button", "label": "Start oven", "control": "start"},
        {"id": "target_up", "kind": "step", "label": "Target +10", "control": "target", "delta": 10},
        {"id": "target_down", "kind": "step", "label": "Cooler", "control": "target", "delta": -10}]
    says(lambda: layout.control_center(target), "step=")
    says(lambda: layout.control_center(temp), "toggle, a button, a stepper or a slider", "gauge")
    says(lambda: layout.control_center(light), "already")
    says(lambda: layout.control_center(start, step=1), "step=", "stepper or slider")
    says(lambda: layout.control_center(target, step=0), "step=")
    found = carterkit.validate_layout(json.loads(json.dumps(layout.to_dict())))
    assert [f for f in found if f["severity"] in ("error", "warn")] == []


def test_surfaces_show_values_only_in_this_version():
    assert smart.SURFACE_PRESSES is False
    layout, temp, done, state, light, start, target = make()
    later = "surfaces can show values in this version; buttons on them arrive with a later CAR-TER"
    says(lambda: layout.control_center(light), later)
    says(lambda: layout.control_center(start), later)
    says(lambda: layout.live_activity(done, buttons=[start]), later)
    says(lambda: layout.widget([temp, start]), "Start is a button", later)
    says(lambda: layout.lock_screen(start), later)
    assert "glance" not in layout.to_dict()                       # a refusal leaves nothing behind
    layout.widget([temp, light, target], size="medium")           # a toggle or stepper still shows what it holds
    layout.live_activity(done, light)
    layout.lock_screen(target)
    g = layout.to_dict()["glance"]
    assert g["widgets"][0]["scene"]["rows"] == [[{"tile": "gauge", "control": "temp"}, {"tile": "value", "control": "light"},
                                                 {"tile": "value", "control": "target"}]]
    assert "controls" not in g
    text = json.dumps(g)
    for kind in ("toggle", "button", "step"):
        assert '"tile": "%s"' % kind not in text
    found = carterkit.validate_layout(json.loads(json.dumps(layout.to_dict())))
    assert [f for f in found if f["severity"] in ("error", "warn")] == []


def test_the_refusal_is_a_build_error_in_both_sandboxes(tmp_path):
    text = ('from carterkit import Layout\nlayout = Layout("T")\nn = layout.ui.statTile("N", value=0, keep=True)\n'
            'plus = layout.ui.button("Plus", does=n.add(1))\nlayout.control_center(plus)\n')
    p = tmp_path / "main.py"
    p.write_text(text)
    for sandbox in ("python",) + (("engine",) if ENGINE else ()):
        errs = [f for f in project.check(str(p), sandbox=sandbox) if f["severity"] == "error"]
        assert errs and "buttons on them arrive with a later CAR-TER" in errs[0]["detail"], (sandbox, errs)


def test_no_surface_no_glance_block():
    layout = Layout("Plain")
    layout.ui.statTile("N", value=0)
    assert "glance" not in layout.to_dict()


def test_limits_are_the_documented_ones():
    docs = os.path.join(ROOT, "carterkit", "controldocs")

    def constraints(name):
        text = open(os.path.join(docs, name + ".md"), encoding="utf-8").read()
        return json.loads(re.search(r"^constraints: (\{.*\})$", text, re.M).group(1))
    fam = constraints("widgets")["families"]
    for size, (family, rows, tiles) in WIDGET_SIZES.items():
        assert family in fam, size
        assert fam[family].get("maxRows") == rows and fam[family].get("maxTiles") == tiles, size
    assert constraints("live-activity")["limits"]["expandedBottomMaxRows"] == LIVE_ROWS
    assert set(constraints("live-activity")["liveness"]["tiers"]) == set(carterkit.glance.LIVE_TIERS)


SURFACES = os.path.join(ROOT, "examples", "start", "surfaces.py")


def test_the_start_example(tmp_path):
    found = project.check(SURFACES)
    assert [f for f in found if f["severity"] != "info"] == [], found
    assert project.needs_logic(SURFACES) is False
    g = project.layout_of(SURFACES)["glance"]
    assert g["widgets"] and g["liveActivity"] is True and g["lockScreen"] and "controls" not in g
    assert not re.search(r'"tile": "(toggle|button|step)"', json.dumps(g))


@pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")
def test_the_engine_builds_the_same_surfaces():
    assert project.build_bytes(SURFACES, sandbox="engine") == project.build_bytes(SURFACES, sandbox="python")


def test_naming_a_control_for_a_surface_is_not_a_use(tmp_path):
    p = tmp_path / "s.py"
    p.write_text(open(SURFACES).read() + "\n\ndef later():\n    return total.value\n")
    report = project.logic_report(SURFACES, sandbox="python")
    assert set(v["runs"] for v in report["controls"].values()) == {"app"}
    assert project.logic_report(str(p), sandbox="python")["controls"]["today"]["runs"] == "logic"     # real code still counts
