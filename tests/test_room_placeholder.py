import asyncio
import base64
import json

import pytest

from carterkit import validate_layout
from carterkit.e2ee import E2EESession
from carterkit.hub import Hub, HubError

KEY = "A" * 43 + "="


def _layout():
    from carterkit.layout import Layout
    with Layout("Room") as ui:
        with ui.tab("Main"):
            ui.label("x", text="hi")
    d = json.loads(json.dumps(ui.layout))
    d["connection"] = {"url": "wss://x.example/ws", "mode": "room",
                           "e2eeKey": "{{secret:room}}", "token": "{{secret:token}}",
                           "identity": {"name": "Room", "channel": "c", "role": "controller"}}
    return d


class _Sock:
    """The phone's end of the socket. With the room key it opens what the hub routed and seals its reply, as
    the app does: the hub seals routed requests when the pairing carries a key (aif-bvj4q). The layout is a
    room, so the phone is one more member of it."""

    def __init__(self, key=None):
        self.sent = []
        self.phone = E2EESession.group(base64.b64decode(key), channel="c", sender="phone") if key else None

    async def request(self, t, payload=None, timeout=5.0):
        if t == "get_nodes":
            self.sent.append((t, payload))
            return {"clients": [{"id": "S", "name": "phone"}]}
        if self.phone and isinstance(payload, dict) and E2EESession.is_envelope(payload.get("payload")):
            self.sent.append((t, dict(payload, payload=self.phone.open(payload["payload"]))))
            return self.phone.seal({"ok": True})
        self.sent.append((t, payload))
        return {"ok": True}


def _hub(conn, layout):
    h = Hub(layout, conn)
    h.client._sock = _Sock(conn.get("k"))
    return h


def test_push_fills_from_credential_and_leaves_source(tmp_path):
    src = tmp_path / "room.json"
    src.write_text(json.dumps(_layout()))
    before = src.read_text()
    h = _hub({"url": "wss://x.example/ws", "channel": "c", "token": "TOK", "k": KEY},
             json.loads(before))
    asyncio.run(h.push_layout())
    payload = next(p["payload"] for t, p in h.client._sock.sent
                   if isinstance(p, dict) and p.get("type") == "apply-layout")
    assert payload["connection"]["e2eeKey"] == KEY
    assert payload["connection"]["token"] == "TOK"
    assert "{{secret" not in json.dumps(payload)
    assert src.read_text() == before


def test_no_credential_raises_before_sending():
    h = _hub({"url": "ws://127.0.0.1:1", "channel": "c", "token": "TOK"}, _layout())
    with pytest.raises(HubError, match="e2eeKey"):
        asyncio.run(h.push_layout())
    assert not any(isinstance(p, dict) and p.get("type") == "apply-layout"
                   for _, p in h.client._sock.sent)


def test_validate_placeholder_clean_literal_warns():
    ok = [f for f in validate_layout(_layout()) if f["kind"] == "embedded_secret"]
    assert ok == []
    lit = _layout()
    lit["connection"]["e2eeKey"] = KEY
    w = [f for f in validate_layout(lit) if f["kind"] == "embedded_secret"]
    assert len(w) == 1 and "{{secret:room}}" in w[0]["detail"]
