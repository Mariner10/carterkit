"""aif-kh645.178: eight places carterkit restated the app by hand had drifted; each case here is what the app accepts
(CAR-TER at integ/b24), so the kit must not refuse or warn on it, and what the app refuses, so the kit must too."""
from pathlib import Path

import asyncio

from carterkit.layout import Layout
from carterkit import catalog
from carterkit.glance import tile
from carterkit.hub import HubError
from carterkit.testing import FakeHub
from carterkit.validate import validate_layout

DOCS = Path(__file__).parent.parent / "carterkit" / "controldocs"
CAT = catalog.build_catalog(DOCS, include_theme=True)


def _layout(children=None, **top):
    lay = {"name": "T", "version": 1,
           "tabs": [{"title": "Home", "grid": {"columns": 4, "rows": 4}, "children": children or []}]}
    lay.update(top)
    return lay


def _findings(lay):
    return validate_layout(lay, CAT)


def _kinds_at(lay, kind):
    return [f for f in _findings(lay) if f["kind"] == kind]


def test_the_vendored_docs_io_sources_parse_including_the_audio_player():
    # image.md, label.md and slider.md take io from `player` (the app's ioSource enum); a source the kit
    # doesn't know drops the receives fact into `problems`
    docs = catalog.parse_all(DOCS)
    for ctype in ("image", "label", "slider"):
        assert docs[ctype]["io"]["problems"] == [], ctype
        assert any("player" in r["from"] for r in docs[ctype]["io"]["receives"]), ctype


def test_an_image_tile_is_a_tile_kind():
    # SurfaceTileKind.image: the builder takes it, and the validator doesn't call it unknown
    assert tile("image", "l") == {"tile": "image", "control": "l"}
    from carterkit.validate import _validate_glance_tile
    findings = []
    _validate_glance_tile({"tile": "image", "control": "l"}, "root.glance.tiles[0]", {"l"}, findings)
    assert findings == []


def test_hub_surfaces_and_sample_values_are_top_level_keys():
    lay = _layout(hubSurfaces={"toast": True}, sampleValues={"g": 3})
    assert [f for f in _kinds_at(lay, "unknown_field") if f["path"] in ("root.hubSurfaces", "root.sampleValues")] == []


def test_alert_operator_aliases_are_accepted():
    for op in ("ne", "is", "isNot", "neq", "eq", "gte"):
        lay = _layout(alerts=[{"id": "a", "event": "telemetry", "valuePath": "v", "operator": op, "value": 1,
                               "title": "T", "body": "B", "acknowledgeServerReadable": True}])
        assert [f for f in _kinds_at(lay, "bad_alert") if "operator" in f["message"]] == [], op


def _hub():
    ui = Layout("Example")
    with ui.tab("T"):
        ui.label("l", text="x")
    fake = FakeHub(ui)
    fake.hub.progress_min_interval = 0.05
    return fake


def test_a_task_result_and_a_toast_may_play_every_hubtask_haptic():
    # HubTask.haptics adds soft, rigid and none to the haptic verb's seven (CARHaptics.hubProfiles)
    async def go():
        fake = _hub()
        for i, h in enumerate(("soft", "rigid", "none")):
            async with fake.hub.progress("Example", id=f"t{i}") as t:
                await t.finish("Done", haptic=h)
            await fake.hub.toast("Example", haptic=h)
        return fake
    fake = asyncio.run(go())
    assert [f["haptic"] for f in fake.routed("toast")] == ["soft", "rigid", "none"]
    last = {}
    for f in fake.routed("progress"):
        last[f["id"]] = f
    assert [last[f"t{i}"]["result"]["haptic"] for i in range(3)] == ["soft", "rigid", "none"]


def test_the_haptic_verb_keeps_its_own_seven():
    async def go():
        await _hub().hub.haptic("soft")
    try:
        asyncio.run(go())
    except (HubError, ValueError):
        return
    raise AssertionError("the haptic verb took 'soft', which CARHaptics.hubProfiles doesn't play")


def test_url_schemes_follow_where_the_url_sits():
    broker = _layout(sources={"b": {"type": "mqtt", "url": "ssl://broker.example:8883"}})
    assert _kinds_at(broker, "bad_url") == []                              # ssl is a broker scheme
    web_in_broker = _layout(sources={"b": {"type": "mqtt", "url": "https://broker.example"}})
    assert _kinds_at(web_in_broker, "bad_url") != []                       # a broker url takes mqtt/mqtts/ssl only
    mqtt_on_a_web_view = _layout([{"type": "webView", "id": "w", "position": [0, 0], "url": "mqtt://x"}])
    assert _kinds_at(mqtt_on_a_web_view, "bad_url") != []                  # elsewhere http/https only


def test_an_http_interval_of_zero_is_below_the_timer_floor():
    lay = _layout([{"type": "gauge", "id": "g", "position": [0, 0],
                    "sync": [{"method": "http", "type": "listen", "url": "https://x.example/v", "interval": 0}]}])
    assert _kinds_at(lay, "bad_timer") != []                               # the app floors it; nothing fetches "once"


def test_a_url_port_outside_1_to_65535_is_refused_wherever_it_sits():
    # LayoutSanitizer.checkURL refuses a port outside portRange for every scheme, the connection's included
    for lay in (_layout([{"type": "webView", "id": "w", "position": [0, 0], "url": "https://x.example:0/"}]),
                _layout(sources={"b": {"type": "mqtt", "url": "mqtts://broker.example:70000"}}),
                _layout(connection={"url": "wss://hub.example:99999"})):
        assert _kinds_at(lay, "bad_url") != [], lay
    ok = _layout(sources={"b": {"type": "mqtt", "url": "mqtts://broker.example:8883"}})
    assert _kinds_at(ok, "bad_url") == []
