"""The start examples: each builds, checks clean, stays short, and does what its page says."""
import ast
import asyncio
import glob
import importlib.util
import os
import re

import pytest

from carterkit import _resources, phone, project, smart_run, validate
from carterkit.script import LinkHub, RecordingLink
from carterkit.testing import PeerRoom

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = os.path.join(ROOT, "examples", "start")
PAGES = os.path.join(ROOT, "docs", "start")
PHONE = ["counter", "web_gauge", "daily_total", "share", "counter_handler", "web_gauge_feed", "daily_total_handler",
         "log", "log_form", "daily_chart", "surfaces", "scan_log"]
NAMES = PHONE + ["computer"]
CONTROLDOCS = os.path.join(ROOT, "carterkit", "controldocs")


def path(name):
    return os.path.join(START, name + ".py")


def load_layout(name):
    spec = importlib.util.spec_from_file_location("start_" + name, path(name))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.layout


def code_lines(name):
    src = open(path(name)).read()
    tree = ast.parse(src)
    first = tree.body[0]
    skip = set(range(first.lineno, first.end_lineno + 1)) if isinstance(first, ast.Expr) else set()
    return [n for n, line in enumerate(src.splitlines(), 1)
            if n not in skip and line.strip() and not line.strip().startswith("#")]


def run(coro):
    asyncio.run(asyncio.wait_for(coro, 10))


async def settle(turns=60):
    for _ in range(turns):
        await asyncio.sleep(0)


@pytest.mark.parametrize("name", PHONE)
def test_builds_checks_and_validates(name, tmp_path):
    found = project.check(path(name))
    # a daily count the app keeps gets one note: its log's limit
    assert [f for f in found if not (f["severity"] == "info" and "50,000 rows" in f["detail"])] == []
    assert len(found) == (1 if name in ("daily_total", "daily_chart", "surfaces") else 0), found
    out = project.build(path(name), str(tmp_path / (name + ".carter")))
    assert os.path.isfile(out)
    assert validate.validate_layout(project.layout_of(path(name)), _resources.catalog()) == []


SAYS = ("computer.py uses os, which a phone package can't, so it runs as a hub on a computer "
        "(carterkit run) and can't be built into a package")


CHECK_SAYS = ("computer.py uses os, so it runs as a hub on a computer; `carterkit check --hub computer.py` runs it "
              "to check it (only for files you trust)")


def test_computer_checks_clean_as_a_hub_with_a_note(tmp_path):
    assert project.check(path("computer")) == [{"severity": "info", "where": "computer.py", "detail": CHECK_SAYS}]
    found = project.check(path("computer"), hub=True)
    assert found == [{"severity": "info", "where": "computer.py", "detail": SAYS}]
    assert validate.validate_layout(load_layout("computer").to_dict(), _resources.catalog()) == []


def test_computer_build_refuses_with_the_same_sentence(tmp_path):
    with pytest.raises(project.ProjectError) as e:
        project.build(path("computer"), str(tmp_path / "c.carter"))
    assert str(e.value) == SAYS


def test_computer_run_phone_refuses_with_the_same_sentence(tmp_path):
    async def go():
        async with phone.PhoneRun(path("computer"), engine=phone.find_engine() or "x"):
            pass
    with pytest.raises((phone.PhoneError, project.ProjectError)) as e:
        asyncio.run(go())
    assert SAYS in str(e.value)


@pytest.mark.parametrize("name", NAMES)
def test_under_twenty_lines(name):
    assert len(code_lines(name)) < 20


async def press(hub, ctl):
    await hub.handle({"t": "event", "frame": {"msg_type": ctl.id, "value": ""}})
    await settle()


@pytest.mark.parametrize("name", ["counter", "counter_handler"])
def test_counter_remembers(name):
    async def go():
        layout = load_layout(name)
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await settle()
        for _ in range(3):
            await press(hub, layout._controls[1])
        assert link.frames("state")[-1] == {"msg_type": "state", "count": 3}
        await smart_run.detach(layout)
        again = load_layout(name)
        hub2 = LinkHub(again.to_dict(), RecordingLink())
        hub2.link.stored.update(link.stored)
        await smart_run.attach(again, hub2)
        await settle()
        assert hub2.link.frames("state")[0] == {"msg_type": "state", "count": 3}
        await smart_run.detach(again)
    run(go())


@pytest.mark.parametrize("name", ["daily_total", "daily_total_handler"])
def test_daily_total_adds_250_and_resets(name):
    async def go():
        layout = load_layout(name)
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await settle()
        await press(hub, layout._controls[1])
        await press(hub, layout._controls[1])
        assert link.frames("state")[-1]["millilitres_today"] == 500
        await layout._runtime.reset_daily()
        await settle()
        assert link.frames("state")[-1]["millilitres_today"] == 0
        await smart_run.detach(layout)
    run(go())


def test_web_gauge_feed_shows_a_recorded_answer():
    async def go():
        layout = load_layout("web_gauge_feed")
        answer = {"status": 200, "headers": {}, "text": '{"current": {"temperature_2m": 7.5}}'}
        link = RecordingLink({"fetch": answer})
        hub = LinkHub(layout.to_dict(), link, fetch_hosts=["api.open-meteo.com"])
        await smart_run.attach(layout, hub)
        for _ in range(300):
            await asyncio.sleep(0)
            if hub.feeds["feed_oslo_now"].frame is not None:
                break
        frame = hub.feeds["feed_oslo_now"].frame
        assert frame["status"] == "LIVE" and frame["value"] == 7.5
        gauge = layout.to_dict()["tabs"][0]["children"][0]
        assert gauge["min"] == -20 and gauge["max"] == 40 and gauge["unit"] == "celsius"
        assert gauge["sync"][0]["filter"] == {"msg_type": "feed_oslo_now"} and gauge["sync"][0]["staleAfter"] == 2700
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_web_gauge_feed_says_so_when_the_source_is_down():
    async def go():
        layout = load_layout("web_gauge_feed")
        link = RecordingLink({"fetch": {"status": 503, "headers": {}, "text": ""}})
        hub = LinkHub(layout.to_dict(), link, fetch_hosts=["api.open-meteo.com"])
        await smart_run.attach(layout, hub)
        for _ in range(300):
            await asyncio.sleep(0)
            if hub.feeds["feed_oslo_now"].frame is not None:
                break
        frame = hub.feeds["feed_oslo_now"].frame
        assert frame["status"] == "UNAVAILABLE" and "value" not in frame      # nothing invented
        await smart_run.detach(layout)
        await hub.close()
    run(go())


def test_share_shows_the_same_tally_on_both_copies():
    async def go():
        room = PeerRoom()
        copies = []
        for who in ("a", "b"):
            layout = load_layout("share")
            hub = LinkHub(layout.to_dict(), room.link(who), peers=room.identity(who))
            hub.peers.beat, hub.peers.gone = 0.05, 0.2
            await smart_run.attach(layout, hub)
            copies.append((layout, hub))
        await room.settle()
        for n, who in enumerate((0, 1, 0), 1):
            layout, hub = copies[who]
            await press(hub, layout._controls[1])
            for _ in range(300):
                await room.settle()
                if all(c[0]._controls[0].value == n for c in copies):
                    break
        for layout, hub in copies:
            shown = [f for f in hub.link.frames() if "tally" in f][-1]["tally"]
            assert shown == 3
        for layout, hub in copies:
            await smart_run.detach(layout)
            await hub.close()
    run(go())


def test_computer_shows_the_reading_it_takes_every_few_seconds(monkeypatch):
    async def go():
        spec = importlib.util.spec_from_file_location("start_computer", path("computer"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.reading = lambda: 42
        layout = mod.layout
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        await settle()
        assert link.frames("state")[-1]["busy"] == 42
        await smart_run.detach(layout)
    run(go())


def test_computer_reading_is_a_percentage():
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("start_computer2", path("computer")))
    mod.__spec__.loader.exec_module(mod)
    assert 0 <= mod.reading() <= 100


def fences(text):
    return re.findall(r"```python\n(.*?)```", text, re.S)


def test_every_page_includes_an_example_verbatim():
    pages = sorted(glob.glob(os.path.join(PAGES, "*.md")))
    assert len(pages) == 8
    sources = {open(path(n)).read() for n in NAMES}
    used = set()
    for page in pages:
        if page.endswith("what-a-control-can-do.md"):
            continue                                       # its examples are the fixtures, tested below
        blocks = fences(open(page).read())
        assert blocks, page
        for block in blocks:
            assert block in sources, page
            used.add(block)
    assert used == sources


def link_ids():
    out = set(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(CONTROLDOCS, "*.md")))
    out |= set(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(CONTROLDOCS, "guide", "**", "*.md"), recursive=True))
    out |= set(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(PAGES, "*.md")))
    return out


def test_page_links_name_real_docs():
    known = link_ids()
    for page in glob.glob(os.path.join(PAGES, "*.md")):
        text = open(page).read()
        assert not re.search(r"\]\([^)]*\.md", text), page
        for target in re.findall(r"\[\[([^\]]+)\]\]", text):
            name = target.split("|")[0].split("#")[0].strip()
            assert name in known, (page, target)


def test_pages_have_the_guide_frontmatter():
    for page in glob.glob(os.path.join(PAGES, "*.md")):
        text = open(page).read()
        head = text.split("---")[1]
        for key in ("id:", "title:", "answers:", "words:", "see:"):
            assert key in head, (page, key)
        assert re.search(r"^id: " + re.escape(os.path.basename(page)[:-3]) + "$", head, re.M), page
        assert "mini app" not in text.lower()


ENGINE = phone.find_engine()


@pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")
@pytest.mark.parametrize("name", ["counter_handler", "daily_total_handler"])
def test_press_checks_run_in_the_engine_like_on_cpython(name, tmp_path):
    from carterkit.script import Session

    src = open(path(name)).read()
    button = load_layout(name)._controls[1].id

    async def cpython():
        link = RecordingLink()
        s = Session(src, link).start()
        await asyncio.sleep(0.05)
        for _ in range(2):
            await s.handle({"t": "event", "frame": {"msg_type": button, "value": ""}})
            await asyncio.sleep(0.05)
        await s.stop()
        return link.frames("state")

    async def engine():
        async with phone.PhoneRun(path(name), engine=ENGINE, store_path=str(tmp_path / 'store.json')) as r:
            for _ in range(2):
                await r.event({"msg_type": button, "value": ""})
                await asyncio.sleep(0.05)
            assert not r.errors, r.errors
            return r.frames("state")

    want = asyncio.run(asyncio.wait_for(cpython(), 20))
    got = asyncio.run(asyncio.wait_for(engine(), 60))
    assert len(want) >= 3 and got == want


@pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")
@pytest.mark.parametrize("name", PHONE)
def test_every_example_starts_in_the_engine(name, tmp_path):
    async def go():
        async with phone.PhoneRun(path(name), engine=ENGINE, store_path=str(tmp_path / "s.json"),
                                  fetch_hosts=["api.open-meteo.com"]) as r:
            await asyncio.sleep(0.3)
            assert not r.errors, r.errors
            if project.needs_logic(path(name)):
                assert r.frames("state")         # a layout of fast-path controls has no logic to start
    asyncio.run(asyncio.wait_for(go(), 60))


def not_words():
    """The words.md "Not" column: each forbidden word, with the phrases that stay allowed."""
    table = open(os.path.join(CONTROLDOCS, "guide", "words.md")).read()
    out = []
    for line in table.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4 or cells[3] in ("Not", "—") or set(cells[3]) <= set("-"):
            continue
        for part in re.split(r",\s*(?![^\[]*\])", cells[3]):
            m = re.match(r"([^\[]+?)\s*(?:\[(.*)\])?$", part.strip())
            word = m.group(1).strip()
            allowed = [a.strip() for a in (m.group(2) or "").replace(";", ",").split(",")]
            allowed = [a for a in allowed if a and "colour slot" not in a or a in ("stat tile", "stat tiles")]
            out.append((word, [a for a in allowed if word in a]))
    return out


def prose(text):
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)           # frontmatter
    text = re.sub(r"```.*?```", "", text, flags=re.S)                  # the example
    text = re.sub(r"`[^`]*`", "", text)                                # code words
    return re.sub(r"\[\[[^\]]*\]\]", "", text)


def test_the_pages_use_no_word_from_the_guides_not_column():
    words = not_words()
    assert ("tile", ["stat tile", "stat tiles"]) in words
    for page in glob.glob(os.path.join(PAGES, "*.md")):
        text = prose(open(page).read()).lower()
        for word, allowed in words:
            plain = text
            for a in allowed:
                plain = plain.replace(a, " ")
            assert not re.search(r"\b" + re.escape(word.lower()) + r"s?\b", plain), (page, word)


def test_check_command_says_hub_not_builds(capsys):
    from carterkit import cli
    rc = cli.main(["check", path("computer")])
    out = capsys.readouterr().out
    assert rc == 0 and "check --hub computer.py" in out and "ok:" not in out
    rc = cli.main(["check", "--hub", path("computer")])
    out = capsys.readouterr().out
    assert rc == 0 and "checks clean as a hub" in out and "builds" not in out.split("ok:")[1]


# ---- the reference page and the fast path ----------------------------------------------------

FIXTURES = os.path.join(ROOT, "tests", "fixtures", "does")
REFERENCE = os.path.join(PAGES, "what-a-control-can-do.md")


def fixture_python(name):
    import json
    with open(os.path.join(FIXTURES, name + ".json")) as f:
        return json.load(f)["python"]


def test_reference_is_fresh():
    import subprocess
    import sys
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "gen-smart.py"), "--check"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr


def test_reference_lists_every_action():
    text = open(REFERENCE).read()
    for form, fx in (("add(", "kept_add"), ("sub(", "kept_sub"), ("set(", "kept_set"), ("toggle(", "kept_toggle"),
                     ("daily=True", "daily_add"), ("keep=True", "kept_number_input"), ("layout.web(", "web_source")):
        sections = [sec for sec in text.split("\n## ") if "`" in sec.split("\n", 3)[2] and form in sec.split("\n", 3)[2]]
        assert sections, form
        sec = sections[0]
        assert "- Arguments:" in sec and "- Applies to:" in sec, form
        assert "runs on every phone" in sec.lower() or "Runs on every phone" in sec, form
        assert "layout logic" in sec, form
        assert fixture_python(fx) in sec, form                   # the fixture's Python, verbatim
    daily = [sec for sec in text.split("\n## ") if sec.startswith("Count each day")][0]
    assert "50,000 rows" in daily
    assert "`shared=True` on a control means every copy of the layout" in text
    assert "\"shared\": true" in text and "between phones" in text and "on the same phone" in text
    assert "Give it id= before you rename it" in text
    assert "## Need more? Write a handler" in text


def test_reference_frontmatter():
    text = open(REFERENCE).read()
    head = text.split("---")[1]
    assert "id: what-a-control-can-do" in head and "title: What a control can do" in head
    answers = re.search(r"^answers: (\[.*\])$", head, re.M).group(1)
    import json
    got = json.loads(answers)
    for q in ("how do I make a button add one", "how do I show a number from a website",
              "what can a button do without code", "when does my layout need layout logic"):
        assert q in got
    assert "see:" in head and "words:" in head
    assert "mini app" not in text.lower() and "script" not in prose(text).lower()


@pytest.mark.parametrize("name", ["counter", "daily_total", "web_gauge"])
def test_first_example_fast(name):
    page = {"counter": "make-it-remember", "daily_total": "count-today-start-fresh-tomorrow",
            "web_gauge": "show-a-number-from-the-web"}[name]
    first = fences(open(os.path.join(PAGES, page + ".md")).read())[0]
    assert first == open(path(name)).read()
    report = project.logic_report(path(name))
    assert report["needs_logic"] is False
    assert all(c["runs"] == "app" for c in report["controls"].values())


@pytest.mark.parametrize("name", ["counter_handler", "daily_total_handler", "web_gauge_feed", "share"])
def test_handler_forms_use_layout_logic(name):
    assert project.logic_report(path(name))["needs_logic"] is True


def test_share_page_says_it_uses_layout_logic():
    assert "uses layout logic" in open(os.path.join(PAGES, "share-it-with-someone.md")).read()


def test_web_page_says_what_happens_offline():
    text = open(os.path.join(PAGES, "show-a-number-from-the-web.md")).read()
    assert "no network shows the starting `value`" in text and "-99" in text
    assert "also offline" not in text


def listed(title):
    sec = [s for s in open(REFERENCE).read().split("\n## ") if s.startswith(title)][0]
    line = [ln for ln in sec.splitlines() if ln.startswith("- Applies to:")][0]
    return re.findall(r"`(\w+)`", line)


@pytest.mark.parametrize("title,shape", [
    ("Add to a number", "add"), ("Take from a number", "sub"), ("Set a value", "set"), ("Flip a switch", "toggle")])
def test_listed_types_run_on_every_phone_for_a_press(title, shape, tmp_path):
    from carterkit.smart_kinds import KINDS
    names = listed(title)
    assert names and "accordion" not in names and "carousel" not in names and "flipCard" not in names
    assert {"statTile", "gauge"} <= set(names) or shape == "toggle"
    for t in names:
        ok = False
        for val in (1, True, "a"):
            act = {"add": "add(1)", "sub": "sub(1)", "set": "set(%r)" % val, "toggle": "toggle()"}[shape]
            f = tmp_path / (t + shape + ".py")
            f.write_text("from carterkit import Layout\nlayout = Layout('P')\nc = layout.ui.%s('X', value=%r, keep=True)\n"
                         "b = layout.ui.button('Go', does=c.%s)\n" % (t, val, act))
            try:
                ok = project.logic_report(str(f))["needs_logic"] is False
            except project.ProjectError:
                continue
            break
        assert ok, t


def test_listed_daily_and_web_types_run_on_every_phone(tmp_path):
    for t in listed("Count each day"):
        f = tmp_path / (t + "d.py")
        f.write_text("from carterkit import Layout\nlayout = Layout('P')\nc = layout.ui.%s('X', value=0, keep=True, daily=True)\n"
                     "b = layout.ui.button('Go', does=c.add(1))\n" % t)
        assert project.logic_report(str(f))["needs_logic"] is False, t
    web = listed("Show a number from a website")
    assert "gauge" in web and "statTile" in web
    for t in web:
        f = tmp_path / (t + "w.py")
        f.write_text("from carterkit import Layout\nlayout = Layout('P')\nc = layout.ui.%s('X', value=0, source=layout.web('https://a.example/x', path='a.b'))\n" % t)
        assert project.logic_report(str(f))["needs_logic"] is False, t


def test_reference_wording_after_review():
    text = open(REFERENCE).read()
    assert "A handler or a button that reads or changes this control is a build error." in text
    assert "The control can't have `does=` itself; put `does=` on a separate button." in text
    assert "@layout.feed(url, every=..., into=...)" in text
    assert "needs `hosts` named" not in text
    daily = [s for s in text.split("\n## ") if s.startswith("Count each day")][0]
    assert "has `keep=True`" in daily and "- How it works:" in daily and "50,000 rows" in daily
    assert "text on a number" in text and "daily control that a person changes by hand uses layout logic" in text
    web = open(os.path.join(PAGES, "show-a-number-from-the-web.md")).read()
    assert "-99 is past the bottom of the dial, so the needle sits at the bottom until the first reading" in web
    assert "min=-20, max=40" in open(os.path.join(ROOT, "examples", "start", "web_gauge.py")).read()
    assert "a value past either end sits at that end" in open(os.path.join(ROOT, "carterkit", "controldocs", "gauge.md")).read()


def test_the_handler_sections_say_switching_restarts_the_kept_count():
    for page, what in (("make-it-remember.md", "count"), ("count-today-start-fresh-tomorrow.md", "total")):
        text = open(os.path.join(PAGES, page)).read()
        section = " ".join(text.split("## Need more? Write a handler", 1)[1].split("## Pick", 1)[0].split())
        assert ("Switching a layout you already use to the handler form starts the kept %s again from its starting "
                "value" % what) in section, page
