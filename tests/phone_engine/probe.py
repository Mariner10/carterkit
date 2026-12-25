"""Run on CPython and on MicroPython; the two outputs must be identical.

Every line printed is a value computed by carterkit's core. Dicts are printed through
``show`` (sorted keys, fixed number format) so the comparison is about carterkit's answers,
not about how each engine prints.
"""
import json
import sys

try:
    import _carterhost                     # the engine: it has no files, so the host hands everything over
except ImportError:
    _carterhost = None

if _carterhost is None:
    sys.path.insert(0, sys.argv[1])
    with open(sys.argv[2], "rb") as f:
        _PACK = f.read()
    LAYOUTS = []
    for _path in sys.argv[3:]:
        with open(_path) as f:
            LAYOUTS.append([_path, f.read()])
else:
    LAYOUTS = json.loads(_carterhost.options())["layouts"]


def show(v):
    if isinstance(v, dict):
        return "{" + ",".join(show(k) + ":" + show(v[k]) for k in sorted(v)) + "}"
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(show(x) for x in v) + "]"
    if isinstance(v, bool) or v is None:
        return str(v)
    if isinstance(v, float):
        return "%.9g" % v
    if isinstance(v, str):
        return '"' + v + '"'
    return str(v)


def line(name, value):
    print(name, show(value))


def attempt(name, fn):
    """Print what ``fn`` returns, or the error it raises: either must match across engines."""
    try:
        line(name, fn())
    except Exception as e:
        line(name + "!", type(e).__name__ + ": " + str(e))


from carterkit import _core, _resources

# The control vocabulary: compiled on a computer, handed to both engines the same way.
_resources.set_provider(_resources.Packed(_carterhost.vocabulary) if _carterhost is not None
                       else _resources.Packed.of(_PACK))

for name in _core.CORE:
    __import__("carterkit." + name)
line("core-loaded", len(_core.CORE))

from carterkit import bind, canonical, conditions, derive, forms, glance, local_compute, patch, sections
from carterkit._compat import merged
from carterkit.notifications import Target

line("merged", merged({"a": 1}, {"b": 2}, {"a": 3}))
line("bind.listen", bind.listen("temp.value", event="weather"))
line("bind.action", bind.action("lamp", payload={"on": True}))
line("bind.local", bind.local("books", aggregate="count"))
line("bind.http", bind.http("/status", interval=30))
line("bind.secret_names", bind.secret_names({"a": bind.secret("token"), "b": [bind.secret("room")]}))
line("forms", forms.form(fields={"name": forms.rules(required=True, max=40)}))
line("tile", glance.tile("value", "temp", label="Temp"))
line("widget", glance.widget("w1", "Desk", scene=glance.scene([glance.tile("value", "temp")])))
line("cc_toggle", glance.cc_toggle("lamp", "Lamp", "lamp_switch"))
line("target", Target(control="temp", tab=0, big=True).to_wire("lay1"))
line("target-eq", Target(control="a") == Target(control="a"))

findings = []
conditions.check_condition({"all": [{"control": "a", "op": ">", "value": 3},
                                    {"any": [{"control": "b", "op": "==", "value": "x"}]}]}, "root", findings)
line("cond-findings", findings)
line("cond-refs", conditions.condition_refs({"all": [{"control": "a", "op": ">", "value": 3}]}))

block = {"total": {"sum": ["{{a}}", "{{b}}", 2.5]},
         "label": {"concat": ["Total ", "{{total}}"]},
         "big": {"gt": ["{{total}}", 10]}}
try:
    line("derive.order", derive.graph_order(block))
    line("derive.eval", derive.evaluate(block, {"a": 4, "b": 5.25}))
    line("derive.problems", derive.problems(block, ["a", "b"]))
except Exception as e:                       # the answer may be an error; it must be the same one
    line("derive.error", type(e).__name__)
for raw in ("12", "1e3", " 4.5 ", "x", True, None, "2026-11-27", "2026-11-27T14:00:00Z"):
    line("to_number", derive.to_number(raw))
    line("to_date", derive.to_date(raw))

for formula in ("price * qty + 1", {"op": "*", "args": ["{price}", "{qty}"]}, "{price}", 3, "{price} * 2"):
    attempt("compute", lambda: local_compute.parse_compute(formula))
attempt("lint_computed", lambda: local_compute.lint_computed(
    "items", {"total": {"compute": "{price}"}}, {"price": "number", "qty": "integer", "total": "number"}))

layout = {"id": "lay1", "name": "Desk", "columns": 4, "rows": 4, "tabs": [
    {"id": "main", "name": "Main", "controls": [
        {"type": "gauge", "id": "temp", "position": [0, 0], "span": [2, 2], "min": 0, "max": 40},
        {"type": "button", "id": "lamp", "position": [2, 0], "span": [1, 1], "label": "Lamp"}]}]}
line("digest", canonical.content_digest(layout))
line("canonical", canonical.canonical_json({"b": [1, 2.5, 1e21, -0.0, 1e-7], "a": {"z": None, "y": True}}))
line("sectioned", sections.is_sectioned(layout))
line("inline", sections.to_inline(sections.to_sectioned(layout)) == layout)
changed = dict(layout)
changed["name"] = "Desk 2"
ops = patch.diff(layout, changed)
line("patch.diff", ops)
line("patch.apply", patch.apply(layout, ops).document["name"])

from carterkit import sensors
line("sensors", [sensors.NAMES, sensors.problem("steps.distance_m"), sensors.problem("steps.miles"),
                 sensors.problem("compas"), sensors.describe("steps.distance_m")])
for frame in ({"msg_type": "sensor", "sensor": "heading", "device": "phone", "ts_ms": 1700000000000, "value": 274.5},
              {"sensor": "steps", "steps": 40, "event_id": "a", "service_id": "l#sensors.steps",
               "observed_at_ms": 1700000000000.4},
              {"msg_type": "carter_telemetry", "sensor": "location", "speed": 2.0, "observed_at_ms": 1700000000000.0}):
    reading = sensors.receive(frame)
    line("reading " + reading["route"], [reading[k] for k in ("sensor", "device", "value", "ts_ms")])

# -- the builder itself: a layout made with carterkit, checked with carterkit -----------------
import carterkit
from carterkit.layout import Layout

ui = Layout("Weather Desk", columns=4, rows=6)
with ui.tab("Now", icon="sun.max"):
    temp = ui.gauge("temp", label="Temperature", min=-10, max=40, listen="weather.temp")
    ui.label("summary", label="Sky", listen="weather.summary")
    ui.button("refresh", label="Refresh", send="weather.refresh")
    ui.slider("target", label="Target", min=10, max=30, send="thermostat.set")
with ui.tab("Week", icon="calendar"):
    ui.sparkline("trend", label="This week", listen="weather.trend")
built = ui.layout if isinstance(getattr(ui, "layout", None), dict) else ui.to_dict()
line("built", built)
line("built-digest", canonical.content_digest(built))
line("built-findings", carterkit.validate_layout(built))
bad = {"name": "Bad", "columns": 4, "rows": 4, "tabs": [{"name": "T", "children": [
    {"type": "gauge", "id": "g", "position": [9, 9], "span": [2, 2], "min": 5, "max": 1},
    {"type": "nosuch", "id": "g"}]}]}
line("bad-findings", carterkit.validate_layout(bad))

# -- real layouts: the starter kits and tutorials, validated in full --------------------------
for path, text in LAYOUTS:
    doc = json.loads(text)
    name = "/".join(path.split("/")[-2:])
    line("validate " + name, carterkit.validate_layout(doc))
    attempt("digest " + name, lambda: canonical.content_digest(doc))
    attempt("inline " + name, lambda: canonical.content_digest(sections.to_inline(doc)))
