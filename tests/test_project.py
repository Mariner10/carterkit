"""carterkit.project: carter.toml + folder <-> .carter archive."""
import importlib.resources
import json
import os
import struct
import sys

import pytest

try:
    import tomllib
except ModuleNotFoundError:   # Python 3.10: carter.toml needs the tomli backport, as carterkit.project says
    tomllib = pytest.importorskip("tomli")

from carterkit import bundle, project
from carterkit.project import ProjectError

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "examples", "projects", "weather-desk")

MIN_TOML = '[package]\nid = "net.example.demo"\nname = "Demo"\nversion = "1.0.0"\n'


def png(w=4, h=4):
    return bundle.PNG_MAGIC + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x06\x00\x00\x00" + b"\0" * 8


def layout(**extra):
    doc = {"id": "demo", "name": "Demo", "schemaVersion": 2, "version": 1,
           "tabs": [{"title": "Main", "icon": "house.fill", "grid": {"columns": 4, "rows": 4},
                     "children": [{"type": "label", "id": "lbl", "label": "Hi", "position": [0, 0]}]}]}
    doc.update(extra)
    return doc


def local_source():
    return {"db": {"type": "local", "namespace": "demo",
                   "collections": {"books": {"fields": {"title": "string", "pages": "integer", "done": "bool"}}}}}


def write(root, rel, content):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(content, bytes) else "w") as fh:
        fh.write(content)


def make(tmp_path, toml=MIN_TOML, lay=None, files=None):
    root = str(tmp_path / "proj")
    write(root, "carter.toml", toml)
    if lay is not False:
        write(root, "layout.json", json.dumps(lay or layout()))
    for rel, content in (files or {}).items():
        write(root, rel, content)
    return root


def errors(root):
    return [f for f in project.check(root) if f["severity"] == "error"]


FULL_TOML = MIN_TOML + '''revision = 3
kind = "layout"
subtitle = "All of it"
author = "Carter"
licence = "MIT"
min_app = "2.0.1"
designed_for = "2.0.2"
created = "2026-11-27T00:00:00Z"
updated = "2026-11-27T01:00:00Z"
[script]
entry = "main.py"
fetch_hosts = ["api.example.com"]
wake = ["refresh"]
store_kb = 64
required = false
[connections.api]
type = "http"
address = "https://api.example.com/v1"
label = "Weather API"
keys = ["apikey"]
[keys.apikey]
label = "API key"
help = "From your account page"
connection = "api"
[[setup.questions]]
id = "city"
label = "City"
kind = "text"
fills = "layout:lbl.label"
default = "Oslo"
[[setup.questions]]
id = "k"
label = "Key"
kind = "key"
fills = "keys.apikey"
[assets.for]
"pic.png" = "lbl"
[data]
timestamp = "2026-01-01T00:00:00Z"
[demo]
default = "loop.json"
[gallery]
category = "weather"
tags = ["a", "b"]
description = "Looks"
cover = "cover.png"
[privacy]
reads = ["location"]
sends = ["api.example.com"]
[[glance.presets]]
name = "Small"
kind = "widget"
controls = ["lbl"]
[locales]
default = "en"
[update]
rows = "merge"
layout_edits = "replace"
notes = "hello"
'''


def make_full(tmp_path):
    drive = {"drive": 1, "seconds": 2, "loop": True, "controls": {"lbl": {"pushes": [{"t": 0.5, "v": "x"}]}}}
    return make(tmp_path, FULL_TOML, layout(sources=local_source()), {
        "main.py": "print('hi')\n", "script/util.py": "X = 1\n", "assets/pic.png": png(), "examples/e.json": "{}",
        "data/books.csv": "title,pages,done\nDune,412,true\nEmma,300,false\n",
        "demo/loop.json": json.dumps(drive), "demo/rec.bin": b"\0\1",
        "locales/en.json": "{}", "server/run.sh": "echo hi\n", "keyart/cover.png": png(), "README.md": "# Demo\n",
        "history/index.json": "[]", "info.json": "{\"a\": 1}", "tests/test_x.py": "assert True\n"})


def read(path):
    with open(path, "rb") as fh:
        return bundle.read_bundle(fh.read())


# -- basics ----------------------------------------------------------------------------------------------------------

def test_minimal_project_builds_and_reads_back(tmp_path):
    root = make(tmp_path)
    out = project.build(root)
    assert out == os.path.join(os.path.abspath(root), "dist", "net.example.demo-1.0.0.carter")
    b = read(out)
    info = b["manifest"]["bundle"]
    assert (info["id"], info["revision"], info["title"], info["version"]) == ("net.example.demo", 1, "Demo", "1.0.0")
    assert b["manifest"]["project"] == {"format": 1, "kind": "layout"}
    assert info["requires"]["controls"] == ["label"]
    assert json.loads(b["layout"])["id"] == "demo"
    assert b["layout"] == open(os.path.join(root, "layout.json"), "rb").read()


def test_default_output_and_explicit_out(tmp_path):
    root = make(tmp_path)
    assert project.default_output(project.load(root)).endswith("dist/net.example.demo-1.0.0.carter")
    out = project.build(root, str(tmp_path / "x" / "y" / "z.carter"))
    assert os.path.isfile(out) and not os.path.exists(os.path.join(root, "dist"))


def test_deterministic(tmp_path):
    root = make_full(tmp_path)
    assert project.build_bytes(root) == project.build_bytes(root)


def test_tests_folder_not_packed(tmp_path):
    out = project.build(make_full(tmp_path))
    assert not any(p.startswith("tests/") for p in read(out)["entries"])


# -- the full project ------------------------------------------------------------------------------------------------

def test_full_project_sections(tmp_path):
    root = make_full(tmp_path)
    assert errors(root) == []
    b = read(project.build(root))
    m = b["manifest"]
    assert set(m["sections"]) == {"script", "examples", "locales", "server", "demo", "gallery"}
    assert m["sections"]["script"] == {"version": 1}
    assert "required" not in m["sections"]["demo"]
    assert sorted(b["sections"]["script"]["entries"]) == ["script/main.py", "script/script/util.py"]
    assert sorted(b["sections"]["gallery"]["entries"]) == ["gallery/README.md", "gallery/cover.png"]
    assert m["app"] == {"designedFor": "2.0.2", "minimum": "2.0.1"}
    block = m["project"]
    assert block["script"] == {"entry": "main.py", "fetchHosts": ["api.example.com"], "wake": ["refresh"],
                               "storeKb": 64, "required": False}
    assert block["update"] == {"layoutEdits": "replace", "notes": "hello", "rows": "merge"}
    assert block["assets"] == {"for": {"pic.png": "lbl"}}
    assert block["demo"] == {"default": "loop.json"}
    assert [a[0] for a in b["assets"]] == ["pic.png"]
    assert "history/index.json" in b["entries"] and "info.json" in b["entries"]


def test_round_trip(tmp_path):
    root = make_full(tmp_path)
    first = project.build_bytes(root)
    arc = tmp_path / "a.carter"
    arc.write_bytes(first)
    dest = str(tmp_path / "unpacked")
    written, skipped = project.unpack(str(arc), dest, trust=True)
    assert skipped == []
    assert "carter.toml" in written and "layout.json" in written and "main.py" in written
    assert "README.md" in written and "keyart/cover.png" in written
    assert project.build_bytes(dest) == first
    b1, b2 = bundle.read_bundle(first), bundle.read_bundle(project.build_bytes(dest))
    assert b1["layout"] == b2["layout"] and b1["data"] == b2["data"] and b1["assets"] == b2["assets"]


def test_unpack_needs_empty_dest_and_good_archive(tmp_path):
    arc = tmp_path / "a.carter"
    arc.write_bytes(project.build_bytes(make(tmp_path)))
    dest = tmp_path / "d"
    dest.mkdir()
    (dest / "f").write_text("x")
    with pytest.raises(ProjectError):
        project.unpack(str(arc), str(dest))
    (tmp_path / "bad.carter").write_bytes(b"nope")
    with pytest.raises(ProjectError):
        project.unpack(str(tmp_path / "bad.carter"), str(tmp_path / "e"))


def test_example_weather_desk(tmp_path):
    if not os.path.isdir(EXAMPLE):
        pytest.skip("examples/projects/weather-desk does not exist yet")
    assert errors(EXAMPLE) == []
    data = project.build_bytes(EXAMPLE)
    assert data == project.build_bytes(EXAMPLE)
    bundle.read_bundle(data)
    (tmp_path / "w.carter").write_bytes(data)
    dest = str(tmp_path / "back")
    project.unpack(str(tmp_path / "w.carter"), dest, trust=True)
    assert project.build_bytes(dest) == data


# -- layout sources --------------------------------------------------------------------------------------------------

def test_layout_py_prints_json(tmp_path, monkeypatch):
    monkeypatch.setenv("CARTERKIT_SANDBOX", "python")       # the old form: this computer's Python only
    root = make(tmp_path, lay=False, files={"layout.py": "import json\nprint(json.dumps(%r))\n" % layout()})
    b = bundle.read_bundle(project.build_bytes(root))
    assert json.loads(b["layout"])["id"] == "demo"
    assert b["layout"].endswith(b"\n") and b'  "id"' in b["layout"]


def test_layout_py_failure_is_a_finding(tmp_path, monkeypatch):
    monkeypatch.setenv("CARTERKIT_SANDBOX", "python")
    root = make(tmp_path, lay=False, files={"layout.py": "import sys\nsys.exit(3)\n"})
    f = errors(root)
    assert f and "exited 3" in f[0]["detail"]
    with pytest.raises(ProjectError):
        project.build_bytes(root)
    root2 = make(tmp_path / "b", lay=False, files={"layout.py": "print('not json')\n"})
    assert errors(root2)


def test_layout_missing_or_not_object(tmp_path):
    assert errors(make(tmp_path, lay=False))
    root = make(tmp_path / "b", files={"layout.json": "[1]"})
    assert any("not a JSON object" in f["detail"] for f in errors(root))


def test_pages_are_appended_as_tabs(tmp_path):
    page = {"title": "Two", "icon": "star", "grid": {"columns": 4, "rows": 4},
            "children": [{"type": "label", "id": "l2", "label": "B", "position": [0, 0]}]}
    root = make(tmp_path, MIN_TOML + '[layout]\npages = ["page2.json"]\n', files={"page2.json": json.dumps(page)})
    doc = json.loads(bundle.read_bundle(project.build_bytes(root))["layout"])
    assert [t["title"] for t in doc["tabs"]] == ["Main", "Two"]


# -- data ------------------------------------------------------------------------------------------------------------

def test_csv_and_json_rows(tmp_path):
    toml = MIN_TOML + '[data]\ntimestamp = "2026-02-02T00:00:00Z"\n[data.for]\n"more.json" = "books"\n'
    rows = [{"title": "Ulysses", "pages": 700}, {"id": "keep", "createdAt": "2020-01-01T00:00:00Z",
                                                "updatedAt": "2020-01-02T00:00:00Z", "fields": {"title": "Q"}}]
    root = make(tmp_path, toml, layout(sources=local_source()),
                {"data/books.csv": "title,pages,done\nDune,412,true\nEmma,,false\n", "data/more.json": json.dumps(rows)})
    doc = json.loads(bundle.read_bundle(project.build_bytes(root))["data"])
    assert doc["layoutId"] == "demo" and doc["version"] == 1
    (c,) = doc["collections"]
    assert (c["namespace"], c["collection"]) == ("demo", "books")
    assert c["declaration"]["fields"]["pages"] == "integer"
    by_id = {r["id"]: r for r in c["rows"]}
    assert by_id["books-1"]["fields"] == {"title": "Dune", "pages": 412, "done": True}
    assert by_id["books-2"]["fields"] == {"title": "Emma", "done": False}
    assert by_id["books-1"]["createdAt"] == "2026-02-02T00:00:00Z"
    assert by_id["books-3"]["fields"]["pages"] == 700
    assert by_id["keep"]["updatedAt"] == "2020-01-02T00:00:00Z"


def test_default_timestamp_and_verbatim_collections(tmp_path):
    root = make(tmp_path, lay=layout(sources=local_source()), files={"data/books.json": '[{"title": "A"}]'})
    row = json.loads(bundle.read_bundle(project.build_bytes(root))["data"])["collections"][0]["rows"][0]
    assert row["createdAt"] == "2000-01-01T00:00:00Z"
    doc = {"version": 1, "layoutId": "demo", "collections": [
        {"namespace": "n", "collection": "c", "declaration": {"fields": {}}, "rows": []}]}
    raw = json.dumps(doc)
    root2 = make(tmp_path / "b", files={"data/collections.json": raw})
    assert bundle.read_bundle(project.build_bytes(root2))["data"] == raw.encode()
    root3 = make(tmp_path / "c", files={"data/collections.json": raw, "data/x.csv": "a\n1\n"})
    assert errors(root3)


def test_unknown_collection(tmp_path):
    root = make(tmp_path, lay=layout(sources=local_source()), files={"data/shelves.csv": "a\n1\n"})
    assert any("shelves" in f["where"] for f in errors(root))


# -- toml errors -----------------------------------------------------------------------------------------------------

def test_unknown_section_and_key(tmp_path):
    root = make(tmp_path, MIN_TOML + 'colour = "x"\n[scripts]\nentry = "a"\n')
    wheres = {f["where"] for f in errors(root)}
    assert {"package.colour", "scripts"} <= wheres


def test_type_and_required_errors(tmp_path):
    root = make(tmp_path, '[package]\nid = "bad id"\nname = 3\nrevision = 0\nkind = "zip"\n')
    wheres = {f["where"] for f in errors(root)}
    assert {"package.id", "package.name", "package.version", "package.revision", "package.kind"} <= wheres
    assert any(f["where"] == "[package]" for f in errors(make(tmp_path / "b", "[layout]\nfile = 'x'\n")))


def test_load_raises_for_toml_problems(tmp_path):
    with pytest.raises(ProjectError, match="unknown key"):
        project.load(make(tmp_path, MIN_TOML + 'nope = 1\n'))
    with pytest.raises(ProjectError):
        project.load(str(tmp_path / "nothing"))


def test_keys_never_hold_a_value(tmp_path):
    root = make(tmp_path, MIN_TOML + '[keys.k]\nlabel = "K"\nvalue = "abc"\nweird = 1\n')
    details = {f["where"]: f["detail"] for f in errors(root)}
    assert "never a value" in details["keys.k.value"]
    assert "unknown key" in details["keys.k.weird"]


# -- secrets, privacy, setup, key art --------------------------------------------------------------------------------

def test_embedded_secret_in_layout_refused(tmp_path):
    src = {"web": {"type": "http", "url": "https://example.com", "headers": {"Authorization": "Bearer abc123"}}}
    lay = layout(sources=src, token="abc123")
    root = make(tmp_path, lay=lay)
    found = project.check(root)
    secret = [f for f in found if f.get("kind") == "embedded_secret"]
    assert secret and all(f["severity"] == "error" for f in secret)
    with pytest.raises(ProjectError):
        project.build(root)


def test_secret_pattern_in_data_refused_without_echo(tmp_path):
    key = "AKIA" + "ABCDEFGHIJKLMNOP"
    root = make(tmp_path, lay=layout(sources=local_source()), files={"data/books.json": json.dumps([{"title": key}])})
    f = [x for x in errors(root) if x["where"].startswith("secret:")]
    assert f and f[0]["where"] == "secret:data/collections.json" and key not in f[0]["detail"]
    assert "AWS" in f[0]["detail"]


def test_secret_in_script_and_toml(tmp_path):
    tok = "ghp_" + "a" * 36
    root = make(tmp_path, MIN_TOML + "[script]\nentry = 'main.py'\n", files={"main.py": f"T = '{tok}'\n"})
    assert any(f["where"] == "secret:script/main.py" for f in errors(root))
    root2 = make(tmp_path / "b", MIN_TOML + f'[gallery]\ndescription = "{tok}"\n')
    assert any(f["where"] == "secret:carter.toml" for f in errors(root2))


def test_privacy_mismatch_and_warning(tmp_path):
    toml = MIN_TOML + ('[script]\nfetch_hosts = ["api.example.com"]\n[connections.h]\ntype = "hub"\n'
                       'address = "other.local:8080"\n[privacy]\nsends = ["x.example.com"]\n')
    msgs = [f["detail"] for f in errors(make(tmp_path, toml, files={"main.py": "x=1\n"}))]
    assert any("api.example.com" in m for m in msgs) and any("other.local" in m for m in msgs)
    warn = make(tmp_path / "b", MIN_TOML + '[script]\nfetch_hosts = ["api.example.com"]\n', files={"main.py": "x=1\n"})
    assert errors(warn) == []
    assert any(f["severity"] == "warn" and f["where"] == "privacy" for f in project.check(warn))


def test_setup_fills_missing_target(tmp_path):
    toml = MIN_TOML + '[[setup.questions]]\nid = "q"\nlabel = "Q"\nkind = "key"\nfills = "keys.ghost"\n'
    assert any(f["where"] == "setup.questions[0].fills" for f in errors(make(tmp_path, toml)))
    toml2 = MIN_TOML + '[[setup.questions]]\nid = "q"\nlabel = "Q"\nkind = "text"\nfills = "layout:nope.label"\n'
    assert errors(make(tmp_path / "b", toml2))


def test_gallery_cover_must_exist(tmp_path):
    assert any(f["where"] == "gallery.cover" for f in errors(make(tmp_path, MIN_TOML + '[gallery]\ncover = "c.png"\n')))


def test_stale_and_current_key_art(tmp_path):
    lay = json.dumps(layout())
    sha = bundle.sha256(lay.encode())
    rec = {"path": "keyart/phone-dark.png", "device": "phone", "scheme": "dark",
           "renderVersion": "showcase-6", "layoutSha256": sha}
    files = {"keyart/phone-dark.png": png(), "keyart/keyart.json": json.dumps([rec])}
    root = make(tmp_path, files=files)
    assert errors(root) == []
    b = bundle.read_bundle(project.build_bytes(root))
    assert [r["path"] for r, _ in b["keyart"]] == ["keyart/phone-dark.png"]
    files["keyart/keyart.json"] = json.dumps([dict(rec, layoutSha256="0" * 64)])
    assert any("stale" in f["detail"] for f in errors(make(tmp_path / "b", files=files)))


def test_demo_script_is_checked(tmp_path):
    bad = {"drive": 1, "seconds": 2, "controls": {"ghost": {"pushes": [{"t": 0, "v": 1}]}}}
    root = make(tmp_path, files={"demo/bad.json": json.dumps(bad), "demo/rec.bin": b"\0"})
    assert any(f["where"] == "demo/bad.json" for f in errors(root))


def test_limits_come_from_the_bundle_writer(tmp_path):
    root = make(tmp_path, files={"assets/pic.txt": "no"})
    assert any("unsupported type" in f["detail"] for f in errors(root))
    root2 = make(tmp_path / "b", files={"assets/pic.png": b"not a png"})
    assert any(f["where"] == "bundle" for f in errors(root2))


def test_script_required_flag(tmp_path):
    root = make(tmp_path, MIN_TOML + "[script]\nrequired = true\n", files={"main.py": "x = 1\n"})
    data = project.build_bytes(root)
    entries, _ = bundle.read_zip(data)
    assert json.loads(dict(entries)["carter.json"])["sections"]["script"] == {"required": True, "version": 1}
    with pytest.raises(bundle.BundleError, match="newer app"):  # the 2.0.x rule for a required section
        bundle.read_bundle(data)
    assert bundle.read_bundle(data, known=project.SECTIONS)["sections"]["script"]["required"] is True
    out = tmp_path / "back"
    arc = tmp_path / "req.carter"
    arc.write_bytes(data)
    project.unpack(str(arc), str(out), trust=True)
    assert project.build_bytes(str(out)) == data


# -- sample values (aif-todpf) -------------------------------------------------------------------------------------

def shows(*controls, **extra):
    """A layout whose controls are `controls` (each placed on its own row)."""
    kids = [dict(c, position=[0, i]) for i, c in enumerate(controls)]
    lay = layout(**extra)
    lay["tabs"][0]["children"] = kids
    return lay


LISTENS = [{"method": "meshsocket", "type": "listen", "event": "broadcast", "valuePath": "v"}]


def samples_found(tmp_path, lay):
    return [f for f in project.check(make(tmp_path, lay=lay)) if "sampleValues" in f["where"]
            or "before data" in f["detail"] or "seed children" in f["detail"]]


def test_a_data_control_without_a_seed_is_an_error_and_build_refuses(tmp_path):
    root = make(tmp_path, lay=shows({"type": "gauge", "id": "temp", "min": 0, "max": 40}))
    bad = [f for f in errors(root) if f["where"] == "layout:temp"]
    assert bad and "defaultValue" in bad[0]["detail"] and "sampleValues" in bad[0]["detail"]
    with pytest.raises(ProjectError, match="layout:temp"):
        project.build(root)


def test_a_listening_display_control_needs_a_seed_too(tmp_path):
    lay = shows({"type": "label", "id": "now", "label": "Now", "sync": LISTENS},
                {"type": "slider", "id": "vol", "min": 0, "max": 10, "sync": LISTENS})   # an input is not data
    assert [f["where"] for f in samples_found(tmp_path, lay)] == ["layout:now"]


def test_a_seed_a_sample_or_label_text_satisfies_it(tmp_path):
    lay = shows({"type": "gauge", "id": "temp", "min": 0, "max": 40, "defaultValue": 18},
                {"type": "statTile", "id": "rate", "label": "Rate", "value": 72},
                {"type": "list", "id": "rows", "listColumns": [{"key": "name", "label": "Name"}]},
                {"type": "label", "id": "now", "label": "Now", "text": "Light cloud", "sync": LISTENS},
                sampleValues={"rows": [{"id": "basil", "name": "Basil"}]})
    assert samples_found(tmp_path, lay) == []
    assert project.build(make(tmp_path / "b", lay=lay))


def test_empty_label_text_is_not_a_seed(tmp_path):
    lay = shows({"type": "label", "id": "now", "label": "Now", "text": "", "sync": LISTENS})
    assert [f["where"] for f in samples_found(tmp_path, lay)] == ["layout:now"]


@pytest.mark.parametrize("typ", ["logConsole", "sparkline"])
def test_log_console_and_sparkline_need_a_default_value(tmp_path, typ):
    lay = shows({"type": typ, "id": "c"}, sampleValues={"c": [1, 2, 3]})
    found = samples_found(tmp_path, lay)
    assert [f["where"] for f in found] == ["layout:c"] and f"give the {typ} a defaultValue" in found[0]["detail"]
    assert samples_found(tmp_path / "b", shows({"type": typ, "id": "c", "defaultValue": [1, 2, 3]})) == []


def test_a_dynamic_group_with_no_children_is_an_error(tmp_path):
    empty = {"type": "group", "id": "deck", "dynamic": "deck_state", "grid": {"columns": 2, "rows": 2},
             "children": []}
    found = samples_found(tmp_path, shows(empty))
    assert [f["where"] for f in found] == ["layout:deck"] and "seed children" in found[0]["detail"]
    seeded = dict(empty, children=[{"type": "label", "id": "hint", "text": "Waiting for the player",
                                    "position": [0, 0]}])
    assert samples_found(tmp_path / "b", shows(seeded)) == []


def test_controls_inside_groups_are_checked(tmp_path):
    group = {"type": "group", "id": "g", "grid": {"columns": 2, "rows": 2},
             "children": [{"type": "progressRing", "id": "ring", "position": [0, 0]}]}
    assert [f["where"] for f in samples_found(tmp_path, shows(group))] == ["layout:ring"]


def test_a_sample_values_id_that_is_not_a_control_is_a_warning(tmp_path):
    lay = shows({"type": "gauge", "id": "temp", "min": 0, "max": 40},
                sampleValues={"temp": 18, "tmep": 18})
    found = samples_found(tmp_path, lay)
    assert [(f["severity"], f["where"]) for f in found] == [("warn", "layout:sampleValues.tmep")]


def test_list_rows_in_seeds_are_not_controls(tmp_path):
    rows = [{"id": "r1", "type": "chart", "name": "a row whose fields look like a control"}]
    lay = shows({"type": "list", "id": "rows", "defaultValue": rows}, sampleValues={"r1": 1})
    found = samples_found(tmp_path, lay)
    assert [(f["severity"], f["where"]) for f in found] == [("warn", "layout:sampleValues.r1")]


def test_check_samples_takes_any_layout():
    out = []
    project._check_samples(shows({"type": "chart", "id": "c"}), out)
    assert [(f["severity"], f["where"]) for f in out] == [("error", "layout:c")]


def test_the_starter_and_both_examples_pass(tmp_path):
    from carterkit import scaffold
    here = os.path.join(os.path.dirname(__file__), "..", "examples", "projects")
    starter = str(tmp_path / "starter")
    scaffold.scaffold(starter)
    for root in (starter, os.path.join(here, "counter"), os.path.join(here, "weather-desk")):
        found = [f for f in project.check(root) if f["where"].startswith("layout:")]
        assert found == [], (root, found)


# -- schema and toml writer ------------------------------------------------------------------------------------------

def test_schema_matches_shipped_file_and_spec():
    shipped = json.loads((importlib.resources.files("carterkit") / "project.schema.json").read_text())
    assert project.json_schema() == shipped
    assert shipped["$schema"].endswith("2020-12/schema")
    for name, sec in project.SPEC.items():
        node = shipped["properties"][name]
        if sec["shape"] == "map":
            node = node["additionalProperties"]
        for key, spec in sec["keys"].items():
            assert key in node["properties"], (name, key)
            t = spec["type"]
            if isinstance(t, dict) and "array" in t:
                for sub in t["array"]:
                    assert sub in node["properties"][key]["items"]["properties"]


def test_to_toml_round_trips():
    doc = {"package": {"id": "a.b", "name": "Q \"x\" é\n", "revision": 2, "ok": True, "ratio": 1.5},
           "script": {"fetch_hosts": ["a", "b"], "required": False},
           "connections": {"api": {"type": "http", "keys": ["k"]}, "my conn": {"type": "hub"}},
           "assets": {"for": {"a.png": "lbl"}},
           "setup": {"questions": [{"id": "x", "default": 1}, {"id": "y", "options": ["p", "q"]}]},
           "glance": {"presets": [{"name": "S", "controls": []}]}}
    assert tomllib.loads(project.to_toml(doc)) == doc


def test_unpack_refuses_escaping_entries(tmp_path, monkeypatch):
    arc = tmp_path / "a.carter"
    arc.write_bytes(project.build_bytes(make(tmp_path)))
    real = bundle.read_bundle

    def evil(data, known=()):
        b = real(data)
        b["entries"]["history/../../x"] = b"x"
        return b
    monkeypatch.setattr(bundle, "read_bundle", evil)
    with pytest.raises(ProjectError):
        project.unpack(str(arc), str(tmp_path / "out"))


# -- hostile archives and secrets (aif-r7532.2) ----------------------------------------------------------------------

LAY = json.dumps({"id": "x", "name": "X", "tabs": []}).encode()
SK = "sk-" + "a1B2c3D4e5F6g7H8i9J0k1L2"


def hostile(tmp_path, sections=None, extra=None, name="h.carter", **kw):
    arc = tmp_path / name
    arc.write_bytes(bundle.write_bundle(LAY, sections=sections, extra=extra or {"project": {"format": 1, "kind": "layout"}},
                                        bundle={"id": "a.b", "title": "T", "version": "1"}, **kw))
    return str(arc), str(tmp_path / "out")


def sec(**entries):
    name = next(iter(entries)).split("/", 1)[0]
    return {name: {"version": 1, "entries": entries}}


def test_unpack_refuses_hidden_and_foreign_targets(tmp_path):
    cases = [sec(**{"script/layout.json": b"x"}), sec(**{"script/carter.toml": b"x"}), sec(**{"script/.hidden": b"x"}),
             sec(**{"script/assets/x.py": b"x"}), sec(**{"locales/.hidden": b"x"}), sec(**{"demo/a/.b": b"x"})]
    for i, s in enumerate(cases):
        (tmp_path / str(i)).mkdir()
        arc, out = hostile(tmp_path / str(i), s)
        with pytest.raises(ProjectError):
            project.unpack(arc, out)
        assert not os.path.exists(out)


def test_unpack_skips_sections_carterkit_does_not_build(tmp_path):
    s = {}
    for n in (".git", "carter.toml", "unknownthing"):
        s.update(sec(**{n + "/config": b"x"}))
    arc, out = hostile(tmp_path, s)
    written, skipped = project.unpack(arc, out)
    assert sorted(skipped) == [".git", "carter.toml", "unknownthing"]
    assert written == ["carter.toml", "layout.json"] and not os.path.exists(os.path.join(out, ".git"))


def test_unpack_refuses_clashes_and_leaves_nothing(tmp_path):
    arc, out = hostile(tmp_path, sec(**{"locales/a": b"x", "locales/a/b": b"y"}))
    with pytest.raises(ProjectError, match="file and a folder"):
        project.unpack(arc, out)
    assert not os.path.exists(out) and os.listdir(str(tmp_path)) == ["h.carter"]
    s = sec(**{"gallery/keyart.json": b"EVIL"})
    arc, out = hostile(tmp_path, s, keyart=[({"path": "keyart/a.png", "device": "p", "scheme": "d",
                                              "renderVersion": "1"}, png())], name="k.carter")
    with pytest.raises(ProjectError, match="two entries"):
        project.unpack(arc, out)
    arc, out = hostile(tmp_path, {**sec(**{"script/main.py": b"x"}), **sec(**{"gallery/README.md": b"a"})},
                       name="r.carter")
    project.unpack(arc, out)


def test_unpack_script_cannot_overwrite_the_readme(tmp_path):
    s = {**sec(**{"script/README.md": b"x"}), **sec(**{"gallery/README.md": b"a"})}
    arc, out = hostile(tmp_path, s)
    with pytest.raises(ProjectError):
        project.unpack(arc, out)


def test_unpack_hostile_manifest_is_a_project_error(tmp_path):
    arc, out = hostile(tmp_path)
    entries, _ = bundle.read_zip(open(arc, "rb").read())
    by = dict(entries)
    for mutate in (lambda m: m.update(entries=[1]), lambda m: m.update(sections={"x": "y"}),
                   lambda m: m["project"].update(script="x"), lambda m: m["project"].update(keys={"a": "b"}),
                   lambda m: m["project"].update(setup=[1]), lambda m: m["project"].update(kind="evil"),
                   lambda m: m["project"].update(connections=[1]), lambda m: m.update(project=[1]),
                   lambda m: m["bundle"].update(id=5), lambda m: m["bundle"].update(title="\ud800")):
        m = json.loads(by["carter.json"])
        mutate(m)
        by2 = dict(by, **{"carter.json": json.dumps(m).encode()})
        bad = tmp_path / "bad.carter"
        bad.write_bytes(bundle.write_zip([(k, by2[k]) for k, _ in entries]))
        with pytest.raises(ProjectError):
            project.unpack(str(bad), str(tmp_path / "o2"))
        assert not os.path.exists(str(tmp_path / "o2"))


def test_unpack_invalid_toml_names_the_field(tmp_path):
    arc, out = hostile(tmp_path, extra={"project": {"format": 1, "kind": "evil"}})
    with pytest.raises(ProjectError, match=r"package\.kind"):
        project.unpack(arc, out)


def test_secrets_anywhere_in_the_archive_refuse(tmp_path):
    png_ = png()
    cases = {"history/x.json": {"history/index.json": "[]", "history/x.json": json.dumps({"k": SK})},
             "info.json": {"info.json": json.dumps({"n": SK})},
             "info.generated.json": {"info.generated.json": json.dumps({"n": SK})},
             "keyart/keyart.json": {"keyart/a.png": png_, "keyart/keyart.json": json.dumps(
                 [{"path": "keyart/a.png", "device": "p", "scheme": "d", "renderVersion": "1", "note": SK}])}}
    for i, (where, files) in enumerate(cases.items()):
        root = make(tmp_path / str(i), files=files)
        found = [f for f in errors(root) if f["where"].startswith("secret:")]
        assert found, where
        assert all(SK not in json.dumps(f) for f in project.check(root))
        with pytest.raises(ProjectError) as e:
            project.build_bytes(root)
        assert SK not in str(e.value)


def test_secret_in_the_project_block_refuses(tmp_path):
    toml = MIN_TOML + f'[privacy]\nreads = ["{SK}"]\n'
    root = make(tmp_path, toml)
    assert any(f["where"] == "secret:carter.json" for f in errors(root))
    assert SK not in json.dumps(project.check(root))


def test_key_question_default_refused_without_echo(tmp_path):
    toml = MIN_TOML + ('[keys.k]\nlabel = "K"\n[[setup.questions]]\nid = "q"\nlabel = "Q"\nkind = "text"\n'
                       'fills = "keys.k"\ndefault = "hunter2-realpassword"\n')
    found = errors(make(tmp_path, toml))
    assert any(f["where"] == "setup.questions[0].default" for f in found)
    assert "hunter2" not in json.dumps(project.check(make(tmp_path / "b", toml)))


def test_errors_never_echo_values(tmp_path):
    toml = MIN_TOML.replace('"net.example.demo"', f'"{SK}!"') + (
        f'[[setup.questions]]\nid = "q"\nlabel = "Q"\nkind = "{SK}"\nfills = "{SK}"\n')
    assert SK not in json.dumps(project.check(make(tmp_path, toml)))
    with pytest.raises(ProjectError) as e:
        project.load(make(tmp_path / "b", toml))
    assert SK not in str(e.value) and "carter.toml" not in SK


def test_csv_cast_is_exact():
    cast = project._cast
    assert cast("12") == 12 and isinstance(cast("12"), int) and cast("-0") == 0 and cast("0") == 0
    assert cast("1.50") == 1.5 and isinstance(cast("1.50"), float) and cast("-2.0") == -2.0
    assert cast("TRUE") is True and cast("false") is False
    for text in ("007", "1_000", "Inf", "NaN", "nan", "infinity", "1e5", ".5", "5.", "+3", " 4", "0x10", "1" * 400 + ".5"):
        assert cast(text) == text


def test_nan_in_project_json_is_an_error(tmp_path):
    root = make(tmp_path, files={"info.json": '{"x": NaN}'})
    assert errors(root)
    with pytest.raises(ProjectError):
        project.build_bytes(root)


def test_symlinks_are_errors_not_skipped(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("TOPSECRET")
    (tmp_path / "dir").mkdir()
    root = make(tmp_path / "p", files={"assets/ok.png": png(), "main.py": "x=1\n"})
    os.symlink(str(outside), os.path.join(root, "assets", "s.png"))
    os.symlink(str(outside), os.path.join(root, "script.txt"))
    found = [f for f in project.check(root) if f["severity"] == "error"]
    assert any("is a symlink; carterkit packs regular files only" in f["detail"] and "s.png" in f["where"]
               for f in found)
    with pytest.raises(ProjectError):
        project.build_bytes(root)
    root2 = make(tmp_path / "q", files={"assets/ok.png": png()})
    os.symlink(str(tmp_path / "dir"), os.path.join(root2, "assets", "linked"))
    assert any("symlink" in f["detail"] for f in errors(root2))
    root3 = make(tmp_path / "r")
    os.symlink(str(tmp_path / "dir"), os.path.join(root3, "examples"))
    assert any("symlink" in f["detail"] for f in errors(root3))
    root4 = make(tmp_path / "s", files={"assets/ok.png": png()})
    os.symlink(str(outside), os.path.join(root4, "assets", ".hidden"))   # hidden files stay skipped
    assert errors(root4) == []


def test_to_toml_escapes_and_refuses():
    for text in ("a\x7fb", "a\x00b", "tab\there", "\x1f", "q\"\\", "  é 😀"):
        assert tomllib.loads(project.to_toml({"package": {"name": text}}))["package"]["name"] == text
    with pytest.raises(ProjectError):
        project.to_toml({"package": {"name": "\ud800"}})
    with pytest.raises(ProjectError):
        project.to_toml({"package": {"a\ud800": 1}})
    assert tomllib.loads(project.to_toml({"connections": {"a\n": {"type": "hub"}}}))["connections"]["a\n"]
    assert project._tkey("abc\n") != "abc\n"


def test_a_packaged_script_becomes_the_layouts_connection(tmp_path):
    from carterkit.script import APP_URL
    root = make(tmp_path, files={"main.py": "x = 1\n"})
    def built_layout(root):
        return json.loads(bundle.read_bundle(project.build_bytes(root), known=project.SECTIONS)["layout"])
    built = built_layout(root)
    assert built["connection"]["url"] == APP_URL == "ws://127.0.0.1/carter-script"
    assert built["connection"]["identity"] == {"name": "CAR-TER", "channel": "script", "role": "controller"}
    assert "connection" not in built_layout(make(tmp_path / "plain"))
    own = dict(layout(), connection={"url": "ws://hub.example", "identity": {"name": "a", "channel": "b", "role": "controller"}})
    kept = make(tmp_path / "own", lay=own, files={"main.py": "x = 1\n"})
    assert built_layout(kept)["connection"]["url"] == "ws://hub.example"
    assert any(f["where"] == "layout.connection" and f["severity"] == "warn" for f in project.check(kept))


def test_an_empty_seed_is_not_a_seed(tmp_path):
    """atlas-5f: `[]`, `{}` and `""` show nothing, so they do not satisfy the rule."""
    lay = shows({"type": "list", "id": "rows", "defaultValue": []},
                {"type": "keyValue", "id": "kv", "defaultValue": {}},
                {"type": "sparkline", "id": "trend", "defaultValue": []},
                {"type": "statTile", "id": "rate", "label": "Rate", "value": ""})
    assert sorted(f["where"] for f in samples_found(tmp_path, lay)) == \
        ["layout:kv", "layout:rate", "layout:rows", "layout:trend"]


def test_a_sample_beside_a_seed_never_shows_and_is_a_warning(tmp_path):
    lay = shows({"type": "gauge", "id": "temp", "min": 0, "max": 40, "defaultValue": 18},
                sampleValues={"temp": 21})
    found = samples_found(tmp_path, lay)
    assert [(f["severity"], f["where"]) for f in found] == [("warn", "layout:sampleValues.temp")]
    assert "never shows" in found[0]["detail"]


def test_privacy_sends_may_say_what_goes_to_a_host_in_a_sentence(tmp_path):
    toml = MIN_TOML + ('\n[script]\nentry = "main.py"\nfetch_hosts = ["api.open-meteo.com"]\n'
                       '[privacy]\nreads = []\nsends = ["Your city goes to api.open-meteo.com for the forecast"]\n')
    root = make(tmp_path, toml=toml, lay=shows({"type": "gauge", "id": "temp", "min": 0, "max": 40, "defaultValue": 18}),
                files={"main.py": "async def run(hub):\n    pass\n"})
    assert [f for f in project.check(root) if f["where"] == "privacy.sends"] == []
    worse = toml.replace("api.open-meteo.com for", "the weather service for")
    root = make(tmp_path / "b", toml=worse, lay=shows({"type": "gauge", "id": "temp", "min": 0, "max": 40,
                                                       "defaultValue": 18}),
                files={"main.py": "async def run(hub):\n    pass\n"})
    assert [f["where"] for f in project.check(root) if f["severity"] == "error"] == ["privacy.sends"]


# -- build_files (a folder given as files) ---------------------------------------------------------------------


FOLDER_TOML = MIN_TOML + ('[script]\nentry = "main.py"\nfetch_hosts = ["api.example.com"]\nwake = ["daily"]\n'
                          '[privacy]\nsends = ["api.example.com"]\n')


def folder_files(**more):
    return {"carter.toml": FOLDER_TOML, "layout.json": json.dumps(layout()),
            "main.py": "async def run(hub):\r\n    pass\r\n", "script/util.py": "X = 1\n",
            "script/words.txt": "\ufeffa\r\nb\n", **more}


def test_build_files_builds_a_folder_given_as_text(tmp_path):
    files = folder_files()
    got = project.build_files(files, sandbox="python")
    assert sorted(got) == ["findings", "hosts", "layout", "logic", "meta", "package", "wake"]
    assert got["meta"] == {"id": "net.example.demo", "name": "Demo", "version": "1.0.0"}
    assert got["hosts"] == ["api.example.com"] and got["wake"] == ["daily"]
    assert got["logic"] == {"needs_logic": True, "handlers": [], "controls": {}}
    assert [f for f in got["findings"] if f["severity"] == "error"] == []
    root = make(tmp_path, FOLDER_TOML, files={k: v for k, v in files.items() if k not in ("carter.toml", "layout.json")})
    assert got["package"] == project.build_bytes(root, sandbox="python")        # same bytes as the folder on disk
    b = bundle.read_bundle(got["package"], known=project.SECTIONS)
    assert sorted(b["sections"]["script"]["entries"]) == ["script/main.py", "script/script/util.py",
                                                          "script/script/words.txt"]
    assert json.loads(b["layout"]) == got["layout"]


def test_build_files_without_logic_says_so():
    got = project.build_files({"carter.toml": MIN_TOML, "layout.json": json.dumps(layout())}, sandbox="python")
    assert got["logic"] == {"needs_logic": False, "handlers": [], "controls": {}} and got["hosts"] == []


def test_build_files_writes_text_and_bytes_exactly():
    files = folder_files(**{"assets/pic.png": png()})                  # bytes stay bytes
    b = bundle.read_bundle(project.build_files(files, sandbox="python")["package"], known=project.SECTIONS)
    e = b["sections"]["script"]["entries"]
    assert e["script/main.py"] == "async def run(hub):\r\n    pass\r\n".encode()
    assert e["script/script/words.txt"] == "\ufeffa\r\nb\n".encode("utf-8")
    assert dict(b["assets"])["pic.png"] == png()


def test_build_files_refuses_bad_paths_and_values(tmp_path, monkeypatch):
    made = []
    real = project.tempfile.mkdtemp
    monkeypatch.setattr(project.tempfile, "mkdtemp", lambda *a, **k: made.append(real(*a, **k)) or made[-1])
    base = folder_files()
    for bad in ({"../x": "a"}, {"/etc/x": "a"}, {".git/config": "a"}, {"script/.x": "a"}, {"a\\b": "a"},
                {"a//b": "a"}, {"": "a"}, {"carter.toml/x": "a"}, {"x.txt": 5}, {"x.txt": None}, {7: "a"},
                {"x.txt": "\ud800"}):
        with pytest.raises(ProjectError):
            project.build_files({**base, **bad}, sandbox="python")
    for not_files in ({}, [], "carter.toml", None):
        with pytest.raises(ProjectError):
            project.build_files(not_files, sandbox="python")
    with pytest.raises(ProjectError, match="carter.toml"):
        project.build_files({"layout.json": json.dumps(layout())}, sandbox="python")
    assert made == []                                  # refused before any folder was made, so nothing was written


def test_build_files_errors_name_project_paths_only(tmp_path, monkeypatch):
    made = []
    real = project.tempfile.mkdtemp
    monkeypatch.setattr(project.tempfile, "mkdtemp", lambda *a, **k: made.append(real(*a, **k)) or made[-1])
    cases = {"layout.json": {"carter.toml": MIN_TOML, "layout.json": "{nope"},
             "script:main.py": folder_files(**{"main.py": "import os\n"}),
             "carter.toml": {"carter.toml": "[package\n", "layout.json": "{}"},
             "json.py": folder_files(**{"json.py": "X = 1\n"}),
             "a" * 300 + ".txt": folder_files(**{"a" * 300 + ".txt": "x"})}       # a name the disk refuses
    for where, files in cases.items():
        with pytest.raises(ProjectError) as e:
            project.build_files(files, sandbox="python")
        text = str(e.value) + " ".join(getattr(e.value, "problems", None) or [])
        assert where in text and "carterkit-files-" not in text and not any(d in text for d in made)
    assert made and not [d for d in made if os.path.exists(d)]          # every private folder is gone


def test_build_files_holds_the_folder_rules():
    lay = layout()
    lay["tabs"][0]["children"].append({"type": "gauge", "id": "g", "label": "G", "position": [1, 0]})
    with pytest.raises(ProjectError, match="layout:g: shows data but has nothing to show"):
        project.build_files({"carter.toml": MIN_TOML, "layout.json": json.dumps(lay)}, sandbox="python")


def test_build_files_needs_the_engine_by_default(monkeypatch):
    from carterkit import phone
    monkeypatch.delenv("CARTERKIT_MICROPYTHON", raising=False)
    monkeypatch.setattr(phone.shutil, "which", lambda name: None)
    with pytest.raises(ProjectError, match="no phone engine"):
        project.build_files(folder_files())


# -- folder_from_package (a package back into files) -------------------------------------------------------


HANDLER = os.path.join(os.path.dirname(__file__), "..", "examples", "start", "counter_handler.py")


def raw(path):
    with open(path, "rb") as fh:
        return fh.read()


def test_folder_from_package_is_unpack_in_memory(tmp_path):
    data = project.build_bytes(make_full(tmp_path), sandbox="python")
    files = project.folder_from_package(data)
    arc = tmp_path / "a.carter"
    arc.write_bytes(data)
    written, _ = project.unpack(str(arc), str(tmp_path / "u"), trust=True)
    assert sorted(files) == written
    for rel in written:
        v = files[rel]
        assert (v.encode("utf-8") if isinstance(v, str) else v) == raw(str(tmp_path / "u" / rel))
    assert isinstance(files["main.py"], str) and isinstance(files["carter.toml"], str)
    assert isinstance(files["assets/pic.png"], bytes) and isinstance(files["keyart/cover.png"], bytes)


def test_folder_from_package_builds_back_the_same_package(tmp_path):
    data = project.build_bytes(make_full(tmp_path), sandbox="python")
    assert project.build_files(project.folder_from_package(data), sandbox="python")["package"] == data


def test_folder_from_package_carter_toml_carries_the_manifest(tmp_path):
    doc = tomllib.loads(project.folder_from_package(project.build_bytes(make_full(tmp_path), sandbox="python"))["carter.toml"])
    assert doc["script"] == {"entry": "main.py", "fetch_hosts": ["api.example.com"], "wake": ["refresh"],
                             "store_kb": 64, "required": False}
    assert {k: doc["package"][k] for k in ("id", "name", "version", "author", "revision")} == {
        "id": "net.example.demo", "name": "Demo", "version": "1.0.0", "author": "Carter", "revision": 3}


def test_folder_from_package_reads_a_sealed_package(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    data = project.build_bytes(make_full(tmp_path), sandbox="python")
    assert project.folder_from_package(bundle.seal(data, Ed25519PrivateKey.generate())) == project.folder_from_package(data)


def test_folder_from_package_refuses_one_file_packages():
    pkg = project.build_source(open(HANDLER, encoding="utf-8").read(), sandbox="python")["package"]
    swapped = bundle.with_layout(pkg, {**json.loads(bundle.read_bundle(pkg)["layout"]), "id": "other"})  # as the cloud seals
    for p in (pkg, swapped):
        with pytest.raises(ProjectError, match="built from one Layout file"):
            project.folder_from_package(p)


def test_folder_from_package_refuses_what_carries_no_logic(tmp_path):
    sealed = os.path.join(os.path.dirname(__file__), "fixtures", "bundles", "python-sealed.carter")
    for p in (project.build_bytes(make(tmp_path), sandbox="python"), raw(sealed)):
        with pytest.raises(ProjectError, match="carries no layout logic"):
            project.folder_from_package(p)
    for p in (b"nope", b"", "a.carter", None):
        with pytest.raises(ProjectError, match="not a package"):
            project.folder_from_package(p)
    for s in (sec(**{"script/.hidden": b"x"}), sec(**{"script/layout.json": b"x"})):
        arc, _ = hostile(tmp_path, s)
        with pytest.raises(ProjectError):
            project.folder_from_package(raw(arc))


def test_folder_from_package_refuses_a_package_carrying_source(tmp_path):
    data = project.build_bytes(make_full(tmp_path), sandbox="python")
    entries, comment = bundle.read_zip(data)
    with_source = bundle.write_zip(list(entries) + [("source/layout.py", b"X = 1\n")])
    with pytest.raises(ProjectError, match="built from one Layout file|not a package"):
        project.folder_from_package(with_source)

