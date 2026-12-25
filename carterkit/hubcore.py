"""The part of a hub a script talks to: drive controls, handle their actions.

``HubCore`` holds everything about a hub that does not depend on how frames travel:
which frame drives a control (``frame_for``), ``push``, ``fill``, ``push_tab``, and the
handlers registered with ``on``. Two hubs are built on it:

* :class:`carterkit.Hub` (computer): frames go through a relay or a direct link to a phone;
* :class:`carterkit.script.LinkHub` (inside the CAR-TER app, and in tests): frames go
  straight to the layout through a :class:`carterkit.script.Link`.

A script's ``async def run(hub)`` sees the same methods on both, from this one file.

Also here, mixed into both hubs: ``CoreExtras`` (``confirm``, ``pages``, ``open_sheet``,
``close_sheet``) and ``CoreSurfaces`` (``progress``, ``toast``, ``haptic``, ``log``; see
docs/hub-surfaces.md). Each is a routed message to the device; the app's replies come back
as broadcasts.
"""
from __future__ import annotations

import asyncio
import json as _json
import logging
import math
import time

from ._compat import (awaiting, cancel_task, date_of, day_number, is_awaitable, iso_utc, merged, monotonic,
                      random_hex)
from . import sensors as _sensors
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


class Feed:
    """One source on the web that a script reads again and again and shows in the layout
    (``hub.feed``). ``frame`` is what was pushed last; ``await feed.refresh()`` reads now."""

    #: A frame larger than this (bytes of JSON) is shown but not kept for the next opening.
    KEEP_BYTES = 48 * 1024

    def __init__(self, hub, url, fn, *, every, name, text, headers, empty):
        self._hub, self.url, self._fn = hub, url, fn
        self.every, self.name, self._text, self._headers = float(every), name, text, headers
        self._empty = dict(empty or {})
        self.frame = None
        self._good = None            # the last frame made from a real answer
        self._busy = None

    async def _start(self) -> None:
        kept = await self._hub.store.get("_feed:" + self.name, None)
        wait = 0.0
        if isinstance(kept, dict) and isinstance(kept.get("frame"), dict):
            self._good = kept["frame"]
            age = (await self._hub.now())["epoch"] - float(kept.get("at") or 0)
            await self._show(self._good if 0 <= age < self.every else self._stale(self._good))
            wait = self.every - age if 0 <= age < self.every else 0.0
        while True:
            if wait > 0:
                await asyncio.sleep(wait)
            wait = await self.refresh()

    async def refresh(self) -> float:
        """Read the source now and show the result. Returns the seconds until the next read.
        Two callers at once share one request."""
        if self._busy is not None:
            await self._busy.wait()
            return self.every
        self._busy = asyncio.Event()
        try:
            return await self._read()
        finally:
            busy, self._busy = self._busy, None
            busy.set()

    async def _read(self) -> float:
        retry = 60.0
        try:
            reply = await self._hub.fetch(self.url, headers=self._headers)
            if not reply.ok:
                after = reply.headers.get("retry-after")
                if after and str(after).isdigit():
                    retry = float(after)
                raise HubError("the source answered " + str(reply.status))
            values = self._fn(reply.text if self._text else reply.json())
            if is_awaitable(values):
                values = await values
            if not isinstance(values, dict):
                raise HubError("the feed function must return a dict of values")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            reason = str(e) if isinstance(e, HubError) else "the answer could not be read (" + type(e).__name__ + ")"
            await self._show(self._stale(self._good) if self._good is not None else merged(
                self._empty, {"msg_type": self.name, "status": "UNAVAILABLE", "fetched_at": None,
                              "freshness": "UNAVAILABLE · no stored reading", "failure_reason": reason}))
            return min(86400.0, max(60.0, retry))
        now = (await self._hub.now())["epoch"]
        stamp = iso_utc(now)
        frame = merged(self._empty, values, {"msg_type": self.name, "status": values.get("status") or "LIVE",
                                             "fetched_at": stamp, "freshness": "Retrieved " + stamp})
        self._good = frame
        await self._show(frame)
        if len(_json.dumps(frame)) <= self.KEEP_BYTES:
            await self._hub.store.set("_feed:" + self.name, {"at": now, "frame": frame})
        return self.every

    def _stale(self, frame: dict) -> dict:
        return merged(frame, {"status": "STALE", "freshness": "STALE · last read " + str(frame.get("fetched_at"))
                              + " · the source did not answer"})

    async def _show(self, frame: dict) -> None:
        self.frame = frame
        await self._hub._hub_send(frame)


class Files:
    """``hub.files``: the files the package ships for its script besides the Python: tables,
    word lists, templates. List them under ``[script] files`` in carter.toml; a path is the
    one in the project folder. They are read-only and text (UTF-8), at most 256 KB each::

        cities = await hub.files.json("tables/cities.json")
        words = (await hub.files.text("words.txt")).split()
    """

    def __init__(self, hub):
        self._hub = hub
        self._read = {}

    async def list(self) -> list:
        return list((await self._hub._hub_call("file.list", {})).get("files") or [])

    async def text(self, path: str) -> str:
        """The file's text. Read once; later calls get the same text without asking again."""
        if path not in self._read:
            self._read[path] = str((await self._hub._hub_call("file.read", {"path": path})).get("text") or "")
        return self._read[path]

    async def json(self, path: str):
        try:
            return _json.loads(await self.text(path))
        except ValueError:
            raise HubError("file.read: '" + str(path) + "' is not JSON")


class Data:
    """``hub.data``: the layout's own records, the ones its ``type: "local"`` sources declare.

    Lists, charts and tables of the layout read the same records, so what a script saves
    shows up in them at once, and what the person enters there a script can read::

        await hub.data.save("readings", [{"id": "r1", "fields": {"temp": 21.5}}])
        warm = await hub.data.rows("readings", {"where": {"temp": {"gt": 20}}})
        total = (await hub.data.query("readings", {"aggregate": {"op": "count"}}))["value"]

    A stage is what a local list's view takes (``where``, ``orderBy``, ``limit``,
    ``groupBy``, ``aggregate``). Errors are :class:`carterkit.localdata.LocalDataError`
    with the store's own code (``unknown-collection``, ``validation``, ``limit``...).
    """

    #: ``rows`` stops following pages after this many records.
    MAX_ROWS = 5000

    def __init__(self, hub):
        self._hub = hub

    async def _ask(self, verb: str, payload: dict) -> dict:
        from . import localdata
        try:
            reply = await self._hub._hub_route(verb, payload)
        except HubError as e:
            raise localdata.LocalDataError("no-reply", str(e))
        return localdata.unwrap(reply)

    async def describe(self) -> dict:
        """The layout's local sources: namespaces, collections, fields and record counts."""
        from . import localdata
        return await self._ask(localdata.VERB_DESCRIBE, localdata.describe_request())

    async def query(self, collection: str, stage: dict | None = None, *, namespace: str | None = None,
                    cursor: str | None = None) -> dict:
        """One reply of the store: ``rows`` (with ``cursor`` when there are more), or the
        ``value`` of an aggregate, or the groups of a ``groupBy``."""
        from . import localdata
        return await self._ask(localdata.VERB_QUERY,
                               localdata.query_request(collection, stage, namespace=namespace, cursor=cursor))

    async def rows(self, collection: str, stage: dict | None = None, *, namespace: str | None = None) -> list:
        """Every record the stage selects, across pages (at most :data:`MAX_ROWS`)."""
        from . import localdata
        out, cursor, seen = [], None, {}
        while True:
            reply = await self.query(collection, stage, namespace=namespace, cursor=cursor)
            if localdata.reply_shape(reply) != "rows" or not isinstance(reply.get("rows"), list):
                raise localdata.LocalDataError("bad-request", "rows() is for stages that give records; "
                                               "use query() for an aggregate or a groupBy", reply=reply)
            out.extend(reply["rows"])
            cursor = reply.get("cursor")
            if cursor is None or len(out) >= self.MAX_ROWS:
                return out[:self.MAX_ROWS]
            if cursor in seen:
                raise localdata.LocalDataError("bad-reply", "the store repeated a page", reply=reply)
            seen[cursor] = True

    async def save(self, collection: str, records: list, *, mode: str = "upsert", namespace: str | None = None) -> dict:
        """Add or change records. ``mode``: ``upsert`` (by id), ``insert`` (new only) or
        ``patch`` (only the fields given). Any number of records; they go 100 at a time."""
        from . import localdata
        if not isinstance(records, list):
            raise localdata.LocalDataError("bad-request", "records must be a list")
        localdata.upsert_request(collection, [], mode=mode, namespace=namespace)     # the address and mode, even for no records
        pages = localdata.page_records(records, localdata.UPSERT_PAGE)
        replies = []
        for page in pages:
            replies.append(await self._ask(localdata.VERB_UPSERT,
                                           localdata.upsert_request(collection, page, mode=mode, namespace=namespace)))
        return localdata.merge_upsert_replies(replies, [len(p) for p in pages])

    async def delete(self, collection: str, ids: list, *, namespace: str | None = None) -> int:
        """Delete the records with these ids. Returns how many were there."""
        from . import localdata
        gone = 0
        for chunk in localdata.page_records(list(ids), localdata.DELETE_PAGE):
            reply = await self._ask(localdata.VERB_DELETE, localdata.delete_request(collection, chunk, namespace=namespace))
            gone += int(reply.get("deleted") or 0)
        return gone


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
        self._sensor_handlers = {}       # phone sensor name -> [handlers]
        #: The newest reading of each phone sensor, by sensor name (`carterkit.sensors.receive` shape).
        self.readings = {}
        self._sensor_ids = {}            # what sensor handlers were given: the ids of sent records,
        self._sensor_seen = {}           # and the last readings, by sensor and moment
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
            if getattr(self, "_smart_layout", False):
                raise HubError(f'this layout may not fetch from {host}: add it to Layout(hosts=["{host}"])')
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

    #: Why the script is running: None when its layout was opened, or the reason of a background
    #: wake (``refresh``, ``daily``, ``push``, ``arrive:<place>``...) when nobody is looking.
    woken = None

    def spawn(self, coroutine):
        """Run ``coroutine`` beside the script, like ``asyncio.create_task``, but an error in it is
        reported instead of lost, and it is stopped when the layout closes."""
        async def guarded():
            try:
                await coroutine
            except asyncio.CancelledError:
                raise
            except Exception as e:
                from ._compat import format_error
                self._hub_problem("task", type(e).__name__ + ": " + str(e), format_error(e))
        task = asyncio.create_task(guarded())
        self._timers().append(task)
        return task

    # ─── waking while the layout is closed ───────────────────────────────────
    def on_wake(self, fn):
        """``@hub.on_wake``: ``fn(reason)`` when the app runs the script in the background
        while its layout is not open (``[script] wake = ["refresh"]`` in carter.toml). The
        script is started, ``run`` runs up to its first wait as always, the wake handlers run,
        and the script is stopped again: a few seconds in all, so fetch, store and notify.
        What it pushes is kept for the layout's widgets and its next opening. ``reason`` is
        ``refresh``, ``daily``, ``push``, or ``arrive:<place>`` / ``leave:<place>``. The phone
        decides when; it is not a clock.

        On a hub the same handlers run when a sleeping phone says it woke (the layout's
        ``background`` entry of type ``refresh``): push and publish what it should fetch."""
        if getattr(self, "_wake_handlers", None) is None:
            self._wake_handlers = []
        # A hub (not in the app) is told by the phone: a layout's `background` entry of type
        # `refresh` names the message the sleeping phone sends on a wake. The same handlers run.
        # Checked on every call: a live reload clears the demux (`reset_handlers`) and the handlers
        # that registered before it are gone, so the wake route must be put back.
        for entry in (self.layout or {}).get("background") or []:
            send = entry.get("send") if isinstance(entry, dict) else None
            if isinstance(send, dict) and entry.get("type") == "refresh" and isinstance(send.get("event"), str):
                fns = self._demux.setdefault(send["event"], [])
                if self._woken_by_phone not in fns:
                    self._hub_routed(send["event"], self._woken_by_phone)
                    fns.append(self._woken_by_phone)
        self._wake_handlers.append(fn)
        return fn

    async def _woken_by_phone(self, frame):
        reason = frame.get("reason") if isinstance(frame, dict) else None
        ran = await self._wake(str(reason or "refresh"))
        return {"ok": True, "handlers": ran}

    async def _wake(self, reason: str) -> int:
        ran = 0
        for fn in list(getattr(self, "_wake_handlers", None) or []):
            ran += 1
            try:
                r = fn(reason)
                if is_awaitable(r):
                    await r
            except asyncio.CancelledError:
                raise
            except Exception as e:
                from ._compat import format_error
                self._hub_problem("wake", type(e).__name__ + ": " + str(e), format_error(e))
        return ran

    # ─── time: now, every, daily ─────────────────────────────────────────────
    async def now(self) -> dict:
        """The moment and the clock on the wall of the device the script runs on:
        ``{"epoch", "offset", "year", "month", "day", "hour", "minute", "second", "weekday"}``
        (``offset``: seconds east of UTC; ``weekday``: Monday is 0)."""
        return await self._hub_call("time.now", {})

    @staticmethod
    def day_number(clock_or_year, month=None, day=None) -> int:
        """The days since 1970-01-01 of a date, or of what ``hub.now()`` returned. Subtract two to
        count the days between them; use it as the key of a history kept by day."""
        if isinstance(clock_or_year, dict):
            return day_number(clock_or_year["year"], clock_or_year["month"], clock_or_year["day"])
        return day_number(clock_or_year, month, day)

    @staticmethod
    def date_of(number: int) -> tuple:
        """``(year, month, day, weekday)`` of a day number (Monday is 0)."""
        return date_of(number)

    def on_day(self, fn):
        """``@hub.on_day``: ``fn(clock)`` when the date on the device's clock becomes another one
        while the script runs: at midnight, after the phone slept through midnight (then when it
        is next awake), or when the person changed the date or the time zone. For starting a new
        day's count. What happened while the layout was closed is for the script to work out when
        it starts (compare ``hub.day_number(await hub.now())`` with the day it stored)."""
        async def watch():
            today = self.day_number(await self.now())
            while True:
                await asyncio.sleep(30)
                clock = await self.now()
                number = self.day_number(clock)
                if number != today:
                    today = number
                    await self._timer_run(lambda: fn(clock), "hub.on_day")
        self._timers().append(asyncio.create_task(watch()))
        return fn

    def every(self, seconds: float, fn=None, *, now: bool = False):
        """``@hub.every(60)``: run ``fn()`` every that many seconds while the layout is open
        (at least 1). ``now=True`` also runs it once at the start. A run that raises is
        reported and the next one still happens; a run that takes longer than the interval
        delays the next one, it never overlaps itself."""
        seconds = float(seconds)
        if seconds < 1:
            raise HubError("hub.every: at least 1 second between runs")

        def register(f):
            async def loop():
                if now:
                    await self._timer_run(f, "hub.every")
                # Aim at fixed moments, not "the run plus the interval": a run that takes 30 ms does not
                # push every later one back, so a one-second timer never skips a second. A run that
                # overran its slot, or a phone that slept, starts again from now and does not catch up.
                due = monotonic() + seconds
                while True:
                    await asyncio.sleep(max(0.0, due - monotonic()))
                    await self._timer_run(f, "hub.every")
                    due += seconds
                    if due < monotonic():
                        due = monotonic() + seconds
            self._timers().append(asyncio.create_task(loop()))
            return f
        return register if fn is None else register(fn)

    def daily(self, at: str, fn=None):
        """``@hub.daily("07:30")``: run ``fn()`` at that time on the device's clock, each day
        the layout is open at that moment. The clock is asked again after every run, so a
        new time zone or the change to summer time is followed."""
        try:
            hour, minute = [int(part) for part in str(at).split(":")]
            if not (0 <= hour < 24 and 0 <= minute < 60):
                raise ValueError
        except ValueError:
            raise HubError("hub.daily: the time is \"HH:MM\", like \"07:30\"")

        def register(f):
            async def loop():
                while True:
                    clock = await self.now()
                    wait = ((hour - clock["hour"]) * 60 + (minute - clock["minute"])) * 60 - clock["second"]
                    if wait <= 0:
                        wait += 24 * 3600
                    # in steps: a device that slept, or a clock that was set, is noticed within a minute
                    while wait > 60:
                        await asyncio.sleep(60)
                        clock = await self.now()
                        wait = ((hour - clock["hour"]) * 60 + (minute - clock["minute"])) * 60 - clock["second"]
                        if wait <= -60:
                            wait += 24 * 3600
                    await asyncio.sleep(max(0, wait))
                    await self._timer_run(f, "hub.daily")
                    await asyncio.sleep(61)              # past the minute, so one day gets one run
            self._timers().append(asyncio.create_task(loop()))
            return f
        return register if fn is None else register(fn)

    def _timers(self) -> list:
        if getattr(self, "_timer_tasks", None) is None:
            self._timer_tasks = []
        return self._timer_tasks

    async def _timer_run(self, fn, what: str) -> None:
        try:
            r = fn()
            if is_awaitable(r):
                await r
        except asyncio.CancelledError:
            raise
        except Exception as e:
            from ._compat import format_error
            self._hub_problem("timer", what + ": " + type(e).__name__ + ": " + str(e), format_error(e))

    def _stop_timers(self) -> None:
        for task in self._timers():
            cancel_task(task)
        self._timer_tasks = []

    # ─── a source on the web, shown in the layout ────────────────────────────
    def feed(self, url: str, fn=None, *, every: float = 900, name: str = "feed", text: bool = False,
             headers: dict | None = None, empty: dict | None = None):
        """``@hub.feed("https://api.example.com/today", every=900)``: read that address every
        ``every`` seconds (at least 60) and show it. ``fn(raw)`` turns the answer (parsed JSON,
        or the text with ``text=True``) into a dict of values; the dict goes to the layout as one
        frame, so each control picks its part with ``listen=`` and a value path.

        What the person sees is never empty and never invented:

        - the values from last time are shown at once when the layout opens, also offline;
        - every frame says how fresh it is: ``status`` (``LIVE``, ``STALE``, ``UNAVAILABLE``),
          ``fetched_at`` and ``freshness`` (a sentence);
        - when the source fails, the last real values stay, marked ``STALE``; with none yet,
          ``empty`` (the values of an empty screen) is shown as ``UNAVAILABLE``;
        - a background wake (``[script] wake``) reads every feed once.

        The host must be listed in ``[script] fetch_hosts``. The feed is ``hub.feeds[name]``."""
        if float(every) < 60:
            raise HubError("hub.feed: at least 60 seconds between reads")

        def register(f):
            if getattr(self, "feeds", None) is None:
                self.feeds = {}
                self.on_wake(self._refresh_feeds)
            if name in self.feeds:
                raise HubError("hub.feed: there is already a feed named '" + name + "'; give this one name=")
            one = Feed(self, url, f, every=every, name=name, text=text, headers=headers, empty=empty)
            self.feeds[name] = one
            self._timers().append(asyncio.create_task(one._start()))
            return f
        return register if fn is None else register(fn)

    async def _refresh_feeds(self, reason=None) -> None:
        for one in list(self.feeds.values()):
            await one.refresh()

    def sensor(self, name: str, fn=None):
        """``@hub.sensor("heading")``: ``fn(reading)`` for each reading of that sensor of the
        phone the layout runs on, by its name on the sensors page (``carterkit.sensors.NAMES``).
        It is called the same way for all three routes a reading can take: the layout's
        ``ui.publisher("heading")`` while it is open, its ``ui.background("sensors.heading",
        hub=, event=)`` entry, and the device service of that name in the app. The person
        allows each of them once.

        A reading is a dict: the fields the phone sent, and always ``sensor``,
        ``device_id`` (the phone's own id), ``value`` (None when this reading has no headline),
        ``observed_at_ms``, ``values`` (the sensor's own fields) and ``route`` (``"publisher"``, ``"background"`` or ``"service"``); see
        :func:`carterkit.sensors.receive`. The same reading by two routes, or sent twice, is
        handed over once. An ``@hub.on(event)`` handler of a background entry still gets its
        message as before. A device-service reading is sent again until something answers that it
        is stored; the hub does not answer by itself (:func:`carterkit.sensors.receipt`). CAR-TER 2.0.3 and older does not name the sensor in a background
        message, so those only reach ``@hub.on(event)``.

        ``hub.readings[name]`` is the newest reading that has a value."""
        def register(f):
            layout = self.layout or {}
            wanted = [p.get("sensor") for p in layout.get("publishers") or [] if isinstance(p, dict)]
            for entry in layout.get("background") or []:
                send = entry.get("send") if isinstance(entry, dict) else None
                if isinstance(send, dict) and _sensors.of_background(entry.get("type")) == name:
                    wanted.append(name)
                    if isinstance(send.get("event"), str):
                        self._hub_listen(send["event"])
            if name not in wanted:
                log.warning("hub.sensor(%r): the layout does not publish it; add ui.publisher(%r)", name, name)
            self._sensor_handlers.setdefault(name, []).append(f)
            return f
        return register if fn is None else register(fn)

    #: How many record ids, and how many readings, are remembered so that no reading is handed to a
    #: sensor handler twice. Small here: a script in the app hears its own phone's publishers only.
    sensor_memory = (16, 16)

    def _sensor_is_new(self, reading) -> bool:
        """False when the sensor's handlers already had this reading; else it is remembered."""
        ids, seen = self._sensor_ids, self._sensor_seen
        sent = reading.get("event_id")
        if sent is not None:
            if str(sent) in ids:
                return False
            ids[str(sent)] = True
            while len(ids) > self.sensor_memory[0]:
                del ids[next(iter(ids))]
        when = _sensors.moment(reading)
        if when is not None:
            key = (reading["sensor"], when)
            for other in seen.get(key) or ():
                if _sensors.same(other, reading):
                    return False
            seen[key] = (list(seen.get(key) or ()) + [reading])[-8:]
            while len(seen) > self.sensor_memory[1]:
                del seen[next(iter(seen))]
        return True

    async def _sensor_arrived(self, frame) -> bool:
        """Hand a background or device-service frame to its sensor's handlers. One that raises is
        reported: the message's own handlers and the phone's reply do not depend on it."""
        reading = _sensors.receive(frame)
        if reading is None or reading["route"] == _sensors.PUBLISHER:
            return False
        name = reading["sensor"]
        last = self.readings.get(name)
        if reading["value"] is not None and (last is None or (reading["ts_ms"] or 0) >= (last["ts_ms"] or 0)):
            self.readings[name] = reading       # one that waited on the phone does not replace a newer one
        handlers = list(self._sensor_handlers.get(name) or [])
        if not handlers or not self._sensor_is_new(reading):
            return False
        for fn in handlers:
            try:
                r = fn(reading)
                if is_awaitable(r):
                    await r
            except asyncio.CancelledError:
                raise
            except Exception as e:
                from ._compat import format_error
                self._hub_problem("sensor", "hub.sensor " + name + ": " + type(e).__name__ + ": " + str(e),
                                  format_error(e))
        return True

    def _with_sensors(self, fn):
        """``fn`` for a routed message, followed by the sensor handlers when the message is a
        background reading. Any other message goes straight to ``fn``."""
        def handle(frame):
            if _sensors.receive(frame) is None:
                return fn(frame)

            async def both():
                try:
                    r = fn(frame)
                    return await r if is_awaitable(r) else r
                finally:
                    await self._sensor_arrived(frame)
            return both()
        return handle

    def sent_by(self, target, value=None, *, long_press: bool = False):
        """What ``target`` sends when it is used: ``(frame, routed)``. ``value`` fills every
        ``{{value}}`` in the action's payload. ``routed`` is the inner type of a routed
        action, else None. For tests, dry runs and ``carterkit run --phone --tap``."""
        ctrl = self._control(target)
        a = ctrl.get("longPressAction" if long_press else "action")
        if isinstance(a, dict) and not a.get("event") and a.get("method") == "local":
            name = ctrl.get("label") or ctrl.get("id")
            raise HubError(f"'{name}' runs in the app by itself (the app does its does=), so it sends "
                           f"nothing to layout logic")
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
        """Forget every ``on()`` broadcast demux and ``sensor()`` handler (a live reload
        re-registers the file's handlers). Routed registrations (route_msg actions and raw
        command names) stay until the same type is registered again."""
        self._demux.clear()
        self._sensor_handlers.clear()

    def on_broadcast(self, fn):
        """Raw hook: every broadcast that no `on()` demux consumed."""
        self._user_broadcast = fn
        return fn

    async def _dispatch(self, data):
        # Returns True iff a demux handler actually ran — the client's ack'd-command
        # layer gates command_ack on that, so a hub that matched nothing stays
        # silent (the raw on_broadcast hook is an observer, not a handler).
        handlers = None
        given = False
        if isinstance(data, dict):
            reserved = await self._hub_reserved(data)
            if reserved is not None:
                return reserved
            mt = data.get("msg_type") or ""
            if mt == "sensor_batch":             # one frame per tick: each reading is a whole sensor frame
                ran = False
                for reading in data.get("readings") or []:
                    if isinstance(reading, dict) and reading.get("msg_type") == "sensor":
                        ran = await self._dispatch(reading) or ran
                return ran
            handlers = self._demux.get(mt)
            reading = _sensors.receive(data)
            if reading is not None and reading["route"] == _sensors.PUBLISHER:
                name = reading["sensor"]
                self.readings[name] = reading
                mine = list(self._sensor_handlers.get(name) or [])
                if mine:
                    given = True
                    for fn in (mine if self._sensor_is_new(reading) else ()):
                        r = fn(reading)
                        if is_awaitable(r):
                            r = await r
                        self._handled_value = r
                    if not handlers:
                        return True
            elif reading is not None:
                given = await self._sensor_arrived(data)     # and on() or on_broadcast below, as always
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
        return given

    # ─── what a transport supplies ───────────────────────────────────────────
    async def _hub_send(self, frame: dict) -> None:
        """Deliver one broadcast frame to the layout."""
        raise NotImplementedError

    def _hub_pushed(self, ctrl: dict, value) -> None:
        """A value is about to be pushed to ``ctrl`` (state snapshots, surfaces)."""

    def _hub_routed(self, msg_type: str, fn) -> None:
        """Register ``fn`` for routed frames of ``msg_type``."""

    def _hub_listen(self, msg_type: str) -> None:
        """Make routed frames of ``msg_type`` arrive here even when nothing handles that type."""

    def _hub_deck(self, children, owner):
        """A deck or tab's children as they should be sent (overlays applied)."""
        return children

    async def _hub_call(self, op: str, args: dict) -> dict:
        """Ask the outside for something (``fetch``, ``store.get``...) and return its reply."""
        raise HubError(f"this hub cannot do '{op}'")

    async def _hub_route(self, verb: str, payload: dict, timeout: float = 10.0) -> dict:
        """Route one message of type ``verb`` to the device and return its reply (``{}``
        when it sent none). This carries ``confirm``, sheets, progress, toasts, haptics
        and the log."""
        raise HubError(f"this hub cannot route '{verb}'")

    async def _hub_reserved(self, data: dict):
        """Frames the hub itself consumes. Return None to let handlers see ``data``."""
        return None

    @property
    def files(self) -> Files:
        """The package's data files. See :class:`Files`."""
        if getattr(self, "_files_obj", None) is None:
            self._files_obj = Files(self)
        return self._files_obj

    @property
    def data(self) -> Data:
        """The layout's own records (its ``type: "local"`` sources). See :class:`Data`."""
        if getattr(self, "_data_obj", None) is None:
            self._data_obj = Data(self)
        return self._data_obj

    # ─── peers: the same package on other devices (carterkit.peers) ──────────
    @property
    def peers(self):
        """The other copies of this package: who is here, messages, the host."""
        if getattr(self, "_peers_obj", None) is None:
            from .peers import Peers
            self._peers_obj = Peers(self, self._hub_peer_identity())
        return self._peers_obj

    @property
    def shared(self):
        """Named values every copy of this package keeps (the newest change wins everywhere)."""
        if getattr(self, "_shared_obj", None) is None:
            from .peers import Shared
            self._shared_obj = Shared(self, self.peers)
        return self._shared_obj

    def _hub_peer_identity(self):
        """``{"id", "name", "package", "build", "version"}`` when the layout is shared, else None."""
        return None

    async def _hub_peer_out(self, to, envelope: dict) -> None:
        """Hand one message to the other copies (``to`` None) or to one of them."""

    def _peer_problem(self, text: str, trace: str = "") -> None:
        """A peer handler raised, or the pipe failed."""
        self._hub_problem("peers", text, trace)

    def _hub_problem(self, where: str, text: str, trace: str = "") -> None:
        """Something the script started in the background raised (a timer, a peer handler)."""
        log.warning("%s: %s", where, text)


# ─── confirm, paged lists, sheets ────────────────────────────────────────────

_TOKENS = ("offset", "limit", "cursor", "query", "req")


def _page_frame(items, *, offset: int, limit: int, cursor, total, query, req) -> dict:
    """The page object a paged list reads: items plus the echoes it matches on."""
    page: dict = {"items": list(items), "offset": offset, "query": query, "req": req}
    if cursor is not None:
        page["cursor"] = cursor
    if total is not None:
        page["total"] = total
    if cursor is not None:
        more = True
    elif total is not None:
        more = offset + len(page["items"]) < total
    else:
        more = len(page["items"]) >= limit
    page["more"] = bool(more)
    return page


class CoreExtras:
    """Mixin for a :class:`carterkit.hubcore.HubCore`: confirm(), pages() and sheets."""

    #: Prompts waiting for the person: prompt id -> [Event, choice].
    _prompt_waiters = None

    # ─── confirm (routed `prompt` → `prompt_reply`) ──────────────────────────
    async def confirm(self, title: str, message: str | None = None, *,
                      confirm_label: str = "OK", destructive: bool = False,
                      cancel_label: str = "Cancel", timeout_s: float = 60) -> str:
        """Ask the user to confirm something in the app's own frame; returns
        ``'confirm'``, ``'cancel'``, ``'timeout'`` or ``'busy'``. Raises
        :class:`HubError` when the app refuses the prompt outright (not this hub's
        layout, invalid request) or no device is on the channel."""
        if self._prompt_waiters is None:
            self._prompt_waiters = {}
        waiters = self._prompt_waiters
        handlers = self._demux.setdefault("prompt_reply", [])
        if self._on_prompt_reply not in handlers:
            handlers.append(self._on_prompt_reply)
        timeout_s = max(5, min(300, timeout_s))
        pid = random_hex(16)
        payload: dict = {"id": pid, "title": title[:80], "hub": self.name,
                         "from": self.name, "timeoutS": timeout_s,
                         "confirm": {"label": confirm_label,
                                     "role": "destructive" if destructive else "default"},
                         "cancel": {"label": cancel_label}}
        if message:
            payload["message"] = message
        slot = [asyncio.Event(), None]
        waiters[pid] = slot
        try:
            res = await self._hub_route("prompt", payload)
            if res.get("ok") is False:
                if res.get("reason") == "busy":
                    return "busy"
                raise HubError(f"the app refused the prompt: {res.get('reason') or 'no reason'}")
            try:
                await asyncio.wait_for(slot[0].wait(), timeout_s + 5)
            except asyncio.TimeoutError:
                return "timeout"
            return slot[1]
        finally:
            waiters.pop(pid, None)

    def _on_prompt_reply(self, data) -> None:
        slot = (self._prompt_waiters or {}).get((data or {}).get("id"))
        if slot is not None and not slot[0].is_set():
            slot[1] = data.get("choice") or "cancel"
            slot[0].set()

    # ─── list paging ─────────────────────────────────────────────────────────
    def _paged_list(self, target) -> dict:
        ctrl = None
        if isinstance(target, str) and target in self._index:
            ctrl = self._index[target]
        elif isinstance(target, str):
            for c in self._index.values():
                if isinstance(c.get("paging"), dict) and c["paging"].get("replyType") == target:
                    ctrl = c
                    break
        else:
            ctrl = self._control(target)
        if not ctrl or not isinstance(ctrl.get("paging"), dict):
            raise HubError(f"no list with `paging` matches {target!r} — give pages() a "
                           f"paged list's id or its paging.replyType")
        return ctrl

    def pages(self, target, fn=None):
        """Answer a paged list. ``target`` is the list (handle or id) or its
        ``paging.replyType``. The handler gets ``(offset, limit, cursor, query)`` and
        returns the page's items, or ``(items, next_cursor, total)``; it may be sync
        or async. The reply is broadcast as the list's ``replyType`` with the
        request's ``req``/``query`` echoed. Usable as ``@hub.pages("catalogue")``."""
        if fn is None:
            return lambda f: self.pages(target, f) or f
        ctrl = self._paged_list(target)
        paging = ctrl["paging"]
        req_action = paging.get("request") or {}
        payload = req_action.get("payload") if isinstance(req_action, dict) else None
        mt = isinstance(payload, dict) and payload.get("msg_type")
        if not mt:
            raise HubError(f"list '{ctrl.get('id')}' paging.request has no payload msg_type "
                           f"— nothing to demux on")
        keys = {tok: tok for tok in _TOKENS}           # token -> payload key
        for k, v in payload.items():
            if isinstance(v, str) and v.startswith("{{") and v.endswith("}}") \
                    and v[2:-2].strip() in _TOKENS:
                keys[v[2:-2].strip()] = k
        reply_type = paging.get("replyType")
        if not reply_type:
            raise HubError(f"list '{ctrl.get('id')}' paging has no replyType")
        reply_path = paging.get("replyPath")
        default_limit = int(paging.get("pageSize") or 50)

        async def _serve(data):
            def get(tok):
                return data.get(keys[tok])
            try:
                offset = int(get("offset") or 0)
                limit = int(get("limit") or default_limit)
            except (TypeError, ValueError):
                log.warning("page request with a non-numeric offset/limit ignored: %r", data)
                return
            cursor, query, req = get("cursor"), get("query") or "", get("req")
            try:
                res = fn(offset, limit, cursor, query)
                if is_awaitable(res):
                    res = await res
            except Exception:
                log.exception("pages handler for %r failed", ctrl.get("id"))
                return                                  # the list re-asks after 8 s
            nxt = total = None
            if isinstance(res, tuple):
                items, nxt, total = (list(res) + [None, None])[:3]
            else:
                items = res
            page = _page_frame(items or [], offset=offset, limit=limit, cursor=nxt,
                               total=total, query=query, req=req)
            frame: dict = {"req": req}
            if reply_path:
                _set_path(frame, reply_path, page)
            else:
                frame.update(page)
            await self.broadcast(reply_type, frame)

        self._demux.setdefault(mt, []).append(_serve)
        return fn

    # ─── sheet (routed `sheet` → `sheet_closed`) ─────────────────────────────
    async def _route_sheet(self, payload: dict) -> dict:
        payload.setdefault("from", self.name)
        res = await self._hub_route("sheet", payload)
        if res.get("ok") is False:
            raise HubError(f"the app refused the sheet: {res.get('reason') or 'no reason'}")
        return res

    async def open_sheet(self, group_id: str | None = None, group: dict | None = None,
                         title: str | None = None, style: str | None = None, *,
                         id: str | None = None) -> str:
        """Open a group in the app's foreground container (full screen or a large sheet).

        Give ``group_id`` (a group of the layout on screen, laid out by its ``expand``
        block) or ``group`` (a group definition of your own: ``{grid, children}``).
        ``style`` is ``"fullScreen"`` (default) or ``"sheet"``. Returns the sheet id
        (generated unless ``id`` is given; send the same ``id`` again to replace an open
        sheet's content in place). Handle the close with
        ``@hub.on("sheet_closed")`` (``{"id", "reason"}``). Raises :class:`HubError` when
        the app refuses (``not-hub``, ``invalid``, ``not-found``, ``busy``)."""
        if (group_id is None) == (group is None):
            raise HubError("open_sheet needs exactly one of group_id or group")
        if style is not None and style not in ("fullScreen", "sheet"):
            raise HubError(f"style must be 'fullScreen' or 'sheet', got {style!r}")
        sid = (id or random_hex(16))[:64]
        payload: dict = {"id": sid}
        if group_id is not None:
            payload["groupId"] = group_id
        else:
            payload["group"] = merged({"type": "group"}, group)
        if title:
            payload["title"] = title[:80]
        if style:
            payload["style"] = style
        await self._route_sheet(payload)
        return sid

    async def close_sheet(self, id: str) -> bool:
        """Close the hub's open sheet ``id``. Returns True when it was closed; the
        app answers ``not-found`` for a sheet that isn't open, which raises
        :class:`HubError`."""
        res = await self._route_sheet({"id": id, "close": True})
        return bool(res.get("closed", True))


# ─── progress, toast, haptic, live log ───────────────────────────────────────

UNITS = ("bytes", "items", "none")
SHOWS = ("sheet", "pill", "none")
STATES = ("running", "paused", "done", "failed", "cancelled")
TERMINAL = ("done", "failed", "cancelled")
STYLES = ("info", "success", "warning", "error")
HAPTICS = ("selection", "light", "medium", "heavy", "success", "warning", "error")
#: What a task result may play (the app's HubTask.haptics): the verb's profiles plus soft, rigid and none.
TASK_HAPTICS = HAPTICS + ("soft", "rigid", "none")
LEVELS = ("debug", "info", "notice", "warn", "error")

#: Hub-side coalescing: at most one progress frame per this many seconds per task (4/s).
PROGRESS_MIN_INTERVAL = 0.25
#: Log lines are batched per interval and capped per second (the app's own limit is 200/s).
LOG_BATCH_S = 0.1
LOG_LINES_PER_S = 200
LOG_QUEUE_MAX = 20000


def _err(msg):
    return HubError(msg)


def _num(v, name, *, lo=0.0, hi=None):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or math.isnan(v) or math.isinf(v):
        raise _err(f"{name} must be a finite number, got {v!r}")
    if v < lo or (hi is not None and v > hi):
        raise _err(f"{name} must be {lo}..{hi if hi is not None else 'up'}, got {v!r}")
    return v


def _text(v, name, cap):
    if not isinstance(v, str):
        raise _err(f"{name} must be a string")
    return v[:cap]


def _enum(v, name, allowed):
    if v not in allowed:
        raise _err(f"{name} must be one of {', '.join(allowed)}, got {v!r}")
    return v


def _id(v) -> str:
    if not isinstance(v, str) or not 1 <= len(v) <= 64:
        raise _err("id must be a string of 1-64 characters")
    return v


async def _maybe(fn, *a):
    r = fn(*a)
    if is_awaitable(r):
        r = await r
    return r


class Progress:
    """A running task shown by the app (pill, sheet, Island). Async context manager."""

    def __init__(self, hub, id: str, fields: dict):
        self.hub, self.id = hub, id
        self.frame: dict = {"id": id}
        self.cancelled = False            # set by progress_reply choice "cancel"
        self.dismissed = False            # set by choice "dismissed"
        self.refused: str | None = None   # "busy" when the app turned it away
        self.ended = False
        self.reply: dict | None = None
        self._cancel_cbs: list = []
        self._started = False
        self._last_sent = 0.0
        self._flush_handle = None
        self._beat = None                 # the heartbeat task
        self._merge(fields)

    @property
    def done(self):
        """The count done so far (0 until you send ``done=``)."""
        return self.frame.get("done", 0)

    @property
    def state(self) -> str:
        return self.frame.get("state", "running")

    def on_cancel(self, fn):
        """Call ``fn(task)`` (sync or async) when the person cancels."""
        self._cancel_cbs.append(fn)
        return fn

    # ─── frame building ──────────────────────────────────────────────────────
    def _merge(self, fields: dict) -> None:
        f = self.frame
        for k, v in fields.items():
            if v is None and k != "value":
                continue
            if k == "cancellable":
                if v is False:
                    f["cancel"] = False
                elif not isinstance(f.get("cancel"), dict):
                    f["cancel"] = {}
            elif k in ("ask", "cancel_label"):
                c = f.get("cancel")
                c = dict(c) if isinstance(c, dict) else {}
                c["ask" if k == "ask" else "label"] = _text(v, k, 80 if k == "ask" else 24)
                f["cancel"] = c
            elif k == "value":
                if v is None:
                    f["value"] = None
                else:
                    f["value"] = min(1.0, _num(v, "value"))
                f.pop("done", None)
            elif k in ("done", "total"):
                f[k] = _num(v, k)
                if k == "done":
                    f.pop("value", None)
            elif k == "unit":
                f["unit"] = _enum(v, "unit", UNITS)
            elif k == "state":
                f["state"] = _enum(v, "state", STATES)
            elif k == "show":
                f["show"] = _enum(v, "show", SHOWS)
            elif k == "title":
                f["title"] = _text(v, k, 80)
            elif k == "detail":
                f["detail"] = _text(v, k, 120)
            elif k == "island":
                f["island"] = bool(v)
            elif k == "eta_s":
                f["etaS"] = _num(v, "eta_s", hi=86400)
            elif k == "stale_s":
                f["staleS"] = _num(v, "stale_s", lo=5, hi=300)
            elif k == "step":
                if isinstance(v, (tuple, list)):
                    v = dict(zip(("index", "count", "label"), v))
                if not isinstance(v, dict) or "index" not in v or "count" not in v:
                    raise _err("step needs index and count")
                s = {"index": int(_num(v["index"], "step.index", lo=1)),
                     "count": int(_num(v["count"], "step.count", lo=1, hi=99))}
                if v.get("label"):
                    s["label"] = _text(v["label"], "step.label", 40)
                f["step"] = s
            elif k == "log":
                f["log"] = _id(getattr(v, "id", v))
            elif k == "hub":
                f["hub"] = _text(v, k, 40)
            else:
                raise _err(f"unknown progress field {k!r}")

    # ─── sending ─────────────────────────────────────────────────────────────
    async def start(self) -> "Progress":
        """Open the task (the first frame). ``async with`` and ``await hub.progress(...)``
        both do this."""
        if not self._started:
            self._started = True
            self.hub._surface_register(self)
            await self._send()
        return self

    def __await__(self):
        return awaiting(self.start())

    __iter__ = __await__              # how MicroPython awaits an object

    async def _send(self) -> dict:
        cancel_task(self._flush_handle)
        self._flush_handle = None
        self._last_sent = monotonic()
        res = await self.hub._route_surface("progress", dict(self.frame))
        self.reply = res
        if res.get("ok") is False:
            if res.get("reason") == "ended":
                self._finish_local()
            elif res.get("reason") == "busy":
                self.refused = "busy"
        if not self.ended and self.frame.get("state", "running") not in TERMINAL:
            self._ensure_beat()
        return res

    def _ensure_beat(self) -> None:
        if self._beat is None:
            try:
                self._beat = asyncio.create_task(self._heartbeat())
            except RuntimeError:
                pass

    async def _heartbeat(self) -> None:
        # The app marks a task stale after staleS: resend the frame at half that while idle.
        try:
            while not self.ended:
                every = float(self.frame.get("staleS", 30)) / 2
                await asyncio.sleep(max(0.01, every - (monotonic() - self._last_sent)))
                if not self.ended and monotonic() - self._last_sent >= every - 0.005:
                    try:
                        await self._send()
                    except Exception as e:
                        log.warning("progress %s heartbeat failed: %s", self.id, e)
        except asyncio.CancelledError:
            pass

    def _finish_local(self) -> None:
        self.ended = True
        cancel_task(self._beat)
        self._beat = None
        cancel_task(self._flush_handle)
        self._flush_handle = None
        self.hub._surface_forget(self)

    async def update(self, **fields) -> dict | None:
        """Merge fields (``value``/``done``/``total``/``detail``/``step``/``state``/...) and
        send. Coalesced to ``hub.progress_min_interval`` (4 frames/s): frames inside the gap
        fold into one trailing send, so the newest state is always the last one sent.
        Returns the app's reply, or ``None`` when the send was deferred."""
        if self.ended:
            return None
        self._merge(fields)
        if self.frame.get("state", "running") in TERMINAL:
            self._started = True
            self.hub._surface_register(self)
            res = await self._send()
            self._finish_local()
            return res
        if not self._started:
            await self.start()
            return self.reply
        wait = self.hub.progress_min_interval - (monotonic() - self._last_sent)
        if wait <= 0 or "state" in fields:       # a state change is never held back
            return await self._send()
        if self._flush_handle is None:
            self._flush_handle = asyncio.create_task(self._flush(wait))
        return None

    async def _flush(self, wait: float) -> None:
        await asyncio.sleep(wait)
        self._flush_handle = None
        if not self.ended:
            try:
                await self._send()
            except Exception as e:
                log.warning("progress %s send failed: %s", self.id, e)

    async def pause(self):
        return await self.update(state="paused")

    async def resume(self):
        return await self.update(state="running")

    async def _end(self, state, message, haptic):
        if message or haptic:
            result = {}
            if message:
                result["message"] = _text(message, "message", 120)
            if haptic:
                result["haptic"] = _enum(haptic, "haptic", TASK_HAPTICS)
            self.frame["result"] = result
        return await self.update(state=state)

    async def finish(self, message: str | None = None, haptic: str | None = None):
        """End as ``done`` with an optional final line and haptic (default ``success``)."""
        return await self._end("done", message, haptic)

    async def fail(self, message: str | None = None, haptic: str | None = None):
        """End as ``failed`` (default haptic ``error``)."""
        return await self._end("failed", message, haptic)

    async def cancelled_ok(self, message: str | None = None):
        """Say the task stopped after the person's Cancel: state ``cancelled``."""
        return await self._end("cancelled", message, None)

    async def __aenter__(self) -> "Progress":
        return await self.start()

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        if not self.ended:
            try:
                await (self.fail() if exc_type else self.finish())
            except Exception as e:
                log.warning("progress %s could not send its end: %s", self.id, e)
                self._finish_local()
        return False

    async def _on_cancel(self) -> None:
        self.cancelled = True
        for fn in list(self._cancel_cbs):
            await _maybe(fn, self)

class LogStream:
    """A live log console the hub appends to. Lines are batched per 100 ms and capped at
    200 lines/s on the hub side; the overflow waits in a queue, never in the app's limit."""

    def __init__(self, hub, id: str, title: str | None, progress: str | None):
        self.hub, self.id = hub, id
        self.title = _text(title, "title", 60) if title else None
        self.progress = _id(getattr(progress, "id", progress)) if progress else None
        self.closed = False
        self.skipped = 0                 # lines the app reported skipping
        self._queue: list[dict] = []
        self._lost = 0
        self._titled = False
        self._pending_clear = False
        self._task = None                # the task that sends the queue

    def _frame(self, **extra) -> dict:
        f: dict = {"id": self.id}
        if self.title and not self._titled:
            f["title"] = self.title
        if self.progress:
            f["progress"] = self.progress
        f.update(extra)
        return f

    def _enqueue(self, text: str, level: str = "info") -> None:
        if self.closed:
            return
        _enum(level, "level", LEVELS)
        if len(self._queue) >= LOG_QUEUE_MAX:
            self._queue.pop(0)
            self._lost += 1
        self._queue.append({"text": str(text), "level": level, "at": round(time.time(), 3)})
        self._ensure_task()

    def _ensure_task(self) -> None:
        if self._task is None or self._task.done():
            try:
                self._task = asyncio.create_task(self._pump())
            except RuntimeError:
                pass

    async def _pump(self) -> None:
        try:
            while self._queue and not self.closed:
                await asyncio.sleep(LOG_BATCH_S)
                await self._send_batch(int(LOG_LINES_PER_S * LOG_BATCH_S))
        except asyncio.CancelledError:
            pass
        except Exception as e:
            log.warning("log %s send failed: %s", self.id, e)

    async def _send_batch(self, limit: int | None, **extra) -> dict | None:
        lines, self._queue = (self._queue[:limit], self._queue[limit:]) if limit \
            else (self._queue, [])
        if self._lost and lines:
            lines.insert(0, {"text": f"{self._lost} lines dropped on the hub (queue full)",
                             "level": "warn"})
            self._lost = 0
        if not lines and not extra:
            return None
        frame = self._frame(**extra)
        if lines:
            frame["lines"] = lines
        res = await self.hub._route_surface("log", frame)
        self._titled = True
        if res.get("skipped"):
            self.skipped += int(res["skipped"])
        return res

    async def write(self, text: str, level: str = "info") -> None:
        """Queue one line (the shorthand for a single ``info`` line is the default level)."""
        self._enqueue(text, level)

    async def debug(self, text): await self.write(text, "debug")
    async def info(self, text): await self.write(text, "info")
    async def notice(self, text): await self.write(text, "notice")
    async def warn(self, text): await self.write(text, "warn")
    async def error(self, text): await self.write(text, "error")

    async def flush(self) -> None:
        """Send everything queued now, ignoring the pace (still in frames of 200 lines)."""
        while self._queue:
            await self._send_batch(LOG_LINES_PER_S)

    async def send_title(self) -> dict:
        """The frame that (re)announces the stream with no lines (used on reconnect)."""
        self._titled = False
        res = await self.hub._route_surface("log", self._frame())
        self._titled = True
        return res

    async def open(self) -> bool:
        """Open the console sheet now. Returns True when the app opened it (``busy``
        while the person has a container up is a return, not an error)."""
        await self.flush()
        res = await self._send_batch(None, open=True)
        return bool(res and res.get("opened"))

    async def clear(self) -> None:
        self._queue.clear()
        await self._send_batch(None, clear=True)

    async def close(self) -> None:
        """Flush, then end the stream (kept for reading, marked Ended)."""
        if self.closed:
            return
        await self.flush()
        await self._send_batch(None, close=True)
        self.closed = True
        cancel_task(self._task)
        self.hub._surface_forget(self)

    async def __aenter__(self) -> "LogStream":
        return self

    async def __aexit__(self, *exc) -> bool:
        await self.close()
        return False


class CoreSurfaces:
    """Mixin for a :class:`carterkit.hubcore.HubCore`: progress(), toast(), haptic(),
    log() and ``resend_surfaces()``."""

    #: What ``progress()`` and ``log()`` make; a computer's hub adds to them.
    _progress_class = Progress
    _log_class = LogStream
    #: The running tasks and open logs: ``{"progress": {id: Progress}, "log": {id: LogStream}}``.
    _surfaces_live = None
    #: ``on_action`` handlers of toasts, by toast id.
    _toast_actions = None

    #: Seconds between progress frames per task (4/s); the newest state always goes out.
    progress_min_interval = PROGRESS_MIN_INTERVAL

    # ─── plumbing ────────────────────────────────────────────────────────────
    async def _route_surface(self, verb: str, payload: dict) -> dict:
        """Route one surface frame to the device; returns the app's reply. Raises
        :class:`HubError` for ``not-hub`` / ``invalid`` / ``off`` and a missing device;
        ``busy``, ``ended`` and ``played: false`` come back as ordinary replies."""
        payload.setdefault("hub", self.name)
        payload.setdefault("from", self.name)
        res = await self._hub_route(verb, payload)
        if res.get("ok") is False and res.get("reason") in ("not-hub", "invalid", "off"):
            raise _err(f"the app refused the {verb}: {res['reason']}")
        return res

    def _surface_state(self) -> dict:
        st = self._surfaces_live
        if st is None:
            st = self._surfaces_live = {"progress": {}, "log": {}}
            # progress_reply / toast_reply arrive as broadcasts, like prompt_reply
            for mt, fn in (("progress_reply", self._on_progress_reply),
                           ("toast_reply", self._on_toast_reply)):
                handlers = self._demux.setdefault(mt, [])
                if fn not in handlers:
                    handlers.append(fn)
            self._install_surface_resend()
        return st

    def _surface_register(self, obj) -> None:
        kind = "progress" if isinstance(obj, Progress) else "log"
        self._surface_state()[kind][obj.id] = obj

    def _surface_forget(self, obj) -> None:
        kind = "progress" if isinstance(obj, Progress) else "log"
        self._surface_state()[kind].pop(obj.id, None)

    def _install_surface_resend(self) -> None:
        """Arrange for ``resend_surfaces()`` to run when the device comes back. Nothing to
        do here: a hub with a connection (a computer's) overrides it."""

    async def resend_surfaces(self) -> int:
        """Resend every running task's full frame and every open log stream's title (not
        its lines): the app's resume rule. A computer's hub calls it on every reconnect;
        callable by hand (e.g. when the phone reopens the layout). Returns how many were sent."""
        st = self._surfaces_live
        if not st:
            return 0
        sent = 0
        for obj in list(st["progress"].values()):
            if obj.ended or obj.dismissed:
                continue
            try:
                await obj._send()
                sent += 1
            except Exception as e:
                log.warning("could not resend progress %s: %s", obj.id, e)
        for s in list(st["log"].values()):
            if s.closed:
                continue
            try:
                await s.send_title()
                sent += 1
            except Exception as e:
                log.warning("could not resend log %s: %s", s.id, e)
        return sent

    # ─── replies from the app ────────────────────────────────────────────────
    async def _on_progress_reply(self, data) -> None:
        data = data or {}
        task = self._surface_state()["progress"].get(data.get("id"))
        if task is None:
            return
        to = data.get("to")
        if to is not None and to != self.name:
            return              # another hub's task with the same id; older apps send no `to`
        choice = data.get("choice")
        if choice == "cancel":
            await task._on_cancel()
        elif choice == "dismissed":
            task.dismissed = True
            task._finish_local()
        elif choice == "busy":
            task.refused = "busy"

    async def _on_toast_reply(self, data) -> None:
        data = data or {}
        fn = (self._toast_actions or {}).get(data.get("id"))
        if fn is not None and data.get("choice") == "action":
            await _maybe(fn, data)

    # ─── progress ────────────────────────────────────────────────────────────
    def progress(self, title: str, *, value: float | None = None, done=None, total=None,
                 unit: str = "none", detail: str | None = None, step=None,
                 cancellable: bool = False, ask: str | None = None,
                 cancel_label: str | None = None, show: str = "pill", island: bool = True,
                 eta_s=None, stale_s=30, log=None, id: str | None = None) -> Progress:
        """A task the app shows (pill, sheet, Dynamic Island). Use ``async with`` (or
        ``await``) to open it; see :class:`Progress`. ``cancellable`` shows Cancel
        (``ask`` makes the app confirm first); the person's cancel sets ``task.cancelled``
        and calls :meth:`Progress.on_cancel` handlers. Updates coalesce to 4 frames/s and a
        running task is resent on reconnect."""
        tid = _id(id) if id is not None else "task-" + random_hex(10)
        fields = dict(title=title, unit=unit, show=show, island=island, detail=detail,
                      step=step, eta_s=eta_s, stale_s=stale_s, log=log)
        if value is not None:
            fields["value"] = value
        if done is not None:
            fields["done"] = done
        if total is not None:
            fields["total"] = total
        if cancellable or ask or cancel_label:
            fields["cancellable"] = True
            fields["ask"], fields["cancel_label"] = ask, cancel_label
        fields = {k: v for k, v in fields.items() if v is not None}
        for key, default in (("unit", "none"), ("show", "pill"), ("island", True),
                             ("stale_s", 30)):
            if fields.get(key) == default:       # the app's defaults; keep the frame small
                del fields[key]
        return self._progress_class(self, tid, fields)

    # ─── toast ───────────────────────────────────────────────────────────────
    async def toast(self, title: str, message: str | None = None, *, style: str = "info",
                    duration_s=None, haptic: str | None = None, icon: str | None = None,
                    action=None, on_action=None, id: str | None = None) -> dict:
        """A short message in the app. ``action`` is ``(label, {"log": id})``,
        ``(label, {"progress": id})`` or ``(label, "reply")`` (the app then broadcasts
        ``toast_reply``, which ``on_action(frame)`` or ``@hub.on("toast_reply")`` handles).
        Returns the app's reply (``queued``, ``updated`` or ``merged``; or
        ``{"ok": False, "reason": "busy" | "background"}``)."""
        p: dict = {}
        if id:
            p["id"] = _id(id)
        p["title"] = _text(title, "title", 60)
        if message:
            p["message"] = _text(message, "message", 120)
        if style != "info":
            p["style"] = _enum(style, "style", STYLES)
        if icon:
            p["icon"] = icon
        if duration_s is not None:
            p["durationS"] = _num(duration_s, "duration_s", lo=2, hi=10)
        if haptic:
            p["haptic"] = _enum(haptic, "haptic", TASK_HAPTICS)
        if action is not None:
            label, what = action
            a: dict = {"label": _text(label, "action label", 16)}
            if what == "reply":
                a["reply"] = True
            elif isinstance(what, dict) and len(what) == 1 and next(iter(what)) in ("log", "progress"):
                a["opens"] = dict(what)
            else:
                raise _err("action is (label, {'log': id} | {'progress': id} | 'reply')")
            p["action"] = a
        if on_action is not None:
            if not p.get("action", {}).get("reply"):
                raise _err("on_action needs action=(label, 'reply')")
            if "id" not in p:
                p["id"] = "toast-" + random_hex(10)
            self._surface_state()
            if self._toast_actions is None:
                self._toast_actions = {}
            self._toast_actions[p["id"]] = on_action
        return await self._route_surface("toast", p)

    # ─── haptic ──────────────────────────────────────────────────────────────
    async def haptic(self, pattern: str) -> bool:
        """Play one haptic profile on the phone (only with the app in front). Returns
        True when it played; a coalesced, rate-limited or background haptic is False."""
        res = await self._route_surface(
            "haptic", {"pattern": _enum(pattern, "pattern", HAPTICS)})
        return bool(res.get("played"))

    # ─── log ─────────────────────────────────────────────────────────────────
    def log(self, id: str, *, title: str | None = None, progress=None) -> LogStream:
        """A live log console stream; ``progress`` links it to a task (that task's sheet
        gets Show log). Remember to pass the stream to ``progress(log=stream)`` too."""
        s = self._log_class(self, _id(id), title, progress)
        self._surface_register(s)
        return s
