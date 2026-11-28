"""A fake hub for tests and tutorial checks: your hub.py against no relay and no phone.

``FakeHub`` serves a layout with the socket stubbed by a recording fake, so a hub's
handlers can be driven with ``await fake.dispatch({...})`` and what it broadcast read back
with ``fake.frames("metrics")``. It is the one fake the starter kits' tests, the
tutorial lint and ``carterkit tutorial --check`` share.

    from carterkit.testing import FakeHub, load_hub_module

    mod = load_hub_module("hub.py")               # imports it; mod.ui, mod.run
    fake = FakeHub(mod.ui)
    async with fake.running(mod.run):             # run(hub) as a task, cancelled after
        await fake.dispatch({"msg_type": "set_volume", "value": 95})
    assert fake.frames("volume_state")[-1]["value"] == 80
"""
from __future__ import annotations

import asyncio
import contextlib
import importlib.util
from typing import Any, Awaitable, Callable, Optional


def _supported(cap_id: str, version: Optional[str]) -> bool:
    """Does a phone on ``version`` support capability ``cap_id``? Unknown ids are
    supported (no pin); ``since: next`` is unreleased, so no version has it."""
    from .validate import _is_app_version, _version_newer, capabilities_manifest
    caps = capabilities_manifest().get("capabilities")
    entry = caps.get(cap_id) if isinstance(caps, dict) else None
    since = entry.get("since") if isinstance(entry, dict) else None
    if since is None:
        return True
    if not _is_app_version(since):
        return False
    return not _version_newer(since, version)


def filter_frame(frame: dict, version: Optional[str]) -> Optional[dict]:
    """What a phone on ``version`` would be sent: None when the frame's capability
    (``hub-surfaces.<msg_type>``) is newer than it, else the frame minus fields whose
    ``hub-surfaces.<msg_type>.<field>`` pin is newer. ``version`` None = no hello yet, no filtering."""
    if version is None or not isinstance(frame, dict):
        return frame
    mt = frame.get("msg_type")
    if not mt:
        return frame
    if not _supported(f"hub-surfaces.{mt}", version):
        return None
    return {k: v for k, v in frame.items() if _supported(f"hub-surfaces.{mt}.{k}", version)}


class FakeSock:
    """The relay socket: records everything the hub sends; ``reply`` answers requests."""

    def __init__(self):
        self.sent: list = []
        self.handlers: dict = {}
        self.reply: Any = None

    def on(self, t, f):
        self.handlers[t] = f

    async def send(self, t, payload=None, reply_to=None):
        self.sent.append((t, payload))

    async def request(self, t, payload=None, timeout=5.0):
        self.sent.append(("REQ:" + t, payload))
        return self.reply

    async def start(self):
        pass

    async def wait_until_ready(self):
        pass

    async def stop(self):
        pass


class PhoneSock(FakeSock):
    """A socket with one phone on the channel: it answers ``hub.confirm`` prompts with
    ``answer`` (a choice id, ``"confirm"`` or ``"cancel"``) and accepts routed sheets."""

    def __init__(self, fake: "FakeHub", answer: str = "confirm"):
        super().__init__()
        self.fake, self.answer = fake, answer

    async def request(self, t, payload=None, timeout=5.0):
        self.sent.append(("REQ:" + t, payload))
        if t == "get_nodes":
            return {"clients": [{"id": "dev1", "name": "phone"}]}
        if t == "route_msg" and payload["type"] == "prompt":
            reply = {"msg_type": "prompt_reply", "id": payload["payload"]["id"], "choice": self.answer}
            asyncio.get_running_loop().call_later(
                0.01, lambda: asyncio.ensure_future(self.fake.hub._dispatch(reply)))
            return {"ok": True, "queued": 0}
        if t == "route_msg":
            return {"ok": True}
        return self.reply


class FakeHub:
    """``layout.serve()`` with a recording socket. ``.hub`` is the real Hub."""

    def __init__(self, ui, *, answer: str = "confirm", **serve_kw):
        self.ui = ui
        self.hub = ui.serve(**serve_kw)
        self.sock = PhoneSock(self, answer)
        self.hub.client._sock = self.sock
        self.app_version: Optional[str] = None
        self.manifest_hash: Optional[str] = None

    @property
    def sent(self) -> list:
        return self.sock.sent

    async def hello(self, appVersion: Optional[str] = None, manifestHash: Optional[str] = None,
                    **extra) -> None:
        """Deliver the phone's hello: ``appVersion`` (and ``manifestHash``) are remembered
        so ``frames()`` only shows what that phone supports (capability ``since`` <= it)."""
        from .validate import capabilities_manifest
        # The hello IS the app's control_sync_request; no appVersion = the baseline.
        if appVersion is None:
            appVersion = str(capabilities_manifest().get("baseline") or "2.0")
        self.app_version, self.manifest_hash = appVersion, manifestHash
        frame = {"msg_type": "control_sync_request", "appVersion": appVersion, **extra}
        if manifestHash is not None:
            frame["manifestHash"] = manifestHash
        await self.hub._dispatch(frame)

    def frames(self, msg_type: Optional[str] = None) -> list:
        """Broadcast payloads the hub sent, optionally only one ``msg_type``. After a
        ``hello(appVersion=...)``, frames and fields newer than that app are dropped."""
        out = [f for f in (filter_frame(p, self.app_version)
                           for t, p in self.sock.sent if t == "broadcast_request")
               if f is not None]
        return [p for p in out if msg_type is None or p.get("msg_type") == msg_type]

    def routed(self, kind: str) -> list:
        """Payloads of routed messages of one inner ``type`` (``prompt``, ``sheet``...)."""
        return [p["payload"] for t, p in self.sock.sent if t == "REQ:route_msg" and p["type"] == kind]

    async def dispatch(self, frame: dict) -> None:
        """Deliver a frame as if the phone had broadcast it."""
        await self.hub._dispatch(frame)

    @contextlib.asynccontextmanager
    async def running(self, run: Callable[[Any], Awaitable], settle: float = 0.02):
        """Run ``run(hub)`` as a task (as the live runner does), yield once it has settled,
        cancel it on exit."""
        task = asyncio.create_task(run(self.hub))
        await asyncio.sleep(settle)
        try:
            yield self
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


def load_hub_module(path, name: str = "hub_under_test"):
    """Import a hub.py by path (not through the live runner) and return the module."""
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PeerRoom:
    """Several copies of one package in one process, connected as peers: for testing what a
    script does when its layout is shared (:mod:`carterkit.peers`).

        room = PeerRoom()
        a = Session(SOURCE, room.link("a"), peers=room.identity("a")).start()
        b = Session(SOURCE, room.link("b"), peers=room.identity("b")).start()
        await room.settle()
        assert b.hub.shared.get("score") == 3

    ``room.cut("b")`` takes a copy off the network (it keeps running alone) and
    ``room.heal("b")`` brings it back; ``identity(..., build="other")`` makes a copy of
    another build of the package.
    """

    def __init__(self, package: str = "net.example.test", build: str = "build-1", version: str = "1.0.0"):
        self.package, self.build, self.version = package, build, version
        self.links: dict = {}
        self.offline: set = set()
        self.carried: list = []          # (from, to, data) of every message that was delivered
        self._talk = 0
        self._tasks: set = set()

    def identity(self, id: str, name: Optional[str] = None, *, build: Optional[str] = None,
                 version: Optional[str] = None) -> dict:
        return {"id": id, "name": name or id.upper(), "package": self.package,
                "build": build or self.build, "version": version or self.version}

    def link(self, id: str, stored: Optional[dict] = None):
        """The link for the copy with this id. ``stored`` is its store from last time."""
        import json
        from .script import RecordingLink
        room = self

        class RoomLink(RecordingLink):
            def post(self, message: dict) -> None:
                if message.get("t") == "call" and message.get("op") == "store.set":      # keep a copy, as a file would
                    message = dict(message, args=json.loads(json.dumps(message.get("args") or {})))
                super().post(message)
                if message.get("t") == "peer":
                    room._carry(id, message.get("to"), message.get("data"))

        link = RoomLink()
        if stored:
            link.stored.update(json.loads(json.dumps(stored)))
        self.links[id] = link
        return link

    def _carry(self, sender: str, to, data) -> None:
        import json
        if sender in self.offline:
            return
        for pid, link in list(self.links.items()):
            if pid == sender or pid in self.offline or link.hub is None or (to is not None and to != pid):
                continue
            self.carried.append((sender, pid, data))
            if not (isinstance(data, dict) and data.get("k") == "beat"):
                self._talk += 1                      # a "still here" is not news
            task = asyncio.create_task(link.hub.handle({"t": "peer", "from": sender, "data": json.loads(json.dumps(data))}))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    def cut(self, id: str) -> None:
        self.offline.add(id)

    def heal(self, id: str) -> None:
        self.offline.discard(id)

    def leave(self, id: str) -> None:
        self.links.pop(id, None)

    async def settle(self, seconds: float = 0.05) -> None:
        """Wait until the copies have nothing more to tell each other for ``seconds``."""
        quiet = 0.0
        while quiet < seconds:
            n = self._talk
            await asyncio.sleep(0.01)
            busy = self._talk != n or any(link._tasks for link in self.links.values()) or self._tasks
            quiet = 0.0 if busy else quiet + 0.01
