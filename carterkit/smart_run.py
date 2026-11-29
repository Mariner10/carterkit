"""Running a `smart.Layout`: what happens when a control is used and when a value changes.

`attach(layout, hub)` restores kept values, registers the handlers and decorators the author
wrote, sends one first frame and returns. From then on:

* every handler runs one at a time (one lock per layout) unless it was registered with
  `together=True`, so `x = t.value; await ...; t.value = x + 1` never loses an update;
* assigning `.value` records the change; one task sends everything changed in the turn as ONE
  `state` frame, then saves the kept controls;
* a handler that raises is logged and reported once; the layout keeps running.

Written to run on the phone engine too: only asyncio's `Lock`, `create_task`, `sleep`, `Event`;
no regex flags, no `{**a}` or `[*a]`.
"""
import asyncio
import logging

from . import bind
from ._compat import day_number, format_error, is_awaitable
from .smart import STATE, LayoutError
from .smart_kinds import KINDS
from .smart_ui import _copy

log = logging.getLogger("carterkit.smart")

KEEP = "keep."


def _name_of(fn):
    return getattr(fn, "__name__", None) or repr(fn)


def _number(raw):
    if isinstance(raw, bool):
        raise ValueError("not a number")
    if isinstance(raw, (int, float)):
        f = raw
    elif isinstance(raw, str):
        f = float(raw)
    else:
        raise ValueError("not a number")
    if f != f or f in (float("inf"), float("-inf")):
        raise ValueError("not a finite number")
    if isinstance(f, float) and f == int(f):
        return int(f)
    return f


def incoming(emit_type, raw):
    """The value an event carried, as the control's emit type: a number from a number or a numeric
    string (an int when whole), a bool from a bool or "true"/"false", a string, or JSON as given.
    Raises ValueError when it cannot be."""
    if emit_type == "number":
        return _number(raw)
    if emit_type == "bool":
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            low = raw.strip().lower()
            if low == "true":
                return True
            if low == "false":
                return False
        raise ValueError("not true or false")
    if emit_type in ("string", "id", "color", "date"):
        if raw is None or isinstance(raw, (dict, list)):
            raise ValueError("not text")
        return raw if isinstance(raw, str) else str(raw)
    return raw


def _field(data, path):
    node = data
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


class Runtime:
    """The running state of one layout on one hub."""

    def __init__(self, layout, hub):
        self.layout = layout
        self.hub = hub
        self.lock = asyncio.Lock()
        self.pending = {}              # id -> value, sent as one frame
        self.dirty = set()             # kept ids changed since the last save
        self._flusher = None
        self._seen = set()             # (handler name, message) already reported
        self._day = None

    # ---- reporting ------------------------------------------------------
    def report(self, name, error, text=None):
        """Log a failed handler and tell the host, once per handler per distinct message."""
        if text is None:
            text = type(error).__name__ + ": " + str(error)
        text = name + ": " + text
        key = (name, text)
        if key in self._seen:
            return
        self._seen.add(key)
        log.error("%s", text)
        trace = format_error(error) if isinstance(error, BaseException) else ""
        self.hub._hub_problem("handler", text, trace)

    # ---- values ---------------------------------------------------------
    def changed(self, control, value):
        """A control's value was assigned while running: send it with the rest of this turn."""
        self.pending[control.id] = value
        if control.keep:
            self.dirty.add(control.id)
        if self._flusher is None:
            self._flusher = asyncio.create_task(self._flush())

    async def _flush(self):
        try:
            while self.pending:
                frame = self.pending
                self.pending = {}
                await self.hub.broadcast(STATE, frame)
                await self._save()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.report("state", e)
        finally:
            self._flusher = None

    async def _today(self):
        try:
            c = await self.hub.now()
            self._day = day_number(c["year"], c["month"], c["day"])
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.report("clock", e)
        return self._day

    async def _save(self):
        if not self.dirty:
            return
        ids = self.dirty
        self.dirty = set()
        day = await self._today()
        by_id = {}
        for c in self.layout._controls:
            by_id[c.id] = c
        for cid in ids:
            c = by_id.get(cid)
            if c is not None:
                await self.hub.store.set(KEEP + cid, {"v": _copy(c.value), "day": day})

    def _seed(self, control):
        return _copy(control._d.get("defaultValue"))

    async def restore(self):
        """Kept values come back; a daily control saved on another day starts at its seed."""
        kept = [c for c in self.layout._controls if c.keep]
        if not kept:
            return
        today = await self._today()
        for c in kept:
            try:
                rec = await self.hub.store.get(KEEP + c.id)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.report("keep", e)
                continue
            if not isinstance(rec, dict) or "v" not in rec:
                continue
            if c.daily and rec.get("day") != today:
                continue
            try:
                c._value = c._convert(rec["v"])
            except LayoutError as e:
                self.report("keep", e)

    def first_frame(self):
        frame = {}
        for c in self.layout._controls:
            kind = KINDS.get(c.type)
            if kind and kind["receives"] and c.value is not None:
                frame[c.id] = _copy(c.value)
        return frame

    async def reset_daily(self, clock=None):
        for c in self.layout._controls:
            if c.daily:
                v = self._seed(c)
                c._value = v
                self.changed(c, _copy(v))

    # ---- handlers -------------------------------------------------------
    def guarded(self, fn, together):
        """`fn` run under the lock (or beside it), sync or async, errors reported not raised."""
        name = _name_of(fn)

        async def run(*args):
            if together:
                await self._call(name, fn, args)
                return
            async with self.lock:
                await self._call(name, fn, args)
        return run

    async def _call(self, name, fn, args):
        try:
            r = fn(*args)
            if is_awaitable(r):
                await r
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.report(name, e)

    def control_handler(self, control, fn, together, emit):
        name = _name_of(fn)
        press = emit["what"] == "press"

        async def run(frame):
            raw = frame.get("value") if isinstance(frame, dict) else None
            value = None
            if not press:
                try:
                    value = incoming(emit["type"], raw)
                except ValueError as e:
                    self.report(name, e, "%s sent %s, which is not a %s" % (control.label or control.type,
                                                                              repr(raw)[:40], emit["type"]))
                    return
            if together:
                await self._deliver(control, name, fn, press, value)
                return
            async with self.lock:
                await self._deliver(control, name, fn, press, value)
        return run

    async def _deliver(self, control, name, fn, press, value):
        if press:
            await self._call(name, fn, ())
            return
        control._value = value                 # straight in: the app already shows it, no frame back
        self.pending.pop(control.id, None)
        await self._call(name, fn, (value,))

    def register_decorator(self, entry):
        kind, args, fn, together = entry
        hub = self.hub
        run = self.guarded(fn, together)
        if kind == "every":
            hub.every(args[0], run, now=args[1])
        elif kind == "daily":
            hub.daily(args[0], run)
        elif kind == "on_day":
            hub.on_day(run)
        else:
            hub.on_wake(run)

    def close(self):
        task = self._flusher
        self._flusher = None
        if task is not None:
            task.cancel()


def _check_actions(layout):
    for c in layout._controls:
        if not c._handlers:
            continue
        emit = KINDS[c.type]["emits"]
        if _field(c._d, emit["field"]) != bind.command(c.id):
            raise LayoutError("%s: its action was written by hand, so .on cannot receive it; "
                              "remove action= or the handler" % (c.label or c.type))


async def attach(layout, hub):
    """Start `layout` on `hub`: restore kept values, register every handler, send the first frame."""
    _check_actions(layout)
    rt = Runtime(layout, hub)
    layout._runtime = rt
    try:
        await rt.restore()
        daily = False
        for c in layout._controls:
            if c.daily:
                daily = True
        if daily:
            hub.on_day(rt.guarded(rt.reset_daily, False))
        for c in layout._controls:
            for fn, together in c._handlers:
                hub.on(c.id, rt.control_handler(c, fn, together, KINDS[c.type]["emits"]))
        for entry in layout._decorators:
            rt.register_decorator(entry)
        frame = rt.first_frame()
        if frame:
            await hub.broadcast(STATE, frame)
    except BaseException:
        layout._runtime = None
        rt.close()
        raise


async def detach(layout):
    """Stop sending for `layout`; the hub's own `close` stops its timers."""
    rt = layout._runtime
    layout._runtime = None
    if rt is not None:
        rt.close()


async def run_forever(layout, hub):
    """`attach`, then wait until the run is cancelled (the host stops the script)."""
    await attach(layout, hub)
    try:
        await asyncio.Event().wait()
    finally:
        await detach(layout)
