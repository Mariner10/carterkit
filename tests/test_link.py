"""The hub a script gets beside its layout (carterkit.script, carterkit.script), on CPython.

tests/test_phone_script.py runs the same things in the phone engine.
"""
import asyncio

import pytest

from carterkit.layout import Layout
from carterkit import HubError, Session
from carterkit.script import LinkHub, RecordingLink, ScriptError
from carterkit.testing import FakeHub

COUNTER = '''
from carterkit.layout import Layout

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
        assert link.of("result") == [{"t": "result", "id": 7, "value": {"n": 1}}]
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
        link = RecordingLink(errors=True)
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
        link = RecordingLink(errors=True)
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
        Session("from carterkit.layout import Layout\na = Layout('a')\nb = Layout('b')\n", link)
    s = Session("from carterkit.layout import Layout\na = Layout('a')\nui = Layout('b')\n", link)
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


# ─── confirm, sheets, pages, progress, toast, haptic, log: the same calls as on a computer ───
def link_hub(answers=None, **kw):
    link = RecordingLink(answers, **kw)
    return link, LinkHub(make_ui(), link, name="kit")


@pytest.mark.parametrize("choice", ["confirm", "cancel"])
def test_confirm_returns_what_the_person_chose(choice):
    async def go():
        link, hub = link_hub(answer=choice)
        got = await hub.confirm("Remove?", "Later", confirm_label="Remove", destructive=True)
        assert link.of("call")[0]["op"] == "route" and link.of("call")[0]["args"]["type"] == "prompt"
        return got, link.routed("prompt")[0]
    got, p = run(go())
    assert got == choice and len(p.pop("id")) == 16
    assert p == {"title": "Remove?", "message": "Later", "hub": "kit", "from": "kit", "timeoutS": 60,
                 "confirm": {"label": "Remove", "role": "destructive"}, "cancel": {"label": "Cancel"}}


def test_confirm_busy_refused_and_timeout(monkeypatch):
    async def ask(reply=None, **kw):
        link, hub = link_hub({"route": reply} if reply else None, **kw)
        try:
            return await hub.confirm("t", timeout_s=1)
        finally:
            assert not hub._prompt_waiters
    assert run(ask({"ok": False, "reason": "busy"})) == "busy"
    with pytest.raises(HubError, match="refused the prompt: not-hub"):
        run(ask({"ok": False, "reason": "not-hub"}))

    def no_app(args):
        raise ValueError("no app")
    with pytest.raises(HubError, match="route: no app"):          # the outside could not route it
        run(ask(no_app))

    real = asyncio.wait_for

    async def quick(waiting, t):
        assert t == 5 + 5                      # timeout_s clamped to 5, plus grace
        return await real(waiting, 0.05)
    monkeypatch.setattr(asyncio, "wait_for", quick)
    assert run(ask(answer=None)) == "timeout"


def test_toast_and_its_action_reply():
    async def go():
        link, hub = link_hub({"route": {"ok": True, "queued": 1}})
        tapped = []
        assert await hub.toast("Saved", "All of it", style="success", haptic="success") == {"ok": True, "queued": 1}
        await hub.toast("Undo?", action=("Undo", "reply"), on_action=tapped.append, id="t1")
        await hub.handle({"t": "event", "frame": {"msg_type": "toast_reply", "id": "t1", "choice": "shown"}})
        await hub.handle({"t": "event", "frame": {"msg_type": "toast_reply", "id": "t1", "choice": "action"}})
        with pytest.raises(HubError, match="style must be one of"):
            await hub.toast("x", style="loud")
        return link.routed("toast"), tapped
    toasts, tapped = run(go())
    assert toasts == [
        {"title": "Saved", "message": "All of it", "style": "success", "haptic": "success", "hub": "kit", "from": "kit"},
        {"id": "t1", "title": "Undo?", "action": {"label": "Undo", "reply": True}, "hub": "kit", "from": "kit"}]
    assert tapped == [{"msg_type": "toast_reply", "id": "t1", "choice": "action"}]


def test_haptic():
    async def go():
        link, hub = link_hub({"route": lambda args: {"ok": True, "played": args["payload"]["pattern"] == "light"}})
        got = [await hub.haptic("light"), await hub.haptic("heavy")]
        with pytest.raises(HubError):
            await hub.haptic("buzz")
        return got, link.routed("haptic")
    got, sent = run(go())
    assert got == [True, False]
    assert sent == [{"pattern": "light", "hub": "kit", "from": "kit"}, {"pattern": "heavy", "hub": "kit", "from": "kit"}]


def test_progress_task_opens_coalesces_and_finishes():
    async def go():
        link, hub = link_hub()
        hub.progress_min_interval = 0.05
        async with hub.progress("Copying", total=10, unit="items", id="p1") as task:
            for n in range(1, 6):
                assert await task.update(done=n) is None          # inside the gap: held back
            await asyncio.sleep(0.12)
            await task.finish("Copied", haptic="success")
        assert not hub._surfaces_live["progress"]
        return link.routed("progress")
    first, middle, last = run(go())
    assert first == {"id": "p1", "title": "Copying", "unit": "items", "total": 10, "hub": "kit", "from": "kit"}
    assert middle["done"] == 5 and "state" not in middle          # five updates, one frame, the newest
    assert last["state"] == "done" and last["result"] == {"message": "Copied", "haptic": "success"}


def test_progress_task_the_person_cancels():
    async def go():
        link, hub = link_hub()
        task = await hub.progress("Copying", cancellable=True, id="p2")
        told = []
        task.on_cancel(lambda t: told.append(t.id))
        await hub.handle({"t": "event", "frame": {"msg_type": "progress_reply", "id": "p2", "choice": "cancel",
                                                  "to": "someone else"}})
        assert not task.cancelled
        await hub.handle({"t": "event", "frame": {"msg_type": "progress_reply", "id": "p2", "choice": "cancel",
                                                  "to": "kit"}})
        assert task.cancelled and told == ["p2"]
        await task.cancelled_ok("Stopped")
        assert task.ended and await task.update(done=1) is None
        return link.routed("progress")
    first, last = run(go())
    assert first["cancel"] == {} and last["state"] == "cancelled" and last["result"] == {"message": "Stopped"}


def test_progress_the_app_ended_or_turned_away():
    async def go():
        link, hub = link_hub({"route": {"ok": False, "reason": "ended"}})
        task = await hub.progress("Gone", id="p3")
        link2, hub2 = link_hub({"route": {"ok": False, "reason": "off"}})
        with pytest.raises(HubError, match="refused the progress: off"):
            await hub2.progress("Off", id="p4")
        return task
    assert run(go()).ended


def test_sheets_open_and_close():
    async def go():
        link, hub = link_hub({"route": lambda args: {"ok": True, "closed": True} if args["payload"].get("close")
                              else {"ok": True}})
        closed = []
        hub.on("sheet_closed", closed.append)
        sid = await hub.open_sheet(group_id="deck", title="Deck", style="sheet")
        own = await hub.open_sheet(group={"grid": {"columns": 1}, "children": []}, id="mine")
        assert await hub.close_sheet(sid) is True
        await hub.handle({"t": "event", "frame": {"msg_type": "sheet_closed", "id": sid, "reason": "hub"}})
        with pytest.raises(HubError, match="exactly one"):
            await hub.open_sheet()
        return sid, own, link.routed("sheet"), closed
    sid, own, sheets, closed = run(go())
    assert len(sid) == 16 and own == "mine"
    assert sheets == [
        {"id": sid, "groupId": "deck", "title": "Deck", "style": "sheet", "from": "kit"},
        {"id": "mine", "group": {"type": "group", "grid": {"columns": 1}, "children": []}, "from": "kit"},
        {"id": sid, "close": True, "from": "kit"}]
    assert closed == [{"msg_type": "sheet_closed", "id": sid, "reason": "hub"}]

    async def refused():
        link, hub = link_hub({"route": {"ok": False, "reason": "busy"}})
        await hub.open_sheet(group_id="deck")
    with pytest.raises(HubError, match="refused the sheet: busy"):
        run(refused())


def paged_ui():
    with Layout("L", id="l", cols=2, rows=2) as ui:
        ui.list("catalogue", paging={
            "pageSize": 2, "replyType": "catalogue_page",
            "request": {"event": "broadcast_request",
                        "payload": {"msg_type": "catalogue_more", "offset": "{{offset}}", "limit": "{{limit}}",
                                    "query": "{{query}}", "req": "{{req}}"}}})
    return ui


def test_pages_answers_a_paged_list():
    rows = ["a", "b", "c"]

    async def go():
        link = RecordingLink()
        hub = LinkHub(paged_ui(), link, name="kit")

        @hub.pages("catalogue")
        async def page(offset, limit, cursor, query):
            return rows[offset:offset + limit], None, len(rows)
        for offset in (0, 2):
            await hub.handle({"t": "event", "frame": {"msg_type": "catalogue_more", "offset": offset, "limit": 2,
                                                      "query": "", "req": "r%d" % offset}})
        return link.frames("catalogue_page")
    one, two = run(go())
    assert one == {"msg_type": "catalogue_page", "req": "r0", "items": ["a", "b"], "offset": 0, "query": "",
                   "total": 3, "more": True}
    assert two["items"] == ["c"] and two["more"] is False and two["req"] == "r2"


def test_surfaces_send_the_same_payloads_as_the_computer_hub():
    """One body, two hubs: what is routed to the app is the same, message for message."""
    async def body(hub):
        hub.progress_min_interval = 0.05
        assert await hub.confirm("Remove?", "Later", destructive=True, timeout_s=30) == "confirm"
        await hub.toast("Saved", style="success", duration_s=3, action=("Show", {"log": "build"}), id="t1")
        await hub.haptic("success")
        stream = hub.log("build", title="Build")
        async with hub.progress("Building", total=3, unit="items", step=(1, 2, "Compile"), cancellable=True,
                                ask="Stop?", log=stream, id="p1") as task:
            await task.update(done=1)
            await task.update(done=2, detail="Linking")
            await asyncio.sleep(0.1)
            await stream.info("compiled")
            await stream.close()
            await task.pause()
            await task.finish("Built")
        sid = await hub.open_sheet(group_id="deck", title="Deck", id="s1")
        await hub.close_sheet(sid)

    def plain(routed):
        out = {}
        for kind in ("prompt", "toast", "haptic", "progress", "log", "sheet"):
            out[kind] = routed(kind)
            for payload in out[kind]:
                if kind == "prompt":
                    assert len(payload.pop("id")) == 16            # random on both
                for line in payload.get("lines") or []:
                    assert line.pop("at") > 0                      # the time it was written
        return out

    async def on_link():
        link, hub = link_hub()
        await body(hub)
        assert [c["op"] for c in link.of("call")] == ["route"] * len(link.of("call"))
        return plain(link.routed)

    async def on_computer():
        fake = FakeHub(make_ui(), name="kit")
        await body(fake.hub)
        return plain(fake.routed)

    linked, computer = run(on_link()), run(on_computer())
    assert linked == computer
    assert [len(linked[k]) for k in ("prompt", "toast", "haptic", "progress", "log", "sheet")] == [1, 1, 1, 4, 2, 2]


def test_computer_only_calls_are_not_on_the_link_hub():
    link, hub = link_hub()
    for name in ("confirm_sync", "toast_sync", "haptic_sync", "customize_store", "with_overlay"):
        assert not hasattr(hub, name), name
    assert not hasattr(hub.progress("x"), "update_sync") and not hasattr(hub.log("l"), "handler")


def test_a_call_nobody_answers_ends_with_an_error():
    """The app must answer every call; a script still never waits forever."""
    class Silent(RecordingLink):
        def post(self, message):
            self.posted.append(message)

    async def go():
        hub = LinkHub(make_ui(), Silent())
        hub.call_timeout = 0.05
        for call in (hub.store.get("a"), hub.fetch("https://api.example.com/", timeout=0.01), hub.haptic("light")):
            with pytest.raises(HubError, match="no answer"):
                await call
        assert hub._calls == {}
    run(go())


def test_what_arrives_while_run_is_still_setting_up_waits_for_its_handlers():
    source = '''
from carterkit.layout import Layout

with Layout("T", id="t", cols=1, rows=2) as ui:
    count = ui.label("count", text="0", listen="count")
    more = ui.button("more", label="+1", send="more")

async def run(hub):
    n = await hub.store.get("n", 0)          # the first wait: nothing is registered before it returns

    @more.on
    async def _(frame):
        await count.push("pressed")
'''
    async def go():
        link = RecordingLink()
        s = Session(source, link).start()
        await s.handle({"t": "event", "frame": {"msg_type": "more"}})     # a press in the first instant
        assert [f.get("count") for f in link.frames()] == ["pressed"]
        await s.stop()
    run(go())


def test_a_spawned_task_that_raises_is_reported_and_stops_with_the_layout():
    async def go():
        with Layout("T", id="t", cols=1, rows=1) as layout:
            layout.label("n", listen="n")
        hub = LinkHub(layout, RecordingLink())
        assert hub.woken is None and LinkHub(layout, RecordingLink(), woken="refresh").woken == "refresh"

        async def broken():
            raise ValueError("oops")

        async def forever():
            while True:
                await asyncio.sleep(0.01)
        hub.spawn(broken())
        task = hub.spawn(forever())
        await asyncio.sleep(0.03)
        assert [(m["where"], m["text"]) for m in hub.link.of("error")] == [("task", "ValueError: oops")]
        await hub.close()
        await asyncio.sleep(0.02)
        assert task.done()
    run(go())
