"""Tests for CarterClient — async context manager, transparent E2EE seal/open, notify."""

import asyncio
import base64
import io
import json
import time

import pytest

import urllib.error

import carterkit.client as ckclient
from carterkit import (CarterClient, CarterNotifyError, notify_http,
                       device_refresh_http, CarterDeviceRevoked)
from carterkit.e2ee import E2EESession

K = base64.b64encode(bytes([1]) * 32).decode()


class _FakeSock:
    def __init__(self):
        self.sent = []
        self.handlers = {}
        self.reply = None
        self.events = []
        self.auth_token = "tok"  # device refresh updates this in place

    def on(self, t, f):
        self.handlers[t] = f

    async def send(self, t, payload=None, reply_to=None):
        self.sent.append((t, payload))

    async def request(self, t, payload=None, timeout=5.0):
        self.sent.append(("REQ:" + t, payload))
        return self.reply

    async def start(self):
        self.events.append("start")

    async def wait_until_ready(self):
        self.events.append("ready")

    async def stop(self, reason=None):
        self.events.append("stop")
        self.stopped_reason = reason   # meshsocket >= 0.1.2 records fault stops


def _client(key=K, **kw):
    c = CarterClient("ws://x", "tok", "home", role="device", e2ee_key=key, **kw)
    c._sock = _FakeSock()  # swap the real MeshSocket for a recorder
    return c


def test_async_context_manager_connects_and_closes():
    c = _client()

    async def run():
        async with c as ctx:
            assert ctx is c
        return c._sock.events

    assert asyncio.run(run()) == ["start", "ready", "stop"]


def test_broadcast_sealed_peer_opens():
    async def run():
        c = _client()
        await c.broadcast("hello", {"v": 1})
        t, payload = c._sock.sent[0]
        assert t == "broadcast_request"
        assert E2EESession.is_envelope(payload)
        peer = E2EESession(bytes([1]) * 32, is_device_side=False)
        assert _unstamped(peer.open(payload)) == {"msg_type": "hello", "v": 1, "_from": "hub"}   # sealed sender stamp

    asyncio.run(run())


def test_on_handler_decrypts_and_seals_reply():
    async def run():
        c = _client()
        got = {}
        c.on("toggle", lambda data: (got.update(data) or {"status": "ok"}))
        peer = E2EESession(bytes([1]) * 32, is_device_side=False)
        reply = await c._sock.handlers["toggle"](peer.seal({"key": "lamp", "value": True}))
        assert got == {"key": "lamp", "value": True}
        assert E2EESession.is_envelope(reply)
        assert peer.open(reply) == {"status": "ok", "_from": "hub"}

    asyncio.run(run())


def test_open_keeps_only_the_relays_sender_key():
    # MeshSocket 0.4.1: `_relayFrom` beside the ciphertext is the relay's; a sealed copy is the
    # peer's own claim. Outer `_from` still wins for reply addressing (acks), as in 0.4.0.
    c = _client()
    peer = E2EESession(bytes([1]) * 32, is_device_side=False)
    env = peer.seal({"msg_type": "x", "_from": "inner", "_relayFrom": "forged"})
    routed = c._open({**env, "_from": "phone", "_relayFrom": "phone"})
    assert routed["_relayFrom"] == "phone" and routed["_from"] == "phone"
    env = peer.seal({"msg_type": "x", "_from": "inner", "_relayFrom": "forged"})
    broadcast = c._open({**env, "_from": "Phone"})      # a broadcast: the relay stripped the key
    assert "_relayFrom" not in broadcast and broadcast["_from"] == "Phone"
    env = peer.seal({"msg_type": "x"})
    assert "_relayFrom" not in c._open({**env, "_relayFrom": 7})


def test_cleartext_when_no_key():
    async def run():
        c = _client(key=None)
        await c.broadcast("hello", {"v": 1})
        _, payload = c._sock.sent[0]
        assert _unstamped(payload) == {"msg_type": "hello", "v": 1}
        assert not E2EESession.is_envelope(payload)

    asyncio.run(run())


def _room_client():
    c = CarterClient("ws://x", "tok", "home", role="device", e2ee_key=K, room=True)
    c._sock = _FakeSock()
    return c


def test_room_broadcast_uses_group_cipher():
    async def run():
        c = _room_client()
        await c.broadcast("metrics", {"cpu": 7})
        _, payload = c._sock.sent[0]
        assert E2EESession.is_envelope(payload)
        peer = E2EESession.group(bytes([1]) * 32)  # a room member opens the hub's broadcast
        assert _unstamped(peer.open(payload)) == {"msg_type": "metrics", "cpu": 7, "_from": "hub"}

    asyncio.run(run())


def test_authority_answers_control_sync_request():
    async def run():
        c = _room_client()
        c.set_control_state("thermostat", 68)
        c.set_control_state("lamp", True)
        c.enable_state_authority()
        peer = E2EESession.group(bytes([1]) * 32)
        await c._sock.handlers["broadcast"](peer.seal({"msg_type": "control_sync_request", "from": "guest-abc12"}))
        snaps = [p for (t, p) in c._sock.sent if t == "broadcast_request"]
        assert snaps, "authority sent no snapshot"
        data = peer.open(snaps[-1])
        assert data["msg_type"] == "control_snapshot"
        assert data["to"] == "guest-abc12"
        assert data["v"] == 1
        assert data["controls"] == {"thermostat": 68, "lamp": True}

    asyncio.run(run())


def test_snapshot_carries_stable_epoch():
    async def run():
        c = _room_client()
        c.set_control_state("x", 1)
        c.enable_state_authority()
        peer = E2EESession.group(bytes([1]) * 32)
        for _ in range(2):
            await c._sock.handlers["broadcast"](peer.seal({"msg_type": "control_sync_request", "from": "g"}))
        snaps = [peer.open(p) for (t, p) in c._sock.sent if t == "broadcast_request"]
        assert [s["v"] for s in snaps] == [1, 2]
        epoch = snaps[0]["epoch"]
        assert isinstance(epoch, str) and len(epoch) == 32
        int(epoch, 16)  # uuid4 hex
        assert snaps[1]["epoch"] == epoch == c._state_epoch

    asyncio.run(run())


def test_two_clients_get_different_epochs():
    assert _room_client()._state_epoch != _room_client()._state_epoch


def test_authority_hello_sent_sealed_on_reconnect():
    async def run():
        c = _room_client()
        c._sock.name = "hub-node"
        c.enable_state_authority()
        assert c._sock.sent == []  # not connected yet: nothing sent
        cb = c._sock.on_reconnect_callback
        assert cb is not None
        await cb()   # first identify
        await cb()   # a reconnect
        hellos = [p for (t, p) in c._sock.sent if t == "broadcast_request"]
        assert len(hellos) == 2
        peer = E2EESession.group(bytes([1]) * 32)
        for p in hellos:
            assert E2EESession.is_envelope(p)
            data = peer.open(p)
            assert data["msg_type"] == "control_authority_hello"
            assert data["epoch"] == c._state_epoch
            assert data["from"] == "hub-node"

    asyncio.run(run())


def test_authority_hello_chains_existing_reconnect_callback():
    async def run():
        calls = []

        async def prior_async():
            calls.append("async")

        for prior in (lambda: calls.append("sync"), prior_async):
            c = _room_client()
            c._sock.on_reconnect_callback = prior
            c.enable_state_authority()
            c.enable_state_authority()  # idempotent: no double hello
            await c._sock.on_reconnect_callback()
            assert len([t for (t, _) in c._sock.sent if t == "broadcast_request"]) == 1
        assert calls == ["sync", "async"]

    asyncio.run(run())


def test_authority_hello_sent_immediately_when_already_connected():
    async def run():
        c = _room_client()
        c._sock._connected_event = asyncio.Event()
        c._sock._connected_event.set()
        c.enable_state_authority()
        await c._hello_task
        peer = E2EESession.group(bytes([1]) * 32)
        hellos = [peer.open(p) for (t, p) in c._sock.sent if t == "broadcast_request"]
        assert [h["msg_type"] for h in hellos] == ["control_authority_hello"]

    asyncio.run(run())


def test_authority_hello_consumed_not_forwarded():
    async def run():
        c = _room_client()
        got = []
        c.on_broadcast(lambda d: got.append(d))
        c.enable_state_authority()
        peer = E2EESession.group(bytes([1]) * 32)
        await c._sock.handlers["broadcast"](peer.seal(
            {"msg_type": "control_authority_hello", "epoch": "e" * 32, "from": "other-hub"}))
        assert got == []
        assert c._sock.sent == []  # a peer's hello triggers nothing on a hub

    asyncio.run(run())


def test_non_authority_sends_no_hello():
    async def run():
        c = _room_client()
        c.set_control_state("x", 1)
        assert getattr(c._sock, "on_reconnect_callback", None) is None
        c._sock._connected_event = asyncio.Event()
        c._sock._connected_event.set()
        c.on_broadcast(lambda d: None)
        await asyncio.sleep(0)
        assert c._sock.sent == []

    asyncio.run(run())


def test_authority_silent_without_state():
    async def run():
        c = _room_client()
        c.enable_state_authority()
        peer = E2EESession.group(bytes([1]) * 32)
        await c._sock.handlers["broadcast"](peer.seal({"msg_type": "control_sync_request", "from": "g"}))
        assert c._sock.sent == []  # nothing recorded to snapshot

    asyncio.run(run())


def test_authority_consumes_sync_frames_not_forwarded():
    async def run():
        c = _room_client()
        c.set_control_state("x", 1)
        got = []
        c.on_broadcast(lambda d: got.append(d))
        c.enable_state_authority()
        peer = E2EESession.group(bytes([1]) * 32)
        # protocol frames are consumed (answered), never handed to the app handler
        await c._sock.handlers["broadcast"](peer.seal({"msg_type": "control_sync_request", "from": "g"}))
        await c._sock.handlers["broadcast"](peer.seal({"msg_type": "control_snapshot", "to": "g", "v": 1, "controls": {}}))
        assert got == []
        # a normal app broadcast is forwarded
        await c._sock.handlers["broadcast"](peer.seal({"msg_type": "evt", "v": 2}))
        assert {"msg_type": "evt", "v": 2} in got

    asyncio.run(run())


def test_non_authority_never_answers():
    async def run():
        c = _room_client()
        c.set_control_state("x", 1)        # recorded, but authority not enabled
        c.on_broadcast(lambda d: None)     # arm the listener without becoming authority
        peer = E2EESession.group(bytes([1]) * 32)
        await c._sock.handlers["broadcast"](peer.seal({"msg_type": "control_sync_request", "from": "g"}))
        assert c._sock.sent == []          # consumed but never answered

    asyncio.run(run())


def test_notify_http_maps_args_to_request():
    captured = {}

    def fake_send(url, headers, body_bytes):
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = json.loads(body_bytes.decode())
        return {"sent": 2, "stale": 0}

    out = notify_http("https://v.example.com/", "jwt-123", "Garage", "Door open",
                      channel="home", data={"ruleId": "test"}, _send=fake_send)
    assert out == {"sent": 2, "stale": 0}
    assert captured["url"] == "https://v.example.com/alerts/notify"
    assert captured["headers"]["Authorization"] == "jwt-123"
    p = captured["payload"]
    assert p["title"] == "Garage" and p["body"] == "Door open"
    assert p["channel"] == "home" and p["sound"] == "default"
    assert p["data"] == {"ruleId": "test"}
    assert "badge" not in p and "category" not in p


def test_notify_http_validates_title_body():
    for bad in [("", "b"), ("t", ""), ("x" * 257, "b"), ("t", "y" * 257)]:
        with pytest.raises(ValueError):
            notify_http("https://v/", "jwt", bad[0], bad[1], _send=lambda *a: {})


def test_client_notify_requires_validator_creds():
    async def run():
        c = _client()  # no validator_url / session_jwt
        with pytest.raises(CarterNotifyError) as ei:
            await c.notify("t", "b")
        assert ei.value.status == 0

    asyncio.run(run())


def test_device_refresh_http_maps_args_to_request():
    captured = {}

    def fake_send(url, headers, body_bytes):
        captured["url"] = url
        captured["payload"] = json.loads(body_bytes.decode())
        return {"deviceToken": "fresh-tok", "expiresAt": 123}

    out = device_refresh_http("https://v.example.com/", "dv_1", "secret-9", _send=fake_send)
    assert out == {"deviceToken": "fresh-tok", "expiresAt": 123}
    assert captured["url"] == "https://v.example.com/devices/sessions/refresh"
    assert captured["payload"] == {"deviceId": "dv_1", "refreshToken": "secret-9"}


def test_device_refresh_http_raises_on_revoke():
    def revoked_send(url, headers, body_bytes):
        raise urllib.error.HTTPError(url, 403, "Forbidden", {}, io.BytesIO(b"device revoked"))

    with pytest.raises(CarterDeviceRevoked):
        device_refresh_http("https://v/", "dv_1", "secret", _send=revoked_send)


def test_refresh_device_token_updates_socket_token():
    async def run():
        c = _client(key=None, validator_url="https://v/", device_id="dv_1", refresh_token="secret")
        orig = ckclient.device_refresh_http
        ckclient.device_refresh_http = lambda *a, **k: {"deviceToken": "fresh-tok", "expiresAt": 9}
        try:
            await c.refresh_device_token()
        finally:
            ckclient.device_refresh_http = orig
        assert c._sock.auth_token == "fresh-tok"  # reconnects now use the fresh token

    asyncio.run(run())


def test_client_notify_forwards_to_helper():
    async def run():
        captured = {}

        def fake_send(url, headers, body_bytes):
            captured["payload"] = json.loads(body_bytes.decode())
            return {"sent": 1, "stale": 0}

        c = _client(key=None, validator_url="https://v/", session_jwt="jwt-9")
        orig = ckclient.notify_http
        ckclient.notify_http = lambda *a, **k: orig(*a, _send=fake_send, **k)
        try:
            out = await c.notify("Garage", "Door open", channel="home")
        finally:
            ckclient.notify_http = orig
        assert out == {"sent": 1, "stale": 0}
        assert captured["payload"]["title"] == "Garage"

    asyncio.run(run())


# ─── join signal + ack'd commands ────────────────────────────────────────────


def test_on_sync_request_fires_for_control_sync_request_only():
    async def run():
        c = _client(key=None)
        seen = []
        c.on_sync_request(seen.append)
        handler = c._sock.handlers["broadcast"]
        await handler({"msg_type": "control_sync_request", "from": "Phone",
                       "dynamic": ["ui.rooms"]})
        await handler({"msg_type": "telemetry", "v": 1})   # data, not a join
        assert len(seen) == 1 and seen[0]["from"] == "Phone"
        assert seen[0]["dynamic"] == ["ui.rooms"]          # deck scoping survives

    asyncio.run(run())


def test_authority_answer_and_sync_request_handler_share_the_request():
    async def run():
        c = _client(key=None)
        c.enable_state_authority()
        c.set_control_state("master", 80)
        joined = []
        c.on_sync_request(joined.append)
        await c._sock.handlers["broadcast"](
            {"msg_type": "control_sync_request", "from": "Phone"})
        assert [p.get("msg_type") for _, p in c._sock.sent] == ["control_snapshot"]
        assert len(joined) == 1

    asyncio.run(run())


def test_command_ack_ok_when_handler_reports_handled():
    async def run():
        c = _client(key=None)
        got = []

        def handle(data):
            got.append(data)
            return True                                    # "this was mine"

        c.on_broadcast(handle)
        c.enable_command_acks()
        await c._sock.handlers["broadcast"](
            {"msg_type": "light.power", "on": True, "_cmd": "c-1", "_from": "Phone"})
        assert got[0]["msg_type"] == "light.power"
        t, ack = c._sock.sent[0]
        assert t == "broadcast_request"
        assert _unstamped(ack) == {"msg_type": "command_ack", "cmd_id": "c-1",
                       "to": "Phone", "ok": True}

    asyncio.run(run())


def test_no_ack_when_handler_reports_unhandled():
    async def run():
        c = _client(key=None)
        c.on_broadcast(lambda d: None)     # observed, but not handled
        c.enable_command_acks()
        await c._sock.handlers["broadcast"](
            {"msg_type": "someone.elses", "_cmd": "c-9", "_from": "Phone"})
        assert c._sock.sent == []          # silence → the app times out + reverts

    asyncio.run(run())


def test_command_ack_not_ok_when_handler_raises_and_still_raises():
    async def run():
        c = _client(key=None)

        def boom(_data):
            raise RuntimeError("handler exploded")

        c.on_broadcast(boom)
        c.enable_command_acks()
        with pytest.raises(RuntimeError):
            await c._sock.handlers["broadcast"](
                {"msg_type": "x", "_cmd": "c-2", "_from": "Phone"})
        _, ack = c._sock.sent[0]
        assert ack["ok"] is False and ack["cmd_id"] == "c-2"

    asyncio.run(run())


def test_unstamped_frames_get_no_ack():
    async def run():
        c = _client(key=None)
        c.on_broadcast(lambda d: True)
        c.enable_command_acks()
        await c._sock.handlers["broadcast"]({"msg_type": "light.power", "on": False})
        assert c._sock.sent == []

    asyncio.run(run())


def test_command_ack_frames_are_protocol_not_data():
    async def run():
        c = _client(key=None)
        got = []
        c.on_broadcast(got.append)
        await c._sock.handlers["broadcast"](
            {"msg_type": "command_ack", "cmd_id": "c-1", "to": "Phone", "ok": True})
        assert got == []                   # another hub's ack never leaks as data

    asyncio.run(run())


def test_connect_pre_refreshes_expired_device_token():
    async def run():
        c = _client(key=None, validator_url="https://v/", device_id="dv_1",
                    refresh_token="secret")
        orig = ckclient.device_refresh_http
        ckclient.device_refresh_http = lambda *a, **k: {"deviceToken": "fresh-tok",
                                                        "expiresAt": 9}
        try:
            await c.connect()
        finally:
            ckclient.device_refresh_http = orig
            if c._refresh_task:
                c._refresh_task.cancel()
        # the socket dialed WITH the freshly minted token, not the stale one
        assert c._sock.auth_token == "fresh-tok"
        assert c._sock.events[:2] == ["start", "ready"]

    asyncio.run(run())


def test_connect_survives_transient_refresh_failure():
    async def run():
        c = _client(key=None, validator_url="https://v/", device_id="dv_1",
                    refresh_token="secret")
        orig = ckclient.device_refresh_http

        def boom(*a, **k):
            raise CarterNotifyError(500, "validator down")
        ckclient.device_refresh_http = boom
        try:
            await c.connect()          # falls through to the stored token
        finally:
            ckclient.device_refresh_http = orig
            if c._refresh_task:
                c._refresh_task.cancel()
        assert c._sock.events[:2] == ["start", "ready"]

    asyncio.run(run())


# ─── notification personalization (notify v2) ────────────────────────────────


def test_notify_http_maps_rich_fields():
    captured = {}

    def fake_send(url, headers, body_bytes):
        captured["payload"] = json.loads(body_bytes.decode())
        return {"sent": 1, "stale": 0}

    notify_http("https://v/", "jwt", "Garage", "Door open",
                subtitle="Bay 2", interruption="time-sensitive", relevance=0.8,
                thread_id="layout-abc", image="https://x/img.jpg",
                sender=("Monroe", "https://x/ava.jpg"),
                actions=[{"id": "ack", "title": "Acknowledge"},
                         {"id": "del", "title": "Delete", "destructive": True}],
                notif_id="n123", _send=fake_send)
    p = captured["payload"]
    assert p["subtitle"] == "Bay 2"
    assert p["interruption"] == "time-sensitive"
    assert p["relevance"] == 0.8
    assert p["threadId"] == "layout-abc"
    assert p["imageURL"] == "https://x/img.jpg"
    assert p["sender"] == {"name": "Monroe", "avatarURL": "https://x/ava.jpg"}
    assert p["actions"] == [{"id": "ack", "title": "Acknowledge"},
                            {"id": "del", "title": "Delete", "destructive": True}]
    assert p["notifId"] == "n123"


def test_notify_http_rejects_bad_fields():
    ok = lambda *a: {}
    with pytest.raises(ValueError, match="Apple approval"):
        notify_http("https://v/", "jwt", "t", "b", interruption="critical", _send=ok)
    with pytest.raises(ValueError):
        notify_http("https://v/", "jwt", "t", "b", interruption="loud", _send=ok)
    with pytest.raises(ValueError):
        notify_http("https://v/", "jwt", "t", "b", relevance=1.5, _send=ok)
    with pytest.raises(ValueError, match="at most 4"):
        notify_http("https://v/", "jwt", "t", "b", _send=ok,
                    actions=[{"id": str(i), "title": "x"} for i in range(5)])
    with pytest.raises(ValueError, match="CarterClient.notify"):
        notify_http("https://v/", "jwt", "t", "b", _send=ok,
                    actions={"ack": ("Acknowledge", lambda d: None)})
    with pytest.raises(ValueError):
        notify_http("https://v/", "jwt", "t", "b", sender=("Monroe", "x", "y"), _send=ok)


def test_notify_sender_forms():
    from carterkit.client import _normalize_sender
    assert _normalize_sender("Monroe") == {"name": "Monroe"}
    assert _normalize_sender(("Monroe", "https://a")) == {"name": "Monroe", "avatarURL": "https://a"}
    assert _normalize_sender({"name": "Monroe", "avatar_url": "https://a"}) == \
        {"name": "Monroe", "avatarURL": "https://a"}


def _notify_client(**kw):
    c = _client(key=None, validator_url="https://v/", session_jwt="jwt-9", **kw)
    return c


def _capture_notify(monkeypatch_target_module, captured):
    def fake_send(url, headers, body_bytes):
        captured["payload"] = json.loads(body_bytes.decode())
        return {"sent": 1, "stale": 0}
    orig = monkeypatch_target_module.notify_http
    monkeypatch_target_module.notify_http = lambda *a, **k: orig(*a, _send=fake_send, **k)
    return orig


def test_client_notify_defaults_channel_and_thread():
    async def run():
        captured = {}
        c = _notify_client()  # mesh channel "home"
        orig = _capture_notify(ckclient, captured)
        try:
            await c.notify("T", "B", sender="Monroe", criticality="active")
        finally:
            ckclient.notify_http = orig
        p = captured["payload"]
        assert p["channel"] == "home"           # tap-routing key from the mesh channel
        assert p["threadId"] == "Monroe"        # persona implies a stable thread
        assert p["interruption"] == "active"    # criticality alias
        assert p["sender"] == {"name": "Monroe"}

    asyncio.run(run())


def test_client_notify_action_callbacks_dispatch():
    async def run():
        captured = {}
        taps = []
        c = _notify_client()
        orig = _capture_notify(ckclient, captured)
        try:
            out = await c.notify("T", "B", actions={
                "ack": ("Acknowledge", lambda d: taps.append(("cb", d["actionId"]))),
                "info": "Details"})  # no callback for this one
        finally:
            ckclient.notify_http = orig
        p = captured["payload"]
        notif_id = p["notifId"]
        assert notif_id  # minted because a callback was registered
        assert {a["id"] for a in p["actions"]} == {"ack", "info"}

        seen = []
        c.on_notif_action(lambda d: seen.append(d["actionId"]))
        tap = {"msg_type": "notif_action", "notifId": notif_id, "actionId": "ack"}
        await c._sock.handlers["broadcast"](tap)
        assert taps == [("cb", "ack")]
        assert seen == ["ack"]
        # unknown action id: only the catch-all fires
        await c._sock.handlers["broadcast"](
            {"msg_type": "notif_action", "notifId": notif_id, "actionId": "zzz"})
        assert taps == [("cb", "ack")] and seen == ["ack", "zzz"]

    asyncio.run(run())


def test_notif_action_consumed_not_forwarded_to_on_broadcast():
    async def run():
        c = _notify_client()
        got = []
        c.on_broadcast(lambda d: got.append(d))
        await c._sock.handlers["broadcast"](
            {"msg_type": "notif_action", "notifId": "n1", "actionId": "a"})
        assert got == []  # kit plane, like control_sync_request

    asyncio.run(run())


def test_room_client_notify_seals_content_fields():
    async def run():
        captured = {}
        c = CarterClient("ws://x", "tok", "home", role="device", e2ee_key=K, room=True,
                         validator_url="https://v/", session_jwt="jwt-9")
        c._sock = _FakeSock()
        orig = _capture_notify(ckclient, captured)
        try:
            await c.notify("Secret title", "Secret body", subtitle="Secret sub",
                           image="https://x/i.jpg", sender=("Monroe", "https://x/a.jpg"),
                           thread_id="th", relevance=0.5)
        finally:
            ckclient.notify_http = orig
        p = captured["payload"]
        # placeholders in the clear, content sealed
        assert p["title"] == "CAR-TER" and p["body"] == "New notification"
        assert "subtitle" not in p and "imageURL" not in p and "sender" not in p
        # delivery hints stay clear
        assert p["threadId"] == "th" and p["relevance"] == 0.5 and p["channel"] == "home"
        env = p["data"]["enc"]
        assert E2EESession.is_envelope(env)
        clear = E2EESession.group(bytes([1]) * 32).open(env)
        assert clear == {"title": "Secret title", "body": "Secret body",
                         "subtitle": "Secret sub", "imageURL": "https://x/i.jpg",
                         "sender": {"name": "Monroe", "avatarURL": "https://x/a.jpg"}}

    asyncio.run(run())


def test_room_client_notify_seals_routing_with_the_content():
    from carterkit import Button, Target

    async def run():
        captured = {}
        c = CarterClient("ws://x", "tok", "home", role="device", e2ee_key=K, room=True,
                         validator_url="https://v/", session_jwt="jwt-9")
        c._sock = _FakeSock()
        orig = _capture_notify(ckclient, captured)
        try:
            await c.notify("Door open", "Bay 2", layout_id="garage",
                           open=Target(control="door", press=True),
                           buttons=[Button("close", "Close", open=Target(control="close", press=True))],
                           expires_in=600)
        finally:
            ckclient.notify_http = orig
        p = captured["payload"]
        data = p["data"]
        # Nothing to swap beside the seal: routing is only inside it.
        assert "target" not in data and "buttonTargets" not in data and "expiresAt" not in data
        assert all("open" not in a for a in p["actions"])
        clear = E2EESession.group(bytes([1]) * 32).open(data["enc"])
        assert clear["target"] == "carter://glance?layout=garage&control=door&press=1"
        assert clear["buttonTargets"] == {"close": "carter://glance?layout=garage&control=close&press=1"}
        assert isinstance(clear["expiresAt"], int)

    asyncio.run(run())


def test_notify_encrypt_true_requires_room_cipher():
    async def run():
        c = _notify_client()  # no e2ee at all
        with pytest.raises(CarterNotifyError, match="room"):
            await c.notify("T", "B", encrypt=True)
        d = _client(validator_url="https://v/", session_jwt="jwt")  # directional cipher
        with pytest.raises(CarterNotifyError, match="room"):
            await d.notify("T", "B", encrypt=True)

    asyncio.run(run())


def test_room_client_notify_encrypt_false_stays_clear():
    async def run():
        captured = {}
        c = CarterClient("ws://x", "tok", "home", role="device", e2ee_key=K, room=True,
                         validator_url="https://v/", session_jwt="jwt-9")
        c._sock = _FakeSock()
        orig = _capture_notify(ckclient, captured)
        try:
            await c.notify("Plain", "Text", encrypt=False)
        finally:
            ckclient.notify_http = orig
        p = captured["payload"]
        assert p["title"] == "Plain" and "data" not in p

    asyncio.run(run())


# ─── notification targets (T1: open / link / per-button targets / expires_in) ──


def _capture_http():
    captured = {}

    def fake_send(url, headers, body_bytes):
        captured["payload"] = json.loads(body_bytes.decode())
        return {"sent": 1, "stale": 0}
    return captured, fake_send


def test_notify_http_serializes_targets_into_data():
    from carterkit import Button, Target
    captured, fake_send = _capture_http()
    notify_http("https://v/", "jwt", "Water", "Long flow event", layout_id="water",
                data={"ruleId": "flow"}, open=Target(control="scan", big=True),
                buttons=[Button("label", "Shower", open=Target(control="label-shower", press=True)),
                         Button("ignore", "Ignore")],
                expires_in=3600, _send=fake_send)
    p = captured["payload"]
    assert p["layoutId"] == "water"
    assert p["data"]["ruleId"] == "flow"
    # Every target is one link (docs/LINKS.md); the layout defaults to layout_id.
    assert p["data"]["target"] == "carter://glance?layout=water&control=scan&big=1"
    assert p["data"]["buttonTargets"] == {"label": "carter://glance?layout=water&control=label-shower&press=1"}
    # A target button opens the app; the target itself never rides on the action object.
    assert p["actions"] == [{"id": "label", "title": "Shower", "foreground": True},
                            {"id": "ignore", "title": "Ignore"}]
    assert 0 < p["data"]["expiresAt"] - time.time() <= 3600


def test_notify_http_link_and_dict_forms():
    from carterkit import Target
    captured, fake_send = _capture_http()
    notify_http("https://v/", "jwt", "T", "B", link="carter://glance?layout=garage",
                actions={"open": {"title": "Open bay", "open": {"tab": "bays", "layout": "garage"}},
                         "web": {"title": "Docs", "link": "https://example.com/doc"}},
                _send=fake_send)
    p = captured["payload"]
    assert p["data"] == {"target": "carter://glance?layout=garage",
                         "buttonTargets": {"open": "carter://glance?layout=garage&tab=bays",
                                           "web": "https://example.com/doc"}}
    assert Target(control="fan", tab=1).to_wire("lab") == "carter://glance?layout=lab&tab=1&control=fan"
    assert Target(layout="lab", tab="main", control="a b", big=True, press=True).to_wire() == \
        "carter://glance?layout=lab&tab=main&control=a%20b&big=1&press=1"


def test_notify_without_targets_sends_no_data():
    captured, fake_send = _capture_http()
    notify_http("https://v/", "jwt", "T", "B", actions=[{"id": "ack", "title": "Ack"}], _send=fake_send)
    assert "data" not in captured["payload"]


def test_notify_target_validation():
    from carterkit import Button, Target
    ok = lambda *a: {}
    with pytest.raises(ValueError, match="need a control"):
        Target(press=True)
    with pytest.raises(ValueError, match="names a layout"):
        Target()
    with pytest.raises(ValueError, match="tab"):
        Target(tab=True)
    with pytest.raises(ValueError, match="not both"):
        notify_http("https://v/", "jwt", "t", "b", open=Target(control="x"), link="https://x/", _send=ok)
    with pytest.raises(ValueError, match="not both"):
        notify_http("https://v/", "jwt", "t", "b", actions=[], buttons=[], _send=ok)
    with pytest.raises(ValueError, match="calls back"):
        Button("a", "A", open=Target(control="x"), callback=lambda d: None)
    with pytest.raises(ValueError, match="inline reply"):
        Button("a", "A", link="https://x/", text_input=True)
    with pytest.raises(ValueError, match="expires_in"):
        notify_http("https://v/", "jwt", "t", "b", expires_in=0, _send=ok)
    with pytest.raises(ValueError, match="already carries"):
        notify_http("https://v/", "jwt", "t", "b", data={"target": {}}, link="https://x/", _send=ok)
    with pytest.raises(ValueError, match="unknown target"):
        notify_http("https://v/", "jwt", "t", "b", open={"control": "x", "colour": "red"}, _send=ok)
    with pytest.raises(ValueError, match="needs a layout"):
        notify_http("https://v/", "jwt", "t", "b", open=Target(control="x"), _send=ok)


def test_client_notify_targets_with_callbacks_and_late_replay():
    from carterkit import Button, Target

    async def run():
        captured = {}
        taps = []
        c = _notify_client()
        orig = _capture_notify(ckclient, captured)
        try:
            await c.notify("Scan", "Ready to scan", layout_id="scanner", open=Target(control="scan", big=True),
                           buttons=[Button("ack", "Got it", callback=taps.append),
                                    Button("go", "Scan now", open=Target(control="scan", press=True))],
                           expires_in=600)
        finally:
            ckclient.notify_http = orig
        p = captured["payload"]
        assert p["data"]["target"] == "carter://glance?layout=scanner&control=scan&big=1"
        assert p["data"]["buttonTargets"] == {"go": "carter://glance?layout=scanner&control=scan&press=1"}
        assert all("open" not in a for a in p["actions"])
        # A callback replayed from the app's inbox arrives late, with its age.
        late = {"msg_type": "notif_action", "notifId": p["notifId"], "actionId": "ack",
                "late": True, "ageSeconds": 900}
        await c._sock.handlers["broadcast"](late)
        assert taps and taps[0]["late"] is True and taps[0]["ageSeconds"] == 900

    asyncio.run(run())


# ---------------------------------------------------------------------------
# Device-token refresh POLICY.
#
# The HTTP mapping (403 -> CarterDeviceRevoked) was always covered, but the loop
# that CONSUMES it was not — and that is where the damage was: one 403 set
# `revoked`, stopped the socket and returned, with no log and no retry, leaving a
# hub permanently unreachable while looking healthy. The validator answers 401 for
# a bad credential, so a 403 is not by itself proof the device is gone.
# ---------------------------------------------------------------------------

class _RefusingValidator:
    """Stands in for device_refresh_http: 403s `fails` times, then succeeds."""

    def __init__(self, fails, forever=False):
        self.fails, self.forever, self.calls = fails, forever, 0

    def __call__(self, *a, **k):
        self.calls += 1
        if self.forever or self.calls <= self.fails:
            raise CarterDeviceRevoked("forbidden")
        return {"deviceToken": f"tok-{self.calls}", "expiresAt": 9}


def _refresh_client(validator, **kw):
    c = _client(key=None, validator_url="https://v/", device_id="dv_1",
                refresh_token="secret", **kw)
    ckclient.device_refresh_http = validator
    return c


def test_isolated_403_does_not_revoke_or_stop_the_socket():
    """The exact production failure: one transient 403 must not kill the client."""
    orig = ckclient.device_refresh_http
    try:
        v = _RefusingValidator(fails=1)
        c = _refresh_client(v)

        async def run():
            await c._refresh_confirming_revocation(delay=0)

        asyncio.run(run())
        assert c.revoked is False
        assert "stop" not in c._sock.events, "a single 403 must not stop the socket"
        assert c._sock.auth_token.startswith("tok-"), "the retry must apply its token"
    finally:
        ckclient.device_refresh_http = orig


def test_sustained_403_still_confirms_revocation():
    orig = ckclient.device_refresh_http
    try:
        v = _RefusingValidator(fails=0, forever=True)
        c = _refresh_client(v)

        async def run():
            with pytest.raises(CarterDeviceRevoked):
                await c._refresh_confirming_revocation(delay=0)

        asyncio.run(run())
        assert v.calls == ckclient.REFRESH_CONFIRM_ATTEMPTS, \
            "revocation must be confirmed, not assumed on the first refusal"
    finally:
        ckclient.device_refresh_http = orig


def test_refresh_loop_survives_transient_403_and_keeps_running():
    orig = ckclient.device_refresh_http
    try:
        v = _RefusingValidator(fails=1)
        c = _refresh_client(v)
        c._refresh_interval = 0

        async def run():
            task = asyncio.create_task(c._device_refresh_loop())
            for _ in range(50):                    # let several ticks run
                await asyncio.sleep(0)
            done = task.done()
            task.cancel()
            return done

        assert asyncio.run(run()) is False, "the loop must not exit on a transient 403"
        assert c.revoked is False
        assert "stop" not in c._sock.events
    finally:
        ckclient.device_refresh_http = orig


def test_refresh_loop_stops_socket_with_a_reason_on_real_revocation():
    orig = ckclient.device_refresh_http
    try:
        v = _RefusingValidator(fails=0, forever=True)
        c = _refresh_client(v)
        c._refresh_interval = 0
        saved = ckclient.REFRESH_CONFIRM_DELAY
        ckclient.REFRESH_CONFIRM_DELAY = 0
        try:
            asyncio.run(c._device_refresh_loop())    # returns once confirmed
        finally:
            ckclient.REFRESH_CONFIRM_DELAY = saved
        assert c.revoked is True
        assert "stop" in c._sock.events, "a confirmed revocation must stop the socket"
        assert c._sock.stopped_reason and "revoked" in c._sock.stopped_reason, \
            "the stop must be marked a FAULT so the supervisor logs why it died"
    finally:
        ckclient.device_refresh_http = orig


def test_connect_survives_a_transient_403_instead_of_crashing_the_caller():
    """An unguarded connect() that re-raises on one 403 crash-loops the consumer."""
    orig = ckclient.device_refresh_http
    try:
        v = _RefusingValidator(fails=1)
        c = _refresh_client(v)
        saved = ckclient.REFRESH_CONNECT_DELAY
        ckclient.REFRESH_CONNECT_DELAY = 0
        try:
            asyncio.run(c.connect())                 # must NOT raise
        finally:
            ckclient.REFRESH_CONNECT_DELAY = saved
        assert c.revoked is False
        assert c._sock.events[:2] == ["start", "ready"]
    finally:
        ckclient.device_refresh_http = orig


def test_connect_still_raises_when_revocation_is_confirmed():
    orig = ckclient.device_refresh_http
    try:
        v = _RefusingValidator(fails=0, forever=True)
        c = _refresh_client(v)
        saved = ckclient.REFRESH_CONNECT_DELAY
        ckclient.REFRESH_CONNECT_DELAY = 0
        try:
            with pytest.raises(CarterDeviceRevoked):
                asyncio.run(c.connect())
        finally:
            ckclient.REFRESH_CONNECT_DELAY = saved
        assert c.revoked is True
        assert "start" not in c._sock.events
    finally:
        ckclient.device_refresh_http = orig


# ─── glance refresh + silent route (the hybrid delivery decision) ─────────────

GLANCE = {"layoutId": "printer.json",
          "hero": {"controlId": "nozzle", "label": "Nozzle", "kind": "gauge", "value": 213}}


def _capture():
    captured = {}

    def fake_send(url, headers, body_bytes):
        captured["payload"] = json.loads(body_bytes.decode())
        return {"sent": 1, "stale": 0}

    return captured, fake_send


def test_alerting_push_carries_glance_alongside_the_alert():
    """The alerting route is the one that still refreshes surfaces after a
    force-quit, because it runs the notification service extension."""
    captured, send = _capture()
    notify_http("https://v/", "jwt", "Hot", "213C", glance=GLANCE, _send=send)
    p = captured["payload"]
    assert p["glance"] == GLANCE
    assert p["title"] == "Hot" and p["body"] == "213C"
    assert "silent" not in p


def test_silent_push_drops_every_presentation_field():
    """A background push must carry no alert/sound/badge — including any of them
    makes APNs treat it as user-visible and the silence is lost. Presentation
    fields are dropped rather than sent and ignored."""
    captured, send = _capture()
    notify_http("https://v/", "jwt", "", "", silent=True, glance=GLANCE,
                channel="home", subtitle="ignored", badge=3,
                interruption="time-sensitive", image="https://x/i.jpg", _send=send)
    p = captured["payload"]
    assert p["silent"] is True
    assert p["glance"] == GLANCE
    assert p["channel"] == "home"          # routing survives
    for gone in ("title", "body", "sound", "subtitle", "badge",
                 "interruption", "imageURL"):
        assert gone not in p, f"silent push must not carry {gone}"


def test_silent_push_needs_something_to_deliver():
    ok = lambda *a: {}
    with pytest.raises(ValueError, match="glance= or data="):
        notify_http("https://v/", "jwt", "", "", silent=True, _send=ok)
    # ...but a glance block alone is a complete silent push.
    notify_http("https://v/", "jwt", "", "", silent=True, glance=GLANCE, _send=ok)
    # ...and so is data alone.
    notify_http("https://v/", "jwt", "", "", silent=True, data={"k": "v"}, _send=ok)


def test_silent_push_does_not_require_title_or_body():
    """They are meaningless on a route that shows nothing; requiring them would
    force callers to send dead text."""
    ok = lambda *a: {}
    notify_http("https://v/", "jwt", "", "", silent=True, glance=GLANCE, _send=ok)


def test_alerting_push_still_requires_title_and_body():
    ok = lambda *a: {}
    with pytest.raises(ValueError, match="title"):
        notify_http("https://v/", "jwt", "", "b", glance=GLANCE, _send=ok)
    with pytest.raises(ValueError, match="body"):
        notify_http("https://v/", "jwt", "t", "", glance=GLANCE, _send=ok)


def test_glance_must_be_a_dict():
    ok = lambda *a: {}
    with pytest.raises(ValueError, match="glance must be a dict"):
        notify_http("https://v/", "jwt", "t", "b", glance="nope", _send=ok)


def test_dispatch_broadcast_unbatches_sensor_batch():
    import asyncio
    from carterkit.client import CarterClient
    client = CarterClient.__new__(CarterClient)
    seen = []
    client._session = None
    client._notif_callbacks = {}
    client._notif_action_handler = None
    client._is_state_authority = False
    client._join_handler = None
    client._ack_commands = False
    client._broadcast_handler = lambda d: seen.append(d)
    batch = {"msg_type": "sensor_batch", "device": "phone", "count": 2, "readings": [
        {"msg_type": "sensor", "sensor": "motion", "value": 1.0},
        {"msg_type": "sensor", "sensor": "location", "value": 2.0},
        "not-a-reading",
    ]}
    asyncio.run(client._dispatch_broadcast(batch))
    assert [r["sensor"] for r in seen] == ["motion", "location"]


# --- `_cmd` dedupe (seen-set survives hub restarts) ---------------------------

class _Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def _unstamped(payload):
    """A payload without the `_sentAt` the hub stamps on every frame."""
    return {k: v for k, v in payload.items() if k != "_sentAt"}


def _acks(c):
    return [p for _, p in c._sock.sent if p.get("msg_type") == "command_ack"]


def _cmd(cmd_id, **kw):
    return {"msg_type": "light.power", "on": True, "_cmd": cmd_id, "_from": "Phone", **kw}


def test_dedupe_path_defaults_beside_credential(tmp_path):
    cred = tmp_path / "device.json"
    c = _client(key=None, credential_path=str(cred))
    assert c._cmd_dedupe.path == str(tmp_path / ".device.json.cmd-seen.json")
    assert _client(key=None)._cmd_dedupe.path is None          # token-only: memory-only


def test_duplicate_cmd_skips_handler_and_reacks(tmp_path):
    async def run():
        c = _client(key=None, cmd_dedupe_path=str(tmp_path / "seen.json"))
        got = []
        c.on_broadcast(lambda d: got.append(d) or True)
        c.enable_command_acks()
        await c._dispatch_broadcast(_cmd("c-1"))
        await c._dispatch_broadcast(_cmd("c-1"))
        assert len(got) == 1
        assert [_unstamped(a) for a in _acks(c)] == [{"msg_type": "command_ack", "cmd_id": "c-1",
                             "to": "Phone", "ok": True}] * 2

    asyncio.run(run())


def test_restart_replay_skips_and_reacks(tmp_path):
    path = str(tmp_path / "seen.json")

    async def first():
        c = _client(key=None, cmd_dedupe_path=path)
        c.on_broadcast(lambda d: True)
        c.enable_command_acks()
        await c._dispatch_broadcast(_cmd("c-1"))

    async def after_restart():
        c = _client(key=None, cmd_dedupe_path=path)             # new process, same file
        got = []
        c.on_broadcast(lambda d: got.append(d) or True)
        c.enable_command_acks()
        await c._dispatch_broadcast(_cmd("c-1"))                # replayed by the outbox
        await c._dispatch_broadcast(_cmd("c-2"))                # genuinely new
        return got, _acks(c)

    asyncio.run(first())
    got, acks = asyncio.run(after_restart())
    assert [d["_cmd"] for d in got] == ["c-2"]
    assert [(a["cmd_id"], a["ok"]) for a in acks] == [("c-1", True), ("c-2", True)]


def test_dedupe_file_is_0600(tmp_path):
    import os
    import stat
    path = tmp_path / "seen.json"

    async def run():
        c = _client(key=None, cmd_dedupe_path=str(path))
        c.on_broadcast(lambda d: True)
        c.enable_command_acks()
        await c._dispatch_broadcast(_cmd("c-1"))

    asyncio.run(run())
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    doc = json.loads(path.read_text())
    assert [row[0] for row in doc["seen"]] == ["c-1"] and doc["seen"][0][2] is True
    assert [p.name for p in tmp_path.iterdir()] == ["seen.json"]   # no temp left over


def test_dedupe_ttl_expires(tmp_path):
    clock = _Clock()
    path = str(tmp_path / "seen.json")

    async def run(c, cmd_id):
        await c._dispatch_broadcast(_cmd(cmd_id))

    got = []
    c = _client(key=None, cmd_dedupe_path=path, cmd_dedupe_clock=clock)
    c.on_broadcast(lambda d: got.append(d) or True)
    asyncio.run(run(c, "c-1"))
    clock.t += 899
    asyncio.run(run(c, "c-1"))
    assert len(got) == 1                                          # still within 900 s
    clock.t += 2
    asyncio.run(run(c, "c-1"))
    assert len(got) == 2                                          # expired, runs again
    # expired entries are dropped when a restarted client loads the file
    clock.t += 901
    c2 = _client(key=None, cmd_dedupe_path=path, cmd_dedupe_clock=clock)
    assert not c2._cmd_dedupe.seen("c-1")


def test_dedupe_lru_is_bounded(tmp_path):
    got = []
    c = _client(key=None, cmd_dedupe_path=str(tmp_path / "s.json"), cmd_dedupe_max=3)
    c.on_broadcast(lambda d: got.append(d["_cmd"]) or True)

    async def run():
        for cmd_id in ["a", "b", "c", "a", "d"]:                 # "a" re-touched, "b" evicted
            await c._dispatch_broadcast(_cmd(cmd_id))
        await c._dispatch_broadcast(_cmd("b"))
        await c._dispatch_broadcast(_cmd("a"))

    asyncio.run(run())
    assert got == ["a", "b", "c", "d", "b"]
    assert len(c._cmd_dedupe._seen) == 3
    assert ckclient.CMD_DEDUPE_MAX == 1024 and ckclient.CMD_DEDUPE_TTL == 900.0


def test_dedupe_raise_path_records_false_and_reacks_false(tmp_path):
    calls = []

    def boom(d):
        calls.append(d)
        raise RuntimeError("exploded")

    async def run():
        c = _client(key=None, cmd_dedupe_path=str(tmp_path / "s.json"))
        c.on_broadcast(boom)
        c.enable_command_acks()
        with pytest.raises(RuntimeError):
            await c._dispatch_broadcast(_cmd("c-2"))
        await c._dispatch_broadcast(_cmd("c-2"))                 # replay: no re-run, no raise
        return _acks(c)

    acks = asyncio.run(run())
    assert len(calls) == 1
    assert [(a["cmd_id"], a["ok"], a["to"]) for a in acks] == [("c-2", False, "Phone")] * 2


def test_dedupe_unhandled_is_not_recorded(tmp_path):
    results = [None, True]
    got = []

    async def run():
        c = _client(key=None, cmd_dedupe_path=str(tmp_path / "s.json"))
        c.on_broadcast(lambda d: got.append(d) or results.pop(0))
        c.enable_command_acks()
        await c._dispatch_broadcast(_cmd("c-9"))                 # not mine: silent, unrecorded
        assert _acks(c) == [] and not c._cmd_dedupe.seen("c-9")
        await c._dispatch_broadcast(_cmd("c-9"))                 # re-delivery still runs
        return _acks(c)

    acks = asyncio.run(run())
    assert len(got) == 2 and [a["ok"] for a in acks] == [True]


def test_dedupe_concurrent_inflight_duplicate_dropped(tmp_path):
    async def run():
        c = _client(key=None, cmd_dedupe_path=str(tmp_path / "s.json"))
        gate = asyncio.Event()
        calls = []

        async def slow(d):
            calls.append(d)
            await gate.wait()
            return True

        c.on_broadcast(slow)
        c.enable_command_acks()
        first = asyncio.create_task(c._dispatch_broadcast(_cmd("c-1")))
        await asyncio.sleep(0)
        await c._dispatch_broadcast(_cmd("c-1"))                 # while the first awaits
        assert len(calls) == 1 and _acks(c) == []                # dropped, no ack
        gate.set()
        await first
        assert [a["ok"] for a in _acks(c)] == [True]
        assert c._cmd_dedupe._inflight == set()

    asyncio.run(run())


def test_dedupe_active_with_acks_off(tmp_path):
    path = str(tmp_path / "s.json")
    got = []

    async def run(c):
        await c._dispatch_broadcast(_cmd("c-1"))
        await c._dispatch_broadcast(_cmd("c-1"))

    c = _client(key=None, cmd_dedupe_path=path)
    c.on_broadcast(lambda d: got.append(d))                      # returns None; acks off
    asyncio.run(run(c))
    assert len(got) == 1 and c._sock.sent == []
    assert json.loads(open(path).read())["seen"][0][2] is None
    c2 = _client(key=None, cmd_dedupe_path=path)                 # survives restart too
    c2.on_broadcast(lambda d: got.append(d))
    asyncio.run(run(c2))
    assert len(got) == 1


def test_dedupe_unwritable_dir_runs_memory_only(tmp_path, caplog):
    import os
    ro = tmp_path / "ro"
    ro.mkdir()
    os.chmod(ro, 0o500)
    got = []
    try:
        c = _client(key=None, cmd_dedupe_path=str(ro / "seen.json"))
        c.on_broadcast(lambda d: got.append(d) or True)
        c.enable_command_acks()

        async def run():
            await c._dispatch_broadcast(_cmd("c-1"))
            await c._dispatch_broadcast(_cmd("c-1"))

        with caplog.at_level("WARNING"):
            asyncio.run(run())
    finally:
        os.chmod(ro, 0o700)
    assert len(got) == 1                                         # memory dedupe still works
    assert [a["ok"] for a in _acks(c)] == [True, True]
    assert c._cmd_dedupe.path is None
    assert sum("memory-only" in r.getMessage() for r in caplog.records) == 1


def test_dedupe_corrupt_or_missing_file_does_not_crash(tmp_path):
    bad = tmp_path / "seen.json"
    bad.write_text("{not json")
    c = _client(key=None, cmd_dedupe_path=str(bad))
    assert c._cmd_dedupe._seen == {}
    c2 = _client(key=None, cmd_dedupe_path=str(tmp_path / "nope" / "seen.json"))
    c2.on_broadcast(lambda d: True)
    asyncio.run(c2._dispatch_broadcast(_cmd("c-1")))             # dir missing: memory-only
    assert c2._cmd_dedupe.seen("c-1")
