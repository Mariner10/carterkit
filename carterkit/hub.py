"""Hub — drive the layout you just built, through the layout itself.

A layout already declares every control's wire contract: what each display control
listens for (`sync`: filter + valuePath) and what each interactive control emits
(`action`: broadcast_request + msg_type). Hub inverts those bindings at runtime, so
the same object that authored the UI also drives it — no hand-written frames, no
msg_type strings duplicated between the layout and the server:

    from carterkit import Layout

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
import json as _json
from pathlib import Path

import logging

from .client import CarterClient
from .connection import Connection
from .contract import is_group
from .hub_extras import HubExtras
from .hub_surfaces import HubSurfaces
from .history import HubHistory
from .audio import HubAudio
from .direct import HubDirect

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


class HubError(RuntimeError):
    """A driving call that cannot work — wrong binding shape, no device, etc."""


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


def _set_path(frame: dict, dotted: str, value) -> None:
    parts = dotted.split(".")
    cur = frame
    for p in parts[:-1]:
        nxt = cur.get(p)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[p] = nxt
        cur = nxt
    cur[parts[-1]] = value


def _walk_children(layout: dict):
    """Every control in the layout, recursing through groups, container pages
    (carousel/flipCard/accordion `panels`), and canvas-hosted controls — the same
    nesting the app's own sync collection walks, so a nested control is as
    pushable/handleable as a top-level one."""
    from .sections import inline_view
    layout = inline_view(layout)          # a sectioned (v2) document's facets fold on

    def walk(children):
        for ch in children or []:
            if not isinstance(ch, dict):
                continue
            yield ch
            # `is_group` also accepts the implicit shape (children, no `type`) that an
            # older app's layout echo emits — otherwise a nested control would never be
            # indexed, and `push()`/`on()` would not find it.
            if is_group(ch):
                yield from walk(ch.get("children"))
            for panel in ch.get("panels") or []:
                if isinstance(panel, dict):
                    yield from walk(panel.get("children"))
            popup = ch.get("longPressGroup")
            if isinstance(popup, dict):
                yield from walk(popup.get("children"))
            cfg = ch.get("canvasConfig")
            if isinstance(cfg, dict):
                for item in cfg.get("items") or []:
                    if isinstance(item, dict) and isinstance(item.get("control"), dict):
                        yield item["control"]
    for tab in layout.get("tabs", []):
        yield from walk(tab.get("children"))


from .peer_caps import BASELINE_APP, filter_layout  # noqa: E402
from .validate import _is_app_version, _version_newer  # noqa: E402


class Hub(HubExtras, HubSurfaces, HubHistory, HubDirect, HubAudio):
    """The driving side of a layout: push values into syncs, handle actions.

    ``layout`` may be a :class:`carterkit.Layout`, a layout dict, or a path to a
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
            # a carterkit.Layout — bind its handles so ctrl.push()/ctrl.on() work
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

        self._index: dict[str, dict] = {}
        if layout:
            for ch in _walk_children(layout):
                if ch.get("id"):
                    self._index[ch["id"]] = ch

        self._demux: dict[str, list] = {}      # broadcast msg_type -> [handlers]
        #: Per-peer hello state from the phone's control_sync_request (CAR-TER
        #: aif-xd1w8.4): peer id -> {"appVersion", "manifestHash"}. Empty until a phone joins.
        self.peers: dict[str, dict] = {}
        self.client._join_hooks.append(self._note_peer_hello)
        self._user_broadcast = None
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
        return await self.client._sock.request(
            "route_msg", {"target_id": peer.get("id"), "type": verb,
                          "payload": payload}, timeout=timeout)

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
        if ver is None or not _version_newer(STUDIO_SAVE_MIN_APP, ver):
            req = {k: v for k, v in fill_room_placeholders(self.layout, getattr(self, "connection", None)).items()
                   if k != "msg_type"}
            res = await self.client.studio_save(req, file=file, base=base,
                                                route="layout-save")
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

    # ─── drive: server -> controls ───────────────────────────────────────────
    def _control(self, target) -> dict:
        if isinstance(target, dict):
            return target
        d = getattr(target, "ref", None)
        if isinstance(d, dict):
            return d
        h = getattr(target, "control", None)          # GroupHandle → its Control
        hr = getattr(h, "ref", None)
        if isinstance(hr, dict):
            return hr
        if isinstance(target, str):
            try:
                return self._index[target]
            except KeyError:
                raise HubError(f"no control with id {target!r} in this layout") from None
        raise HubError(f"can't resolve {target!r} to a control")

    def frame_for(self, target, value) -> dict:
        """The broadcast frame that drives `target`'s sync binding — exposed for
        tests and dry runs; `push` sends it."""
        ctrl = self._control(target)
        syncs = [s for s in ctrl.get("sync") or [] if isinstance(s, dict)]
        broadcasts = [s for s in syncs if s.get("event", "broadcast") == "broadcast"]
        if not broadcasts:
            if syncs:
                raise HubError(
                    f"control '{ctrl.get('id')}' only listens on routed event(s) "
                    f"{[s.get('event') for s in syncs]!r} — Hub.push drives broadcast "
                    f"syncs; route those frames yourself via hub.client")
            raise HubError(f"control '{ctrl.get('id')}' has no sync binding — "
                           f"nothing listens for a pushed value")
        s = broadcasts[0]
        frame = dict(s.get("filter") or {})
        path = s.get("valuePath")
        if path:
            _set_path(frame, path, value)
        elif isinstance(value, dict):
            frame.update(value)
        else:
            raise HubError(
                f"control '{ctrl.get('id')}' has no valuePath (it takes the whole "
                f"payload) — push a dict for it")
        return frame

    async def push(self, target, value, *, force: bool = False) -> dict:
        """Drive a control: broadcast the frame its sync binding listens for.
        `target` is a Control handle or an id string. Returns the sent frame. A frame
        equal to the last push is skipped unless ``force=True``: the hub answering a
        control the phone changed (a refused or clamped value) must resend its own."""
        ctrl = self._control(target)
        frame = self.frame_for(ctrl, value)
        pushed = self.__dict__.setdefault("_last_frames", {})
        if not force and pushed.get(ctrl.get("id")) == frame:
            log.info("skipped: identical to the last push")
            return frame
        pushed[ctrl.get("id")] = _json.loads(_json.dumps(frame))
        self.client.set_control_state(ctrl.get("id"), value)
        self.surfaces._note_push(ctrl, value)
        await self.client.broadcast_frame(frame)
        return frame

    async def fill(self, group, children) -> dict:
        """Replace a dynamic group's children live. `group` is a group handle or id
        (must carry `dynamic="event"`); `children` is a Fragment, a children list,
        or a prebuilt `{msg_type, children}` payload."""
        g = self._control(group)
        event = g.get("dynamic")
        if not event:
            raise HubError(f"group '{g.get('id')}' has no dynamic= event — only "
                           f"dynamic groups take runtime children")
        if isinstance(children, dict) and "children" in children:
            payload = {**children, "msg_type": event}
        else:
            kids = getattr(children, "children", children)
            payload = {"msg_type": event, "children": list(kids)}
        payload["children"] = self.deck_with_overlay(payload.get("children"), g.get("id"))
        self._warn_fragment_ids(payload.get("children"), f"deck for group '{g.get('id')}'")
        await self.client.broadcast_frame(payload)
        return payload

    async def push_tab(self, event: str, tab) -> dict:
        """Inject (or replace) a runtime tab: `event` must be registered with
        `Layout.dynamic_tab(event)`; `tab` is a tab dict ({title, icon, grid, children})
        or a handle with `.to_dict()`. Broadcasts the tab with `msg_type=event`."""
        from .dynamic import dynamic_tab_events
        if event not in dynamic_tab_events(self.layout or {}):
            raise HubError(f"'{event}' is not a dynamicTabs event of this layout — "
                           f"register it with Layout.dynamic_tab('{event}')")
        body = tab.to_dict() if hasattr(tab, "to_dict") else dict(tab)
        payload = {**body, "msg_type": event}
        if isinstance(payload.get("children"), list):
            payload["children"] = self.deck_with_overlay(payload["children"], None)
        self._warn_fragment_ids(payload.get("children"), f"dynamic tab '{event}'")
        await self.client.broadcast_frame(payload)
        return payload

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

    def _warn_fragment_ids(self, children, what: str) -> None:
        """Warn (never raise: older apps still accept it) when a deck or dynamic tab has
        an empty, duplicate or layout-colliding id — CAR-TER 1.3+ drops the whole
        fragment, so it would never render there (carter-1o0 / carter-mmpe)."""
        from .dynamic import fragment_id_findings
        found = fragment_id_findings(children, self.layout or {}, what)
        if found:
            log.warning("%s: CAR-TER 1.3+ drops it (%d id problem%s): %s", what, len(found),
                        "" if len(found) == 1 else "s",
                        "; ".join(f"{f['where']}: {f['detail']}" for f in found[:5]))

    # ─── drive: controls -> server ───────────────────────────────────────────
    def on(self, target, fn=None):
        """Handle a control's action (or a raw command name). Derives the demux
        from the control's action binding: broadcast_request actions match on their
        payload msg_type; routed actions register the inner routed type. Usable as
        a decorator: ``@hub.on(button)``. Handlers get the (decrypted) payload dict
        and may be sync or async."""
        if fn is None:
            return lambda f: self.on(target, f) or f
        if isinstance(target, str) and target not in self._index:
            # A raw command name: demux broadcasts on msg_type AND accept it as a
            # routed frame type, so the handler works whichever transport the
            # layout (or a legacy layout) uses.
            self._demux.setdefault(target, []).append(fn)
            self.client.on(target, fn)
            return fn
        ctrl = self._control(target)
        events = []
        for akey in ("action", "longPressAction"):
            a = ctrl.get(akey)
            if isinstance(a, dict) and a.get("event"):
                events.append(a)
        if not events:
            raise HubError(f"control '{ctrl.get('id')}' has no action binding — "
                           f"it never emits anything to handle")
        for a in events:
            ev, payload = a.get("event"), a.get("payload")
            if ev == "broadcast_request":
                mt = isinstance(payload, dict) and payload.get("msg_type")
                if not mt:
                    raise HubError(
                        f"control '{ctrl.get('id')}' broadcasts without a payload "
                        f"msg_type — nothing to demux on (author it with send=)")
                self._demux.setdefault(mt, []).append(fn)
            elif ev in ("route_msg", "route_msg_noreply"):
                inner = isinstance(payload, dict) and payload.get("type")
                if not inner:
                    raise HubError(f"control '{ctrl.get('id')}' routes without an "
                                   f"inner type — nothing to register")
                self.client.on(inner, fn)
            else:
                # Legacy custom event: dead through a relay, but arriving frames
                # would carry this type — register it, and demux broadcasts too in
                # case the layout gets fixed to send= later.
                self.client.on(ev, fn)
                self._demux.setdefault(ev, []).append(fn)
        return fn

    def reset_handlers(self) -> None:
        """Forget every ``on()`` broadcast demux (a live reload re-registers the file's
        handlers). Routed registrations (``client.on`` for route_msg actions and raw command
        names) stay until the same type is registered again."""
        self._demux.clear()

    def on_broadcast(self, fn):
        """Raw hook: every broadcast that no `on()` demux consumed."""
        self._user_broadcast = fn
        return fn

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
        self.peers[peer] = {"appVersion": ver,
                            "manifestHash": frame.get("manifestHash") or None}

    @property
    def peer_app_version(self) -> str | None:
        """The oldest paired phone's app version (a push must suit every peer); None if
        no phone has said hello."""
        vers = [p["appVersion"] for p in self.peers.values()]
        oldest = None
        for v in vers:
            if oldest is None or _version_newer(oldest, v):
                oldest = v
        return oldest

    @property
    def peer_manifest_hash(self) -> str | None:
        """The manifest hash when every peer reports the same one, else None."""
        hs = {p["manifestHash"] for p in self.peers.values()}
        return hs.pop() if len(hs) == 1 else None

    async def _dispatch(self, data):
        # Returns True iff a demux handler actually ran — the client's ack'd-command
        # layer gates command_ack on that, so a hub that matched nothing stays
        # silent (the raw on_broadcast hook is an observer, not a handler).
        handlers = None
        if isinstance(data, dict) and data.get("msg_type") == "customize_save":
            return await self._on_customize_save(data)
        if isinstance(data, dict):
            handlers = self._demux.get(data.get("msg_type") or "")
        if handlers:
            for fn in handlers:
                r = fn(data)
                if asyncio.iscoroutine(r):
                    await r
            return True
        if self._user_broadcast is not None:
            r = self._user_broadcast(data)
            if asyncio.iscoroutine(r):
                await r
        return False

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
