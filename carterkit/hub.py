"""Hub — drive the layout you just built, through the layout itself.

A layout already declares every control's wire contract: what each display control
listens for (`sync`: filter + valuePath) and what each interactive control emits
(`action`: broadcast_request + msg_type). Hub inverts those bindings at runtime, so
the same object that authored the UI also drives it — no hand-written frames, no
msg_type strings duplicated between the layout and the server:

    from carterkit.layout import Layout

    with Layout("Thermostat") as ui:
        with ui.tab("Main"):
            temp   = ui.gauge("temp", label="Temp", min=0, max=40,
                              listen="temp", when={"msg_type": "climate"})
            target = ui.slider("target", min=10, max=30, send="set_target")

    async with ui.serve() as hub:          # zero config: embedded LocalRelay + QR
        @hub.on(target)                    # demux derived from the action binding
        async def _(data):
            heater.set(data["value"])

        while True:
            await temp.push(read_temp())   # frame derived from the sync binding
            await asyncio.sleep(2)

The same surface works cross-process off the saved JSON — the layout file is the
contract: ``Hub("dashboard.json", connection="device.json")`` then ``hub.push("temp",
21.5)`` / ``hub.on("set_target", fn)``.

Connection-wise a Hub takes anything :class:`carterkit.connection.Connection` parses:
nothing (embedded LocalRelay), a ``ws://`` relay URL (self-hosted), or the Connect+
*Add Device* credential JSON (token self-refresh + room E2EE come along
automatically, via CarterClient).
"""
from __future__ import annotations

import asyncio
import inspect
import json as _json
from pathlib import Path

import logging

from .client import CarterClient
from .connection import Connection
from .contract import is_group
from .history import HubHistory
from .audio import HubAudio
from .direct import HubDirect
from . import hubcore as _core
from .hubcore import (  # noqa: F401
    HAPTICS, LEVELS, LOG_BATCH_S, LOG_LINES_PER_S, LOG_QUEUE_MAX, PROGRESS_MIN_INTERVAL, SHOWS,
    STATES, STYLES, TASK_HAPTICS, TERMINAL, UNITS, CoreExtras, CoreSurfaces, HubCore, HubError,
    _TOKENS, _enum, _err, _id, _maybe, _num, _page_frame, _set_path, _text, _walk_children,
    index_controls)

log = logging.getLogger(__name__)

#: One-line hint logged when the embedded relay is loopback-bound (a phone cannot reach it).
LAN_HINT = ("embedded relay is bound to 127.0.0.1 — only this machine can reach it. For a "
            "phone on the LAN use Hub(host=\"0.0.0.0\"), CARTER_RELAY_HOST=0.0.0.0 (generated "
            "stubs) or `carterkit relay --lan`.")


def describe_push_reply(res: dict | None, what: str = "the layout") -> str:
    """One line for a :meth:`Hub.push_layout` reply: what the phone did with it."""
    res = res or {}
    if res.get("skipped"):
        return f"{what} is unchanged on the phone"
    if res.get("installed"):
        return f"{what} is installed on the phone (kept in its layouts)"
    if res.get("updated"):
        return f"{what} is updated on the phone"
    if res.get("linked"):
        return f"{what} is linked on the phone (every push updates it; actions come back here)"
    return (f"{what} is on the phone (shown in the app's Studio session on this app version; "
            "a newer CAR-TER links it and routes actions back)")


def seal_request(session, request: dict):
    """Seal a routed inner ``request`` with the pairing's ``session`` cipher (the one
    used for broadcast frames, same as ``CarterClient._seal``). With no session the
    plaintext request is returned unchanged."""
    return session.seal(request) if (session and request is not None) else request


class E2EEMismatchError(HubError, asyncio.TimeoutError):
    """A routed request timed out in an E2EE session: the device most likely did not
    answer sealed. Still a TimeoutError, so existing handlers keep working."""


_ROOM_PLACEHOLDERS = (("e2eeKey", "{{secret:room}}"), ("token", "{{secret:token}}"))


def fill_room_placeholders(layout, connection):
    """``layout`` with ``{{secret:room}}`` / ``{{secret:token}}`` in its connection block
    replaced by the hub's own credential (a copy; the input is untouched). A placeholder
    left unfilled raises :class:`HubError` naming the field: the phone must never see one."""
    conn = layout.get("connection") if isinstance(layout, dict) else None
    if not isinstance(conn, dict):
        return layout
    new = dict(conn)
    for field, ph in _ROOM_PLACEHOLDERS:
        if new.get(field) != ph:
            continue
        value = None
        if connection is not None:
            value = (connection.e2ee_key if field == "e2eeKey"
                     else (connection.token or connection.key))
        if not value:
            raise HubError(f"connection.{field} is {ph} but this hub has no "
                           f"{'room key' if field == 'e2eeKey' else 'token'} credential "
                           "(pass --connection / device.json); nothing was sent")
        new[field] = value
    for k, v in new.items():
        if isinstance(v, str) and "{{secret:" in v:
            raise HubError(f"connection.{k} still holds a placeholder ({v}); nothing was sent")
    return dict(layout, connection=new)


from .peer_caps import BACKGROUND_EVENT, BASELINE_APP, background_unsupported, filter_layout  # noqa: E402
from .validate import _is_app_version, _version_newer  # noqa: E402


# ─── what a computer adds to CoreExtras: confirm_sync, customization storage ──

class HubExtras(CoreExtras):
    """Mixin: CoreExtras plus confirm_sync() and customization storage."""

    def confirm_sync(self, *args, **kw) -> str:
        """Blocking :meth:`confirm` for code on another thread than the hub's event
        loop (the loop the hub started on)."""
        loop = self.__dict__.get("_loop")
        if loop is None or not loop.is_running():
            raise HubError("confirm_sync needs a started hub whose event loop is running")
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            raise HubError("confirm_sync would block the hub's own loop; await confirm()")
        return asyncio.run_coroutine_threadsafe(self.confirm(*args, **kw), loop).result()

    # ─── phone customization write-back (customize_save → customize_ack) ─────
    def customize_store(self, path=None):
        """The overlay storage. Default: ``<script>.customize.json`` beside the running
        script. Pass a path (or an object with ``load(layout_id)`` / ``save(layout_id,
        rev, overlay)``) to move it. Returns the store."""
        from .customize import OverlayStore
        if path is not None:
            self._customize_store = path if hasattr(path, "save") else OverlayStore(path)
        elif self.__dict__.get("_customize_store") is None:
            self._customize_store = OverlayStore.beside_script()
        return self._customize_store

    def on_customize(self, handler=None):
        """Take over storing the phone's customizations. ``handler(overlay, layout_id,
        rev)`` (sync or async) is called for every ``customize_save``; it returns the
        overlay it now holds (``None`` means the overlay as received). The hub then acks
        and applies that overlay to later pushes. Usable as a decorator."""
        if handler is None:
            return self.on_customize
        self._customize_handler = handler
        return handler

    def _customize_state(self):
        """``(overlay, rev)`` to apply to outgoing UI, or ``(None, 0)`` when the layout
        does not opt in. Reads the store once, then keeps it in memory."""
        from .customize import layout_customize
        d = self.__dict__
        if layout_customize(self.layout)[0] == "none":
            return None, 0
        if "_customize_held" not in d:
            overlay, rev = None, 0
            if d.get("_customize_handler") is None:
                lid = (self.layout or {}).get("id") or (self.layout or {}).get("name")
                overlay, rev = self.customize_store().load(lid)
            self._customize_held = (overlay, rev)
        return self._customize_held

    def with_overlay(self, layout: dict) -> dict:
        """``layout`` with the phone's saved customizations applied (idempotent)."""
        from .customize import apply_overlay
        overlay, rev = self._customize_state()
        if not overlay:
            return layout
        return apply_overlay(layout, overlay, rev)

    def deck_with_overlay(self, children, owner=None):
        """A dynamic deck's ``children`` with the saved customizations applied."""
        from .customize import apply_to_children, layout_customize
        overlay, _ = self._customize_state()
        if not overlay:
            return children
        return apply_to_children(children, overlay, layout_customize(self.layout)[0], owner)

    async def _on_customize_save(self, data) -> bool:
        """Handle the phone's ``customize_save``: sanitize, store, ack. Returns True when
        it acked (the layout opts in to save and the overlay was valid)."""
        from .customize import layout_customize, sanitize_overlay
        if not isinstance(data, dict):
            return False
        mode, save = layout_customize(self.layout)
        lid = (self.layout or {}).get("id") or (self.layout or {}).get("name")
        if mode == "none" or not save or data.get("layout") != lid:
            log.warning("customize_save ignored: layout %r does not opt in to save", data.get("layout"))
            return False
        try:
            rev = int(data.get("rev"))
            overlay = sanitize_overlay(data.get("overlay"))
        except (TypeError, ValueError) as e:
            log.warning("customize_save ignored: %s", e)
            return False
        handler = self.__dict__.get("_customize_handler")
        if handler is not None:
            held = handler(overlay, lid, rev)
            if inspect.isawaitable(held):
                held = await held
            if held is not None:
                overlay = sanitize_overlay(held)
        else:
            self.customize_store().save(lid, rev, overlay)
        self._customize_held = (overlay, rev)
        self._last_layout_push = None            # the next push carries the new edits
        await self.broadcast("customize_ack", {"layout": lid, "rev": rev})
        return True


# ─── what a computer adds to CoreSurfaces: *_sync, logging handler, resend ────

class Progress(_core.Progress):
    __doc__ = _core.Progress.__doc__

    def update_sync(self, **fields):
        """:meth:`update` for code on another thread than the hub's loop."""
        return self.hub._run_sync(self.update(**fields))


class LogStream(_core.LogStream):
    __doc__ = _core.LogStream.__doc__

    def handler(self, level: int = logging.INFO) -> logging.Handler:
        """A :class:`logging.Handler` that writes records to this stream (thread-safe)."""
        return _LogStreamHandler(self, level)


class _LogStreamHandler(logging.Handler):
    _MAP = ((logging.ERROR, "error"), (logging.WARNING, "warn"),
            (logging.INFO, "info"), (0, "debug"))

    def __init__(self, stream: LogStream, level: int):
        super().__init__(level)
        self.stream = stream

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = next(n for t, n in self._MAP if record.levelno >= t)
            msg = self.format(record)
            loop = self.stream.hub.__dict__.get("_loop")
            try:
                here = asyncio.get_running_loop()
            except RuntimeError:
                here = None
            if loop is not None and loop.is_running() and here is not loop:
                loop.call_soon_threadsafe(self.stream._enqueue, msg, level)   # another thread
            else:
                self.stream._enqueue(msg, level)
        except Exception:
            self.handleError(record)


class HubSurfaces(CoreSurfaces):
    """Mixin: CoreSurfaces plus the ``*_sync`` calls and the reconnect resend."""

    _progress_class = Progress
    _log_class = LogStream

    def _run_sync(self, coro):
        loop = self.__dict__.get("_loop")
        if loop is None or not loop.is_running():
            coro.close()
            raise _err("the *_sync calls need a started hub whose event loop is running")
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            coro.close()
            raise _err("a *_sync call would block the hub's own loop; await the async form")
        return asyncio.run_coroutine_threadsafe(coro, loop).result()

    # ─── reconnect: resend what is live ──────────────────────────────────────
    def _install_surface_resend(self) -> None:
        sock = self.client._sock
        previous = getattr(sock, "on_reconnect_callback", None)

        async def on_reconnect():
            if previous is not None:
                await _maybe(previous)
            await self.resend_surfaces()

        sock.on_reconnect_callback = on_reconnect

        # The phone coming back: the app broadcasts control_sync_request when a layout
        # (re)joins. Resend what is running so a resumed task is not "unmentioned".
        async def on_phone_back(_frame):
            await self.resend_surfaces()

        hooks = self.client._join_hooks
        if on_phone_back not in hooks:
            hooks.append(on_phone_back)

    def toast_sync(self, *args, **kw) -> dict:
        """Blocking :meth:`toast` for code on another thread."""
        return self._run_sync(self.toast(*args, **kw))

    def haptic_sync(self, pattern: str) -> bool:
        return self._run_sync(self.haptic(pattern))


class Hub(HubExtras, HubSurfaces, HubHistory, HubDirect, HubAudio, HubCore):
    """The driving side of a layout: push values into syncs, handle actions.

    ``layout`` may be a :class:`carterkit.layout.Layout`, a layout dict, or a path to a
    layout JSON; ``connection`` is anything :meth:`Connection.parse` accepts and
    defaults to the layout's own ``connection`` block (or, failing that, an
    embedded LocalRelay). Use as an async context manager; handlers registered
    before entry arm on connect.

    By default the hub declares itself the control-state authority: every
    :meth:`push` is snapshotted, and replicas that join late (or reconnect) get the
    current values via the app's control-sync handshake. Pass
    ``state_authority=False`` to opt out.

    The embedded relay (no connection given) gets a random shared key and binds
    loopback; pass ``host="0.0.0.0"`` so a phone on the LAN can pair, and
    ``insecure=True`` only if you really want a keyless relay (``key=""``).
    ``strict_e2ee`` (default True), ``max_inflight``, ``rate_per_type`` and
    ``cmd_dedupe_path`` pass through to the underlying :class:`CarterClient`. A
    token-only hub (no device.json credential) keeps its ``_cmd`` seen-set in
    memory only unless ``cmd_dedupe_path`` is given."""

    def __init__(self, layout=None, connection=None, *, name: str | None = None,
                 state_authority: bool = True, host: str = "127.0.0.1",
                 insecure: bool = False, strict_e2ee: bool = True,
                 max_inflight: int | None = None, rate_per_type: float | None = None,
                 cmd_dedupe_path: str | None = None,
                 **conn_overrides):
        self._layout_filename = Path(layout).name if isinstance(layout, (str, Path)) else None
        if isinstance(layout, Path):
            layout = str(layout)
        self._layout_obj = None
        if layout is not None and not isinstance(layout, (dict, str)):
            # a carterkit.layout.Layout — bind its handles so ctrl.push()/ctrl.on() work
            self._layout_obj = layout
            layout = layout.layout
        elif isinstance(layout, str):
            with open(layout) as f:
                layout = _json.load(f)
        self.layout = layout

        source = connection
        if source is None and layout:
            source = layout.get("connection")
            if isinstance(source, dict) and not (set(source) - {"customize"}):
                source = None       # a bare customize opt-in is not a connection
        self.connection = Connection.parse(source, **conn_overrides)
        if self.connection.kind == "local":
            self.connection.host = host       # so app_url()/qr_json() tell the truth

        hub_name = (name or self.connection.hub
                    or (layout or {}).get("connection", {}).get("hub") or "hub")
        client_kw: dict = dict(strict_e2ee=strict_e2ee)
        if max_inflight is not None:
            client_kw["max_inflight"] = max_inflight
        if rate_per_type is not None:
            client_kw["rate_per_type"] = rate_per_type
        if cmd_dedupe_path is not None:
            client_kw["cmd_dedupe_path"] = cmd_dedupe_path
        self.client = CarterClient(can_route=True, can_monitor=True, **client_kw,
                                   **self.connection.client_kwargs(name=hub_name))
        self.name = hub_name

        self._init_core(layout)

        #: Per-peer hello state from the phone's control_sync_request (CAR-TER
        #: aif-xd1w8.4): peer id -> {"appVersion", "manifestHash"}. Empty until a phone joins.
        self.phones: dict[str, dict] = {}     # the phones that said hello, by relay name
        self.client._join_hooks.append(self._note_peer_hello)
        self._relay = None                     # embedded LocalRelay (kind "local")
        #: Bind address for the embedded relay: loopback by default; "0.0.0.0" lets a
        #: phone on the LAN pair (the QR already carries the LAN ip + the key).
        self.relay_host = host
        self.relay_insecure = insecure
        if state_authority:
            self.client.enable_state_authority()
        # The layout's `state.acks` opts its controls into ack'd commands — the
        # serving side of that contract is ours to honour automatically.
        if layout and isinstance(layout.get("state"), dict) and layout["state"].get("acks"):
            self.client.enable_command_acks()
        self.client.on_broadcast(self._dispatch)
        from .surfaces import LayoutSurfaces
        self.surfaces = LayoutSurfaces(self)
        if self._layout_obj is not None:
            self._layout_obj._active_hub = self

    # ─── lifecycle ───────────────────────────────────────────────────────────
    async def start(self) -> "Hub":
        self._loop = asyncio.get_running_loop()
        if self.connection.kind == "local":
            from .relay import LocalRelay, port_in_use
            # An already-listening port means a relay is running (the CLI's, another
            # script's) — join it rather than failing the way a second relay would.
            if not port_in_use(self.connection.port):
                self._relay = await LocalRelay(port=self.connection.port,
                                               key=self.connection.key,
                                               host=self.relay_host,
                                               insecure=self.relay_insecure).start()
                if self.connection.is_loopback_relay():
                    log.info(LAN_HINT)
        await self._direct_start()
        await self.client.connect()
        return self

    async def close(self) -> None:
        self._stop_timers()
        await self.surfaces.stop_live()
        await self._direct_stop()
        await self._audio_stop()
        await self.client.close()
        if self._relay is not None:
            await self._relay.stop()
            self._relay = None

    async def __aenter__(self) -> "Hub":
        return await self.start()

    async def __aexit__(self, *exc) -> bool:
        await self.close()
        return False

    def adopt_layout(self, layout: dict) -> None:
        """Adopt a layout after construction — e.g. one pulled off a paired
        device via `get-layout` — reindexing controls so push()/on()/frame_for()
        resolve against it. A layout without a ``connection`` block gets this hub's,
        so a push of it dials back here (actions reach the hub; a layout that routes
        gets ``can_route``)."""
        if layout and self.connection is not None:
            from .customize import needs_connection, with_connection
            if needs_connection(layout):
                layout = with_connection(layout, self.connection.layout_block(for_layout=layout))
        self.layout = fill_room_placeholders(layout, self.connection) if layout else layout
        if self.layout:
            self.__dict__.pop("_customize_held", None)    # re-read for the new layout id
            self.layout = self.with_overlay(self.layout)
        self._last_layout_push = None
        self._index = {ch["id"]: ch for ch in _walk_children(layout or {})
                       if ch.get("id")}

    # ─── the pairing hand-off ────────────────────────────────────────────────
    def qr_json(self, *, role: str = "controller") -> str:
        """The pairing JSON for the app (paste or QR-encode; the app scans it)."""
        return self.connection.qr_json(role=role)

    async def wait_for_device(self, timeout: float = 120.0, poll: float = 1.0) -> dict:
        """Block until another channel member appears; returns its roster entry.
        (Polls get_nodes — the pushed roster races joins.)"""
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            peer = await self._first_peer()
            if peer:
                return peer
            if asyncio.get_running_loop().time() >= deadline:
                raise HubError(f"no device joined channel '{self.connection.channel}' "
                               f"within {timeout:.0f}s")
            await asyncio.sleep(poll)

    async def _first_peer(self):
        """The phone's Studio Session socket. The roster (``get_nodes``) carries only
        id/name, so a lone non-self peer is taken as is; with several (the layout
        socket and the Studio socket of one phone), each is probed with the
        studio-only ``get-device-info`` and the first that answers wins. None when
        nothing answers."""
        res = await self.client._sock.request("get_nodes", None, timeout=5.0)
        cands = [c for c in (res or {}).get("clients", []) if c.get("name") != self.name]
        if len(cands) <= 1:
            return cands[0] if cands else None
        for c in cands:
            try:
                r = await self.client._sock.request(
                    "route_msg", {"target_id": c.get("id"), "type": "get-device-info",
                                  "payload": {}}, timeout=2.0)
            except Exception:
                continue
            if isinstance(r, dict) and r.get("ok") is not False and not r.get("error"):
                return c
        return None

    async def route(self, verb: str, payload=None, timeout: float = 10.0):
        """Routed request to the phone's Studio Session socket; returns its reply."""
        peer = await self._first_peer()
        if not peer:
            raise HubError("no device on the channel — have the phone connect first")
        return await self._routed_request(peer, verb, payload, timeout)

    async def _routed_request(self, peer, verb, payload, timeout):
        """One routed request; sealed (and the reply opened) when the pairing carries an E2EE key."""
        c = self.client
        try:
            res = await c._sock.request(
                "route_msg", {"target_id": peer.get("id"), "type": verb,
                              "payload": c._seal(payload)}, timeout=timeout)
        except asyncio.TimeoutError as e:
            if getattr(c, "_session", None) is None:
                raise
            raise E2EEMismatchError(
                f"routed '{verb}' got no reply in {timeout}s: likely E2EE mismatch (this "
                "pairing has a room key k but the device did not answer sealed; re-pair "
                "the device so both sides hold the same key)") from e
        return c._open(res) if res is not None else None

    async def push_layout(self, *, install: bool = False) -> dict:
        """Send this hub's layout to the paired device (routed apply-layout; the
        reply echoes what actually rendered). Requires a device on the channel.

        By default the phone shows the layout as the hub's linked layout (updated in
        place on every push, actions routed back here; an app without that support
        shows it in its Studio session). ``install=True`` asks the phone to keep it:
        it is written into the library like an import and later pushes with the same
        id update that file (:meth:`install`). The reply carries ``linked``,
        ``installed`` or ``updated`` (see :func:`describe_push_reply`)."""
        if not self.layout:
            raise HubError("this hub has no layout to push")
        self.__dict__.setdefault("_last_layout_push", None)
        self.__dict__.setdefault("_last_layout_reply", None)
        peer = await self._first_peer()
        if not peer:
            raise HubError("no device on the channel — have the phone connect first "
                           "(hub.qr_json() prints the pairing JSON) or wait_for_device()")
        findings = [f for f in self.validate() if f.get("severity") == "error"]
        if findings:
            raise HubError(
                f"layout has {len(findings)} error(s); nothing was sent:\n"
                + "\n".join(f"  - [{f['kind']}] {f['where']}: {f['detail']}"
                             for f in findings))
        req = dict(fill_room_placeholders(self.with_overlay(self.layout), self.connection))
        req.pop("msg_type", None)
        # Only fields the phone's app version knows (its hello's appVersion/manifestHash).
        req, dropped = filter_layout(req, self.peer_app_version, self.peer_manifest_hash)
        if dropped:
            log.info("layout push: dropped %d field(s) newer than app %s: %s", len(dropped),
                     self.peer_app_version, ", ".join(sorted(set(dropped))[:8]))
            unread = [d[len(BACKGROUND_EVENT):] for d in dropped if d.startswith(BACKGROUND_EVENT)]
            if unread:
                # Louder than a dropped field: the phone will never ask about these.
                log.warning("layout push: left out background type(s) %s so the layout still loads: "
                            "app %s does not have them, or its docs differ from this kit's "
                            "(a test build needs the kit's controldocs pinned to its own)",
                            ", ".join(unread), self.peer_app_version)
        if install:
            # Read by the app inside the apply-layout payload (CAR-TER aif-qu39o): keep it.
            req["install"] = True
            req["hub"] = self.name
        if self._last_layout_push == req:
            log.info("skipped: identical to the last push")
            return dict(self._last_layout_reply or {"ok": True, "skipped": True},
                        skipped=True)
        res = await self.route("apply-layout", req, timeout=10.0)
        if not isinstance(res, dict) or not res.get("ok"):
            reason = (res or {}).get("reason") if isinstance(res, dict) else None
            if reason == "editing":
                raise HubError("the phone is editing this layout; close the editor (Done) "
                               "and push again")
            if reason == "not-member":
                raise HubError("the phone is not on this hub's channel; scan the pairing QR again")
            raise HubError(f"device rejected the layout: "
                           f"{(res or {}).get('error') or reason or 'no reply'}")
        self._last_layout_push = _json.loads(_json.dumps(req))
        self._last_layout_reply = res
        return res

    async def install(self) -> dict:
        """Keep this hub's layout on the phone: ``push_layout(install=True)``."""
        return await self.push_layout(install=True)

    async def phone_app_version(self) -> str | None:
        """The paired phone's app version: its hello's, else a ``get-device-info`` ask
        (None when the phone says neither)."""
        ver = self.peer_app_version
        if ver:
            return ver
        try:
            info = await self.client.studio_request("get-device-info")
        except Exception:  # noqa: BLE001 — an older build may not answer; unknown
            return None
        ver = info.get("appVersion")
        return ver if isinstance(ver, str) and _is_app_version(ver) else None

    async def save_layout(self, *, base: str | None = None, file: str | None = None) -> dict:
        """Keep this hub's layout on the phone, by the route its app version supports
        (see docs/STUDIO.md, ``carterkit studio guide``): routed ``layout-save`` (reply
        with ``version``; ``base`` turns a moved file into a StudioConflict) on CAR-TER
        >= :data:`STUDIO_SAVE_MIN_APP`, else :meth:`install` through apply-layout.
        Raises (HubError, StudioError, StudioConflict) on any error reply; the return
        value always describes a confirmed save, with ``route`` naming the path taken."""
        from .client import STUDIO_SAVE_MIN_APP, StudioError
        if not self.layout:
            raise HubError("this hub has no layout to save")
        errs = [f for f in self.validate() if f.get("severity") == "error"]
        if errs:
            raise HubError(f"layout has {len(errs)} error(s); nothing was sent")
        ver = await self.phone_app_version()
        unread = background_unsupported(self.layout, ver, self.peer_manifest_hash)
        if unread:
            # A saved layout is kept whole or not at all: say why instead of sending one the app refuses.
            raise HubError(f"this phone runs CAR-TER {ver}, which cannot read background type(s) "
                           f"{', '.join(unread)}; update the app or take them out, nothing was saved")
        if ver is None or not _version_newer(STUDIO_SAVE_MIN_APP, ver):
            req = {k: v for k, v in fill_room_placeholders(self.layout, getattr(self, "connection", None)).items()
                   if k != "msg_type"}
            res = await self.client.studio_save(req, file=file, base=base,
                                                route="layout-save")
            # The app always replies with the id it saved under (a fresh one when the
            # save was kept beside the original as a copy: renamed + name). Adopt it so
            # the next save carries it. Older apps send no id: change nothing.
            if isinstance(res, dict) and isinstance(res.get("id"), str) and res["id"]:
                self.layout["id"] = res["id"]
                if isinstance(res.get("name"), str) and res["name"]:
                    self.layout["name"] = res["name"]
            return dict(res, route="layout-save")
        if base is not None:
            raise StudioError(f"save with base needs CAR-TER >= {STUDIO_SAVE_MIN_APP} "
                              f"(this phone runs {ver}); update the app")
        return dict(await self.install(), route="install")

    def validate(self) -> list:
        """Lint this hub's layout against the bundled catalog."""
        import carterkit
        if self.layout is None:
            raise HubError("no layout to validate: set hub.layout or pass one to push_layout")
        return carterkit.validate_layout(self.layout)

    def live_tab(self, id: str, title: str | None = None) -> "LiveTab":
        """Async context manager: patch a temporary tab into the layout (reusing an
        existing tab with this `id`), yield a :class:`LiveTab`, and remove it on exit
        (normal or exception). The layout change goes to the paired device when there
        is one; pushes inside go through :meth:`push` as usual."""
        return LiveTab(self, id, title)

    def _apply_ops(self, ops: list) -> None:
        from . import patch
        if self.layout is None:
            raise HubError("this hub has no layout to patch")
        self.adopt_layout(patch.apply(self.layout, ops).document)

    async def _sync_layout(self) -> None:
        try:
            await self.push_layout()
        except HubError as e:
            log.warning("live_tab: layout not pushed to a device: %s", e)

    # ─── HubCore's transport: the relay client ───────────────────────────────
    async def _hub_send(self, frame: dict) -> None:
        await self.client.broadcast_frame(frame)

    def _hub_pushed(self, ctrl: dict, value) -> None:
        self.client.set_control_state(ctrl.get("id"), value)
        self.surfaces._note_push(ctrl, value)

    #: A phone that was away sends up to a day of readings at once, some of them again.
    sensor_memory = (8192, 512)

    def _hub_routed(self, msg_type: str, fn) -> None:
        self.client.on(msg_type, self._with_sensors(fn))

    def _hub_listen(self, msg_type: str) -> None:
        if msg_type not in self.client._handlers:
            self.client.on(msg_type, self._with_sensors(lambda frame: None))

    def _hub_deck(self, children, owner):
        return self.deck_with_overlay(children, owner)

    #: Where ``hub.store`` keeps its values; default ``.carterkit/store/<layout>.json``.
    store_path = None
    #: `outside.Secrets` that fill `{{secret:name}}` in a fetch; None = no secrets
    secrets = None
    #: The package's data files (outside.PackageFiles) when a project folder is being run.
    package_files = None

    async def _hub_call(self, op: str, args: dict) -> dict:
        from . import outside
        if self.__dict__.get("_file_store") is None:
            self._file_store = outside.FileStore(self.store_path or outside.default_store_path(self.layout))
        try:
            return await outside.call(op, args, store=self._file_store, fetch_hosts=self.fetch_hosts,
                                      allow_private=True, secrets=self.secrets, files=self.package_files)
        except outside.OutsideError as e:
            raise HubError(f"{op}: {e}") from None

    async def _hub_route(self, verb: str, payload: dict, timeout: float = 10.0) -> dict:
        peer = await self._first_peer()
        if not peer:
            raise HubError("no device on the channel — have the phone connect first")
        res = await self._routed_request(peer, verb, payload, timeout)
        return res if isinstance(res, dict) else {}

    async def _hub_reserved(self, data: dict):
        if data.get("msg_type") == "customize_save":
            return await self._on_customize_save(data)
        return None

    def on_sync_request(self, fn):
        """A replica joined / reconnected (the app's `control_sync_request`). The
        frame's `dynamic` field lists the slot events the layout carries, so a
        server can `fill()` exactly the requested decks instead of everything."""
        self.client.on_sync_request(fn)
        return fn

    def _note_peer_hello(self, frame):
        """Join hook: the phone's control_sync_request is its hello. No appVersion means an
        older app: baseline 2.0 (filter), never "no filtering"."""
        if not isinstance(frame, dict):
            return
        ver = frame.get("appVersion")
        ver = ver if isinstance(ver, str) and _is_app_version(ver) else BASELINE_APP
        peer = str(frame.get("_from") or frame.get("from") or "phone")
        self.phones[peer] = {"appVersion": ver,
                            "manifestHash": frame.get("manifestHash") or None}

    @property
    def peer_app_version(self) -> str | None:
        """The oldest paired phone's app version (a push must suit every peer); None if
        no phone has said hello."""
        vers = [p["appVersion"] for p in self.phones.values()]
        oldest = None
        for v in vers:
            if oldest is None or _version_newer(oldest, v):
                oldest = v
        return oldest

    @property
    def peer_manifest_hash(self) -> str | None:
        """The manifest hash when every peer reports the same one, else None."""
        hs = {p["manifestHash"] for p in self.phones.values()}
        return hs.pop() if len(hs) == 1 else None

    # ─── passthroughs ────────────────────────────────────────────────────────
    async def broadcast(self, msg_type, data):
        await self.client.broadcast(msg_type, data)

    async def chat(self, text, **kw):
        kw.setdefault("name", self.name)
        return await self.client.chat(text, **kw)

    async def notify(self, title, body, **kw):
        return await self.client.notify(title, body, **kw)

    def on_notif_action(self, handler):
        self.client.on_notif_action(handler)

    def __repr__(self) -> str:
        n = len(self._index)
        return f"<Hub {self.name!r} {self.connection!r} {n} control(s)>"


class LiveTab:
    """A temporary tab (see :meth:`Hub.live_tab`). `.add(control)`, `.push(id, value)`,
    `.clear()`; the tab is removed when the `async with` block exits."""

    def __init__(self, hub: Hub, id: str, title: str | None = None):
        self.hub, self.id, self.title = hub, id, title or id
        self._created = False

    def _tab(self) -> dict | None:
        for t in (self.hub.layout or {}).get("tabs", []):
            if isinstance(t, dict) and t.get("id") == self.id:
                return t
        return None

    async def __aenter__(self) -> "LiveTab":
        hub = self.hub
        if hub.layout is None:
            raise HubError("this hub has no layout to add a tab to")
        if self._tab() is None:
            hub._apply_ops([{"op": "addTab", "id": self.id, "title": self.title}])
            self._created = True
            await hub._sync_layout()
        return self

    async def add(self, control) -> dict:
        d = control if isinstance(control, dict) else getattr(control, "ref", None)
        if not isinstance(d, dict):
            d = control.to_dict() if hasattr(control, "to_dict") else None
        if not isinstance(d, dict):
            raise HubError(f"can't add {control!r}: not a control dict")
        self.hub._apply_ops([{"op": "add", "parent": self.id, "control": d}])
        await self.hub._sync_layout()
        return d

    async def push(self, id, value) -> dict:
        return await self.hub.push(id, value)

    async def clear(self) -> None:
        tab = self._tab()
        ids = [c["id"] for c in (tab or {}).get("children", [])
               if isinstance(c, dict) and c.get("id")]
        if ids:
            self.hub._apply_ops([{"op": "remove", "id": i} for i in ids])
            await self.hub._sync_layout()

    async def __aexit__(self, *exc) -> bool:
        if self._created and self._tab() is not None:
            try:
                self.hub._apply_ops([{"op": "removeTab", "tab": self.id}])
            except Exception as e:     # e.g. it was the only tab
                log.warning("live_tab: could not remove tab %r: %s", self.id, e)
            else:
                await self.hub._sync_layout()
        return False
