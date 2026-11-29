"""The generated runtime table (smart_kinds.py) and editor stubs (smart_ui.pyi)."""
import ast
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import carterkit
from carterkit import catalog, controldocs_dir
from carterkit.smart_kinds import KINDS

ROOT = Path(__file__).resolve().parent.parent
STUB = ROOT / "carterkit" / "smart_ui.pyi"
GEN = ROOT / "scripts" / "gen-smart.py"
CAT = sys.modules["carterkit.controls"]._catalog()


def _ui_methods():
    tree = ast.parse(STUB.read_text())
    ui = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "UI")
    return [n for n in ui.body if isinstance(n, ast.FunctionDef)]


def test_kinds_cover_every_placeable_control():
    assert set(KINDS) == set(CAT)


def test_kinds_values():
    assert KINDS["statTile"]["span"] == (3, 2)
    assert KINDS["toggle"]["span"] == (2, 1)
    assert KINDS["slider"]["emits"] == {"field": "action", "type": "number", "what": "value"}
    assert KINDS["chart"]["emits"]["field"] == "chartConfig.datumAction"
    assert KINDS["statTile"]["emits"] is None
    assert KINDS["list"]["needs_seed"] is True
    assert KINDS["gauge"]["needs_seed"] is False


def test_stub_has_every_type_and_no_blank_param():
    methods = {m.name: m for m in _ui_methods() if m.name != "group"}
    assert set(methods) == set(KINDS)
    for name, m in methods.items():
        doc = ast.get_docstring(m)
        assert doc, f"{name}: no docstring"
        assert "Args:" in doc, f"{name}: no Args section"
        args = doc.split("Args:", 1)[1]
        a = m.args
        params = [p.arg for p in a.args + a.kwonlyargs if p.arg != "self"]
        for p in params:
            assert re.search(rf"^\s+{re.escape(p)}:[ \t]*\S", args, re.M), f"{name}.{p}: blank hover"


def test_group_is_documented():
    group = next(m for m in _ui_methods() if m.name == "group")
    doc = ast.get_docstring(group) or ""
    for p in [p.arg for p in group.args.args + group.args.kwonlyargs if p.arg != "self"]:
        assert re.search(rf"^\s+{re.escape(p)}:[ \t]*\S", doc, re.M), f"group.{p}"


def test_stub_enums_are_literals():
    docs = {d["type"]: d for d in catalog.parse_all(controldocs_dir()).values()}
    kind, field = "gauge", None
    for t in ["gauge"] + sorted(CAT):
        field = next((f for f in docs[t]["fields"]
                      if f.get("type") == "enum" and f.get("values")
                      and f["name"] not in ("type", "id")), None)
        if field:
            kind = t
            break
    assert field, "no placeable type has an enum field"
    m = next(m for m in _ui_methods() if m.name == kind)
    arg = next(p for p in m.args.kwonlyargs if p.arg == field["name"])
    ann = ast.unparse(arg.annotation)
    want = ", ".join(repr(v) for v in field["values"])
    assert ann == f"Literal[{want}] | None", ann


def test_stub_is_fresh():
    r = subprocess.run([sys.executable, str(GEN), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


GOOD = '''
from carterkit.smart_ui import UI

def f(ui: UI) -> None:
    ui.statTile("Glasses", value=0)
    ui.gauge("Level", value=3.5, keep=True)
    with ui.group("Lights") as g:
        g.ui.toggle("Lamp")
'''
BAD_KW = '''
from carterkit.smart_ui import UI

def f(ui: UI) -> None:
    ui.statTile("Glasses", colour="red")
'''
BAD_ENUM = '''
from carterkit.smart_ui import UI

def f(ui: UI) -> None:
    ui.gauge("x", gaugeStyle="nonsense")
'''


def _pyright(tmp_path, src):
    exe = shutil.which("pyright") or str(Path(sys.executable).parent / "pyright")
    if not Path(exe).exists():
        pytest.skip("pyright is not installed")
    (tmp_path / "pyrightconfig.json").write_text(json.dumps(
        {"extraPaths": [str(ROOT)], "reportMissingModuleSource": "none", "pythonVersion": "3.10"}))
    f = tmp_path / "sample.py"
    f.write_text(src)
    r = subprocess.run([exe, "--outputjson", str(f)], cwd=tmp_path, capture_output=True, text=True)
    return json.loads(r.stdout)["summary"]["errorCount"], r.stdout


def test_pyright_accepts_good_and_flags_bad(tmp_path):
    assert _pyright(tmp_path, GOOD)[0] == 0, _pyright(tmp_path, GOOD)[1]
    assert _pyright(tmp_path, BAD_KW)[0] >= 1
    assert _pyright(tmp_path, BAD_ENUM)[0] >= 1


def test_group_keywords():
    group = next(m for m in _ui_methods() if m.name == "group")
    names = {p.arg for p in group.args.args + group.args.kwonlyargs}
    assert {"columns", "rows", "cols"} <= names and "width" not in names
