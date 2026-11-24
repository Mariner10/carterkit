"""hub.audio() over real sockets: a real hub on its embedded relay, and a second client as the phone.
No sidecar and no Go: this is the LAN path (base64 over MeshSocket) and the relay refusal."""
import asyncio
import base64
import os
import wave

from carterkit import Hub
from test_direct_e2e import _phone, _port


def _music(tmp_path):
    d = tmp_path / "music"
    d.mkdir()
    for name, seconds in (("01 One.wav", 3.0), ("02 Two.wav", 1.0)):
        with wave.open(str(d / name), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(44100)
            w.writeframes(os.urandom(int(seconds * 44100) * 4))
    return d


async def _ask(phone, hub_id, mtype, payload, timeout=10):
    reply = await phone._sock.request("route_msg", {
        "target_id": hub_id, "type": mtype, "payload": {"msg_type": mtype, **payload}}, timeout=timeout)
    if isinstance(reply, dict) and "msg_type" not in reply and "error" not in reply:
        reply = phone._open(reply)                    # a sealed reply
    return reply


def test_a_phone_on_the_lan_plays_a_whole_file_and_a_relay_gets_nothing(tmp_path):
    music = _music(tmp_path)
    raw = (music / "01 One.wav").read_bytes()
    assert len(raw) > 3 * 131072                      # several chunks

    async def go():
        hub = Hub(None, None, name="hub", port=_port())
        hub.audio(music, output=None)
        await hub.start()
        phone = None
        try:
            phone = await _phone(hub)
            states = []
            phone.on_broadcast(lambda d: states.append(d) if d.get("msg_type") == "audio_state" else None)
            nodes = await phone._sock.request("get_nodes", None, timeout=5.0)
            hub_id = next(c["id"] for c in nodes["clients"] if c.get("name") == "hub")

            st = await _ask(phone, hub_id, "audio_command", {"verb": "hello", "mode": "listen", "path": "local"})
            assert st["msg_type"] == "audio_state" and st["item"]["title"] == "01 One"
            assert st["item"]["renditions"][0]["bytes"] == len(raw) and st["queue"]["count"] == 2

            got, offset, reads = b"", 0, 0
            while True:                               # what the app's fetcher does, chunk by chunk
                r = await _ask(phone, hub_id, "audio_read", {"item": "t-0", "rendition": "main",
                                                             "offset": offset, "length": 131072})
                assert "error" not in r and isinstance(r["data"], str), r
                chunk = base64.b64decode(r["data"])
                assert len(chunk) <= 131072 and r["total"] == len(raw)
                got += chunk
                offset += len(chunk)
                reads += 1
                if r["eof"]:
                    break
            assert got == raw and reads == -(-len(raw) // 131072)

            await phone._sock.request("route_msg", {"target_id": hub_id, "type": "audio_command",
                                                    "payload": {"msg_type": "audio_command", "verb": "next",
                                                                "item": "t-0", "position": 1.5}}, timeout=5)
            for _ in range(100):
                if states:
                    break
                await asyncio.sleep(0.05)
            assert states and states[-1]["item"]["id"] == "t-1" and states[-1]["rev"] >= 1

            hub.connection.kind = "device"            # the same hub, now believing it is on Connect+
            refused = await _ask(phone, hub_id, "audio_read", {"item": "t-0", "rendition": "main", "offset": 0})
            assert refused["error"] == "no_media_path" and refused["path"] == "relay" and "data" not in refused
            small = await _ask(phone, hub_id, "audio_command", {"verb": "hello", "path": "relay"})
            assert small["item"]["id"] == "t-1"       # state and commands still cross the relay
        finally:
            if phone:
                await phone.close()
            hub.connection.kind = "local"
            await hub.close()
    asyncio.run(go())
