"""Hub-side playback for `hub.audio()`: the hub plays on its own output, the phone is the remote.

carterkit runs a system player as a separate process and never bundles or links one (the same
rule as the camera's ffmpeg):

- `mpv` when it is on PATH: its JSON IPC socket pauses, seeks and sets volume in place.
- else `ffplay` (part of ffmpeg): pause is SIGSTOP/SIGCONT; a seek or a volume change restarts
  it at the new position.
- else nothing: `find_player()` returns None and the hub says hub playback is not available.

`CARTERKIT_AUDIO_PLAYER` overrides the choice: a path to an mpv or ffplay program, or `none`.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import signal
import tempfile
import time


def find_player():
    """The player for this machine, or None. mpv first, then ffplay."""
    env = os.environ.get("CARTERKIT_AUDIO_PLAYER")
    if env is not None:
        if env.strip().lower() in ("", "none", "off"):
            return None
        path = env if os.path.isfile(env) else shutil.which(env)
        if not path:
            return None
        return MpvPlayer(path) if "mpv" in os.path.basename(path).lower() else FfplayPlayer(path)
    if os.name == "posix" and shutil.which("mpv"):
        return MpvPlayer(shutil.which("mpv"))
    if shutil.which("ffplay"):
        return FfplayPlayer(shutil.which("ffplay"))
    return None


class _Process:
    """One player process and the task that notices when it ends by itself."""
    name = "player"

    def __init__(self, path: str):
        self.path = path
        self.on_end = None                  # async callable: the track played to its end
        self.proc = None
        self._watch = None

    async def _spawn(self, *args: str) -> None:
        await self._kill()
        self.proc = await asyncio.create_subprocess_exec(
            self.path, *args, stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        self._watch = asyncio.ensure_future(self._wait(self.proc))

    async def _wait(self, proc) -> None:
        code = await proc.wait()
        if self.proc is proc:               # it ended by itself, nobody replaced or stopped it
            self.proc = None
            await self._ended(code)

    async def _ended(self, code: int) -> None:
        if code == 0 and self.on_end is not None:
            await self.on_end()

    async def _kill(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None and proc.returncode is None:
            try:
                if os.name == "posix":
                    proc.send_signal(signal.SIGCONT)     # a stopped process ignores SIGTERM
                proc.terminate()
                await asyncio.wait_for(proc.wait(), 2.0)
            except (ProcessLookupError, asyncio.TimeoutError):
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass

    async def stop(self) -> None:
        await self._kill()


class FfplayPlayer(_Process):
    """ffplay: one process per play; it exits 0 at the end of the file (`-autoexit`)."""
    name = "ffplay"

    def __init__(self, path: str):
        super().__init__(path)
        self._source, self._volume = None, 1.0
        self._base, self._since, self._paused = 0.0, 0.0, False

    def _position(self) -> float:
        return self._base if self._paused else self._base + (time.monotonic() - self._since)

    async def play(self, source, position: float, volume: float) -> None:
        self._source, self._volume = str(source), volume
        self._base, self._since, self._paused = float(position), time.monotonic(), False
        await self._spawn("-nodisp", "-autoexit", "-loglevel", "quiet", "-ss", f"{position:.3f}",
                          "-volume", str(int(round(volume * 100))), self._source)

    async def pause(self) -> None:
        if self.proc is not None and not self._paused and os.name == "posix":
            self._base, self._paused = self._position(), True
            self.proc.send_signal(signal.SIGSTOP)

    async def resume(self) -> None:
        if self.proc is not None and self._paused:
            self._since, self._paused = time.monotonic(), False
            self.proc.send_signal(signal.SIGCONT)

    async def seek(self, position: float) -> None:
        if self._source is not None:
            paused = self._paused
            await self.play(self._source, position, self._volume)
            if paused:
                await self.pause()

    async def set_volume(self, volume: float) -> None:
        self._volume = volume
        if self.proc is not None and self._source is not None:
            await self.seek(self._position())


class MpvPlayer(_Process):
    """mpv, kept idle between tracks and driven over its JSON IPC socket."""
    name = "mpv"

    def __init__(self, path: str):
        super().__init__(path)
        self._sock = os.path.join(tempfile.gettempdir(), f"carterkit-mpv-{os.getpid()}-{id(self)}.sock")
        self._writer = None
        self._reader_task = None

    async def _connect(self) -> None:
        if self.proc is not None and self._writer is not None:
            return
        await self._spawn("--no-video", "--idle=yes", "--no-terminal", "--really-quiet",
                          f"--input-ipc-server={self._sock}")
        for _ in range(100):                # mpv creates the socket a moment after it starts
            try:
                reader, self._writer = await asyncio.open_unix_connection(self._sock)
                break
            except (FileNotFoundError, ConnectionRefusedError):
                await asyncio.sleep(0.05)
        else:
            raise RuntimeError("mpv did not open its control socket")
        self._reader_task = asyncio.ensure_future(self._events(reader))

    async def _events(self, reader) -> None:
        while True:
            line = await reader.readline()
            if not line:
                return
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("event") == "end-file" and ev.get("reason") == "eof" and self.on_end:
                await self.on_end()

    async def _ended(self, code: int) -> None:      # mpv itself went away: not a track end
        self._writer = None

    async def _send(self, *command) -> None:
        await self._connect()
        self._writer.write(json.dumps({"command": list(command)}).encode() + b"\n")
        await self._writer.drain()

    async def play(self, source, position: float, volume: float) -> None:
        await self._send("set_property", "volume", round(volume * 100, 1))
        await self._send("set_property", "pause", False)
        await self._send("set_property", "start", f"{position:.3f}")   # read by the next loadfile
        await self._send("loadfile", str(source), "replace")

    async def pause(self) -> None:
        await self._send("set_property", "pause", True)

    async def resume(self) -> None:
        await self._send("set_property", "pause", False)

    async def seek(self, position: float) -> None:
        await self._send("seek", round(position, 3), "absolute")

    async def set_volume(self, volume: float) -> None:
        await self._send("set_property", "volume", round(volume * 100, 1))

    async def stop(self) -> None:
        writer, self._writer = self._writer, None
        if writer is not None:
            writer.close()
        if self._reader_task is not None:
            self._reader_task.cancel()
            self._reader_task = None
        await self._kill()
        try:
            os.unlink(self._sock)
        except OSError:
            pass
