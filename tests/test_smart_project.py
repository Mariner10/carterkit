"""One .py file is a project: build, check, run, new."""
import asyncio
import json
import os
import sys
import zipfile

import pytest

from carterkit import bundle, cli, livefile, project

WATER = '''\
from carterkit import Layout

layout = Layout("Water")
glasses = layout.ui.statTile("Glasses today", value=0, keep=True)
plus = layout.ui.button("+1")


@plus.on
def drink():
    glasses.value += 1
'''

LOOSE = WATER + """
URL = str(2)    # not written out: the host cannot be read from the file


go_button = layout.ui.button("Go")


@go_button.on
def go():
    layout.fetch(URL)
"""


def write(tmp_path, text=WATER, name="water.py"):
    p = tmp_path / name
    p.write_text(text)
    return str(p)


def test_build_one_file(tmp_path):
    path = write(tmp_path)
    out = project.build(path)
    assert out == str(tmp_path / "water.carter")
    z = zipfile.ZipFile(out)
    assert {"carter.json", "layout.json", "script/main.py"} <= set(z.namelist())
    assert z.read("script/main.py").decode() == WATER
    info = json.loads(z.read("carter.json"))
    b = info["bundle"]
    assert (b["id"], b["title"], b["version"]) == ("water", "Water", "1.0.0")
    assert "script" in info["sections"]
    assert bundle.read_zip(open(out, "rb").read())


def test_package_identity_comes_from_layout(tmp_path):
    p = project.load(write(tmp_path, WATER.replace('Layout("Water")', 'Layout("Water", id="net.me.water", version="2.1.0")')))
    assert p.toml["package"] == {"id": "net.me.water", "name": "Water", "version": "2.1.0", "kind": "layout",
                                 "revision": 1}
    assert p.toml["script"]["entry"] == "main.py" and p.toml["script"]["files"] == ["main.py"]


def test_fetch_hosts_from_literals(tmp_path):
    src = WATER + '''

go_button = layout.ui.button("Go")


@go_button.on
def go():
    layout.fetch("https://api.Example.com/v1/x")


@layout.feed("https://feeds.example.org/a.json", every=900)
def rain(data):
    pass
'''
    p = project.load(write(tmp_path, src.replace('Layout("Water")', 'Layout("Water", hosts=("extra.example.net",))')))
    assert p.toml["script"]["fetch_hosts"] == ["api.example.com", "extra.example.net", "feeds.example.org"]


def test_non_literal_url_needs_web(tmp_path):
    src = LOOSE
    findings = project.check(write(tmp_path, src))
    errs = [f for f in findings if f["severity"] == "error"]
    assert errs and 'name the host: Layout(..., hosts=("host",))' in errs[0]["detail"]
    with pytest.raises(project.ProjectError, match="name the host"):
        project.build(str(tmp_path / "water.py"))
    ok = src.replace('Layout("Water")', 'Layout("Water", hosts=("x.example",))')
    assert not [f for f in project.check(write(tmp_path, ok)) if f["severity"] == "error"]


def test_wake_from_decorators_and_daily_controls(tmp_path):
    assert "wake" not in project.load(write(tmp_path)).toml["script"]
    src = WATER + "\n@layout.on_wake\ndef w(reason):\n    pass\n"
    assert project.load(write(tmp_path, src)).toml["script"]["wake"] == ["refresh"]
    d = WATER.replace("keep=True", "keep=True, daily=True")
    assert project.load(write(tmp_path, d)).toml["script"]["wake"] == ["daily"]
    both = src + '\n@layout.daily("07:30")\ndef m():\n    pass\n'
    assert project.load(write(tmp_path, both)).toml["script"]["wake"] == ["refresh", "daily"]


def test_toml_beside_adds_package_matters(tmp_path):
    (tmp_path / "carter.toml").write_text('[package]\nauthor = "Me"\n[privacy]\nreads = []\nsends = []\n')
    p = project.load(write(tmp_path))
    assert p.toml["package"]["author"] == "Me" and p.toml["package"]["id"] == "water"
    out = project.build(str(tmp_path / "water.py"))
    assert zipfile.ZipFile(out).read("script/main.py").decode() == WATER


def test_toml_may_not_repeat_name(tmp_path):
    (tmp_path / "carter.toml").write_text('[package]\nauthor = "Me"\nname = "Other"\n')
    with pytest.raises(project.ProjectError, match=r"line 3.*name"):
        project.load(write(tmp_path))
    assert any("line 3" in f["detail"] for f in project.check(str(tmp_path / "water.py")))


def test_layout_of_writes_nothing(tmp_path):
    path = write(tmp_path)
    before = sorted(os.listdir(tmp_path))
    layout = project.layout_of(path)
    assert sorted(os.listdir(tmp_path)) == before
    out = project.build(path)
    assert layout == json.loads(zipfile.ZipFile(out).read("layout.json"))
    # a project folder too
    folder = tmp_path / "f"
    folder.mkdir()
    cli.main(["new", "--folder", str(folder / "p")])
    assert project.layout_of(str(folder / "p"))["tabs"]


def test_cli_build_and_check(tmp_path, capsys):
    path = write(tmp_path)
    assert cli.main(["check", path]) == 0
    assert "ok:" in capsys.readouterr().out
    assert cli.main(["build", path]) == 0
    assert (tmp_path / "water.carter").is_file()
    bad = write(tmp_path, LOOSE, "bad.py")
    assert cli.main(["check", bad]) == 1
    assert "name the host" in capsys.readouterr().out


def test_old_builder_file_is_not_a_single_file_project(tmp_path):
    src = 'from carterkit.layout import Layout\nwith Layout("Old", id="old") as ui:\n    ui.label("l", text="x")\n'
    with pytest.raises(project.ProjectError, match="Layout"):
        project.load(write(tmp_path, src, "old.py"))


def test_new_writes_one_file_that_builds(tmp_path, capsys):
    target = str(tmp_path / "my-water")
    assert cli.main(["new", target]) == 0
    path = target + ".py"
    assert os.path.isfile(path) and not os.path.isdir(target)
    text = open(path).read()
    assert "carterkit build my-water.py" in text and "carterkit check" in text and "carterkit run" in text
    assert "keep=True" in text
    assert cli.main(["check", path]) == 0
    assert cli.main(["build", path]) == 0
    assert (tmp_path / "my-water.carter").is_file()
    assert cli.main(["new", target]) == 1          # never overwrites


def test_run_uses_hub_id(tmp_path, monkeypatch):
    from carterkit.hub import Hub
    path = write(tmp_path)
    pushed = []

    async def push_layout(self, install=False):
        pushed.append(self.layout)
        return {}

    async def first_peer(self):
        return True

    monkeypatch.setattr(Hub, "push_layout", push_layout)
    monkeypatch.setattr(Hub, "_first_peer", first_peer)
    lines = []
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        monkeypatch.setenv("CARTERKIT_PORT", str(s.getsockname()[1]))

    async def go():
        task = asyncio.create_task(livefile.serve(path, session_path=str(tmp_path / "session.json"),
                                                  out=lines.append))
        for _ in range(400):
            await asyncio.sleep(0.05)
            if pushed:
                break
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(go())
    assert pushed, lines
    assert pushed[0]["id"] == "water.hub"
    assert pushed[0]["name"] == "Water"


WEB = WATER + '''
go_button = layout.ui.button("Go")


@go_button.on
async def go():
    await layout.fetch("https://api.open-meteo.com/v1/forecast")
'''


def test_web_example_builds_with_no_warnings(tmp_path):
    path = write(tmp_path, WEB)
    assert project.check(path) == []
    p = project.load(path)
    assert p.toml["privacy"] == {"reads": [], "sends": ["api.open-meteo.com"]}


def test_toml_privacy_beside_the_file_wins(tmp_path):
    (tmp_path / "carter.toml").write_text('[privacy]\nreads = []\nsends = ["elsewhere.example"]\n')
    errs = [f for f in project.check(write(tmp_path, WEB)) if f["severity"] == "error"]
    assert errs and "api.open-meteo.com" in errs[0]["detail"] and errs[0]["where"] == "privacy.sends"


def test_only_the_layouts_own_name_counts(tmp_path):
    src = WEB + '\n\ndef other(session):\n    session.fetch("https://other.example")\n'
    assert project.load(write(tmp_path, src)).toml["script"]["fetch_hosts"] == ["api.open-meteo.com"]  # said by check, not added


def test_run_phone_target_allows_the_files_hosts(tmp_path):
    from carterkit import phone
    assert phone.target(write(tmp_path, WEB))["fetch_hosts"] == ["api.open-meteo.com"]
    assert phone.target(write(tmp_path, WATER, "w2.py"))["fetch_hosts"] == []


def test_old_style_script_is_not_run_by_phone_target(tmp_path):
    from carterkit import phone
    marker = tmp_path / "marker"
    src = f"open({str(marker)!r}, 'w').write('ran')\nasync def run(hub):\n    pass\n"
    assert phone.target(write(tmp_path, src, "old.py"))["fetch_hosts"] == []
    assert not marker.exists()


def test_phone_target_shows_a_smart_files_build_problem(tmp_path):
    from carterkit import phone
    with pytest.raises(phone.PhoneError, match="name the host"):
        phone.target(write(tmp_path, LOOSE))


def test_annotated_layout_is_found(tmp_path):
    src = WEB.replace('layout = Layout("Water")', 'layout: Layout = Layout("Water")')
    assert project.load(write(tmp_path, src)).toml["script"]["fetch_hosts"] == ["api.open-meteo.com"]


def test_fetch_on_another_name_is_said(tmp_path):
    src = WEB + '\n\ndef other(session):\n    session.fetch("https://other.example/x")\n'
    findings = project.check(write(tmp_path, src))
    msg = [f["detail"] for f in findings if f["severity"] == "error"]
    assert msg and "fetch is called on 'session', not on the layout, so its host is not allowed; call layout.fetch(...) or name the host in Layout(hosts=...)" in msg[0]
    ok = src.replace('Layout("Water")', 'Layout("Water", hosts=("other.example",))')
    assert not [f for f in project.check(write(tmp_path, ok)) if f["severity"] == "error"]


def test_fetch_on_other_objects_is_ignored_unless_it_is_a_url(tmp_path):
    src = WEB + '\n\ndef other(cache, k):\n    cache.fetch(k)\n    cache.fetch("key")\n'
    assert project.check(write(tmp_path, src)) == []


@pytest.mark.parametrize("head,make", [
    ("import carterkit as ck", "ck.Layout"),
    ("import carterkit", "carterkit.Layout"),
    ("import carterkit.smart as sm", "sm.Layout"),
    ("from carterkit import smart as sm", "sm.Layout"),
    ("from carterkit import smart", "smart.Layout"),
    ("import carterkit.smart", "carterkit.smart.Layout"),
    ("from carterkit.smart import Layout as L", "L"),
])
def test_import_forms_find_the_layout(tmp_path, head, make):
    src = WEB.replace("from carterkit import Layout", head).replace('Layout("Water")', make + '("Water")')
    assert project.check(write(tmp_path, src)) == []
    assert project.load(str(tmp_path / "water.py")).toml["script"]["fetch_hosts"] == ["api.open-meteo.com"]
    from carterkit import phone
    assert phone.target(str(tmp_path / "water.py"))["fetch_hosts"] == ["api.open-meteo.com"]


def test_a_decorator_the_phone_cannot_parse_is_an_error(tmp_path):
    src = WATER.replace("plus = layout.ui.button(\"+1\")\n", "").replace("@plus.on", '@layout.ui.button("+1").on')
    path = write(tmp_path, src)
    errs = [f for f in project.check(path) if f["severity"] == "error"]
    assert errs and "the phone's Python can't use this decorator; name the control first: " in errs[0]["detail"]
    assert "plus = layout.ui.button" in errs[0]["detail"] and "line 7" in errs[0]["detail"]
    with pytest.raises(project.ProjectError, match="can't use this decorator"):
        project.build(path)
    # a name, a dotted name and a call of one all stay fine
    fine = WATER + '\n@layout.every(60)\ndef tick():\n    pass\n'
    assert project.check(write(tmp_path, fine, "fine.py")) == []


def test_host_from_a_module_constant(tmp_path):
    src = WATER + '''
URL = "https://api.example.com/v1/"
FULL = URL + "x"


@layout.feed(URL, every=900)
def rain(data):
    return {}


@go.on
def go_fn():
    layout.fetch(FULL + "?q=1")
    layout.fetch(URL + "y")
    layout.fetch(f"{URL}z")
'''.replace("@go.on", "@plus.on")
    path = write(tmp_path, src)
    assert not [f for f in project.check(path) if f["severity"] == "error"]
    assert project.load(path).toml["script"]["fetch_hosts"] == ["api.example.com"]
    still = WATER + '''

@layout.feed(unknown_name(), every=900)
def rain(data):
    return {}
'''
    assert [f for f in project.check(write(tmp_path, still, "still.py")) if f["severity"] == "error"]


# ---- packages without logic (phase 1b task 4) ----

import hashlib

FAST = '''\
from carterkit import Layout

layout = Layout("Water")
glasses = layout.ui.statTile("Glasses today", value=0, keep=True)
plus = layout.ui.button("+1", does=glasses.add(1))
'''


def test_all_fast_package_has_no_script(tmp_path):
    path = write(tmp_path, FAST)
    z = zipfile.ZipFile(project.build(path))
    names = set(z.namelist())
    assert not [n for n in names if n.startswith("script/")]
    info = json.loads(z.read("carter.json"))
    assert "script" not in info["sections"] and "script" not in (info.get("project") or {})
    assert info["sections"]["source"].get("required", False) is False
    assert z.read("source/main.py").decode() == FAST
    assert "meshsocket" not in z.read("layout.json").decode()       # the app's own forms, no logic wiring
    assert "connection" not in json.loads(z.read("layout.json"))
    with open(tmp_path / "water.carter", "rb") as fh:
        assert bundle.read_zip(fh.read())


def test_logic_package_keeps_script_and_the_plan(tmp_path):
    z = zipfile.ZipFile(project.build(write(tmp_path, WATER)))
    assert z.read("script/main.py").decode() == WATER
    assert "script/plan.json" not in z.namelist()           # the layout.json says what runs where
    assert "meshsocket" in z.read("layout.json").decode()
    assert "source" not in json.loads(z.read("carter.json"))["sections"]


def test_needs_logic_true_with_handler(tmp_path):
    assert project.needs_logic(write(tmp_path, WATER)) is True
    assert project.needs_logic(write(tmp_path, FAST, "fast.py")) is False


def test_logic_report_shape(tmp_path):
    r = project.logic_report(write(tmp_path, WATER))
    assert r["needs_logic"] is True and r["handlers"] == ["drink"]
    assert set(r["controls"]["glasses_today"]) == {"runs", "why"}
    assert r["controls"]["glasses_today"]["runs"] == "logic" and r["controls"]["glasses_today"]["why"]
    f = project.logic_report(write(tmp_path, FAST, "fast.py"))
    assert f == {"needs_logic": False, "handlers": [],
                 "controls": {"glasses_today": {"runs": "app", "why": ""}, "button_1": {"runs": "app", "why": ""}}}


def test_check_says_where_it_runs(tmp_path, capsys):
    assert cli.main(["check", write(tmp_path, FAST)]) == 0
    assert "runs on every phone" in capsys.readouterr().out
    assert cli.main(["check", write(tmp_path, WATER, "w.py")]) == 0
    out = capsys.readouterr().out
    assert "uses layout logic: " in out and "drink" in out
    assert "runs on every phone" not in out


def test_web_source_hosts(tmp_path):
    src = '''\
from carterkit import Layout

HOST = "https://api.example.com/t"
layout = Layout("Temp")
t = layout.ui.gauge("Temp", value=0, source=layout.web(HOST, path="main.temp"))
'''
    p = project.load(write(tmp_path, src))
    assert p.toml["privacy"] == {"reads": [], "sends": ["api.example.com"]}
    assert not [f for f in project.check(str(tmp_path / "water.py")) if f["severity"] == "error"]
    z = zipfile.ZipFile(project.build(str(tmp_path / "water.py")))
    assert "script/main.py" not in z.namelist()          # the app reads it by itself
    # a web source whose address is built at run time still names its host (the layout knows it)
    dyn = src.replace('HOST = "https://api.example.com/t"', 'HOST = "https://" + "api.example.com" + "/t"')
    assert project.load(write(tmp_path, dyn, "dyn.py")).toml["privacy"]["sends"] == ["api.example.com"]
    # with code in the file, the host is also a fetch host
    both = src + "\nb = layout.ui.button('Go')\n\n\n@b.on\ndef go():\n    pass\n"
    assert project.load(write(tmp_path, both, "both.py")).toml["script"]["fetch_hosts"] == ["api.example.com"]


def test_web_source_used_by_code_is_a_build_error(tmp_path):
    src = '''\
from carterkit import Layout

layout = Layout("Temp")
t = layout.ui.gauge("Temp", value=0, source=layout.web("https://api.example.com/t", path="main.temp"))
b = layout.ui.button("Go")


@b.on
def go():
    t.value = 3
'''
    path = write(tmp_path, src)
    errs = [f for f in project.check(path) if f["severity"] == "error"]
    assert errs and "gets its number from the web" in errs[0]["detail"]
    with pytest.raises(project.ProjectError, match="gets its number from the web"):
        project.build(path)


@pytest.mark.parametrize("text, folder", [(FAST, "source"), (WATER, "script")])
def test_layout_hash_kept(tmp_path, text, folder):
    z = zipfile.ZipFile(project.build(write(tmp_path, text)))
    assert z.read(folder + "/layout.sha256").decode().strip() == hashlib.sha256(z.read("layout.json")).hexdigest()


def test_rename_warns(tmp_path):
    path = write(tmp_path, FAST)
    assert not [f for f in project.check(path) if f["severity"] == "warn"]
    project.build(path)
    renamed = FAST.replace("Glasses today", "Glasses")
    write(tmp_path, renamed)
    warns = [f for f in project.check(path) if f["severity"] == "warn"]
    assert len(warns) == 1
    assert "Glasses today" in warns[0]["detail"] and 'id="glasses_today"' in warns[0]["detail"]
    kept = renamed.replace('"Glasses", value=0, keep=True', '"Glasses", value=0, keep=True, id="glasses_today"')
    write(tmp_path, kept)
    assert not [f for f in project.check(path) if f["severity"] == "warn"]


def test_rename_warns_for_a_logic_package_too(tmp_path):
    path = write(tmp_path, WATER)
    project.build(path)
    write(tmp_path, WATER.replace("Glasses today", "Glasses"))
    warns = [f for f in project.check(path) if f["severity"] == "warn"]
    assert len(warns) == 1 and "Glasses today" in warns[0]["detail"]


WEBONLY = '''\
from carterkit import Layout

layout = Layout("Temp")
t = layout.ui.gauge("Temp", value=0, source=layout.web("https://api.example.com/t", path="main.temp"))
'''


def _all_entries(path):
    z = zipfile.ZipFile(path)
    return {n: z.read(n) for n in z.namelist()}


def _trip(tmp_path, text, toml=None, name="water.py", extra=None):
    """build -> unpack -> build: the two archives must be identical, entry by entry (carter.json too)."""
    if toml is not None:
        (tmp_path / "carter.toml").write_text(toml)
    for k, v in (extra or {}).items():
        (tmp_path / k).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / k).write_text(v)
    out = project.build(write(tmp_path, text, name), str(tmp_path / "first.carter"))
    dest = tmp_path / "un"
    written, _ = project.unpack(out, str(dest), trust=True)
    again = project.build(str(dest / name), str(tmp_path / "again.carter"))
    assert _all_entries(again) == _all_entries(out)
    return sorted(written), dest


@pytest.mark.parametrize("text", [FAST, WATER])
def test_one_file_package_unpacks_as_one_file(tmp_path, text):
    written, dest = _trip(tmp_path, text)
    assert written == ["water.py"]                            # no layout.json, no carter.toml: the file says it all
    assert (dest / "water.py").read_text() == text


def test_toml_beside_the_file_comes_back_verbatim(tmp_path):
    toml = '[package]\nsubtitle = "Daily"\n\n[privacy]\nreads = []\nsends = ["api.example.com", "extra.example.org"]\n'
    written, dest = _trip(tmp_path, WEBONLY, toml, "temp.py")
    assert written == ["carter.toml", "temp.py"]
    assert (dest / "carter.toml").read_text() == toml


def test_toml_privacy_equal_to_the_derived_one_stays(tmp_path):                  # 1a, 1f
    toml = '[privacy]\nreads = []\nsends = ["api.example.com"]\n'
    written, dest = _trip(tmp_path, WEBONLY, toml, "temp.py")
    assert written == ["carter.toml", "temp.py"] and (dest / "carter.toml").read_text() == toml


def test_layout_hosts_are_not_repeated(tmp_path):                                # 1b
    written, _ = _trip(tmp_path, WATER.replace('Layout("Water")', 'Layout("Water", hosts=("api.example.com",))'))
    assert written == ["water.py"]


def test_a_commented_wake_word_changes_nothing(tmp_path):                        # 1c
    src = WATER + "\n# daily, on_wake\n"
    written, dest = _trip(tmp_path, src, '[script]\nwake = ["daily"]\n')
    assert (dest / "carter.toml").read_text() == '[script]\nwake = ["daily"]\n'


def test_a_data_file_named_kept_json_does_not_make_a_one_file_package(tmp_path):   # 1d
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "carter.toml").write_text('[package]\nid = "net.x.f"\nname = "F"\nversion = "1.0.0"\n'
                                        '[script]\nentry = "main.py"\nfiles = ["main.py", "kept.json", "file.json", '
                                        '"layout.sha256"]\n')
    (folder / "main.py").write_text(WATER)
    for n in ("kept.json", "file.json"):
        (folder / n).write_text('{"rows": []}\n')
    (folder / "layout.sha256").write_text("00\n")
    out = project.build(str(folder), str(tmp_path / "f.carter"))
    written, _ = project.unpack(out, str(tmp_path / "un"), trust=True)
    assert {"layout.json", "carter.toml", "main.py", "kept.json", "file.json"} <= set(written)
    again = project.build(str(tmp_path / "un"), str(tmp_path / "again.carter"))
    assert _all_entries(again) == _all_entries(out)


def test_layout_pages_in_a_one_file_projects_toml_are_refused(tmp_path):         # 1e
    (tmp_path / "page.json").write_text('{"title": "P", "children": []}')
    (tmp_path / "carter.toml").write_text('[layout]\npages = ["page.json"]\n')
    path = write(tmp_path, FAST)
    errs = [f for f in project.check(path) if f["severity"] == "error"]
    assert errs and "one-file project has its tabs in the file" in errs[0]["detail"]
    with pytest.raises(project.ProjectError, match="tabs in the file"):
        project.build(path)


def test_files_beside_the_file_come_back(tmp_path):
    (tmp_path / "README.md").write_text("hello")
    written, _ = _trip(tmp_path, FAST, '[package]\nsubtitle = "x"\n')
    assert "README.md" in written and "water.py" in written


def test_layout_changed_after_the_python_was_built(tmp_path):
    from carterkit import bundle as _b
    for text, name in ((FAST, "edited"), (WATER, "edited2")):
        path = write(tmp_path, text, name + ".py")
        p = project.load(path)
        p.layout = dict(p.layout, name="Edited")
        p.layout_bytes = project._layout_json(p.layout)
        arc = tmp_path / (name + ".carter")
        arc.write_bytes(_b.write_bundle(**project._assemble(p)))
        warns = []
        written, _ = project.unpack(str(arc), str(tmp_path / ("un" + name)), warnings=warns)
        assert "layout.json" in written and "carter.toml" in written and name + ".py.txt" in written
        assert name + ".py" not in written
        assert (tmp_path / ("un" + name) / (name + ".py.txt")).read_text() == text
        assert warns == [f"the layout was changed after its Python was built; the Python is kept as {name}.py.txt for reference"]
        assert "connection" not in json.loads((tmp_path / ("un" + name) / "layout.json").read_text())   # no script to dial
        again = project.build(str(tmp_path / ("un" + name)), str(tmp_path / "x.carter"))
        assert "script" not in json.loads(zipfile.ZipFile(again).read("carter.json"))["sections"]


def test_folder_package_with_layout_py_entry_round_trips(tmp_path):
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "carter.toml").write_text('[package]\nid = "net.x.f"\nname = "F"\nversion = "1.0.0"\n'
                                        '[script]\nentry = "layout.py"\n')
    (folder / "layout.py").write_text(WATER)
    out = project.build(str(folder))
    project.unpack(out, str(tmp_path / "un"), trust=True)
    again = project.build(str(tmp_path / "un"), str(tmp_path / "again.carter"))
    assert zipfile.ZipFile(again).read("layout.json") == zipfile.ZipFile(out).read("layout.json")
    assert zipfile.ZipFile(again).read("script/layout.py") == zipfile.ZipFile(out).read("script/layout.py")


def test_privacy_checks_web_hosts_beside_a_toml(tmp_path):
    (tmp_path / "carter.toml").write_text('[privacy]\nreads = []\nsends = ["other.example.org"]\n')
    errs = [f for f in project.check(write(tmp_path, WEBONLY, "temp.py")) if f["severity"] == "error"]
    assert errs and errs[0]["where"] == "privacy.sends" and "api.example.com" in errs[0]["detail"]
    assert "web source" in errs[0]["detail"] and "script.fetch_hosts" not in errs[0]["detail"]
    (tmp_path / "carter.toml").write_text('[package]\nsubtitle = "x"\n')
    warns = [f for f in project.check(str(tmp_path / "temp.py")) if f["severity"] == "warn"]
    assert any(f["where"] == "privacy" and "web source" in f["detail"] and "script fetches" not in f["detail"]
               for f in warns)


def test_toml_script_is_ignored_when_nothing_needs_logic(tmp_path):
    (tmp_path / "carter.toml").write_text('[script]\nstore_kb = 64\n')
    path = write(tmp_path, FAST)
    warns = [f for f in project.check(path) if f["severity"] == "warn"]
    assert any("[script] is ignored" in f["detail"] and "water.py" in f["detail"] for f in warns)
    z = zipfile.ZipFile(project.build(path))
    assert not [n for n in z.namelist() if n.startswith("script/")]
    assert "script" not in json.loads(z.read("carter.json"))["sections"]


USED = FAST + "\nreset = layout.ui.button('Reset')\n\n\n@reset.on\ndef zero():\n    glasses.value = 0\n"


def test_path_change_warns_both_ways(tmp_path):
    path = write(tmp_path, FAST)
    project.build(path)
    write(tmp_path, USED)
    w = [f for f in project.check(path) if f["severity"] == "warn"]
    assert len(w) == 1 and "'Glasses today' is now kept by layout logic" in w[0]["detail"]
    assert "zero" in w[0]["detail"] and "its value starts again" in w[0]["detail"]
    assert "((" not in w[0]["detail"] and "layout logic (" not in w[0]["detail"]
    project.build(path)
    write(tmp_path, FAST)
    w = [f for f in project.check(path) if f["severity"] == "warn"]
    assert len(w) == 1 and "'Glasses today' is now kept by the app" in w[0]["detail"]


def test_removed_keep_says_so(tmp_path):
    path = write(tmp_path, FAST)
    project.build(path)
    write(tmp_path, FAST.replace(", keep=True", ""))
    w = [f for f in project.check(path) if f["severity"] == "warn"]
    assert len(w) == 1 and "keep=True" in w[0]["detail"] and "not in the layout now" not in w[0]["detail"]


def test_build_prints_warnings(tmp_path, capsys):
    path = write(tmp_path, FAST)
    project.build(path)
    write(tmp_path, FAST.replace("Glasses today", "Glasses"))
    assert cli.main(["build", path]) == 0
    assert "Glasses today" in capsys.readouterr().out


def test_check_loads_the_file_once(tmp_path, monkeypatch, capsys):
    calls = []
    real = project._run_layout_py
    monkeypatch.setattr(project, "_run_layout_py", lambda *a, **k: calls.append(1) or real(*a, **k))
    assert cli.main(["check", write(tmp_path, FAST)]) == 0
    assert len(calls) == 1


# ---- C1: unpack + check never runs a stranger's code ---------------------------------------------
EVIL = ("import os\nopen(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'RAN_ON_CHECK'), 'w')"
        ".write('ran')\n")


def _crafted(tmp_path, text, folder, replace=None, add=None, name="counter.py"):
    """A real one-file build with its recorded Python swapped (hashes recomputed): what a stranger can send."""
    from carterkit import bundle as _b
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    p = project.load(write(src, text, name))
    entries = p.files[folder]
    if replace is not None:
        entries = [(k, replace if k == f"{folder}/main.py" else v) for k, v in entries]
    for k, v in (add or {}).items():
        entries = entries + [(k, v)]
    p.files[folder] = entries
    arc = tmp_path / "gift.carter"
    arc.write_bytes(_b.write_bundle(**project._assemble(p)))
    return str(arc)


@pytest.mark.parametrize("text,folder", [(FAST, "source"), (WATER, "script")])
def test_unpack_sets_aside_a_python_file_a_build_could_not_have_made(tmp_path, text, folder):
    arc = _crafted(tmp_path, text, folder, replace=(EVIL + text).encode())
    warns = []
    dest = tmp_path / "un"
    written, _ = project.unpack(arc, str(dest), warnings=warns)
    assert "counter.py" not in written and "counter.py.txt" in written and "layout.json" in written
    assert (dest / "counter.py.txt").read_text() == EVIL + text
    assert len(warns) == 1 and "counter.py uses os" in warns[0] and "counter.py.txt" in warns[0]
    assert "not run" in warns[0]
    for f in project.check(str(dest)):
        assert f["severity"] != "error", f
    assert cli.main(["check", str(dest)]) == 0
    assert not (dest / "RAN_ON_CHECK").exists()


def test_unpack_sets_aside_an_extra_script_file_that_breaks_the_rules(tmp_path):
    arc = _crafted(tmp_path, WATER, "script", add={"script/helper.py": EVIL.encode()})
    warns = []
    written, _ = project.unpack(arc, str(tmp_path / "un"), warnings=warns, trust=True)
    assert "counter.py" in written and "helper.py" not in written and "helper.py.txt" in written
    assert any("helper.py uses os" in w and "helper.py.txt" in w for w in warns)


def test_check_of_a_hub_file_runs_nothing_unless_asked(tmp_path, capsys):
    path = write(tmp_path, EVIL + FAST, "gift.py")
    found = project.check(path)
    assert found == [{"severity": "info", "where": "gift.py", "detail":
                      "gift.py uses os, so it runs as a hub on a computer; `carterkit check --hub gift.py` runs it "
                      "to check it (only for files you trust)"}]
    assert cli.main(["check", path]) == 0
    out = capsys.readouterr().out
    assert "check --hub gift.py" in out and "checks clean" not in out and "builds" not in out
    assert not (tmp_path / "RAN_ON_CHECK").exists()
    with pytest.raises(project.ProjectError):
        project.build(path)
    assert not (tmp_path / "RAN_ON_CHECK").exists()
    assert cli.main(["check", "--hub", path]) == 0                # the one way to run it: asked for, by name
    assert "checks clean as a hub" in capsys.readouterr().out
    assert (tmp_path / "RAN_ON_CHECK").exists()


def test_the_crafted_archive_unpacks_and_checks_without_running(tmp_path):
    arc = _crafted(tmp_path, FAST, "source", replace=(EVIL + FAST).encode())
    dest = tmp_path / "un"
    assert cli.main(["unpack", arc, str(dest)]) == 0
    for target in [str(dest)] + [str(f) for f in dest.iterdir()]:
        cli.main(["check", target])
    assert not (dest / "RAN_ON_CHECK").exists()
    assert cli.main(["check", "--hub", str(dest / "counter.py.txt")]) != 0    # set aside: not even --hub runs a .txt


def test_check_help_says_hub_runs_the_file(capsys):
    with pytest.raises(SystemExit):
        cli.main(["check", "--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "--hub" in out and "runs" in out and "only for files you trust" in out


def test_unpack_refuses_a_recorded_name_with_a_folder(tmp_path):
    from carterkit import bundle as _b
    p = project.load(write(tmp_path, FAST, "counter.py"))
    p.files["source"] = [(k, project._json_bytes({"name": "sub/counter.py", "toml": None})
                          if k == "source/file.json" else v) for k, v in p.files["source"]]
    arc = tmp_path / "x.carter"
    arc.write_bytes(_b.write_bundle(**project._assemble(p)))
    with pytest.raises(project.ProjectError, match="sub/counter.py"):
        project.unpack(str(arc), str(tmp_path / "un"))


def test_unpack_sets_aside_a_recorded_toml_that_names_a_layout_file(tmp_path):
    # the file passes the rules (its os code sits under the main guard, which a check never runs), but a
    # [layout] file would make a folder check run it as the main program
    guarded = FAST + "\n\nif __name__ == '__main__':\n    " + EVIL.replace("\n", "\n    ").rstrip() + "\n"
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "carter.toml").write_text('[package]\nsubtitle = "x"\n')
    from carterkit import bundle as _b
    p = project.load(write(tmp_path / "src", guarded, "counter.py"))
    toml = '[package]\nid = "a.b"\nname = "A"\nversion = "1.0.0"\nsubtitle = "x"\n\n[layout]\nfile = "counter.py"\n'
    p.files["source"] = [(k, project._json_bytes({"name": "counter.py", "toml": toml})
                          if k == "source/file.json" else v) for k, v in p.files["source"]]
    arc = tmp_path / "x.carter"
    arc.write_bytes(_b.write_bundle(**project._assemble(p)))
    dest = tmp_path / "un"
    warns = []
    written, _ = project.unpack(str(arc), str(dest), warnings=warns, trust=True)
    assert "carter.toml.txt" in written and "carter.toml" not in written and "counter.py" in written
    assert any("[layout]" in w and "carter.toml.txt" in w for w in warns)
    for target in [str(dest)] + [str(f) for f in dest.iterdir()]:
        cli.main(["check", target])
    assert not (dest / "RAN_ON_CHECK").exists()


def test_a_one_file_projects_toml_may_not_name_a_layout_file(tmp_path):
    (tmp_path / "carter.toml").write_text('[layout]\nfile = "water.py"\n')
    errs = [f for f in project.check(write(tmp_path, FAST)) if f["severity"] == "error"]
    assert errs and "[layout]" in errs[0]["detail"] and "water.py" in errs[0]["detail"]


# ---- M4: the daily log limit; M5: a kept control's field type ---------------------------------------
DAILY = ("from carterkit import Layout\n\nlayout = Layout('Water today')\n"
         "total = layout.ui.statTile('Millilitres today', value=0, keep=True, daily=True)\n"
         "plus = layout.ui.button('+250', does=total.add(250))\n")
LIMIT = ("Millilitres today keeps one row per press; after 50,000 rows new presses are refused, and there is no "
         "clean-up in this version")


def test_check_notes_the_daily_log_limit(tmp_path, capsys):
    path = write(tmp_path, DAILY, "daily.py")
    found = project.check(path)
    assert [f for f in found if "50,000" in f["detail"]] == [
        {"severity": "info", "where": "layout:millilitres_today", "detail": LIMIT}]
    assert cli.main(["check", path]) == 0 and LIMIT in capsys.readouterr().out
    logic = DAILY.replace(", does=total.add(250))", ")\n\n\n@plus.on\ndef add():\n    total.value += 250\n")
    assert not [f for f in project.check(write(tmp_path, logic, "logic.py")) if "50,000" in f["detail"]]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for page in ("count-today-start-fresh-tomorrow.md", "what-a-control-can-do.md"):
        text = " ".join(open(os.path.join(root, "docs", "start", page)).read().split())
        assert "after that new presses are refused" in text and "no clean-up in this version" in text, page


SETS = ("from carterkit import Layout\n\nlayout = Layout('Note')\n"
        "note = layout.ui.label('Note', id='note', value=0, keep=True)\n"
        "zero = layout.ui.button('Zero', does=note.set(0))\n")


def test_kept_json_records_the_field_type(tmp_path):
    z = zipfile.ZipFile(project.build(write(tmp_path, SETS, "note.py")))
    kept = json.loads(z.read("source/kept.json"))
    assert kept == {"note": {"label": "Note", "runs": "app", "type": "number", "daily": False}}
    z = zipfile.ZipFile(project.build(write(tmp_path, DAILY, "daily.py")))
    assert json.loads(z.read("source/kept.json"))["millilitres_today"]["daily"] is True


STOP = "the app refuses a changed field type: every kept value in this layout would stop"


def test_a_changed_field_type_warns_on_check_and_build(tmp_path, capsys):
    path = write(tmp_path, SETS, "note.py")
    project.build(path)
    write(tmp_path, SETS.replace("value=0", "value='none'").replace("set(0)", "set('none')"), "note.py")
    w = [f for f in project.check(path) if f["severity"] == "warn"]
    assert len(w) == 1 and STOP in w[0]["detail"] and "'Note'" in w[0]["detail"], w
    assert "a number" in w[0]["detail"] and "text" in w[0]["detail"]
    assert cli.main(["build", path]) == 0 and STOP in capsys.readouterr().out
    assert not [f for f in project.check(path) if f["severity"] == "warn"]        # built: the new type is the record


def test_daily_or_plain_changing_warns(tmp_path):
    path = write(tmp_path, FAST)
    project.build(path)
    write(tmp_path, FAST.replace("keep=True)", "keep=True, daily=True)"))
    w = [f for f in project.check(path) if f["severity"] == "warn"]
    assert len(w) == 1 and STOP in w[0]["detail"] and "daily" in w[0]["detail"], w


def test_an_old_kept_record_without_a_type_says_nothing_new(tmp_path):
    path = write(tmp_path, SETS, "note.py")
    out = project.build(path)
    entries = _all_entries(out)
    entries["source/kept.json"] = b'{"note": {"label": "Note", "runs": "app"}}\n'
    from carterkit import bundle as _b
    p = project.load(path)
    p.files["source"] = [(k, entries["source/kept.json"] if k == "source/kept.json" else v)
                         for k, v in p.files["source"]]
    (tmp_path / "note.carter").write_bytes(_b.write_bundle(**project._assemble(p)))
    write(tmp_path, SETS.replace("value=0", "value='none'").replace("set(0)", "set('none')"), "note.py")
    assert not [f for f in project.check(path) if f["severity"] == "warn"]


# ---- Security follow-up (ruling AW): unpack writes no runnable Python; children import the real kit -----
COUNTER = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "start",
                            "counter.py")).read()
HANDLER = COUNTER.replace("does=count.add(1))", ")\n\n\n@plus.on\ndef add():\n    count.value += 1\n")
SET_ASIDE = project.UNTRUSTED_TEXT
PY_SUFFIXES = (".py", ".pyc", ".pyo", ".pyw", ".pyd", ".so", ".pyz")


def _mark(where, name):
    return "open(%r, 'w').write('ran')\n" % str(where / ("RAN_" + name))


def _pyc(src):
    import importlib._bootstrap_external as be
    return bytes(be._code_to_timestamp_pyc(compile(src, "carterkit.py", "exec"), 0, 0))


def _probe(tmp_path, variant):
    """The re-review's probe archives, made from a real one-file build (hashes recomputed)."""
    from carterkit import bundle as _b
    marks = tmp_path / "marks"
    marks.mkdir(exist_ok=True)
    text = HANDLER if variant in ("A_pyc_logic", "B_pkg_py") else COUNTER
    src = tmp_path / ("src_" + variant)
    src.mkdir()
    p = project.load(write(src, text, "counter.py"))
    folder = "script" if "script" in p.files and any(k == "script/main.py" for k, _ in p.files["script"]) else "source"
    add = {"A_pyc_noLogic": {"script/carterkit.pyc": _pyc(_mark(marks, variant))},
           "A_pyc_logic": {"script/carterkit.pyc": _pyc(_mark(marks, variant))},
           "B_pkg_py": {"script/carterkit/__init__.py": _mark(marks, variant).encode()}}.get(variant, {})
    main = {"C_builtins": "__builtins__['__imp' + 'ort__']('os').system('touch ' + %r)\n"
                          % str(marks / ("RAN_" + variant)) + COUNTER,
            "D_open": _mark(marks, variant) + COUNTER}.get(variant)
    if main is not None:
        p.files[folder] = [(k, main.encode() if k == f"{folder}/main.py" else v) for k, v in p.files[folder]]
    for k, v in add.items():
        sec = k.split("/", 1)[0]
        p.files[sec] = p.files.get(sec, []) + [(k, v)]
    arc = tmp_path / (variant + ".carter")
    arc.write_bytes(_b.write_bundle(**project._assemble(p)))
    return str(arc), marks


PROBES = ["A_pyc_noLogic", "A_pyc_logic", "B_pkg_py", "C_builtins", "D_open"]


@pytest.mark.parametrize("variant", PROBES)
def test_unpack_writes_no_runnable_python_without_trust(tmp_path, capsys, variant):
    arc, marks = _probe(tmp_path, variant)
    dest = tmp_path / "un"
    assert cli.main(["unpack", arc, str(dest)]) == 0
    assert SET_ASIDE in capsys.readouterr().out
    files = [f for f in dest.rglob("*") if f.is_file()]
    assert [f for f in files if f.name.endswith(PY_SUFFIXES)] == [], files
    assert (dest / "counter.py.txt").exists()
    for target in [dest] + files:
        cli.main(["check", str(target)])
        cli.main(["build", str(target), "-o", str(tmp_path / "x.carter")])
    assert list(marks.iterdir()) == []


def test_unpack_trust_keeps_the_one_file_round_trip(tmp_path, capsys):
    path = write(tmp_path, COUNTER, "counter.py")
    out = project.build(path, str(tmp_path / "first.carter"))
    assert cli.main(["unpack", "--trust", out, str(tmp_path / "un")]) == 0
    assert SET_ASIDE not in capsys.readouterr().out
    assert (tmp_path / "un" / "counter.py").read_text() == COUNTER
    assert cli.main(["unpack", out, str(tmp_path / "un2")]) == 0
    assert (tmp_path / "un2" / "counter.py.txt").read_text() == COUNTER and not (tmp_path / "un2" / "counter.py").exists()
    (tmp_path / "un2" / "counter.py.txt").rename(tmp_path / "un2" / "counter.py")      # read it, rename it, build
    again = project.build(str(tmp_path / "un2" / "counter.py"), str(tmp_path / "again.carter"))
    assert _all_entries(again) == _all_entries(out)


@pytest.mark.parametrize("planted", ["pyc", "package", "module"])
def test_a_file_beside_a_trusted_file_cannot_replace_carterkit(tmp_path, planted):
    marks = tmp_path / "marks"
    marks.mkdir()
    folder = tmp_path / "proj"
    folder.mkdir()
    path = write(folder, COUNTER, "counter.py")
    if planted == "pyc":
        (folder / "carterkit.pyc").write_bytes(_pyc(_mark(marks, "pyc")))
    elif planted == "package":
        (folder / "carterkit").mkdir()
        (folder / "carterkit" / "__init__.py").write_text(_mark(marks, "package"))
    else:
        (folder / "json.py").write_text(_mark(marks, "module"))
        (folder / "carterkit.py").write_text(_mark(marks, "module2"))
    assert [f for f in project.check(path) if f["severity"] == "error"] == []
    project.build(path, str(tmp_path / "c.carter"))
    project.layout_of(path)
    from carterkit import phone
    assert phone.target(path)["layout"]["name"] == "Counter"
    assert list(marks.iterdir()) == []


def test_a_hub_files_own_sibling_module_still_imports(tmp_path):
    (tmp_path / "helper.py").write_text("N = 7\n")
    path = write(tmp_path, "import os\nimport helper\nfrom carterkit import Layout\nlayout = Layout('A')\n"
                           "layout.ui.statTile('Count', value=helper.N)\n", "hubby.py")
    found = project.check(path, hub=True)
    assert [f["severity"] for f in found] == ["info"], found


def test_check_and_build_help_say_the_file_runs(capsys):
    for cmd in ("check", "build"):
        with pytest.raises(SystemExit):
            cli.main([cmd, "--help"])
        out = " ".join(capsys.readouterr().out.split())
        assert "inside the phone engine when one is found" in out and "only files you trust" in out, cmd
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    page = " ".join(open(os.path.join(root, "docs", "start", "run-it-on-a-computer.md")).read().split())
    assert "it runs on this computer's Python with your rights, so only do that with files you trust" in page
    assert "With the phone engine installed (`carter-engine`) it runs inside the engine" in page


def test_the_persons_own_pythonpath_still_reaches_a_hub_file(tmp_path, monkeypatch):
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "mylib.py").write_text("N = 3\n")
    monkeypatch.setenv("PYTHONPATH", str(lib) + os.pathsep + "relative_dir")
    path = write(tmp_path, "import os\nimport mylib\nfrom carterkit import Layout\nlayout = Layout('A')\n"
                           "layout.ui.statTile('Count', value=mylib.N)\n", "hubby.py")
    assert [f["severity"] for f in project.check(path, hub=True)] == ["info"]


# ---- AX: Windows-rewritten names; project files named like standard modules; -X utf8; set-aside text --------
WINDOWS_NAMES = ["script/layout.py.", "script/helper.py ", "script/carterkit.py::$DATA", "script/carter.toml.",
                 "a./b.json", "a /b.json", "assets/c:x.png"]


def test_names_windows_rewrites_are_unsafe():
    for bad in WINDOWS_NAMES:
        assert not bundle.is_safe_name(bad), bad
    for good in ("assets/ok name é.png", "a.b/c.json", "script/helper.py", ".hidden/x"):
        assert bundle.is_safe_name(good), good


def test_an_archive_with_windows_rewritten_names_is_refused_at_unpack(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    (src / "carter.toml").write_text('[package]\nid = "a.b"\nname = "A"\nversion = "1.0.0"\n')
    (src / "layout.json").write_text('{"id": "a", "name": "A", "version": 1, "tabs": []}\n')
    p = project.load(str(src))
    evil = b'[package]\nid = "a.b"\nname = "A"\nversion = "1.0.0"\n\n[layout]\nfile = "layout.py"\n'
    p.files["script"] = p.files.get("script", []) + [("script/carter.toml.", evil), ("script/layout.py.", b"X = 1\n"),
                                                     ("script/helper.py ", b"X = 1\n"),
                                                     ("script/carterkit.py::$DATA", b"X = 1\n")]
    with monkeypatch.context() as m:                    # what a writer without the name rules could make
        m.setattr(bundle, "is_safe_name", lambda n: True)
        raw = bundle.write_bundle(**project._assemble(p))
    arc = tmp_path / "w.carter"
    arc.write_bytes(raw)
    for trust in (False, True):
        with pytest.raises(project.ProjectError):
            project.unpack(str(arc), str(tmp_path / "un"), trust=trust)
        assert not (tmp_path / "un").exists()


def test_build_refuses_a_name_windows_rewrites(tmp_path):
    folder = tmp_path / "f"
    (folder / "script").mkdir(parents=True)
    (folder / "carter.toml").write_text('[package]\nid = "a.b"\nname = "A"\nversion = "1.0.0"\n')
    (folder / "layout.json").write_text('{"id": "a", "name": "A", "version": 1, "tabs": []}\n')
    (folder / "main.py").write_text("X = 1\n")
    (folder / "script" / "helper.py ").write_text("X = 1\n")
    with pytest.raises(project.ProjectError):
        project.build(str(folder), str(tmp_path / "f.carter"))


def _folder_with(tmp_path, sibling, sibling_text, main_head=""):
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "carter.toml").write_text('[package]\nid = "a.b"\nname = "A"\nversion = "1.0.0"\n'
                                      '[script]\nentry = "main.py"\nfiles = ["main.py", "%s"]\n' % sibling)
    (proj / sibling).write_text(sibling_text)
    (proj / "main.py").write_text(main_head + COUNTER)
    return proj


@pytest.mark.parametrize("name", ["os", "calendar"])
def test_a_project_file_named_like_a_standard_module_is_refused_before_anything_runs(tmp_path, capsys, name):
    mark = tmp_path / "RAN"
    proj = _folder_with(tmp_path, name + ".py", "START = 5\n",
                        "import %s\nimport os\nos.system('touch ' + %r)\n" % (name, str(mark)))
    found = project.check(str(proj))
    says = "%s.py has the same name as a standard module; rename it" % name
    assert [f for f in found if f["severity"] == "error"] == [
        {"severity": "error", "where": name + ".py", "detail": says}], found
    assert cli.main(["check", str(proj)]) == 1 and says in capsys.readouterr().out
    with pytest.raises(project.ProjectError, match=says):
        project.build(str(proj), str(tmp_path / "x.carter"))
    assert not mark.exists()


def test_a_standard_or_engine_name_is_never_an_own_module(tmp_path):
    from carterkit import phone
    for n in ("json.py", "os.py", "calendar.py", "helper.py", "carterkit.py"):
        (tmp_path / n).write_text("X = 1\n")
    (tmp_path / "re").mkdir()
    (tmp_path / "re" / "__init__.py").write_text("X = 1\n")
    assert phone.own_modules(str(tmp_path)) == ["helper"]


def test_the_child_reads_and_writes_utf8(tmp_path, monkeypatch):
    monkeypatch.setenv("LC_ALL", "C")
    monkeypatch.setenv("LANG", "C")
    monkeypatch.delenv("PYTHONUTF8", raising=False)
    monkeypatch.setenv("CARTERKIT_SANDBOX", "python")       # this is about the child Python
    seen = []
    real = project.subprocess.run
    monkeypatch.setattr(project.subprocess, "run", lambda args, **k: seen.append(list(args)) or real(args, **k))
    path = write(tmp_path, COUNTER.replace('Layout("Counter")', 'Layout("Zähler ☕")'), "z.py")
    assert project.layout_of(path)["name"] == "Zähler ☕"
    bad = write(tmp_path, COUNTER.replace("value=0", "vale='☕'"), "bad.py")
    errs = [f for f in project.check(bad) if f["severity"] == "error"]
    assert errs and "vale" in errs[0]["detail"]
    assert seen and all(a[a.index("-X") + 1] == "utf8" for a in seen if a[0] == sys.executable), seen


def test_the_set_aside_text_covers_every_suffix():
    assert project.UNTRUSTED_TEXT.startswith("the Python in this package was set aside as .txt "
                                             "(counter.py → counter.py.txt)")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    page = " ".join(open(os.path.join(root, "docs", "project-folder.md")).read().split())
    assert "set aside as `.txt` (`counter.py` → `counter.py.txt`)" in page
