"""Phase 1 residuals: history keywords, flush retry, hub check, groups without `with`, reload wake, hover/doc."""
import asyncio
import os
import pathlib

import pytest

from carterkit import project, smart_run, validate_layout
from carterkit.hubcore import Store
from carterkit.script import LinkHub, RecordingLink
from carterkit.smart import Layout, LayoutError

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run(coro):
    async def bounded():
        await asyncio.wait_for(coro, 10)
    asyncio.run(bounded())


async def settle(n=200):
    for _ in range(n):
        await asyncio.sleep(0)


# ---- history fields are not keywords ------------------------------------------------------------
@pytest.mark.parametrize("ctype,keys", [("chart", ["limit", "series", "ranges"]), ("sparkline", ["series", "default", "hub"])])
def test_history_fields_refused(ctype, keys):
    layout = Layout("T")
    for key in keys:
        with pytest.raises(LayoutError) as e:
            getattr(layout.ui, ctype)("Power", value=[1, 2], **{key: 5})
        msg = str(e.value)
        assert "history=" in msg and key in msg and "the %s's history" % ctype in msg
    getattr(layout.ui, ctype)("Ok", value=[1, 2], history={"series": ["kWh"]})


def test_history_hover_says_written_inside_history():
    text = (ROOT / "carterkit" / "smart_ui.pyi").read_text()
    lines = [ln for ln in text.splitlines() if ln.strip().startswith("history:") and "options" in ln]
    assert lines
    for line in lines:
        assert "written inside history=" in line and "can be given directly" not in line


# ---- the flusher retries a failed pass instead of stranding what changed meanwhile --------------
def strand_layout():
    layout = Layout("T")
    k = layout.ui.statTile("Kept", value=0, keep=True)
    shown = layout.ui.statTile("Shown", value=0)
    b = layout.ui.button("Go")

    @b.on
    async def go():
        k.value += 1
        await asyncio.sleep(0.01)
        shown.value += 1
    return layout, k, shown, b


def phone_sees(link):
    last = {}
    for f in link.frames("state"):
        last.update(f)
    return last


def test_flush_retries_after_failure(monkeypatch):
    monkeypatch.setattr(smart_run, "RETRY", (0.01, 0.02, 0.04))
    real = Store.set
    calls = []

    async def failing(self, key, value):
        if str(key).startswith("keep."):
            calls.append(key)
            await asyncio.sleep(0.05)
            if len(calls) < 3:
                raise RuntimeError("disk full")
        return await real(self, key, value)
    monkeypatch.setattr(Store, "set", failing)

    async def go():
        layout, k, shown, b = strand_layout()
        link = RecordingLink(errors=True)
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}})
        await asyncio.sleep(0.5)
        await settle()
        assert phone_sees(link)[shown.id] == shown.value == 1
        assert layout._runtime._flusher is None and not layout._runtime.dirty
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def never_recovers(monkeypatch, slow=0.0):
    calls = []

    async def failing(self, key, value):
        if str(key).startswith("keep."):
            calls.append(1)
            if slow:
                await asyncio.sleep(slow)
            raise RuntimeError("disk full")
    monkeypatch.setattr(Store, "set", failing)
    return calls


def test_flush_retry_is_bounded_and_new_values_still_land(monkeypatch):
    monkeypatch.setattr(smart_run, "RETRY", (0.01, 0.01, 0.01))
    calls = never_recovers(monkeypatch, slow=0.03)

    async def go():
        layout = Layout("T")
        k = layout.ui.statTile("Kept", value=0, keep=True)
        shown = layout.ui.statTile("Shown", value=0)
        link = RecordingLink(errors=True)
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        k.value = 1
        while len(calls) < 4:                         # the last allowed try is in flight
            await asyncio.sleep(0.001)
        shown.value = 42
        await asyncio.sleep(0.4)
        assert len(calls) == 4                        # bounded: first try and three retries
        assert phone_sees(link)[shown.id] == 42
        rt = layout._runtime
        assert rt._flusher is None and not rt.pending
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_frames_are_not_delayed_by_a_failing_keep_save(monkeypatch):
    calls = never_recovers(monkeypatch)               # the default RETRY (0.5, 1, 2)

    async def go():
        layout = Layout("T")
        k = layout.ui.statTile("Kept", value=0, keep=True)
        shown = layout.ui.statTile("Shown", value=0)
        link = RecordingLink(errors=True)
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        k.value = 1
        await asyncio.sleep(0.05)
        for i in range(1, 8):
            shown.value = i
            await asyncio.sleep(0.03)
            await settle()
            assert phone_sees(link)[shown.id] == i     # at once, not after keep's backoff
        assert len(calls) <= 2
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_shared_writes_are_not_delayed_by_a_failing_keep_save(monkeypatch):
    never_recovers(monkeypatch)

    async def go():
        layout = Layout("T")
        k = layout.ui.statTile("Kept", value=0, keep=True)
        s = layout.ui.statTile("Shared", value=0, shared=True)
        hub = LinkHub(layout.to_dict(), RecordingLink())
        await smart_run.attach(layout, hub)
        k.value = 1
        await asyncio.sleep(0.05)
        s.value = 9
        await asyncio.sleep(0.05)
        assert hub.shared.get(s.id) == 9
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_change_during_the_last_try_is_not_stranded(monkeypatch):
    monkeypatch.setattr(smart_run, "RETRY", (0.01, 0.01, 0.01))

    async def go():
        layout = Layout("T")
        shown = layout.ui.statTile("Shown", value=0)
        link = RecordingLink(errors=True)
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        real = hub.broadcast
        n = {"calls": 0}

        async def flaky(t, d):
            n["calls"] += 1
            c = n["calls"]
            await asyncio.sleep(0.03)
            if c <= 4:
                raise RuntimeError("link down")
            return await real(t, d)
        hub.broadcast = flaky
        shown.value = 1
        while n["calls"] < 4:
            await asyncio.sleep(0.001)
        shown.value = 2                               # during the last allowed send; the link is fine after
        await asyncio.sleep(0.4)
        assert phone_sees(link)[shown.id] == 2 and not layout._runtime.pending
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_keep_change_during_the_last_try_is_saved(monkeypatch):
    monkeypatch.setattr(smart_run, "RETRY", (0.01, 0.01, 0.01))
    real = Store.set
    calls = []

    async def store(self, key, value):
        if str(key).startswith("keep."):
            calls.append(1)
            await asyncio.sleep(0.03)
            if len(calls) <= 4:
                raise RuntimeError("disk full")
        return await real(self, key, value)
    monkeypatch.setattr(Store, "set", store)

    async def go():
        layout = Layout("T")
        k = layout.ui.statTile("Kept", value=0, keep=True)
        hub = LinkHub(layout.to_dict(), RecordingLink(errors=True))
        await smart_run.attach(layout, hub)
        k.value = 1
        while len(calls) < 4:
            await asyncio.sleep(0.001)
        k.value = 2
        await asyncio.sleep(0.4)
        assert (await hub.store.get("keep." + k.id))["v"] == 2 and not layout._runtime.dirty
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_detach_after_giving_up_saves_what_is_left(monkeypatch):
    monkeypatch.setattr(smart_run, "RETRY", (0.01, 0.01))
    real = Store.set
    ok = {"on": False}

    async def store(self, key, value):
        if str(key).startswith("keep.") and not ok["on"]:
            raise RuntimeError("disk full")
        return await real(self, key, value)
    monkeypatch.setattr(Store, "set", store)

    async def go():
        layout = Layout("T")
        k = layout.ui.statTile("Kept", value=0, keep=True)
        hub = LinkHub(layout.to_dict(), RecordingLink())
        await smart_run.attach(layout, hub)
        k.value = 7
        await asyncio.sleep(0.2)
        assert layout._runtime._flusher is None and layout._runtime.dirty     # gave up and exited
        ok["on"] = True                                # the store recovers
        await smart_run.detach(layout)
        assert (await hub.store.get("keep." + k.id))["v"] == 7
        await hub.close()
    run(go())


def test_detach_during_backoff_still_sends_the_last_frame(monkeypatch):
    monkeypatch.setattr(smart_run, "RETRY", (30, 30))
    never_recovers(monkeypatch)

    async def go():
        layout = Layout("T")
        k = layout.ui.statTile("Kept", value=0, keep=True)
        shown = layout.ui.statTile("Shown", value=0)
        s = layout.ui.statTile("Shared", value=0, shared=True)
        link = RecordingLink(errors=True)
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        k.value = 1
        await asyncio.sleep(0.05)                     # the save failed; the flusher waits 30 s
        task = layout._runtime._flusher
        assert task is not None
        shown.value = 7
        s.value = 8
        loop = asyncio.get_event_loop()
        t0 = loop.time()
        await smart_run.detach(layout)
        assert loop.time() - t0 < 1 and task.done()
        assert phone_sees(link)[shown.id] == 7 and hub.shared.get(s.id) == 8
        await hub.close()
    run(go())


# ---- a single-file hub is still checked ---------------------------------------------------------
GOOD = ("import os\nfrom carterkit import Layout\nlayout = Layout('A')\n"
        "c = layout.ui.statTile('Count', value=0)\n")


def put(tmp_path, text, name="a.py", **more):
    p = tmp_path / name
    p.write_text(text)
    for n, t in more.items():
        (tmp_path / (n + ".py")).write_text(t)
    return str(p)


def test_hub_check_still_checks(tmp_path):
    ok = project.check(put(tmp_path, GOOD), hub=True)
    assert [f["severity"] for f in ok] == ["info"] and "runs as a hub on a computer" in ok[0]["detail"]

    typo = project.check(put(tmp_path, GOOD.replace("value=0", "vale=0"), "typo.py"), hub=True)
    assert any(f["severity"] == "error" and "vale" in f["detail"] for f in typo)

    nolay = project.check(put(tmp_path, "import os\nprint(os.getcwd())\n", "nolay.py"), hub=True)
    assert any(f["severity"] == "error" and "Layout" in f["detail"] for f in nolay)

    gone = project.check(put(tmp_path, GOOD.replace("import os", "import jsonn"), "gone.py"), hub=True)
    assert any(f["severity"] == "error" and "jsonn" in f["detail"] for f in gone)

    sub = tmp_path / "sib"
    sub.mkdir()
    path = put(sub, "import os\nimport helper\nfrom carterkit import Layout\nlayout = Layout('A')\n"
               "layout.ui.statTile('Count', value=helper.X)\n", helper="X = 1\n")
    found = project.check(path, hub=True)
    assert [f["severity"] for f in found] == ["info"]


def test_hub_import_not_found_names_the_fix(tmp_path):
    found = project.check(put(tmp_path, GOOD.replace("import os", "import jsonn"), "gone.py"), hub=True)
    assert [f["severity"] for f in found] == ["error"]
    assert "no module named jsonn; is it spelled right?" in found[0]["detail"]
    assert found[0]["detail"].count("gone.py") == 0 and found[0]["where"] == "gone.py"


def test_every_example_hub_checks_clean():
    paths = sorted(list((ROOT / "examples").glob("*.py")) + list((ROOT / "examples").glob("*/*.py")))
    hubs = 0
    for p in paths:
        found = project.check(str(p), hub=True)
        if any(f["severity"] == "info" and "runs as a hub" in f["detail"] for f in found):
            hubs += 1
            assert [f for f in found if f["severity"] == "error"] == [], p
    assert hubs == 14


def test_old_builder_hub_checks_and_a_bad_one_fails(tmp_path):
    old = "import os\nfrom carterkit.layout import Layout\nwith Layout('Old', cols=4, rows=3) as ui:\n    ui.gauge('level')\n"
    assert [f["severity"] for f in project.check(put(tmp_path, old), hub=True)] == ["info"]
    bad = project.check(put(tmp_path, old.replace("ui.gauge('level')", "ui.nonexistent('level')"), "b.py"), hub=True)
    assert any(f["severity"] == "error" for f in bad)


def test_hub_build_still_refuses_without_running(tmp_path):
    marker = tmp_path / "ran"
    path = put(tmp_path, "import os\nopen(%r, 'w').write('x')\n" % str(marker))
    with pytest.raises(project.ProjectError):
        project.build(path, str(tmp_path / "x.carter"))
    assert not marker.exists()


# ---- groups grow as children land, with or without `with` ---------------------------------------
def kids(layout):
    return layout.to_dict()["tabs"][0]["children"]


def test_group_without_with():
    layout = Layout("T")
    g = layout.ui.group("W")
    for n in "abc":
        g.ui.statTile(n, value=1)
    layout.ui.divider("After")
    c = kids(layout)
    group, divider = c[0], c[1]
    assert group["span"][0] == 6 + 1                 # three tiles stacked in the default 2 columns... plus the title
    assert divider["position"][0] >= group["span"][0]
    assert all(f.get("kind") != "overlap" for f in validate_layout(layout.to_dict()))


def test_group_grows_as_children_land_then_next_flows_below():
    layout = Layout("T")
    g = layout.ui.group("W", columns=4)
    g.ui.statTile("a", value=1)
    assert layout._tabs[0][1]["children"][0]["span"][0] == 3 + 1
    g.ui.statTile("b", value=1)
    g.ui.statTile("c", value=1)
    nxt = layout.ui.statTile("below", value=1, cols=4)
    assert nxt._d["position"][0] >= kids(layout)[0]["span"][0]


def test_nested_groups_without_with_size_on_the_first_to_dict():
    layout = Layout("T")
    outer = layout.ui.group("Outer", columns=4)
    inner = outer.ui.group("Inner", columns=4)
    for n in "abcd":
        inner.ui.statTile(n, value=1)
    d = layout.to_dict()["tabs"][0]["children"][0]
    i = d["children"][0]
    assert i["grid"]["rows"] == 6 and i["span"][0] == 7
    assert d["grid"]["rows"] == 7 and d["span"][0] == 8
    assert layout.to_dict() == layout.to_dict()


def test_unlabelled_group_has_no_title_row():
    layout = Layout("T")
    g = layout.ui.group()
    g.ui.statTile("a", value=1)
    assert kids(layout)[0]["span"][0] == 3


def test_group_with_rows_accepts_content_equal_to_rows_and_refuses_more():
    layout = Layout("T")
    with layout.ui.group("Bedroom", rows=4, cols=4) as g:        # groups.md's card: span == grid rows
        g.ui.toggle("Lamp", value=True, rows=2, cols=2)
        g.ui.statTile("Temp", value=1, rows=2, cols=2)
        g.ui.slider("Blinds", value=40, rows=2, cols=4)
    d = kids(layout)[0]
    assert d["span"][0] == 4 and d["grid"]["rows"] == 4
    with pytest.raises(LayoutError, match="rows=3"):
        with layout.ui.group("W", rows=2) as g:
            g.ui.statTile("a", value=1)


@pytest.mark.parametrize("rows", [None, 5])
def test_group_in_group_grows_the_outer(rows):
    layout = Layout("T")
    outer = layout.ui.group("Outer", columns=4)
    inner = outer.ui.group("Inner", rows=rows, columns=4) if rows else outer.ui.group("Inner", columns=4)
    layout.ui.divider("After")
    c = kids(layout)
    o, d = c[0], c[1]
    assert o["span"][0] == o["grid"]["rows"] + 1 and o["grid"]["rows"] >= (rows or 3)
    assert d["position"][0] >= o["position"][0] + o["span"][0]
    assert all(f.get("kind") != "overlap" for f in validate_layout(layout.to_dict()))


# ---- a live reload keeps the phone's wake ------------------------------------------------------
def test_reload_keeps_phone_wake():
    async def go():
        seen = []

        def make():
            layout = Layout("T")

            @layout.on_wake
            def woke(reason):
                seen.append(reason)
            return layout
        link = RecordingLink()
        a = make()
        d = a.to_dict()
        d["background"] = [{"type": "refresh", "send": {"event": "phone_woke"}}]
        hub = LinkHub(d, link)
        await smart_run.attach(a, hub)
        await hub.handle({"t": "event", "frame": {"msg_type": "phone_woke", "reason": "refresh"}})
        assert seen == ["refresh"]
        await smart_run.detach(a)
        hub.reset_handlers()
        b = make()
        await smart_run.attach(b, hub)
        await hub.handle({"t": "event", "frame": {"msg_type": "phone_woke", "reason": "refresh"}})
        assert seen == ["refresh", "refresh"]
        await smart_run.detach(b)
        await hub.close()
    run(go())


# ---- hovers and docs agree with the runtime -----------------------------------------------------
def test_hovers_and_share_page_agree():
    pyi = (ROOT / "carterkit" / "smart_ui.pyi").read_text()
    rows = [ln for ln in pyi.splitlines() if ln.strip().startswith("rows: Height of the whole group")]
    assert rows and "Default: 3" not in rows[0] and "sized" in rows[0]
    keeps = [ln for ln in pyi.splitlines() if ln.strip().startswith("keep: Remember")]
    assert keeps and all("needs value=" in ln for ln in keeps)
    page = (ROOT / "docs" / "start" / "share-it-with-someone.md").read_text()
    assert "refused" in page and "handler stops" in page
