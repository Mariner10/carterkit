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
    from carterkit.layout import Layout
    ui = Layout("t")
    ui.sortboard("board", columns=3, items=[{"id": "a", "label": "A"}])
    board = ui.layout["tabs"][0]["children"][0]
    assert board["sortboardConfig"]["columns"] == 3 and "columns" not in board


# kit-hub, aif-ztou6 (kit-lead's job 3, re-vendored at CAR-TER 8d97a6f07): proven against the vendored docs
# for every kind, not only the pin and sort boards. Each field a doc files under a group object
# (`group: pinboardConfig`) is decoded by the app only inside that object (CAR-TER PinboardConfig.swift
# and SortboardConfig.swift hold items, events, background, zones, columns and the palette fields; the
# control itself has none of them), so both builders must write it there.
def _grouped_fields():
    """(kind, field, group, a value the builder accepts) for every grouped doc field."""
    from carterkit.controls import _catalog
    for kind, spec in sorted(_catalog().items()):
        top = {f["name"] for f in spec.get("fields", []) if not f.get("group")}
        for f in spec.get("fields", []):
            group = f.get("group")
            if group and "." not in group and f["name"] not in top and f["name"] != group:
                yield kind, f["name"], group, (f["values"][0] if f.get("values") else "SENTINEL")


def test_every_grouped_doc_field_lands_in_its_group_from_both_builders():
    from carterkit.layout import Layout
    from carterkit.controls import control
    fields = list(_grouped_fields())
    kinds = {k for k, _, _, _ in fields}
    assert {"pinboard", "sortboard"} <= kinds and len(fields) > 20
    wrong = []
    for kind, name, group, value in fields:
        made = control(kind, id="c", **{name: value})
        if made.get(group, {}).get(name) != value or name in made:
            wrong.append(f"build {kind}.{name}")
    for kind in sorted({"pinboard", "sortboard"}):
        given = {n: v for k, n, _, v in fields if k == kind}
        ui = Layout("t", cols=4, rows=8)
        getattr(ui, kind)("c", **given)
        made = ui.layout["tabs"][0]["children"][0]
        group = f"{kind}Config"
        for n, v in given.items():
            if made.get(group, {}).get(n) != v or n in made:
                wrong.append(f"ui {kind}.{n}")
    assert not wrong, wrong


def test_pin_and_sort_board_groups_match_the_app_models():
    """The fields the app's config models decode (CAR-TER 8d97a6f07); a re-vendor that moves one fails here."""
    want = {"pinboard": {"items", "background", "surfaceAspect", "searchable", "paletteLabel", "hidePalette", "events"},
            "sortboard": {"items", "zones", "searchable", "paletteLabel", "hidePalette", "columns", "events"}}
    got: dict = {}
    for kind, name, group, _ in _grouped_fields():
        if kind in want:
            assert group == f"{kind}Config", (kind, name, group)
            got.setdefault(kind, set()).add(name)
    assert got == want
