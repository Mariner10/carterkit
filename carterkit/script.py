"""A script that runs beside its layout, and the hub it gets.

A script is the same file ``carterkit new`` writes: optionally a ``Layout`` block, and an
``async def run(hub)`` with handlers and loops::

    from carterkit.layout import Layout

    with Layout("Counter", cols=4, rows=3) as ui:
        count = ui.label("count", listen="count")
        more = ui.button("more", label="+1", send="more")

    async def run(hub):
        n = await hub.store.get("n", 0)

        @more.on
        async def _(frame):
            nonlocal n
            n += 1
            await hub.store.set("n", n)
            await count.push(str(n))

        await count.push(str(n))

A package may instead carry the layout as ``layout.json``; then the script has only
``run(hub)`` and names controls by id (``await hub.push("count", "3")``).

:class:`Session` loads the source, makes a :class:`carterkit.script.LinkHub` over a link and
runs ``run(hub)``. The same class runs in the CAR-TER app, under ``carterkit run --phone``
and in tests.

The link
--------

A hub with no network: the script and the layout are in the same place.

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
peer       ``to`` (an id, or None for every other copy), ``data``: one message for the
           other copies of this package (:mod:`carterkit.peers`)
call       ``id``, ``op``, ``args``. Ops: ``fetch``, ``store.get``, ``store.set``,
           ``store.delete``, ``store.keys``, ``file.read`` (args ``path``; result ``text``),
           ``file.list`` (result ``files``), ``time.now`` (result: ``epoch``, ``offset`` and the
           local ``year`` ``month`` ``day`` ``hour`` ``minute`` ``second`` ``weekday``), and ``route`` (args ``type``, ``payload``):
           hand one routed message to the app, as a relay would (``prompt``, ``sheet``,
           ``progress``, ``toast``, ``haptic``, ``log``); the reply's ``result`` is the
           app's answer to it, for example ``{"ok": true}``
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
           ``id`` when the sender wants the handler's return value. The app's own
           broadcasts arrive the same way (``prompt_reply``, ``progress_reply``,
           ``toast_reply``, ``sheet_closed``)
reply      ``id`` and ``result`` (or ``error``): the answer to a ``call``
peer       ``from`` (the sender's id, vouched for by the outside), ``data``
wake       ``reason`` (``refresh``), ``id``: the script was started in the background; its
           ``on_wake`` handlers run and a ``result`` with ``{"handlers": n}`` follows
peers      ``identity``: this copy's ``{"id", "name", "package", "build", "version"}``
           once the layout is shared, or None when it no longer is
=========  ==========================================================================

:class:`LinkHub` has the same ``push``, ``on``, ``fill``, ``fetch`` and ``store`` as
:class:`carterkit.Hub`; both get them from :mod:`carterkit.hubcore`. It also has the same
``confirm``, ``pages``, ``open_sheet`` / ``close_sheet``, ``progress``, ``toast``,
``haptic`` and ``log``, from the same module.
"""
from __future__ import annotations

import asyncio

from ._compat import format_error, is_awaitable
from .hubcore import CoreExtras, CoreSurfaces, HubCore, HubError


#: The address in a layout's ``connection`` that means "this layout's hub is the script in its own
#: package". ``carterkit build`` writes it; the CAR-TER app runs the script instead of dialing. An app
#: without scripts dials its own loopback and finds nothing.
APP_URL = "ws://127.0.0.1/carter-script"


def app_connection(name: str = "CAR-TER") -> dict:
    """The ``connection`` block of a layout that is driven by its package's script."""
    return {"url": APP_URL, "identity": {"name": name, "channel": "script", "role": "controller"}}


class Link:
    """The outside, as a script's hub sees it. Subclass and implement :meth:`post`."""

    def post(self, message: dict) -> None:
        raise NotImplementedError


def prompt_answer(args: dict, reply: dict, answer):
    """The ``prompt_reply`` frame a stand-in for the app sends after a ``route`` call, or
    None: the call was not a ``prompt``, the prompt was refused, or ``answer`` is None.
    ``answer`` is the choice the person makes (``"confirm"``, ``"cancel"``)."""
    if args.get("type") != "prompt" or answer is None or (reply or {}).get("ok") is False:
        return None
    return {"msg_type": "prompt_reply", "id": (args.get("payload") or {}).get("id"), "choice": answer}


class RecordingLink(Link):
    """A link that keeps what was posted and answers calls from a table: for tests and
    dry runs. ``answers`` maps an op (``"fetch"``, ``"route"``) to a reply dict or a
    function of the args. The store ops work out of the box, kept in ``stored``. So does
    ``route``: every routed message is accepted with ``{"ok": True}``, and a ``confirm``
    prompt is then answered with ``answer`` (None: nobody answers).

    An error the script reports (a handler, ``run``, a timer or a task raised) fails the test, so a test
    cannot pass over a broken script: it is kept in ``failures`` and raised as :class:`ScriptError` by the
    next ``Session.handle``, by ``Session.stop`` and when the test reads ``frames``, ``routed`` or ``of``. The
    script itself goes on (a timer still ticks). ``errors=True`` keeps them as ``{"t": "error"}`` messages
    instead, for a test about the error itself."""

    def __init__(self, answers: dict | None = None, *, answer="confirm", errors: bool = False):
        for op in ("confirm", "prompt"):
            if op in (answers or {}):
                raise ValueError(f'answers has no "{op}": answer a confirm with RecordingLink(answer="cancel") '
                                 '(or set link.answer before the tap)')
        self.posted = []
        self.answers = dict(answers or {})
        self.answer = answer
        self.errors = errors
        self.failures = []
        self.stored = {}
        self.files = {}                          # path -> text: what hub.files reads
        self.hub = None
        self._tasks = set()

    def post(self, message: dict) -> None:
        self.posted.append(message)
        if message.get("t") == "error" and not self.errors:
            self.failures.append(message)
        if message.get("t") == "call" and self.hub is not None:
            task = asyncio.create_task(self._reply(message))     # needs a running loop
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard) if hasattr(task, "add_done_callback") else None

    async def _reply(self, call: dict) -> None:
        reply = self._answer(call)
        await self.hub.handle(reply)
        if call.get("op") == "route":
            frame = prompt_answer(call.get("args") or {}, reply.get("result"), self.answer)
            if frame is not None:
                await self.hub.handle({"t": "event", "frame": frame})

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
            elif op == "time.now":
                from .outside import clock        # a test sets answers["time.now"] to choose the moment
                result = clock()
            elif op == "file.list":
                result = {"files": sorted(self.files)}
            elif op == "file.read":
                if args.get("path") not in self.files:
                    return {"t": "reply", "id": call.get("id"), "error": "no file '%s' in the package" % args.get("path")}
                result = {"text": self.files[args.get("path")]}
            elif op == "route":
                result = {"ok": True}
            else:
                return {"t": "reply", "id": call.get("id"), "error": "no answer for " + str(op)}
        except Exception as e:
            return {"t": "reply", "id": call.get("id"), "error": str(e)}
        return {"t": "reply", "id": call.get("id"), "result": result}

    def fail_if_failed(self) -> None:
        """Raise the script's first error, unless this link keeps errors (``errors=True``)."""
        if self.failures and not self.errors:
            m = self.failures[0]
            more = f" (and {len(self.failures) - 1} more)" if len(self.failures) > 1 else ""
            raise ScriptError(f"{m.get('where')}: {m.get('text')}{more}\n{m.get('trace') or ''}")

    def of(self, t: str) -> list:
        """Every posted message of one kind."""
        if t != "error":
            self.fail_if_failed()
        return [m for m in self.posted if m.get("t") == t]

    def frames(self, msg_type: str | None = None) -> list:
        """The frames sent to the layout, optionally only one ``msg_type``."""
        out = [m["frame"] for m in self.of("frame")]
        return [f for f in out if msg_type is None or f.get("msg_type") == msg_type]

    def routed(self, kind: str) -> list:
        """The payloads of routed messages of one ``type`` (``prompt``, ``toast``...)."""
        return [m["args"]["payload"] for m in self.of("call")
                if m.get("op") == "route" and m["args"].get("type") == kind]


class LinkHub(CoreExtras, CoreSurfaces, HubCore):
    """The hub a script gets when it runs beside its layout.

    ``layout`` is a :class:`carterkit.layout.Layout` or a layout dict; ``link`` is the outside.
    ``fetch_hosts`` is the list of hosts the script declared (None: any)."""

    def __init__(self, layout, link: Link, *, name: str = "script", fetch_hosts=None, peers=None, woken=None):
        self._peer_identity = peers
        self.woken = woken
        self._layout_obj = None
        if layout is not None and not isinstance(layout, dict):
            self._layout_obj = layout           # a carterkit.layout.Layout: bind its handles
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
        self._stop_timers()
        if getattr(self, "_peers_obj", None) is not None:
            await self._peers_obj.close()
        for slot in list(self._calls.values()):      # nobody will answer now
            slot[1] = {"error": "the script was stopped"}
            slot[0].set()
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

    def _hub_peer_identity(self):
        return self._peer_identity

    async def _hub_peer_out(self, to, envelope: dict) -> None:
        self.link.post({"t": "peer", "to": to, "data": envelope})

    def _hub_problem(self, where: str, text: str, trace: str = "") -> None:
        self.link.post({"t": "error", "where": where, "text": text, "trace": trace})

    #: Seconds a script waits for the outside to answer a call before it gets a HubError.
    #: A fetch waits its own timeout plus this much.
    call_timeout = 10.0

    async def _hub_call(self, op: str, args: dict, timeout: float | None = None) -> dict:
        if timeout is None:
            timeout = self.call_timeout
            if op == "fetch":
                timeout += float(args.get("timeout") or 0)
        self._next_call += 1
        call_id = self._next_call
        slot = [asyncio.Event(), None]
        self._calls[call_id] = slot
        self.link.post({"t": "call", "id": call_id, "op": op, "args": args})
        try:
            await asyncio.wait_for(slot[0].wait(), timeout)
        except asyncio.TimeoutError:
            raise HubError(f"{op}: no answer in {timeout:g} s")
        finally:
            self._calls.pop(call_id, None)
        reply = slot[1] or {}
        if reply.get("error"):
            raise HubError(f"{op}: {reply['error']}")
        result = reply.get("result")
        return result if isinstance(result, dict) else {}

    async def _hub_route(self, verb: str, payload: dict, timeout: float | None = None) -> dict:
        return await self._hub_call("route", {"type": verb, "payload": payload}, timeout)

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
        if t == "wake":                              # run in the background, the layout is not open
            waited = 0.0                             # the handlers are registered inside run(): give it its start
            while not getattr(self, "_wake_handlers", None) and not getattr(self, "_run_over", False) \
                    and not getattr(self, "_handlers_ready", False) and waited < 3:
                await asyncio.sleep(0.02)
                waited += 0.02
            ran = await self._wake(str(message.get("reason") or "refresh"))
            if message.get("id") is not None:
                self.link.post({"t": "result", "id": message["id"], "value": {"handlers": ran}})
            return
        if t == "peer":                              # from another copy of this package
            await self.peers.receive(message.get("from"), message.get("data"))
            return
        if t == "peers":                             # the layout was shared, or is no longer
            self._peer_identity = message.get("identity")
            self.peers._set_identity(self._peer_identity)
            self.peers._ensure()
            return
        if t != "event":
            return
        frame = message.get("frame")
        if not isinstance(frame, dict):
            frame = {}
        # run() registers the handlers, often after its first wait (a store read). What a control or
        # a sensor sends in that moment waits for them instead of being lost.
        waited = 0.0
        while not self._demux and not self._routed and not self._sensor_handlers \
                and not getattr(self, "_run_over", False) and waited < 2:
            await asyncio.sleep(0.02)
            waited += 0.02
        try:
            value = None
            fn = self._routed.get(message.get("routed") or "")
            if fn is not None:
                value = self._with_sensors(fn)(frame)
                if is_awaitable(value):
                    value = await value
            else:
                self._handled_value = None
                if await self._dispatch(frame):
                    value = self._handled_value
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


# ─── loading and running a script ────────────────────────────────────────────

class ScriptError(Exception):
    """The script could not be loaded: it does not compile, raises at import, or has no
    layout to drive."""


def _is_smart(value) -> bool:
    """A ``carterkit.smart.Layout`` (the one with handlers, no ``run(hub)``)."""
    return type(value).__name__ == "Layout" and str(getattr(type(value), "__module__", "")).endswith("smart")


def _is_old(value) -> bool:
    return type(value).__name__ == "Layout" and hasattr(value, "layout") and hasattr(value, "_buf")


def _is_layout(value) -> bool:
    return _is_old(value) or _is_smart(value)


def find_layout(namespace: dict):
    """The script's ``Layout``: the name ``ui`` if it is one, else the only one defined."""
    found = [v for k, v in namespace.items() if not k.startswith("_") and _is_layout(v)]
    if len({_is_smart(v) for v in found}) > 1:
        raise ScriptError("the script defines an old Layout and a smart Layout; keep one")
    if _is_layout(namespace.get("ui")):
        return namespace["ui"]
    if len(found) > 1:
        raise ScriptError("the script defines several layouts; name the one to show `ui`")
    return found[0] if found else None


class Script:
    """A loaded script: ``ui`` (its Layout, or None), ``run`` (or None) and ``namespace``."""

    def __init__(self, source: str, name: str = "main.py"):
        self.name = name
        self.namespace = {"__name__": "carter_script", "__file__": name}
        try:
            exec(compile(source, name, "exec"), self.namespace)
        except ScriptError:
            raise
        except Exception as e:
            raise ScriptError(f"{name}: {type(e).__name__}: {e}\n{format_error(e)}")
        self.ui = find_layout(self.namespace)
        run = self.namespace.get("run")
        self.run = run if callable(run) else None
        self.smart = self.ui is not None and _is_smart(self.ui)
        if self.smart and self.run is not None:
            raise ScriptError(f"{name}: a smart layout needs no run(hub); move its body into handlers")


def _logic_wired(d) -> bool:
    """Does this control dict (or anything inside it) carry the kit's logic wiring: a meshsocket sync or action?"""
    if isinstance(d, dict):
        return d.get("method") == "meshsocket" or any(_logic_wired(v) for v in d.values())
    if isinstance(d, list):
        return any(_logic_wired(v) for v in d)
    return False


def _built_plan(ui, layout):
    """What the build decided, read from the package's built layout: a smart control whose dict carries
    no logic wiring runs in the app, every other control is logic. None when there is no built layout:
    then every control runs as logic."""
    if not isinstance(layout, dict):
        return None
    found = {}

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("id"), str) and isinstance(o.get("type"), str):
                found[o["id"]] = o
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(layout.get("tabs") or [])
    return {c.id: {"runs": "app" if c.id in found and not _logic_wired(found[c.id]) else "logic", "why": ""}
            for c in ui._controls}


def _wired(source: str, layout: dict) -> dict:
    """A copy of a hand-written layout wired to ``source`` by control id, as a build wires it (on a computer;
    in the app the layout comes from a built package, already wired)."""
    from .bind import logic_refs, wire_by_id
    try:
        refs = logic_refs(source)
    except ImportError:                  # the phone engine has no ast; its layout comes built, already wired
        return layout
    import json
    layout = json.loads(json.dumps(layout))
    wire_by_id(layout, *refs)
    return layout


class Session:
    """One script running against one link.

    ``layout`` is the package's layout document, used when the script defines none.
    Call :meth:`start` inside a running event loop, feed incoming messages to
    :meth:`handle`, and :meth:`stop` to end it."""

    def __init__(self, source: str, link: Link, *, layout: dict | None = None,
                 name: str = "main.py", fetch_hosts=None, peers=None, woken=None):
        self.link = link
        self.script = Script(source, name)
        target = self.script.ui if self.script.ui is not None else layout
        if self.script.ui is None and isinstance(layout, dict):
            target = _wired(source, layout)
        if self.script.smart:
            ui = target
            built = _built_plan(ui, layout)
            if built is not None:
                ui.apply_plan(built)            # the phone runs exactly what was built
            target = ui.to_dict(built)
        if target is None:
            raise ScriptError(f"{name}: no layout to drive: define one in the script, or pass the project's "
                              'layout: Session(source, link, layout=json.load(open("layout.json")))')
        self.hub = LinkHub(target, link, name=name, fetch_hosts=fetch_hosts, peers=peers, woken=woken)
        self.finished = asyncio.Event()
        self.failed = None
        self._task = None

    @property
    def layout(self) -> dict:
        return self.hub.layout

    def start(self) -> "Session":
        """Announce the layout and start ``run(hub)``. Handlers are registered inside
        ``run`` (``@button.on`` needs the hub, which exists only from here on)."""
        self.link.post({"t": "layout", "layout": self.layout})
        if self.script.smart:
            self._task = asyncio.create_task(self._main())
        elif self.script.run is None:
            self.hub._run_over = True
            self.finished.set()
        else:
            self._task = asyncio.create_task(self._main())
        return self

    async def _main(self) -> None:
        try:
            if self.script.smart:
                from .smart_run import run_forever      # runs until stop() cancels it, then detaches
                await run_forever(self.script.ui, self.hub)
            else:
                await self.script.run(self.hub)
            self.link.post({"t": "done"})
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.failed = e
            self.link.post({"t": "error", "where": "run", "text": type(e).__name__ + ": " + str(e),
                            "trace": format_error(e)})
        finally:
            self.hub._run_over = True
            self.finished.set()

    async def handle(self, message: dict) -> None:
        """One message from the outside (see :mod:`carterkit.script`). With a test link that does not keep
        errors (``RecordingLink()``), a ``run`` that failed raises here."""
        check = getattr(self.link, "fail_if_failed", None)
        if check is not None:
            check()
        await self.hub.handle(message)
        if check is not None:
            check()

    async def stop(self) -> None:
        """Cancel ``run`` and release the layout. With a test link, raises the first error the script hit."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        await self.hub.close()
        self.finished.set()
        check = getattr(self.link, "fail_if_failed", None)
        if check is not None:
            check()                              # a test link: an error the script hit fails the test here
