"""The phone as a remote: the hub plays on its own output; only small JSON crosses the relay."""
import asyncio
import json
import os
import sys

import pytest

import carterkit.audio_player as ap
from carterkit import Hub
from test_audio import as_relay, ask, music, run  # noqa: F401  (music is a fixture)


class FakePlayer:
    name = "fake"

    def __init__(self):
        self.calls, self.on_end = [], None

    async def play(self, source, position, volume):
        self.calls.append(("play", os.path.basename(str(source)), position, volume))

    async def pause(self):
        self.calls.append(("pause",))

    async def resume(self):
        self.calls.append(("resume",))

    async def seek(self, position):
        self.calls.append(("seek", position))

    async def set_volume(self, volume):
        self.calls.append(("volume", volume))

    async def stop(self):
        self.calls.append(("stop",))


async def cmd(hub, verb, **kw):
    assert await ask(hub, "audio_command", {"verb": verb, **kw}) is None
    return hub._audio_server.audio_state()


def test_without_a_player_the_state_says_so(music, monkeypatch):
    monkeypatch.setenv("CARTERKIT_AUDIO_PLAYER", "none")

    async def go():
        hub = Hub()
        srv = hub.audio(music)
        st = srv.audio_state()
        assert st["output"] == {"where": "phone", "available": False, "player": None, "volume": None}
        assert "remote" not in st["capabilities"] and "volume" not in st["capabilities"]
        st = await cmd(hub, "mode", value="remote")
        assert st["output"]["where"] == "phone"            # asked for, not possible: still truthful
    run(go())


def test_the_hub_stays_silent_until_asked(music):
    async def go():
        hub = Hub()
        fake = FakePlayer()
        srv = hub.audio(music, output=fake)
        st = await ask(hub, "audio_command", {"verb": "hello"})
        assert st["output"] == {"where": "phone", "available": True, "player": "fake", "volume": 1.0}
        assert "remote" in st["capabilities"] and "volume" in st["capabilities"]
        await cmd(hub, "play")
        await cmd(hub, "next")
        assert fake.calls == [] and srv.output == "phone"   # the phone is playing, not the hub
    run(go())


def test_remote_over_connect_plus_drives_the_hub_player(music):
    async def go():
        hub = as_relay(Hub())                               # no media path at all: remote still works
        fake = FakePlayer()
        srv = hub.audio(music, output=fake)
        clock = [100.0]
        srv.clock = lambda: clock[0]
        st = await cmd(hub, "mode", value="remote")
        assert st["output"]["where"] == "hub" and fake.calls == []      # paused: nothing sounds yet
        st = await cmd(hub, "play")
        assert fake.calls == [("play", "01 First.wav", 0.0, 1.0)]
        assert st["state"] == "playing" and st["position"] == 0.0 and isinstance(st["at"], int)
        clock[0] += 0.4
        assert srv.audio_state()["position"] == pytest.approx(0.4)
        await cmd(hub, "pause")
        clock[0] += 5
        assert srv.audio_state()["position"] == pytest.approx(0.4)      # paused: time stands still
        await cmd(hub, "play")
        await cmd(hub, "seek", position=0.9)
        await cmd(hub, "volume", value=0.25)
        st = await cmd(hub, "next")
        assert fake.calls[1:] == [("pause",), ("resume",), ("seek", 0.9), ("volume", 0.25),
                                  ("play", "02 Second.wav", 0.0, 0.25)]
        assert st["output"]["volume"] == 0.25 and st["item"]["id"] == "t-1"
        assert (await cmd(hub, "volume", value=7))["output"]["volume"] == 1.0   # clamped
        # audio bytes stay refused on this path the whole time
        assert (await ask(hub, "audio_read", {"item": "t-0", "offset": 0}))["error"] == "no_media_path"
    run(go())


def test_hub_playback_moves_on_by_itself_and_stops_at_the_end(music):
    async def go():
        hub = Hub()
        fake = FakePlayer()
        srv = hub.audio(music, output=fake)
        await cmd(hub, "mode", value="remote")
        await cmd(hub, "play")
        await fake.on_end()
        assert srv.audio_state()["item"]["id"] == "t-1"
        assert fake.calls[-1] == ("play", "02 Second.wav", 0.0, 1.0)
        await fake.on_end()
        st = srv.audio_state()
        assert st["state"] == "stopped" and fake.calls[-1] == ("stop",)
    run(go())


def test_back_to_the_phone_stops_the_hub(music):
    async def go():
        hub = Hub()
        fake = FakePlayer()
        srv = hub.audio(music, output=fake)
        await cmd(hub, "mode", value="remote")
        await cmd(hub, "play")
        st = await cmd(hub, "mode", value="listen")
        assert fake.calls[-1] == ("stop",) and st["output"]["where"] == "phone"
        assert st["state"] == "paused"                      # the phone decides when it plays
        n = len(fake.calls)
        await cmd(hub, "play")
        assert len(fake.calls) == n
        del srv
    run(go())


def test_hello_from_a_remote_layout_selects_the_hub_output(music):
    async def go():
        hub = Hub()
        fake = FakePlayer()
        hub.audio(music, output=fake)
        st = await ask(hub, "audio_command", {"verb": "hello", "mode": "remote"})
        assert st["output"]["where"] == "hub" and fake.calls == []
    run(go())


def test_closing_the_hub_stops_its_player(music):
    async def go():
        hub = Hub()
        fake = FakePlayer()
        hub.audio(music, output=fake)
        await cmd(hub, "mode", value="remote")
        await cmd(hub, "play")
        await hub._audio_stop()
        assert fake.calls[-1] == ("stop",)
        await Hub()._audio_stop()                           # a hub with no audio: nothing to do
    run(go())


# ─── the two players, against stand-in programs ──────────────────────────────
FAKE_FFPLAY = '''#!{py}
import json, os, sys, time
with open(os.environ["FAKE_PLAYER_LOG"], "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
time.sleep(float(os.environ.get("FAKE_PLAY_S", "30")))
'''

FAKE_MPV = '''#!{py}
import json, os, socket, sys
path = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--input-ipc-server=")][0]
srv = socket.socket(socket.AF_UNIX)
srv.bind(path)
srv.listen(1)
conn, _ = srv.accept()
buf = b""
while True:
    data = conn.recv(4096)
    if not data:
        break
    buf += data
    while b"\\n" in buf:
        line, buf = buf.split(b"\\n", 1)
        with open(os.environ["FAKE_PLAYER_LOG"], "a") as f:
            f.write(line.decode() + "\\n")
        cmd = json.loads(line)["command"]
        if cmd[0] == "loadfile" and "short" in cmd[1]:
            conn.sendall(b'{{"event":"end-file","reason":"eof"}}\\n')
'''


def _program(tmp_path, monkeypatch, name, text):
    prog = tmp_path / name
    prog.write_text(text.format(py=sys.executable))
    prog.chmod(0o755)
    log = tmp_path / "player.log"
    monkeypatch.setenv("FAKE_PLAYER_LOG", str(log))
    return prog, lambda: [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []


async def _wait(pred, t=5.0):
    end = asyncio.get_running_loop().time() + t
    while not pred():
        assert asyncio.get_running_loop().time() < end, "timeout"
        await asyncio.sleep(0.02)


def test_find_player_choice(tmp_path, monkeypatch):
    monkeypatch.setenv("CARTERKIT_AUDIO_PLAYER", "none")
    assert ap.find_player() is None
    prog, _ = _program(tmp_path, monkeypatch, "my-mpv", FAKE_MPV)
    monkeypatch.setenv("CARTERKIT_AUDIO_PLAYER", str(prog))
    assert isinstance(ap.find_player(), ap.MpvPlayer)
    prog, _ = _program(tmp_path, monkeypatch, "ffplay", FAKE_FFPLAY)
    monkeypatch.setenv("CARTERKIT_AUDIO_PLAYER", str(prog))
    assert isinstance(ap.find_player(), ap.FfplayPlayer)
    monkeypatch.setenv("CARTERKIT_AUDIO_PLAYER", str(tmp_path / "missing"))
    assert ap.find_player() is None
    monkeypatch.delenv("CARTERKIT_AUDIO_PLAYER")
    monkeypatch.setattr(ap.shutil, "which", lambda name: None)
    assert ap.find_player() is None                                  # nothing installed
    monkeypatch.setattr(ap.shutil, "which", lambda name: "/usr/bin/ffplay" if name == "ffplay" else None)
    assert ap.find_player().name == "ffplay"
    monkeypatch.setattr(ap.shutil, "which", lambda name: f"/usr/bin/{name}")
    assert ap.find_player().name == "mpv"                            # mpv wins when both exist


def test_ffplay_player_runs_restarts_and_reports_the_end(tmp_path, monkeypatch):
    prog, log = _program(tmp_path, monkeypatch, "ffplay", FAKE_FFPLAY)

    async def go():
        p = ap.FfplayPlayer(str(prog))
        ended = []

        async def on_end():
            ended.append(True)
        p.on_end = on_end
        await p.play("/music/a.flac", 12.5, 0.5)
        await _wait(lambda: len(log()) == 1)
        assert log()[0] == ["-nodisp", "-autoexit", "-loglevel", "quiet", "-ss", "12.500",
                            "-volume", "50", "/music/a.flac"]
        await p.pause()
        await p.resume()
        await p.seek(40)
        await _wait(lambda: len(log()) == 2)
        assert log()[1][4:6] == ["-ss", "40.000"]
        await p.set_volume(0.2)
        await _wait(lambda: len(log()) == 3)
        assert log()[2][6:8] == ["-volume", "20"] and float(log()[2][5]) >= 40.0
        await p.stop()
        await asyncio.sleep(0.1)
        assert ended == [] and p.proc is None          # stopped and replaced runs are not "ended"
        monkeypatch.setenv("FAKE_PLAY_S", "0.05")
        await p.play("/music/b.flac", 0, 1.0)
        await _wait(lambda: ended == [True])
    asyncio.run(go())


def test_mpv_player_speaks_the_ipc_socket(tmp_path, monkeypatch):
    prog, log = _program(tmp_path, monkeypatch, "mpv", FAKE_MPV)

    async def go():
        p = ap.MpvPlayer(str(prog))
        ended = []

        async def on_end():
            ended.append(True)
        p.on_end = on_end
        await p.play("/music/a.flac", 3.0, 0.5)
        await p.pause()
        await p.resume()
        await p.seek(9.25)
        await p.set_volume(1.0)
        await _wait(lambda: len(log()) == 8)
        assert [c["command"] for c in log()] == [
            ["set_property", "volume", 50.0], ["set_property", "pause", False],
            ["set_property", "start", "3.000"], ["loadfile", "/music/a.flac", "replace"],
            ["set_property", "pause", True], ["set_property", "pause", False],
            ["seek", 9.25, "absolute"], ["set_property", "volume", 100.0]]
        assert ended == []
        await p.play("/music/short.flac", 0, 1.0)
        await _wait(lambda: ended == [True])
        await p.stop()
        assert not os.path.exists(p._sock) and p.proc is None
    asyncio.run(go())
