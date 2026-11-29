"""Final whole-branch review fixes (phase 1)."""
import ast
import asyncio
import os
import pathlib

import pytest

from carterkit import smart_run
from carterkit.script import LinkHub, RecordingLink
from carterkit.smart import Layout, LayoutError

ROOT = pathlib.Path(__file__).resolve().parents[1]


# ---- 1: the old builder's keywords and `with Layout(...)` -------------------------------------
def test_old_builder_keywords_say_where_it_went():
    for kw in ({"cols": 4}, {"rows": 6}, {"accent": "#FF0000"}, {"connection": "x"}):
        with pytest.raises(LayoutError, match=r"this is the new Layout; the builder you used is now "
                                              r"carterkit.layout.Layout \(from carterkit.layout import Layout\)"):
            Layout("T", **kw)


def test_with_layout_says_where_the_old_builder_went():
    with pytest.raises(LayoutError, match="carterkit.layout.Layout"):
        with Layout("T"):
            pass


# ---- 2 and 3: groups ---------------------------------------------------------------------------
def test_with_group_puts_controls_in_the_group():
    layout = Layout("T")
    with layout.ui.group("Weather") as g:
        t = layout.ui.statTile("Now", value=1)
    d = layout.to_dict()
    kids = d["tabs"][0]["children"]
    assert len(kids) == 1 and kids[0]["type"] == "group"
    assert [c["id"] for c in kids[0]["children"]] == [t.id]
    assert layout._open == []
    assert g.id == kids[0]["id"]


def test_group_grows_to_its_contents():
    layout = Layout("T")
    with layout.ui.group("Weather"):
        for n in "abc":
            layout.ui.statTile(n, value=1)
    g = layout.to_dict()["tabs"][0]["children"][0]
    assert g["span"][0] == 6 and g["grid"]["rows"] == 6
    layout.ui.divider("After")               # flows below the grown group, no overlap
    assert layout.to_dict()["tabs"][0]["children"][1]["position"][0] >= 6


def test_group_with_rows_refuses_contents_that_do_not_fit():
    layout = Layout("T")
    with pytest.raises(LayoutError) as e:
        with layout.ui.group("Weather", rows=4, columns=2):
            for n in "abcdef":
                layout.ui.statTile(n, value=1)
    msg = str(e.value)
    assert 'group "Weather"' in msg and "rows=" in msg and "columns=" in msg


# ---- 10: web ---------------------------------------------------------------------------------
def test_web_takes_one_host_as_text():
    assert Layout("T", web="api.example.com").web == ("api.example.com",)
    assert Layout("T", web=["a.example", "*.b.example"]).web == ("a.example", "*.b.example")


def test_web_refuses_what_is_not_a_host():
    for bad in ("https://api.example.com/x", "api example", "", ["ok.example", "a/b"], 5):
        with pytest.raises(LayoutError, match=r'web=\["host"\]'):
            Layout("T", web=bad)


# ---- 13: hyphens in ids --------------------------------------------------------------------
def test_explicit_id_may_have_hyphens():
    ui = Layout("T").ui
    assert ui.toggle("A", id="sd-sky").id == "sd-sky"
    with pytest.raises(LayoutError, match="letters, digits"):
        ui.toggle("B", id="a.b")
    assert ui.toggle("Sd-sky").id == "sd_sky"          # generated ids stay as they were


# ---- 14: theme appearance as the JSON object ---------------------------------------------
def test_theme_appearance_object_form():
    layout = Layout("T")
    layout.theme(appearance={"colorScheme": "dark", "showHeader": False})
    assert layout.to_dict()["appearance"] == {"colorScheme": "dark", "showHeader": False}
    with pytest.raises(LayoutError, match="'system', 'dark' or 'light'"):
        Layout("T").theme(appearance={"colorScheme": "blue"})
    with pytest.raises(LayoutError, match="appearance"):
        Layout("T").theme(appearance=3)


# ---- minors: keep without value, label type ---------------------------------------------
def test_keep_needs_a_value_like_daily():
    with pytest.raises(LayoutError, match="keep needs a value to go back to: pass value="):
        Layout("T").ui.toggle("A", keep=True)


def test_label_must_be_text():
    with pytest.raises(LayoutError, match="label"):
        Layout("T").ui.toggle(5)
