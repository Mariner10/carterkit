import os
"""Tests for `carterkit new`."""
import json
import py_compile

import pytest

from carterkit import cli, scaffold


def test_new_creates_project(tmp_path, capsys):
    d = tmp_path / "demo"
    assert cli.main(["new", "--folder", str(d)]) == 0
    hello = (d / "hello.py").read_text()
    assert "secrets" in hello and "Scan the QR" in hello and "asyncio.sleep(2)" in hello
    py_compile.compile(str(d / "hello.py"), doraise=True)
    assert (d / "secrets" / ".gitignore").read_text().splitlines() == ["*", "!.gitignore"]
    s = json.loads((d / ".vscode" / "settings.json").read_text())
    assert s["python.analysis.typeCheckingMode"] == "basic"
    assert len((d / "README.md").read_text().strip().splitlines()) <= 14
    assert "carterkit run ." in capsys.readouterr().out


def test_the_starter_is_a_project_that_checks_and_builds(tmp_path, capsys):
    """One folder shape: what `new` writes is also what `check` and `build` take."""
    d = tmp_path / "demo"
    assert cli.main(["new", "--folder", str(d)]) == 0
    assert cli.main(["check", str(d)]) == 0
    assert cli.main(["build", str(d)]) == 0
    built = list((d / "dist").glob("*.carter"))
    assert [b.name for b in built] == ["local.demo-0.1.0.carter"]
    import zipfile
    names = zipfile.ZipFile(built[0]).namelist()
    assert not [n for n in names if "secrets" in n or ".vscode" in n], names


def test_run_serves_a_project_folder_to_a_phone(tmp_path):
    """`carterkit run DIR` (no --phone) takes the project's script and its layout."""
    from carterkit.livefile import LiveFile
    d = tmp_path / "demo"
    scaffold.scaffold(str(d))
    ui, hub, run = LiveFile(str(d)).load()
    assert ui.layout["name"] == "demo" and callable(run) and hub is None
    import shutil
    p = tmp_path / "proj"
    shutil.copytree(os.path.join(os.path.dirname(os.path.dirname(__file__)), "examples", "projects",
                                 "weather-desk"), p)
    live = LiveFile(str(p))
    ui, hub, run = live.load()
    assert live.name == "main.py" and callable(run)
    assert ui._source_path == str(p / "layout.json")          # watched for saves


def test_run_flags_for_the_engine_need_phone(tmp_path, capsys):
    d = tmp_path / "demo"
    scaffold.scaffold(str(d))
    assert cli.main(["run", str(d), "--use", "reset"]) == 2
    assert "--use goes with --phone" in capsys.readouterr().err
    assert cli.main(["run", str(tmp_path / "nope")]) == 2


def test_short_help_names_every_command(capsys):
    """The grouped help is hand-written; this keeps it complete."""
    sub = next(a for a in cli.build_parser()._actions if getattr(a, "choices", None))
    commands = set(sub.choices)
    assert commands == set(cli.SHORT_HELP_COMMANDS)
    for name in commands:
        assert name in cli.SHORT_HELP, name
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert out == cli.SHORT_HELP and len(out.splitlines()) <= 24
    assert cli.main(["help", "all"]) == 0
    assert "positional arguments" in capsys.readouterr().out


def test_new_accepts_empty_dir(tmp_path):
    d = tmp_path / "x"
    d.mkdir()
    scaffold.scaffold(str(d))
    assert (d / "hello.py").exists()


def test_new_refuses_non_empty(tmp_path, capsys):
    d = tmp_path / "x"
    d.mkdir()
    (d / "keep.txt").write_text("hi")
    assert cli.main(["new", "--folder", str(d)]) == 1
    assert not (d / "hello.py").exists()
    assert "not empty" in capsys.readouterr().err
    with pytest.raises(FileExistsError):
        scaffold.scaffold(str(d))


def test_hello_without_credential_prints_the_qr_and_waits(tmp_path):
    import subprocess, sys
    d = tmp_path / "demo"
    scaffold.scaffold(str(d))
    import os
    env = {"PYTHONPATH": os.getcwd(), "PATH": "", "CARTERKIT_HOST": "127.0.0.1",
           "CARTERKIT_PAIR_TIMEOUT": "1", "CARTERKIT_PORT": str(_free_port())}
    r = subprocess.run([sys.executable, str(d / "hello.py")], capture_output=True, text=True,
                       env=env, cwd=str(d), timeout=60)
    assert (d / ".carterkit" / "session.json").is_file()     # the pairing lives in the project
    assert ".carterkit/" in (d / ".gitignore").read_text()
    assert "Scan this with the CAR-TER app" in r.stdout
    assert "Hubs -> Add Hub" not in r.stdout
    assert "No phone joined" in r.stdout and r.returncode == 1


# ─── starter kits (carterkit new --template) ────────────────────────────────

KIT_NAMES = list(scaffold.KITS)


def test_list_names_every_kit(capsys):
    assert cli.main(["new", "--list"]) == 0
    out = capsys.readouterr().out
    assert len(KIT_NAMES) >= 6
    for name in KIT_NAMES:
        assert name in out


def test_every_kit_is_packaged():
    from importlib.resources import files
    root = files("carterkit") / "scaffold_templates" / "kits"
    assert sorted(p.name for p in root.iterdir() if p.is_dir()) == sorted(KIT_NAMES)


@pytest.mark.parametrize("kit", KIT_NAMES)
def test_template_writes_the_kit(tmp_path, capsys, kit):
    d = tmp_path / "my-kit"
    assert cli.main(["new", str(d), "--template", kit]) == 0
    assert "carterkit run hub.py" in capsys.readouterr().out
    for f in ("layout.json", "hub.py", "README.md", ".gitignore", ".vscode/settings.json",
              "secrets/.gitignore"):
        assert (d / f).is_file(), f
    assert not (d / "hello.py").exists()
    text = "".join((d / f).read_text() for f in ("layout.json", "hub.py", "README.md"))
    assert "__NAME__" not in text and "__ID__" not in text
    assert json.loads((d / "layout.json").read_text())["id"] == "my-kit"
    readme = (d / "README.md").read_text()
    assert readme.startswith("# my-kit") and "python hub.py" in readme and "Change first" in readme
    py_compile.compile(str(d / "hub.py"), doraise=True)


@pytest.mark.parametrize("kit", KIT_NAMES)
def test_kit_layout_validates_clean(tmp_path, capsys, kit):
    d = tmp_path / "k"
    scaffold.scaffold(str(d), template=kit)
    assert cli.main(["check", str(d / "layout.json")]) == 0
    assert "No issues found" in capsys.readouterr().out


def test_unknown_template_refused(tmp_path, capsys):
    d = tmp_path / "x"
    assert cli.main(["new", str(d), "--template", "nope"]) == 1
    assert "no starter kit 'nope'" in capsys.readouterr().err and not d.exists()
    with pytest.raises(ValueError):
        scaffold.scaffold(str(d), template="nope")


def test_new_without_name_or_list_is_usage_error(capsys):
    assert cli.main(["new"]) == 2
    assert "--list" in capsys.readouterr().err


def _free_port() -> int:
    """A port nothing listens on: another test run on this machine may hold the usual 8765."""
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
