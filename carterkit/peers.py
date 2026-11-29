"""Peers: the same package running on other people's devices.

A package's script runs on each person's own device. When the layout is shared, those copies can
talk to each other: there is no server of yours in between, and every copy runs the same code.

    async def run(hub):
        @hub.peers.on("wave")
        async def _(data, sender):
            await hub.toast(sender["name"] + " waved")

        await hub.peers.send("wave", {})

        await hub.shared.set("score", 3)            # every copy ends up with the same value
        hub.shared.bind("score", "score_label")     # and shows it

Three things are built on one pipe of small messages:

``hub.peers``
    Who is here (``present``, ``on_join``, ``on_leave``), messages by topic (``send``, ``on``),
    and one copy that all agree on as the host (``host``, ``is_host``, ``on_host``), for the
    things only one device should do.
``hub.shared``
    A small set of named values that every copy keeps. Each copy can change them at any time,
    also while it is alone; when copies meet, the newest change of each value wins everywhere.
    It is kept in the script's store, so it is still there the next day.
same code only
    Every message carries the package and its build. A copy takes messages only from copies of
    the same build; a different version of the same package is reported once through
    ``on_version`` and otherwise ignored.

A layout that is not shared with anyone works the same way, alone: ``present`` is just this
device, ``send`` reaches nobody and ``shared`` is a store.

The pipe is supplied by whatever runs the script (:meth:`HubCore._hub_peer_out` and
:meth:`Peers.receive`). It carries JSON objects of at most :data:`MAX_MESSAGE` bytes and says who
sent each one.
"""
from __future__ import annotations

import asyncio
import hashlib
import json

from ._compat import cancel_task, format_error, hexdigest, is_awaitable, monotonic, random_hex

#: The version of the messages below. A copy ignores messages of another version.
PROTOCOL = 1
#: Bytes of JSON in one message.
MAX_MESSAGE = 12 * 1024
#: Bytes of JSON in one shared value (its key and the value), and characters in a key.
MAX_VALUE = MAX_MESSAGE - 1024
MAX_KEY = 64
#: Bytes of JSON in everything ``hub.shared`` holds.
MAX_SHARED = 48 * 1024
#: Seconds between "still here" messages, and after how many silent seconds a copy is gone.
BEAT = 5.0
GONE = 16.0
#: At most one full copy of the shared values goes to the same peer in this many seconds.
RESEND = 10.0
#: Messages a script may send at once, and how many more each second.
BURST = 30
PER_SECOND = 10.0

_SOLO = {"id": "this-device", "name": "This device", "package": "", "build": "", "version": ""}


class PeerError(RuntimeError):
    """A message or value that cannot be sent (too large, not JSON)."""


def fits(key, value) -> bool:
    """Can ``value`` be one shared value under ``key``?"""
    return _size([key, value]) <= MAX_VALUE


def _size(value) -> int:
    """Bytes of ``value`` as compact JSON in UTF-8: the same number in CPython and in the app's engine.
    (CPython escapes non-ASCII text by default and MicroPython counts characters, so a title in Japanese
    measured twice as large on a computer as on a phone.)"""
    try:
        try:
            text = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
        except TypeError as e:
            if "ensure_ascii" not in str(e) and "keyword" not in str(e):
                raise
            text = json.dumps(value, separators=(",", ":"))     # MicroPython: never escapes
        return len(text.encode())
    except (TypeError, ValueError):
        raise PeerError("only JSON values can be sent to peers (numbers, text, lists, dicts)")


def _version(text: str) -> list:
    """``"1.10.2"`` as ``[1, 10, 2]``, for comparing; parts that are not numbers count as 0."""
    out = []
    for part in text.split("."):
        digits = "".join(ch for ch in part if "0" <= ch <= "9")
        out.append(int(digits) if digits else 0)
    return out


async def _call(fn, *args):
    r = fn(*args)
    if is_awaitable(r):
        await r


class Peers:
    """``hub.peers``. See :mod:`carterkit.peers`."""

    def __init__(self, hub, identity=None):
        self._hub = hub
        self._identity = None
        self._others = {}            # id -> {"id", "name", "seen"}
        self._topics = {}            # topic -> [fn]
        self._joined = []
        self._left = []
        self._host_changed = []
        self._versions = []
        self._reported = {}          # (id, build) already given to on_version
        self._host = None
        self._task = None
        self._tokens = float(BURST)
        self._refilled = monotonic()
        self._shared = None
        self._closed = False
        self.beat = BEAT             # tests shorten these
        self.gone = GONE
        self._set_identity(identity)

    # ─── who ─────────────────────────────────────────────────────────────────
    def _set_identity(self, identity) -> None:
        ok = isinstance(identity, dict) and isinstance(identity.get("id"), str) and identity["id"]
        was = getattr(self, "_identity", None) is not None
        self._identity = dict(identity) if ok else None
        self._host = self.me
        if was != (self._identity is not None):
            for fn in list(getattr(self, "_shared_changed", [])):
                try:
                    asyncio.create_task(self._safely(fn, self._identity is not None))
                except RuntimeError:
                    pass

    @property
    def available(self) -> bool:
        """Is this layout shared, so that there can be peers at all?"""
        return self._identity is not None

    @property
    def me(self) -> str:
        return (self._identity or _SOLO)["id"]

    @property
    def name(self) -> str:
        return str((self._identity or _SOLO).get("name") or self.me)

    @property
    def present(self) -> list:
        """Everyone here, this device included: ``[{"id", "name", "me"}]``, sorted by id."""
        out = [{"id": self.me, "name": self.name, "me": True}]
        for p in self._others.values():
            out.append({"id": p["id"], "name": p["name"], "me": False})
        out.sort(key=lambda p: p["id"])
        return out

    @property
    def host(self) -> str:
        """The id of the one copy all copies agree on: the lowest id present."""
        return min([self.me] + list(self._others))

    @property
    def is_host(self) -> bool:
        return self.host == self.me

    # ─── handlers ────────────────────────────────────────────────────────────
    def on(self, topic: str, fn=None):
        """``@hub.peers.on("topic")``: ``fn(data, sender)`` for each message of that topic.
        ``sender`` is ``{"id", "name"}``."""
        def register(f):
            self._topics.setdefault(str(topic), []).append(f)
            self._ensure()
            return f
        return register if fn is None else register(fn)

    def on_join(self, fn):
        """``fn(peer)`` when another copy appears."""
        self._joined.append(fn)
        self._ensure()
        return fn

    def on_leave(self, fn):
        """``fn(peer)`` when a copy says goodbye or has been silent too long."""
        self._left.append(fn)
        self._ensure()
        return fn

    def on_host(self, fn):
        """``fn(host_id)`` when the host changes (also to or from this device)."""
        self._host_changed.append(fn)
        self._ensure()
        return fn

    def on_shared(self, fn):
        """``fn(shared)`` when the layout becomes shared with other people (True) or stops being
        shared (False) while the script runs. ``available`` says how it is now."""
        if getattr(self, "_shared_changed", None) is None:
            self._shared_changed = []
        self._shared_changed.append(fn)
        return fn

    def on_version(self, fn):
        """``fn(info)`` once for each copy of this package that runs another build:
        ``{"id", "name", "version", "build", "newer"}`` (``newer``: its version number is higher
        than this copy's). Its messages are not delivered."""
        self._versions.append(fn)
        self._ensure()
        return fn

    # ─── sending ─────────────────────────────────────────────────────────────
    async def send(self, topic: str, data=None, *, to: str | None = None) -> int:
        """Send ``data`` under ``topic`` to every other copy, or to the one with id ``to``.
        Returns how many copies were here to get it. Nothing is kept for a copy that is away."""
        self._ensure()
        await self._out("msg", {"t": str(topic), "d": data}, to)
        return len(self._others) if to is None else int(to in self._others)

    async def _out(self, kind: str, body: dict, to=None) -> None:
        if self._identity is None:
            return
        env = {"v": PROTOCOL, "p": self._identity.get("package") or "", "b": self._identity.get("build") or "",
               "ver": self._identity.get("version") or "", "n": self.name, "k": kind}
        env.update(body)
        if _size(env) > MAX_MESSAGE:
            raise PeerError(f"a message to peers can be at most {MAX_MESSAGE // 1024} KB")
        await self._pace()
        await self._hub._hub_peer_out(to, env)

    async def _pace(self) -> None:
        now = monotonic()
        self._tokens = min(float(BURST), self._tokens + (now - self._refilled) * PER_SECOND)
        self._refilled = now
        if self._tokens < 1.0:
            await asyncio.sleep((1.0 - self._tokens) / PER_SECOND)
            self._tokens = 1.0
            self._refilled = monotonic()
        self._tokens -= 1.0

    # ─── the loop ────────────────────────────────────────────────────────────
    def _ensure(self) -> None:
        if self._task is None and self._identity is not None and not self._closed:
            self._task = asyncio.create_task(self._loop())

    async def _loop(self) -> None:
        try:
            await self._out("hello", self._summary())
            while True:
                await asyncio.sleep(self.beat)
                await self._prune()
                await self._out("beat", self._summary())
        except asyncio.CancelledError:
            raise
        except Exception as e:                      # the pipe failing must not end the script
            self._hub._peer_problem("peers stopped: " + type(e).__name__ + ": " + str(e), format_error(e))
            self._task = None

    def _summary(self) -> dict:
        return {} if self._shared is None else {"s": self._shared.fingerprint()}

    async def _prune(self) -> None:
        now = monotonic()
        for pid in [pid for pid, p in self._others.items() if now - p["seen"] > self.gone]:
            await self._drop(pid)

    async def _drop(self, pid: str) -> None:
        peer = self._others.pop(pid, None)
        if peer is None:
            return
        for fn in list(self._left):
            await self._safely(fn, {"id": peer["id"], "name": peer["name"]})
        await self._check_host()

    async def _check_host(self) -> None:
        host = self.host
        if host != self._host:
            self._host = host
            for fn in list(self._host_changed):
                await self._safely(fn, host)

    async def _safely(self, fn, *args) -> None:
        try:
            await _call(fn, *args)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self._hub._peer_problem(type(e).__name__ + ": " + str(e), format_error(e))

    # ─── receiving ───────────────────────────────────────────────────────────
    async def receive(self, sender, env) -> None:
        """One message from the pipe. ``sender`` is the id the pipe vouches for."""
        ident = self._identity
        if self._closed or ident is None or not isinstance(env, dict) or not isinstance(sender, str) or not sender:
            return
        if sender == self.me or env.get("v") != PROTOCOL or env.get("p") != (ident.get("package") or ""):
            return
        name = str(env.get("n") or sender)[:64]
        if env.get("b") != (ident.get("build") or ""):
            key = sender + "\n" + str(env.get("b"))
            if key not in self._reported:
                self._reported[key] = True
                theirs = str(env.get("ver") or "")
                info = {"id": sender, "name": name, "version": theirs, "build": str(env.get("b") or ""),
                        "newer": _version(theirs) > _version(str(ident.get("version") or ""))}
                for fn in list(self._versions):
                    await self._safely(fn, info)
            return
        self._ensure()
        kind = env.get("k")
        if kind == "bye":
            await self._drop(sender)
            return
        peer = self._others.get(sender)
        new = peer is None
        if new:
            peer = self._others[sender] = {"id": sender, "name": name, "seen": 0.0, "sent": -RESEND}
        peer["name"] = name
        peer["seen"] = monotonic()
        public = {"id": sender, "name": name}
        if new:
            for fn in list(self._joined):
                await self._safely(fn, public)
            await self._check_host()
        if kind == "hello":
            await self._out("here", self._summary(), sender)
        if self._shared is None and (kind == "set" or "s" in env):
            self._hub.shared                         # another copy keeps shared values: so does this one
        if self._shared is not None:
            await self._shared._heard(peer, env)
        if kind == "msg":
            for fn in list(self._topics.get(str(env.get("t")), [])):
                await self._safely(fn, env.get("d"), public)

    async def close(self) -> None:
        """Say goodbye and stop."""
        task, self._task = self._task, None
        self._closed = True
        cancel_task(task)
        if self._identity is not None and task is not None:
            try:
                await self._hub._hub_peer_out(None, {"v": PROTOCOL, "p": self._identity.get("package") or "",
                                                     "b": self._identity.get("build") or "", "n": self.name, "k": "bye"})
            except Exception:
                pass


class Shared:
    """``hub.shared``: named values every copy keeps. See :mod:`carterkit.peers`."""

    STORE_KEY = "_shared"

    def __init__(self, hub, peers: Peers):
        self._hub = hub
        self._peers = peers
        self._data = {}              # key -> [value, counter, writer, deleted]
        self._clock = 0
        self._loading = None         # an Event once the first load began; set when it is done
        self._solo = "solo"          # this phone's writer id while the layout is not shared (set in load)
        self._changed = []
        self._bound = {}             # key -> [(target, default)]
        peers._shared = self
        # A copy that only reads (get, items, on_change) must still load what it kept and say hello
        # to the others, or it would never receive their values.
        try:
            asyncio.create_task(self.load())
        except RuntimeError:
            pass                                     # no loop yet: the first awaited call loads

    # ─── reading ─────────────────────────────────────────────────────────────
    async def load(self) -> "Shared":
        """Read what was kept from last time. Every method that needs it calls this itself."""
        if self._loading is None:
            self._loading = asyncio.Event()
            try:
                # Alone, every phone would write as the same name; two such phones that are shared later
                # could then never tell whose change is whose. So each has an id of its own from the start.
                self._solo = await self._hub.store.get(self.STORE_KEY + "_id", None)
                if not isinstance(self._solo, str) or not self._solo:
                    self._solo = "solo-" + random_hex(12)
                    await self._hub.store.set(self.STORE_KEY + "_id", self._solo)
                kept = await self._hub.store.get(self.STORE_KEY, None)
                if isinstance(kept, dict):
                    for key, e in kept.items():
                        if isinstance(e, list) and len(e) == 4:
                            self._merge(key, e)
            finally:
                self._loading.set()
            self._peers._ensure()
        else:
            await self._loading.wait()           # a change made meanwhile must count on from what was kept
        return self

    def get(self, key: str, default=None):
        e = self._data.get(key)
        return default if e is None or e[3] else e[0]

    def keys(self) -> list:
        return sorted(k for k, e in self._data.items() if not e[3])

    def items(self) -> list:
        return [(k, self._data[k][0]) for k in self.keys()]

    @property
    def limit(self) -> int:
        """Bytes all shared values can take together (UTF-8 of compact JSON, deleted keys included)."""
        return MAX_SHARED

    @property
    def used(self) -> int:
        """Bytes the shared values take now, measured as ``limit`` is."""
        return _size(self._data)

    @property
    def room(self) -> int:
        """Bytes still free. A ``set`` that would go past ``limit`` raises PeerError and changes nothing."""
        return max(0, MAX_SHARED - self.used)

    def on_change(self, fn):
        """``fn(key, value, by)`` after a value changed, here or on another copy. ``value`` is
        None when it was deleted; ``by`` is the id of the copy that changed it."""
        self._changed.append(fn)
        return fn

    def off_change(self, fn) -> None:
        """Stop calling a function given to ``on_change`` (nothing happens if it is not there)."""
        if fn in self._changed:
            self._changed.remove(fn)

    def bind(self, key: str, target, default=None) -> None:
        """Show ``key`` on a control: its value is pushed now and after every change."""
        self._bound.setdefault(key, []).append((target, default))
        asyncio.create_task(self._show(key))

    async def _show(self, key: str) -> None:
        await self.load()
        for target, default in self._bound.get(key, []):
            try:
                await self._hub.push(target, self.get(key, default), force=True)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self._hub._peer_problem("shared.bind " + key + ": " + str(e), format_error(e))

    # ─── writing ─────────────────────────────────────────────────────────────
    async def set(self, key: str, value) -> None:
        await self._write(key, value, False)

    async def delete(self, key: str) -> None:
        if self._data.get(key) is not None:
            await self._write(key, None, True)

    async def _write(self, key, value, deleted) -> None:
        if not isinstance(key, str) or not key or len(key) > MAX_KEY:
            raise PeerError(f"a shared key is 1 to {MAX_KEY} characters of text")
        await self.load()
        if not fits(key, value):
            raise PeerError(f"one shared value can be at most {MAX_VALUE // 1024} KB")
        self._clock += 1
        writer = self._peers.me if self._peers.available else self._solo
        entry = [value, self._clock, writer, deleted]
        before = self._data.get(key)
        was = _size(self._data)
        self._data[key] = entry
        now = _size(self._data)
        # Over the limit only refuses a change that makes it bigger: a delete or a shorter value is always
        # taken, so a phone whose values are already over (kept under an older measure, or merged near the
        # edge) can always free room.
        if now > MAX_SHARED and now > was:
            if before is None:
                del self._data[key]
            else:
                self._data[key] = before
            raise PeerError(f"shared values can hold at most {MAX_SHARED // 1024} KB together")
        await self._after([key], writer)
        await self._peers._out("set", {"e": [[key] + entry], "s": self.fingerprint()})

    def _merge(self, key, e) -> bool:
        """Take ``e`` if it is newer than what is here. Newer: the higher counter; on a tie the
        higher writer id, so every copy picks the same one."""
        try:
            value, counter, writer, deleted = e
            counter = int(counter)
            writer = str(writer)
        except (TypeError, ValueError):
            return False
        if not isinstance(key, str) or not key or len(key) > 64:
            return False
        have = self._data.get(key)
        if have is not None and (have[1], have[2]) >= (counter, writer):
            return False
        self._data[key] = [value, counter, writer, bool(deleted)]
        if counter > self._clock:
            self._clock = counter
        return True

    async def _after(self, keys, by) -> None:
        await self._hub.store.set(self.STORE_KEY, self._data)
        for key in keys:
            await self._show(key)
            for fn in list(self._changed):
                await self._peers._safely(fn, key, self.get(key), by)

    # ─── meeting other copies ────────────────────────────────────────────────
    def fingerprint(self) -> str:
        """The same text on two copies exactly when they hold the same values."""
        lines = [k + "\x1f" + str(e[1]) + "\x1f" + e[2] for k, e in self._data.items()]
        lines.sort()
        return hexdigest(hashlib.sha256("\x1e".join(lines).encode()))[:16]

    async def _heard(self, peer, env) -> None:
        await self.load()
        if env.get("k") == "set":
            taken, before = [], {}
            for row in env.get("e") or []:
                if isinstance(row, list) and len(row) == 5 and isinstance(row[0], str):
                    had = self._data.get(row[0])
                    if self._merge(row[0], row[1:]):
                        taken.append(row[0])
                        before[row[0]] = had
            if taken and _size(self._data) > MAX_SHARED:
                # It does not fit: this message changes nothing here. What was here before stays as it
                # was (a key that had a value keeps it), and that copy is not asked again until it or
                # this one has something new.
                for key in taken:
                    if before[key] is None:
                        self._data.pop(key, None)
                    else:
                        self._data[key] = before[key]
                taken = []
                peer["refused"] = (env.get("s"), self.fingerprint())
                self._hub._hub_problem("shared", "another copy holds more shared values than fit here ("
                                       + str(MAX_SHARED // 1024) + " KB); its newer values were not taken")
            if taken:
                await self._after(taken, peer["id"])
        theirs = env.get("s")
        if isinstance(theirs, str) and theirs != self.fingerprint():
            if peer.get("refused") == (theirs, self.fingerprint()):
                return                              # nothing changed on either side since it did not fit
            now = monotonic()
            if now - peer["sent"] >= RESEND:        # they lack something of ours, or we of theirs: both send
                peer["sent"] = now
                await self._send_all(peer["id"])

    async def _send_all(self, to: str) -> None:
        rows, size = [], 0
        for key, e in self._data.items():
            row = [key] + e
            n = _size(row)
            if rows and size + n > MAX_MESSAGE - 512:
                await self._peers._out("set", {"e": rows}, to)
                rows, size = [], 0
            rows.append(row)
            size += n
        await self._peers._out("set", {"e": rows, "s": self.fingerprint()}, to)
