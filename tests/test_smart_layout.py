"""`Layout`: flow placement, scopes, ids and the build-time house rules."""
import pytest

import carterkit
from carterkit import bind
from carterkit import catalog, controldocs_dir, validate
from carterkit.smart import Layout, LayoutError, slug
from carterkit.smart_kinds import KINDS


def test_minimal_layout_dict():
    layout = Layout("Water")
    layout.ui.statTile("Glasses today", value=0)
    d = layout.to_dict()
    assert d["name"] == "Water"
    assert layout.version == "1.0.0"
    assert d["version"] == 1          # the device wants an integer layout version
    assert len(d["tabs"]) == 1 and d["tabs"][0]["title"] == "Water"
    c = d["tabs"][0]["children"][0]
    assert (c["id"], c["position"], c["span"], c["defaultValue"]) == ("glasses_today", [0, 0], [3, 2], 0)


def test_to_dict_opens():
    layout = Layout("Water")
    layout.ui.statTile("Glasses today", value=0)
    layout.ui.toggle("Reminders")
    with layout.ui.group("Lights", columns=2) as g:
        g.ui.toggle("Lamp")
    layout.theme(accent="#5AC8FA", appearance="dark")
    cat = catalog.build_catalog(controldocs_dir(), include_theme=True)
    errors = [f for f in validate.validate_layout(layout.to_dict(), cat) if f["severity"] == "error"]
    assert not errors, errors


def test_flow_wraps_without_backfill():
    ui = Layout("T").ui
    pos = [ui.statTile("a", value=1), ui.statTile("b", value=1), ui.toggle("c"), ui.slider("d"), ui.toggle("e"),
           ui.gauge("f")]
    got = [c._d["position"] for c in pos]
    assert got == [[0, 0], [0, 2], [3, 0], [3, 1], [3, 3], [5, 0]]


def test_explicit_row_col_rows_cols():
    layout = Layout("T")
    ui = layout.ui
    a = ui.toggle("A")
    b = ui.slider("B", row=6, col=2, rows=2, cols=2)
    assert b._d["position"] == [6, 2] and b._d["span"] == [2, 2]
    assert ui.toggle("C")._d["position"] == [0, 1]       # the flow cursor did not move
    with pytest.raises(LayoutError) as e:
        ui.slider("D", row=0, col=0)
    assert "slider" in str(e.value) and 'toggle "A"' in str(e.value)
    assert a.id == "a"


def test_ten_rows_per_tab():
    layout = Layout("T")
    with layout.tab("Big"):
        layout.ui.statTile("a", value=1, rows=5, cols=4)
        layout.ui.statTile("b", value=1, rows=5, cols=4)
        with pytest.raises(LayoutError) as e:
            layout.ui.toggle("c")
    msg = str(e.value)
    assert 'tab "Big"' in msg and "another tab, or a group in a carousel" in msg


def test_out_of_bounds():
    with pytest.raises(LayoutError, match="sticks out past column 4"):
        Layout("T").ui.slider("x", col=3, row=0, cols=2)


def test_group_flows_on_its_own_columns():
    layout = Layout("T")
    with layout.ui.group("Lights", columns=2) as g:
        a = g.ui.toggle("A")
        b = g.ui.toggle("B")
        c = g.ui.toggle("C")
    assert [x._d["position"] for x in (a, b, c)] == [[0, 0], [0, 1], [2, 0]]
    gd = layout.to_dict()["tabs"][0]["children"][0]
    assert gd["type"] == "group" and gd["grid"]["columns"] == 2 and gd["grid"]["rows"] == 4
    assert "sync" not in gd and len(gd["children"]) == 3
    assert gd["span"] == [5, 2]          # sized to its contents plus the title row


def test_tabs_and_implicit_tab():
    layout = Layout("T")
    with layout.tab("Log", icon="list.bullet"):
        layout.ui.toggle("In log")
    layout.ui.toggle("Loose")
    tabs = layout.to_dict()["tabs"]
    assert [t["title"] for t in tabs] == ["T", "Log"]
    assert tabs[1]["icon"] == "list.bullet"


def test_unknown_field_lists_documented():
    with pytest.raises(LayoutError) as e:
        Layout("T").ui.statTile("x", colour="red")
    assert str(e.value).startswith("statTile has no field 'colour'; documented:")


def test_bad_enum_is_a_layout_error():
    with pytest.raises(LayoutError):
        Layout("T").ui.statTile("x", value=1, valueAlign="sideways")


def test_unknown_control_type():
    with pytest.raises(AttributeError) as e:
        Layout("T").ui.statTil
    assert str(e.value).startswith("no control type 'statTil'; documented: statTile")


def test_ids():
    def build():
        ui = Layout("T").ui
        return [ui.toggle("Total").id, ui.toggle("Total").id, ui.toggle("Café ☕").id, ui.spacer().id,
                ui.button("+1").id, ui.toggle("a.b").id, ui.toggle("Total").id]
    ids = build()
    assert ids == ["total", "total_2", "cafe", "spacer", "button_1", "a_b", "total_3"]
    assert build() == ids
    assert not [i for i in ids if "." in i]
    assert slug("") == "control" and slug("Ünï  Cödé!") == "uni_code"


def test_explicit_id_and_clash():
    ui = Layout("T").ui
    assert ui.toggle("A", id="mine").id == "mine"
    with pytest.raises(LayoutError, match="already used"):
        ui.toggle("B", id="mine")


def test_needs_seed():
    with pytest.raises(LayoutError) as e:
        Layout("T").ui.list("Errands")
    msg = str(e.value)
    assert 'list "Errands"' in msg and "value=" in msg and '"Basil"' in msg


def test_flat_settings_fold():
    seed = KINDS["chart"]["sample"]
    d = Layout("T").ui.chart("Sales", value=seed, showLegend=True)._d
    assert d["chartConfig"] == {"showLegend": True, "datumAction": bind.command("sales")} and "showLegend" not in d
    with pytest.raises(LayoutError, match="both"):
        Layout("T").ui.chart("Sales", value=seed, showLegend=True, chartConfig={"showLegend": False})
    d = Layout("T").ui.chart("Sales", value=seed, showLegend=True, chartConfig={"bins": 3})._d
    assert d["chartConfig"] == {"bins": 3, "showLegend": True, "datumAction": bind.command("sales")}


def test_theme_once():
    layout = Layout("T")
    layout.theme(accent="#FF0000")
    with pytest.raises(LayoutError, match="theme is set once per layout; it was already set to"):
        layout.theme(appearance="dark")
    assert layout.to_dict()["accentColor"] == "#FF0000"


def test_theme_pack(monkeypatch):
    from carterkit import _resources

    def no_files(*a, **k):
        raise OSError("no files on the phone")
    monkeypatch.setattr(_resources, "text", no_files)
    layout = Layout("T")
    layout.theme(pack="arcade-vapor")
    d = layout.to_dict()
    assert d["theme"]["accentColor"] == "#FF4ECD" and d["appearance"]["colorScheme"] == "dark"
    with pytest.raises(LayoutError, match="no theme pack '../nope'; documented: .*arcade-vapor"):
        Layout("T").theme(pack="../nope")


def test_keep_daily_not_written():
    c = Layout("T").ui.toggle("A", value=True, keep=True, daily=True)
    assert c.keep and c.daily and "keep" not in c._d and "daily" not in c._d


def test_fold_does_not_touch_the_callers_dict():
    seed = KINDS["chart"]["sample"]
    for order in (("chartConfig", "showLegend"), ("showLegend", "chartConfig")):
        mine = {"bins": 3}
        kw = {"chartConfig": mine, "showLegend": True}
        d = Layout("T").ui.chart("S", value=seed, **{k: kw[k] for k in order})._d
        assert d["chartConfig"] == {"bins": 3, "showLegend": True, "datumAction": bind.command("s")}
        assert mine == {"bins": 3} and d["chartConfig"] is not mine


def test_slug_same_on_both_engines():
    assert slug("Écran") == "ecran" and slug("ÉTÉ") == "ete" and slug("Ça va") == "ca_va"
    ui = Layout("T").ui
    assert ui.statTile("日本", value=1).id == "stat_tile"
    assert ui.statTile("日本", value=1).id == "stat_tile_2"
    assert slug("日本", "statTile") == "stat_tile"


def test_accent_passes_the_validator():
    layout = Layout("T")
    layout.ui.toggle("A")
    layout.theme(accent="#5AC8FA")
    cat = catalog.build_catalog(controldocs_dir(), include_theme=True)
    bad = [f for f in validate.validate_layout(layout.to_dict(), cat) if f["severity"] == "error"]
    assert not bad, bad
