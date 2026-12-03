"""`carterkit check` catches what the smart-layouts sprint shipped by mistake (TURBULENCE.md fixes 7, 8, 13):
code that passes on a computer and misbehaves on the phone, or never runs."""
import asyncio
import json

import pytest

from carterkit import phone
from carterkit._core import ENGINE_LACKS
from carterkit.phone import logic_problems

LAYOUT = {"version": 1, "name": "T", "tabs": [{"id": "m", "title": "M", "icon": "star",
          "grid": {"columns": 2, "rows": 2}, "children": [
              {"id": "reset", "type": "button", "position": [0, 0], "span": [1, 1]},
              {"id": "total", "type": "statTile", "position": [0, 1], "span": [1, 1], "defaultValue": 0}]}],
          "background": [{"type": "refresh", "send": {"event": "phone_awake"}}]}


def lines(src):
    return [(line, text) for line, text in logic_problems(src, "main.py", LAYOUT)]


def texts(src):
    return " | ".join(t for _, t in lines(src))


def test_confirm_used_as_yes_or_no_is_an_error():
    src = ('async def run(hub):\n'
           '    @hub.on("reset")\n'
           '    async def r(frame):\n'
           '        if not await hub.confirm("Reset?", "All scores go"):\n'
           '            return\n'
           '        ok = await hub.confirm("Sure?")\n'
           '        if not ok:\n'
           '            return\n'
           '        while await hub.confirm("Again?"):\n'
           '            pass\n')
    found = lines(src)
    assert [n for n, _ in found] == [4, 7, 9]
    assert all("'cancel'" in t and '!= "confirm"' in t for _, t in found)


def test_confirm_compared_is_fine():
    src = ('async def run(hub):\n'
           '    if await hub.confirm("a") != "confirm":\n'
           '        return\n'
           '    ok = await hub.confirm("b")\n'
           '    if ok == "confirm":\n'
           '        pass\n'
           '    if (await hub.confirm("c")) in ("cancel", "timeout"):\n'
           '        pass\n')
    assert lines(src) == []


def test_a_handler_or_push_for_an_id_the_layout_lacks_is_an_error():
    src = ('async def run(hub):\n'
           '    @hub.on("rest")\n'
           '    async def r(frame):\n'
           '        await hub.push("totl", 1)\n'
           '    @hub.on("phone_awake")\n'
           '    async def w(frame):\n'
           '        await hub.push("total", 2)\n'
           '    for i in range(3):\n'
           '        await hub.push(f"cell-{i}", i)\n'
           '        hub.on(f"cell-{i}")(r)\n')
    found = lines(src)
    assert [n for n, _ in found] == [2, 4]
    assert "'rest'" in found[0][1] and "never runs" in found[0][1]
    assert "'totl'" in found[1][1]


def test_haptic_names_and_progress_units_are_checked():
    src = ('async def run(hub):\n'
           '    await hub.haptic("rigid")\n'
           '    await hub.haptic("success")\n'
           '    async with hub.progress("Steep", unit="s") as t:\n'
           '        pass\n'
           '    async with hub.progress("Steep", unit="none") as t:\n'
           '        pass\n')
    found = lines(src)
    assert [n for n, _ in found] == [2, 4]
    assert "selection, light, medium, heavy, success, warning, error" in found[0][1]
    assert "bytes, items, none" in found[1][1]


def test_a_hub_call_without_await_is_an_error():
    src = ('async def run(hub):\n'
           '    hub.toast("Saved", "ok")\n'
           '    hub.store.set("n", 1)\n'
           '    await hub.toast("Saved", "ok")\n'
           '    x = [1]\n'
           '    x.append(2)\n'
           '    layout.fetch("https://x.example")\n'
           '    cache.fetch("key")\n')
    found = lines(src)
    assert [n for n, _ in found] == [2, 3]
    assert all("without await" in t for _, t in found)


def test_what_the_phone_engine_lacks_is_an_error_with_the_way_around():
    src = ('import time, random\n'
           'from time import localtime\n'
           'async def run(hub):\n'
           '    t = time.localtime()\n'
           '    random.shuffle([1, 2])\n'
           '    name = "ada".title()\n'
           '    s = "{:,.2f}".format(1234.5)\n'
           '    n = f"{1234.5:,.1f}"\n'
           '    ok = "{:,}".format(1234)\n'
           '    c = random.choice([1, 2])\n')
    found = lines(src)
    assert [n for n, _ in found] == [2, 4, 5, 6, 7, 8]
    assert "hub.now()" in found[0][1] and "hub.now()" in found[1][1]
    assert "random.shuffle" in found[2][1]
    assert ".title()" in found[3][1]
    assert "','" in found[4][1]


def test_text_built_in_a_variable_is_not_guessed():
    src = ('async def run(hub):\n'
           '    cid = "reset"\n'
           '    @hub.on(cid)\n'
           '    async def r(frame):\n'
           '        await hub.push(cid + "x", 1)\n'
           '        await hub.haptic(frame.get("value"))\n')
    assert lines(src) == []


ENGINE = phone.find_engine()


@pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")
def test_engine_lacks_is_what_the_engine_lacks(tmp_path):
    """Every name in ENGINE_LACKS is missing in the engine, so the check never refuses what runs."""
    names = {m: sorted(a) for m, a in ENGINE_LACKS.items()}
    (tmp_path / "carter.toml").write_text('[package]\nid = "mariner.carter.test.lacks"\nname = "L"\n'
                                          'version = "1.0.0"\nkind = "layout"\n[script]\nentry = "main.py"\n')
    (tmp_path / "layout.json").write_text(json.dumps(LAYOUT))
    (tmp_path / "main.py").write_text(
        "import time, random, math\nimport json\n"
        "NAMES = " + json.dumps(names) + "\n"
        "async def run(hub):\n"
        "    on = {'time': time, 'random': random, 'math': math, 'str': ''}\n"
        "    there = [m + '.' + a for m, attrs in NAMES.items() for a in attrs if hasattr(on[m], a)]\n"
        "    await hub.push('total', len(there))\n"
        "    await hub.store.set('there', json.dumps(there))\n")

    async def go():
        async with phone.PhoneRun(str(tmp_path), store_path=str(tmp_path / "s.json")) as r:
            for _ in range(500):
                if r.of("frame"):
                    break
                await asyncio.sleep(0.01)
            return r.of("frame")
    frames = asyncio.run(go())
    assert frames and frames[-1]["frame"] == {"total": 0}, json.load(open(tmp_path / "s.json"))


def test_check_reports_them_against_the_project(tmp_path):
    from carterkit import project
    (tmp_path / "carter.toml").write_text('[package]\nid = "mariner.carter.test.lint"\nname = "L"\n'
                                          'version = "1.0.0"\nkind = "layout"\n[script]\nentry = "main.py"\n')
    (tmp_path / "layout.json").write_text(json.dumps(LAYOUT))
    (tmp_path / "main.py").write_text('async def run(hub):\n'
                                      '    @hub.on("reset")\n'
                                      '    async def r(frame):\n'
                                      '        if not await hub.confirm("Reset?"):\n'
                                      '            return\n'
                                      '        await hub.push("total", 0)\n')
    errors = [f for f in project.check(str(tmp_path)) if f["severity"] == "error"]
    assert [f["where"] for f in errors] == ["script:main.py"]
    assert errors[0]["detail"].startswith("line 4: hub.confirm returns 'confirm'")


def test_a_guarded_fallback_and_a_command_the_script_sends_itself_are_fine():
    src = ('import time\n'
           'def now_ms():\n'
           '    if hasattr(time, "ticks_ms"):\n'
           '        return time.ticks_ms()\n'
           '    return int(time.monotonic() * 1000)\n'
           'def label(s):\n'
           '    try:\n'
           '        return s.title()\n'
           '    except AttributeError:\n'
           '        return s\n'
           'async def run(hub):\n'
           '    await hub.open_sheet(children=[{"id": "x", "type": "button",\n'
           '        "action": {"payload": {"msg_type": "sheet_close"}}}])\n'
           '    @hub.on("sheet_close")\n'
           '    async def c(frame):\n'
           '        pass\n')
    assert lines(src) == []
