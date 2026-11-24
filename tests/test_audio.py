"""hub.audio(): the hub side of audio.md. Bytes go on the direct link or a LAN connection only."""
import asyncio
import base64
import wave

import pytest

import carterkit.audio as audio
import carterkit.direct as direct
from carterkit import Hub


def _wav(path, seconds=1.0, rate=8000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(int(seconds * rate) * 2))
    return path


@pytest.fixture
def music(tmp_path):
    d = tmp_path / "music"
    d.mkdir()
    _wav(d / "01 First.wav", 1.0)
    _wav(d / "02 Second.wav", 2.0)
    (d / "notes.txt").write_text("not audio")
    return d


def run(coro):
    return asyncio.run(coro)


async def ask(hub, mtype, payload=None, *, via=None, sender="phone"):
    """A request as the phone sends it: `via="direct"` runs it as the rpc bridge does."""
    ctx = {"_relayFrom": sender, "_from": sender}
    body = {"msg_type": mtype, **(payload or {})}
    if via == "direct":
        token = direct.VIA.set("direct")
        try:
            return await hub.client.dispatch_request(mtype, body, ctx, sealed=False)
        finally:
            direct.VIA.reset(token)
    return await hub.client.dispatch_request(mtype, body, ctx, sealed=False)


def as_relay(hub):
    """Make the hub's own connection a Connect+ device credential."""
    hub.connection.kind = "device"
    hub.connection.url = "wss://relay.example.com"
    return hub


# ─── which path a request came on ────────────────────────────────────────────
@pytest.mark.parametrize("url,local", [
    ("ws://10.0.0.5:8765", True), ("ws://192.168.1.20:8765", True), ("ws://172.16.4.1", True),
    ("ws://172.32.0.1", False), ("ws://127.0.0.1:8765", True), ("ws://localhost:8765", True),
    ("ws://hub.local:8765", True), ("ws://[fd12:3456::1]:8765", True), ("ws://[fe80::1]:8765", True),
    ("wss://relay.example.com", False), ("ws://8.8.8.8:8765", False), ("ws://[2001:db8::1]", False),
    ("", False), (None, False),
])
def test_is_local_url(url, local):
    assert audio.is_local_url(url) is local


def test_media_path_by_connection(music):
    hub = Hub()
    assert audio.media_path(hub) == "local"            # embedded LocalRelay
    hub.connection.kind, hub.connection.url = "selfhosted", "ws://192.168.1.9:8765"
    assert audio.media_path(hub) == "local"
    hub.connection.url = "wss://my-vps.example.com"
    assert audio.media_path(hub) == "relay"            # a relay out on the internet
    as_relay(hub)
    assert audio.media_path(hub) == "relay"
    token = direct.VIA.set("direct")
    try:
        assert audio.media_path(hub) == "direct"       # the data channel, whatever the relay is
    finally:
        direct.VIA.reset(token)


# ─── the library ─────────────────────────────────────────────────────────────
def test_scan_folder_lists_audio_in_name_order(music):
    lib = audio.Library.from_folder(music)
    assert [t.item["title"] for t in lib.tracks] == ["01 First", "02 Second"]
    first = lib.tracks[0].item
    r = first["renditions"][0]
    assert first["id"] == "t-0" and first["live"] is False and first["duration"] == 1.0
    assert r["codec"] == "pcm" and r["container"] == "wav" and r["lossless"] is True
    assert r["sampleRate"] == 8000 and r["channels"] == 1 and r["bitDepth"] == 16
    assert r["bytes"] == (music / "01 First.wav").stat().st_size


def test_hello_returns_audio_state(music):
    async def go():
        hub = Hub()
        hub.audio(music)
        st = await ask(hub, "audio_command", {"verb": "hello"})
        assert st["msg_type"] == "audio_state" and st["state"] == "paused"
        assert st["item"]["id"] == "t-0" and st["next"]["id"] == "t-1"
        assert st["queue"] == {"index": 0, "count": 2} and st["budget"] == 6
        for word in ("play", "pause", "next", "previous", "seek", "listen"):
            assert word in st["capabilities"]
    run(go())


# ─── bytes: direct raw, LAN base64, Connect+ refused ─────────────────────────
def test_read_over_direct_is_raw_bytes(music):
    async def go():
        hub = as_relay(Hub())                  # even a Connect+ hub serves the data channel
        hub.audio(music)
        r = await ask(hub, "audio_read", {"item": "t-0", "rendition": "main", "offset": 0,
                                          "length": 1000}, via="direct")
        raw = (music / "01 First.wav").read_bytes()
        assert isinstance(r["data"], bytes) and r["data"] == raw[:1000]
        assert r["total"] == len(raw) and r["eof"] is False and r["offset"] == 0
    run(go())


def test_read_over_lan_is_base64(music):
    async def go():
        hub = Hub()
        hub.audio(music)
        r = await ask(hub, "audio_read", {"item": "t-0", "rendition": "main", "offset": 44})
        raw = (music / "01 First.wav").read_bytes()
        assert isinstance(r["data"], str) and base64.b64decode(r["data"]) == raw[44:]
        assert r["eof"] is True
    run(go())


def test_read_over_connect_plus_is_refused(music, monkeypatch):
    async def go():
        hub = as_relay(Hub())
        hub.audio(music)
        opened = []
        monkeypatch.setattr(audio.Track, "read", lambda self, o, n: opened.append(o) or b"x")
        r = await ask(hub, "audio_read", {"item": "t-0", "rendition": "main", "offset": 0})
        assert r == {"msg_type": "audio_data", "item": "t-0", "rendition": "main", "offset": 0,
                     "error": "no_media_path", "path": "relay"}
        assert "data" not in r and opened == []          # nothing was read from disk
        live = await ask(hub, "audio_live", {"item": "t-0", "rendition": "main", "from": None})
        assert live["error"] == "no_media_path" and "chunks" not in live
    run(go())


def test_a_phone_cannot_claim_the_direct_path(music):
    async def go():
        hub = as_relay(Hub())
        hub.audio(music)
        r = await ask(hub, "audio_read", {"item": "t-0", "rendition": "main", "offset": 0,
                                          "_via": "direct", "via": "direct"})
        assert r["error"] == "no_media_path"
    run(go())


def test_read_errors(music):
    async def go():
        hub = Hub()
        hub.audio(music)
        assert (await ask(hub, "audio_read", {"item": "nope", "offset": 0}))["error"] == "not_found"
        assert (await ask(hub, "audio_read", {"item": "t-0", "offset": 10 ** 9}))["error"] == "range"
        assert (await ask(hub, "audio_read", {"item": "t-0", "offset": -1}))["error"] == "range"
        big = await ask(hub, "audio_read", {"item": "t-1", "offset": 0, "length": 10 ** 7},
                        via="direct")
        assert len(big["data"]) <= audio.MAX_CHUNK
    run(go())


# ─── through the real rpc bridge (fake sidecar) ──────────────────────────────
def test_connect_plus_hub_serves_raw_bytes_through_the_rpc_bridge(music, tmp_path, monkeypatch):
    import json
    import os
    import sys
    fake = os.path.join(os.path.dirname(__file__), "fake_sidecar.py")
    shim = tmp_path / "carter-direct"
    shim.write_text(f"#!/bin/sh\nexec {sys.executable} {fake}\n")
    shim.chmod(0o755)
    log = tmp_path / "log.jsonl"
    monkeypatch.setenv("CARTERKIT_DIRECT_BIN", str(shim))
    monkeypatch.setenv("FAKE_LOG", str(log))

    def replies():
        rows = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
        return [e for e in rows if e["h"]["op"] == "rpc_reply"]

    async def go():
        hub = as_relay(Hub())
        hub.audio(music)
        await hub._direct_start()
        try:
            await hub.client.dispatch_request(
                "direct_offer", {"session": "s1", "sdp": "offer", "want": {"data": True}},
                {"_relayFrom": "phone"}, sealed=False)
            await hub._dx()["sidecar"].send({"op": "inject", "frame": {
                "op": "rpc_request", "session": "s1", "header": {
                    "id": "r1", "type": "audio_read",
                    "payload": {"item": "t-0", "rendition": "main", "offset": 0, "length": 512}}}})
            for _ in range(250):
                if replies():
                    break
                await asyncio.sleep(0.02)
            e = replies()[0]
            assert e["n"] == 512 and e["h"]["header"]["body"] == "data"
            assert "error" not in e["h"]["header"]["payload"]
            assert e["h"]["header"]["payload"]["total"] == (music / "01 First.wav").stat().st_size
            # and the stamp is gone once the request is over: the relay path is refused again
            assert (await ask(hub, "audio_read", {"item": "t-0", "offset": 0}))["error"] == \
                "no_media_path"
        finally:
            await hub._direct_stop()
    run(go())


# ─── transport and queue ─────────────────────────────────────────────────────
def test_transport_commands_move_the_queue_and_broadcast(music, monkeypatch):
    async def go():
        hub = Hub()
        srv = hub.audio(music)
        sent = []

        async def fake_broadcast(mt, data):
            sent.append((mt, data))
        monkeypatch.setattr(hub, "broadcast", fake_broadcast)

        async def cmd(verb, **kw):
            assert await ask(hub, "audio_command", {"verb": verb, **kw}) is None
            return srv.audio_state()
        st = await cmd("play")
        assert st["state"] == "playing" and st["rev"] == 1
        assert [m for m, _ in sent] == ["audio_state", "queue"]
        assert sent[1][1]["items"][0]["now"] == "Playing"
        assert (await cmd("toggle"))["state"] == "paused"
        st = await cmd("next")
        assert st["item"]["id"] == "t-1" and st["next"] is None and st["position"] == 0.0
        rev = st["rev"]
        st = await cmd("next")                      # at the end, repeat off: nothing moves
        assert st["item"]["id"] == "t-1" and st["rev"] == rev
        st = await cmd("repeat")
        assert st["repeat"] == "all" and st["next"]["id"] == "t-0"
        assert (await cmd("advanced"))["item"]["id"] == "t-0"
        assert (await cmd("seek", position=12.5))["position"] == 12.5
        assert (await cmd("skip", value=-20))["position"] == 0.0
        assert (await cmd("previous"))["item"]["id"] == "t-0"
        assert (await cmd("like"))["liked"] is True
        assert (await cmd("dislike"))["liked"] is False
        assert (await cmd("stop"))["state"] == "stopped"
        rev = srv.rev
        await cmd("nonsense")
        assert srv.rev == rev
    run(go())


def test_repeat_one_and_the_end_of_the_queue(music):
    async def go():
        hub = Hub()
        srv = hub.audio(music)
        await ask(hub, "audio_command", {"verb": "repeat", "value": "one"})
        await ask(hub, "audio_command", {"verb": "advanced"})
        assert srv.audio_state()["item"]["id"] == "t-0"       # the same track again
        await ask(hub, "audio_command", {"verb": "repeat", "value": "off"})
        await ask(hub, "audio_command", {"verb": "advanced"})
        await ask(hub, "audio_command", {"verb": "advanced"})   # ran off the end
        st = srv.audio_state()
        assert st["state"] == "stopped" and st["item"]["id"] == "t-1"
    run(go())


def test_shuffle_keeps_the_current_track_and_every_track(music):
    async def go():
        hub = Hub()
        srv = hub.audio(music)
        await ask(hub, "audio_command", {"verb": "next"})
        await ask(hub, "audio_command", {"verb": "shuffle"})
        st = srv.audio_state()
        assert st["shuffle"] is True and st["item"]["id"] == "t-1" and st["queue"]["index"] == 0
        assert sorted(r["id"] for r in srv.queue()["items"]) == ["t-0", "t-1"]
        await ask(hub, "audio_command", {"verb": "shuffle"})
        st = srv.audio_state()
        assert st["shuffle"] is False and st["item"]["id"] == "t-1" and st["queue"]["index"] == 1
    run(go())


def test_empty_folder_is_a_stopped_player(tmp_path):
    async def go():
        hub = Hub()
        hub.audio(tmp_path)
        st = await ask(hub, "audio_command", {"verb": "hello"})
        assert st["state"] == "stopped" and st["item"] is None and st["next"] is None
        assert st["queue"] == {"index": 0, "count": 0}
        assert await ask(hub, "audio_command", {"verb": "next"}) is None
    run(go())


# ─── artwork: full size on a media path, a thumbnail on the relay ────────────
def _cover(path, px=700):
    PIL = pytest.importorskip("PIL.Image")
    import os
    img = PIL.frombytes("RGB", (px, px), os.urandom(px * px * 3))   # noise: a big JPEG
    img.save(path, "JPEG", quality=95)
    return path.read_bytes()


def test_artwork_refs_and_thumbnail(music):
    raw = _cover(music / "cover.jpg")
    assert len(raw) > audio.THUMB_MAX

    async def go():
        hub = Hub()
        srv = hub.audio(music)
        art = srv.audio_state()["item"]["artwork"]
        assert art["ref"] == "art-cover" and art["bytes"] == len(raw) and art["type"] == "image/jpeg"
        assert art["thumb"]["ref"] == "art-cover-thumb" and art["thumb"]["bytes"] <= audio.THUMB_MAX
        r = await ask(hub, "audio_read", {"art": "art-cover", "offset": 0})
        assert base64.b64decode(r["data"]) == raw[:audio.MAX_CHUNK] and r["total"] == len(raw)
        as_relay(hub)
        full = await ask(hub, "audio_read", {"art": "art-cover", "offset": 0})
        assert full["error"] == "no_media_path" and "data" not in full
        thumb = await ask(hub, "audio_read", {"art": "art-cover-thumb", "offset": 0})
        assert thumb["eof"] is True and len(base64.b64decode(thumb["data"])) == art["thumb"]["bytes"]
        assert (await ask(hub, "audio_read", {"art": "art-nope-thumb"}))["error"] == "no_media_path"
    run(go())


def test_without_pillow_only_small_art_gets_a_thumbnail(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "PIL", None)
    assert audio.make_thumb(b"x" * (audio.THUMB_MAX + 1), "image/jpeg") is None
    assert audio.make_thumb(b"x" * 100, "image/png") == (b"x" * 100, "image/png")


# ─── live streams ────────────────────────────────────────────────────────────
def test_live_feed_serves_recent_chunks(music):
    async def go():
        hub = Hub()
        srv = hub.audio(music)
        feed = srv.add_live("radio", title="Shed radio", codec="aac", container="adts",
                            bitrate=128000, chunk_ms=250)
        st = srv.audio_state()
        assert st["queue"]["count"] == 3
        item = srv.library.track("radio").item
        assert item["live"] is True and item["duration"] == 0
        assert "bytes" not in item["renditions"][0]
        empty = await ask(hub, "audio_live", {"item": "radio", "rendition": "main", "from": None})
        assert empty == {"msg_type": "audio_live_data", "item": "radio", "chunks": [], "head": -1,
                         "chunkMs": 250}
        for n in range(100):
            feed.push(bytes([n]) * 10)
        edge = await ask(hub, "audio_live", {"item": "radio", "from": None, "max": 8})
        assert edge["head"] == 99 and [c["seq"] for c in edge["chunks"]] == [99]
        r = await ask(hub, "audio_live", {"item": "radio", "from": 90, "max": 4}, via="direct")
        assert [c["seq"] for c in r["chunks"]] == [90, 91, 92, 93]
        assert base64.b64decode(r["chunks"][0]["data"]) == bytes([90]) * 10
        old = await ask(hub, "audio_live", {"item": "radio", "from": 0, "max": 2})
        assert old["chunks"][0]["seq"] == 100 - feed.keep          # the oldest one still kept
        assert feed.keep * 250 >= 10000                             # at least 10 s of chunks
        assert (await ask(hub, "audio_live", {"item": "t-0"}))["error"] == "not_found"
    run(go())


def test_live_reply_stays_under_the_chunk_cap(music):
    async def go():
        hub = Hub()
        feed = hub.audio(music).add_live("radio", title="R", codec="aac", container="adts")
        for _ in range(20):
            feed.push(b"z" * 30000)
        r = await ask(hub, "audio_live", {"item": "radio", "from": 0, "max": 20})
        assert 1 <= len(r["chunks"]) < 20
        assert sum(len(c["data"]) for c in r["chunks"]) <= audio.MAX_CHUNK
    run(go())


def test_advanced_from_two_phones_moves_the_queue_once(tmp_path):
    """`advanced` carries the id of the item the phone left: a second phone reporting the same
    change (or a late one) must not skip a track."""
    for n in range(3):
        _wav(tmp_path / f"{n}.wav", 0.2)

    async def go():
        hub = Hub()
        srv = hub.audio(tmp_path, output=None)
        await ask(hub, "audio_command", {"verb": "advanced", "item": "t-0"}, sender="phoneA")
        rev = srv.rev
        await ask(hub, "audio_command", {"verb": "advanced", "item": "t-0"}, sender="phoneB")
        assert srv.audio_state()["item"]["id"] == "t-1" and srv.rev == rev     # once, no new rev
        await ask(hub, "audio_command", {"verb": "advanced"})                   # no id: as before
        assert srv.audio_state()["item"]["id"] == "t-2"
        st = srv.audio_state()
        assert st["next"] is None                    # never {}: the 2.0.1 app cannot decode that
    run(go())
