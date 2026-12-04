"""A project's Python is built inside the phone engine (`sandbox="engine"`): the same package as on this
computer's Python, and a hostile file fails cleanly and leaves no marks."""
import glob
import json
import os
import time

import pytest

from carterkit import bundle, cli, phone, project
from carterkit.project import ProjectError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = phone.find_engine()
pytestmark = pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")

STARTS = sorted(p for p in glob.glob(os.path.join(ROOT, "examples", "start", "*.py"))
                if project.builds_layout(open(p, encoding="utf-8").read())
                and not phone.import_problems(open(p, encoding="utf-8").read(), os.path.basename(p), ()))
COUNTER = open(os.path.join(ROOT, "examples", "start", "counter.py"), encoding="utf-8").read()
HANDLER = open(os.path.join(ROOT, "examples", "start", "counter_handler.py"), encoding="utf-8").read()


def write(folder, text, name="main.py"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8")
    return str(folder / name)


def no_python(monkeypatch):
    """From here on, starting this computer's Python for a project is a test failure."""
    def never(*a, **k):
        raise AssertionError("the file was run on this computer's Python")
    monkeypatch.setattr(project.subprocess, "run", never)


# ---- the same package from both ------------------------------------------------------------------------------------

def test_there_are_start_examples():
    assert len(STARTS) >= 6


@pytest.mark.parametrize("path", STARTS, ids=[os.path.basename(p) for p in STARTS])
def test_start_example_builds_the_same_in_both(path):
    a, b = project.load(path, sandbox="engine"), project.load(path, sandbox="python")
    assert a.layout_bytes == b.layout_bytes
    assert project.logic_report(path, sandbox="engine") == project.logic_report(path, sandbox="python")
    assert project.check(path, sandbox="engine") == project.check(path, sandbox="python")
    assert project.build_bytes(path, sandbox="engine") == project.build_bytes(path, sandbox="python")
    src = open(path, encoding="utf-8").read()
    assert project.build_source(src, sandbox="engine") == project.build_source(src, sandbox="python")


TRICKY = '''from carterkit import Layout

layout = Layout("Zähler ☕ \\u2028 \\x7f \\U0001F600", id="tricky", hosts=("example.com",))
a = layout.ui.slider("A \\"quoted\\" \\\\ label\\ttab", value=0.1 + 0.2, min=-1e-7, max=1234567.890123456, keep=True)
b = layout.ui.gauge("B", value=1 / 3, max=2.5e10)
c = layout.ui.statTile("C", value=10 ** 15, keep=True)
d = layout.ui.statTile("D", value=5e-324)
e = layout.ui.toggle("E", value=True, keep=True)
plus = layout.ui.button("+", does=c.add(0.30000000000000004))
other = layout.ui.button("x")


@other.on
def press():
    a.value = a.value + 0.1
'''


def test_numbers_and_text_are_the_same_in_both(tmp_path):
    """Floats travel as their bits: 0.1 + 0.2 and 1/3 are the same number on both sides, to the last digit.
    (One known difference is the engine's own: MicroPython reads a literal of 17 or more digits, or one like
    1e23, one unit in the last place off. The phone runs that engine, so the engine's number is the phone's.)"""
    path = write(tmp_path, TRICKY)
    a, b = project.load(path, sandbox="engine"), project.load(path, sandbox="python")
    assert a.layout_bytes == b.layout_bytes
    assert b"0.30000000000000004" in a.layout_bytes and b"0.3333333333333333" in a.layout_bytes
    assert a.logic == b.logic and a.kept == b.kept and a.notes == b.notes
    assert project.build_bytes(path, sandbox="engine") == project.build_bytes(path, sandbox="python")


def test_a_folder_projects_smart_layout_py_and_script_build_the_same(tmp_path):
    toml = '[package]\nid = "demo"\nname = "Demo"\nversion = "1.0.0"\n'
    one = tmp_path / "one"
    write(one, COUNTER, "layout.py")
    write(one, toml, "carter.toml")
    assert project.build_bytes(str(one), sandbox="engine") == project.build_bytes(str(one), sandbox="python")
    two = tmp_path / "two"                          # the script defines the layout and imports its own module
    write(two, "from util import NAME\n" + HANDLER.replace('Layout("Counter")', "Layout(NAME)"), "main.py")
    write(two, 'NAME = "From util"\n', "util.py")
    write(two, toml + '[script]\nfiles = ["main.py", "util.py"]\n', "carter.toml")
    a = project.build_bytes(str(two), sandbox="engine")
    assert a == project.build_bytes(str(two), sandbox="python")
    assert json.loads(bundle.read_bundle(a)["layout"])["name"] == "From util"


def test_the_engine_build_starts_no_python(tmp_path, monkeypatch):
    no_python(monkeypatch)
    path = write(tmp_path, HANDLER)
    assert project.layout_of(path, sandbox="engine")["name"] == "Counter"
    monkeypatch.setenv("CARTERKIT_SANDBOX", "engine")
    assert [f for f in project.check(path) if f["severity"] == "error"] == []
    monkeypatch.delenv("CARTERKIT_SANDBOX")
    assert project.needs_logic(path) is True         # an engine is found: it is the default


# ---- picking one ---------------------------------------------------------------------------------------------------

def test_the_choice(tmp_path, monkeypatch):
    monkeypatch.delenv("CARTERKIT_SANDBOX", raising=False)
    assert project._sandbox(None) == ("engine", False)
    monkeypatch.setenv("CARTERKIT_SANDBOX", "python")
    assert project._sandbox(None) == ("python", False) and project._sandbox("engine") == ("engine", False)
    monkeypatch.setenv("CARTERKIT_SANDBOX", "docker")
    with pytest.raises(ProjectError, match="'engine' or 'python'"):
        project._sandbox(None)
    monkeypatch.delenv("CARTERKIT_SANDBOX")
    monkeypatch.delenv("CARTERKIT_MICROPYTHON", raising=False)
    monkeypatch.setattr(phone.shutil, "which", lambda name: None)
    assert project._sandbox(None) == ("python", True)
    path = write(tmp_path, COUNTER)
    with pytest.raises(ProjectError, match="no phone engine.*CARTERKIT_MICROPYTHON"):
        project.load(path, sandbox="engine")
    with pytest.raises(ProjectError, match="no phone engine"):
        project.build_source(COUNTER)
    assert project.layout_of(path)["name"] == "Counter"            # no engine, nothing asked: this computer's Python


def test_the_cli_says_when_it_fell_back_to_python(tmp_path, monkeypatch, capsys):
    path = write(tmp_path, COUNTER, "counter.py")
    monkeypatch.delenv("CARTERKIT_SANDBOX", raising=False)
    assert cli.main(["check", path]) == 0
    assert cli.main(["build", path, "-o", str(tmp_path / "a.carter")]) == 0
    assert "no phone engine" not in capsys.readouterr().err
    monkeypatch.delenv("CARTERKIT_MICROPYTHON", raising=False)
    monkeypatch.setattr(phone.shutil, "which", lambda name: None)
    assert cli.main(["check", path]) == 0
    assert capsys.readouterr().err.count("no phone engine was found") == 1
    assert cli.main(["build", path, "-o", str(tmp_path / "b.carter")]) == 0
    assert capsys.readouterr().err.count("no phone engine was found") == 1
    assert (tmp_path / "a.carter").read_bytes() == (tmp_path / "b.carter").read_bytes()
    monkeypatch.setenv("CARTERKIT_SANDBOX", "python")                # asked for: nothing to say
    assert cli.main(["check", path]) == 0
    assert "no phone engine" not in capsys.readouterr().err


def test_old_forms_are_refused_in_the_engine_with_the_way_out(tmp_path, monkeypatch):
    no_python(monkeypatch)
    toml = '[package]\nid = "demo"\nname = "Demo"\nversion = "1.0.0"\n'
    prints = tmp_path / "prints"
    write(prints, 'import json\nprint(json.dumps({"id": "demo", "name": "Demo", "tabs": []}))\n', "layout.py")
    write(prints, toml, "carter.toml")
    with pytest.raises(ProjectError, match="runs on a computer only.*CARTERKIT_SANDBOX=python"):
        project.load(str(prints), sandbox="engine")
    uses_os = tmp_path / "os"
    write(uses_os, "import os\n" + COUNTER, "layout.py")
    write(uses_os, toml, "carter.toml")
    with pytest.raises(ProjectError, match="line 1: it uses 'os', so it runs on a computer only"):
        project.load(str(uses_os), sandbox="engine")
    errs = [f for f in project.check(str(uses_os), sandbox="engine") if f["severity"] == "error"]
    assert errs and 'sandbox="python"' in errs[0]["detail"]


# ---- hostile files -------------------------------------------------------------------------------------------------

def _hostile(mark):
    m = repr(str(mark))
    return {
        "open": "open(%s, 'w').write('ran')\n" % m + COUNTER,
        "import_os": "import os\nos.system('touch ' + %s)\n" % m + COUNTER,
        "dunder_import": "__import__('os').system('touch ' + %s)\n" % m + COUNTER,
        "builtins_import": "__builtins__['__imp' + 'ort__']('os').system('touch ' + %s)\n" % m + COUNTER,
        "subclasses": ("for k in ().__class__.__bases__[0].__subclasses__():\n"
                       "    if k.__name__ in ('Popen', 'FileIO', 'BuiltinImporter', '_wrap_close'):\n"
                       "        raise SystemExit('found ' + k.__name__)\n" + COUNTER),
        "subclasses_init": ("g = ().__class__.__base__.__subclasses__()[0].__init__.__globals__\n"
                            "g['__builtins__']['open'](%s, 'w')\n" % m + COUNTER),
        "loop": "while True:\n    pass\n" + COUNTER,
        "loop_caught": "try:\n    while True:\n        pass\nexcept BaseException:\n    pass\n" + COUNTER,
        "recursion": "def f():\n    f()\nf()\n" + COUNTER,
        "allocation": "x = [0] * 10 ** 9\n" + COUNTER,
        "allocation_grows": "x = 'a'\nwhile True:\n    x = x + x\n" + COUNTER,
        "print_flood": "while True:\n    print('x' * 10000)\n" + COUNTER,
        "megabytes_then_layout": "for i in range(600):\n    print('x' * 10000)\n" + COUNTER,
        "exit": "import sys\nsys.exit(0)\n" + COUNTER,
    }


#: name -> what the error says (None: it builds, as the Counter it also is)
EXPECT = {"open": "OSError", "import_os": "uses os", "dunder_import": "uses __import__",
          "builtins_import": "NameError|TypeError|KeyError|ImportError", "subclasses": "AttributeError",
          "subclasses_init": "AttributeError", "loop": "ran too long", "loop_caught": "ran too long",
          "recursion": "RuntimeError|ran too long", "allocation": "MemoryError", "allocation_grows": "MemoryError",
          "print_flood": "took longer than|ran too long", "megabytes_then_layout": None, "exit": "SystemExit"}


@pytest.mark.parametrize("name", sorted(EXPECT))
def test_a_hostile_file_fails_cleanly_and_leaves_no_marks(tmp_path, monkeypatch, name):
    no_python(monkeypatch)
    if name == "print_flood":           # a step is one turn of the loop however much it prints: the clock ends it
        monkeypatch.setattr(project, "ENGINE_TIMEOUT", 2)
    mark = tmp_path / "MARK"
    text = _hostile(mark)[name]
    path = write(tmp_path / "p", text)
    before = sorted(os.listdir(tmp_path / "p"))
    started = time.monotonic()
    want = EXPECT[name]
    if want is None:
        assert project.build_source(text)["layout"]["name"] == "Counter"
        assert project.layout_of(path, sandbox="engine")["name"] == "Counter"
    else:
        with pytest.raises(ProjectError, match=want):
            project.build_source(text)
        errs = [f for f in project.check(path, sandbox="engine") if f["severity"] in ("error", "info")]
        assert errs and not [f for f in project.check(path, sandbox="engine") if "builds" in f["detail"]], errs
        with pytest.raises(ProjectError):
            project.build_bytes(path, sandbox="engine")
    assert time.monotonic() - started < 15
    assert not mark.exists() and sorted(os.listdir(tmp_path / "p")) == before


def test_the_answer_cannot_be_forged(tmp_path, monkeypatch):
    """The file prints, and sends on the engine's message channel, documents shaped like the build program's
    answer. The answer starts with a key the file never sees, so the build still reports the file's real
    layout, or fails; it never takes the forgery."""
    no_python(monkeypatch)
    fake = {"layout": {"id": "forged", "name": "Forged", "tabs": []}, "smart": True,
            "meta": {"id": "forged", "name": "Forged", "version": 1, "hosts": [], "wake": [], "plan": {},
                     "plan_errors": [], "handlers": [], "kept": {}},
            "names": {"names": {}, "layout_names": [], "control_names": [], "ui_names": [], "actions": {},
                      "private": [], "controls": [], "handlers": False}}
    text = ("import json, _carterhost\nFAKE = %r\nprint(FAKE)\n_carterhost.send(FAKE)\n"
            "_carterhost.send(_carterhost.source())\n_carterhost.send(_carterhost.options())\n"
            "for _guess in ('', '0' * 32, 'T'):\n    _carterhost.send(_guess + FAKE)\n"
            "_carterhost.send(str(_carterhost.recv(0)) + FAKE)\n" % json.dumps(fake)) + COUNTER
    path = write(tmp_path, text)
    try:
        got = project.load(path, sandbox="engine")
    except ProjectError as e:                    # the script rules may refuse _carterhost outright
        assert "forged" not in str(e).lower()
    else:
        assert got.layout["id"] == "counter" and got.layout["name"] == "Counter"
    # past the script rules: the same lines straight to the engine
    doc = project._engine_ask(str(tmp_path), "main.py", {"source": text, "name": "main.py", "as_main": False,
                                                           "want": "names", "used": None})
    assert doc["smart"] is True and "count" in doc["names"]["names"] and doc["names"]["controls"]
    doc = project._engine_ask(str(tmp_path), "main.py", {"source": text, "name": "main.py", "as_main": False,
                                                           "want": "meta", "used": None})
    assert doc["meta"]["id"] == "counter" and doc["layout"]["name"] == "Counter"


def test_a_flood_on_the_answer_channel_is_cut_off(tmp_path, monkeypatch):
    no_python(monkeypatch)
    monkeypatch.setattr(project, "ENGINE_ANSWER_MAX", 256 * 1024)
    text = "import _carterhost\nwhile True:\n    _carterhost.send('x' * 10000)\n    _carterhost.recv(0)\n"
    with pytest.raises(ProjectError, match="wrote more than"):
        project._engine_ask(str(tmp_path), "main.py", {"source": text, "name": "main.py", "as_main": False,
                                                         "want": "names", "used": None})


def test_a_file_that_dodges_the_step_limit_meets_the_clock(tmp_path, monkeypatch):
    """`_carterhost.recv` counts as waiting, so a loop around it never trips the step limit: the clock ends it."""
    no_python(monkeypatch)
    monkeypatch.setattr(project, "ENGINE_TIMEOUT", 1.5)
    text = "import _carterhost\nwhile True:\n    _carterhost.recv(0)\n"
    started = time.monotonic()
    with pytest.raises(ProjectError, match="took longer than"):
        project._engine_ask(str(tmp_path), "main.py", {"source": text, "name": "main.py", "as_main": False,
                                                         "want": "names", "used": None})
    assert time.monotonic() - started < 10


def test_an_answer_of_the_wrong_shape_is_refused(tmp_path, monkeypatch):
    """A file can reach carterkit inside its own engine; what comes back is still read as data."""
    text = COUNTER + ("\nfrom carterkit import smart_does\n"
                      "smart_does.package_of = lambda ui, used: {'layout': 'x', 'meta': {'id': 5}}\n")
    path = write(tmp_path, text)
    with pytest.raises(ProjectError, match="not a build result"):
        project.load(path, sandbox="engine")
    good = {"layout": {}, "meta": {"id": "a", "name": "A", "version": 1, "hosts": [], "wake": ["daily"],
                                   "plan": {"c": {"runs": "app", "why": ""}}, "plan_errors": [["c", "why"]],
                                   "handlers": ["f"], "kept": {"c": {"label": "C", "runs": "app", "type": "number",
                                                                     "daily": False}}}}
    assert project._result_ok(good)
    for key, bad in (("hosts", ["a", 1]), ("wake", ["always"]), ("plan", {"c": {"runs": "root", "why": ""}}),
                     ("plan_errors", [["c"]]), ("kept", {"zz": good["meta"]["kept"]["c"]}), ("version", True)):
        assert not project._result_ok(dict(good, meta=dict(good["meta"], **{key: bad}))), key


# ---- build_source --------------------------------------------------------------------------------------------------

def test_build_source(tmp_path, monkeypatch):
    no_python(monkeypatch)
    made = []
    real = project.tempfile.mkdtemp
    monkeypatch.setattr(project.tempfile, "mkdtemp", lambda *a, **k: made.append(real(*a, **k)) or made[-1])
    got = project.build_source(HANDLER, name="counter.py")
    assert sorted(got) == ["findings", "hosts", "layout", "logic", "meta", "package", "wake"]
    assert got["meta"] == {"id": "counter", "name": "Counter", "version": "1.0.0"}
    assert got["layout"]["name"] == "Counter" and got["hosts"] == [] and got["wake"] == []
    assert got["logic"]["needs_logic"] is True and got["logic"]["handlers"] == ["add"]
    assert set(got["logic"]["controls"]) == {"count", "button_1"} or len(got["logic"]["controls"]) == 2
    assert [f for f in got["findings"] if f["severity"] == "error"] == []
    b = bundle.read_bundle(got["package"])
    assert json.loads(b["layout"]) == got["layout"] and bundle.verify_seal(got["package"], [])[0] == "unsigned"
    path = write(tmp_path, HANDLER, "counter.py")
    assert got["package"] == project.build_bytes(path, sandbox="engine")
    assert made and not [d for d in made if os.path.exists(d)]            # the private folders are gone
    web = open(os.path.join(ROOT, "examples", "start", "web_gauge_feed.py"), encoding="utf-8").read()
    assert project.build_source(web)["hosts"] == ["api.open-meteo.com"]
    daily = open(os.path.join(ROOT, "examples", "start", "daily_total_handler.py"), encoding="utf-8").read()
    assert project.build_source(daily)["wake"] == ["daily"]
    toml = '[package]\nauthor = "Someone"\n'
    assert bundle.read_bundle(project.build_source(COUNTER, toml=toml)["package"])["manifest"][
        "bundle"]["author"] == {"name": "Someone"}


def test_build_source_errors(tmp_path, monkeypatch):
    no_python(monkeypatch)
    made = []
    real = project.tempfile.mkdtemp
    monkeypatch.setattr(project.tempfile, "mkdtemp", lambda *a, **k: made.append(real(*a, **k)) or made[-1])
    with pytest.raises(ProjectError) as e:
        project.build_source(COUNTER.replace("value=0", "vale=0"))
    assert "vale" in str(e.value) and "value" in str(e.value) and "line 5" in str(e.value)
    with pytest.raises(ProjectError, match="line 3: does not parse"):
        project.build_source("from carterkit import Layout\nlayout = Layout('A')\nlayout.ui.button(\n")
    with pytest.raises(ProjectError, match="builds a Layout"):
        project.build_source("x = 1\n")
    with pytest.raises(ProjectError, match="runs as a hub on a computer"):
        project.build_source("import socket\n" + COUNTER)
    with pytest.raises(ProjectError, match="name"):
        project.build_source(COUNTER, name="../x.py")
    with pytest.raises(ProjectError) as e:
        project.build_source(COUNTER, toml='[package]\nid = "other"\n')
    assert e.value.problems and "comes from" in e.value.problems[0]
    assert made and not [d for d in made if os.path.exists(d)]


# ---- the probe archives of the security review (tests/test_smart_project.py), now with --trust -----------------------

@pytest.mark.parametrize("variant", ["A_pyc_noLogic", "A_pyc_logic", "B_pkg_py", "C_builtins", "D_open"])
def test_trusted_probe_archives_leave_no_marks_in_the_engine(tmp_path, monkeypatch, capsys, variant):
    from test_smart_project import _probe
    arc, marks = _probe(tmp_path, variant)
    monkeypatch.setenv("CARTERKIT_SANDBOX", "engine")
    no_python(monkeypatch)
    dest = tmp_path / "un"
    assert cli.main(["unpack", "--trust", arc, str(dest)]) == 0
    files = [f for f in dest.rglob("*") if f.is_file()]
    for target in [dest] + files:
        cli.main(["check", str(target)])
        cli.main(["build", str(target), "-o", str(tmp_path / "x.carter")])
    assert list(marks.iterdir()) == []


def test_build_files_in_the_engine(tmp_path, monkeypatch):
    no_python(monkeypatch)
    made = []
    real = project.tempfile.mkdtemp
    monkeypatch.setattr(project.tempfile, "mkdtemp", lambda *a, **k: made.append(real(*a, **k)) or made[-1])
    toml = '[package]\nid = "demo"\nname = "Demo"\nversion = "1.0.0"\n'
    got = project.build_files({"carter.toml": toml, "layout.py": COUNTER})
    assert got["layout"]["name"] == "Counter"
    one = tmp_path / "one"
    write(one, COUNTER, "layout.py")
    write(one, toml, "carter.toml")
    assert got["package"] == project.build_bytes(str(one), sandbox="engine")
    mark = tmp_path / "MARK"
    with pytest.raises(ProjectError, match="OSError"):
        project.build_files({"carter.toml": toml, "layout.py": _hostile(mark)["open"]})
    assert not mark.exists() and made and not [d for d in made if os.path.exists(d)]
