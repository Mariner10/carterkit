"""The hub a script gets beside its layout (carterkit.link, carterkit.script), on CPython.

tests/test_phone_script.py runs the same things in the phone engine.
"""
import asyncio

import pytest

from carterkit import HubError, Layout, LinkHub, RecordingLink, ScriptError, Session
from carterkit.testing import FakeHub

COUNTER = '''
from carterkit import Layout

with Layout("Counter", id="counter", cols=2, rows=2) as ui:
    count = ui.label("count", text="0", listen="count", span=[2, 1])
    more = ui.button("more", label="+1", send="more")
    level = ui.slider("level", min=0, max=10, send="level", listen="level")

async def run(hub):
    n = await hub.store.get("n", 0)

    @more.on
    async def on_more(frame):
        nonlocal n
        n += 1
        await hub.store.set("n", n)
        await count.push(str(n))
        return {"n": n}

    @level.on
    def on_level(frame):
        return frame["value"] * 2

    await count.push(str(n))
'''


def run(coro):
    return asyncio.run(coro)


def make_ui():
    with Layout("T", id="t", cols=2, rows=2) as ui:
        ui.gauge("g", listen="g")
        ui.button("b", send="tap")
        with ui.group("deck", dynamic="deck_fill", id="deck"):
            pass
    return ui


def test_push_and_on_match_the_computer_hub():
    """One script body, two hubs: the frames are the same."""
    async def body(hub, deliver):
        seen = []
        hub.on("b", lambda f: seen.append(f))
        await hub.push("g", 5)
        await hub.push("g", 5)                     # identical: skipped on both
        await hub.push("g", 5, force=True)
        await hub.fill("deck", [{"type": "label", "id": "x1", "text": "a"}])
        await deliver({"msg_type": "tap", "value": 1})
        return seen

    async def on_link():
        link = RecordingLink()
        hub = LinkHub(make_ui(), link)
        seen = await body(hub, lambda f: hub.handle({"t": "event", "frame": f}))
        return link.frames(), seen

    async def on_computer():
        fake = FakeHub(make_ui())
        seen = await body(fake.hub, fake.dispatch)
        # the relay client stamps each frame (_sentAt); that is transport, not the hub
        return [{k: v for k, v in f.items() if not k.startswith("_")} for f in fake.frames()], seen

    assert run(on_link()) == run(on_computer())


def test_a_script_runs_stores_and_answers():
    async def go():
        link = RecordingLink()
        s = Session(COUNTER, link).start()
        await s.finished.wait()
        assert link.of("layout")[0]["layout"]["id"] == "counter"
        assert link.frames() == [{"count": "0"}]
        frame, routed = s.hub.sent_by("more")
        assert frame["msg_type"] == "more" and routed is None
        await s.handle({"t": "event", "frame": frame, "id": 7})
        await s.handle({"t": "event", "frame": frame})
        assert link.frames()[-1] == {"count": "2"} and link.stored == {"n": 2}
        assert link.of("result") == [{"t": "result", "id": 7, "value": None}]
        await s.stop()
        again = Session(COUNTER, link).start()       # the store outlives the session
        await again.finished.wait()
        assert link.frames()[-1] == {"count": "2"}
        await again.stop()
    run(go())


def test_sent_by_fills_the_value():
    hub = LinkHub(Session(COUNTER, RecordingLink()).hub.layout, RecordingLink())
    frame, routed = hub.sent_by("level", 4)
    assert frame == {"msg_type": "level", "value": 4} and routed is None
    with pytest.raises(HubError):
        hub.sent_by("count")


def test_a_handler_that_raises_is_reported_and_the_script_lives():
    src = COUNTER.replace("n += 1", "n += 1\n        raise ValueError('boom')")

    async def go():
        link = RecordingLink()
        s = Session(src, link).start()
        await s.finished.wait()
        frame, _ = s.hub.sent_by("more")
        await s.handle({"t": "event", "frame": frame, "id": 1})
        err = link.of("error")
        assert len(err) == 1 and err[0]["where"] == "handler" and "boom" in err[0]["text"]
        assert "ValueError" in err[0]["trace"] and not link.of("result")
        await s.hub.push("count", "still here")
        assert link.frames()[-1] == {"count": "still here"}
    run(go())


def test_run_that_raises_is_reported():
    async def go():
        link = RecordingLink()
        s = Session("async def run(hub):\n    raise RuntimeError('no')\n", link, layout={"tabs": []}).start()
        await s.finished.wait()
        assert link.of("error")[0]["where"] == "run" and s.failed is not None and not link.of("done")
    run(go())


def test_script_problems():
    link = RecordingLink()
    with pytest.raises(ScriptError, match="SyntaxError"):
        Session("def (:\n", link)
    with pytest.raises(ScriptError, match="no layout"):
        Session("x = 1\n", link)
    with pytest.raises(ScriptError, match="several"):
        Session("from carterkit import Layout\na = Layout('a')\nb = Layout('b')\n", link)
    s = Session("from carterkit import Layout\na = Layout('a')\nui = Layout('b')\n", link)
    assert s.layout["name"] == "b"


def test_layout_from_the_package_and_controls_by_id():
    layout = make_ui().layout
    src = "async def run(hub):\n    await hub.push('g', 3)\n    hub.on('b', lambda f: None)\n"

    async def go():
        link = RecordingLink()
        s = Session(src, link, layout=layout).start()
        await s.finished.wait()
        assert link.frames() == [{"g": 3}] and link.of("done")
    run(go())


def test_fetch_goes_only_to_declared_hosts():
    async def go():
        link = RecordingLink({"fetch": lambda a: {"status": 200, "headers": {"x": "1"},
                                                  "text": '{"temp": 4, "url": "%s"}' % a["url"]}})
        hub = LinkHub(make_ui(), link, fetch_hosts=["api.example.com", "*.cdn.example.com"])
        r = await hub.fetch("https://api.example.com/now", json={"a": 1})
        assert r.ok and r.status == 200 and r.json()["temp"] == 4 and r.headers == {"x": "1"}
        call = link.of("call")[0]
        assert call["op"] == "fetch" and call["args"]["method"] == "GET"
        assert call["args"]["body"] == '{"a": 1}' and call["args"]["headers"]["Content-Type"] == "application/json"
        assert (await hub.fetch("https://a.cdn.example.com/x")).ok
        for bad in ("https://evil.example.org/", "https://cdn.example.com/", "https://api.example.com.evil.org/",
                    "ftp://api.example.com/", "file:///etc/passwd"):
            with pytest.raises(HubError):
                await hub.fetch(bad)
        assert len(link.of("call")) == 2
        with pytest.raises(HubError, match="no answer"):
            await hub._hub_call("launch", {})
    run(go())


def test_store_values_and_notify():
    async def go():
        link = RecordingLink()
        hub = LinkHub(make_ui(), link)
        assert await hub.store.get("a") is None and await hub.store.get("a", 3) == 3
        await hub.store.set("a", {"k": [1, 2]})
        await hub.store.set("b", 1)
        assert await hub.store.get("a") == {"k": [1, 2]} and await hub.store.keys() == ["a", "b"]
        await hub.store.delete("a")
        assert await hub.store.keys() == ["b"]
        with pytest.raises(TypeError):
            await hub.store.set("c", object())
        await hub.notify("Door", "open", sound="default")
        assert link.of("notify") == [{"t": "notify", "title": "Door", "body": "open", "options": {"sound": "default"}}]
    run(go())


def test_control_handles_need_a_hub_and_release_it():
    async def go():
        ui = make_ui()
        async with LinkHub(ui, RecordingLink()) as hub:
            assert ui._active_hub is hub and hub.validate() == []
        assert ui._active_hub is None
    run(go())


def test_computer_hub_has_fetch_and_store(tmp_path, monkeypatch):
    """hub.store and hub.fetch on carterkit.Hub: a file and urllib, same calls."""
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = ('{"key": "%s"}' % self.headers.get("X-Api-Key")).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CARTER_SECRET_WEATHER_KEY", "s3")

    async def go():
        fake = FakeHub(make_ui())
        hub = fake.hub
        await hub.store.set("n", 4)
        assert await hub.store.get("n") == 4
        assert (tmp_path / ".carterkit" / "store" / "t.json").read_text() == '{"n": 4}'
        r = await hub.fetch(f"http://127.0.0.1:{srv.server_port}/x", headers={"X-Api-Key": "{{secret:weather_key}}"})
        assert r.json() == {"key": "s3"}
        with pytest.raises(HubError, match="not set"):
            await hub.fetch(f"http://127.0.0.1:{srv.server_port}/x", headers={"K": "{{secret:other}}"})
        hub.fetch_hosts = ["api.example.com"]
        with pytest.raises(HubError, match="declared"):
            await hub.fetch(f"http://127.0.0.1:{srv.server_port}/x")
    try:
        run(go())
    finally:
        srv.shutdown()
