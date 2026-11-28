"""Tests for the carterkit CLI."""

import json

import carterkit
from carterkit import cli


def test_catalog_json(capsys):
    assert cli.main(["catalog", "--json"]) == 0
    cat = json.loads(capsys.readouterr().out)
    assert "gauge" in cat and "button" in cat


def test_catalog_table(capsys):
    assert cli.main(["catalog"]) == 0
    assert "gauge" in capsys.readouterr().out


def test_doc(capsys):
    assert cli.main(["doc", "gauge"]) == 0
    assert "# Gauge" in capsys.readouterr().out


def test_doc_unknown(capsys):
    assert cli.main(["doc", "frobnicator"]) == 1


def test_examples_list(capsys):
    assert cli.main(["doc", "button", "--examples"]) == 0
    assert "•" in capsys.readouterr().out


def test_version(capsys):
    import pytest
    with pytest.raises(SystemExit) as e:
        cli.main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == "carterkit " + carterkit.__version__


def test_version_flag(capsys):
    import pytest
    with pytest.raises(SystemExit) as e:
        cli.main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == f"carterkit {carterkit.__version__}"


def test_validate_clean(tmp_path):
    b = carterkit.LayoutBuffer.blank(columns=4, rows=4)
    b.add_control(carterkit.build.gauge(id="cpu", min=0, max=100), default_span=[2, 2])
    f = tmp_path / "layout.json"
    f.write_text(json.dumps(b.layout))
    assert cli.main(["check", str(f)]) == 0


def test_gen_emits_hub_service(tmp_path, capsys):
    b = carterkit.LayoutBuffer.blank(columns=4, rows=4)
    b.add_control(carterkit.build.button(id="go"))
    f = tmp_path / "layout.json"
    f.write_text(json.dumps(b.layout))
    assert cli.main(["codegen", "--stub", str(f)]) == 0
    out = capsys.readouterr().out
    assert "from carterkit import Hub" in out
    assert f'Hub("{f}", key=KEY, host=HOST)' in out   # loads the layout it was generated from, keyed
