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


def test_kinds_say_what_they_show():
    assert KINDS["slider"]["says"] == "a number to move the handle to"
    assert KINDS["statTile"]["numbers"] is True and KINDS["chart"]["numbers"] is False
    for t, k in KINDS.items():
        assert bool(k["says"]) == bool(k["receives"]), t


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
    b = ui.button("+1")

    @b.on
    def plain() -> None: ...

    @b.on(together=True)
    def both() -> None: ...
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


def test_pyright_accepts_good_and_flags_bad(tmp_path):
    exe = shutil.which("pyright") or str(Path(sys.executable).parent / "pyright")
    if not Path(exe).exists():
        pytest.skip("pyright is not installed")
    (tmp_path / "pyrightconfig.json").write_text(json.dumps(
        {"extraPaths": [str(ROOT)], "reportMissingModuleSource": "none", "pythonVersion": "3.10"}))
    for name, src in (("good", GOOD), ("bad_kw", BAD_KW), ("bad_enum", BAD_ENUM)):
        (tmp_path / f"{name}.py").write_text(src)
    r = subprocess.run([exe, "--outputjson", "good.py", "bad_kw.py", "bad_enum.py"],
                       cwd=tmp_path, capture_output=True, text=True)
    errs: dict[str, int] = {}
    for d in json.loads(r.stdout)["generalDiagnostics"]:
        if d["severity"] == "error":
            n = Path(d["file"]).stem
            errs[n] = errs.get(n, 0) + 1
    assert errs.get("good", 0) == 0, r.stdout
    assert errs.get("bad_kw", 0) >= 1
    assert errs.get("bad_enum", 0) >= 1


def _all_docstrings():
    tree = ast.parse(STUB.read_text())
    for n in ast.walk(tree):
        if isinstance(n, (ast.ClassDef, ast.FunctionDef)):
            yield n.name, ast.get_docstring(n) or ""
    # attribute docstrings: a bare string after an annotated assignment
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
        for a, b in zip(cls.body, cls.body[1:]):
            if isinstance(a, ast.AnnAssign) and isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant):
                yield f"{cls.name}.{a.target.id}", b.value.value


def test_hover_text_has_no_placeholders():
    see = re.compile(r"\bsee [A-Za-z]+ section|\(see [^)]*\)|\bSee [A-Z]\w*\.?\s*$", re.M)
    for name, doc in _all_docstrings():
        assert not re.search(r"\[\[[A-Za-z][^\]]*\]\]", doc), name   # a wiki link, not a nested list
        assert "\\u" not in doc and "\\\\" not in doc, name
        assert "grouped config object" not in doc, name
        assert not see.search(doc), (name, see.search(doc).group(0))
    for m in _ui_methods():
        doc = ast.get_docstring(m) or ""
        for line in doc.split("Args:", 1)[-1].splitlines():
            mm = re.match(r"\s+(\w+):\s*(.*)$", line)
            if mm:
                assert mm.group(2).strip().rstrip(".") != mm.group(1), (m.name, line)
        if m.name != "group" and "label" not in {p.arg for p in m.args.args}:
            assert "made from the label" not in doc, m.name


def test_handles_have_on_only_when_the_control_emits():
    tree = ast.parse(STUB.read_text())
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
        t = cls.name[0].lower() + cls.name[1:]
        if t not in KINDS:
            continue
        has_on = any(isinstance(n, ast.FunctionDef) and n.name == "on" for n in cls.body)
        assert has_on == (KINDS[t]["emits"] is not None), cls.name
    button = next(c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "Button")
    ons = [n for n in button.body if isinstance(n, ast.FunctionDef) and n.name == "on"]
    assert len(ons) == 2
    on, tog = ons
    assert ast.unparse(on.args.args[1].annotation) == "Callable[[], Any]"
    assert "takes no arguments" in ast.get_docstring(on)
    assert [a.arg for a in tog.args.kwonlyargs] == ["together"]
    assert "at the same time as others" in ast.get_docstring(tog)
    assert "cannot lose an update" in ast.get_docstring(tog)


def test_grouped_settings_are_flat_keywords_with_a_fold_map():
    docs = {d["type"]: d for d in catalog.parse_all(controldocs_dir()).values()}
    for m in _ui_methods():
        if m.name == "group":
            continue
        top = [p.arg for p in m.args.kwonlyargs]
        assert len(top) == len(set(top)), (m.name, "repeated keyword")
        fold = KINDS[m.name]["fold"]
        assert all("." not in parent for parent in fold.values()), m.name
        assert set(fold) <= set(top), m.name
        for f in docs[m.name]["fields"]:
            if f.get("group") and "." in f["group"]:
                assert f["name"] not in fold, (m.name, f["name"])
    chart = next(m for m in _ui_methods() if m.name == "chart")
    top = {p.arg for p in chart.args.kwonlyargs}
    assert "showLegend" in top and "chartConfig" in top
    assert not ({"values", "points", "sizes", "totals", "color", "name"} & top)
    assert KINDS["chart"]["fold"]["showLegend"] == "chartConfig"


def test_group_stub_keywords():
    group = next(m for m in _ui_methods() if m.name == "group")
    names = [p.arg for p in group.args.args + group.args.kwonlyargs]
    assert {"columns", "rows", "cols"} <= set(names) and "width" not in names


def test_every_seed_type_has_a_sample():
    for t, k in KINDS.items():
        if k["needs_seed"]:
            assert k["sample"] is not None, t


# ---- M1: does= hover per control, real action and source types ---------------------------------
def _method_doc(stub, name):
    i = stub.index("    def %s(\n" % name)
    return stub[i:stub.index('        """\n        ...', i)]


def test_does_hover_says_where_it_runs_per_control():
    from carterkit.smart_kinds import KINDS
    stub = STUB.read_text()
    for name, k in KINDS.items():
        if not k["emits"]:
            continue
        doc = " ".join(_method_doc(stub, name).split())
        if k["emits"]["what"] == "press":
            assert "The app runs it by itself when every control it touches has keep=True" in doc, name
            assert "runs as layout logic in this version" not in doc, name
        else:
            assert "runs as layout logic in this version" in doc, name
            assert "The app runs it by itself" not in doc, name


def test_does_and_source_have_real_types():
    from carterkit.smart_kinds import KINDS
    stub = STUB.read_text()
    assert "from .smart_does import Action, Add, History, SetTo, Sub, Toggle, View, WebSource" in stub
    assert ": Any = None" not in "".join(l for l in stub.splitlines(True) if "does:" in l or "source:" in l)
    for name, k in KINDS.items():
        sig = _method_doc(stub, name)
        assert ("does: Action | Sequence[Action] | None = None" in sig) == bool(k["emits"]), name
        assert ("source: WebSource | View | History | None = None" in sig) == bool(k["receives"]), name
    for builder, ret in (("add", "Add"), ("sub", "Sub"), ("set", "SetTo"), ("toggle", "Toggle")):
        assert re.search(r"def %s\(self[^)]*\) -> %s:" % (builder, ret), stub), builder
    from carterkit import smart, smart_ui
    assert smart.Layout.web.__annotations__["return"] == "smart_does.WebSource"
    for builder, ret in (("add", "Add"), ("sub", "Sub"), ("set", "SetTo"), ("toggle", "Toggle")):
        assert getattr(smart_ui.Control, builder).__annotations__["return"] == "smart_does." + ret


DOES_GOOD = '''
from carterkit import Layout

layout = Layout("T")
c = layout.ui.statTile("C", value=0, keep=True)
lamp = layout.ui.toggle("Lamp", value=False, keep=True)
acts = [c.add(1), lamp.toggle()]
layout.ui.button("+1", does=c.add(1))
layout.ui.button("Both", does=acts)
layout.ui.button("Zero", does=(c.set(0), c.sub(2)))
layout.ui.gauge("G", value=0, source=layout.web("https://api.example.com/t", path="a"))
'''
DOES_BAD = '''
from carterkit import Layout

layout = Layout("T")
layout.ui.button("+1", does=3)
'''
SOURCE_BAD = '''
from carterkit import Layout

layout = Layout("T")
layout.ui.gauge("G", value=0, source="https://api.example.com/t")
'''


def test_pyright_checks_does_and_source(tmp_path):
    exe = shutil.which("pyright") or str(Path(sys.executable).parent / "pyright")
    if not Path(exe).exists():
        pytest.skip("pyright is not installed")
    (tmp_path / "pyrightconfig.json").write_text(json.dumps(
        {"extraPaths": [str(ROOT)], "reportMissingModuleSource": "none", "pythonVersion": "3.10"}))
    for name, src in (("good", DOES_GOOD), ("bad_does", DOES_BAD), ("bad_source", SOURCE_BAD)):
        (tmp_path / f"{name}.py").write_text(src)
    r = subprocess.run([exe, "--outputjson", "good.py", "bad_does.py", "bad_source.py"],
                       cwd=tmp_path, capture_output=True, text=True)
    errs: dict[str, int] = {}
    for d in json.loads(r.stdout)["generalDiagnostics"]:
        if d["severity"] == "error":
            n = Path(d["file"]).stem
            errs[n] = errs.get(n, 0) + 1
    assert errs.get("good", 0) == 0, r.stdout
    assert errs.get("bad_does", 0) >= 1, r.stdout
    assert errs.get("bad_source", 0) >= 1, r.stdout
