"""Direct link end to end: a real Hub on an embedded LocalRelay, the real carter-direct
sidecar, and a Pion test peer. Skips without Go (and, for video, without ffmpeg)."""
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import pytest

from carterkit import Hub
from carterkit.client import CarterClient

ROOT = Path(__file__).resolve().parent.parent
GO_CACHE = Path.home() / ".cache" / "carterkit-go" / "go" / "bin"
GO = shutil.which("go") or (str(GO_CACHE / "go") if (GO_CACHE / "go").exists() else None)
SIDECAR = os.environ.get("CARTERKIT_DIRECT_BIN")

def _relay_stamps_sender():
    """The relay only stamps `_relayFrom` from meshsocket 0.4.3; the hub denies offers without it."""
    try:
        v = metadata.version("meshsocket")
        return tuple(int(x) for x in v.split(".")[:3]) >= (0, 4, 3)
    except Exception:
        return False


pytestmark = [
    pytest.mark.skipif(GO is None, reason="needs Go to build the test peer"),
    pytest.mark.skipif(not SIDECAR or not Path(SIDECAR).exists(),
                       reason="CARTERKIT_DIRECT_BIN must point at a built carter-direct"),
]


@pytest.fixture(scope="module")
def testpeer(tmp_path_factory):
    out = tmp_path_factory.mktemp("peer") / "testpeer"
    subprocess.run([GO, "build", "-o", str(out), "./cmd/testpeer"], cwd=ROOT / "direct", check=True)
    return str(out)


def _port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def _until(pred, t=15.0):
    end = asyncio.get_running_loop().time() + t
    while not pred():
        assert asyncio.get_running_loop().time() < end, "timeout"
        await asyncio.sleep(0.05)


def _stamp_like_relay(hub):
    """Older relays (meshsocket < 0.4.3) never stamp `_relayFrom`. Stand in for the relay on
    the hub's receive side so the loopback runs; the denied path is covered in test_direct."""
    if _relay_stamps_sender():
        return
    orig = hub.client._open

    def _open(payload):
        data = orig(payload)
        if isinstance(data, dict) and str(data.get("msg_type", "")).startswith("direct_"):
            data["_relayFrom"] = "phone"
        return data
    hub.client._open = _open


async def _phone(hub):
    p = json.loads(hub.qr_json())
    phone = CarterClient(p["url"], p.get("token") or "", p["channel"],
                         role=p.get("role", "viewer"), name="phone",
                         can_route=True, can_monitor=True,
                         **({"e2ee_key": p["e2eeKey"], "room": True} if p.get("e2eeKey") else {}))
    await phone.connect()
    await asyncio.sleep(0.5)
    return phone


async def _run_peer(testpeer, phone, tmp_path, want, *args):
    sdp_file, ans_file = tmp_path / "offer.sdp", tmp_path / "answer.sdp"
    proc = await asyncio.create_subprocess_exec(
        testpeer, "-sdp-out", str(sdp_file), "-answer-in", str(ans_file), *args,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        await _until(lambda: sdp_file.exists() and sdp_file.stat().st_size > 0)
        nodes = await phone._sock.request("get_nodes", None, timeout=5.0)
        hub_id = next(c["id"] for c in nodes["clients"] if c.get("name") == "hub")
        reply = await phone._sock.request("route_msg", {
            "target_id": hub_id, "type": "direct_offer",
            "payload": {"msg_type": "direct_offer", "v": 1, "session": "e2e-1",
                        "sdp": sdp_file.read_text(), "want": want, "restart": False}},
            timeout=10)
        assert reply and reply.get("sdp"), reply
        ans_file.write_text(reply["sdp"])
        out, err = await asyncio.wait_for(proc.communicate(), 30)
        assert proc.returncode == 0, err.decode()
        return out.decode()
    finally:
        if proc.returncode is None:
            proc.kill()


def test_e2e_rpc_audio_read(testpeer, tmp_path):
    async def go():
        hub = Hub(None, None, name="hub", port=_port())
        hub.client.on("audio_read", lambda p: {"data": b"\x01" * 131072})
        _stamp_like_relay(hub)
        await hub.start()
        phone = None
        try:
            phone = await _phone(hub)
            out = await _run_peer(testpeer, phone, tmp_path, {"video": [], "data": True},
                                  "-type", "audio_read")
            assert "body=131072" in out, out
            assert '"reply_to":"t1"' in out.replace(" ", "")
        finally:
            if phone:
                await phone.close()
            await hub.close()
    asyncio.run(go())


def test_e2e_hub_audio_bytes_ride_the_data_channel_and_never_the_relay(testpeer, tmp_path):
    """hub.audio() on a hub whose connection is Connect+: the real sidecar and a real peer get
    the file's bytes raw over the data channel; the same read through the relay is refused."""
    import wave
    music = tmp_path / "music"
    music.mkdir()
    with wave.open(str(music / "a.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes(range(256)) * 64)
    size = (music / "a.wav").stat().st_size

    async def go():
        hub = Hub(None, None, name="hub", port=_port())
        hub.audio(music, output=None)
        _stamp_like_relay(hub)
        await hub.start()
        phone = None
        try:
            phone = await _phone(hub)
            hub.connection.kind = "device"      # from here on the hub believes it is on Connect+
            nodes = await phone._sock.request("get_nodes", None, timeout=5.0)
            hub_id = next(c["id"] for c in nodes["clients"] if c.get("name") == "hub")
            relayed = await phone._sock.request("route_msg", {
                "target_id": hub_id, "type": "audio_read",
                "payload": {"msg_type": "audio_read", "item": "t-0", "offset": 0}}, timeout=10)
            if isinstance(relayed, dict) and "error" not in relayed:
                relayed = phone._open(relayed)          # a sealed reply
            assert relayed["error"] == "no_media_path" and "data" not in relayed, relayed
            out = await _run_peer(testpeer, phone, tmp_path, {"video": [], "data": True},
                                  "-type", "audio_read",
                                  "-payload", json.dumps({"item": "t-0", "offset": 0, "length": 4096}))
            assert "body=4096" in out, out
            # the real sidecar has told the hub what it sees of this network (no router asked:
            # conftest turns port mapping off for test runs)
            await _until(lambda: hub.direct_net.get("udp_port") is not None and "nat" in hub.direct_net)
            assert hub.direct_net["mapped"] is None and hub.direct_net["tried"] == {}
            head = json.loads(out.splitlines()[0])
            assert head["payload"]["total"] == size and "error" not in head["payload"]
        finally:
            if phone:
                await phone.close()
            hub.connection.kind = "local"
            await hub.close()
    asyncio.run(go())


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg for the camera case")
def test_e2e_camera_frames(testpeer, tmp_path):
    clip = tmp_path / "testsrc.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=15",
                    "-t", "20", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", str(clip)],
                   check=True)

    async def go():
        hub = Hub(None, None, name="hub", port=_port())
        hub.camera("t", f"file://{clip}")
        _stamp_like_relay(hub)
        await hub.start()
        phone = None
        try:
            phone = await _phone(hub)
            out = await _run_peer(testpeer, phone, tmp_path, {"video": ["t"], "data": True},
                                  "-video", "10")
            assert "rtp=10" in out and "H264" in out.upper(), out
        finally:
            if phone:
                await phone.close()
            await hub.close()
    asyncio.run(go())
