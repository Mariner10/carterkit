"""`layout.records`: a table the app keeps, rows added by a button or a form, shown by lists, charts and totals;
and `control.history()`, a chart of a daily number's past days. All of it on the app's own store: no layout logic."""
import json
import os

import pytest

import carterkit
from carterkit import Layout, phone, project, smart_static
from carterkit.smart import LayoutError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = phone.find_engine()

LOG = '''from carterkit import Layout

layout = Layout("Water log", id="water_log")
drinks = layout.records("drinks", ml="number", kind="string")
glass = layout.ui.button("Glass", does=drinks.add(ml=250, kind="water"))
today = layout.ui.statTile("Today", value=0, source=drinks.view(total="ml:sum", since="today"))
by_day = layout.ui.chart("By day", source=drinks.view(group="day", total="ml:sum"))
latest = layout.ui.list("Latest", source=drinks.view(order="newest", limit=20))
'''

FORM = '''from carterkit import Layout

layout = Layout("Readings", id="readings")
readings = layout.records("readings", temp="number", note="string", when="date")
with layout.ui.group("New reading") as g:
    temp = g.ui.stepper("Temp", value=20, min=-30, max=50)
    note = g.ui.textInput("Note")
    save = g.ui.button("Save", does=readings.add(temp=temp, note=note, when="now"))
count = layout.ui.statTile("Readings", value=0, source=readings.view(total="count"))
'''


def built(tmp_path, python, name="fx.py"):
    p = tmp_path / name
    p.write_text(python)
    ns = {"__file__": str(p)}
    exec(compile(python, str(p), "exec"), ns)
    layout = ns["layout"]
    plan = smart_static.planned(layout)
    return layout, layout.to_dict(plan), plan


def control(doc, cid):
    def walk(nodes):
        for n in nodes:
            if n.get("id") == cid and "type" in n:
                return n
            got = walk(n.get("children") or [])
            if got:
                return got
    for tab in doc["tabs"]:
        got = walk(tab["children"])
        if got:
            return got
    raise KeyError(cid)


def clean(doc):
    found = carterkit.validate_layout(json.loads(json.dumps(doc)))
    return [f for f in found if f["severity"] in ("error", "warn")]


def says(fn, *parts):
    with pytest.raises(LayoutError) as e:
        fn()
    for part in parts:
        assert part in str(e.value), str(e.value)


# ---- a log: a button adds a row, a total, a chart and a list show the rows ------------------------------------------

def test_a_log_is_the_apps_own_store(tmp_path):
    layout, doc, plan = built(tmp_path, LOG)
    assert doc["sources"] == {"kept": {"type": "local", "collections": {
        "drinks": {"fields": {"ml": "number", "kind": "string"}, "order": ["ml", "kind"]}}}}
    assert control(doc, "glass")["action"] == {"method": "local", "op": "insert", "collection": "drinks",
                                                "set": {"ml": 250, "kind": "water"}}
    assert control(doc, "today")["sync"] == [{"method": "local", "collection": "drinks",
                                               "where": {"createdAt": {"gte": "{{today}}"}},
                                               "aggregate": {"op": "sum", "field": "ml"}}]
    assert control(doc, "by_day")["sync"] == [{"method": "local", "collection": "drinks",
                                                "groupBy": {"field": "createdAt", "bucket": "day"},
                                                "aggregate": {"op": "sum", "field": "ml"}}]
    lst = control(doc, "latest")
    assert lst["sync"] == [{"method": "local", "collection": "drinks", "orderBy": "-createdAt", "limit": 20}]
    assert lst["listColumns"] == [{"key": "ml", "label": "Ml", "format": "number"}, {"key": "kind", "label": "Kind"},
                                  {"key": "createdAt", "label": "Added", "format": "relative"}]
    assert "defaultValue" not in control(doc, "by_day") and "defaultValue" not in lst      # no made-up rows
    assert "action" not in lst and "chartConfig" not in control(doc, "by_day")
    assert "meshsocket" not in json.dumps(doc)
    assert all(v == {"runs": "app", "why": ""} for v in plan.values()), plan
    assert clean(doc) == []


def test_a_log_needs_no_plan_either(tmp_path):
    """On a computer run nothing is planned: the records are still the app's, written the same way."""
    layout, doc, plan = built(tmp_path, LOG)
    bare = layout.to_dict()
    for cid in ("glass", "today", "by_day", "latest"):
        assert control(bare, cid) == control(doc, cid), cid
    assert bare["sources"] == doc["sources"]


def test_a_log_builds_without_layout_logic(tmp_path):
    p = tmp_path / "log.py"
    p.write_text(LOG)
    assert [f for f in project.check(str(p), sandbox="python") if f["severity"] != "info"] == []
    report = project.logic_report(str(p), sandbox="python")
    assert report["needs_logic"] is False and report["handlers"] == []
    assert set(v["runs"] for v in report["controls"].values()) == {"app"}
    b = carterkit.bundle.read_bundle(project.build_bytes(str(p), sandbox="python"), known=project.SECTIONS)
    assert "script" not in b["sections"] and json.loads(b["layout"])["sources"]["kept"]["collections"]["drinks"]


@pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")
@pytest.mark.parametrize("text", [LOG, FORM], ids=["log", "form"])
def test_the_engine_builds_the_same_package(tmp_path, text):
    p = tmp_path / "main.py"
    p.write_text(text)
    assert project.build_bytes(str(p), sandbox="engine") == project.build_bytes(str(p), sandbox="python")
    got = project.build_source(text)
    assert got["logic"]["needs_logic"] is False and "kept" in got["layout"]["sources"]


# ---- a form: inputs and a button in one group add a row --------------------------------------------------------------

def test_inputs_and_a_button_in_one_group_are_a_form(tmp_path):
    layout, doc, plan = built(tmp_path, FORM)
    group = control(doc, "new_reading")
    assert group["form"] == {"collection": "readings", "submit": {
        "method": "local", "op": "insert", "collection": "readings",
        "set": {"temp": "{{form.temp}}", "note": "{{form.note}}", "when": "{{now}}"}}}
    save = control(doc, "save")
    assert save["role"] == "submit" and "action" not in save
    for cid in ("temp", "note"):
        assert "action" not in control(doc, cid) and "sync" not in control(doc, cid), cid
    assert control(doc, "temp")["defaultValue"] == 20
    assert doc["sources"]["kept"]["collections"]["readings"]["fields"] == {"temp": "number", "note": "string",
                                                                           "when": "date"}
    assert control(doc, "readings")["sync"] == [{"method": "local", "collection": "readings", "aggregate": "count"}]
    assert all(v["runs"] == "app" for v in plan.values()) and clean(doc) == []
    assert layout.to_dict()["tabs"] == doc["tabs"]


def test_typed_numbers_are_checked_by_the_form(tmp_path):
    text = FORM.replace('temp = g.ui.stepper("Temp", value=20, min=-30, max=50)', 'temp = g.ui.textInput("Temp")')
    text = text.replace('note="string"', 'note={"type": "string", "required": True, "label": "What happened"}')
    layout, doc, plan = built(tmp_path, text)
    assert control(doc, "new_reading")["form"]["fields"] == {"temp": {"kind": "number"}, "note": {"required": True}}
    assert clean(doc) == []


def test_form_refusals():
    def make(body):
        layout = Layout("T")
        r = layout.records("r", n="number", s="string", ok="bool", d="date")
        return lambda: body(layout, r)

    def outside(layout, r):
        n = layout.ui.stepper("N")
        layout.ui.button("Save", does=r.add(n=n))
    says(make(outside), "one group", "with layout.ui.group(")

    def two_groups(layout, r):
        with layout.ui.group("A") as a:
            n = a.ui.stepper("N")
        with layout.ui.group("B") as b:
            b.ui.button("Save", does=r.add(n=n))
    says(make(two_groups), "one group")

    def wrong_type(layout, r):
        with layout.ui.group("A") as a:
            t = a.ui.toggle("T")
            a.ui.button("Save", does=r.add(n=t))
    says(make(wrong_type), "'n' is a number", "toggle")

    def display(layout, r):
        with layout.ui.group("A") as a:
            t = a.ui.statTile("T", value=1)
            a.ui.button("Save", does=r.add(n=t))
    says(make(display), "statTile", "stepper")

    def kept(layout, r):
        with layout.ui.group("A") as a:
            n = a.ui.stepper("N", value=1, keep=True)
            a.ui.button("Save", does=r.add(n=n))
    says(make(kept), "keep=")

    def twice(layout, r):
        with layout.ui.group("A") as a:
            n = a.ui.stepper("N")
            a.ui.button("Save", does=r.add(n=n))
            a.ui.button("Again", does=r.add(n=n))
    says(make(twice), "one Save button")

    def on_an_input(layout, r):
        layout.ui.textInput("Note", does=r.add(s="x"))
    says(make(on_an_input), "button")

    def in_a_list(layout, r):
        c = layout.ui.statTile("C", value=0, keep=True)
        layout.ui.button("Go", does=[c.add(1), r.add(n=1)])
    says(make(in_a_list), "by itself")


def test_a_stray_input_in_the_form_group_is_refused_at_build():
    layout = Layout("T")
    r = layout.records("r", n="number")
    with layout.ui.group("A") as a:
        n = a.ui.stepper("N")
        a.ui.button("Save", does=r.add(n=n))
        a.ui.toggle("Stray")
    says(layout.to_dict, "Stray", "r.add(")


def test_a_handler_on_a_form_part_is_a_build_error(tmp_path):
    text = FORM + "\n\n@save.on\ndef more():\n    pass\n"
    layout, _, plan = None, None, None
    p = tmp_path / "fx.py"
    p.write_text(text)
    ns = {"__file__": str(p)}
    exec(compile(text, str(p), "exec"), ns)
    plan = ns["layout"].plan(used=smart_static.check(ns["layout"]))
    assert "error" in plan["save"] and "handler more" in plan["save"]["error"] and "readings" in plan["save"]["error"]
    found = project.check(str(p), sandbox="python")
    assert [f for f in found if f["severity"] == "error" and "handler more" in f["detail"]], found
    text = FORM + "\n\n@layout.every(60)\ndef tick():\n    count.value = temp.value\n"
    p.write_text(text)
    found = project.check(str(p), sandbox="python")
    errs = [f["where"] for f in found if f["severity"] == "error"]
    assert "layout:temp" in errs and "layout:readings" in errs, found


# ---- declaring a table ----------------------------------------------------------------------------------------------

def test_records_refusals():
    layout = Layout("T")
    says(lambda: layout.records("Drinks", ml="number"), "lower-case letter", "'Drinks'")
    says(lambda: layout.records("kept", ml="number"), "'kept'")
    says(lambda: layout.records("drinks"), "at least one field", 'ml="number"')
    says(lambda: layout.records("drinks", ml="float"), "'float'", "string, number, integer, bool, date, json")
    says(lambda: layout.records("drinks", id="string"), "'id'", "the app")
    says(lambda: layout.records("drinks", ml={"kind": "number"}), "type")
    says(lambda: layout.records("drinks", ml={"type": "number", "colour": "red"}), "'colour'", "unit")
    drinks = layout.records("drinks", ml="number", n="integer", kind="string", ok="bool", when="date", extra="json")
    says(lambda: layout.records("drinks", ml="number"), "already")
    says(lambda: drinks.add(), "at least one field")
    says(lambda: drinks.add(mls=1), "no field 'mls'", "ml")
    says(lambda: drinks.add(ml="250"), "'ml' is a number")
    says(lambda: drinks.add(n=1.5), "whole number")
    says(lambda: drinks.add(ok=1), "on or off")
    says(lambda: drinks.add(when="yesterday"), '"now"', '"today"')
    says(lambda: drinks.add(kind="{{value}}"), "{{")
    says(lambda: drinks.add(ml=float("nan")), "'ml' is a number")
    says(lambda: drinks.view(total="ml"), '"count"', '"ml:sum"')
    says(lambda: drinks.view(total="kind:sum"), "'kind' is text")
    says(lambda: drinks.view(total="ml:median"), "sum, avg, min, max")
    says(lambda: drinks.view(group="size"), "no field 'size'", "day, week, month, year")
    says(lambda: drinks.view(group="ml:day"), "'ml' is a number", "date")
    says(lambda: drinks.view(group="extra"), "json")
    says(lambda: drinks.view(since="yesterday"), "today, week, month, year")
    says(lambda: drinks.view(order="size"), "no field 'size'")
    says(lambda: drinks.view(limit=0), "1 to 1000")
    says(lambda: drinks.view(where={"size": 1}), "no field 'size'")
    says(lambda: drinks.view(group="day", order="ml"), '"key"', '"value"')
    says(lambda: drinks.view(colour=1), "where, since, order, limit, group, total, fill")
    says(lambda: drinks.rows(), "view(")
    other = Layout("Other")
    says(lambda: other.ui.button("Go", does=drinks.add(ml=1)), "another layout")
    says(lambda: other.ui.statTile("N", source=drinks.view(total="count")), "another layout")


def test_what_shows_what():
    layout = Layout("T")
    r = layout.records("r", n="number", s="string", when="date")
    rows, total, groups = r.view(), r.view(total="n:avg"), r.view(group="when:month", total="count")
    says(lambda: layout.ui.statTile("A", source=rows), "list", "total=")
    says(lambda: layout.ui.list("A", source=total), "one number", "statTile")
    says(lambda: layout.ui.gauge("A", source=groups), "chart", "group=")
    says(lambda: layout.ui.toggle("A", source=total), "toggle")
    says(lambda: layout.ui.statTile("A", value=0, keep=True, source=total), "keep=")
    says(lambda: layout.ui.gauge("A", source=r.view(total="s:max")), "label")
    ok = Layout("OK")
    r = ok.records("r", n="number", s="string", when="date")
    ok.ui.label("Longest", source=r.view(total="s:max"))
    ok.ui.gauge("Mean", min=0, max=10, source=r.view(total="n:avg", where={"s": "a"}))
    ok.ui.sparkline("Trend", source=r.view(group="when:week", total="n:sum", fill=True))
    ok.ui.pieChart("Kinds", source=r.view(group="s"))
    with ok.tab("More"):
        ok.ui.list("Per month", source=r.view(group="when:month", total="n:max", order="-value", limit=12))
    doc = ok.to_dict()
    assert control(doc, "longest")["sync"] == [{"method": "local", "collection": "r",
                                                "aggregate": {"op": "max", "field": "s"}}]
    assert control(doc, "mean")["sync"][0]["where"] == {"s": "a"}
    assert control(doc, "trend")["sync"] == [{"method": "local", "collection": "r",
                                              "groupBy": {"field": "when", "bucket": "week", "fill": True},
                                              "aggregate": {"op": "sum", "field": "n"},
                                              "valuePath": "series.0.values"}]
    assert control(doc, "kinds")["sync"] == [{"method": "local", "collection": "r", "groupBy": "s",
                                              "aggregate": "count"}]
    per = control(doc, "per_month")
    assert per["sync"][0]["valuePath"] == "rows" and per["sync"][0]["orderBy"] == "-value"
    assert per["listColumns"] == [{"key": "key", "label": "When"}, {"key": "value", "label": "Max", "format": "number"}]
    assert clean(doc) == []


def test_records_are_the_apps_not_logics(tmp_path):
    """A handler cannot add a row or read a view in this version: it says so, at build and at run time."""
    text = LOG + "\n\n@layout.every(60)\ndef tick():\n    today.value = 1\n"
    p = tmp_path / "fx.py"
    p.write_text(text)
    errs = [f for f in project.check(str(p), sandbox="python") if f["severity"] == "error"]
    assert errs and "the app" in errs[0]["detail"] and "tick" in errs[0]["detail"], errs
    layout = Layout("T")
    r = layout.records("r", n="number")
    layout._runtime = object()
    says(lambda: r.add(n=1), "does=", "handler")


def test_records_beside_kept_values_share_one_source(tmp_path):
    text = LOG + 'with layout.tab("More"):\n' \
                 '    tally = layout.ui.statTile("Tally", value=0, keep=True, daily=True)\n' \
                 '    plus = layout.ui.button("Plus", does=tally.add(1))\n'
    layout, doc, plan = built(tmp_path, text)
    assert sorted(doc["sources"]["kept"]["collections"]) == ["drinks", "tally_log"] and list(doc["sources"]) == ["kept"]
    layout = Layout("T")
    layout.ui.statTile("Drinks", value=0, keep=True, daily=True, id="drinks")
    layout.records("drinks_log", n="number")
    p = tmp_path / "clash.py"
    p.write_text('from carterkit import Layout\nlayout = Layout("T")\n'
                 'c = layout.ui.statTile("Drinks", value=0, keep=True, daily=True, id="drinks")\n'
                 'b = layout.ui.button("Go", does=c.add(1))\nr = layout.records("drinks_log", n="number")\n')
    errs = [f for f in project.check(str(p), sandbox="python") if f["severity"] == "error"]
    assert errs and "drinks_log" in errs[0]["detail"], errs


# ---- past days of a daily number ------------------------------------------------------------------------------------

DAILY = '''from carterkit import Layout

layout = Layout("Water today", id="water")
total = layout.ui.statTile("Today", value=0, keep=True, daily=True)
plus = layout.ui.button("+250", does=total.add(250))
week = layout.ui.chart("Past days", source=total.history())
trend = layout.ui.sparkline("Trend", source=total.history("week"))
'''


def test_a_chart_reads_a_daily_numbers_log(tmp_path):
    layout, doc, plan = built(tmp_path, DAILY)
    assert control(doc, "past_days")["sync"] == [{"method": "local", "collection": "today_log",
                                             "groupBy": {"field": "at", "bucket": "day"},
                                             "aggregate": {"op": "sum", "field": "by"}}]
    assert control(doc, "trend")["sync"] == [{"method": "local", "collection": "today_log",
                                              "groupBy": {"field": "at", "bucket": "week"},
                                              "aggregate": {"op": "sum", "field": "by"},
                                              "valuePath": "series.0.values"}]
    assert all(v["runs"] == "app" for v in plan.values()) and clean(doc) == []
    assert "sync" not in control(layout.to_dict(), "past_days")        # nothing planned: no log, an empty chart


def test_history_refusals(tmp_path):
    layout = Layout("T")
    kept = layout.ui.statTile("Kept", value=0, keep=True)
    daily = layout.ui.statTile("Daily", value=0, keep=True, daily=True)
    says(lambda: kept.history(), "daily=True", "layout.records")
    says(lambda: layout.ui.toggle("T", value=False, keep=True, daily=True).history(), "number")
    says(lambda: daily.history("hour"), "day, week, month, year")
    says(lambda: layout.ui.statTile("X", source=daily.history()), "chart", "sparkline")
    # the number runs as layout logic: there is no log to read, and the build says why
    text = DAILY + "\n\n@plus.on\ndef more():\n    total.value += 1\n"
    p = tmp_path / "fx.py"
    p.write_text(text)
    errs = [f for f in project.check(str(p), sandbox="python") if f["severity"] == "error"]
    assert [f for f in errs if f["where"] == "layout:past_days" and "layout logic" in f["detail"]
            and "handler more" in f["detail"]], errs


# ---- the start page files -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["log", "log_form", "daily_chart"])
def test_start_examples_run_on_every_phone(name, tmp_path):
    path = os.path.join(ROOT, "examples", "start", name + ".py")
    found = project.check(path)
    assert [f for f in found if f["severity"] != "info"] == [], found
    assert project.needs_logic(path) is False
    assert clean(project.layout_of(path)) == []


def test_a_computer_run_leaves_records_to_the_app():
    """Run as a hub (nothing planned), the logic wires nothing for the record parts: a stray frame does nothing."""
    import asyncio
    from carterkit import smart_run
    from carterkit.script import LinkHub, RecordingLink
    ns = {}
    exec(FORM, ns)
    layout = ns["layout"]

    async def go():
        link = RecordingLink()
        hub = LinkHub(layout.to_dict(), link)
        await smart_run.attach(layout, hub)
        for cid in ("save", "temp", "note"):
            await hub.handle({"t": "event", "frame": {"msg_type": cid, "value": 1}})
        for _ in range(30):
            await asyncio.sleep(0)
        await smart_run.detach(layout)
        return link.of("error")
    assert asyncio.run(asyncio.wait_for(go(), 10)) == []
