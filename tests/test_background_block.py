"""The layout `background` block (app doc background.md): builder and validation."""

from pathlib import Path

import pytest

from carterkit.layout import Layout
from carterkit import background, catalog
from carterkit.validate import validate_layout

CAT = catalog.build_catalog(Path(__file__).resolve().parent.parent / "carterkit" / "controldocs", include_theme=True)


def validate(layout):
    return validate_layout(layout, CAT)


def _layout(background):
    return {"name": "T", "version": 1,
            "tabs": [{"title": "A", "icon": "star", "grid": {"columns": 1, "rows": 1}, "children": []}],
            "background": background}


def _found(background):
    return [f for f in validate(_layout(background)) if f["kind"] == "bad_background"]


def _errors(background):
    return [f for f in _found(background) if f["severity"] == "error"]


def test_the_doc_examples_are_clean():
    assert _found([
        {"type": "location.visits", "send": {"hub": "tracker", "event": "visit"}},
        {"type": "location.travel", "send": {"hub": "tracker", "event": "location"}, "store": "trips"},
        {"type": "sensors.motion", "interval": 30, "send": {"hub": "tracker", "event": "motion"}},
        {"type": "audio.playback", "keepAlive": True},
    ]) == []
    assert _found([{"type": "location.visits", "store": "visits"}]) == []


def test_every_example_in_the_doc_is_clean():
    """background.md's own `## Examples`, read from the vendored doc: each is a block the app runs."""
    import json
    doc = Path(__file__).resolve().parent.parent / "carterkit" / "controldocs" / "background.md"
    examples = catalog.extract_examples(doc.read_text(encoding="utf-8"))
    assert len(examples) >= 6
    named = set()
    for example in examples:
        block = json.loads("{" + example["json"] + "}")["background"]
        assert _found(block) == [], example["name"]
        named |= {entry["type"] for entry in block}
    assert {"location.live", "sensors.activity", "sensors.steps", "sensors.network", "sensors.headphones"} <= named


def test_the_guide_names_every_type_and_its_code_builds_a_clean_block():
    """docs/background.md: no type missing from its table, and its first block is a layout the app runs."""
    import re
    guide = (Path(__file__).resolve().parent.parent / "docs" / "background.md").read_text(encoding="utf-8")
    for kind in background.TYPES:
        short = "." + kind.split(".", 1)[1]
        assert f"`{kind}`" in guide or f"`sensors{short}`" in guide, kind
    code = re.search(r"```python\n(.*?)\nasync def main", guide, re.S).group(1)
    scope = {}
    exec(code, scope)
    layout = scope["ui"].serve(name="tracker").layout
    assert [e["type"] for e in layout["background"]] == ["location.live", "sensors.activity", "sensors.steps"]
    assert [f for f in validate(layout) if f["severity"] == "error"] == []


def test_the_block_must_be_an_array_of_objects():
    assert any(f["kind"] == "bad_top_level" for f in validate(_layout({"type": "location.visits"})))
    assert _errors(["location.visits"])


def test_an_unknown_type_is_an_error():
    found = _errors([{"type": "location.everything", "store": "x"}])
    assert found and "location.everything" in found[0]["detail"]
    assert _errors([{"store": "x"}])


def test_types_the_app_does_not_run_yet_are_flagged():
    for kind in ("hub.push", "refresh"):
        found = _found([{"type": kind}])
        assert [f["severity"] for f in found] == ["warn"], kind
        assert "not shipped" in found[0]["detail"]


def test_send_needs_a_hub_and_an_event():
    assert _errors([{"type": "location.visits", "send": {"hub": "tracker"}}])
    assert _errors([{"type": "location.visits", "send": "tracker"}])
    assert _errors([{"type": "location.visits", "store": 3}])


def test_readings_that_go_nowhere_are_flagged():
    found = _found([{"type": "sensors.motion"}])
    assert [f["severity"] for f in found] == ["warn"]
    assert _found([{"type": "audio.playback"}]) == []


def test_interval_is_one_second_to_an_hour_and_for_sensors():
    send = {"hub": "h", "event": "e"}
    assert _errors([{"type": "sensors.motion", "interval": "30", "send": send}])
    for bad in (0.1, 7200):
        found = _found([{"type": "sensors.motion", "interval": bad, "send": send}])
        assert [f["severity"] for f in found] == ["warn"], bad
    assert [f["severity"] for f in _found([{"type": "location.visits", "interval": 30, "send": send}])] == ["info"]


def test_keep_alive_is_a_bool_for_music_and_sensors():
    send = {"hub": "h", "event": "e"}
    assert _errors([{"type": "audio.playback", "keepAlive": "yes"}])
    assert [f["severity"] for f in _found([{"type": "location.visits", "keepAlive": True, "send": send}])] == ["info"]
    assert _found([{"type": "sensors.device", "keepAlive": True, "send": send}]) == []


#: The passengers after the first four: what the phone is doing, and what it is connected to.
NEWER_SENSORS = ("sensors.activity", "sensors.steps", "sensors.network", "sensors.headphones")


def test_live_location_and_the_newer_sensors_are_accepted_with_their_kind():
    send = {"hub": "h", "event": "e"}
    assert background.TYPES["location.live"] == "keeper"
    assert _found([{"type": "location.live", "send": send}]) == []
    assert _found([{"type": "location.live", "store": "fixes"}]) == []
    for kind in NEWER_SENSORS:
        assert background.TYPES[kind] == "passenger", kind
        assert _found([{"type": kind, "send": send}]) == [], kind
        assert [f["severity"] for f in _found([{"type": kind}])] == ["warn"], kind   # readings go nowhere


def test_interval_and_keep_alive_apply_to_the_newer_sensors():
    send = {"hub": "h", "event": "e"}
    for kind in NEWER_SENSORS:
        assert _found([{"type": kind, "interval": 60, "keepAlive": True, "send": send}]) == [], kind
        assert _errors([{"type": kind, "interval": "60", "send": send}]), kind
        for bad in (0.1, 7200):
            found = _found([{"type": kind, "interval": bad, "send": send}])
            assert [f["severity"] for f in found] == ["warn"], (kind, bad)
        assert _errors([{"type": kind, "keepAlive": "yes", "send": send}]), kind


def test_live_location_is_a_keeper_that_ignores_interval_and_keep_alive():
    send = {"hub": "h", "event": "e"}
    for key, value in (("interval", 30), ("keepAlive", True)):
        found = _found([{"type": "location.live", key: value, "send": send}])
        assert [f["severity"] for f in found] == ["info"], key
        assert "'location.live' ignores it" in found[0]["detail"]
    assert _errors([{"type": "location.live", "keepAlive": "yes", "send": send}])
    found = _found([{"type": "location.live", "places": _places(1), "send": send}])   # places is for location.places
    assert [f["severity"] for f in found] == ["warn"]


def _places(n, first=0):
    return [{"name": f"p{i}", "latitude": float(i), "longitude": 0.0, "radius": 100} for i in range(first, first + n)]


def test_places_belong_to_location_places_and_need_coordinates():
    send = {"hub": "h", "event": "e"}
    assert _found([{"type": "location.places", "places": _places(2), "send": send}]) == []
    assert _found([{"type": "location.places", "send": send}])                      # no places
    assert _errors([{"type": "location.places", "places": [{"name": "home"}], "send": send}])
    assert _errors([{"type": "location.places", "places": [{"latitude": 95, "longitude": 0}], "send": send}])
    assert _found([{"type": "location.visits", "places": _places(1), "send": send}])  # wrong type


def test_more_than_twenty_places_is_an_error():
    send = {"hub": "h", "event": "e"}
    assert _errors([{"type": "location.places", "places": _places(20), "send": send}]) == []
    found = _errors([{"type": "location.places", "places": _places(21), "send": send}])
    assert found and "20" in found[0]["detail"]


def test_a_type_listed_twice_is_flagged():
    send = {"hub": "h", "event": "e"}
    found = _found([{"type": "location.visits", "send": send}, {"type": "location.visits", "store": "v"}])
    assert [f["severity"] for f in found] == ["warn"]


def test_the_builder_writes_the_block():
    with Layout("Tracker", id="tracker", cols=2, rows=2) as ui:
        ui.background("location.visits", hub="tracker", event="visit")
        ui.background("sensors.motion", hub="tracker", event="motion", interval=30, store="motion")
        ui.background("audio.playback", keep_alive=True)
        ui.background("location.places", hub="tracker", event="place",
                      places=[{"name": "Home", "latitude": 45.5, "longitude": -73.6, "radius": 150}])
    block = ui.layout["background"]
    assert block[0] == {"type": "location.visits", "send": {"hub": "tracker", "event": "visit"}}
    assert block[1] == {"type": "sensors.motion", "send": {"hub": "tracker", "event": "motion"},
                        "store": "motion", "interval": 30}
    assert block[2] == {"type": "audio.playback", "keepAlive": True}
    assert block[3]["places"][0]["name"] == "Home"
    assert [f for f in validate(ui.layout) if f["kind"] == "bad_background"] == []


def test_the_builder_writes_live_location_and_the_newer_sensors():
    with Layout("Tracker", id="tracker", cols=2, rows=2) as ui:
        ui.background("location.live", hub="tracker", event="fix")
        ui.background("sensors.steps", store="steps", keep_alive=True)
        for kind in ("sensors.activity", "sensors.network", "sensors.headphones"):
            ui.background(kind, hub="tracker", event=kind.split(".")[1], interval=60)
    block = ui.layout["background"]
    assert block[0] == {"type": "location.live", "send": {"hub": "tracker", "event": "fix"}}
    assert block[1] == {"type": "sensors.steps", "store": "steps", "keepAlive": True}
    assert block[4] == {"type": "sensors.headphones", "send": {"hub": "tracker", "event": "headphones"},
                        "interval": 60}
    assert [f for f in validate(ui.layout) if f["kind"] == "bad_background"] == []


def test_the_builder_refuses_what_validate_would():
    with Layout("T", id="t", cols=2, rows=2) as ui:
        with pytest.raises(ValueError):
            ui.background("location.everything", store="x")
        with pytest.raises(ValueError):
            ui.background("location.visits", hub="tracker")            # hub without event
        with pytest.raises(ValueError):
            ui.background("hub.push")                                  # not shipped in the app
        with pytest.raises(ValueError):
            ui.background("location.visits", store="v", places=[{"latitude": 1, "longitude": 2}])
