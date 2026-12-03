"""A test of layout logic fails when the logic fails (TURBULENCE.md fix 13): handler and run() errors, and a
confirm answer the link would ignore, are loud."""
import asyncio

import pytest

from carterkit.script import RecordingLink, ScriptError, Session

LAYOUT = {"version": 1, "name": "T", "tabs": [{"id": "m", "title": "M", "icon": "star",
          "grid": {"columns": 2, "rows": 1}, "children": [
              {"id": "go", "type": "button", "position": [0, 0], "span": [1, 1]},
              {"id": "n", "type": "statTile", "position": [0, 1], "span": [1, 1], "defaultValue": 0}]}]}

HANDLER_FAILS = '''
async def run(hub):
    @hub.on("go")
    async def go(frame):
        await hub.push("n", 1 / 0)
    await hub.push("n", 0)
'''

RUN_FAILS = '''
async def run(hub):
    await hub.push("n", 1)
    await hub.push("nope", 2)
'''


def _go(source, link, use=True):
    async def go():
        s = Session(source, link, layout=LAYOUT).start()
        await s.finished.wait()
        if use:
            frame, _ = s.hub.sent_by("go")
            await s.handle({"t": "event", "frame": frame})
        return s
    return asyncio.run(go())


def test_a_handler_error_fails_the_test():
    with pytest.raises(ScriptError, match="ZeroDivisionError"):
        _go(HANDLER_FAILS, RecordingLink())


def test_a_test_that_expects_the_error_says_so():
    link = RecordingLink(errors=True)
    _go(HANDLER_FAILS, link)
    assert "ZeroDivisionError" in link.of("error")[0]["text"]


def test_a_run_that_failed_fails_the_next_use():
    link = RecordingLink()
    with pytest.raises(ScriptError, match="no control with id 'nope'"):
        _go(RUN_FAILS, link)


def test_a_run_failure_is_kept_on_the_session():
    s = _go(RUN_FAILS, RecordingLink(errors=True), use=False)
    assert "nope" in str(s.failed)


def test_a_confirm_answer_in_the_table_is_refused():
    with pytest.raises(ValueError, match='answer="cancel"'):
        RecordingLink({"confirm": lambda args: "cancel"})


def test_no_layout_says_how_to_pass_layout_json():
    with pytest.raises(ScriptError, match=r'layout=json\.load\(open\("layout\.json"\)\)'):
        Session("async def run(hub):\n    pass\n", RecordingLink())
