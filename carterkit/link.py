"""A hub with no network: the script and the layout are in the same place.

Inside the CAR-TER app a package's script runs next to the layout it drives. There is no
relay and no socket. Everything the script does goes through a **link**: one object with a
``post(message)`` method, and one way back, ``LinkHub.handle(message)``. Messages are plain
dicts, so the same exchange works as function calls from Swift, as JSON lines on a pipe
(``carterkit run --phone``) or as a list in a test.

From the script to the outside (``link.post``):

=========  ==========================================================================
``t``      rest of the message
=========  ==========================================================================
layout     ``layout``: the layout document the script drives
frame      ``frame``: one frame for the layout, exactly what a relay would carry
notify     ``title``, ``body``, ``options``
call       ``id``, ``op`` (``fetch``, ``store.get``, ``store.set``, ...), ``args``
result     ``id``, ``value``: what a handler returned for an event that had an ``id``
log        ``level``, ``name``, ``text``
error      ``where``, ``text``, ``trace``
done       the script's ``run`` returned
=========  ==========================================================================

From the outside to the script (``hub.handle``):

=========  ==========================================================================
``t``      rest of the message
=========  ==========================================================================
event      ``frame``: what a control sent; ``routed`` when it was a routed message;
           ``id`` when the sender wants the handler's return value
reply      ``id`` and ``result`` (or ``error``): the answer to a ``call``
=========  ==========================================================================

:class:`LinkHub` has the same ``push``, ``on``, ``fill``, ``fetch`` and ``store`` as
:class:`carterkit.Hub`; both get them from :mod:`carterkit.hubcore`.
"""
from __future__ import annotations

import asyncio

from ._compat import format_error, is_awaitable
from .hubcore import HubCore, HubError


class Link:
    """The outside, as a script's hub sees it. Subclass and implement :meth:`post`."""

    def post(self, message: dict) -> None:
        raise NotImplementedError


class RecordingLink(Link):
    """A link that keeps what was posted and answers calls from a table: for tests and
    dry runs. ``answers`` maps an op (``"fetch"``) to a reply dict or a function of the
    args. The store ops work out of the box, kept in ``stored``."""

    def __init__(self, answers: dict | None = None):
        self.posted = []
        self.answers = dict(answers or {})
        self.stored = {}
        self.hub = None

    def post(self, message: dict) -> None:
        self.posted.append(message)
        if message.get("t") == "call" and self.hub is not None:
            asyncio.create_task(self.hub.handle(self._answer(message)))

    def _answer(self, call: dict) -> dict:
        op, args = call.get("op"), call.get("args") or {}
        try:
            if op in self.answers:
                a = self.answers[op]
                result = a(args) if callable(a) else a
            elif op == "store.get":
                result = {"value": self.stored.get(args.get("key"))}
            elif op == "store.set":
                self.stored[args.get("key")] = args.get("value")
                result = {}
            elif op == "store.delete":
                self.stored.pop(args.get("key"), None)
                result = {}
            elif op == "store.keys":
                result = {"keys": sorted(self.stored)}
            else:
                return {"t": "reply", "id": call.get("id"), "error": "no answer for " + str(op)}
        except Exception as e:
            return {"t": "reply", "id": call.get("id"), "error": str(e)}
        return {"t": "reply", "id": call.get("id"), "result": result}

    def of(self, t: str) -> list:
        """Every posted message of one kind."""
        return [m for m in self.posted if m.get("t") == t]

    def frames(self, msg_type: str | None = None) -> list:
        """The frames sent to the layout, optionally only one ``msg_type``."""
        out = [m["frame"] for m in self.of("frame")]
        return [f for f in out if msg_type is None or f.get("msg_type") == msg_type]


class LinkHub(HubCore):
    """The hub a script gets when it runs beside its layout.

    ``layout`` is a :class:`carterkit.Layout` or a layout dict; ``link`` is the outside.
    ``fetch_hosts`` is the list of hosts the script declared (None: any)."""

    def __init__(self, layout, link: Link, *, name: str = "script", fetch_hosts=None):
        self._layout_obj = None
        if layout is not None and not isinstance(layout, dict):
            self._layout_obj = layout           # a carterkit.Layout: bind its handles
            layout = layout.layout
        self._init_core(layout)
        self.link = link
        self.name = name
        self.fetch_hosts = None if fetch_hosts is None else list(fetch_hosts)
        self._routed = {}
        self._calls = {}
        self._next_call = 0
        if hasattr(link, "hub"):
            link.hub = self                     # a link that answers calls needs the way back
        if self._layout_obj is not None:
            self._layout_obj._active_hub = self

    # ─── same shape as Hub, so `async with` code runs unchanged ──────────────
    async def start(self) -> "LinkHub":
        return self

    async def close(self) -> None:
        if self._layout_obj is not None and getattr(self._layout_obj, "_active_hub", None) is self:
            self._layout_obj._active_hub = None

    async def __aenter__(self) -> "LinkHub":
        return self

    async def __aexit__(self, *exc) -> bool:
        await self.close()
        return False

    def validate(self) -> list:
        """Lint this hub's layout against the control vocabulary."""
        import carterkit
        if self.layout is None:
            raise HubError("no layout to validate")
        return carterkit.validate_layout(self.layout)

    # ─── out ─────────────────────────────────────────────────────────────────
    async def _hub_send(self, frame: dict) -> None:
        self.link.post({"t": "frame", "frame": frame})

    def _hub_routed(self, msg_type: str, fn) -> None:
        self._routed[msg_type] = fn

    async def _hub_call(self, op: str, args: dict) -> dict:
        self._next_call += 1
        call_id = self._next_call
        slot = [asyncio.Event(), None]
        self._calls[call_id] = slot
        self.link.post({"t": "call", "id": call_id, "op": op, "args": args})
        try:
            await slot[0].wait()
        finally:
            self._calls.pop(call_id, None)
        reply = slot[1] or {}
        if reply.get("error"):
            raise HubError(f"{op}: {reply['error']}")
        result = reply.get("result")
        return result if isinstance(result, dict) else {}

    async def notify(self, title, body, **options):
        """Show a notification for this layout. The person must have allowed it."""
        self.link.post({"t": "notify", "title": str(title), "body": str(body), "options": options})
        return {"ok": True}

    # ─── in ──────────────────────────────────────────────────────────────────
    async def handle(self, message: dict) -> None:
        """Take one message from the outside. A handler that raises is reported with an
        ``error`` message; the script keeps running."""
        t = message.get("t")
        if t == "reply":
            slot = self._calls.get(message.get("id"))
            if slot is not None:
                slot[1] = message
                slot[0].set()
            return
        if t != "event":
            return
        frame = message.get("frame")
        if not isinstance(frame, dict):
            frame = {}
        try:
            value = None
            fn = self._routed.get(message.get("routed") or "")
            if fn is not None:
                value = fn(frame)
                if is_awaitable(value):
                    value = await value
            else:
                await self._dispatch(frame)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.link.post({"t": "error", "where": "handler", "text": type(e).__name__ + ": " + str(e),
                            "trace": format_error(e)})
            return
        if message.get("id") is not None:
            self.link.post({"t": "result", "id": message["id"], "value": value})

    def __repr__(self) -> str:
        return f"<LinkHub {self.name!r} {len(self._index)} control(s)>"
