"""Hub-served history: ``hub.history`` providers and the ``hub.record`` ring store.

Mixed into :class:`carterkit.hub.Hub`. The phone asks two routed requests:

* ``history_series`` -> ``{ok, series: [{id, name, unit, kind, earliest, latest}]}``
* ``history_query`` ``{series, from, to, limit, downsample, cursor}`` ->
  ``{ok, series, points: [[t, v], ...] | events: [...], cursor, truncated, step}``
  or ``{ok: False, error: unknown-series | range-too-large | busy}``.

    hub.history("temp", lambda frm, to, limit, step: [(t, v), ...], unit="C")
    hub.record("temp", 21.5)              # feeds the built-in store, which auto-provides

``kind="numeric"`` points are ``(t, value)``; ``kind="event"`` entries are dicts with a ``t``.
The hub downsamples numeric series itself (bucket mean) to ``limit`` points.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import sqlite3
import threading
import time
from collections import deque

log = logging.getLogger("carterkit.hub")

KINDS = ("numeric", "event")
DEFAULT_LIMIT = 500
MAX_LIMIT = 5000
MAX_RANGE_POINTS = 200_000   # raw points one query may scan before range-too-large
MAX_INFLIGHT = 4
RING_SIZE = 10_000


def _err(code):
    return {"ok": False, "error": code}


def _num(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


class HistoryStore:
    """Bounded in-memory ring per series, optionally mirrored to a sqlite file."""

    def __init__(self, path=None, ring=RING_SIZE):
        self._ring = ring
        self._rings: dict[str, deque] = {}
        self._lock = threading.Lock()
        self._db = None
        if path:
            self._db = sqlite3.connect(str(path), check_same_thread=False)
            self._db.execute("CREATE TABLE IF NOT EXISTS history "
                             "(series TEXT NOT NULL, t REAL NOT NULL, v TEXT NOT NULL)")
            self._db.execute("CREATE INDEX IF NOT EXISTS history_st ON history(series, t)")
            self._db.commit()
            for (s,) in self._db.execute("SELECT DISTINCT series FROM history").fetchall():
                rows = self._db.execute(
                    "SELECT t, v FROM history WHERE series=? ORDER BY t DESC LIMIT ?",
                    (s, ring)).fetchall()
                self._rings[s] = deque(((t, json.loads(v)) for t, v in reversed(rows)), maxlen=ring)

    def add(self, series, value, t=None):
        t = time.time() if t is None else float(t)
        with self._lock:
            self._rings.setdefault(series, deque(maxlen=self._ring)).append((t, value))
            if self._db is not None:
                self._db.execute("INSERT INTO history VALUES (?,?,?)", (series, t, json.dumps(value)))
                self._db.commit()

    def has(self, series):
        return series in self._rings

    def bounds(self, series):
        with self._lock:
            r = self._rings.get(series)
            return (r[0][0], r[-1][0]) if r else (None, None)

    def query(self, series, frm, to, limit, step=None):
        with self._lock:
            return [(t, v) for t, v in self._rings.get(series, ()) if frm <= t <= to]


def downsample(points, limit, step=None):
    """Bucket-mean ``[(t, v), ...]`` into ``step``-second buckets (or enough to fit
    ``limit``). Returns ``(points, step_used)``; ``step_used`` is None when untouched."""
    pts = [(float(t), v) for t, v in points if _num(v) is not None]
    if not pts:
        return [], None
    if step is None:
        if len(pts) <= limit:
            return pts, None
        span = pts[-1][0] - pts[0][0]
        step = max(span / limit, 1e-6)
    out, cur, acc, n = [], None, 0.0, 0
    t0 = pts[0][0]
    for t, v in pts:
        b = int((t - t0) // step)
        if cur is not None and b != cur:
            out.append((t0 + cur * step, acc / n))
            acc, n = 0.0, 0
        cur = b
        acc += float(v)
        n += 1
    if n:
        out.append((t0 + cur * step, acc / n))
    return out, step


class HubHistory:
    """``hub.history`` / ``hub.record`` and the two routed handlers."""

    def _hist(self):
        st = self.__dict__.get("_history")
        if st is None:
            st = self._history = {"series": {}, "store": None, "armed": False, "inflight": 0}
        return st

    def _arm_history(self):
        st = self._hist()
        if st["armed"]:
            return
        st["armed"] = True
        self.client.on("history_series", self._on_history_series)
        self.client.on("history_query", self._on_history_query)

    def history(self, series, fn=None, *, name=None, unit=None, kind="numeric"):
        """Register a provider ``fn(from, to, limit, step)`` returning ``[(t, v), ...]``
        (numeric) or a list of event dicts (kind="event"); sync or async. Decorator-usable:
        ``@hub.history("temp", unit="C")``."""
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        if fn is None:
            return lambda f: self.history(series, f, name=name, unit=unit, kind=kind) or f
        self._hist()["series"][series] = {"id": series, "name": name or series, "unit": unit,
                                          "kind": kind, "fn": fn}
        self._arm_history()
        return fn

    def record(self, series, value, t=None, *, name=None, unit=None, kind="numeric",
               path=None, ring=RING_SIZE):
        """Feed the built-in store (a bounded ring; ``path`` adds a sqlite file, honored on
        the first call). The series then answers history queries with no provider."""
        st = self._hist()
        if st["store"] is None:
            st["store"] = HistoryStore(path, ring)
        if series not in st["series"]:
            st["series"][series] = {"id": series, "name": name or series, "unit": unit,
                                    "kind": kind, "fn": None}
            self._arm_history()
        st["store"].add(series, value, t)

    async def _hist_points(self, meta, frm, to, limit, step):
        fn = meta["fn"]
        if fn is None:
            return self._hist()["store"].query(meta["id"], frm, to, limit, step)
        res = fn(frm, to, limit, step)
        if inspect.isawaitable(res):
            res = await res
        return list(res or [])

    def _on_history_series(self, data):
        out = []
        st = self._hist()
        for meta in st["series"].values():
            earliest = latest = None
            if meta["fn"] is None and st["store"] is not None:
                earliest, latest = st["store"].bounds(meta["id"])
            out.append({"id": meta["id"], "name": meta["name"], "unit": meta["unit"],
                        "kind": meta["kind"], "earliest": earliest, "latest": latest})
        return {"ok": True, "series": out}

    async def _on_history_query(self, data):
        st = self._hist()
        data = data if isinstance(data, dict) else {}
        meta = st["series"].get(data.get("series"))
        if meta is None:
            return _err("unknown-series")
        if st["inflight"] >= MAX_INFLIGHT:
            return _err("busy")
        now = time.time()
        to = _num(data.get("to"), now)
        frm = _num(data.get("from"), to - 86400)
        limit = min(max(int(_num(data.get("limit"), DEFAULT_LIMIT)), 1), MAX_LIMIT)
        ds = data.get("downsample", "auto")
        step = None if ds in ("auto", "none", None) else _num(ds)
        if frm > to:
            return _err("range-too-large")
        st["inflight"] += 1
        try:
            raw = await self._hist_points(meta, frm, to, limit, step)
        except Exception as exc:   # a provider fault must not kill the hub
            log.warning("history provider %r failed: %s", meta["id"], exc)
            return _err("busy")
        finally:
            st["inflight"] -= 1
        if len(raw) > MAX_RANGE_POINTS:
            return _err("range-too-large")
        cursor = _num(data.get("cursor"))
        if meta["kind"] == "event":
            ev = [e for e in raw if cursor is None or _num(e.get("t"), 0) > cursor]
            trunc = len(ev) > limit
            ev = ev[:limit]
            nxt = _num(ev[-1].get("t")) if (trunc and ev) else None
            return {"ok": True, "series": meta["id"], "events": ev, "cursor": nxt,
                    "truncated": trunc, "step": None}
        if cursor is not None:
            raw = [p for p in raw if p[0] > cursor]
        pts, used = (raw, None) if ds == "none" else downsample(raw, limit, step)
        trunc = len(pts) > limit
        pts = pts[:limit]
        nxt = pts[-1][0] if (trunc and pts) else None
        return {"ok": True, "series": meta["id"], "points": [[t, v] for t, v in pts],
                "cursor": nxt, "truncated": trunc, "step": used}
