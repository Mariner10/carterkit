import json
import os
import zipfile

import pytest

import carterkit
from carterkit import cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_project_roundtrip(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["new", "--folder", "demo"]) == 0
    assert "created demo/" in capsys.readouterr().out
    monkeypatch.chdir("demo")
    assert cli.main(["check"]) == 0
    assert "ok:" in capsys.readouterr().out
    assert cli.main(["build"]) == 0
    built = "dist/local.demo-0.1.0.carter"
    assert os.path.isfile(built)
    assert cli.main(["inspect", built]) == 0
    assert "integrity: ok" in capsys.readouterr().out
    monkeypatch.chdir(tmp_path)
    assert cli.main(["unpack", "--trust", "demo/" + built, "again"]) == 0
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
    cli.main(["new", "--folder", str(tmp_path / "p")])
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
    cli.main(["new", "--folder", str(tmp_path / "p")])
    toml = tmp_path / "p" / "carter.toml"
    toml.write_text(toml.read_text() + '\n[connections.a]\nkeys = ["missing"]\n')
    capsys.readouterr()
    assert cli.main(["check", str(tmp_path / "p")]) == 1
    assert "error(s)" in capsys.readouterr().out


def test_new_flags_and_refusal(tmp_path, capsys):
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "f").write_text("x")
    assert cli.main(["new", "--folder", str(tmp_path / "full")]) == 1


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


def test_inspect_shows_provenance_and_the_author(tmp_path, capsys):
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from carterkit import bundle
    publisher, author = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    out = str(tmp_path / "x.carter")
    assert cli.main(["build", os.path.join(ROOT, "examples", "start", "counter.py"), "-o", out]) == 0
    capsys.readouterr()
    assert cli.main(["inspect", out]) == 0
    text = capsys.readouterr().out
    assert "provenance: tool = carterkit " in text and "seal:       unsealed" in text and "author:" not in text
    author_id = bundle.key_id(bundle.raw_public(author))
    data = bundle.with_provenance(open(out, "rb").read(), {"author": author_id, "built-by": "carter-cloud"})
    sealed = bundle.seal(data, publisher, author=bundle.author_block(data, author))
    open(out, "wb").write(sealed)
    assert cli.main(["inspect", out]) == 0
    text = capsys.readouterr().out
    assert f"provenance: author = {author_id}" in text and "            built-by = carter-cloud" in text
    assert f"seal:       sealed (key {bundle.key_id(bundle.raw_public(publisher))}; not verified here" in text
    assert f"author:     key {author_id} (signature valid; named in provenance)" in text
    assert cli.main(["inspect", out, "--json"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["author"] == {"keyId": author_id, "valid": True, "claimed": True} and got["provenance"]["author"]
    other = bundle.author_block(bundle.with_provenance(data, {"x": "y"}), author)
    open(out, "wb").write(bundle.seal(data, publisher, author=other))
    assert cli.main(["inspect", out]) == 0
    assert "signature NOT valid" in capsys.readouterr().out
