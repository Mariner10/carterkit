"""A layout.json project is wired by id: nobody writes the meshsocket blocks by hand (TURBULENCE.md top fix 2)."""
import asyncio
import copy
import json
import os

from carterkit import bind, project
from carterkit.bind import logic_refs
from carterkit.script import RecordingLink, Session


def _layout(*children):
    kids = [dict(c, position=[i // 2, i % 2]) for i, c in enumerate(children)]
    return {"version": 1, "name": "T",
            "tabs": [{"id": "main", "title": "Main", "icon": "star", "grid": {"columns": 2, "rows": 4},
                      "children": kids}]}


def _c(cid, ctype, **kw):
    return dict({"id": cid, "type": ctype, "span": [1, 1]}, **kw)


SRC = '''
async def run(hub):
    @hub.on("s")
    async def on_s(frame):
        await hub.push("t", frame.get("value"))
    for i in range(2):
        await hub.push(f"cell-{i}", i)
    await hub.push("t", 0)
'''


def test_logic_refs_finds_literal_and_patterned_push_targets():
    ids, patterns = logic_refs(SRC)
    assert ids == {"t"}
    assert patterns == {"cell-*"}


def test_inputs_get_the_send_sugar_and_pushed_controls_the_listen_sugar():
    lay = _layout(_c("t", "statTile"), _c("s", "stepper"), _c("b", "button"), _c("l", "label", text="Hi"),
                  _c("cell-0", "label", text="0"), _c("cell-1", "label", text="1"))
    wired = bind.wire_by_id(lay, {"t"}, {"cell-*"})
    kids = {c["id"]: c for c in lay["tabs"][0]["children"]}
    assert kids["t"]["sync"] == [bind.listen("t")]
    assert kids["s"]["action"] == bind.command("s") and "sync" not in kids["s"]
    assert kids["b"]["action"] == bind.command("b") and "sync" not in kids["b"]
    assert "sync" not in kids["l"] and "action" not in kids["l"]          # static: nothing drives it
    assert kids["cell-0"]["sync"] == [bind.listen("cell-0")] and kids["cell-1"]["sync"] == [bind.listen("cell-1")]
    assert sorted(wired) == ["b", "cell-0", "cell-1", "s", "t"]


def test_hand_wiring_is_left_alone():
    local = _c("t", "statTile", sync=[{"method": "local", "type": "listen", "collection": "x"}])
    sent = _c("s", "stepper", action={"method": "meshsocket", "mode": "broadcast", "event": "broadcast_request",
                                      "payload": {"msg_type": "mine"}})
    lay = _layout(local, sent)
    before = copy.deepcopy(lay)
    assert bind.wire_by_id(lay, {"t", "s"}, ()) == ["s"]          # s gets its listen; its own action stays
    assert lay["tabs"][0]["children"][0] == before["tabs"][0]["children"][0]
    assert lay["tabs"][0]["children"][1]["action"] == before["tabs"][0]["children"][1]["action"]


def test_a_session_drives_a_bare_layout_json():
    lay = _layout(_c("t", "statTile", defaultValue=0), _c("s", "stepper"),
                  _c("cell-0", "label", text="0"), _c("cell-1", "label", text="1"))

    async def go():
        link = RecordingLink()
        s = Session(SRC, link, layout=lay).start()
        await s.finished.wait()
        assert s.failed is None, s.failed
        frame, _ = s.hub.sent_by("s", 4)
        assert frame == {"value": 4, "msg_type": "s"}
        await s.handle({"t": "event", "frame": frame})
        return link.frames()

    frames = asyncio.run(go())
    assert {"cell-1": 1} in frames and frames[-1] == {"t": 4}


def test_a_project_builds_the_wired_layout(tmp_path):
    (tmp_path / "carter.toml").write_text(
        '[package]\nid = "mariner.carter.test.wire"\nname = "Wire"\nversion = "1.0.0"\nkind = "layout"\n'
        '[script]\nentry = "main.py"\n')
    (tmp_path / "layout.json").write_text(json.dumps(_layout(
        _c("t", "statTile", defaultValue=0), _c("s", "stepper"),
        _c("cell-0", "label", text="0"), _c("cell-1", "label", text="1"))))
    (tmp_path / "main.py").write_text(SRC)
    errors = [f for f in project.check(str(tmp_path)) if f["severity"] == "error"]
    assert errors == []
    out = project.build(str(tmp_path), str(tmp_path / "w.carter"))
    from carterkit import bundle
    built = json.loads(dict(bundle.read_zip(open(out, "rb").read())[0])["layout.json"])
    kids = {c["id"]: c for c in built["tabs"][0]["children"]}
    assert kids["t"]["sync"] == [bind.listen("t")] and kids["s"]["action"] == bind.command("s")
    assert os.path.isfile(out)


def test_a_pattern_never_wires_a_group():
    """`hub.push("bc-%s" % task, ...)` gives the pattern "bc-*"; a group is a container, never pushed to."""
    head = _c("bc-head", "group", children=[_c("bc-water", "toggle")])
    lay = _layout(head, _c("bc-prune", "toggle"))
    bind.wire_by_id(lay, (), {"bc-*"})
    kids = {c["id"]: c for c in lay["tabs"][0]["children"]}
    assert "sync" not in kids["bc-head"]
    assert kids["bc-prune"]["sync"] == [bind.listen("bc-prune")]
    assert kids["bc-head"]["children"][0]["sync"] == [bind.listen("bc-water")]
