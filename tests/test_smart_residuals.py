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
@pytest.mark.parametrize("ctype", ["chart", "sparkline"])
def test_history_fields_refused(ctype):
    layout = Layout("T")
    for kw in ({"limit": 50}, {"series": ["kWh"]}):
        with pytest.raises(LayoutError) as e:
            getattr(layout.ui, ctype)("Power", value=[1, 2], **kw)
        assert "history=" in str(e.value) and list(kw)[0] in str(e.value)
    getattr(layout.ui, ctype)("Ok", value=[1, 2], history={"series": ["kWh"], "limit": 50})


def test_history_hover_does_not_promise_keywords():
    text = (ROOT / "carterkit" / "smart_ui.pyi").read_text()
    for line in text.splitlines():
        if line.strip().startswith("history:") and "Groups these options" in line:
            assert "can be given directly" not in line.split("Groups these options")[1].split("Does:")[0]
            assert "history=" in line or "written inside history" in line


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
        link = RecordingLink()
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


def test_flush_retry_is_bounded_and_closing_cancels_it(monkeypatch):
    calls = []

    async def failing(self, key, value):
        if str(key).startswith("keep."):
            calls.append(1)
            raise RuntimeError("disk full")

    monkeypatch.setattr(Store, "set", failing)

    async def bounded():
        monkeypatch.setattr(smart_run, "RETRY", (0.01, 0.01))
        layout, k, shown, b = strand_layout()
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}})
        await asyncio.sleep(0.4)
        assert len(calls) == 3                       # the first try and two retries, then it stops
        assert layout._runtime._flusher is None
        await smart_run.detach(layout)
        await hub.close()

    async def closing():
        monkeypatch.setattr(smart_run, "RETRY", (30, 30))
        layout, k, shown, b = strand_layout()
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await hub.handle({"t": "event", "frame": {"msg_type": b.id, "value": ""}})
        await asyncio.sleep(0.2)
        task = layout._runtime._flusher
        assert task is not None                      # waiting out its backoff
        t0 = asyncio.get_event_loop().time()
        await smart_run.detach(layout)
        assert asyncio.get_event_loop().time() - t0 < 1
        assert task.done()
        await hub.close()
    run(bounded())
    run(closing())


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
    ok = project.check(put(tmp_path, GOOD))
    assert [f["severity"] for f in ok] == ["info"] and "runs as a hub on a computer" in ok[0]["detail"]

    typo = project.check(put(tmp_path, GOOD.replace("value=0", "vale=0"), "typo.py"))
    assert any(f["severity"] == "error" and "vale" in f["detail"] for f in typo)

    nolay = project.check(put(tmp_path, "import os\nprint(os.getcwd())\n", "nolay.py"))
    assert any(f["severity"] == "error" and "Layout" in f["detail"] for f in nolay)

    gone = project.check(put(tmp_path, GOOD.replace("import os", "import jsonn"), "gone.py"))
    assert any(f["severity"] == "error" and "jsonn" in f["detail"] for f in gone)

    sub = tmp_path / "sib"
    sub.mkdir()
    path = put(sub, "import os\nimport helper\nfrom carterkit import Layout\nlayout = Layout('A')\n"
               "layout.ui.statTile('Count', value=helper.X)\n", helper="X = 1\n")
    found = project.check(path)
    assert [f["severity"] for f in found] == ["info"]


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


def test_group_with_rows_counts_the_title():
    layout = Layout("T")
    with pytest.raises(LayoutError, match="rows=4"):
        with layout.ui.group("W", rows=3) as g:
            g.ui.statTile("a", value=1)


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
