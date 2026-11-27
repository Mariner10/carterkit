"""The part of a hub a script talks to: drive controls, handle their actions.

``HubCore`` holds everything about a hub that does not depend on how frames travel:
which frame drives a control (``frame_for``), ``push``, ``fill``, ``push_tab``, and the
handlers registered with ``on``. Two hubs are built on it:

* :class:`carterkit.Hub` (computer): frames go through a relay or a direct link to a phone;
* :class:`carterkit.link.LinkHub` (inside the CAR-TER app, and in tests): frames go
  straight to the layout through a :class:`carterkit.link.Link`.

A script's ``async def run(hub)`` sees the same methods on both, from this one file.
"""
from __future__ import annotations

import json as _json
import logging

from ._compat import is_awaitable, merged
from .contract import is_group

log = logging.getLogger("carterkit.hub")


class HubError(RuntimeError):
    """A driving call that cannot work — wrong binding shape, no device, etc."""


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


def _fill_value(node, value):
    """A copy of an action payload with ``{{value}}`` replaced by ``value``."""
    if isinstance(node, dict):
        out = {}
        for k in node:
            out[k] = _fill_value(node[k], value)
        return out
    if isinstance(node, list):
        return [_fill_value(x, value) for x in node]
    if isinstance(node, str) and "{{value}}" in node:
        if node == "{{value}}":
            return value
        return node.replace("{{value}}", "" if value is None else str(value))
    return node


def index_controls(layout) -> dict:
    """``{id: control}`` for every control of a layout that has an id."""
    out = {}
    for ch in _walk_children(layout or {}):
        if ch.get("id"):
            out[ch["id"]] = ch
    return out


def host_allowed(host, allowed) -> bool:
    """Is ``host`` one of ``allowed``? An entry is a host name, or ``*.example.com`` for
    every name under one."""
    host = (host or "").lower()
    for entry in allowed or ():
        entry = str(entry).lower()
        if entry.startswith("*."):
            if host.endswith(entry[1:]) and len(host) > len(entry) - 1:
                return True
        elif host == entry:
            return True
    return False


class Response:
    """What ``hub.fetch`` returns: ``status``, ``headers``, ``text``, ``ok`` and ``json()``."""

    def __init__(self, reply: dict):
        self.status = int(reply.get("status") or 0)
        self.headers = dict(reply.get("headers") or {})
        self.text = reply.get("text") or ""

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def json(self):
        return _json.loads(self.text)

    def __repr__(self) -> str:
        return f"<Response {self.status}, {len(self.text)} chars>"


class Store:
    """A small key-value store kept for the layout: ``await hub.store.get("k")``,
    ``set``, ``delete``, ``keys``. Values are anything JSON holds. On a computer it is a
    file beside the script; in the app it belongs to the installed layout."""

    def __init__(self, hub):
        self._hub = hub

    async def get(self, key: str, default=None):
        reply = await self._hub._hub_call("store.get", {"key": str(key)})
        value = reply.get("value")
        return default if value is None else value

    async def set(self, key: str, value) -> None:
        _json.dumps(value)                    # refuse what cannot be stored, here
        await self._hub._hub_call("store.set", {"key": str(key), "value": value})

    async def delete(self, key: str) -> None:
        await self._hub._hub_call("store.delete", {"key": str(key)})

    async def keys(self) -> list:
        reply = await self._hub._hub_call("store.keys", {})
        return list(reply.get("keys") or [])


class HubCore:
    """What a hub does with a layout, whatever carries its frames.

    A subclass supplies the transport by overriding the ``_hub_*`` hooks at the bottom."""

    layout = None
    _handled_value = None
    #: Hosts ``fetch`` may reach. None means any (a script on your own computer); a
    #: package script gets the list its ``carter.toml`` declares.
    fetch_hosts = None

    def _init_core(self, layout) -> None:
        self.layout = layout
        self._index = index_controls(layout)
        self._demux = {}                 # broadcast msg_type -> [handlers]
        self._user_broadcast = None
        self._last_frames = {}

    # ─── drive: script -> controls ───────────────────────────────────────────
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
            if target in self._index:
                return self._index[target]
            raise HubError(f"no control with id {target!r} in this layout")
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
        pushed = self._last_frames
        if not force and pushed.get(ctrl.get("id")) == frame:
            log.info("skipped: identical to the last push")
            return frame
        pushed[ctrl.get("id")] = _json.loads(_json.dumps(frame))
        self._hub_pushed(ctrl, value)
        await self._hub_send(frame)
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
            payload = merged(children, {"msg_type": event})
        else:
            kids = getattr(children, "children", children)
            payload = {"msg_type": event, "children": list(kids)}
        payload["children"] = self._hub_deck(payload.get("children"), g.get("id"))
        self._warn_fragment_ids(payload.get("children"), f"deck for group '{g.get('id')}'")
        await self._hub_send(payload)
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
        payload = merged(body, {"msg_type": event})
        if isinstance(payload.get("children"), list):
            payload["children"] = self._hub_deck(payload["children"], None)
        self._warn_fragment_ids(payload.get("children"), f"dynamic tab '{event}'")
        await self._hub_send(payload)
        return payload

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

    async def broadcast(self, msg_type, data):
        """Send a raw frame of ``msg_type`` to the layout."""
        frame = dict(data or {})
        frame["msg_type"] = msg_type
        await self._hub_send(frame)

    # ─── the outside: web requests and a small store ─────────────────────────
    async def fetch(self, url: str, *, method: str = "GET", headers: dict | None = None,
                    json=None, body: str | None = None, timeout: float = 10.0) -> Response:
        """One web request. ``json=`` sends a JSON body; ``body=`` sends text. Returns a
        :class:`Response`. Raises :class:`HubError` when the host is not one this script
        declared, or the request could not be made."""
        from urllib.parse import urlsplit
        parts = urlsplit(url)
        if parts.scheme not in ("https", "http"):
            raise HubError(f"fetch needs an http(s) address, not {url!r}")
        host = parts.hostname
        if self.fetch_hosts is not None and not host_allowed(host, self.fetch_hosts):
            raise HubError(f"this script may not fetch from {host}: it is not in its "
                           f"declared hosts ([script].fetch_hosts in carter.toml)")
        send = dict(headers or {})
        args = {"url": url, "method": method.upper(), "headers": send, "timeout": timeout}
        if json is not None:
            args["body"] = _json.dumps(json)
            if "Content-Type" not in send:
                send["Content-Type"] = "application/json"
        elif body is not None:
            args["body"] = str(body)
        return Response(await self._hub_call("fetch", args))

    @property
    def store(self) -> Store:
        """The layout's small key-value store (see :class:`Store`)."""
        return Store(self)

    # ─── drive: controls -> script ───────────────────────────────────────────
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
            self._hub_routed(target, fn)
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
                self._hub_routed(inner, fn)
            else:
                # Legacy custom event: dead through a relay, but arriving frames
                # would carry this type — register it, and demux broadcasts too in
                # case the layout gets fixed to send= later.
                self._hub_routed(ev, fn)
                self._demux.setdefault(ev, []).append(fn)
        return fn

    def sent_by(self, target, value=None, *, long_press: bool = False):
        """What ``target`` sends when it is used: ``(frame, routed)``. ``value`` fills every
        ``{{value}}`` in the action's payload. ``routed`` is the inner type of a routed
        action, else None. For tests, dry runs and ``carterkit run --phone --tap``."""
        ctrl = self._control(target)
        a = ctrl.get("longPressAction" if long_press else "action")
        if not isinstance(a, dict) or not a.get("event"):
            raise HubError(f"control '{ctrl.get('id')}' has no action binding — "
                           f"it never emits anything")
        payload = _fill_value(a.get("payload") or {}, value)
        if a.get("event") in ("route_msg", "route_msg_noreply"):
            inner = payload.get("payload")
            return (inner if isinstance(inner, dict) else {}), payload.get("type")
        if a.get("event") == "broadcast_request":
            return payload, None
        return payload, a.get("event")

    def reset_handlers(self) -> None:
        """Forget every ``on()`` broadcast demux (a live reload re-registers the file's
        handlers). Routed registrations (route_msg actions and raw command names) stay
        until the same type is registered again."""
        self._demux.clear()

    def on_broadcast(self, fn):
        """Raw hook: every broadcast that no `on()` demux consumed."""
        self._user_broadcast = fn
        return fn

    async def _dispatch(self, data):
        # Returns True iff a demux handler actually ran — the client's ack'd-command
        # layer gates command_ack on that, so a hub that matched nothing stays
        # silent (the raw on_broadcast hook is an observer, not a handler).
        handlers = None
        if isinstance(data, dict):
            reserved = await self._hub_reserved(data)
            if reserved is not None:
                return reserved
            handlers = self._demux.get(data.get("msg_type") or "")
        if handlers:
            for fn in handlers:
                r = fn(data)
                if is_awaitable(r):
                    r = await r
                self._handled_value = r          # what the (last) handler returned
            return True
        if self._user_broadcast is not None:
            r = self._user_broadcast(data)
            if is_awaitable(r):
                await r
        return False

    # ─── what a transport supplies ───────────────────────────────────────────
    async def _hub_send(self, frame: dict) -> None:
        """Deliver one broadcast frame to the layout."""
        raise NotImplementedError

    def _hub_pushed(self, ctrl: dict, value) -> None:
        """A value is about to be pushed to ``ctrl`` (state snapshots, surfaces)."""

    def _hub_routed(self, msg_type: str, fn) -> None:
        """Register ``fn`` for routed frames of ``msg_type``."""

    def _hub_deck(self, children, owner):
        """A deck or tab's children as they should be sent (overlays applied)."""
        return children

    async def _hub_call(self, op: str, args: dict) -> dict:
        """Ask the outside for something (``fetch``, ``store.get``...) and return its reply."""
        raise HubError(f"this hub cannot do '{op}'")

    async def _hub_route(self, verb: str, payload: dict, timeout: float = 10.0) -> dict:
        """Route one message of type ``verb`` to the device and return its reply (``{}``
        when it sent none). This carries ``confirm``, sheets, progress, toasts, haptics
        and the log (:mod:`carterkit.hubcore_extras`, :mod:`carterkit.hubcore_surfaces`)."""
        raise HubError(f"this hub cannot route '{verb}'")

    async def _hub_reserved(self, data: dict):
        """Frames the hub itself consumes. Return None to let handlers see ``data``."""
        return None
