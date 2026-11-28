"""Direct link, hub side: signaling handlers + the `carter-direct` sidecar manager.

The phone signals over the sealed MeshSocket room (`direct_hello` / `direct_offer` /
`direct_close`); media and the `rpc` data channel then run peer to peer inside the Go sidecar
(`carter-direct`), which talks to this process over stdio with length-prefixed frames. An `rpc`
request is dispatched to the very same handler a MeshSocket request would reach
(`CarterClient.dispatch_request(..., sealed=False)`), with the session's bound peer as
`_relayFrom`/`_from`. Session identity is the offer's relay-stamped `_relayFrom`, never `_from`.
"""
from __future__ import annotations

import asyncio
import base64
import contextvars
import json
import logging
import os
import shutil
import struct
import time
from pathlib import Path

log = logging.getLogger(__name__)

RELAY_SENDER_KEY = "_relayFrom"
DEFAULT_ICE = [{"urls": ["stun:stun.cloudflare.com:3478"]},
               {"urls": ["stun:stun.l.google.com:19302"]}]
STOP_GRACE_S = 2.0          # sidecar exit on stdin EOF before it is killed
GATHER_TIMEOUT_MS = 1500
MAX_INFLIGHT = 32
MAX_MESSAGE = 262144
OFFER_TIMEOUT = 10.0
BACKOFF_MIN, BACKOFF_MAX = 1.0, 30.0
#: The sidecar's one UDP port (and TCP port, same number) for every session: a stable port
#: keeps one NAT mapping alive for all phones. It needs nothing from the router, and carterkit
#: never asks a router to open or forward a port.
DEFAULT_PORT = 47816
DEFAULT_STATS = Path("~/.carter/direct/stats.jsonl")
STATS_MAX_BYTES = 1048576
NET_UNKNOWN = {"ipv6": False, "tcp": False, "nat": "unknown"}
#: "direct" while a handler runs for a request that came over the rpc data channel, else None.
#: Set here only, so nothing a peer sends can claim the direct path (carterkit.audio reads it).
VIA: contextvars.ContextVar = contextvars.ContextVar("carterkit_direct_via", default=None)


# ─── codecs ──────────────────────────────────────────────────────────────────
def encode_frame(header: dict, body: bytes = b"") -> bytes:
    h = json.dumps(header, separators=(",", ":")).encode()
    return struct.pack(">II", 4 + len(h) + len(body), len(h)) + h + body


def decode_frame(buf: bytes):
    """buf = the frame WITHOUT its leading length. Returns (header, body)."""
    (hl,) = struct.unpack(">I", buf[:4])
    return json.loads(buf[4:4 + hl]), bytes(buf[4 + hl:])


async def read_frame(reader):
    """Next (header, body) from an asyncio stream; None at EOF."""
    try:
        (n,) = struct.unpack(">I", await reader.readexactly(4))
        return decode_frame(await reader.readexactly(n))
    except (asyncio.IncompleteReadError, ConnectionError):
        return None


def encode_rpc(header: dict, body: bytes = b"") -> bytes:
    h = json.dumps(header, separators=(",", ":")).encode()
    return struct.pack(">I", len(h)) + h + body


def decode_rpc(buf: bytes):
    (hl,) = struct.unpack(">I", buf[:4])
    return json.loads(buf[4:4 + hl]), bytes(buf[4 + hl:])


def find_sidecar() -> Path | None:
    """The `carter-direct` binary: env CARTERKIT_DIRECT_BIN, else the packaged one, else PATH."""
    env = os.environ.get("CARTERKIT_DIRECT_BIN")
    if env:
        p = Path(env)
        return p if p.is_file() else None
    pkg = Path(__file__).parent / "bin" / "carter-direct"
    if pkg.is_file():
        return pkg
    w = shutil.which("carter-direct")
    return Path(w) if w else None


# ─── sidecar process ─────────────────────────────────────────────────────────
class Sidecar:
    """Supervises one `carter-direct` process: restarts with backoff (1 s → 30 s), resends
    `config` after each `ready`. `on_frame(header, body)` gets every sidecar frame;
    `on_restart()` fires when the process died."""

    def __init__(self, path, config_fn, on_frame, on_exit=None):
        self.path = str(path)
        self.config_fn = config_fn
        self.on_frame = on_frame
        self.on_exit = on_exit
        self.proc = None
        self._task = None
        self._stopping = False
        self._wlock = None

    async def start(self):
        self._stopping = False
        self._wlock = asyncio.Lock()
        self._task = asyncio.create_task(self._supervise())
        for _ in range(100):                 # first spawn, so an early offer finds a process
            if self.proc is not None or self._task.done():
                break
            await asyncio.sleep(0.02)

    async def stop(self):
        self._stopping = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None
        await self._kill()

    async def _kill(self):
        """Close stdin and give the sidecar STOP_GRACE_S to stop its encoders (it exits on EOF);
        kill it only if it is still there."""
        p, self.proc = self.proc, None
        if p and p.returncode is None:
            try:
                if p.stdin is not None:
                    p.stdin.close()
                await asyncio.wait_for(p.wait(), STOP_GRACE_S)
                return
            except (asyncio.TimeoutError, ConnectionError, BrokenPipeError):
                pass
            try:
                p.kill()
            except ProcessLookupError:
                pass
            await p.wait()

    async def send(self, header: dict, body: bytes = b"") -> bool:
        p = self.proc
        if p is None or p.returncode is not None or p.stdin is None:
            return False
        try:
            async with self._wlock:
                p.stdin.write(encode_frame(header, body))
                await p.stdin.drain()
            return True
        except (ConnectionError, BrokenPipeError):
            return False

    async def _supervise(self):
        backoff = BACKOFF_MIN
        while not self._stopping:
            loop = asyncio.get_running_loop()
            t0 = loop.time()
            try:
                self.proc = await asyncio.create_subprocess_exec(
                    self.path, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL)
                await self.send({"op": "config", **self.config_fn()})
                while True:
                    fr = await read_frame(self.proc.stdout)
                    if fr is None:
                        break
                    if fr[0].get("op") == "ready":
                        backoff = BACKOFF_MIN
                        await self.send({"op": "config", **self.config_fn()})
                    try:
                        await self.on_frame(*fr)
                    except Exception:
                        log.exception("direct: frame handler failed")
                await self.proc.wait()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("direct: sidecar error: %s", exc)
            self.proc = None
            if self._stopping:
                return
            log.warning("direct: sidecar exited; restarting in %.1fs", backoff)
            if self.on_exit:
                try:
                    await self.on_exit()
                except Exception:
                    log.exception("direct: on_exit failed")
            await asyncio.sleep(backoff)
            backoff = min(BACKOFF_MAX, backoff * 2) if loop.time() - t0 < 30 else BACKOFF_MIN


# ─── hub mixin ───────────────────────────────────────────────────────────────
class HubDirect:
    """Mixin for Hub: `camera()`, the direct_* handlers and the sidecar lifecycle."""

    def _dx(self):
        st = self.__dict__.get("_dx_state")
        if st is None:
            st = self._dx_state = {"cameras": {}, "status": {}, "sessions": {}, "pending": {}, "offering": {},
                                   "sidecar": None, "ice": list(DEFAULT_ICE), "tasks": set(),
                                   "net": {}, "opts": {"udp_port": DEFAULT_PORT, "tcp": True}}
        return st

    @property
    def direct_sessions(self) -> dict:
        """session id -> {"peer", "state", "path"}."""
        return self._dx()["sessions"]

    @property
    def direct_net(self) -> dict:
        """What the sidecar last reported about this network (`net` frame): ipv6, tcp, nat,
        udp_port, external. Empty until it has looked."""
        return self._dx()["net"]

    def direct_options(self, *, port: int | None = None, tcp: bool | None = None,
                       ice_servers: list | None = None) -> None:
        """Tune the direct link before the hub runs. `port`: the sidecar's fixed UDP (and TCP)
        port, default 47816; 0 = a new port per session. `tcp`: also accept ICE-TCP on that
        port, for networks that drop UDP. `ice_servers`: STUN servers, as `[{"urls": [...]}]`.
        Nothing here, and nothing in carterkit, asks a router to open a port."""
        st = self._dx()
        if port is not None:
            if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
                raise ValueError(f"direct port must be 0 to 65535, got {port!r}")
            st["opts"]["udp_port"] = port
        if tcp is not None:
            st["opts"]["tcp"] = bool(tcp)
        if ice_servers is not None:
            st["ice"] = list(ice_servers)

    def _dx_hub_net(self) -> dict:
        """The part of `direct_net` a phone may see: no addresses, only what kind of network."""
        net = self._dx()["net"]
        return {k: net.get(k, v) for k, v in NET_UNKNOWN.items()}

    def camera(self, id: str, url: str, name: str | None = None) -> None:
        """Offer a camera (an RTSP/HTTP stream URL) on the direct link. Sync; safe before run."""
        st = self._dx()
        st["cameras"][id] = {"id": id, "url": url, "name": name or id}
        st["status"].pop(id, None)
        sc = st["sidecar"]
        if sc is not None:
            self._dx_spawn(sc.send({"op": "camera_add", "id": id, "url": url,
                                    "name": st["cameras"][id]["name"]}))

    def direct_capabilities(self) -> dict | None:
        if find_sidecar() is None:
            return None
        st = self._dx()
        return {"v": 1, "data": True, "net": self._dx_hub_net(),
                "video": [{"id": c["id"], "name": c["name"],
                           "status": st["status"].get(c["id"], "idle")}
                          for c in st["cameras"].values()]}

    def _dx_spawn(self, coro):
        t = asyncio.ensure_future(coro)
        tasks = self._dx()["tasks"]
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    def _dx_config(self) -> dict:
        st = self._dx()
        return {"ice_servers": st["ice"], "cameras": list(st["cameras"].values()),
                "gather_timeout_ms": GATHER_TIMEOUT_MS, "max_inflight": MAX_INFLIGHT,
                **st["opts"]}

    async def _direct_start(self):
        path = find_sidecar()
        if path is None:
            return
        st = self._dx()
        if st["sidecar"] is not None:
            return
        self.client.on("direct_hello", self._dx_hello)
        self.client.on("direct_offer", self._dx_offer)
        self.client.on("direct_close", self._dx_close)
        sc = st["sidecar"] = Sidecar(path, self._dx_config, self._dx_frame, self._dx_exited)
        await sc.start()

    async def _direct_stop(self):
        st = self._dx()
        sc, st["sidecar"] = st["sidecar"], None
        if sc is not None:
            await sc.stop()
        for t in list(st["tasks"]):
            t.cancel()
        self._dx_fail_all()

    def _dx_fail_all(self):
        st = self._dx()
        for s in st["sessions"].values():
            if s["state"] != "closed":
                s["state"] = "failed"
        for fut in st["pending"].values():
            if not fut.done():
                fut.set_result({"error": "failed"})
        st["pending"].clear()

    async def _dx_exited(self):
        self._dx_fail_all()

    # handlers (run through CarterClient.on, so MeshSocket path = sealed, routed)
    async def _dx_hello(self, data):
        caps = self.direct_capabilities()
        # A phone that hears nothing on its link asks whether its session is still held here. After
        # the sidecar was started again it is not, and the phone dials fresh at once instead of
        # waiting about 18 s for its own ICE to give up.
        session = data.get("session") if isinstance(data, dict) else None
        if isinstance(session, str):
            s = self._dx()["sessions"].get(session)
            live = (s is not None and s["peer"] == data.get(RELAY_SENDER_KEY)
                    and s["state"] in ("offered", "connected"))
            caps = {**caps, "session_live": live}
        return caps

    async def _dx_offer(self, data):
        st = self._dx()
        session = data.get("session")

        def err(code):
            return {"msg_type": "direct_answer", "session": session, "error": code}
        peer = data.get(RELAY_SENDER_KEY)
        if not isinstance(peer, str) or not peer:
            return err("denied")
        sc = st["sidecar"]
        if sc is None or find_sidecar() is None:
            return err("no_sidecar")
        if not isinstance(session, str) or not isinstance(data.get("sdp"), str):
            return err("unsupported")
        want = data.get("want") or {}
        for cid in want.get("video") or []:
            if cid not in st["cameras"]:
                return err("unknown_camera")
        bound = st["sessions"].get(session)
        if bound is not None and bound["peer"] != peer:
            return err("denied")
        # One offer at a time per session: the sidecar's answers carry only the session id, so
        # a second offer sent before the first is answered would get the first one's answer.
        turn = st["offering"].setdefault(session, [asyncio.Lock(), 0])     # [lock, offers using it]
        turn[1] += 1
        try:
            async with turn[0]:
                return await self._dx_offer_one(st, session, peer, data, want, err)
        finally:
            turn[1] -= 1
            if not turn[1]:
                st["offering"].pop(session, None)

    async def _dx_offer_one(self, st, session, peer, data, want, err):
        sc = st["sidecar"]
        if sc is None:
            return err("no_sidecar")
        bound = st["sessions"].get(session)
        if bound is not None and bound["peer"] != peer:
            return err("denied")
        # A second offer for a live session is an ICE restart (the phone changed network): the
        # sidecar renegotiates the same connection, so the session keeps its state here too.
        restart = bound is not None and bound["state"] not in ("closed",)
        fut = asyncio.get_running_loop().create_future()
        st["pending"][session] = fut
        if restart:
            bound["restarts"] = bound.get("restarts", 0) + 1
        else:
            st["sessions"][session] = {"peer": peer, "state": "offered", "path": None,
                                       "t0": time.time()}

        def forget():
            st["pending"].pop(session, None)
            if not restart:
                st["sessions"].pop(session, None)
        if not await sc.send({"op": "offer", "session": session, "peer": peer,
                              "sdp": data["sdp"], "want": want, "restart": restart}):
            forget()
            return err("no_sidecar")
        try:
            res = await asyncio.wait_for(fut, OFFER_TIMEOUT)
        except asyncio.TimeoutError:
            forget()
            return err("busy")
        if res.get("error"):
            forget()
            if res["error"] == "session_gone":      # the sidecar started again and no longer has it
                st["sessions"].pop(session, None)
            return {**err(res["error"]), "hubNet": self._dx_hub_net()}
        return {"msg_type": "direct_answer", "session": session, "sdp": res["sdp"],
                "hubNet": self._dx_hub_net()}

    async def _dx_close(self, data):
        st = self._dx()
        session = data.get("session")
        s = st["sessions"].get(session)
        peer = data.get(RELAY_SENDER_KEY)
        if s is None or not isinstance(peer, str) or s["peer"] != peer:
            return {"error": "denied"} if s is not None else {"ok": True}
        st["sessions"].pop(session, None)       # over: every dial is a new id, none is kept
        if st["sidecar"] is not None:
            await st["sidecar"].send({"op": "close", "session": session})
        return {"ok": True}

    # sidecar → kit
    async def _dx_frame(self, h, body):
        st = self._dx()
        op = h.get("op")
        if op in ("answer", "error"):
            fut = st["pending"].pop(h.get("session"), None)
            if fut and not fut.done():
                fut.set_result({"sdp": h.get("sdp")} if op == "answer"
                               else {"error": h.get("code") or "unsupported"})
        elif op == "session":
            s = st["sessions"].get(h.get("session"))
            if s is not None:
                was = (s["state"], s["path"], s.get("pair"))
                s["state"] = h.get("state", s["state"])
                s["path"] = h.get("path") or s["path"]
                for key in ("pair", "reason"):
                    if h.get(key):
                        s[key] = h[key]
                # the sidecar says "connected" again when the phone moves to another pair: one
                # row per change, not per message
                if s["state"] in ("connected", "failed") and (s["state"], s["path"], s.get("pair")) != was:
                    record_stat(h.get("session"), s, self._dx_hub_net())
                elif s["state"] == "closed":    # the sidecar dropped it (it failed and stayed so)
                    st["sessions"].pop(h.get("session"), None)
        elif op == "net":
            st["net"] = {k: v for k, v in h.items() if k != "op"}
        elif op == "camera_status":
            st["status"][h.get("id")] = h.get("status")
        elif op == "rpc_request":
            self._dx_spawn(self._dx_rpc(h, body))
        elif op == "log":
            log.log(logging.WARNING if h.get("level") == "warn" else logging.INFO,
                    "carter-direct: %s", h.get("msg"))

    async def _dx_rpc(self, h, body):
        st = self._dx()
        session = h.get("session")
        req = h.get("header") or {}

        def reply(payload, data=None, key=None):
            hdr = {"reply_to": req.get("id"), "type": req.get("type"), "payload": payload}
            if data is not None:
                hdr["body"] = key or "data"
            return st["sidecar"].send({"op": "rpc_reply", "session": session, "header": hdr},
                                      data or b"") if st["sidecar"] else None

        async def done(coro):
            if coro is not None:
                await coro
        s = st["sessions"].get(session)
        if s is None or s["state"] in ("closed", "failed"):
            return await done(reply({"error": "handler_error"}))
        if len(body) > MAX_MESSAGE:
            return await done(reply({"error": "too_large"}))
        mtype = req.get("type")
        if mtype not in self.client._handlers:
            return await done(reply({"error": "unknown_type"}))
        payload = req.get("payload") if isinstance(req.get("payload"), dict) else {}
        if body:
            payload = dict(payload, **{req.get("body") or "data": body})
        ctx = {RELAY_SENDER_KEY: s["peer"], "_from": s["peer"]}
        token = VIA.set("direct")
        try:
            res = await self.client.dispatch_request(mtype, payload, ctx, sealed=False)
        except Exception:
            log.exception("direct: handler %r failed", mtype)
            return await done(reply({"error": "handler_error"}))
        finally:
            VIA.reset(token)
        res = dict(res) if isinstance(res, dict) else {}
        raw = res.get("data")
        if isinstance(raw, str):
            try:
                raw = base64.b64decode(raw, validate=True)
            except ValueError:
                raw = None
        if isinstance(raw, (bytes, bytearray)):
            res.pop("data", None)
            raw = bytes(raw)
            if len(raw) > MAX_MESSAGE - 4096:
                return await done(reply({"error": "too_large"}))
            return await done(reply(res, raw, "data"))
        await done(reply(res))


# ─── how often the direct link forms ─────────────────────────────────────────
def stats_path() -> Path | None:
    """Where session outcomes are kept: env CARTERKIT_DIRECT_STATS (a path, or `off`), else
    ~/.carter/direct/stats.jsonl."""
    env = os.environ.get("CARTERKIT_DIRECT_STATS")
    if env is not None:
        return None if env.strip().lower() in ("", "off", "none", "0") else Path(env).expanduser()
    return DEFAULT_STATS.expanduser()


def record_stat(session, s: dict, net: dict) -> None:
    """Append one session outcome (connected or failed): no peer, no addresses, no SDP."""
    path = stats_path()
    if path is None:
        return
    row = {"t": round(time.time(), 1), "session": session, "state": s.get("state"),
           "path": s.get("path"), "pair": s.get("pair"), "reason": s.get("reason"),
           "restarts": s.get("restarts", 0),
           "seconds": round(time.time() - s["t0"], 2) if s.get("t0") else None, "net": net}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > STATS_MAX_BYTES:      # keep the newer half
            lines = path.read_text(encoding="utf-8").splitlines()
            path.write_text("\n".join(lines[len(lines) // 2:]) + "\n", encoding="utf-8")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
    except OSError as exc:
        log.debug("direct: stats not written: %s", exc)


def summarize_stats(path=None) -> dict:
    """The hit rate from the outcomes file: each session counts once, by its last outcome
    (a session that connected after a restart counts as connected)."""
    path = Path(path) if path is not None else stats_path()
    last: dict = {}
    if path is not None and path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("session"):
                if row.get("state") == "connected" or row["session"] not in last \
                        or last[row["session"]].get("state") != "connected":
                    last[row["session"]] = row
    out = {"sessions": len(last), "connected": 0, "failed": 0, "hit_rate": None,
           "paths": {}, "pairs": {}, "reasons": {}}
    for row in last.values():
        if row.get("state") == "connected":
            out["connected"] += 1
            for key, field in (("paths", "path"), ("pairs", "pair")):
                if row.get(field):
                    out[key][row[field]] = out[key].get(row[field], 0) + 1
        else:
            out["failed"] += 1
            reason = row.get("reason") or "unknown"
            out["reasons"][reason] = out["reasons"].get(reason, 0) + 1
    if last:
        out["hit_rate"] = out["connected"] / len(last)
    return out
