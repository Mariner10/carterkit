"""Tests for validate.py — schema-driven layout linting against the real catalog."""

from pathlib import Path

from carterkit import catalog
from carterkit import validate

DOCS = Path(__file__).parent.parent / "carterkit" / "controldocs"
CAT = catalog.build_catalog(DOCS, include_theme=True)


def _layout(children, columns=4, rows=4):
    return {"name": "T", "version": 1,
            "tabs": [{"title": "Main", "icon": "house.fill",
                      "grid": {"columns": columns, "rows": rows},
                      "children": children}]}


def _kinds(findings):
    return {f["kind"] for f in findings}


def test_clean_layout_no_errors():
    layout = _layout([
        {"type": "gauge", "id": "bat", "position": [0, 0], "span": [2, 2],
         "min": 0, "max": 100, "label": "Battery", "tint": "#34C759",
         "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast",
                   "valuePath": "battery"}]},
        {"type": "button", "id": "go", "position": [0, 2], "label": "Go", "style": "ghost"},
    ])
    findings = validate.validate_layout(layout, CAT)
    errors = [f for f in findings if f["severity"] == "error"]
    assert errors == [], errors


def test_missing_top_level_fields():
    findings = validate.validate_layout({"tabs": []}, CAT)
    details = " ".join(f["detail"] for f in findings)
    assert "name" in details and "version" in details


def test_duplicate_id():
    layout = _layout([
        {"type": "button", "id": "x", "position": [0, 0]},
        {"type": "button", "id": "x", "position": [0, 1]},
    ])
    assert "duplicate_id" in _kinds(validate.validate_layout(layout, CAT))


def test_unknown_type():
    layout = _layout([{"type": "frobnicator", "id": "f", "position": [0, 0]}])
    assert "unknown_type" in _kinds(validate.validate_layout(layout, CAT))


def test_bad_enum_value():
    # An unrecognized enum is a WARNING, not an error: the app never rejects a layout
    # for one — it renders the control with the field's default. The message still names
    # the accepted values so lint readers catch the typo.
    layout = _layout([{"type": "button", "id": "b", "position": [0, 0],
                       "style": "sparkly"}])
    findings = validate.validate_layout(layout, CAT)
    assert "bad_enum" in _kinds(findings)
    enum = [f for f in findings if f["kind"] == "bad_enum"]
    assert all(f["severity"] == "warn" for f in enum)
    assert any("filled" in f["detail"] for f in enum)  # accepted values named


def test_parameterized_enum_ok():
    # `formatValue: "decimal:2"` is a real parameterized format — the base token matches.
    layout = _layout([{"type": "slider", "id": "s", "position": [0, 0],
                       "formatValue": "decimal:2"}])
    findings = validate.validate_layout(layout, CAT)
    assert not any(f["kind"] == "bad_enum" for f in findings)


def test_segmented_stars_style_is_a_known_value():
    # carter-089r: segmentedControl style 'stars' (tap-a-star rating) is in the app's
    # ControlDocs/segmented.md, so it must not be flagged as a bad enum value.
    layout = _layout([{"type": "segmentedControl", "id": "rate", "position": [0, 0],
                       "span": [4, 1], "options": ["1", "2", "3", "4", "5"],
                       "style": "stars"}])
    findings = validate.validate_layout(layout, CAT)
    assert not any(f["kind"] == "bad_enum" for f in findings), findings
    assert not [f for f in findings if f["severity"] == "error"], findings


def test_unknown_field_is_warning():
    layout = _layout([{"type": "button", "id": "b", "position": [0, 0],
                       "flooberity": 7}])
    findings = validate.validate_layout(layout, CAT)
    uf = [f for f in findings if f["kind"] == "unknown_field"]
    assert uf and uf[0]["severity"] == "warn"


def test_grid_overlap_detected():
    layout = _layout([
        {"type": "button", "id": "a", "position": [0, 0], "span": [1, 2]},
        {"type": "button", "id": "b", "position": [0, 1]},
    ])
    assert "overlap" in _kinds(validate.validate_layout(layout, CAT))


def test_group_recursion_and_nested_ids():
    layout = _layout([
        {"type": "group", "id": "g", "position": [0, 0], "span": [2, 2],
         "grid": {"columns": 2, "rows": 2}, "children": [
             {"type": "toggle", "id": "dup", "position": [0, 0]},
         ]},
        {"type": "toggle", "id": "dup", "position": [0, 2]},
    ])
    # nested + top-level share id 'dup' -> duplicate
    assert "duplicate_id" in _kinds(validate.validate_layout(layout, CAT))


def test_format_findings_clean():
    assert "No issues" in validate.format_findings([])


def test_keep_awake_must_be_bool():
    from carterkit.validate import validate_layout
    base = {"name": "K", "version": 1, "tabs": []}
    assert not [f for f in validate_layout({**base, "keepAwake": True}, {})
                if f["kind"] == "bad_top_level"]
    bad = [f for f in validate_layout({**base, "keepAwake": "true"}, {})
           if f["kind"] == "bad_top_level"]
    assert bad and "keepAwake" in bad[0]["detail"]


def test_batch_publishers_must_be_bool_and_needs_publishers():
    from carterkit.validate import validate_layout
    base = {"name": "B", "version": 1, "tabs": []}
    bad = [f for f in validate_layout({**base, "batchPublishers": "yes"}, {})
           if f["kind"] == "bad_top_level"]
    assert bad and "batchPublishers" in bad[0]["detail"]
    lonely = [f for f in validate_layout({**base, "batchPublishers": True}, {})
              if f["kind"] == "bad_top_level"]
    assert lonely and lonely[0]["severity"] == "info"
    ok = [f for f in validate_layout({**base, "batchPublishers": True,
                                      "publishers": [{"sensor": "motion"}]}, {})
          if f["kind"] == "bad_top_level"]
    assert not ok


# ── glance v2 — the layout projected onto iOS surfaces ───────────────────────
#
# Severity follows what iOS does with the mistake: a missing control id means the
# tile is quietly omitted (warn), while a `step` with nothing to step is a button
# the user can press forever with no effect (error).

def _glance_layout(glance):
    layout = _layout([
        {"type": "gauge", "id": "cpu", "position": [0, 0], "min": 0, "max": 100,
         "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast",
                   "valuePath": "cpu"}]},
        {"type": "toggle", "id": "lights", "position": [0, 1]},
    ])
    layout["glance"] = glance
    return layout


def _glance_findings(glance):
    return [f for f in validate.validate_layout(_glance_layout(glance), CAT)
            if f["kind"].startswith("bad_glance")]


def _codes(glance):
    return {f["kind"] for f in _glance_findings(glance)}


def test_glance_tiles_and_controls_flag_missing_control_ids():
    codes = _codes({
        "hero": "ghost",
        "controls": [{"id": "c", "kind": "toggle", "control": "nope", "valueControl": "gone"}],
        "widgets": [{"id": "w", "scene": {"rows": [[{"tile": "gauge", "control": "absent"}]]}}],
    })
    assert codes == {"bad_glance"}
    details = " ".join(f["detail"] for f in _glance_findings({
        "widgets": [{"id": "w", "scene": {"rows": [[{"tile": "gauge", "control": "absent"}]]}}]}))
    assert "absent" in details


def test_glance_known_control_ids_are_clean():
    assert _codes({
        "hero": "cpu", "slots": ["lights"],
        "controls": [{"id": "c", "kind": "toggle", "control": "lights", "valueControl": "cpu"}],
        "widgets": [{"id": "w", "families": ["systemSmall"],
                     "scene": {"rows": [[{"tile": "gauge", "control": "cpu"}]]}}],
        "island": {"compactTrailing": {"tile": "ring", "control": "cpu"}},
        "lockScreen": {"rows": [[{"tile": "value", "control": "cpu"}]]},
        "live": {"tier": "periodic"},
    }) == set()


def test_glance_unknown_tile_kind_warns():
    findings = _glance_findings({"widgets": [{"id": "w", "scene": {
        "rows": [[{"tile": "chart", "control": "cpu"}]]}}]})
    assert [f["kind"] for f in findings] == ["bad_glance_tile"]
    assert findings[0]["severity"] == "warn" and "chart" in findings[0]["detail"]


def test_step_cycle_and_set_need_a_control_to_drive():
    for kind in ("step", "cycle", "set"):
        findings = _glance_findings({"controls": [{"id": "c", "kind": kind,
                                                   "states": [{"value": 1}, {"value": 2}]}]})
        errors = [f for f in findings if f["severity"] == "error"]
        assert errors and errors[0]["kind"] == "bad_glance_control"
        assert "control" in errors[0]["detail"]


def test_cycle_needs_at_least_two_states():
    findings = _glance_findings({"controls": [
        {"id": "fan", "kind": "cycle", "control": "lights", "states": [{"value": "off"}]}]})
    errors = [f for f in findings if f["severity"] == "error"]
    assert errors and "two states" in errors[0]["detail"]
    assert not [f for f in _glance_findings({"controls": [
        {"id": "fan", "kind": "cycle", "control": "lights",
         "states": [{"value": "off"}, {"value": "on"}]}]}) if f["severity"] == "error"]


def test_non_numeric_delta_is_an_error_on_controls_and_tiles():
    control = [f for f in _glance_findings({"controls": [
        {"id": "up", "kind": "step", "control": "cpu", "delta": "10"}]})
        if f["severity"] == "error"]
    assert control and control[0]["kind"] == "bad_glance_control"
    tile = [f for f in _glance_findings({"widgets": [{"id": "w", "scene": {
        "rows": [[{"tile": "step", "control": "cpu", "delta": "10"}]]}}]})
        if f["severity"] == "error"]
    assert tile and tile[0]["kind"] == "bad_glance_control"


def test_unknown_widget_family_warns():
    findings = _glance_findings({"widgets": [
        {"id": "w", "families": ["systemSmall", "systemHuge"],
         "scene": {"rows": [[{"tile": "value", "control": "cpu"}]]}}]})
    assert [f["kind"] for f in findings] == ["bad_glance_family"]
    assert "systemHuge" in findings[0]["detail"]


def test_unknown_live_tier_warns():
    findings = _glance_findings({"live": {"tier": "instant"}})
    assert [f["kind"] for f in findings] == ["bad_glance_live"]
    assert findings[0]["severity"] == "warn"


def test_single_tile_island_region_given_a_scene_warns():
    findings = _glance_findings({"island": {
        "minimal": {"rows": [[{"tile": "light", "control": "cpu"}]]}}})
    assert "bad_glance_island" in {f["kind"] for f in findings}
    # the expanded bottom legitimately takes a scene
    assert not _glance_findings({"island": {"expanded": {
        "bottom": {"rows": [[{"tile": "gauge", "control": "cpu"}]]}}}})


def test_span_wider_than_the_scene_warns():
    findings = _glance_findings({"widgets": [{"id": "w", "scene": {
        "rows": [[{"tile": "gauge", "control": "cpu"}, {"tile": "gauge", "control": "lights"}],
                 [{"tile": "sparkline", "control": "cpu", "span": 5}]]}}]})
    spans = [f for f in findings if f["kind"] == "bad_glance_span"]
    assert spans and "5" in spans[0]["detail"]
    # a spanning tile that exactly fills the row is fine
    assert not _glance_findings({"widgets": [{"id": "w", "scene": {
        "rows": [[{"tile": "gauge", "control": "cpu"}, {"tile": "gauge", "control": "lights"}],
                 [{"tile": "sparkline", "control": "cpu", "span": 2}]]}}]})


def test_declared_columns_are_respected_over_the_longest_row():
    assert not _glance_findings({"widgets": [{"id": "w", "scene": {
        "columns": 4, "rows": [[{"tile": "gauge", "control": "cpu", "span": 4}]]}}]})


def test_glance_validation_survives_malformed_json():
    """A linter that raises on bad input is useless — every branch must tolerate
    whatever a hand-written or LLM-written layout throws at it."""
    for glance in ({"controls": "nope"}, {"widgets": [None]}, {"island": 4},
                   {"widgets": [{"id": "w", "scene": {"rows": "no"}}]},
                   {"widgets": [{"id": "w", "scene": {"rows": [["tile"]]}}]},
                   {"lockScreen": []}, {"live": {"tier": None}}):
        validate.validate_layout(_glance_layout(glance), CAT)


def _one_label(**fields):
    ctrl = {"type": "label", "id": "fern", "position": [0, 0], **fields}
    return {"name": "t", "tabs": [{"name": "T", "grid": {"columns": 2, "rows": 2},
                                   "children": [ctrl]}]}


def test_relative_format_lint():
    from carterkit.validate import validate_layout
    kinds = lambda lay: {f["kind"] for f in validate_layout(lay, CAT)}
    ok = kinds(_one_label(formatValue="relative:day", placeholder="Not watered yet"))
    assert "bad_relative_format" not in ok and "unknown_field" not in ok
    assert "bad_relative_format" in kinds(_one_label(formatValue="relative:days"))
    gauge = _one_label(formatValue="relative")
    gauge["tabs"][0]["children"][0].update({"type": "gauge", "min": 0, "max": 1})
    assert "relative_format_type" in kinds(gauge)


# carter-eqd — the control `unit` field (values.md "Units").
def _unit_layout(ctype, unit):
    return {"name": "U", "version": 1, "tabs": [{"title": "A", "grid": {"columns": 4, "rows": 4},
            "children": [{"type": ctype, "id": "c", "position": [0, 0], "unit": unit}]}]}


def _unit_kinds(ctype, unit):
    from carterkit import validate_layout
    return [f["kind"] for f in validate_layout(_unit_layout(ctype, unit))]


def test_known_units_and_symbols_are_clean():
    for ctype in ("gauge", "label", "progressRing"):
        for unit in ("celsius", "Celsius", "°F", "km/h", "percent"):
            kinds = _unit_kinds(ctype, unit)
            assert "unknown_field" not in kinds and "unit_typo" not in kinds, (ctype, unit, kinds)


def test_literal_unit_is_allowed():
    assert "unit_typo" not in _unit_kinds("gauge", "dBFS")
    assert "unit_typo" not in _unit_kinds("label", "°/s")


def test_probable_unit_typo_warns():
    from carterkit import validate_layout
    found = [f for f in validate_layout(_unit_layout("gauge", "celcius")) if f["kind"] == "unit_typo"]
    assert found and found[0]["severity"] == "warn" and "'celsius'" in found[0]["detail"]
    assert "unit_typo" in _unit_kinds("progressRing", "kilometersperhr")
    assert "bad_unit" in _unit_kinds("label", 5)


# carter-pby — a "<your-token>" template slot is not an embedded credential.
def test_embedded_secret_skips_template_placeholders():
    from carterkit import validate_layout

    def lay(tok):
        return {"name": "S", "version": 1,
                "connection": {"url": "wss://relay.example.net", "token": tok},
                "tabs": [{"title": "A", "icon": "house", "grid": {"columns": 2, "rows": 2},
                          "children": []}]}
    kinds = lambda tok: {f["kind"] for f in validate_layout(lay(tok))}
    assert "embedded_secret" not in kinds("<your-token>")
    assert "embedded_secret" in kinds("abc123realtoken")


# carter-avv — sync `staleAfter` and layout `liveness` (sync.md / layout-config.md).
def _stale_layout(stale=None, liveness=None):
    sync = {"method": "meshsocket", "event": "broadcast", "valuePath": "v"}
    if stale is not None:
        sync["staleAfter"] = stale
    lay = {"name": "S", "version": 1, "tabs": [{"title": "A", "icon": "house",
           "grid": {"columns": 2, "rows": 2},
           "children": [{"type": "label", "id": "a", "position": [0, 0], "sync": [sync]}]}]}
    if liveness is not None:
        lay["liveness"] = liveness
    return lay


def _stale_kinds(**kw):
    from carterkit import validate_layout
    return [f["kind"] for f in validate_layout(_stale_layout(**kw))]


def test_stale_after_and_liveness_are_known_fields():
    kinds = _stale_kinds(stale=120, liveness={"staleAfter": 60})
    assert "unknown_field" not in kinds and "bad_stale_after" not in kinds
    assert "bad_stale_after" not in _stale_kinds(stale=0, liveness={"staleAfter": 86400})


def test_stale_after_out_of_range_warns():
    from carterkit import validate_layout
    for bad in (-1, "120", True, 90000):
        found = [f for f in validate_layout(_stale_layout(stale=bad)) if f["kind"] == "bad_stale_after"]
        assert found and found[0]["severity"] == "warn", bad
    assert "bad_stale_after" in _stale_kinds(liveness={"staleAfter": 100000})
    assert "bad_liveness" in _stale_kinds(liveness=5)
    assert "unknown_field" in _stale_kinds(liveness={"stale": 5})


# carter-akc — every per-element action carrier gets the dead_action lint, and the
# remedy for a payload that already carries msg_type is event 'broadcast_request'.
def _action_layout(ctype, akey, action):
    return {"name": "A", "version": 1, "tabs": [{"title": "A", "icon": "house",
            "grid": {"columns": 4, "rows": 4},
            "children": [{"type": ctype, "id": "c", "position": [0, 0], akey: action}]}]}


def test_dead_action_covers_every_secondary_carrier():
    from carterkit import validate_layout
    from carterkit.validate import SECONDARY_ACTION_KEYS
    for ctype, akey in (("boxPlot", "boxAction"), ("chord", "arcAction"),
                        ("heatmap", "cellAction"), ("treemap", "itemAction"),
                        ("gantt", "taskAction"), ("pieChart", "sliceAction")):
        assert akey in SECONDARY_ACTION_KEYS
        lay = _action_layout(ctype, akey, {"event": "set_power"})
        assert "dead_action" in {f["kind"] for f in validate_layout(lay)}, akey
        ok = _action_layout(ctype, akey, {"event": "broadcast_request",
                                          "payload": {"msg_type": "tap"}})
        assert "dead_action" not in {f["kind"] for f in validate_layout(ok)}, akey


def test_dead_action_remedy_keeps_existing_msg_type():
    from carterkit import validate_layout
    lay = _action_layout("button", "action", {"event": "broadcast",
                                              "payload": {"msg_type": "lights"}})
    dead = [f for f in validate_layout(lay) if f["kind"] == "dead_action"]
    assert dead and "'broadcast_request'" in dead[0]["detail"]
    assert "send='broadcast'" not in dead[0]["detail"]
    bare = _action_layout("button", "action", {"event": "set_power"})
    dead = [f for f in validate_layout(bare) if f["kind"] == "dead_action"]
    assert dead and "send='set_power'" in dead[0]["detail"]


# carter-qii — list.action (row tap fires with {{value}} = row id; list.md "Row taps").
def test_list_row_tap_action_lints_clean():
    from carterkit import build, bind, validate_layout
    row = build.list(id="todo", action=bind.local_op("update", "items", id="{{value}}",
                                                     set={"done": True}))
    assert row["action"] == {"method": "local", "op": "update", "collection": "items",
                             "id": "{{value}}", "set": {"done": True}}
    row.update({"position": [0, 0], "span": [2, 2],
                "sync": [{"method": "local", "collection": "items"}]})
    lay = {"name": "C", "version": 1,
           "sources": {"db": {"type": "local", "namespace": "checklist", "collections": {
               "items": {"fields": {"title": "string", "done": "bool"}}}}},
           "tabs": [{"title": "A", "icon": "checklist", "grid": {"columns": 2, "rows": 4},
                     "children": [row]}]}
    findings = validate_layout(lay)
    assert not [f for f in findings if f["severity"] == "error"], findings
    assert "unknown_field" not in {f["kind"] for f in findings}


# ─── requires / fallback / since (carter-0gj.27) ─────────────────────────────

import copy as _copy

#: The real catalog with two controls pretending to be newer than the 1.2.4 default.
NEWER = _copy.deepcopy(CAT)
NEWER["symbol"]["since"] = "1.3"
NEWER["compass"]["since"] = "1.4"


def _sym(**kw):
    return {"type": "symbol", "id": "s", "position": [0, 0], "label": "Fan", **kw}


def _needs(findings):
    return [f for f in findings if f["kind"] == "needs_newer_app"]


def _bad(findings, kind):
    return [f for f in findings if f["kind"] == kind]


def test_catalog_exposes_since():
    doc = catalog.parse_doc('---\ntype: knob\nlabel: Knob\ncategory: controls\n'
                            'since: "1.3"\n---\nbody', "knob")
    assert doc["since"] == "1.3"
    assert catalog._compact(doc)["since"] == "1.3"
    assert "since" not in CAT["gauge"]          # absent = baseline


def test_newer_control_without_fallback_warns():
    f = validate.validate_layout(_layout([_sym()]), NEWER)
    [w] = _needs(f)
    assert w["severity"] == "warn" and "1.3" in w["detail"] and "1.2.4" in w["detail"]
    assert not [x for x in f if x["severity"] == "error"]


def test_newer_control_silent_with_fallback():
    f = validate.validate_layout(_layout([_sym(fallback={"type": "label", "label": "Fan"})]), NEWER)
    assert not _needs(f) and not _bad(f, "bad_fallback") and "unknown_field" not in _kinds(f)


def test_requires_app_covers_newer_control():
    lay = _layout([_sym()])
    lay["requires"] = {"app": "1.3"}
    assert not _needs(validate.validate_layout(lay, NEWER))
    lay["requires"] = {"app": "1.2.9"}
    assert _needs(validate.validate_layout(lay, NEWER))


def test_target_app_argument_and_precedence():
    lay = _layout([_sym()])
    assert not _needs(validate.validate_layout(lay, NEWER, target_app="1.3.0"))
    lay["requires"] = {"app": "1.2"}                       # requires.app wins
    assert _needs(validate.validate_layout(lay, NEWER, target_app="2.0"))
    assert validate.effective_target_app({}, None) == ("1.2.4", "the kit's default target")
    assert validate.effective_target_app({"requires": {"app": "x"}}, "1.3")[0] == "1.3"


def test_fallback_that_is_also_too_new_warns():
    assert not _needs(validate.validate_layout(_layout([_sym(fallback={"type": "compass"})]),
                                               NEWER, target_app="1.4"))
    [w] = _needs(validate.validate_layout(_layout([{"type": "compass", "id": "c", "position": [0, 0],
                                                    "fallback": {"type": "symbol"}}]), NEWER))
    assert "fallback chain" in w["detail"]
    # a chain reaches a known control on the second hop: silent
    chained = _sym(fallback={"type": "compass", "fallback": {"type": "label"}})
    assert not _needs(validate.validate_layout(_layout([chained]), NEWER))


def test_newer_control_nested_in_group_and_canvas():
    grp = {"type": "group", "id": "g", "position": [0, 0], "span": [2, 4],
           "grid": {"columns": 4, "rows": 2}, "children": [_sym()]}
    assert len(_needs(validate.validate_layout(_layout([grp]), NEWER))) == 1
    canvas = {"type": "canvas", "id": "cv", "position": [0, 0], "span": [2, 2],
              "canvasConfig": {"items": [{"id": "i1", "control": _sym(
                  fallback={"type": "group", "children": []})}]}}
    f = validate.validate_layout(_layout([canvas]), NEWER)
    assert _needs(f), "a group fallback can't stand in for a canvas item"
    assert any("canvas item" in x["detail"] for x in _bad(f, "bad_fallback"))


def test_bad_fallback_shapes_are_reported_not_raised():
    cases = [
        ("slider", "control object"),
        ({"label": "no type"}, "needs a 'type'"),
        ({"type": "warpDrive"}, "unknown control type"),
        ({"type": "label", "id": "x", "span": [1, 1]}, "ignored"),
    ]
    for fb, needle in cases:
        f = validate.validate_layout(_layout([_sym(fallback=fb)]), NEWER)
        assert any(needle in x["detail"] for x in _bad(f, "bad_fallback")), (fb, f)
        assert all(x["severity"] == "warn" for x in _bad(f, "bad_fallback"))


def test_fallback_chain_longer_than_the_app_follows():
    fb = {"type": "label"}
    for _ in range(4):
        fb = {"type": "warpDrive", "fallback": fb}
    f = validate.validate_layout(_layout([_sym(fallback=fb)]), NEWER)
    assert any("at most 4" in x["detail"] for x in _bad(f, "bad_fallback"))
    assert _needs(f)


def test_bad_requires_shapes_are_reported_not_raised():
    for req, where in [("1.3", "root.requires"), ({"app": 1.3}, "root.requires.app"),
                       ({"app": "v1.3"}, "root.requires.app"),
                       ({"features": "control.symbol"}, "root.requires.features"),
                       ({"features": ["Bad Name"]}, "root.requires.features[0]"),
                       ({"app": "1.3", "min": "1.2"}, "root.requires.min")]:
        lay = _layout([_sym()])
        lay["requires"] = req
        f = validate.validate_layout(lay, NEWER)
        assert [x for x in _bad(f, "bad_requires") if x["where"] == where], (req, f)
        assert not [x for x in f if x["severity"] == "error"]
    ok = _layout([_sym()])
    ok["requires"] = {"app": "1.3", "features": ["control.symbol", "sync.mqtt@2"]}
    assert not _bad(validate.validate_layout(ok, NEWER), "bad_requires")


def test_bundled_catalog_has_no_newer_controls_yet():
    # Every control in the vendored docs shipped in 1.2.4 (carter-0gj.27): no `since`,
    # except the hub-audio AirPlay control (CAR-TER aif-6e55l.21), the direct-link
    # video control (CAR-TER aif-iaght.8), the 3D model control (CAR-TER aif-aialq), the
    # touch pad (CAR-TER aif-av2xy.2) and the AR position control (CAR-TER, integ/av2xy).
    assert sorted(t for t, spec in CAT.items() if spec.get("since")) == ["airplay", "arPosition", "model3d", "touchpad", "video"]


# carter-5q1y — contract reservations: asset://, data:image soft budget, name@N features.
def _res_layout(**top):
    lay = {"name": "R", "version": 1, "tabs": [{"title": "A", "icon": "house",
           "grid": {"columns": 2, "rows": 2}, "children": [
               {"type": "image", "id": "pic", "position": [0, 0], "url": top.pop("url", "https://x.example/a.png")}]}]}
    lay.update(top)
    return lay


def _res(**top):
    from carterkit import validate_layout
    return validate_layout(_res_layout(**top))


def test_asset_scheme_is_reserved_not_refused():
    found = [f for f in _res(url="asset://pack/logo.png") if f["kind"] in ("reserved_scheme", "bad_url")]
    assert [(f["kind"], f["severity"]) for f in found] == [("reserved_scheme", "warn")]


def test_data_image_soft_budget_warns_below_the_hard_cap():
    from carterkit.validate import SOFT_DATA_IMAGE, MAX_DATA_IMAGE
    assert SOFT_DATA_IMAGE < MAX_DATA_IMAGE
    head = "data:image/png;base64,"
    small = head + "A" * 1000
    assert "inline_blob" not in {f["kind"] for f in _res(url=small)}
    soft = [f for f in _res(url=head + "A" * (SOFT_DATA_IMAGE + 10)) if f["kind"] == "inline_blob"]
    assert soft and soft[0]["severity"] == "warn" and "soft budget" in soft[0]["detail"]
    hard = [f for f in _res(url=head + "A" * (MAX_DATA_IMAGE + 10)) if f["kind"] == "inline_blob"]
    assert hard and hard[0]["severity"] == "error"


def test_parse_feature_matches_the_app():
    from carterkit.validate import parse_feature
    assert parse_feature("control.gauge") == ("control.gauge", 1)
    assert parse_feature("layout.fallback@2") == ("layout.fallback", 2)
    for odd in ("x@0", "x@-1", "x@two", "x@"):
        assert parse_feature(odd) == (odd, 1)


def test_requires_features_name_at_n():
    kinds = lambda feats: {(f["kind"], f["severity"]) for f in _res(requires={"features": feats})}
    ok = kinds(["control.progressRing", "sync.mqtt", "layout.fallback@1"])
    assert not {k for k, _ in ok} & {"bad_requires", "unknown_feature"}
    assert ("unknown_feature", "warn") in kinds(["layout.fallback@2"])
    assert ("unknown_feature", "warn") in kinds(["local.store@2"])
    assert ("bad_requires", "warn") in kinds(["control gauge"])


def test_known_features_come_from_the_vendored_app_list():
    import carterkit
    from carterkit.validate import app_features, known_features
    data = app_features()
    assert data["features"] and data["app"], "capabilities.json missing or empty"
    have = known_features()
    # every catalog control is a feature the app reports, and nothing else is a control
    assert {n[len("control."):] for n in have if n.startswith("control.")} == \
        set(carterkit.controls())
    assert {"sync.meshsocket", "action.http", "layout.requires"} <= set(have)


def test_form_derive_and_stattile_seed_are_accepted():
    layout = _layout([
        {"type": "group", "id": "g", "position": [0, 0], "span": [2, 2],
         "form": {"fields": {"n": {"required": True}}},
         "children": [
             {"type": "textInput", "id": "t", "position": [0, 0], "field": "n"},
             {"type": "button", "id": "b", "position": [1, 0], "role": "submit"}]},
        {"type": "statTile", "id": "s", "position": [0, 2], "defaultValue": [1, 2, 3],
         "sync": [{"method": "derive", "from": "d"}]}])
    layout["derive"] = {"d": {"add": [1, 2]}}
    bad = [f for f in validate.validate_layout(layout, CAT) if f["kind"] in
           ("unknown_field", "bad_sync", "bad_default_value", "reserved_ref")]
    assert bad == []


def _derive_layout(visible, derive=None, requires=None):
    lay = _layout([{"type": "label", "id": "l", "position": [0, 0], "text": "x", "visible": visible}])
    if derive is not None:
        lay["derive"] = derive
    if requires:
        lay["requires"] = {"app": requires}
    return lay


def _dkinds(lay, **kw):
    return [f["kind"] for f in validate.validate_layout(lay, CAT, **kw)
            if f["kind"] in ("reserved_ref", "bad_condition")]


def test_derive_ref_version_gate():
    cond = {"ref": {"derive": "watts"}, "operator": "gt", "value": 1}
    d = {"watts": {"add": [1, 2]}}
    assert _dkinds(_derive_layout(cond, d)) == ["reserved_ref"]            # default target 1.2.4
    assert _dkinds(_derive_layout(cond, d), target_app="1.2.9") == ["reserved_ref"]
    assert _dkinds(_derive_layout(cond, d), target_app="1.3.0") == []
    assert _dkinds(_derive_layout(cond, d, requires="1.3.0")) == []


def test_derive_ref_unknown_id_and_clean_refs():
    cond = {"ref": {"derive": "nope"}, "value": True}
    assert _dkinds(_derive_layout(cond, {"watts": {"add": [1, 2]}}), target_app="1.3.0") == ["bad_condition"]
    assert _dkinds(_derive_layout(cond), target_app="1.3.0") == []         # no derive block: nothing to check
    for ok in ({"ref": {"derive": "form.f.valid"}, "value": True}, {"ref": {"field": "f.valid"}, "value": True}):
        assert _dkinds(_derive_layout(ok, {"w": {"add": [1, 2]}})) == []


def test_derive_ref_on_group_enabled_warns():
    lay = _layout([{"type": "group", "id": "g", "position": [0, 0], "span": [2, 2],
                    "enabled": {"ref": {"derive": "w"}, "value": True},
                    "children": [{"type": "toggle", "id": "t", "position": [0, 0]}]}])
    assert _dkinds(lay) == ["reserved_ref"]


def _stale_leaf_kinds(lay, **kw):
    return [f["kind"] for f in validate.validate_layout(lay, CAT, **kw)
            if f["kind"] in ("needs_newer_app", "bad_condition")]


def test_stale_leaf_target_app_gate():
    cond = {"all": [{"when": "t", "stale": True}]}
    assert _stale_leaf_kinds(_derive_layout(cond)) == ["needs_newer_app"]        # default target < 1.3
    assert _stale_leaf_kinds(_derive_layout(cond), target_app="1.3.0") == []
    assert _stale_leaf_kinds(_derive_layout(cond, requires="1.3.0")) == []
    assert _stale_leaf_kinds(_derive_layout({"when": "t", "value": True})) == []


def test_capability_since_reads_the_vendored_manifest():
    from carterkit.validate import capability_since, capabilities_manifest
    assert capabilities_manifest()["capabilities"]
    assert capability_since("control.gauge") == "2.0"
    assert capability_since("accordion.colors.chevron") == "2.0.1"
    unreleased = [k for k, v in capabilities_manifest()["capabilities"].items() if v["since"] == "next"]
    assert all(capability_since(k) is None for k in unreleased)   # `next`: no version yet
    assert capability_since("no.such.id") is None


def test_hub_audio_player_layout_is_clean():
    """An `audio` block, player actions (verb, no event), player syncs (key) and the
    `airplay` control lint clean (CAR-TER aif-6e55l; SampleLayouts/music-hub.json)."""
    layout = _layout([
        {"type": "label", "id": "song", "position": [0, 0], "span": [1, 4], "text": "-",
         "sync": [{"method": "player", "key": "title"}]},
        {"type": "slider", "id": "seek", "position": [1, 0], "span": [1, 4], "min": 0, "max": 300,
         "action": {"method": "player", "verb": "seek", "value": "{{value}}"},
         "sync": [{"method": "player", "key": "position"}]},
        {"type": "button", "id": "pp", "position": [2, 0], "label": "Play",
         "action": {"method": "player", "verb": "toggle"}},
        {"type": "airplay", "id": "route", "position": [2, 1]},
    ])
    layout["audio"] = {"hub": "music-hub", "mode": "listen", "commands": "hub"}
    findings = validate.validate_layout(layout, CAT)
    assert [f for f in findings if f["severity"] == "error"] == []
    assert not {"unknown_field", "bad_sync", "bad_action", "unknown_type"} & _kinds(findings), findings


def test_player_action_and_sync_need_known_names():
    layout = _layout([
        {"type": "button", "id": "pp", "position": [0, 0], "label": "Play",
         "action": {"method": "player", "verb": "dance"}},
        {"type": "label", "id": "song", "position": [1, 0], "text": "-",
         "sync": [{"method": "player", "key": "nope"}]},
    ])
    findings = validate.validate_layout(layout, CAT)
    assert any(f["kind"] == "bad_action" and f["severity"] == "error" for f in findings)
    assert any(f["kind"] == "bad_sync" for f in findings)


# kit-newctl, aif-8jdd6.2: a grouped field written at the top level of a control is ignored by the app (it reads
# `pinboardConfig.items`, never `items`), and the lint said nothing: the board came up empty with a clean report.
def test_a_grouped_field_at_the_top_level_is_flagged():
    layout = _layout([{"type": "pinboard", "id": "plan", "position": [0, 0], "span": [4, 4],
                       "items": [{"id": "lamp", "label": "Lamp"}], "surfaceAspect": 2}])
    findings = [f for f in validate.validate_layout(layout, CAT) if f["kind"] == "misplaced_field"]
    assert len(findings) == 2 and all(f["severity"] == "warn" for f in findings)
    assert any("items" in f["detail"] and "pinboardConfig" in f["detail"] for f in findings)


def test_a_grouped_field_inside_its_group_is_clean():
    layout = _layout([{"type": "pinboard", "id": "plan", "position": [0, 0], "span": [4, 4],
                       "pinboardConfig": {"items": [{"id": "lamp", "label": "Lamp"}], "surfaceAspect": 2}}])
    assert [f for f in validate.validate_layout(layout, CAT) if f["kind"] == "misplaced_field"] == []


def test_a_model3d_may_carry_a_small_model_inline():
    """The app takes a `model` data: URL under its picture cap (LayoutSanitizer); so does the kit."""
    import carterkit
    from carterkit import validate as v

    def kinds(model):
        layout = {"name": "M", "version": 1, "tabs": [{"name": "T", "rows": 2, "columns": 2, "children": [
            {"type": "model3d", "id": "m", "position": [0, 0], "size": [2, 2], "model": model}]}]}
        return [f["kind"] for f in carterkit.validate_layout(layout) if f["kind"] in ("long_string", "inline_blob")]

    assert kinds("data:model/obj;base64," + "A" * 100000) == []
    assert kinds("data:model/obj;base64," + "A" * (v.MAX_DATA_IMAGE + 1)) == ["inline_blob"]
    assert kinds("not a file " * 500) == ["long_string"]


def test_a_number_fits_a_control_that_takes_a_scalar():
    """label.md says a label receives `scalar` (a word or a number): a sync that delivers a number fits."""
    import carterkit
    layout = _layout([{"type": "label", "id": "n", "position": [0, 0], "span": [1, 2], "text": "-",
                       "sync": [{"method": "local", "collection": "visits", "aggregate": "count"}]}])
    assert validate._sync_produces(layout["tabs"][0]["children"][0]["sync"][0]) == "number"
    kinds = [f["kind"] for f in carterkit.validate_layout(layout)]
    assert "io_sync_shape" not in kinds


def test_a_chart_is_not_warned_about_its_own_type():
    """The chart doc has a series field named `type`; the control's own `type: chart` is not that field."""
    import carterkit
    layout = {"name": "T", "version": 1, "tabs": [{"id": "t", "title": "T", "children": [
        {"type": "chart", "id": "c", "position": [0, 0], "span": [4, 4],
         "defaultValue": {"categories": [], "series": [{"name": "A", "type": "bar", "values": []}]}}]}]}
    assert not [f for f in carterkit.validate_layout(layout) if "chart.type" in str(f)]


def test_two_controls_in_one_spot_are_fine_when_each_has_a_visible_condition():
    """Style rule alarm-twin (ControlDocs/style-rules.md): only one of the two ever shows."""
    from carterkit import grid
    calm = {"type": "label", "id": "calm", "position": [0, 0], "span": [1, 4], "visible": {"control": "temp", "below": 30}}
    alarm = {"type": "label", "id": "alarm", "position": [0, 0], "span": [1, 4], "visible": {"control": "temp", "atLeast": 30}}
    assert grid.validate_placement([calm, alarm], 4, 4) == []
    always = dict(alarm, id="always")
    del always["visible"]
    assert [i["kind"] for i in grid.validate_placement([calm, always], 4, 4)] == ["overlap"]
