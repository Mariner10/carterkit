"""The slider's wheel style and the touch pad (CAR-TER aif-av2xy): what the validator says about their fields,
and the contract's value spec and tokens for the pad. The words and ranges are the app's (WheelDialConfig,
TouchpadConfig); the vendored slider.md and touchpad.md document them."""
import json
import re
from pathlib import Path

from carterkit import catalog, contract, validate

DOCS = Path(__file__).resolve().parent.parent / "carterkit" / "controldocs"
CAT = catalog.build_catalog(DOCS, include_theme=True)


def _layout(children):
    return {"name": "t", "id": "t", "version": 1,
            "tabs": [{"title": "a", "icon": "circle", "grid": {"columns": 4, "rows": 6}, "children": children}]}


def _found(child, kind):
    return [f["detail"] for f in validate.validate_layout(_layout([child]), CAT) if f["kind"] == kind]


def _wheel(**fields):
    return {"type": "slider", "id": "w", "position": [0, 0], "span": [2, 4], "label": "W", "style": "wheel", **fields}


def _pad(**config):
    return {"type": "touchpad", "id": "p", "position": [0, 0], "span": [4, 4], "touchpadConfig": config}


def _examples(doc):
    """Every ```json example in a doc that is one control."""
    out = []
    for block in re.findall(r"```json\n(.*?)```", (DOCS / doc).read_text(), flags=re.S):
        try:
            value = json.loads(block)
        except ValueError:
            continue
        if isinstance(value, dict) and value.get("type"):
            out.append(value)
    return out


# ── the wheel ────────────────────────────────────────────────────────────────

def test_the_docs_own_wheel_and_pad_examples_are_clean():
    wheels = [e for e in _examples("slider.md") if e.get("style") == "wheel"]
    pads = _examples("touchpad.md")
    assert len(wheels) >= 5 and len(pads) >= 4
    for example in wheels + pads:
        findings = validate.validate_layout(_layout([example]), CAT)
        mine = [f for f in findings if f["kind"] in ("bad_wheel", "bad_touchpad", "bad_enum", "unknown_field", "bad_action")]
        assert not mine, (example["id"], mine)


def test_a_good_wheel_has_nothing_to_say():
    assert _found(_wheel(min=40, max=90, step=1, wheelSpacing=28, wheelFineStep=0.1, wheelEnds="wrap",
                         wheelMagnet=0, wheelWeight=1, wheelWidth=64, wheelFine=True), "bad_wheel") == []


def test_wheel_words_are_the_docs():
    fields = {f["name"]: f for f in CAT["slider"]["fields"]}
    assert "wheel" in fields["style"]["values"]
    assert set(validate._WHEEL_FIELDS) == {n for n in fields if n.startswith("wheel")}
    assert _found(_wheel(wheelClick="loud", wheelFinish="chrome"), "bad_enum")


def test_wheel_fields_on_another_style_do_nothing():
    plain = {"type": "slider", "id": "s", "position": [0, 0], "span": [2, 4], "label": "S", "wheelClick": "firm"}
    assert "wheelClick" in _found(plain, "bad_wheel")[0]
    assert _found({**plain, "style": "radial"}, "bad_wheel")


def test_wheel_numbers_outside_the_apps_ranges_are_clamped():
    found = _found(_wheel(wheelMagnet=7, wheelWeight=-1, wheelWidth=500, wheelSpacing=1, wheelTravel=10), "bad_wheel")
    for name in ("wheelMagnet", "wheelWeight", "wheelWidth", "wheelSpacing", "wheelTravel"):
        assert any(name in d and "clamps" in d for d in found), (name, found)
    assert any("must be a number" in d for d in _found(_wheel(wheelMagnet="0.5"), "bad_wheel"))
    assert _found(_wheel(wheelFine="yes"), "bad_wheel") == ["slider.wheelFine must be true or false"]


def test_spacing_times_steps_is_the_travel():
    both = _found(_wheel(wheelSpacing=20, wheelTravel=900), "bad_wheel")
    assert len(both) == 1 and "wheelSpacing wins" in both[0]
    assert _found(_wheel(step=0, wheelSpacing=20, wheelTravel=900), "bad_wheel") == [], "a smooth wheel uses both"


def test_a_fine_step_must_divide_the_step():
    assert _found(_wheel(step=1, wheelFineStep=0.1), "bad_wheel") == []
    assert _found(_wheel(step=5, wheelFineStep=1), "bad_wheel") == []
    for bad in (dict(step=1, wheelFineStep=0.3), dict(step=1, wheelFineStep=1), dict(step=1, wheelFineStep=0.001),
                dict(step=0, wheelFineStep=0.1), dict(min=0, max=10, step=4, wheelFineStep=1)):
        assert any("wheelFineStep" in d and "ignored" in d for d in _found(_wheel(**bad), "bad_wheel")), bad
    assert any("wheelFine false" in d for d in _found(_wheel(wheelFineStep=0.1, wheelFine=False), "bad_wheel"))


def test_an_endless_wheel_wants_whole_steps():
    assert _found(_wheel(min=0, max=360, step=30, wheelEnds="wrap"), "bad_wheel") == []
    assert any("endless" in d for d in _found(_wheel(min=0, max=10, step=4, wheelEnds="wrap"), "bad_wheel"))


# ── the touch pad ───────────────────────────────────────────────────────────�

def test_touchpad_words_are_the_docs():
    fields = {f["name"]: f for f in CAT["touchpad"]["fields"] if f.get("group") == "touchpadConfig"}
    assert tuple(fields["mode"]["values"]) == validate._TOUCHPAD_MODES
    assert tuple(fields["haptics"]["values"]) == validate._TOUCHPAD_HAPTICS
    assert tuple(fields["gestures"]["values"]) == validate._TOUCHPAD_GESTURES
    assert set(fields) == validate._TOUCHPAD_KEYS, set(fields) ^ validate._TOUCHPAD_KEYS


def test_a_good_pad_has_nothing_to_say():
    action = {"method": "meshsocket", "event": "pad", "payload": {"dir": "{{dir}}"}}
    pad = _pad(mode="pointer", gestures=["tap", "ring"], haptics="light", glowStrength=0.9, glowColor="#FF9F0A",
               sensitivity=2, zones=[{"name": "menu", "x": 0.5, "y": 0.7, "w": 0.5, "h": 0.3}],
               events={"tap": action, "swipe.left": action, "zoneTap.menu": action, "ring.cw": action, "drag": action})
    findings = validate.validate_layout(_layout([pad]), CAT)
    assert [f for f in findings if f["kind"] in ("bad_touchpad", "bad_action", "unknown_field")] == []


def test_pad_enums_gestures_and_numbers():
    found = _found(_pad(mode="mouse", haptics="loud", gestures=["tap", "wiggle"], glowStrength=3, edgeSize=0.9,
                        showTrail="yes", sparkle=1), "bad_touchpad")
    for needle in ("mode = 'mouse'", "haptics = 'loud'", "'wiggle'", "glowStrength = 3", "edgeSize = 0.9",
                   "showTrail must be true or false", "unknown key 'sparkle'"):
        assert any(needle in d for d in found), (needle, found)
    assert _found(_pad(gestures="tap"), "bad_touchpad") == ["touchpadConfig.gestures must be a list of gesture names"]
    assert _found({"type": "touchpad", "id": "p", "position": [0, 0], "touchpadConfig": []}, "bad_touchpad")


def test_pad_zones_are_named_fractions_of_the_pad():
    zone = {"name": "a", "x": 0, "y": 0, "w": 0.5, "h": 0.5}
    assert _found(_pad(zones=[zone]), "bad_touchpad") == []
    assert any("needs a name" in d for d in _found(_pad(zones=[{"x": 0, "y": 0, "w": 1, "h": 1}]), "bad_touchpad"))
    assert any("second zone" in d for d in _found(_pad(zones=[zone, zone]), "bad_touchpad"))
    assert any("outside the pad" in d for d in _found(_pad(zones=[{**zone, "w": 2}]), "bad_touchpad"))
    assert any("needs numbers" in d for d in _found(_pad(zones=[{"name": "a", "rect": [0, 0, 1, 1]}]), "bad_touchpad"))
    many = [{**zone, "name": f"z{i}"} for i in range(25)]
    assert any("keeps the first 24" in d for d in _found(_pad(zones=many), "bad_touchpad"))


def test_pad_events_keys_are_gestures_and_their_parts():
    a = {"method": "meshsocket", "event": "go"}
    assert any("'wave' is not a touch pad gesture" in d for d in _found(_pad(events={"wave": a}), "bad_touchpad"))
    assert any("up or down or left or right" in d for d in _found(_pad(events={"swipe.north": a}), "bad_touchpad"))
    assert any("cw or ccw" in d for d in _found(_pad(events={"ring.left": a}), "bad_touchpad"))
    assert any("zone 'menu'" in d for d in _found(_pad(events={"zoneTap.menu": a}), "bad_touchpad"))
    assert any("nothing" in d for d in _found(_pad(events={"tap.left": a}), "bad_touchpad"))
    assert _found(_pad(events={"tap": "go"}), "bad_action") == ["touchpad.touchpadConfig.events.tap must be an action object"]
    assert _found(_pad(events={"tap": {"method": "meshsocket"}}), "bad_action"), "an events action is checked like any action"


# ── the contract ─────────────────────────────────────────────────────────────

def test_the_pads_value_is_one_json_event_and_it_takes_a_status():
    spec = contract.value_spec({"type": "touchpad"})
    assert spec["type"] == "object" and spec["format"] == "json-string" and spec["shape"]["gesture"] == "string"
    assert set(spec["shape"]) == {"gesture", *contract.TOUCHPAD_EVENT_KEYS}
    assert all(v.endswith("?") for k, v in spec["shape"].items() if k != "gesture"), "only gesture is always there"
    status = contract.EXPECTS_SPECS["touchpad"]({})
    assert set(status["shape"]) == {"title", "symbol", "hint", "x", "y", "progress"}


def test_every_event_key_is_a_token_and_the_docs_examples_use_only_those():
    keys = {"gesture", *contract.TOUCHPAD_EVENT_KEYS}
    assert keys <= set(contract.TOKEN_TYPES)
    text = (DOCS / "touchpad.md").read_text()
    table = text[text.index("## What the hub receives"):text.index("### One gesture owns a touch")]
    seen_gestures, seen_keys = set(), set()
    for payload in re.findall(r"`(\{\"gesture\".*?\})`", table):
        try:
            event = json.loads(payload)
        except ValueError:
            continue   # a row the app's doc mistyped; test_the_docs_event_rows_parse holds it
        seen_gestures.add(event["gesture"])
        seen_keys |= set(event)
    assert seen_keys <= keys, seen_keys - keys
    assert seen_gestures <= set(contract.TOUCHPAD_GESTURES), seen_gestures - set(contract.TOUCHPAD_GESTURES)
    assert len(seen_gestures) >= 17


def test_tokens_in_an_events_action_are_found():
    found = contract._tokens_in({"d": "{{dir}}", "n": "{{step}} {{repeat}}", "z": ["{{zone}}", "{{phase}}"]})
    assert found == {"dir", "step", "repeat", "zone", "phase"}


import pytest


@pytest.mark.xfail(strict=True, reason="touchpad.md at CAR-TER 13bd6df92: the scrub row reads "
                                       '{"gesture":"scrub",""delta":2,...} (a doubled quote). Fix it in the app\'s '
                                       "doc; when a re-vendor brings the fix this passes: drop the mark.")
def test_the_docs_event_rows_parse():
    text = (DOCS / "touchpad.md").read_text()
    table = text[text.index("## What the hub receives"):text.index("### One gesture owns a touch")]
    for payload in re.findall(r"`(\{\"gesture\".*?\})`", table):
        json.loads(payload)


# ── the ranges are the docs' ─────────────────────────────────────────────────

def _doc_ranges(doc, keep):
    """{field: (min, max)} from a vendored doc's front matter, for the fields `keep` picks."""
    front = catalog.resolved_frontmatter((DOCS / doc).read_text(), catalog.load_shared(DOCS))
    return {f["name"]: (float(f["min"]), float(f["max"])) for f in front["fields"]
            if f.get("name") and "min" in f and "max" in f and keep(f)}


def test_the_wheels_number_ranges_are_the_docs():
    """validate.py's clamps are written out (the catalog drops a field's min and max); the vendored slider.md
    carries them, so a re-vendor that moves one fails here."""
    assert _doc_ranges("slider.md", lambda f: f["name"].startswith("wheel")) == \
        {k: (float(lo), float(hi)) for k, (lo, hi) in validate._WHEEL_RANGES.items()}


def test_the_pads_number_ranges_are_the_docs():
    assert _doc_ranges("touchpad.md", lambda f: f.get("group") == "touchpadConfig") == \
        {k: (float(lo), float(hi)) for k, (lo, hi) in validate._TOUCHPAD_RANGES.items()}
    # sendRate is the pad's own top-level field: its floor is the layout-wide one the validator already holds.
    assert _doc_ranges("touchpad.md", lambda f: f["name"] == "sendRate")["sendRate"][0] == validate.MIN_SEND_RATE
