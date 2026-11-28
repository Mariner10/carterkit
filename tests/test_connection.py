"""Tests for connection.py — the one-parser-for-every-artifact story."""

import base64
import json

import pytest

from carterkit import Connection
from carterkit.connection import DEFAULT_VALIDATOR


DEVICE_CRED = {
    "url": "wss://relay.example.net", "channel": "tmux", "role": "hub",
    "token": "short.lived.jwt", "refresh": "-longsecret", "did": "dv_abc",
    "k": base64.b64encode(bytes([5]) * 32).decode(),
}
ROOM_KEY = DEVICE_CRED["k"]


def test_parse_none_is_local():
    c = Connection.parse(None)
    assert c.kind == "local"
    kw = c.client_kwargs()
    assert kw["gateway_url"] == "ws://127.0.0.1:8765"


def test_parse_ws_url_selfhosted_roundtrips_both_sides():
    c = Connection.parse("ws://192.168.1.50:8765", channel="lab", token="key")
    assert c.kind == "selfhosted"
    block = c.layout_block()
    assert block["url"] == "ws://192.168.1.50:8765"
    assert block["identity"]["channel"] == "lab"
    assert block["token"] == "key"            # shared key: symmetric, embeds
    kw = c.client_kwargs(name="my-hub")
    assert kw["gateway_url"] == "ws://192.168.1.50:8765"
    assert kw["token"] == "key" and kw["name"] == "my-hub"


def test_parse_device_credential():
    c = Connection.parse(dict(DEVICE_CRED))
    assert c.kind == "device"
    kw = c.client_kwargs()
    assert kw["device_id"] == "dv_abc"
    assert kw["refresh_token"] == "-longsecret"
    assert kw["validator_url"] == DEFAULT_VALIDATOR
    assert kw["e2ee_key"] == ROOM_KEY and kw["room"] is True
    assert kw["role"] == "hub" and kw["channel"] == "tmux"


def test_device_credential_embedded_validator_wins():
    c = Connection.parse({**DEVICE_CRED, "validator": "https://dev.validator"})
    assert c.client_kwargs()["validator_url"] == "https://dev.validator"


def test_device_token_never_embeds_into_layout():
    c = Connection.parse(dict(DEVICE_CRED))
    block = c.layout_block()
    assert "token" not in block               # the phone joins with its own account
    assert block["url"] == "wss://relay.example.net"
    assert block["mode"] == "room" and block["e2eeKey"] == ROOM_KEY


def test_parse_layout_block_and_whole_layout():
    block = {"url": "ws://h:1", "token": "t",
             "identity": {"name": "CAR-TER", "channel": "home", "role": "controller"}}
    c = Connection.parse(block)
    assert c.kind == "selfhosted" and c.token == "t" and c.channel == "home"
    layout = {"name": "X", "version": 1, "tabs": [], "connection": block}
    assert Connection.parse(layout).url == "ws://h:1"


def test_parse_account_block_cannot_serve():
    room = {"mode": "room", "e2eeKey": ROOM_KEY, "identity": {"channel": "c", "role": "member"}}
    c = Connection.parse(room)
    assert c.kind == "account"
    with pytest.raises(ValueError, match="Add Hub"):
        c.client_kwargs()


def test_parse_file_and_overrides(tmp_path):
    p = tmp_path / "device.json"
    p.write_text(json.dumps(DEVICE_CRED))
    c = Connection.parse(str(p), channel="other")
    assert c.kind == "device" and c.channel == "other"


def test_parse_garbage_raises():
    with pytest.raises(ValueError):
        Connection.parse("not-a-url-or-file")
    with pytest.raises(ValueError):
        Connection.parse({"bogus": 1})
    with pytest.raises(TypeError):
        Connection.parse(42)


def test_qr_json_shape():
    c = Connection.parse("ws://h:1", channel="lab", token="k")
    qr = json.loads(c.qr_json())
    assert qr == {"url": "ws://h:1", "channel": "lab", "role": "controller", "token": "k"}


def test_short_or_malformed_e2ee_key_is_rejected():
    for bad in ("kk", "AAAA+base64key=", base64.b64encode(b"abcd").decode()):
        with pytest.raises(ValueError):
            Connection.parse({**DEVICE_CRED, "k": bad})


def test_local_connection_key_is_fresh_per_parse():
    assert Connection.parse(None).key != Connection.parse(None).key
    assert Connection.parse(None, key="").key == ""       # explicit opt-out still possible


# ── aif-iw7ff: a layout that routes gets identity can_route ─────────────────

AUDIO_LAYOUT = {"name": "Music", "version": 1, "audio": {"hub": "music-hub"}, "tabs": []}
ROUTE_LAYOUT = {"name": "Lab", "version": 1, "tabs": [{"children": [
    {"type": "button", "id": "go", "action": {"method": "meshsocket", "event": "route_msg_noreply",
                                              "payload": {"target_name": "rig"}}}]}]}
PLAIN_LAYOUT = {"name": "Lab", "version": 1, "tabs": [{"children": [
    {"type": "button", "id": "go", "action": {"method": "meshsocket", "event": "broadcast_request"}}]}]}


@pytest.mark.parametrize("layout,want", [
    (AUDIO_LAYOUT, True), (ROUTE_LAYOUT, True), (PLAIN_LAYOUT, False), (None, False),
    ({"tabs": [{"children": [{"type": "button", "action": {"method": "player", "verb": "toggle"}}]}]}, True),
    ({"connection": {"event": "route_msg"}, "tabs": []}, False),
])
def test_layout_routes(layout, want):
    from carterkit.connection import layout_routes
    assert layout_routes(layout) is want


def test_layout_block_grants_can_route_only_to_a_routing_layout():
    c = Connection.parse("ws://h:1", channel="lab", token="k")
    assert c.layout_block(for_layout=AUDIO_LAYOUT)["identity"]["can_route"] is True
    assert "can_route" not in c.layout_block(for_layout=PLAIN_LAYOUT)["identity"]
    assert "can_route" not in c.layout_block()["identity"]


# ── aif-iaght.23: a layout that broadcasts gets identity can_broadcast ──────
# A self-hosted relay lets only some roles broadcast by default, and "controller" is not one of
# them: a saved layout's buttons and its phone sensors were refused by the relay, silently.

PUBLISHER_LAYOUT = {"name": "Phone", "version": 1, "publishers": [{"sensor": "device", "interval": 2}], "tabs": []}
CHAT_LAYOUT = {"name": "Talk", "version": 1, "tabs": [{"children": [{"type": "chat", "id": "c"}]}]}


@pytest.mark.parametrize("layout,want", [
    (PLAIN_LAYOUT, True), (PUBLISHER_LAYOUT, True), (CHAT_LAYOUT, True),
    (AUDIO_LAYOUT, False), (ROUTE_LAYOUT, False), (None, False),
    ({"name": "x", "publishers": [], "tabs": []}, False),
    ({"connection": {"event": "broadcast_request"}, "tabs": []}, False),
])
def test_layout_broadcasts(layout, want):
    from carterkit.connection import layout_broadcasts
    assert layout_broadcasts(layout) is want


def test_layout_block_grants_can_broadcast_only_to_a_broadcasting_layout():
    c = Connection.parse("ws://h:1", channel="lab", token="k")
    assert c.layout_block(for_layout=PUBLISHER_LAYOUT)["identity"]["can_broadcast"] is True
    assert c.layout_block(for_layout=PLAIN_LAYOUT)["identity"]["can_broadcast"] is True
    assert "can_broadcast" not in c.layout_block(for_layout=AUDIO_LAYOUT)["identity"]
    assert "can_broadcast" not in c.layout_block()["identity"]


def test_hub_adopt_layout_stamps_can_route_for_a_routing_layout():
    from carterkit.hub import Hub
    hub = Hub(None, connection="ws://h:1", channel="lab", token="k")
    hub.adopt_layout(ROUTE_LAYOUT)
    assert hub.layout["connection"]["identity"]["can_route"] is True
    hub.adopt_layout(PLAIN_LAYOUT)
    assert "can_route" not in hub.layout["connection"]["identity"]
