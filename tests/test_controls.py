"""Tests for controls.py — typed builders generated from the bundled catalog."""

import pytest

import carterkit
from carterkit import build, control


def test_build_gauge_returns_valid_control():
    g = build.gauge(id="cpu", min=0, max=100, position=[0, 0], span=[2, 2])
    assert g["type"] == "gauge" and g["id"] == "cpu"
    assert g["position"] == [0, 0] and g["span"] == [2, 2]
    assert g["min"] == 0 and g["max"] == 100


def test_snake_case_alias_maps_to_camel_type():
    assert build.color_picker(id="tint")["type"] == "colorPicker"
    assert build.status_light(id="s")["type"] == "statusLight"


def test_unknown_control_raises():
    with pytest.raises(AttributeError):
        build.frobnicator  # noqa: B018


def test_bad_enum_value_raises():
    with pytest.raises(ValueError):
        build.gauge(id="g", gaugeStyle="triangular")  # gaugeStyle is half|full


def test_good_enum_value_ok():
    assert build.gauge(id="g", gaugeStyle="full")["gaugeStyle"] == "full"


def test_control_factory_unknown_type():
    with pytest.raises(ValueError):
        control("nope", id="x")


def test_builder_doc_comes_from_controldocs():
    doc = build.gauge.__doc__
    assert "catalog type `gauge`" in doc and "gaugeStyle (" in doc


def test_types_listing_nonempty():
    types = build.types()
    assert "gauge" in types and "button" in types and "colorPicker" in types


def test_built_controls_validate_clean():
    b = carterkit.LayoutBuffer.blank(columns=4, rows=4)
    b.add_control(build.gauge(id="cpu", min=0, max=100), default_span=[2, 2])
    b.add_control(build.button(id="go", label="Go"))
    errs = [f for f in carterkit.validate_layout(b.layout) if f["severity"] == "error"]
    assert errs == [], errs


# kit-newctl, aif-8jdd6.2: a field its doc files under a group (`group: pinboardConfig`) is read by the app only
# inside that object. Passed as a plain keyword it was written at the top level, where the app ignores it: a pin
# board built with items=[...] showed no items, and validate_layout said nothing.
def test_a_grouped_field_passed_flat_lands_in_its_group():
    pin = build.pinboard(id="plan", surfaceAspect=2.0, paletteLabel="Devices", items=[{"id": "lamp", "label": "Lamp"}])
    assert pin["pinboardConfig"] == {"surfaceAspect": 2.0, "paletteLabel": "Devices",
                                     "items": [{"id": "lamp", "label": "Lamp"}]}
    assert not {"surfaceAspect", "paletteLabel", "items"} & set(pin)
    assert pin["type"] == "pinboard" and pin["id"] == "plan"


def test_the_group_object_given_whole_wins_over_a_flat_keyword():
    pin = build.pinboard(id="plan", surfaceAspect=2.0, pinboardConfig={"surfaceAspect": 1.6, "hidePalette": True})
    assert pin["pinboardConfig"] == {"surfaceAspect": 1.6, "hidePalette": True}
    assert "surfaceAspect" not in pin


def test_top_level_fields_and_unknown_props_stay_where_they_are():
    pin = build.pinboard(id="plan", label="Home", controlHeight=560, somethingNew=1)
    assert pin["label"] == "Home" and pin["controlHeight"] == 560 and pin["somethingNew"] == 1
    assert "pinboardConfig" not in pin


def test_the_layout_builder_folds_grouped_fields_too():
    from carterkit import Layout
    ui = Layout("t")
    ui.sortboard("board", columns=3, items=[{"id": "a", "label": "A"}])
    board = ui.layout["tabs"][0]["children"][0]
    assert board["sortboardConfig"]["columns"] == 3 and "columns" not in board
