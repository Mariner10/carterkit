import json
import os
import zipfile

import carterkit
from carterkit import cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_project_roundtrip(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["new", "demo", "--project"]) == 0
    assert "created demo/" in capsys.readouterr().out
    layout = json.load(open("demo/layout.json"))
    assert not [p for p in carterkit.validate_layout(layout) if "error" in str(p).lower()]
    monkeypatch.chdir("demo")
    assert cli.main(["check"]) == 0
    assert "ok:" in capsys.readouterr().out
    assert cli.main(["build"]) == 0
    built = "dist/local.demo-0.1.0.carter"
    assert os.path.isfile(built)
    assert cli.main(["inspect", built]) == 0
    assert "integrity: ok" in capsys.readouterr().out
    monkeypatch.chdir(tmp_path)
    assert cli.main(["unpack", "demo/" + built, "again"]) == 0
    assert cli.main(["build", "again", "-o", "again.carter"]) == 0
    assert open("again.carter", "rb").read() == open("demo/" + built, "rb").read()


def test_build_example_and_inspect_json(tmp_path, capsys):
    out = str(tmp_path / "w.carter")
    assert cli.main(["build", os.path.join(ROOT, "examples", "projects", "weather-desk"), "-o", out]) == 0
    capsys.readouterr()
    assert cli.main(["inspect", out, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["id"]


def test_inspect_tampered(tmp_path, capsys):
    out = str(tmp_path / "w.carter")
    cli.main(["new", str(tmp_path / "p"), "--project"])
    assert cli.main(["build", str(tmp_path / "p"), "-o", out]) == 0
    data = bytearray(open(out, "rb").read())
    with zipfile.ZipFile(out) as z:
        info = z.getinfo("layout.json")
    pos = info.header_offset + 30 + len(info.filename) + 20
    data[pos] ^= 0xFF
    open(out, "wb").write(bytes(data))
    capsys.readouterr()
    assert cli.main(["inspect", out]) == 1
    assert "carterkit inspect:" in capsys.readouterr().err


def test_check_no_toml(tmp_path, capsys):
    assert cli.main(["check", str(tmp_path)]) == 2


def test_check_error_finding(tmp_path, capsys):
    cli.main(["new", str(tmp_path / "p"), "--project"])
    toml = tmp_path / "p" / "carter.toml"
    toml.write_text(toml.read_text() + '\n[connections.a]\nkeys = ["missing"]\n')
    capsys.readouterr()
    assert cli.main(["check", str(tmp_path / "p")]) == 1
    assert "error(s)" in capsys.readouterr().out


def test_new_flags_and_refusal(tmp_path, capsys):
    assert cli.main(["new", str(tmp_path / "x"), "--project", "--template", "progress"]) == 2
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "f").write_text("x")
    assert cli.main(["new", str(tmp_path / "full"), "--project"]) == 1


def test_unpack_reports_skipped_sections(tmp_path, capsys):
    from carterkit import bundle
    arc = tmp_path / "s.carter"
    arc.write_bytes(bundle.write_bundle(b'{"id":"x","name":"X"}', bundle={"id": "a.b", "title": "T", "version": "1"},
                                        extra={"project": {"format": 1, "kind": "layout"}},
                                        sections={"mystery": {"version": 1, "entries": {"mystery/a": b"x"}}}))
    assert cli.main(["unpack", str(arc), str(tmp_path / "o")]) == 0
    assert "skipped section mystery/ (carterkit does not build it)" in capsys.readouterr().out
    assert not os.path.exists(tmp_path / "o" / "mystery")


def test_inspect_and_unpack_hostile_manifest_exit_1(tmp_path, capsys):
    from carterkit import bundle
    good = bundle.write_bundle(b'{"id":"x","name":"X"}', bundle={"id": "a.b", "title": "T"},
                               extra={"project": {"format": 1, "kind": "layout"}})
    entries, _ = bundle.read_zip(good)
    by = dict(entries)
    m = json.loads(by["carter.json"])
    m["project"]["script"] = "x"
    m["bundle"]["author"] = "nope"
    by["carter.json"] = json.dumps(m).encode()
    bad = tmp_path / "bad.carter"
    bad.write_bytes(bundle.write_zip([(k, by[k]) for k, _ in entries]))
    assert cli.main(["inspect", str(bad)]) == 1
    assert cli.main(["unpack", str(bad), str(tmp_path / "o")]) == 1
    assert "Traceback" not in capsys.readouterr().err
