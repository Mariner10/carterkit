"""Wiring by name, typed values and seeds (smart.py / smart_ui.py)."""
import pytest

from carterkit import bind
from carterkit.smart import Layout, LayoutError


def find(layout, cid):
    def walk(items):
        for c in items:
            if c["id"] == cid:
                return c
            hit = walk(c.get("children", []))
            if hit:
                return hit
    for t in layout.to_dict()["tabs"]:
        hit = walk(t["children"])
        if hit:
            return hit


def test_display_wiring():
    L = Layout("W")
    L.ui.statTile("Glasses", value=[1, 2])
    d = find(L, "glasses")
    assert d["sync"] == [{"method": "meshsocket", "type": "listen", "event": "broadcast",
                          "valuePath": "glasses", "filter": {"msg_type": "state"}}]
    assert "action" not in d


def test_input_wiring():
    L = Layout("W")
    L.ui.toggle("Lamp")
    L.ui.chart("Trend", value=[1, 2, 3])
    t = find(L, "lamp")
    assert t["sync"][0]["valuePath"] == "lamp"
    assert t["action"] == bind.command("lamp")
    c = find(L, "trend")
    assert c["chartConfig"]["datumAction"] == bind.command("trend")


def test_nested_emit_keeps_folded_settings():
    L = Layout("W")
    L.ui.chart("Trend", value=[1, 2], showLegend=False)
    c = find(L, "trend")
    assert c["chartConfig"]["showLegend"] is False
    assert "datumAction" in c["chartConfig"]


def test_value_before_run_sets_seed():
    L = Layout("W")
    s = L.ui.slider("Vol")
    assert s.value is None
    s.value = 5
    assert s.value == 5
    assert find(L, "vol")["defaultValue"] == 5


def test_constructor_value_is_converted():
    with pytest.raises(LayoutError, match="Vol"):
        Layout("W").ui.slider("Vol", value="12")


def test_running_value_calls_runtime():
    L = Layout("W")
    s = L.ui.slider("Vol", value=1)
    seen = []

    class R:
        def changed(self, ctl, v):
            seen.append((ctl, v))
    L._runtime = R()
    s.value = 7
    assert s.value == 7 and seen == [(s, 7)]
    assert find(L, "vol")["defaultValue"] == 1


@pytest.mark.parametrize("bad", ["12", True, None])
def test_refusals(bad):
    s = Layout("W").ui.slider("Vol")
    with pytest.raises(LayoutError) as e:
        s.value = bad
    assert "Vol" in str(e.value) and "a slider shows" in str(e.value)


def test_stat_tile_values():
    t = Layout("W").ui.statTile("Glasses")
    with pytest.raises(LayoutError):
        t.value = ["a"]
    with pytest.raises(LayoutError):
        t.value = [True]
    t.value = [1, 2.5]
    t.value = 3
    assert t.value == 3


def test_bool_and_string_are_strict():
    L = Layout("W")
    with pytest.raises(LayoutError):
        L.ui.toggle("Lamp").value = 1
    with pytest.raises(LayoutError):
        L.ui.textInput("Note").value = 1


def test_json_must_serialise():
    c = Layout("W").ui.chart("Trend", value=[1])
    with pytest.raises(LayoutError):
        c.value = {"a": object()}
    c.value = {"series": []}


def test_on_needs_an_input():
    L = Layout("W")
    tile = L.ui.statTile("Glasses", value=1)
    with pytest.raises(LayoutError, match="only shows values"):
        tile.on(lambda: None)
    b = L.ui.button("+1")

    def fn():
        pass
    assert b.on(fn) is fn
    assert b._handlers == [(fn, False)]


def test_on_together_form():
    b = Layout("W").ui.button("+1")

    @b.on(together=True)
    def fn():
        pass
    assert b._handlers == [(fn, True)]


def test_keep_daily_not_in_json_and_daily_needs_value():
    L = Layout("W")
    with pytest.raises(LayoutError, match="daily needs a value to go back to"):
        L.ui.statTile("A", daily=True)
    s = L.ui.statTile("B", value=0, keep=True, daily=True)
    assert s.keep and s.daily
    d = find(L, "b")
    assert "keep" not in d and "daily" not in d


def test_json_checked_by_hand():
    c = Layout("W").ui.chart("Trend", value=[1])
    for bad in ({"a": object()}, {1: 2}, [float("nan")], [float("inf")], {"a": {"b": {1}}}):
        with pytest.raises(LayoutError):
            c.value = bad
    c.value = {"series": [{"name": "a", "data": [1, 2.5, None, True, "x"]}], "t": (1, 2)}
    assert c.value["t"] == [1, 2]


def test_seed_and_value_do_not_share_objects():
    L = Layout("W")
    seed = [1, 2]
    s = L.ui.statTile("Glasses", value=seed)
    s.value.append(3)
    assert find(L, "glasses")["defaultValue"] == [1, 2]
    seed.append(9)
    assert s.value == [1, 2, 3]
    s.value = [5]
    s.value.append(6)
    assert find(L, "glasses")["defaultValue"] == [5]
