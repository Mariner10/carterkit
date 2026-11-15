"""Hub history: providers, the ring store, downsampling and the routed handlers."""
import asyncio

from carterkit.history import HubHistory, downsample


class _Client:
    def __init__(self):
        self.handlers = {}

    def on(self, t, f):
        self.handlers[t] = f


class _Hub(HubHistory):
    def __init__(self):
        self.client = _Client()


def _q(hub, **kw):
    return asyncio.run(hub._on_history_query(kw))


def test_record_series_and_query():
    h = _Hub()
    for i in range(10):
        h.record("temp", float(i), t=100 + i, unit="C")
    assert set(h.client.handlers) == {"history_series", "history_query"}
    s = h._on_history_series({})["series"][0]
    assert (s["id"], s["unit"], s["kind"], s["earliest"], s["latest"]) == ("temp", "C", "numeric", 100, 109)
    r = _q(h, series="temp", **{"from": 0, "to": 1000}, limit=100)
    assert r["ok"] and len(r["points"]) == 10 and not r["truncated"]


def test_downsample_bucket_mean():
    pts, step = downsample([(i, float(i)) for i in range(100)], 10)
    assert len(pts) <= 11 and step
    assert abs(pts[0][1] - 4.5) < 1.0


def test_provider_errors_and_none():
    h = _Hub()
    h.history("x", lambda f, t, l, s: [(1, 1.0), (2, 2.0)])
    assert _q(h, series="nope") == {"ok": False, "error": "unknown-series"}
    r = _q(h, series="x", downsample="none", **{"from": 0, "to": 10})
    assert r["points"] == [[1.0, 1.0], [2.0, 2.0]]


def test_event_kind_cursor():
    h = _Hub()
    h.history("ev", lambda f, t, l, s: [{"t": i, "msg": "m"} for i in range(5)], kind="event")
    r = _q(h, series="ev", limit=2, **{"from": 0, "to": 10})
    assert len(r["events"]) == 2 and r["truncated"] and r["cursor"] == 1
    r2 = _q(h, series="ev", limit=10, cursor=1, **{"from": 0, "to": 10})
    assert [e["t"] for e in r2["events"]] == [2, 3, 4]


def test_sqlite_persists(tmp_path):
    p = tmp_path / "h.db"
    h = _Hub()
    h.record("a", 1.0, t=5, path=p)
    h2 = _Hub()
    h2.record("a", 2.0, t=6, path=p)
    assert len(_q(h2, series="a", **{"from": 0, "to": 100})["points"]) == 2
