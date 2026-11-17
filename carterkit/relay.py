"""Run a tiny embedded MeshSocket relay for local / LAN testing of a layout.

The relay is the WebSocket hub both the app and your server connect to. For real
self-hosting you point at the Connect+ relay (``wss://relay…``); for a quick local
test this spins one up in-process so there's nothing else to run.

It refuses to start on a port that's already in use — the usual cause of a confusing
"connects then immediately drops" loop: a second relay silently fails to bind, its
hub lands on the *first* one, and two same-named hubs evict each other every couple
of seconds. Failing fast with a clear message beats debugging that.

    from carterkit import LocalRelay, CarterClient

    async with LocalRelay(port=8765, key="dev-key") as relay:
        hub = CarterClient("ws://127.0.0.1:8765", token="dev-key",
                           channel="home", role="device")
        await hub.connect()
        ...                       # push values; the app connects to the same relay

Security model (0.12+): the relay authenticates every client with ONE shared key
(``key``), generated at random when you don't pass one — carry it to the phone in the
pairing QR. It binds to ``127.0.0.1`` by default; for a phone on the LAN bind
``host="0.0.0.0"`` (or ``lan_ip()``). Running with no key at all is possible only with
``insecure=True`` and means anyone who can reach the port can join every channel.
The relay does no per-channel authorization and no TLS: anything on the LAN path
sees plaintext unless the layout uses an E2EE key.
"""
from __future__ import annotations

import asyncio
import secrets
import socket as _socket

try:                                  # ships with the meshsocket dependency
    from socket_server import MeshServer
except ImportError:                   # pragma: no cover - environment guard
    MeshServer = None


def lan_ip(override: str | None = None) -> str:
    """This machine's LAN IP — the address to bake into a layout so a phone can reach
    the relay. Returns `override` if given, or falls back to 127.0.0.1 when offline."""
    if override:
        return override
    s = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))        # no packets sent; just picks the egress interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """True if something is already accepting connections on ``(host, port)``.

    A 0.0.0.0 listener also answers on 127.0.0.1, so the default probe catches the
    common "another relay is already running" case. A wildcard ``host`` (a bind for the
    LAN) also probes this machine's LAN address: a relay bound to that address alone
    does not answer on loopback, yet a phone dialing the LAN address reaches it, and on
    macOS a new ``*:port`` bind succeeds beside it (aif-2hguq.1.1)."""
    return held_on(port, host) is not None


def held_on(port: int, host: str = "127.0.0.1") -> str | None:
    """The address on which something already accepts ``port`` (see :func:`port_in_use`),
    or None when it is free."""
    if host in ("", "0.0.0.0"):
        hosts = ["127.0.0.1"]
        lan = lan_ip()
        if not lan.startswith("127."):
            hosts.append(lan)
    else:
        hosts = [host]
    for h in hosts:
        probe = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
        probe.settimeout(0.3)
        try:
            if probe.connect_ex((h, port)) == 0:
                return h
        except OSError:              # an unresolvable host is not a listener
            pass
        finally:
            probe.close()
    return None


class LocalRelay:
    """An in-process MeshSocket relay with shared-key auth, for local testing.

    ``key`` is the shared key clients must present. ``None`` (the default) generates a
    fresh random key — read it back from ``relay.key`` and put it in the pairing QR.
    ``""`` runs the relay OPEN (no auth) and requires ``insecure=True``. ``host``
    defaults to loopback; binding ``0.0.0.0`` keyless also requires ``insecure=True``.
    ``on_join(name, ip)`` fires when a client authenticates — handy for pushing a
    fresh snapshot to a device the moment it connects. Use it as an async context
    manager, or call :meth:`start` / :meth:`stop` yourself. Raises ``RuntimeError``
    if the port is already in use and ``ImportError`` if the server isn't installed.
    """

    def __init__(self, port: int = 8765, key: str | None = None, host: str = "127.0.0.1",
                 on_join=None, *, insecure: bool = False):
        if MeshServer is None:
            raise ImportError("LocalRelay needs the MeshSocket server; run `pip install meshsocket`.")
        if key is None and not insecure:
            key = secrets.token_urlsafe(24)
        if not key and not insecure:
            raise ValueError("LocalRelay needs a key; pass insecure=True to run it open "
                             "(LAN demos only — anyone reaching the port joins every channel)")
        if not key and host not in ("127.0.0.1", "localhost", "::1") and not insecure:
            raise ValueError("refusing to bind a keyless relay on a non-loopback host "
                             "without insecure=True")
        self.port, self.key, self.host, self.on_join = port, key or "", host, on_join
        self.insecure = insecure
        self._server = None
        self._task: asyncio.Task | None = None

    async def start(self) -> "LocalRelay":
        where = held_on(self.port, self.host)
        if where is not None:
            raise RuntimeError(
                f"port {self.port} is already in use on {where} — another relay or tester is probably "
                f"running. Stop it (e.g. `pkill -f tester.py`) or pass a different port.")
        server_cls = MeshServer
        if server_cls is None:                 # pragma: no cover - guarded in __init__
            raise ImportError("LocalRelay needs the MeshSocket server; run `pip install meshsocket`.")
        auth = (lambda tok, ip: tok == self.key) if self.key else (lambda tok, ip: True)
        on_auth = None
        on_join = self.on_join
        if on_join:
            on_auth = lambda client, ip, tok: on_join(getattr(client, "name", "?"), ip)
        kwargs: dict = dict(host=self.host, port=self.port, auth_handler=auth, on_authenticated=on_auth)
        if self.insecure and not self.key:
            # meshsocket >= 0.2 warns on an open server unless the caller opts in
            # explicitly; `insecure=True` IS that opt-in.
            import inspect
            if "allow_anonymous" in inspect.signature(server_cls.__init__).parameters:
                kwargs["allow_anonymous"] = True
        self._server = server_cls(**kwargs)
        self._task = asyncio.create_task(self._server.start())
        await asyncio.sleep(0.5)      # let the listener bind before clients dial in
        return self

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None

    async def __aenter__(self) -> "LocalRelay":
        return await self.start()

    async def __aexit__(self, *exc) -> bool:
        await self.stop()
        return False
