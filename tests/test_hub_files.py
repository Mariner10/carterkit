"""hub.files: a script reads the data files its package ships ([script] files)."""
import asyncio
import json

import pytest

from carterkit.layout import Layout
from carterkit import HubError, bundle, phone, project
from carterkit.script import LinkHub, RecordingLink

TOML = ('[package]\nid = "net.example.cities"\nname = "Cities"\nversion = "1.0.0"\n'
        '[script]\nfiles = ["tables/*.json", "words.txt"]\n')
SCRIPT = '''
from carterkit.layout import Layout

with Layout("Cities", id="cities", cols=2, rows=2) as ui:
    out = ui.label("out", text="-", listen="out")

async def run(hub):
    cities = await hub.files.json("tables/cities.json")
    words = (await hub.files.text("words.txt")).split()
    try:
        await hub.files.text("carter.toml")
        other = "read it"
    except Exception as e:
        other = str(e)
    await out.push({"capital": cities["nl"], "words": len(words), "files": await hub.files.list(), "other": other})
'''


def run(coro):
    return asyncio.run(coro)


def folder(tmp_path, **extra):
    root = tmp_path / "proj"
    (root / "tables").mkdir(parents=True)
    (root / "carter.toml").write_text(TOML)
    (root / "main.py").write_text(SCRIPT)
    (root / "tables" / "cities.json").write_text(json.dumps({"nl": "Amsterdam"}))
    (root / "words.txt").write_text("een twee drie")
    (root / "notes.md").write_text("not listed, so not shipped")
    for rel, blob in extra.items():
        (root / rel).write_bytes(blob)
    return str(root)


def test_on_a_computer_with_a_stand_in():
    async def go():
        with Layout("T", id="t", cols=1, rows=1) as ui:
            ui.label("n", listen="n")
        link = RecordingLink()
        link.files = {"a.json": '{"x": 1}', "bad.json": "{"}
        hub = LinkHub(ui, link)
        assert await hub.files.list() == ["a.json", "bad.json"]
        assert await hub.files.json("a.json") == {"x": 1}
        await hub.files.text("a.json")
        assert len([m for m in link.of("call") if m["op"] == "file.read"]) == 1     # read once
        with pytest.raises(HubError, match="no file 'b.json'"):
            await hub.files.text("b.json")
        with pytest.raises(HubError, match="not JSON"):
            await hub.files.json("bad.json")
    run(go())


def test_the_package_carries_them_and_the_engine_reads_them(tmp_path):
    root = folder(tmp_path)
    assert sorted(project.script_data(root)) == ["tables/cities.json", "words.txt"]
    entries, _ = bundle.read_zip(project.build_bytes(root))
    names = [name for name, _ in entries]
    assert "script/tables/cities.json" in names and "script/words.txt" in names
    assert not any("notes.md" in n or "carter.toml" in n for n in names)
    if not phone.find_engine():
        pytest.skip("no MicroPython engine (CARTERKIT_MICROPYTHON)")

    async def go():
        async with phone.PhoneRun(root, store_path=str(tmp_path / "s.json")) as r:
            for _ in range(200):
                if r.frames():
                    break
                await asyncio.sleep(0.02)
            assert not r.errors, r.errors
            return r.frames()[-1]["out"]
    out = run(go())
    assert out["capital"] == "Amsterdam" and out["words"] == 3 and out["files"] == ["tables/cities.json", "words.txt"]
    assert "no file 'carter.toml' in the package" in out["other"]      # only what was listed


def test_check_refuses_files_a_script_could_not_read(tmp_path):
    root = folder(tmp_path, **{"tables/big.json": b"[" + b"1," * 140000 + b"1]", "tables/pic.json": b"\xff\xfe\x00"})
    found = {f["where"]: f["detail"] for f in project.check(root) if f["severity"] == "error"}
    assert "256 KB" in found["tables/big.json"] and "must be text" in found["tables/pic.json"]
