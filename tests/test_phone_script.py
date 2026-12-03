"""Scripts run in the phone engine the way they run on a computer.

Needs the MicroPython test engine (``CARTERKIT_MICROPYTHON``; see scripts/phone_engine/).
"""
import asyncio
import http.server
import json
import os
import shutil
import threading
from pathlib import Path

import pytest

from carterkit import Session, cli, phone
from carterkit.script import RecordingLink
from carterkit.phone import PhoneError, PhoneRun

ROOT = Path(__file__).resolve().parent.parent
ENGINE = phone.find_engine()
pytestmark = pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")


def run(coro):
    return asyncio.run(coro)


def write(tmp_path, source, name="main.py"):
    p = tmp_path / name
    p.write_text(source)
    return str(p)


async def settle(r, n, kind="frame", timeout=10.0):
    """Wait until the run has posted ``n`` messages of one kind."""
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while len(r.of(kind)) < n and loop.time() < end and r.returncode is None:
        await asyncio.sleep(0.01)
    assert len(r.of(kind)) >= n, (r.messages[-5:], r.stderr[-2000:])


SCRIPT = '''
import asyncio
from carterkit.layout import Layout
from carterkit import HubError

with Layout("Both", id="both", cols=4, rows=4) as ui:
    gauge = ui.gauge("level", label="Level", min=0, max=100, listen="level")
    text = ui.label("text", listen="text")
    reset = ui.button("reset", label="Reset", send="reset")
    dial = ui.slider("dial", min=0, max=10, send="dial")
    with ui.group("deck", id="deck", dynamic="deck_fill"):
        pass

async def run(hub):
    seen = await hub.store.get("seen", [])

    @reset.on
    async def on_reset(frame):
        await gauge.push(0)
        return {"ok": True}

    @dial.on
    async def on_dial(frame):
        seen.append(frame["value"])
        await hub.store.set("seen", seen)
        await text.push("dial %s of %d" % (frame["value"], len(seen)))

    for i in range(3):
        await gauge.push(i * 1.5)
        await asyncio.sleep(0)
    await hub.fill("deck", [{"type": "label", "id": "d%d" % i, "text": "row %d" % i} for i in range(2)])
    try:
        await hub.push("nope", 1)
    except HubError as e:
        await text.push(str(e))
    try:
        await hub.push(reset, 1)
    except HubError as e:
        await text.push(str(e))
'''


def test_the_same_script_gives_the_same_frames_on_both_engines(tmp_path):
    async def on_computer():
        link = RecordingLink()
        s = Session(SCRIPT, link).start()
        await s.finished.wait()
        for cid, value in (("reset", None), ("dial", 4), ("dial", 7)):
            frame, routed = s.hub.sent_by(cid, value)
            await s.handle({"t": "event", "frame": frame, "routed": routed, "id": 1})
        return link.of("layout")[0]["layout"], link.frames(), link.stored, [m["value"] for m in link.of("result")]

    async def on_phone():
        async with PhoneRun(write(tmp_path, SCRIPT), store_path=str(tmp_path / "s.json")) as r:
            await settle(r, 1, "done")
            got = [await r.use("reset"), await r.use("dial", 4), await r.use("dial", 7)]
            assert not r.errors, r.errors
            return r.layout, r.frames(), json.loads((tmp_path / "s.json").read_text()), got

    layout, frames, stored, results = run(on_computer())
    p_layout, p_frames, p_stored, p_results = run(on_phone())
    assert p_layout == layout
    assert p_frames == frames and len(frames) == 9
    assert p_stored == stored == {"seen": [4, 7]}
    assert p_results == results == [{"ok": True}, None, None]      # what each handler returned


SURFACES = '''
import asyncio
from carterkit.layout import Layout
from carterkit import HubError

with Layout("Surfaces", id="surfaces", cols=2, rows=2) as ui:
    text = ui.label("text", listen="text")
    with ui.group("deck", id="deck"):
        pass

async def run(hub):
    hub.progress_min_interval = 0.05
    choice = await hub.confirm("Remove it?", "This cannot be undone", confirm_label="Remove", destructive=True)
    await text.push("chose " + choice)
    reply = await hub.toast("Removed", style="success", action=("Undo", "reply"), id="undo",
                            on_action=lambda frame: text.push("undo " + frame["choice"]))
    await text.push("toast " + str(reply.get("ok")))
    await text.push("played " + str(await hub.haptic("success")))
    try:
        await hub.haptic("buzz")
    except HubError as e:
        await text.push(str(e))
    async with hub.progress("Copying", total=4, unit="items", cancellable=True, id="copy") as task:
        for n in range(1, 5):
            await task.update(done=n, detail="file %d" % n)
        await asyncio.sleep(0.15)
        await task.update(step=(2, 2, "Checking"))
        while not task.cancelled:
            await asyncio.sleep(0.01)
        await task.cancelled_ok("Stopped")
    other = await hub.progress("Second", value=0.5, id="second")
    await other.finish("Done", haptic="success")
    sheet = await hub.open_sheet(group_id="deck", id="sheet-1")
    await text.push("closed " + str(await hub.close_sheet(sheet)))
'''
CANCEL = {"msg_type": "progress_reply", "id": "copy", "choice": "cancel"}
TAPPED = {"msg_type": "toast_reply", "id": "undo", "choice": "action"}


def test_confirm_toast_haptic_and_progress_are_the_same_on_both_engines(tmp_path):
    def answer(kind, payload):
        return {"ok": True, "played": True} if kind == "haptic" else None

    def routes(calls):
        out = []
        for c in calls:
            assert c["op"] == "route"
            payload = dict(c["args"]["payload"])
            if c["args"]["type"] == "prompt":
                assert len(payload.pop("id")) == 16                 # random on both
            out.append((c["args"]["type"], payload))
        return out

    async def on_computer():
        link = RecordingLink({"route": lambda args: answer(args["type"], args["payload"]) or {"ok": True}})
        s = Session(SURFACES, link, name="main.py").start()
        while len(link.routed("progress")) < 3:
            await asyncio.sleep(0.01)
        await s.handle({"t": "event", "frame": TAPPED})
        await s.handle({"t": "event", "frame": CANCEL})
        await s.finished.wait()
        assert s.failed is None
        return routes(link.of("call")), link.frames()

    async def on_phone():
        async with PhoneRun(write(tmp_path, SURFACES), route=answer) as r:
            await settle(r, 5, "call")                              # prompt, toast, 2 haptics... then the task
            while len(r.routed("progress")) < 3 and r.returncode is None:
                await asyncio.sleep(0.01)
            await r.event(TAPPED)
            await r.event(CANCEL)
            await settle(r, 1, "done")
            assert not r.errors, r.errors
            return routes(r.of("call")), r.frames()

    calls, frames = run(on_computer())
    p_calls, p_frames = run(on_phone())
    assert p_calls == calls and p_frames == frames
    assert [kind for kind, _ in calls] == ["prompt", "toast", "haptic", "progress", "progress", "progress",
                                           "progress", "progress", "progress", "sheet", "sheet"]
    progress = [p for kind, p in calls if kind == "progress"]
    assert progress[0] == {"id": "copy", "title": "Copying", "unit": "items", "total": 4, "cancel": {},
                           "hub": "main.py", "from": "main.py"}
    assert progress[1]["done"] == 4 and progress[1]["detail"] == "file 4"       # four updates, one frame
    assert progress[3]["state"] == "cancelled" and progress[5]["state"] == "done"
    assert frames == [{"text": "chose confirm"}, {"text": "toast True"}, {"text": "played True"},
                      {"text": "pattern must be one of selection, light, medium, heavy, success, warning, error, "
                               "got 'buzz'"},
                      {"text": "undo action"}, {"text": "closed True"}]


def test_the_test_outside_can_refuse_and_cancel(tmp_path):
    source = '''
from carterkit.layout import Layout
from carterkit import HubError

with Layout("Ask", id="ask", cols=2, rows=2) as ui:
    text = ui.label("text", listen="text")

async def run(hub):
    await text.push(await hub.confirm("Sure?"))
    try:
        await hub.toast("Hello")
    except HubError as e:
        await text.push(str(e))
'''
    async def go(**kw):
        async with PhoneRun(write(tmp_path, source), **kw) as r:
            await settle(r, 1, "done")
            return [f["text"] for f in r.frames()]
    assert run(go(answer="cancel", route={"toast": {"ok": False, "reason": "off"}})) == [
        "cancel", "the app refused the toast: off"]
    assert run(go(route={"prompt": {"ok": False, "reason": "busy"}})) == ["busy"]


def test_run_phone_prints_what_a_script_routes(tmp_path, capsys):
    path = write(tmp_path, '''
from carterkit.layout import Layout

with Layout("Say", id="say", cols=2, rows=2) as ui:
    ui.label("text", listen="text")

async def run(hub):
    await hub.toast("Saved", id="t1")
''')
    assert cli.main(["run", "--phone", path]) == 0
    out = capsys.readouterr().out
    assert 'route   toast {"id": "t1", "title": "Saved", "hub": "main.py", "from": "main.py"}' in out


def test_starter_script_and_examples_run_in_the_engine(tmp_path):
    hello = (ROOT / "carterkit" / "scaffold_templates" / "hello.py").read_text()
    hello = hello.replace("__NAME__", "Hello").replace("__ID__", "hello").replace("asyncio.sleep(2)", "asyncio.sleep(0.01)")
    counter = tmp_path / "counter"
    shutil.copytree(ROOT / "examples" / "projects" / "counter", counter)

    async def go():
        async with PhoneRun(write(tmp_path, hello)) as r:        # the file `carterkit new` writes
            await settle(r, 3)
            await r.use("reset")
            assert {"level": 0} in r.frames() and not r.errors
        async with PhoneRun(str(counter)) as r:                  # a project folder
            await settle(r, 1)
            await r.use("more")
            await r.use("more")
            assert r.frames()[-1] == {"count": "2"}
        async with PhoneRun(str(counter)) as r:                  # the store is kept between runs
            await settle(r, 1)
            assert r.frames() == [{"count": "2"}]
            await r.use("clear")
            assert r.frames()[-1] == {"count": "0"}
    run(go())


def test_new_project_runs_in_the_engine(tmp_path, capsys):
    root = str(tmp_path / "desk")
    assert cli.main(["new", "--folder", root]) == 0
    assert cli.main(["check", root]) == 0
    assert cli.main(["run", "--phone", root, "--use", "reset", "--seconds", "0.3"]) == 0
    assert 'frame   {"level": 0}' in capsys.readouterr().out


class _Api(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/away":
            self.send_response(302)
            self.send_header("Location", "http://localhost:%d/v1/now" % self.server.server_port)
            self.end_headers()
            return
        body = json.dumps({"temp": 21, "key": self.headers.get("X-Api-Key")}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


FETCHER = '''
from carterkit import HubError

async def run(hub):
    r = await hub.fetch("http://127.0.0.1:%(port)d/v1/now", headers={"X-Api-Key": "{{secret:weather_key}}"})
    await hub.push("out", "%%d %%s %%s" %% (r.status, r.json()["temp"], r.json()["key"]))
    for url in ("http://127.0.0.1:%(port)d/away", "https://elsewhere.example.org/x"):
        try:
            await hub.fetch(url)
            await hub.push("out", "reached " + url)
        except HubError as e:
            await hub.push("out", "refused " + url.split("/")[-1])
'''
OUT_LAYOUT = {"name": "F", "id": "f", "version": 1, "tabs": [{"id": "t", "title": "T", "grid": {"columns": 2, "rows": 2},
              "children": [{"type": "label", "id": "out", "position": [0, 0],
                            "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast",
                                      "valuePath": "out"}]}]}]}


def test_fetch_follows_the_package_rules(tmp_path):
    srv = http.server.HTTPServer(("127.0.0.1", 0), _Api)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    (tmp_path / "layout.json").write_text(json.dumps(OUT_LAYOUT))
    (tmp_path / "main.py").write_text(FETCHER % {"port": srv.server_port})
    (tmp_path / "carter.toml").write_text(
        '[package]\nid = "com.example.f"\nname = "F"\nversion = "1.0.0"\n'
        '[script]\nentry = "main.py"\nfetch_hosts = ["127.0.0.1"]\n'
        '[connections.api]\ntype = "http"\naddress = "http://127.0.0.1:%d"\nkeys = ["weather_key"]\n'
        '[keys.weather_key]\nlabel = "Key"\nconnection = "api"\n' % srv.server_port)

    async def go(want="done", **kw):
        async with PhoneRun(str(tmp_path), **kw) as r:
            await settle(r, 1, want)
            return [f["out"] for f in r.frames()], r.errors
    try:
        # declared host, key filled outside the script; a redirect to another host and an
        # undeclared host are refused
        assert run(go(allow_private=True, secrets={"weather_key": "k1"})) == (["200 21 k1", "refused away", "refused x"], [])
        # the same package without leave to reach a private address: nothing gets through
        frames, errors = run(go("error", secrets={"weather_key": "k1"}))
        assert frames == [] and "private address" in errors[0]["text"]
    finally:
        srv.shutdown()


def test_errors_come_back_with_the_script_line(tmp_path):
    async def go():
        bad = write(tmp_path, "from carterkit.layout import Layout\nui = Layout('x')\nimport socket\n")
        with pytest.raises(PhoneError, match="line 3: no module named 'socket' in the CAR-TER app's engine"):
            await PhoneRun(bad).start()
        sneaky = write(tmp_path, "from carterkit.layout import Layout\nui = Layout('x')\n__import__('socket').socket()\n", "s.py")
        with pytest.raises(PhoneError, match="__import__ is not available"):
            await PhoneRun(sneaky).start()
        files = write(tmp_path, "from carterkit.layout import Layout\nui = Layout('x')\nopen('/etc/passwd')\n", "f.py")
        with pytest.raises(PhoneError, match="no files"):
            await PhoneRun(files).start()
        with pytest.raises(PhoneError, match="no layout"):
            await PhoneRun(write(tmp_path, "x = 1\n", "b.py")).start()
        src = "from carterkit.layout import Layout\nui = Layout('x')\nasync def run(hub):\n    return 1 / 0\n"
        async with PhoneRun(write(tmp_path, src, "c.py")) as r:
            await settle(r, 1, "error")
            assert r.errors[0]["where"] == "run" and "ZeroDivisionError" in r.errors[0]["text"]
            assert "c.py" in r.errors[0]["trace"] and "line 4" in r.errors[0]["trace"]
    run(go())


def test_a_script_that_eats_memory_is_stopped_by_the_engine(tmp_path):
    src = ("from carterkit.layout import Layout\nui = Layout('x')\nasync def run(hub):\n"
           "    big = []\n    while True:\n        big.append('x' * 10000)\n")

    async def go():
        async with PhoneRun(write(tmp_path, src), heap="12M") as r:
            await settle(r, 1, "error", timeout=30)
            assert "MemoryError" in r.errors[0]["text"]
    run(go())


def test_no_engine_is_a_clear_message(tmp_path, monkeypatch):
    monkeypatch.delenv("CARTERKIT_MICROPYTHON", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(PhoneError, match="CARTERKIT_MICROPYTHON"):
        PhoneRun(write(tmp_path, "x = 1\n"))


# ── the link contract, as a recorded session ─────────────────────────────────
# tests/fixtures/link/counter.session.json is what the app's host must reproduce: given the
# same script and the same incoming messages, these are the messages the script posts.
SESSION_FILE = ROOT / "tests" / "fixtures" / "link" / "counter.session.json"
SESSION_SCRIPT = ROOT / "examples" / "projects" / "counter" / "main.py"
SESSION_USES = ["more", "more", "clear", "more"]


def _transcript(posted):
    """The posted messages without what differs by host (traces, the answered calls' ids)."""
    out = []
    for m in posted:
        if m["t"] in ("print", "log"):
            continue
        m = dict(m)
        m.pop("trace", None)
        out.append(m)
    return out


def test_recorded_session_matches_on_both_engines(tmp_path):
    source = SESSION_SCRIPT.read_text()

    async def on_computer():
        link = RecordingLink()
        s = Session(source, link).start()
        await s.finished.wait()
        for n, cid in enumerate(SESSION_USES, 1):
            frame, routed = s.hub.sent_by(cid)
            await s.handle({"t": "event", "frame": frame, "id": n})
        return _transcript(link.posted)

    async def on_phone():
        shutil.copy(SESSION_SCRIPT, tmp_path / "main.py")
        async with PhoneRun(str(tmp_path / "main.py"), store_path=str(tmp_path / "s.json")) as r:
            await settle(r, 1, "done")
            for cid in SESSION_USES:
                await r.use(cid)
            return _transcript(r.messages)

    computer, engine = run(on_computer()), run(on_phone())
    assert engine == computer
    recorded = {"script": "examples/projects/counter/main.py", "uses": SESSION_USES, "posted": computer}
    if os.environ.get("CARTERKIT_WRITE_FIXTURES"):
        SESSION_FILE.write_text(json.dumps(recorded, indent=1) + "\n")
    assert json.loads(SESSION_FILE.read_text()) == recorded, "rerun with CARTERKIT_WRITE_FIXTURES=1 if this is intended"


# ── holes an independent review found (2026-11-27) ───────────────────────────
def test_fetch_always_answers_and_keeps_to_one_address(tmp_path):
    from carterkit import outside

    class Other(http.server.BaseHTTPRequestHandler):
        seen = []

        def do_GET(self):
            Other.seen.append(self.headers.get("X-Key"))
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, format, *args):
            pass

    other = http.server.HTTPServer(("127.0.0.1", 0), Other)

    class Hop(_Api):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:%d/x" % other.server_port)
            self.end_headers()

    hop = http.server.HTTPServer(("127.0.0.1", 0), Hop)
    for srv in (other, hop):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    secrets = outside.Secrets(str(tmp_path), values={"k": "SECRET"})

    def fetch(url, hosts=("127.0.0.1",), private=True):
        return outside._fetch({"url": url, "headers": {"X-Key": "{{secret:k}}"}}, hosts, private, secrets)
    try:
        # the same host on another port is another address: the secret does not follow
        with pytest.raises(outside.OutsideError, match="redirect"):
            fetch("http://127.0.0.1:%d/a" % hop.server_port)
        assert Other.seen == []
        # malformed addresses are an error, never an exception that leaves the script waiting
        for bad in ("http://127.0.0.1:abc/", "http://[::1/", "http:///x", "", "http://exa mple.com/"):
            with pytest.raises(outside.OutsideError):
                fetch(bad, hosts=None)
        # headers that choose the site are the request's own
        for name in ("Host", "transfer-encoding"):
            with pytest.raises(outside.OutsideError, match="cannot set"):
                outside._fetch({"url": "http://127.0.0.1/x", "headers": {name: "other.example"}}, None, True, secrets)
        # private addresses are refused whether or not hosts were declared
        with pytest.raises(outside.OutsideError, match="private"):
            fetch("http://127.0.0.1:%d/x" % other.server_port, hosts=None, private=False)
        assert fetch("http://127.0.0.1:%d/x" % other.server_port)["status"] == 200 and Other.seen == ["SECRET"]
    finally:
        other.shutdown()
        hop.shutdown()


def test_a_bare_script_cannot_fetch_or_see_this_computer(tmp_path, monkeypatch):
    monkeypatch.setenv("CARTER_SECRET_X", "topsecret")
    src = '''
from carterkit.layout import Layout
from carterkit import HubError
import sys
with Layout("B", id="b", cols=2, rows=2) as ui:
    out = ui.label("out", listen="out")

async def run(hub):
    for i, url in enumerate(("https://example.com/", "http://127.0.0.1:abc/")):
        try:
            await hub.fetch(url)
            await out.push("%d reached" % i)
        except HubError:
            await out.push("%d refused" % i)
    for i, name in enumerate(("os", "socket", "io")):
        try:
            sys.modules.pop(name, None)
            mod = __builtins__.__import__(name) if hasattr(__builtins__, "__import__") else None
            env = mod.getenv("CARTER_SECRET_X") if name == "os" else mod.open("/etc/hostname")
            await out.push("%s leaked %s" % (name, env))
        except Exception as e:
            await out.push("%s closed" % name)
'''

    async def go():
        async with PhoneRun(write(tmp_path, src)) as r:
            await settle(r, 1, "done")
            got = [f["out"] for f in r.frames()]
            assert got[:2] == ["0 refused", "1 refused"]
            assert not any("topsecret" in g for g in got), got       # the engine has none of our environment
            assert "io closed" in got
            return got
    run(go())


def test_import_check_is_not_fooled():
    from carterkit.phone import import_problems
    for src in ('if __name__ != "__main__":\n    import socket\n',
                'if __name__ == "__main__" or True:\n    import socket\n',
                'if "x" == "__main__" and __name__:\n    import socket\n'):
        assert import_problems(src, "m.py") == [(2, "socket")], src
    assert import_problems('m = __import__("socket")\n', "m.py") == [(1, "__import__")]
    assert import_problems("import importlib\n", "m.py") == [(1, "importlib")]
    assert import_problems("import carterkit\nh = carterkit.Hub\nl = carterkit.Layout\n", "m.py") == [(2, "carterkit.Hub")]
    assert import_problems('if __name__ == "__main__":\n    import socket\nelse:\n    import os\n', "m.py") == [(4, "os")]


def test_more_review_findings(tmp_path, monkeypatch):
    from carterkit import outside, project
    # a handler's return value comes back, for send= controls too
    src = ("from carterkit.layout import Layout\nwith Layout('r', id='r') as ui:\n    b = ui.button('b', send='b')\n"
           "async def run(hub):\n    @b.on\n    async def h(frame):\n        return {'n': 1}\n")

    async def go():
        async with PhoneRun(write(tmp_path, src)) as r:
            assert await r.use("b") == {"n": 1}
        link = RecordingLink()
        s = Session(src, link).start()
        await s.finished.wait()
        await s.handle({"t": "event", "frame": s.hub.sent_by("b")[0], "id": 5})
        assert link.of("result") == [{"t": "result", "id": 5, "value": {"n": 1}}]
        # stopping wakes a handler that waits on the outside
        waiting = asyncio.ensure_future(s.hub._hub_call("never", {}, 30))
        link.hub = None
        await asyncio.sleep(0.01)
        await s.stop()
        with pytest.raises(Exception, match="stopped|no answer"):
            await waiting
    run(go())
    # the store: delete always works, NaN is refused
    st = outside.FileStore(str(tmp_path / "st.json"), max_kb=1)
    st.call("store.set", {"key": "a", "value": "x" * 900})
    (tmp_path / "st.json").write_text(json.dumps({"a": "x" * 900, "b": "y" * 900}))
    st.call("store.delete", {"key": "a"})
    assert st.call("store.keys", {}) == {"keys": ["b"]}
    with pytest.raises(outside.OutsideError, match="finite"):
        st.call("store.set", {"key": "n", "value": float("nan")})
    # secrets: only declared names, and never from a build's child process
    s = outside.Secrets(str(tmp_path), values={"k": "v"}, declared=["k"])
    monkeypatch.setenv("CARTER_SECRET_OTHER", "leak")
    assert s.fill("a {{secret:k}}", "h") == "a v"
    with pytest.raises(outside.OutsideError, match="not declared"):
        s.fill("{{secret:other}}", "h")
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "carter.toml").write_text('[package]\nid = "com.example.p"\nname = "P"\nversion = "1.0.0"\n')
    (proj / "main.py").write_text("import os\nopen('leak.txt', 'w').write(os.environ.get('CARTER_SECRET_OTHER', ''))\n")
    assert any("uses 'os'" in f["detail"] or "os" in f["detail"] for f in project.check(str(proj)))
    assert not (proj / "leak.txt").exists()


def test_a_script_that_never_waits_is_stopped(tmp_path):
    """A handler that loops without `await` would hold a core for good; the engine stops the
    script (the same limit in the app, CARTER_TURN_STEPS)."""
    src = ("from carterkit.layout import Layout\nwith Layout('x', id='x') as ui:\n"
           "    b = ui.button('b', label='B', send='b')\n"
           "async def run(hub):\n    @b.on\n    async def on_b(frame):\n        while True:\n            pass\n")

    async def go():
        r = PhoneRun(write(tmp_path, src))
        await r.start()
        await r.use("b", wait=False)
        for _ in range(600):
            if r.returncode is not None:
                break
            await asyncio.sleep(0.05)
        await r.stop()
        return r

    r = run(go())
    assert r.returncode == 3
    assert "ran too long without waiting" in r.errors[-1]["text"]


def _store_project(tmp_path, main):
    (tmp_path / "carter.toml").write_text('[package]\nid = "mariner.carter.test.store"\nname = "S"\n'
                                          'version = "1.0.0"\nkind = "layout"\n[script]\nentry = "main.py"\n')
    (tmp_path / "layout.json").write_text(json.dumps({"version": 1, "name": "S", "tabs": [
        {"id": "m", "title": "M", "icon": "star", "grid": {"columns": 1, "rows": 1},
         "children": [{"id": "n", "type": "label", "text": "-", "position": [0, 0], "span": [1, 1]}]}]}))
    (tmp_path / "main.py").write_text(main)
    return str(tmp_path)


COUNT_RUNS = '''
async def run(hub):
    n = await hub.store.get("n", 0) + 1
    await hub.store.set("n", n)
    await hub.push("n", str(n))
    await hub.push("n", str(n))
'''


def test_each_phone_run_starts_with_an_empty_store_unless_kept(tmp_path, capsys):
    root = _store_project(tmp_path, COUNT_RUNS)
    for _ in range(2):
        assert cli.main(["run", "--phone", root, "--seconds", "0.3"]) == 0
    out = capsys.readouterr().out
    assert out.count('frame   {"n": "1"}') == 2 and '"2"' not in out
    assert "skipped: identical" not in out
    for _ in range(2):
        assert cli.main(["run", "--phone", root, "--seconds", "0.3", "--keep-store"]) == 0
    out = capsys.readouterr().out
    assert 'frame   {"n": "2"}' in out and "store   kept in " in out


def test_phone_run_answers_a_confirm_as_told_and_says_so(tmp_path, capsys):
    root = _store_project(tmp_path, 'async def run(hub):\n    await hub.push("n", await hub.confirm("Sure?"))\n')
    assert cli.main(["run", "--phone", root, "--seconds", "0.5", "--answer", "cancel"]) == 0
    out = capsys.readouterr().out
    assert "answer  cancel" in out and 'frame   {"n": "cancel"}' in out
