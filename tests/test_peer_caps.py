from carterkit import peer_caps
from carterkit.validate import capabilities_manifest

caps = capabilities_manifest()["capabilities"]
# A field newer than the 2.0 baseline (the app stamps `next` with a version at each release, so the
# list may hold no `next` at all), and one from the baseline.
NEXT = next(k for k, v in sorted(caps.items()) if v["since"] not in ("2.0", "next") and "." in k
            and not k.startswith("control.") and k.count(".") == 1)
SINCE = caps[NEXT]["since"]
OLD = next(k for k, v in caps.items() if v["since"] == "2.0" and k.count(".") == 1
           and not k.startswith("control."))


def test_newer_unsupported_released_supported():
    assert not peer_caps.field_supported(NEXT, "2.0")
    assert peer_caps.field_supported(NEXT, SINCE)
    assert peer_caps.field_supported(OLD, "2.0")
    assert not peer_caps.field_supported(OLD, "1.9")
    assert peer_caps.field_supported(NEXT, None)


def test_filter_layout_drops_newer_fields():
    t, f = NEXT.split(".", 1)
    o = OLD.split(".", 1)[1]
    ot = OLD.split(".", 1)[0]
    layout = {"tabs": [{"children": [{"type": t, "id": "a", f: 1}, {"type": ot, "id": "b", o: 1}]}]}
    out, dropped = peer_caps.filter_layout(layout, "2.0")
    assert NEXT in dropped and f not in out["tabs"][0]["children"][0]
    assert f in layout["tabs"][0]["children"][0]
    same, none = peer_caps.filter_layout(layout, None)
    assert same is layout and none == []
    same, none = peer_caps.filter_layout(layout, "2.0", capabilities_manifest()["hash"])
    assert none == []


def test_hub_reads_hello_per_peer_and_baselines_old_app():
    from carterkit.hub import Hub
    h = Hub.__new__(Hub)
    h.phones = {}
    assert h.peer_app_version is None
    h._note_peer_hello({"msg_type": "control_sync_request", "_from": "a",
                        "appVersion": "2.3", "manifestHash": "x"})
    h._note_peer_hello({"msg_type": "control_sync_request", "_from": "b"})
    assert h.phones["b"]["appVersion"] == "2.0"
    assert h.peer_app_version == "2.0"
    assert h.peer_manifest_hash is None
    h.phones.pop("b")
    assert h.peer_app_version == "2.3" and h.peer_manifest_hash == "x"


# ─── background types (an app that meets one it does not know refuses the whole layout) ───

VISITS = {"type": "location.visits", "store": "visits"}
LIVE = {"type": "location.live", "store": "trail"}
STEPS = {"type": "sensors.steps", "store": "steps"}


def test_background_types_are_in_the_manifest_and_the_new_ones_are_newer_than_2_0_1():
    for kind in ("location.visits", "location.live", "sensors.activity", "sensors.steps",
                 "sensors.network", "sensors.headphones"):
        assert peer_caps.BACKGROUND_EVENT + kind in caps
    assert caps[peer_caps.BACKGROUND_EVENT + "location.visits"]["since"] == "2.0.1"
    # `next` until the app's release stamps it, then that release: newer than 2.0.1 either way.
    assert caps[peer_caps.BACKGROUND_EVENT + "location.live"]["since"] != "2.0.1"


def test_a_background_type_the_phone_cannot_read_is_left_out():
    layout = {"tabs": [], "background": [VISITS, LIVE, STEPS, dict(LIVE, store="again")]}
    assert peer_caps.background_unsupported(layout, "2.0.1") == ["location.live", "sensors.steps"]
    out, dropped = peer_caps.filter_layout(layout, "2.0.1")
    assert out["background"] == [VISITS]
    assert dropped == ["background.event.location.live", "background.event.sensors.steps"]
    assert len(layout["background"]) == 4, "the hub's own layout is untouched"


def test_the_background_key_goes_with_its_last_entry():
    out, dropped = peer_caps.filter_layout({"tabs": [], "background": [LIVE]}, "2.0.1")
    assert "background" not in out and dropped == ["background.event.location.live"]


def test_background_is_untouched_when_the_phone_cannot_be_judged():
    layout = {"tabs": [], "background": [VISITS, LIVE, {"type": "not.in.the.manifest"}]}
    for version, manifest in ((None, None), ("2.0.1", capabilities_manifest()["hash"])):
        assert peer_caps.background_unsupported(layout, version, manifest) == []
        same, dropped = peer_caps.filter_layout(layout, version, manifest)
        assert same is layout and dropped == []
    # A type the manifest does not list is never stripped: validate is what refuses it.
    out, _ = peer_caps.filter_layout(layout, "2.0.1")
    assert {"type": "not.in.the.manifest"} in out["background"]


def test_save_refuses_a_background_type_the_phone_cannot_read():
    import asyncio

    import pytest

    from carterkit.hubcore import HubError
    from carterkit.layout import Layout
    with Layout("T", id="t", cols=1, rows=1) as ui:
        ui.label("a", label="A")
        ui.background("location.live", store="trail")
    hub = ui.serve(name="t")
    hub.phones = {"phone": {"appVersion": "2.0.1", "manifestHash": "another"}}
    with pytest.raises(HubError, match="cannot read background type.*location.live"):
        asyncio.run(hub.save_layout())
