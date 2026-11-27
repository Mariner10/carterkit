"""carterkit.project: carter.toml + folder <-> .carter archive."""
import importlib.resources
import json
import os
import struct
import sys
import tomllib

import pytest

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
wake = ["push"]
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
    assert block["script"] == {"entry": "main.py", "fetchHosts": ["api.example.com"], "wake": ["push"],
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
    written = project.unpack(str(arc), dest)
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
    project.unpack(str(tmp_path / "w.carter"), dest)
    assert project.build_bytes(dest) == data


# -- layout sources --------------------------------------------------------------------------------------------------

def test_layout_py_prints_json(tmp_path):
    root = make(tmp_path, lay=False, files={"layout.py": "import json\nprint(json.dumps(%r))\n" % layout()})
    b = bundle.read_bundle(project.build_bytes(root))
    assert json.loads(b["layout"])["id"] == "demo"
    assert b["layout"].endswith(b"\n") and b'  "id"' in b["layout"]


def test_layout_py_failure_is_a_finding(tmp_path):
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
    assert any("ghost" in f["detail"] for f in errors(make(tmp_path, toml)))
    toml2 = MIN_TOML + '[[setup.questions]]\nid = "q"\nlabel = "Q"\nkind = "text"\nfills = "layout:nope.label"\n'
    assert errors(make(tmp_path / "b", toml2))


def test_gallery_cover_must_exist(tmp_path):
    assert any(f["where"] == "gallery.cover" for f in errors(make(tmp_path, MIN_TOML + '[gallery]\ncover = "c.png"\n')))


def test_stale_and_current_key_art(tmp_path):
    lay = json.dumps(layout())
    sha = bundle.sha256(lay.encode())
    rec = {"path": "keyart/phone-dark.png", "device": "phone", "scheme": "dark", "layoutSha256": sha}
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
    project.unpack(str(arc), str(out))
    assert project.build_bytes(str(out)) == data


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
