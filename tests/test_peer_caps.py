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
