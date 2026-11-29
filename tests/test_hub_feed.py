"""hub.feed: a source on the web, read again and again, shown with how fresh it is."""
import asyncio
import json

import pytest

from carterkit.layout import Layout
from carterkit import HubError
from carterkit._compat import iso_utc
from carterkit.script import LinkHub, RecordingLink


class Web:
    """The outside for a test: a clock that only moves when told, and a source that can fail."""

    def __init__(self):
        self.epoch = 1795901400.0                    # 2026-11-28T21:30:00Z
        self.answer = {"status": 200, "headers": {}, "text": json.dumps({"kp": 3})}
        self.asked = 0

    def answers(self):
        def fetch(args):
            self.asked += 1
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
        return {"fetch": fetch, "time.now": lambda args: {"epoch": self.epoch, "offset": 0, "hour": 0, "minute": 0, "second": 0}}


def make(web, stored=None):
    with Layout("Aurora", id="aurora", cols=1, rows=1) as ui:
        ui.gauge("kp", listen="feed")
    link = RecordingLink(web.answers())
    if stored:
        link.stored.update(json.loads(json.dumps(stored)))
    return LinkHub(ui, link)


async def settle():
    for _ in range(30):
        await asyncio.sleep(0)


def test_iso_utc():
    assert iso_utc(0) == "1970-01-01T00:00:00Z" and iso_utc(1795901400) == "2026-11-28T21:30:00Z"
    assert iso_utc(951782400) == "2000-02-29T00:00:00Z" and iso_utc(1709251199) == "2024-02-29T23:59:59Z"


def test_a_feed_shows_live_values_and_keeps_them_for_next_time():
    async def go():
        web = Web()
        hub = make(web)

        @hub.feed("https://api.example.com/kp", every=900, empty={"gauge": None, "rows": []})
        def _(raw):
            return {"gauge": raw["kp"], "headline": "Earth's magnetic field"}

        await settle()
        frame = hub.link.frames()[-1]
        assert frame["gauge"] == 3 and frame["status"] == "LIVE" and frame["msg_type"] == "feed" and frame["rows"] == []
        assert frame["fetched_at"] == "2026-11-28T21:30:00Z" and frame["freshness"] == "Retrieved 2026-11-28T21:30:00Z"
        assert hub.link.stored["_feed:feed"]["frame"]["gauge"] == 3 and hub.feeds["feed"].frame is frame
        kept = dict(hub.link.stored)
        await hub.close()

        # opened again ten minutes later, with no network: last time's values at once, no request yet
        web.epoch += 600
        web.answer = RuntimeError("offline")
        again = make(web, kept)
        again.feed("https://api.example.com/kp", lambda raw: {"gauge": raw["kp"]}, every=900)
        await settle()
        assert [f["status"] for f in again.link.frames()] == ["LIVE"] and web.asked == 1
        # the person pulls to refresh: the source fails, the values stay and are marked stale
        await again.feeds["feed"].refresh()
        last = again.link.frames()[-1]
        assert last["status"] == "STALE" and last["gauge"] == 3 and "last read 2026-11-28T21:30:00Z" in last["freshness"]
        await again.close()

        # opened a day later: old values are shown as stale at once, then the fresh ones
        web.epoch += 86400
        web.answer = {"status": 200, "headers": {}, "text": json.dumps({"kp": 7})}
        later = make(web, kept)
        later.feed("https://api.example.com/kp", lambda raw: {"gauge": raw["kp"]}, every=900)
        await settle()
        assert [(f["status"], f["gauge"]) for f in later.link.frames()] == [("STALE", 3), ("LIVE", 7)]
        await later.close()
    asyncio.run(go())


def test_with_nothing_stored_a_failing_source_shows_the_empty_screen_as_unavailable():
    async def go():
        web = Web()
        web.answer = {"status": 503, "headers": {"retry-after": "120"}, "text": "busy"}
        hub = make(web)
        feed_fn = lambda raw: {"gauge": raw["kp"]}
        hub.feed("https://api.example.com/kp", feed_fn, every=900, empty={"gauge": None, "headline": "No records returned"})
        await settle()
        frame = hub.link.frames()[-1]
        assert frame["status"] == "UNAVAILABLE" and frame["gauge"] is None and frame["headline"] == "No records returned"
        assert frame["failure_reason"].endswith("the source answered 503") and "_feed:feed" not in hub.link.stored
        assert await hub.feeds["feed"].refresh() == 120          # the source said when to come back
        # an answer the function cannot read is a failure too, not a crash
        web.answer = {"status": 200, "headers": {}, "text": "{}"}
        await hub.feeds["feed"].refresh()
        assert "could not be read (KeyError)" in hub.link.frames()[-1]["failure_reason"]
        await hub.close()
    asyncio.run(go())


def test_text_sources_names_wake_and_rules():
    async def go():
        web = Web()
        web.answer = {"status": 200, "headers": {}, "text": "#YY MM\n2026 11\n"}
        hub = make(web)
        hub.feed("https://data.example.com/buoy.txt", lambda text: {"lines": len(text.splitlines())}, text=True, name="buoy")
        hub.feed("https://api.example.com/kp", lambda raw: {"n": 1}, text=True, name="other", every=3600)
        await settle()
        assert {f["msg_type"]: f.get("lines") for f in hub.link.frames()} == {"buoy": 2, "other": None}
        with pytest.raises(HubError, match="already a feed named 'buoy'"):
            hub.feed("https://x.example.com", lambda raw: {}, name="buoy")
        with pytest.raises(HubError, match="at least 60 seconds"):
            hub.feed("https://x.example.com", lambda raw: {}, every=5, name="fast")
        asked = web.asked
        await hub.handle({"t": "wake", "reason": "refresh", "id": 1})       # a background wake reads every feed once
        assert web.asked == asked + 2 and hub.link.of("result")[-1]["value"] == {"handlers": 1}
        # two refreshes at once share one request
        asked = web.asked
        await asyncio.gather(hub.feeds["buoy"].refresh(), hub.feeds["buoy"].refresh())
        assert web.asked == asked + 1
        await hub.close()
    asyncio.run(go())
