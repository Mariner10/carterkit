"""carterkit.drive: control driver scripts (CAR-TER aif-2hguq.1) checked against ControlDocs io, compiled to one stream."""
import json

import pytest

from carterkit import drive

HUB = {"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"device": "server"}}

LAYOUT = {
    "liveness": {"staleAfter": 30},
    "tabs": [{"title": "Home", "children": [
        {"type": "gauge", "id": "cpu", "position": [0, 0], "sync": [dict(HUB, valuePath="cpu", staleAfter=2)]},
        {"type": "statTile", "id": "load", "position": [0, 1], "sync": [dict(HUB, valuePath="load")]},
        {"type": "list", "id": "jobs", "position": [1, 0], "sync": [dict(HUB, valuePath="jobs")]},
        {"type": "button", "id": "go", "position": [2, 0], "label": "Go"},
        {"type": "toggle", "id": "lamp", "position": [2, 1], "sync": [{"method": "mqtt", "topic": "lamp/state"}]},
        {"type": "group", "id": "g", "position": [3, 0], "children": [
            {"type": "logConsole", "id": "events", "position": [0, 0], "sync": [dict(HUB, valuePath="log")]}]},
    ]}],
}


def script(**controls):
    return {"drive": 1, "seconds": 5, "controls": controls}


def problems(s, layout=LAYOUT):
    return drive.check(s, layout)[0]


def warnings(s, layout=LAYOUT):
    return drive.check(s, layout)[1]


# --- the format ------------------------------------------------------------------------------------------------------

def test_a_whole_script_in_the_render_hosts_words_passes():
    s = {"drive": 1, "seconds": 5,
         "connection": [{"t": 0, "is": "connecting", "host": "hub.local"},
                        {"t": 1, "is": "connected", "role": "device", "channel": "home"}],
         "controls": {
             "cpu": {"pushes": [{"t": 0.5, "v": 40}, {"t": 1.5, "v": 75}]},
             "jobs": {"emptyFirst": True, "pushes": [{"t": 1, "v": [{"id": "a", "name": "backup"}]}]},
             "events": {"pushes": [{"t": 0.5, "v": {"text": "backup started", "level": "info"}}]},
             "load": {"status": [{"t": 0, "is": "loading"}, {"t": 1.2, "is": "ok"},
                                 {"t": 3, "is": "error", "text": "Couldn't reach your server"}]},
             "go": {"acts": [{"t": 4, "act": "tap"}]}}}
    assert drive.check(s, LAYOUT) == ([], [])


def test_the_version_is_required_and_a_newer_one_refused():
    assert problems({"seconds": 5}) == ["drive: missing (the format version, 1)"]
    assert problems({"drive": 2, "seconds": 5}) == ["drive: 2 is not a format this carterkit reads (1)"]


def test_seconds_times_and_unknown_keys():
    assert problems({"drive": 1, "seconds": 0}) == ["seconds: needs a number above 0, has 0"]
    p = problems({"drive": 1, "seconds": 5, "film": "x", "controls": {
        "cpu": {"pushes": [{"t": 6, "v": 1}, {"v": 2}]}, "nope": {}, "load": {"colour": 1}}})
    assert "script: unknown film" in p
    assert "controls.cpu.pushes[0]: t 6 is outside 0..5.0" in p
    assert "controls.cpu.pushes[1]: needs a number t" in p
    assert "controls.nope: no control with that id in the layout" in p
    assert "controls.load: unknown colour" in p
    back = problems(script(cpu={"pushes": [{"t": 2, "v": 1}, {"t": 1, "v": 2}]}))
    assert back == ["controls.cpu.pushes: times go backwards"]


def test_a_loop_period_excludes_its_end():
    s = {"drive": 1, "seconds": 5, "loop": True, "controls": {"cpu": {"pushes": [{"t": 5, "v": 1}]}}}
    assert problems(s) == ["controls.cpu.pushes[0]: t 5 is outside 0..5.0 (a loop's period)"]


# --- values against io -------------------------------------------------------------------------------------------------

def test_a_number_receive_takes_numbers_and_a_list_only_where_the_doc_says_so():
    assert problems(script(cpu={"pushes": [{"t": 0, "v": "high"}]})) == [
        'controls.cpu.pushes[0].v: "high" is not a number']
    assert problems(script(cpu={"pushes": [{"t": 0, "v": [1, 2]}]})) == [
        "controls.cpu.pushes[0].v: [1, 2] is not a number"]          # a gauge points at one number
    assert problems(script(load={"pushes": [{"t": 0, "v": [31, 34, 40]}]})) == []   # a stat tile's trend
    assert problems(script(cpu={"pushes": [{"t": 0, "v": True}]})) == [
        "controls.cpu.pushes[0].v: true is not a number"]


def test_json_values_follow_the_docs_shape_descriptors():
    assert problems(script(jobs={"pushes": [{"t": 0, "v": [{"id": "a", "name": 3}]}]})) == []   # "text or number"
    assert problems(script(jobs={"pushes": [{"t": 0, "v": [{"name": True}]}]})) == [
        "controls.jobs.pushes[0].v[0].name: a bool where the doc's shape says 'text or number'"]
    assert problems(script(jobs={"pushes": [{"t": 0, "v": {"name": "a"}}]})) == [
        "controls.jobs.pushes[0].v: a object where the doc's shape has a list"]
    # a missing required key is a warning (shapes are partial); an optional one is nothing
    assert warnings(script(events={"pushes": [{"t": 0, "v": {"level": "info"}}, {"t": 1, "v": {"level": "x"}}]})) == [
        "controls.events.pushes[*].v: no 'text' (the doc's shape has one)"]
    assert warnings(script(events={"pushes": [{"t": 0, "v": {"text": "hi"}}]})) == []


def test_descriptors():
    assert drive._descriptor("text?") == ({"string"}, True, None)
    assert drive._descriptor("date or number") == ({"string", "number"}, False, None)
    assert drive._descriptor("line|bar|area?") == ({"string"}, True, ["line", "bar", "area"])
    assert drive._descriptor("[lat, lng]") == ({"list"}, False, None)
    assert drive._descriptor(0) == ({"number"}, False, None)
    assert drive._descriptor("accent") == (None, False, None)        # a literal example is not checked


def test_pushing_to_a_control_that_shows_nothing_is_refused():
    layout = {"tabs": [{"children": [{"type": "spacer", "id": "gap", "position": [0, 0]}]}]}
    p = problems(script(gap={"pushes": [{"t": 0, "v": 1}]}), layout)
    assert p == ["controls.gap.pushes: a spacer shows nothing pushed (its io receives none)"]


# --- statuses, connection, acts ------------------------------------------------------------------------------------------

def test_statuses_use_the_apps_words_and_rules():
    p = problems(script(load={"status": [
        {"t": 0, "is": "stale"}, {"t": 1, "is": "error"}, {"t": 2, "is": "permissionDenied", "sensor": "location"},
        {"t": 3, "is": "ok", "text": "fine"}, {"t": 4, "is": "permissionRequired"}]}))
    assert p == ['controls.load.status[0]: status "stale" is not one of ok, loading, permissionRequired, '
                 'permissionDenied, error, unavailable',
                 "controls.load.status[1]: status error needs a text",
                 "controls.load.status[3]: status ok takes no text",
                 "controls.load.status[4]: status permissionRequired needs a sensor"]


def test_the_connection_feed_uses_the_render_hosts_rules():
    s = {"drive": 1, "seconds": 5, "connection": [
        {"t": 0, "is": "connecting"}, {"t": 1, "is": "connected", "role": "device"},
        {"t": 2, "is": "idle", "host": "x"}, {"t": 3, "is": "offline"}, {"t": 4, "is": "failed", "code": "E1"}]}
    assert problems(s) == ["connection[0]: connection connecting needs host",
                           "connection[1]: connection connected needs channel",
                           "connection[2]: connection idle takes no host",
                           'connection[3]: connection "offline" is not one of idle, connecting, connected, failed, '
                           "reconnecting"]


def test_acts_must_be_what_the_control_sends_on():
    assert problems(script(go={"acts": [{"t": 1, "act": "tap"}]})) == []
    assert problems(script(go={"acts": [{"t": 1, "act": "drop"}]})) == [
        "controls.go.acts[0]: 'drop' is not an act a button sends on (tap)"]
    assert problems(script(cpu={"acts": [{"t": 1, "act": "tap"}]})) == [
        "controls.cpu.acts[0]: 'tap' is not an act a gauge sends on (it sends nothing)"]


# --- liveness and loops ----------------------------------------------------------------------------------------------------

def test_stale_after_follows_the_apps_resolution():
    """LivenessMonitor.thresholds / resolve (CARTERServices), case by case (kit-models' review)."""
    lay = {"liveness": {"staleAfter": 30}}
    one = lambda *syncs, layout=lay: drive.stale_after({"sync": list(syncs)}, layout)
    assert one(dict(HUB, staleAfter=2)) == 2
    assert one(dict(HUB, staleAfter=0)) is None                        # 0 turns it off
    assert one(HUB) == 30                                              # the layout's default
    assert one({"method": "meshsocket"}) is None                       # no event: not tracked
    assert one({"method": "local"}) is None
    assert one({"method": "mqtt"}, layout={}) is None
    # several bindings: any off makes the control untracked; otherwise the max
    assert one({"method": "meshsocket"}, {"method": "mqtt", "staleAfter": 30}) is None
    assert one(dict(HUB, staleAfter=30), dict(HUB, staleAfter=60)) == 60
    assert one(dict(HUB, staleAfter=5), {"method": "meshsocket", "type": "send"}) == 5   # only listen bindings
    # sanitising: negative or non-numbers are absent (the layout's default applies); a day at most
    assert one(dict(HUB, staleAfter=-1)) == 30
    assert one(dict(HUB, staleAfter=True)) == 30
    assert one(HUB, layout={"liveness": {"staleAfter": 200_000}}) == 86_400
    # http: 3 x the cadence it is actually polled at, never under the layout's default
    assert one({"method": "http", "url": "https://x.io/a", "interval": 20}) == 60
    assert one({"method": "http", "interval": 20}) == 30               # no url or path: never polled
    src = {"api": {"type": "http", "baseURL": "http://10.0.0.5:8080", "interval": 4}}
    assert one({"method": "http", "path": "/cpu"}, layout={"sources": src}) == 12          # the source's interval
    assert one({"method": "http", "path": "/cpu", "interval": 0.1}, layout={"sources": src}) == 1.5   # 0.5 s floor
    assert one({"method": "http", "path": "/cpu", "source": "nope"}, layout={"sources": src}) is None  # no URL
    assert one({"method": "http", "url": "https://x.io"}, layout={"liveness": {"staleAfter": 0}}) is None


def test_a_loop_warns_when_its_seam_goes_stale_or_carries_a_status():
    s = {"drive": 1, "seconds": 5, "loop": True, "controls": {
        "cpu": {"pushes": [{"t": 1, "v": 40}, {"t": 2, "v": 75}]},            # 4 s seam > staleAfter 2
        "load": {"status": [{"t": 2, "is": "error", "text": "down"}]}}}
    assert warnings(s) == [
        "controls.cpu: the loop's seam leaves 4 s without a push, past its staleAfter 2 s: it reads stale at every seam",
        "controls.load.status: the first period starts ok but every later one starts error (carried over the seam); "
        "add a status at t 0"]


# --- compile -------------------------------------------------------------------------------------------------------------------

def test_compile_orders_events_and_builds_each_pushs_hub_frame():
    s = {"drive": 1, "seconds": 5,
         "connection": [{"t": 0, "is": "connected", "role": "device", "channel": "home"}],
         "controls": {"go": {"acts": [{"t": 1, "act": "tap"}]},
                      "cpu": {"pushes": [{"t": 1, "v": 40}], "status": [{"t": 1, "is": "loading"}]},
                      "lamp": {"pushes": [{"t": 0.5, "v": True}]}}}
    stream = drive.compile(s, LAYOUT)
    assert [(e["t"], e["kind"], e.get("control")) for e in stream] == [
        (0, "connection", None), (0.5, "push", "lamp"), (1, "status", "cpu"), (1, "push", "cpu"), (1, "act", "go")]
    cpu = stream[3]
    assert cpu["value"] == 40 and cpu["frame"] == {"device": "server", "cpu": 40}
    lamp = stream[1]
    assert lamp["frame"] is None and "no sync binding" not in lamp["wire"]    # mqtt: no meshsocket frame builder yet
    assert stream[0] == {"t": 0, "kind": "connection", "is": "connected", "role": "device", "channel": "home"}


def test_compile_refuses_a_script_with_problems():
    with pytest.raises(drive.DriveError) as err:
        drive.compile(script(cpu={"pushes": [{"t": 0, "v": "x"}]}), LAYOUT)
    assert err.value.problems == ['controls.cpu.pushes[0].v: "x" is not a number']


def test_a_nested_control_is_found_and_framed():
    stream = drive.compile(script(events={"pushes": [{"t": 0, "v": {"text": "hi"}}]}), LAYOUT)
    assert stream[0]["frame"] == {"device": "server", "log": {"text": "hi"}}


# --- default motion ----------------------------------------------------------------------------------------------------------

def test_default_motion_comes_from_the_docs_alone():
    s, warns = drive.default_script(LAYOUT)
    assert s["drive"] == 1 and s["loop"] is True and s["seconds"] == 6
    assert s["controls"]["cpu"] == {"pushes": [{"t": 0.5, "v": 40}, {"t": 2.5, "v": 75}, {"t": 4.5, "v": 40}]}
    assert s["controls"]["go"]["pushes"][0]["v"] == "true"            # a button shows a value too; tap only if it can't
    assert drive.check(s, LAYOUT)[0] == []
    assert warns == []


def test_every_doc_drives_itself_without_a_problem():
    """Every control's own io sample and next fit its own io: the checks and the docs agree."""
    docs = drive._docs_by_type(None)
    types = sorted(t for t, d in docs.items() if (d.get("io") or {}).get("receives") or (d.get("io") or {}).get("emits"))
    layout = {"tabs": [{"children": [{"type": t, "id": "c-" + t, "position": [i, 0]} for i, t in enumerate(types)]}]}
    s, _ = drive.default_script(layout)
    assert len(s["controls"]) > 30
    assert drive.check(s, layout)[0] == []


# --- the render target --------------------------------------------------------------------------------------------------------

def test_to_scene_is_the_render_hosts_feeds_with_the_loop_unrolled():
    s = {"drive": 1, "seconds": 2, "loop": True,
         "connection": [{"t": 0, "is": "connected", "role": "device", "channel": "home"}],
         "controls": {"cpu": {"pushes": [{"t": 0.5, "v": 40}, {"t": 1.5, "v": 75}]},
                      "jobs": {"emptyFirst": True, "pushes": [{"t": 1, "v": [{"name": "a"}]}]},
                      "load": {"status": [{"t": 0, "is": "loading"}, {"t": 1, "is": "ok"}]},
                      "go": {"acts": [{"t": 1, "act": "tap"}]}}}
    scene = drive.to_scene(s, LAYOUT, seconds=5)
    assert scene["data"]["cpu"]["pushes"] == [{"t": 0.5, "v": 40}, {"t": 1.5, "v": 75}, {"t": 2.5, "v": 40},
                                              {"t": 3.5, "v": 75}, {"t": 4.5, "v": 40}]
    assert scene["data"]["jobs"]["emptyFirst"] is True
    assert scene["data"]["load"]["status"][:3] == [{"t": 0, "is": "loading"}, {"t": 1, "is": "ok"},
                                                   {"t": 2, "is": "loading"}]
    assert [c["t"] for c in scene["connection"]] == [0, 2, 4]
    assert "go" not in scene["data"]                                     # acts are not scene inputs yet
    json.dumps(scene)                                                    # plain JSON for the scene file


# --- the contract with the render host ---------------------------------------------------------------------------------------

def test_the_render_hosts_driver_fixture_is_a_drive_script():
    """CAR-TER's Packages/CARTERRender/Tests/CARTERRenderScriptTests/Fixtures/driver/driver-host.scene.json (its data and
    connection, copied here as a drive script with its layout): the same words, so it checks clean and to_scene gives
    the scene's feeds back unchanged; every push has a hub frame."""
    from pathlib import Path
    here = Path(__file__).parent / "fixtures" / "drive"
    script, layout = here / "driver-host.drive.json", here / "driver-host.layout.json"
    assert drive.check(script, layout) == ([], [])
    s = json.loads(script.read_text())
    scene = drive.to_scene(script, layout)
    assert scene["data"] == s["controls"] and scene["connection"] == s["connection"]
    pushes = [e for e in drive.compile(script, layout) if e["kind"] == "push"]
    assert len(pushes) == 5 and all(e["frame"] is not None for e in pushes)


def test_made_for_and_size():
    ok = {"drive": 1, "seconds": 5, "madeFor": {"layoutId": "home", "digest": "abc123"}}
    assert drive.check(ok, LAYOUT) == ([], [])
    assert problems({"drive": 1, "seconds": 5, "madeFor": {"layoutId": "home"}}) == [
        'madeFor: needs {"layoutId": text, "digest": text} and nothing else']
    big = "x" * (300 * 1024)
    assert warnings(script(go={"pushes": [{"t": 0, "v": big}]})) == [
        "controls.go.pushes[*].v: over 256 KB in one push (an image belongs in a URL)"]
    many = script(go={"pushes": [{"t": i / 10, "v": big} for i in range(4)]})
    assert "script: 1200 KB, over the 1 MB a .carter demo section holds" in warnings(many)


def test_play_sends_each_framed_push_on_its_time_and_loops():
    import asyncio
    now = [100.0]
    sent, said = [], []

    async def sleep(d):
        now[0] += d

    async def send(cid, value):
        sent.append((round(now[0] - 100, 6), cid, value))

    s = {"drive": 1, "seconds": 4, "loop": True, "controls": {
        "cpu": {"pushes": [{"t": 0.5, "v": 40}, {"t": 2, "v": 75}]},
        "lamp": {"pushes": [{"t": 1, "v": True}]},                       # mqtt: no hub frame
        "load": {"status": [{"t": 0, "is": "loading"}]}}}
    n = asyncio.run(drive.play(s, LAYOUT, send, loops=2, sleep=sleep, clock=lambda: now[0], out=said.append))
    assert n == 4
    assert sent == [(0.5, "cpu", 40), (2, "cpu", 75), (4.5, "cpu", 40), (6, "cpu", 75)]
    assert said == ["not sent: status (status and connection follow from what arrives; acts are the user's)",
                    "not sent: pushes to lamp (no hub frame drives them)"]


def test_play_once_without_a_loop():
    import asyncio
    now = [0.0]
    sent = []

    async def sleep(d):
        now[0] += d

    async def send(cid, value):
        sent.append(cid)

    n = asyncio.run(drive.play(script(cpu={"pushes": [{"t": 1, "v": 1}]}), LAYOUT, send, sleep=sleep,
                               clock=lambda: now[0]))
    assert n == 1 and sent == ["cpu"] and now[0] == 1


def test_drive_play_pairs_sends_the_layout_then_the_pushes(monkeypatch, tmp_path):
    import asyncio
    from carterkit import cli, start
    from carterkit.connection import Connection

    class Phone:
        def __init__(self):
            self.calls = []
            self.connection = Connection.parse(None)
            self.connection.host = "127.0.0.1"

        def qr_json(self, role="controller"):
            return self.connection.qr_json(role=role)

        def adopt_layout(self, layout):          # drive play adopts its layout (the real Hub reindexes its controls)
            self.layout = layout

        async def start(self):
            self.calls.append("start")

        async def close(self):
            self.calls.append("close")

        async def wait_for_device(self, timeout=120.0):
            self.calls.append("wait")
            return {"name": "Thunk"}

        async def push_layout(self, *, install=False):
            self.calls.append(("layout", self.layout["tabs"][0]["title"]))
            return {"ok": True, "linked": True}

        async def push(self, target, value, *, force=False):
            self.calls.append(("push", target, value, force))

    phone = Phone()
    monkeypatch.setattr(start, "serve_playground", lambda **kw: (object(), phone, False))
    monkeypatch.setattr(start, "quiet_logs", lambda: None)     # it raises carterkit's log level for the whole process
    lay, scr = tmp_path / "layout.json", tmp_path / "demo.json"
    lay.write_text(json.dumps(LAYOUT))
    scr.write_text(json.dumps({"drive": 1, "seconds": 2, "loop": True,
                               "controls": {"cpu": {"pushes": [{"t": 0, "v": 40}]}}}))
    out = []
    rc = asyncio.run(start.drive_play(str(scr), str(lay), loops=1, timeout=5, out=out.append))
    assert rc == 0
    assert phone.calls == ["start", "wait", ("layout", "Home"), ("push", "cpu", 40, True), "close"]
    assert "Sent 1 pushes." in out
    a = cli.build_parser().parse_args(["drive", "play", "demo.json", "--layout", "l.json", "--loops", "3"])
    assert a.fn is cli._cmd_drive and a.action == "play" and a.loops == 3


def test_drive_play_pushes_through_a_real_hub_that_knows_the_layout(monkeypatch, tmp_path):
    """The playground hub is built with the playground's own layout; drive play sends ITS layout, so the hub must adopt
    it (reindexing its controls) or every push fails "no control with id 'cpu'" (the first sim proof, 2026-11-17: the
    layout landed on the phone and the first push raised). A real Hub; only its network is stubbed."""
    import asyncio
    import socket
    from carterkit import start
    real_serve = start.serve_playground
    frames, calls = [], []

    async def nop(*a, **k):
        return None

    async def device(timeout=120.0):
        calls.append("wait")
        return {"name": "Thunk"}

    async def landed(*, install=False):
        calls.append("layout")
        return {"ok": True, "linked": True}

    async def broadcast(frame):
        frames.append(frame)

    def serve(**kw):
        ui, hub, reused = real_serve(**kw)
        hub.start, hub.close, hub.phone_app_version = nop, nop, nop
        hub.wait_for_device, hub.push_layout = device, landed
        hub.client.broadcast_frame = broadcast
        return ui, hub, reused

    monkeypatch.chdir(tmp_path)                                  # the session file lands here
    monkeypatch.setattr(start, "serve_playground", serve)
    monkeypatch.setattr(start, "quiet_logs", lambda: None)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    lay, scr = tmp_path / "layout.json", tmp_path / "demo.json"
    lay.write_text(json.dumps(LAYOUT))
    scr.write_text(json.dumps({"drive": 1, "seconds": 1, "loop": True,
                               "controls": {"cpu": {"pushes": [{"t": 0, "v": 40}]}}}))
    out = []
    rc = asyncio.run(start.drive_play(str(scr), str(lay), loops=1, host="127.0.0.1", port=port, timeout=5,
                                      out=out.append))
    assert rc == 0, out
    assert calls == ["wait", "layout"]
    assert len(frames) == 1 and "Sent 1 pushes." in out
    assert "40" in json.dumps(frames[0])


def test_drive_play_refuses_a_script_with_problems(tmp_path):
    import asyncio
    from carterkit import start
    lay, scr = tmp_path / "layout.json", tmp_path / "demo.json"
    lay.write_text(json.dumps(LAYOUT))
    scr.write_text(json.dumps({"drive": 2, "seconds": 2}))
    out = []
    assert asyncio.run(start.drive_play(str(scr), str(lay), out=out.append)) == 1
    assert out == ["problem: drive: 2 is not a format this carterkit reads (1)"]


def test_a_push_fits_if_any_receive_takes_it():
    layout = {"tabs": [{"children": [{"type": "chart", "id": "ch", "position": [0, 0]}]}]}
    receives = drive._docs_by_type(None)["chart"]["io"]["receives"]
    assert len(receives) >= 1
    fake = {"receives": [{"receives": "value", "type": "number"}, {"receives": "rows", "type": "json"}], "samples": []}
    p, w = [], []
    drive._receive_problems([{"a": 1}], fake["receives"], fake, "v", p, w)
    assert p == []                                                      # the second receive takes it
    drive._receive_problems("x", fake["receives"], fake, "v", p, w)
    assert p == ['v: "x" is not a number (no receive of this control takes it: value number, rows json)']
    assert drive.check(script(ch={"pushes": []}), layout)[0] == []


def test_status_sensors_are_the_apps_sensor_kinds_and_null_is_absent():
    assert problems(script(load={"status": [{"t": 0, "is": "permissionDenied", "sensor": "camera"}]})) == [
        "controls.load.status[0]: status permissionDenied: sensor 'camera' is not one of heading, motion, barometer, "
        "device, audio, location, activity, steps, network, headphones, bluetooth, presence"]
    assert problems(script(load={"status": [{"t": 0, "is": "ok", "sensor": None, "text": None}]})) == []


def test_the_shape_grammar_as_built_by_kit_docs():
    """controldocs.schema.json x-shapeGrammar (CAR-TER aif-2hguq.3): key-level ?, =literal, number lo to hi, color,
    and a list's reference back to one of the shape's own keys."""
    def run(value, shape):
        p, w = [], []
        drive._shape_problems(value, shape, "v", p, w)
        return p, w
    tree = {"items": [{"label": "text", "value": "number", "children?": ["items"]}]}
    assert run({"items": [{"label": "a", "value": 1, "children": [{"label": "b", "value": 2}]}]}, tree) == ([], [])
    assert run({"items": [{"label": "a", "value": 1, "children": [{"label": 3, "value": 2}]}]}, tree)[0] == [
        "v.items[0].children[0].label: a number where the doc's shape says 'text'"]
    assert run({}, {"paths?": [["number"]], "event": "=chat_response"}) == ([], ["v: no 'event' (the doc's shape has one)"])
    assert run({"event": "chat_response"}, {"event": "=chat_response"}) == ([], [])
    assert run({"event": "other"}, {"event": "=chat_response"})[0] == ["v.event: 'other' is not 'chat_response'"]
    assert run({"o": 1.5}, {"o": "number 0 to 1"}) == ([], ["v.o: 1.5 is outside 0 to 1"])
    assert run({"c": "#FF0000"}, {"c": "color?"}) == ([], [])
    assert run({"c": 3}, {"c": "color?"})[0] == ["v.c: a number where the doc's shape says 'color?'"]
    assert run({"p": [[1, 2]]}, {"p?": [["number"]]}) == ([], [])
