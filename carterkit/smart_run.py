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
from ._compat import cancel_task, day_number, format_error, is_awaitable, monotonic
from .smart import STATE, LayoutError
from .smart_kinds import KINDS
from .smart_ui import _copy

log = logging.getLogger("carterkit.smart")

KEEP = "keep."
DETACH_WAIT = 2          # seconds detach waits for the last frame and save
RETRY = (0.5, 1, 2)      # seconds to wait before each retry of a failed flush; then it stops (the next change tries again)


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
        self._wake = asyncio.Event()   # set by a change or by closing: ends the flusher's retry wait
        self._changes = {"state": 0, "keep": 0, "share": 0}   # per step, so it can tell a change arrived during its try
        self.gave_up = set()           # steps (state, keep, share) that ran out of retries, until the next change
        self._seen = set()             # (scope, handler name, message) already reported
        self._day = None
        self.closed = False
        self.day_handlers = []         # (fn, together) of the author's on_day, run before the daily reset
        self._day_hooked = False
        self.started = False
        self.starting = False          # on_start handlers are running: hold frames, the first one carries it all
        self.start_handlers = []       # (fn, together)
        self.shared_dirty = set()      # shared ids changed here and not yet written to layout.shared
        # everything this runtime put on the hub, so `detach` can take it off again (a live reload attaches anew)
        self._tasks = []               # timers, feeds and the day watcher it started
        self._feeds = []               # feed names it registered
        self._wakes = []               # on_wake functions
        self._sensors = []             # (sensor name, function)
        self._handlers = []            # functions given to hub.on
        self._shared_hook = None       # the layout.shared on_change function

    # ---- reporting ------------------------------------------------------
    def report(self, name, error, text=None, scope=""):
        """Log a failed handler and tell the host, once per handler (in its `scope`: a control id or
        a decorator kind) per distinct message."""
        if text is None:
            text = type(error).__name__ + ": " + str(error)
        text = name + ": " + text
        key = (scope, name, text)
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
        steps = ["state"]
        if control.keep:
            self.dirty.add(control.id)
            steps.append("keep")
        if control.shared:
            self.shared_dirty.add(control.id)
            steps.append("share")
        self._kick(*steps)

    def _kick(self, *steps):
        """Something changed (for these steps; none named: all): start the flusher, or wake it from a retry
        wait. A step that gave up is tried again."""
        self.gave_up.clear()
        for step in steps or ("state", "keep", "share"):
            self._changes[step] += 1
        if self._flusher is None and not self.closed and not self.starting:
            self._flusher = asyncio.create_task(self._flush())
        self._wake.set()

    async def _step(self, step):
        """Run one of the flusher's steps (send, save, share). False when it failed: it put its work back
        and reported; the others are not held up by it."""
        try:
            if step == "state":
                frame = self.pending
                self.pending = {}
                try:
                    await self.hub.broadcast(STATE, frame)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    self.report("state", e)
                    for cid in frame:
                        self.pending.setdefault(cid, frame[cid])    # a newer value wins
                    return False
            elif step == "keep":
                await self._save()
            else:
                await self._share()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.report("keep" if step == "keep" else "shared", e)
            return False
        return True

    async def _flush(self):
        """Send, save and share what changed. A step that fails reports once and is retried on its own
        backoff (RETRY), after which it stops until the next change of anything; the other steps never wait for it.
        Closing wakes it for one last pass over everything left."""
        fails = {}                              # step -> [failures so far, when to try again]
        try:
            while True:
                closing = self.closed
                work = {"state": bool(self.pending), "keep": bool(self.dirty), "share": bool(self.shared_dirty)}
                ran = False
                soonest = None
                for step in ("state", "keep", "share"):
                    if not work[step]:
                        continue
                    if not closing and step in self.gave_up:
                        continue
                    f = fails.get(step)
                    if f is not None and f[1] > monotonic() and not closing:
                        if soonest is None or f[1] < soonest:
                            soonest = f[1]
                        continue
                    ran = True
                    seen = self._changes[step]
                    if await self._step(step):
                        fails.pop(step, None)
                        continue
                    if self._changes[step] != seen:      # changed during the try: not parked, tried afresh
                        fails.pop(step, None)
                        continue
                    n = (f[0] if f is not None else 0) + 1
                    if n > len(RETRY):
                        fails.pop(step, None)
                        self.gave_up.add(step)
                    else:
                        fails[step] = [n, monotonic() + RETRY[n - 1]]
                if closing or (not ran and soonest is None):
                    break
                if ran:
                    continue
                self._wake.clear()
                try:
                    await asyncio.wait_for(self._wake.wait(), max(soonest - monotonic(), 0.001))
                except asyncio.TimeoutError:
                    pass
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
        left = list(ids)
        try:
            while left:
                cid = left[0]
                c = by_id.get(cid)
                if c is not None:
                    await self.hub.store.set(KEEP + cid, {"v": _copy(c._value), "day": day})
                left.pop(0)
        finally:
            for cid in left:                       # not saved: the next flush tries again
                self.dirty.add(cid)

    async def _share(self):
        """Write what changed here to the shared values; the other copies pick it up from there."""
        ids = self.shared_dirty
        self.shared_dirty = set()
        for c in self.layout._controls:
            if c.id in ids:
                try:
                    await self.hub.shared.set(c.id, _copy(c._value))
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    self.report("shared", e, "could not share " + (c.label or c.id) + ": " + str(e))
                    self.put_back(c)

    async def restore_shared(self):
        """Shared controls start from the shared values (the newest on this copy), and follow every
        change, made here or on another copy."""
        mine = {}
        for c in self.layout._controls:
            if c.shared and not c._on_app:
                mine[c.id] = c
        if not mine:
            return
        shared = self.hub.shared
        await shared.load()
        for cid, c in mine.items():
            if cid in shared.keys():
                self._take(c, shared.get(cid))

        def changed(key, value, by):
            c = mine.get(key)
            if c is not None and not self.closed and value is not None:
                self._take(c, value, True)
        shared.on_change(changed)
        self._shared_hook = changed

    def _on_hub(self, register, *args, **kw):
        """Call a hub registration (`hub.every`, `hub.feed`...) and note the timers and feed names it made."""
        hub = self.hub
        before = len(hub._timers())
        feeds = set(getattr(hub, "feeds", None) or ())
        out = register(*args, **kw)
        for task in hub._timers()[before:]:
            self._tasks.append(task)
        for name in list(getattr(hub, "feeds", None) or ()):
            if name not in feeds:
                self._feeds.append(name)
        return out

    def forget_hub(self):
        """Take off the hub everything this runtime registered on it."""
        hub = self.hub
        timers = hub._timers()
        for task in self._tasks:
            cancel_task(task)
            if task in timers:
                timers.remove(task)
        feeds = getattr(hub, "feeds", None)
        for name in self._feeds:
            if feeds is not None:
                feeds.pop(name, None)
        wakes = getattr(hub, "_wake_handlers", None)
        for fn in self._wakes:
            if wakes is not None and fn in wakes:
                wakes.remove(fn)
        for name, fn in self._sensors:
            fns = hub._sensor_handlers.get(name)
            if fns is not None and fn in fns:
                fns.remove(fn)
        for fn in self._handlers:
            for fns in hub._demux.values():
                if fn in fns:
                    fns.remove(fn)
            routed = getattr(hub, "_routed", None)
            if isinstance(routed, dict):
                for key in [k for k, v in routed.items() if v is fn]:
                    del routed[key]
        if self._shared_hook is not None:
            hub.shared.off_change(self._shared_hook)
        self._tasks = []
        self._feeds = []
        self._wakes = []
        self._sensors = []
        self._handlers = []
        self._shared_hook = None

    def put_back(self, c):
        """What could not be shared is not kept: the control and the screen show the shared value again."""
        if c.id in self.shared_dirty:
            return                           # a newer change here is waiting to be written
        shared = self.hub.shared
        self._take(c, shared.get(c.id, self._seed(c)), True)

    def _take(self, c, value, show=False):
        if c.id in self.shared_dirty:
            return                           # a change made here is waiting to be written: it is the newer one
        try:
            v = c._convert(value)
        except LayoutError as e:
            self.report("shared", e)
            return
        if show and v == c._value:
            return
        c._value = v
        if show:
            self.pending[c.id] = _copy(v)
            self._kick("state")

    def _seed(self, control):
        return _copy(control._d.get("defaultValue"))

    async def restore(self):
        """Kept values come back; a daily control saved on another day starts at its seed."""
        kept = [c for c in self.layout._controls if c.keep and not c._on_app]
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
            if kind and kind["receives"] and c._value is not None and not c._on_app:
                frame[c.id] = _copy(c._value)
        return frame

    async def reset_daily(self, clock=None):
        for c in self.layout._controls:
            if c.daily and not c._on_app:
                v = self._seed(c)
                c._value = v
                self.changed(c, _copy(v))

    # ---- handlers -------------------------------------------------------
    def guarded(self, fn, together, scope="", reraise=False):
        """`fn` run under the lock (or beside it), sync or async, errors reported not raised.
        What `fn` returns is returned (a feed's values). With `reraise` an error is reported and
        then raised again, for a feed that has its own failure path."""
        name = _name_of(fn)

        async def run(*args):
            if self.closed:
                return None
            if together:
                return await self._call(name, fn, args, scope, reraise)
            async with self.lock:
                if self.closed:                  # detached while it waited its turn
                    return None
                return await self._call(name, fn, args, scope, reraise)
        return run

    async def _call(self, name, fn, args, scope="", reraise=False):
        try:
            r = fn(*args)
            if is_awaitable(r):
                r = await r
            return r
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.report(name, e, None, scope)
            if reraise:
                raise
            return None

    def control_handler(self, control, fn, together, emit):
        """The function `hub.on` calls for `control`'s command. `fn` None: only track the live value."""
        name = _name_of(fn) if fn is not None else (control.label or control.type)
        press = emit["what"] == "press"
        live = emit["what"] == "value"

        async def run(frame):
            if self.closed:
                return
            raw = frame.get("value") if isinstance(frame, dict) else None
            value = raw
            if live:
                try:
                    value = incoming(emit["type"], raw)
                except ValueError as e:
                    self.report(name, e, "%s sent %s, which is not a %s" % (control.label or control.type,
                                                                              repr(raw)[:40], emit["type"]),
                                control.id)
                    return
            elif not press and emit["type"] != "json":
                try:                              # a tapped row or datum: the handler gets it as its type
                    value = incoming(emit["type"], raw)
                except ValueError:
                    value = raw
            if together:
                await self._deliver(control, name, fn, press, live, value)
                return
            async with self.lock:
                await self._deliver(control, name, fn, press, live, value)
        return run

    async def _deliver(self, control, name, fn, press, live, value):
        if self.closed:
            return
        if live:
            control._value = value             # straight in: the app already shows it, no frame back
            self.pending.pop(control.id, None)
            if control.keep:
                self.dirty.add(control.id)
                self._kick("keep")
            if control.shared:
                from .peers import MAX_VALUE, fits
                if fits(control.id, value):
                    self.shared_dirty.add(control.id)
                    self._kick("share")
                else:
                    self.report(name, ValueError("too big"), "%s is too big to share (at most %d KB for one "
                                "shared value); it was put back" % (control.label or control.id, MAX_VALUE // 1024),
                                control.id)
                    self.put_back(control)
        if fn is None:
            return
        await self._call(name, fn, () if press else (value,), control.id)

    def does_handler(self, control):
        """What `does=` means as layout logic: run each action in order, one after the other, in the turn the
        control's own handler has (so under the lock, one frame, kept and shared like any change)."""
        actions = list(control._does)
        name = "does on " + (control.label or control.id)

        def does(*args):
            for a in actions:
                try:
                    a.run(control)
                except Exception as e:                # each action runs even if an earlier one failed
                    self.report(name, e, None, control.id)
        return does

    def register_decorator(self, entry):
        kind, args, fn, together = entry
        hub = self.hub
        if kind == "on_start":
            self.start_handlers.append((fn, together))
            if self.started:
                asyncio.create_task(self.guarded(fn, together, kind)())   # added after the start: run it now
            return
        if kind == "on_day":
            self.day_handlers.append((fn, together))
            self._hook_day()
            return
        run = self.guarded(fn, together, kind, kind == "feed")
        if kind == "every":
            self._on_hub(hub.every, args[0], run, now=args[1])
        elif kind == "daily":
            self._on_hub(hub.daily, args[0], run)
        elif kind == "feed":
            if len(args) > 2:                    # into=: the function's answer is the control's one value
                inner = run

                async def run(raw):
                    return {"value": await inner(raw)}
            self._on_hub(hub.feed, args[0], run, **args[1])
        elif kind == "sensor":
            hub.sensor(args[0], run)
            self._sensors.append((args[0], run))
        else:
            hub.on_wake(run)
            self._wakes.append(run)

    def _hook_day(self):
        """One on_day watcher: the author's handlers first (they may read yesterday's value), then
        the daily controls go back to their seeds."""
        if self._day_hooked:
            return
        self._day_hooked = True
        self._on_hub(self.hub.on_day, self._day_turn)

    async def _day_turn(self, clock):
        if self.closed:
            return
        for fn, together in list(self.day_handlers):
            await self.guarded(fn, together, "on_day")(clock)
        await self.guarded(self.reset_daily, False, "daily")(clock)

    def close(self):
        self.closed = True
        task = self._flusher
        self._flusher = None
        if task is not None:
            task.cancel()


def _check_actions(layout):
    from . import smart_does
    parts = smart_does.record_parts(layout)
    for c in layout._controls:
        if c.id in parts and c._handlers:
            raise LayoutError("%s %s, which the app does by itself, so it can't also have a handler (%s) in this "
                              "version" % (c.label or c.type, parts[c.id], getattr(c._handlers[0][0], "__name__", "?")))
        if c.id in parts:
            continue
        if not c._handlers and not c._does:
            continue
        emit = KINDS[c.type]["emits"]
        if _field(c._d, emit["field"]) != bind.command(c.id):
            raise LayoutError("%s: its action was written by hand, so .on cannot receive it; "
                              "remove the handler or the hand-written action" % (c.label or c.type))


async def attach(layout, hub):
    """Start `layout` on `hub`: restore kept values, register every handler, send the first frame."""
    _check_actions(layout)
    if layout._runtime is not None:              # attached before and not detached: take that one off first
        await detach(layout)
    rt = Runtime(layout, hub)
    layout._runtime = rt
    layout._ran = True
    try:
        await rt.restore()
        await rt.restore_shared()
        daily = False
        for c in layout._controls:
            if c.daily and not c._on_app:
                daily = True
        if daily:
            rt._hook_day()
        from . import smart_does
        parts = smart_does.record_parts(layout)
        for c in layout._controls:
            emit = KINDS[c.type]["emits"]
            if not emit or c._on_app or c.id in parts:     # the app runs a fast-path control, and records, alone
                continue
            target = {"id": c.id, "action": bind.command(c.id)}     # nested emit fields too
            handlers = list(c._handlers)
            if c._does:                              # does= first, then the author's own handlers
                handlers.insert(0, (rt.does_handler(c), False))
            made = [rt.control_handler(c, fn, together, emit) for fn, together in handlers]
            if not handlers and emit["what"] == "value":
                made.append(rt.control_handler(c, None, False, emit))       # .value stays live
            for handler in made:
                hub.on(target, handler)
                rt._handlers.append(handler)
        for entry in layout._decorators:
            rt.register_decorator(entry)
        rt.starting = True                       # what on_start sets goes out with the first frame
        try:
            for fn, together in rt.start_handlers:
                await rt.guarded(fn, together, "on_start")()
        finally:
            rt.starting = False
            rt.started = True
            rt.pending = {}
        if rt.dirty or rt.shared_dirty:
            rt._kick()
        hub._smart_layout = True                 # fetch refusals then name Layout(hosts=...)
        hub._handlers_ready = True               # the host may stop waiting for handlers (wake)
        frame = rt.first_frame()
        if frame:
            await hub.broadcast(STATE, frame)
    except BaseException:
        layout._runtime = None
        rt.close()
        rt.forget_hub()
        raise


async def detach(layout):
    """Stop sending for `layout`; the hub's own `close` stops its timers."""
    rt = layout._runtime
    layout._runtime = None
    if rt is not None:
        task = rt._flusher
        rt.closed = True
        rt._wake.set()                           # a flusher waiting to retry does one last pass now
        if task is None and (rt.pending or rt.dirty or rt.shared_dirty):
            task = rt._flusher = asyncio.create_task(rt._flush())     # it had given up: closed, so one pass
        if task is not None:                     # let the last frame and keep save finish
            try:
                await asyncio.wait_for(task, DETACH_WAIT)
            except asyncio.CancelledError:
                raise
            except asyncio.TimeoutError as e:
                rt.report("keep", e, "the last save did not finish within %s s" % DETACH_WAIT)
            except Exception:
                pass                             # _flush reported its own failure
        rt.close()
        rt.forget_hub()


async def run_forever(layout, hub):
    """`attach`, then wait until the run is cancelled (the host stops the script)."""
    await attach(layout, hub)
    try:
        await asyncio.Event().wait()
    finally:
        await detach(layout)
