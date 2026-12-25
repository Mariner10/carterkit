"""Control driver scripts (CAR-TER aif-2hguq.1): one script format, in the wire's own words, that drives any control.

The same script feeds a render (reels, the visual census, layout previews), tests, a .carter package's ``demo/`` loop
(the app and the MCP play it as a live preview before install) and a live phone (replayed as hub frames). It names
what a real server or the user would do, per control id, over time; this module checks it against the controls' ControlDocs
``io`` and compiles it into one event stream that every player only replays.

Format, version 1 (JSON; self-contained: nothing in it is render-only)::

    {
      "drive": 1,                          # the format version (required; a newer one is refused, never guessed)
      "seconds": 6,                        # the script's length; with "loop", its period
      "loop": true,                        # a demo has no end: the script repeats every `seconds`
      "connection": [                      # the layout's link over time (optional)
        {"t": 0, "is": "connecting", "host": "hub.local"},
        {"t": 1, "is": "connected", "role": "device", "channel": "home"}
      ],
      "controls": {
        "cpu":  {"pushes": [{"t": 0.5, "v": 40}, {"t": 1.5, "v": 75}]},       # the source sends a value
        "fan":  {"status": [{"t": 3, "is": "error", "text": "Couldn't reach your server"}]},
        "jobs": {"pushes": [{"t": 1, "v": [{"name": "backup"}]}], "emptyFirst": true},
        "go":   {"acts": [{"t": 4, "act": "tap"}]}                            # the user does something
      }
    }

- ``pushes``: ``v`` must fit the control's io receive (its type; a ``json`` value the shape of the doc's example).
  Liveness is never set: a control goes stale when its pushes stop for longer than its staleAfter, as in the app.
- ``status``: the app's ValueStatus words: ok, loading, permissionRequired / permissionDenied (with a ``sensor``),
  error / unavailable (with a ``text``). Each holds from its ``t``; ok before the first.
- ``connection``: idle, connecting (``host``), connected (``role``, ``channel``), failed (``code``), reconnecting.
- ``acts``: a user act, one of the control's io emits ``when`` (tap, change, drop...).
- ``emptyFirst``: the control shows empty before its first push even when the layout gives it a default.
- ``madeFor`` (optional): ``{"layoutId": ..., "digest": ...}``, the layout version the script was written for (the
  app's LayoutDigest.contentDigest), so a .carter package's preview can say "made for an older version" before the
  check names missing ids. Readers compare it; this module only checks its shape.
- Size: a script over 1 MB (the .carter demo section's cap) or one pushed value over 256 KB is warned about; an
  image belongs in a URL, not a data: URL in a push.

These are the render scene's own words (CARTERRenderScript's Feed: ``data.<id>.pushes / status / emptyFirst`` and the
scene's ``connection``), so :func:`to_scene` is a copy with the loop unrolled.
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional, Union
from . import sensors as _sensors
from ._compat import merged

FORMAT_VERSION = 1
STATUS_WORDS = ("ok", "loading", "permissionRequired", "permissionDenied", "error", "unavailable")
SENSOR_KINDS = _sensors.NAMES                       # CARTERModels SensorKind
#: Plausible values for :func:`sensor_frame`, by reading name. A reading the page gains without a line here gets a
#: neutral value of its type, so a new sensor works before anyone writes one.
_SENSOR_SAMPLES = {
    "heading.magnetic": 274.5, "heading.trueHeading": 270.1, "heading.accuracy": 12.0, "heading.cardinal": "W",
    "motion.pitch": 12.4, "motion.roll": -3.1, "motion.yaw": 88.0, "motion.accel": 0.02, "motion.rotation": 1.1,
    "motion.attitude": [0.0, 0.0, 0.0, 1.0],
    "barometer.pressure": 101.3, "device.battery": 82, "device.state": "unplugged", "device.thermal": "nominal",
    "device.brightness": 50, "audio.level": 42, "audio.dbfs": -38.0, "audio.peak": 55,
    "location.speed": 1.5, "location.speedKmh": 5.4, "location.speedMph": 3.35541, "location.course": 90.0,
    "location.accuracy": 6.0,
    "activity.activity": "walking", "activity.confidence": "high", "activity.walking": True,
    "steps.steps": 4120, "steps.distance_m": 3015.5, "steps.floors_up": 3, "steps.floors_down": 2,
    "network.available": True, "network.interface": "wifi", "network.audio_output": "Speaker",
    "network.audio_outputs": [{"name": "Speaker", "type": "Speaker"}],
    "headphones.connected": True, "headphones.pitch_deg": 4.0, "headphones.yaw_deg": 10.0,
    "headphones.quaternion": [0.0, 0.0, 0.0, 1.0], "headphones.activity": "walking",
    "bluetooth.connected": True, "bluetooth.heart_rate_bpm": 72, "bluetooth.battery_percent": 90,
    "bluetooth.temperature_c": 21.5, "bluetooth.humidity_percent": 45, "bluetooth.pressure_pa": 101300,
    "presence.state": "inside", "presence.distance_m": 12.0, "presence.accuracy_m": 6.0,
}
CONNECTION_WORDS = ("idle", "connecting", "connected", "failed", "reconnecting")
_CONNECTION_FIELDS = {"idle": (), "reconnecting": (), "connecting": ("host",), "connected": ("role", "channel"),
                      "failed": ("code",)}
_CONTROL_KEYS = ("pushes", "status", "acts", "emptyFirst")
MAX_SCRIPT_BYTES = 1_000_000
MAX_VALUE_BYTES = 256 * 1024

# Default motion (design note, section 2): empty, then the doc's sample, its next, the sample again; then it loops.
DEFAULT_SECONDS = 6.0
_DEFAULT_PUSH_TIMES = (0.5, 2.5, 4.5)
_DEFAULT_ACT_TIME = 3.0


class DriveError(ValueError):
    """A script that cannot be played: every problem, each at its path."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


# --- the phone's sensors ---------------------------------------------------------------------------------------------

def sensor_frame(name: str, *, route: str = "publisher", ts_ms: int = 1_700_000_000_000, device: str = "phone",
                 device_id: Optional[str] = "phone-id", **values) -> dict:
    """One reading of the phone sensor ``name`` as the phone sends it, for tests and dry runs without a phone:
    ``await fake.dispatch(drive.sensor_frame("steps", steps=5000))``. It has every reading the sensors page lists, with
    a plausible value unless ``values`` gives one (None leaves it out). ``route``: ``"publisher"``, ``"background"``
    (the payload of the message its ``event`` names) or ``"service"``; see :mod:`carterkit.sensors`. ``device`` is the layout's name for the phone, in a publisher
    frame; ``device_id`` the phone's own id, on every route (None leaves it out, as CAR-TER 2.0.3 and older do)."""
    wrong = _sensors.problem(name)
    if wrong or "." in name:
        raise ValueError(wrong or f"give the sensor alone, '{name.split('.')[0]}': a frame has all of its readings")
    keys = _sensors.readings(name)
    unknown = [k for k in values if k not in keys]
    if unknown:
        raise ValueError(_sensors.problem(f"{name}.{unknown[0]}"))
    neutral = {"bool": False, "string": "", "json": [], "date": ts_ms}
    out: dict[str, Any] = {}
    for key in keys:
        full = f"{name}.{key}"
        value = values[key] if key in values else _SENSOR_SAMPLES.get(
            full, neutral.get(_sensors.describe(full)["valueType"], 0.0))
        if value is not None:
            out[key] = value
    if keys[0] in out:
        out["value"] = out[keys[0]]
    out.update({"sensor": name, "device": device if route == _sensors.PUBLISHER or device_id is None else device_id,
                "ts_ms": ts_ms, "observed_at_ms": ts_ms})
    if device_id is not None:
        out["device_id"] = device_id
    if route == _sensors.PUBLISHER:
        return merged({"msg_type": "sensor"}, out)
    if route not in (_sensors.BACKGROUND, _sensors.SERVICE):
        raise ValueError(f"route is publisher, background or service, not {route!r}")
    out.update({"event_id": f"{route}-{name}-{ts_ms}", "schema_version": 1, "queued_at_ms": ts_ms,
                "service_id": name if route == _sensors.SERVICE else f"layout#{name}"})
    return merged({"msg_type": "carter_telemetry", "usable": True}, out) if route == _sensors.SERVICE else out


# --- inputs --------------------------------------------------------------------------------------------------------

def load(script: Union[dict, str, Path]) -> dict:
    """A script from a dict, a JSON text or a path."""
    if isinstance(script, dict):
        return script
    if isinstance(script, Path) or (isinstance(script, str) and not script.lstrip().startswith("{")):
        return json.loads(Path(script).read_text(encoding="utf-8"))
    return json.loads(script)


@lru_cache(maxsize=4)
def _docs_by_type(docs_dir: Optional[str]) -> dict[str, dict]:
    from . import catalog, controldocs_dir
    return {d["type"]: d for d in catalog.parse_all(docs_dir or controldocs_dir()).values()}


def _controls(layout) -> dict[str, dict]:
    """Every control by id, nested ones included (the walk Hub.push uses)."""
    from .hub import _walk_children
    if isinstance(layout, (str, Path)):
        layout = json.loads(Path(layout).read_text(encoding="utf-8"))
    if hasattr(layout, "to_dict"):
        layout = layout.to_dict()
    return {c["id"]: c for c in _walk_children(layout or {}) if isinstance(c.get("id"), str) and c.get("type")}


def _layout_dict(layout) -> dict:
    if isinstance(layout, (str, Path)):
        return json.loads(Path(layout).read_text(encoding="utf-8"))
    if hasattr(layout, "to_dict"):
        return layout.to_dict()
    return layout or {}


# --- liveness (the app's LivenessMonitor.thresholds and resolve, CARTERServices) --------------------------------------

MAX_STALE_AFTER = 86_400.0            # SyncDefinition.maxStaleAfter
MIN_POLL_INTERVAL = 0.5               # DataSourceManager.defaultMinimumPollInterval


def _sanitized_stale_after(raw) -> Optional[float]:
    """SyncDefinition.sanitizedStaleAfter: not a finite number >= 0 is absent; 0 is kept (off); capped at one day."""
    if not _is_number(raw) or raw < 0:
        return None
    return float(min(raw, MAX_STALE_AFTER))


def _poll_interval(sync: dict, sources: dict) -> Optional[float]:
    """DataSourceManager.pollInterval(of:in:minimum:): the cadence an http binding is polled at, nil when no URL
    resolves (an absolute http(s) `url`, or a `path` / no path against its one named or only http source)."""
    from urllib.parse import urlparse
    if sync.get("url") is None and sync.get("path") is None:
        return None                                         # BindingCompiler.httpRegistration: no registration

    def allowed(u: str) -> bool:
        parsed = urlparse(u.replace("{{", "x").replace("}}", "x"))
        return parsed.scheme.lower() in ("http", "https") and bool(parsed.hostname)

    served = {k: v for k, v in (sources or {}).items() if isinstance(v, dict) and v.get("type") != "local"}
    name = sync.get("source")
    if name is not None:
        name = name if (served.get(name) or {}).get("type") == "http" else None
    else:
        of_kind = [k for k, v in served.items() if v.get("type") == "http"]
        name = of_kind[0] if len(of_kind) == 1 else None
    url = sync.get("url")
    if isinstance(url, str) and urlparse(url).scheme:
        if not allowed(url):
            return None
    elif name is None or not isinstance(served[name].get("baseURL"), str) or not allowed(served[name]["baseURL"]):
        return None
    interval = sync.get("interval") if _is_number(sync.get("interval")) else None
    source_interval = (served.get(name) or {}).get("interval") if name else None
    base = interval if interval is not None else (source_interval if _is_number(source_interval) else 5)
    return float(max(base, MIN_POLL_INTERVAL))


def _resolve(sync: dict, layout_default: Optional[float], poll: Optional[float]) -> Optional[float]:
    """LivenessMonitor.resolve: one listen binding's threshold, or None for off."""
    method = sync.get("method")
    if method == "meshsocket":
        if sync.get("event") is None:
            return None
    elif method not in ("mqtt", "sensor", "http"):
        return None
    explicit = _sanitized_stale_after(sync.get("staleAfter"))
    if explicit is not None:
        return explicit if explicit > 0 else None
    if method == "http" and poll is not None and layout_default != 0:
        return float(max(layout_default or 0, 3 * poll))    # not clamped: a slow poll must not flap
    if layout_default is not None:
        return layout_default if layout_default > 0 else None
    return None


def stale_after(control: dict, layout: dict) -> Optional[float]:
    """Seconds without a push before the control reads stale, or None when it is untracked: the app's rule over its
    listen bindings (a sync's `type` defaults to listen). Any binding that resolves to off makes it untracked;
    otherwise the max over its bindings, so it goes stale only when all of them are quiet."""
    layout_default = _sanitized_stale_after(((layout or {}).get("liveness") or {}).get("staleAfter"))
    sources = (layout or {}).get("sources") or {}
    out: Optional[float] = None
    seen = False
    for sync in control.get("sync") or []:
        if not isinstance(sync, dict) or not isinstance(sync.get("method"), str):
            continue                                        # the app fails to decode it; not a binding
        if sync.get("type", "listen") != "listen":
            continue
        poll = _poll_interval(sync, sources) if sync["method"] == "http" else None
        resolved = _resolve(sync, layout_default, poll)
        if resolved is None:
            return None
        out = resolved if not seen else max(out, resolved)   # type: ignore[arg-type]
        seen = True
    return out


# --- checks ----------------------------------------------------------------------------------------------------------

def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _json_kind(v) -> str:
    if isinstance(v, bool):
        return "bool"
    if _is_number(v):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "object"
    return "null" if v is None else type(v).__name__


# The ControlDocs shape grammar (controldocs.schema.json x-shapeGrammar; CAR-TER tests/LayoutChecks/ShapeGrammar.swift):
# words text, number, hex, color, symbol, id, itemId, node, true, date, "any value"; forms `word?`, `a|b|c`, `x or y`,
# `number lo to hi`, `=literal`, `[lat, lng]`, `[[lat, lng]]`, in a list one of the shape's own keys (a reference
# back), and the key `any key`. Optional sits on the word ("text?") for a word, on the key ("paths?": [...]) for a list
# or object. Older docs also carry literal example values (0, "accent"); those are not checked.
_DESCRIPTOR_KINDS = {"number": {"number"}, "text": {"string"}, "hex": {"string"}, "color": {"string"},
                     "symbol": {"string"}, "id": {"string"}, "itemid": {"string"}, "node": {"string", "number"},
                     "true": {"bool"}, "date": {"string", "number"}, "any": None}


def _descriptor(leaf) -> tuple[Optional[set], bool, Optional[list]]:
    """(accepted JSON kinds or None for any, optional, the choices: of an a|b|c descriptor, or the one of =literal)."""
    if not isinstance(leaf, str):
        return ({"number"} if _is_number(leaf) else {_json_kind(leaf)}), False, None
    text = leaf.strip()
    optional = text.endswith("?")
    text = text.rstrip("?").strip()
    if text.startswith("="):
        return {"string"}, optional, [text[1:]]
    if "|" in text:
        return {"string"}, optional, [c.strip() for c in text.split("|")]
    if text.startswith("["):
        return {"list"}, optional, None
    kinds: set = set()
    for part in text.split(" or "):
        word = part.strip().split(" ")[0].lower()
        if word not in _DESCRIPTOR_KINDS:
            return None, optional, None          # a literal example in an older doc: not checked
        if _DESCRIPTOR_KINDS[word] is None:
            return None, optional, None
        kinds |= _DESCRIPTOR_KINDS[word]
    return kinds, optional, None


def _range(leaf) -> Optional[tuple[float, float]]:
    """`number lo to hi`: the range, else None."""
    import re
    m = re.fullmatch(r"\s*number\s+(-?[\d.]+)\s+to\s+(-?[\d.]+)\s*\??\s*", leaf) if isinstance(leaf, str) else None
    return (float(m.group(1)), float(m.group(2))) if m else None


def _shape_problems(value, shape, path: str, problems: list[str], warnings: list[str],
                    owners: tuple = ()) -> None:
    """`value` against the doc's `shape`: an object's keys by their descriptors (a missing required key is a warning,
    the shapes being partial; a present key of another kind is a problem), a list's items against its first item (a
    string naming a key of an enclosing object, innermost first, follows that key's shape: treemap's children are
    items)."""
    if isinstance(shape, dict):
        if not isinstance(value, dict):
            problems.append(f"{path}: a {_json_kind(value)} where the doc's shape has an object")
            return
        if list(shape) == ["any key"]:            # a map: every value against the one descriptor
            for key, item in value.items():
                _shape_problems(item, shape["any key"], f"{path}.{key}", problems, warnings, owners + (shape,))
            return
        for raw_key, sub in shape.items():
            key = raw_key[:-1] if raw_key.endswith("?") else raw_key
            optional = raw_key.endswith("?") or (isinstance(sub, str) and sub.strip().endswith("?"))
            if key not in value:
                if not optional:
                    warnings.append(f"{path}: no '{key}' (the doc's shape has one)")
            else:
                _shape_problems(value[key], sub, f"{path}.{key}", problems, warnings, owners + (shape,))
        return
    if isinstance(shape, list):
        if not isinstance(value, list):
            problems.append(f"{path}: a {_json_kind(value)} where the doc's shape has a list")
            return
        if not shape:
            return
        item_shape = shape[0]
        if isinstance(item_shape, str):
            ref = next((v for o in reversed(owners) for k, v in o.items() if k.rstrip("?") == item_shape.strip()),
                       None)
            if ref is not None:                   # a reference back to one of the shape's own keys
                item_shape = ref[0] if isinstance(ref, list) and ref else ref
        for i, item in enumerate(value):
            _shape_problems(item, item_shape, f"{path}[{i}]", problems, warnings, owners)
        return
    kinds, _, choices = _descriptor(shape)
    if value is None or kinds is None:
        return
    got = _json_kind(value)
    if got not in kinds:
        problems.append(f"{path}: a {got} where the doc's shape says {shape!r}")
    elif choices is not None and value not in choices:
        problems.append(f"{path}: '{value}' is not " + (f"'{choices[0]}'" if shape.strip().startswith("=")
                                                        else f"one of {', '.join(choices)}"))
    elif (span := _range(shape)) and not span[0] <= value <= span[1]:
        warnings.append(f"{path}: {value} is outside {span[0]:g} to {span[1]:g}")


def _sample(io: dict, receive_id: Optional[str]) -> Optional[dict]:
    """ControlDoc.IO.sample(for:): the sample for `receive_id`, else the first without a `for`."""
    samples = io.get("samples") or []
    return (next((s for s in samples if receive_id and s.get("for") == receive_id), None)
            or next((s for s in samples if not s.get("for")), None))


def _takes_series(receive: dict, io: dict) -> bool:
    """A number receive that also takes a list of numbers (a trend, a sparkline's points)."""
    sample = _sample(io, receive.get("receives"))
    return isinstance(sample and sample.get("sample"), list) or "list" in (receive.get("says") or "")


def _value_problems(value, receive: dict, io: dict, path: str, problems: list[str], warnings: list[str]) -> None:
    vtype = receive.get("type")
    if vtype == "number":
        if _is_number(value):
            return
        if isinstance(value, list) and value and all(_is_number(x) for x in value) and _takes_series(receive, io):
            return
        problems.append(f"{path}: {json.dumps(value)[:60]} is not a number" +
                        (" (nor a list of numbers it takes)" if _takes_series(receive, io) else ""))
    elif vtype == "bool":
        if not isinstance(value, bool):
            problems.append(f"{path}: {json.dumps(value)[:60]} is not true or false")
    elif vtype in ("string", "color"):
        if _is_number(value) or isinstance(value, bool):
            warnings.append(f"{path}: {json.dumps(value)} shows as text")
        elif not isinstance(value, str):
            problems.append(f"{path}: a {_json_kind(value)} where the control takes {vtype} text")
    elif vtype == "date":
        if not isinstance(value, str):
            problems.append(f"{path}: a date is ISO 8601 text, not a {_json_kind(value)}")
        else:
            try:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                problems.append(f"{path}: '{value}' is not an ISO 8601 date")
    elif vtype == "json":
        if not isinstance(value, (dict, list)):
            problems.append(f"{path}: a {_json_kind(value)} where the control takes JSON (an object or a list)")
        elif "shape" in receive:
            _shape_problems(value, receive["shape"], path, problems, warnings)


def _receive_problems(value, receives: list, io: dict, path: str, problems: list[str], warnings: list[str]) -> None:
    """A problem only when no receive of the control takes the value (as CAR-TER's LayoutRuns judge it); the warnings
    of the first receive that takes it."""
    first: Optional[tuple[list, list]] = None
    for receive in receives:
        p, w = [], []
        _value_problems(value, receive, io, path, p, w)
        if not p:
            warnings.extend(w)
            return
        first = first or (p, w)
    if first:
        problems.extend(first[0] if len(receives) == 1 else
                        [f"{first[0][0]} (no receive of this control takes it: "
                         f"{', '.join(r.get('receives', '?') + ' ' + r.get('type', '?') for r in receives)})"])


def _status_problem(entry: dict) -> Optional[str]:
    """CARTERRenderScript Feed.StatusEntry.resolved(), the same words and rules."""
    kind = entry.get("is")
    needs_sensor = kind in ("permissionRequired", "permissionDenied")
    needs_text = kind in ("error", "unavailable")
    if kind not in STATUS_WORDS:
        return f'status "{kind}" is not one of {", ".join(STATUS_WORDS)}'
    if entry.get("sensor") is not None and not needs_sensor:     # null decodes as absent
        return f"status {kind} takes no sensor"
    if entry.get("text") is not None and not needs_text:
        return f"status {kind} takes no text"
    if needs_sensor and not entry.get("sensor"):
        return f"status {kind} needs a sensor"
    if needs_sensor and entry["sensor"] not in SENSOR_KINDS:
        return f"status {kind}: sensor '{entry['sensor']}' is not one of {', '.join(SENSOR_KINDS)}"
    if needs_text and not entry.get("text"):
        return f"status {kind} needs a text"
    extra = [k for k in entry if k not in ("t", "is", "sensor", "text")]
    return f"status {kind} has unknown {', '.join(extra)}" if extra else None


def _connection_problem(entry: dict) -> Optional[str]:
    """CARTERRenderScript ConnectionEntry.resolved(), the same words and rules."""
    kind = entry.get("is")
    if kind not in CONNECTION_WORDS:
        return f'connection "{kind}" is not one of {", ".join(CONNECTION_WORDS)}'
    allowed = _CONNECTION_FIELDS[kind]
    extra = [k for k in entry if k not in ("t", "is") + allowed]
    if extra:
        return f"connection {kind} takes no {', '.join(extra)}"
    missing = [k for k in allowed if not entry.get(k)]
    return f"connection {kind} needs {' and '.join(missing)}" if missing else None


def _times(entries, path: str, seconds: float, loop: bool, problems: list[str]) -> list[dict]:
    if not isinstance(entries, list):
        problems.append(f"{path}: needs a list")
        return []
    out = []
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or not _is_number(e.get("t")):
            problems.append(f"{path}[{i}]: needs a number t")
            continue
        t = e["t"]
        if t < 0 or (t >= seconds if loop else t > seconds):
            problems.append(f"{path}[{i}]: t {t} is outside 0..{seconds}" + (" (a loop's period)" if loop else ""))
            continue
        out.append(e)
    times = [e["t"] for e in out]
    if times != sorted(times):
        problems.append(f"{path}: times go backwards")
    return out


def check(script, layout, docs_dir: Optional[str] = None) -> tuple[list[str], list[str]]:
    """(problems, warnings) for `script` driving `layout`. A problem stops compile; a warning does not."""
    problems: list[str] = []
    warnings: list[str] = []
    try:
        s = load(script)
    except (OSError, ValueError) as e:
        return [f"script: {e}"], []
    version = s.get("drive")
    if version != FORMAT_VERSION:
        problems.append(f"drive: {version!r} is not a format this carterkit reads ({FORMAT_VERSION})"
                        if version is not None else f"drive: missing (the format version, {FORMAT_VERSION})")
        return problems, warnings
    seconds = s.get("seconds")
    if not _is_number(seconds) or seconds <= 0:
        return [f"seconds: needs a number above 0, has {seconds!r}"], warnings
    seconds = float(seconds)
    loop = s.get("loop", False)
    if not isinstance(loop, bool):
        problems.append("loop: true or false")
    extra = [k for k in s if k not in ("drive", "seconds", "loop", "connection", "controls", "name", "about", "madeFor")]
    if extra:
        problems.append(f"script: unknown {', '.join(sorted(extra))}")
    made_for = s.get("madeFor")
    if made_for is not None and (not isinstance(made_for, dict) or set(made_for) - {"layoutId", "digest"}
                                 or not all(isinstance(made_for.get(k), str) and made_for[k] for k in ("layoutId", "digest"))):
        problems.append("madeFor: needs {\"layoutId\": text, \"digest\": text} and nothing else")
    size = len(json.dumps(s, separators=(",", ":")).encode())
    if size > MAX_SCRIPT_BYTES:
        warnings.append(f"script: {size // 1024} KB, over the 1 MB a .carter demo section holds")

    for i, e in enumerate(_times(s.get("connection", []), "connection", seconds, loop, problems)):
        if (why := _connection_problem(e)):
            problems.append(f"connection[{i}]: {why}")

    lay = _layout_dict(layout)
    controls = _controls(lay)
    docs = _docs_by_type(docs_dir)
    for cid, spec in (s.get("controls") or {}).items():
        path = f"controls.{cid}"
        if cid not in controls:
            problems.append(f"{path}: no control with that id in the layout")
            continue
        if not isinstance(spec, dict):
            problems.append(f"{path}: needs an object of pushes, status, acts")
            continue
        unknown = [k for k in spec if k not in _CONTROL_KEYS]
        if unknown:
            problems.append(f"{path}: unknown {', '.join(sorted(unknown))}")
        control = controls[cid]
        doc = docs.get(control["type"])
        io = (doc or {}).get("io") or {}
        if doc is None:
            warnings.append(f"{path}: no ControlDocs for type {control['type']}; its values are not checked")

        pushes = _times(spec.get("pushes", []), f"{path}.pushes", seconds, loop, problems)
        receives = io.get("receives") or []
        if pushes and doc is not None and not receives:
            problems.append(f"{path}.pushes: a {control['type']} shows nothing pushed (its io receives none)")
        elif receives:
            for i, p in enumerate(pushes):
                if "v" not in p:
                    problems.append(f"{path}.pushes[{i}]: needs a v")
                else:
                    _receive_problems(p["v"], receives, io, f"{path}.pushes[{i}].v", problems, warnings)
                    if len(json.dumps(p["v"]).encode()) > MAX_VALUE_BYTES:
                        warnings.append(f"{path}.pushes[{i}].v: over 256 KB in one push (an image belongs in a URL)")

        for i, e in enumerate(_times(spec.get("status", []), f"{path}.status", seconds, loop, problems)):
            if (why := _status_problem(e)):
                problems.append(f"{path}.status[{i}]: {why}")

        whens = {e["when"] for e in io.get("emits", [])} | {
            w for e in io.get("emits", []) for rule in e.get("whenBy", {}).values() for w in rule.values()}
        for i, a in enumerate(_times(spec.get("acts", []), f"{path}.acts", seconds, loop, problems)):
            if doc is not None and a.get("act") not in whens:
                problems.append(f"{path}.acts[{i}]: '{a.get('act')}' is not an act a {control['type']} sends on"
                                + (f" ({', '.join(sorted(whens))})" if whens else " (it sends nothing)"))

        if "emptyFirst" in spec and not isinstance(spec["emptyFirst"], bool):
            problems.append(f"{path}.emptyFirst: true or false")

        if loop:
            _loop_warnings(path, pushes, spec.get("status") or [], stale_after(control, lay), seconds, warnings)
    return problems, _once(warnings)


def _once(warnings: list[str]) -> list[str]:
    """One warning per control and fact: the same gap in every push (and every row) is said once ([*])."""
    import re
    out: list[str] = []
    for w in warnings:
        w = re.sub(r"\[\d+\]", "[*]", w)
        if w not in out:
            out.append(w)
    return out


def _loop_warnings(path, pushes, status, threshold, seconds, warnings) -> None:
    """What the loop's seam does that the first period does not."""
    if threshold and pushes:
        gap = seconds - pushes[-1]["t"] + pushes[0]["t"]
        if gap >= threshold:
            warnings.append(f"{path}: the loop's seam leaves {gap:g} s without a push, past its staleAfter "
                            f"{threshold:g} s: it reads stale at every seam")
    valid = [e for e in status if isinstance(e, dict) and _is_number(e.get("t"))]
    if valid and valid[0]["t"] > 0 and valid[-1].get("is") != "ok":
        warnings.append(f"{path}.status: the first period starts ok but every later one starts "
                        f"{valid[-1].get('is')} (carried over the seam); add a status at t 0")


# --- compile -----------------------------------------------------------------------------------------------------------

def compile(script, layout, docs_dir: Optional[str] = None) -> list[dict]:
    """The event stream every player replays, in time order (one period for a loop):
    ``{"t", "control", "kind": "push" | "status" | "act" | "connection", ...}``. A push carries ``value`` and
    ``frame``: the hub payload its sync binding listens for (carterkit's Hub.frame_for), or None with ``wire`` saying
    why no frame drives it (a phone replays only frames). Raises DriveError when :func:`check` finds problems."""
    problems, _ = check(script, layout, docs_dir)
    if problems:
        raise DriveError(problems)
    from .hub import Hub, HubError
    s = load(script)
    lay = _layout_dict(layout)
    hub = Hub(lay)
    events: list[tuple] = []
    for n, e in enumerate(s.get("connection") or []):
        events.append((e["t"], 0, n, merged({"t": e["t"], "kind": "connection"}, {k: v for k, v in e.items() if k != "t"})))
    for order, (cid, spec) in enumerate((s.get("controls") or {}).items()):
        for e in spec.get("status") or []:
            events.append((e["t"], 1, order, merged({"t": e["t"], "control": cid, "kind": "status"},
                                                     {k: v for k, v in e.items() if k != "t"})))
        for p in spec.get("pushes") or []:
            ev = {"t": p["t"], "control": cid, "kind": "push", "value": p["v"]}
            try:
                ev["frame"] = hub.frame_for(cid, p["v"])
            except HubError as err:
                ev["frame"] = None
                ev["wire"] = str(err)
            events.append((p["t"], 2, order, ev))
        for a in spec.get("acts") or []:
            events.append((a["t"], 3, order, {"t": a["t"], "control": cid, "kind": "act", "act": a["act"]}))
    return [e for *_, e in sorted(events, key=lambda x: x[:3])]


# --- default motion --------------------------------------------------------------------------------------------------

def default_script(layout, docs_dir: Optional[str] = None, seconds: float = DEFAULT_SECONDS) -> tuple[dict, list[str]]:
    """A looping script for every control in `layout`, from its doc alone: empty, then the io sample, its next, the
    sample again; a control that only sends gets its first act. Returns (script, warnings: what the docs lack)."""
    docs = _docs_by_type(docs_dir)
    controls: dict[str, dict] = {}
    warnings: list[str] = []
    for cid, control in _controls(_layout_dict(layout)).items():
        io = (docs.get(control["type"]) or {}).get("io") or {}
        receives, emits = io.get("receives") or [], io.get("emits") or []
        if receives:
            sample = _sample(io, receives[0].get("receives"))
            if sample is None:
                warnings.append(f"{cid} ({control['type']}): no io sample; it stays empty")
            elif sample.get("into"):
                warnings.append(f"{cid} ({control['type']}): its sample fills '{sample['into']}', not a pushed value")
            else:
                values = [sample["sample"]] + ([sample["next"], sample["sample"]] if "next" in sample else [])
                controls[cid] = {"pushes": [{"t": t, "v": v} for t, v in zip(_DEFAULT_PUSH_TIMES, values)]}
                if "next" not in sample:
                    warnings.append(f"{cid} ({control['type']}): no io next; it shows the sample and holds")
        elif emits:
            when = "tap" if any(e["when"] == "tap" for e in emits) else emits[0]["when"]
            controls[cid] = {"acts": [{"t": _DEFAULT_ACT_TIME, "act": when}]}
    return {"drive": FORMAT_VERSION, "seconds": seconds, "loop": True, "controls": controls}, warnings


# --- players -----------------------------------------------------------------------------------------------------------

def to_scene(script, layout, seconds: Optional[float] = None, docs_dir: Optional[str] = None) -> dict:
    """The render scene's inputs: ``{"data": {id: {pushes, status, emptyFirst}}, "connection": [...]}``, to merge into
    a scene file. A loop is unrolled to cover `seconds` (default: one period). Acts are not scene inputs yet.
    For a film through CAR-TER's AUTO_REPLAY steps (scripts/scene-check.sh --steps FEED OUT --seconds P --loop), pass
    one period (the default) and let the replay loop natively rather than unrolling here."""
    problems, _ = check(script, layout, docs_dir)
    if problems:
        raise DriveError(problems)
    s = load(script)
    period = float(s["seconds"])
    total = float(seconds) if seconds is not None else period
    repeats = max(1, math.ceil(total / period - 1e-9)) if s.get("loop") else 1

    def unroll(entries, keep):
        out = []
        for k in range(repeats):
            for e in entries:
                t = e["t"] + k * period
                if t <= total + 1e-9:
                    out.append(merged({"t": round(t, 6)}, {x: e[x] for x in keep(e)}))
        return out

    data: dict[str, dict] = {}
    for cid, spec in (s.get("controls") or {}).items():
        d: dict[str, Any] = {}
        if spec.get("pushes"):
            d["pushes"] = unroll(spec["pushes"], lambda _: ["v"])
        if spec.get("status"):
            d["status"] = unroll(spec["status"], lambda e: [k for k in e if k != "t"])
        if "emptyFirst" in spec:
            d["emptyFirst"] = spec["emptyFirst"]
        if d:
            data[cid] = d
    out: dict[str, Any] = {"data": data}
    if s.get("connection"):
        out["connection"] = unroll(s["connection"], lambda e: [k for k in e if k != "t"])
    return out


async def play(script, layout, send, *, loops: Optional[int] = None, sleep=None, clock=None, out=None,
               docs_dir: Optional[str] = None) -> int:
    """Replay the script on a live phone: each push's value through ``await send(control_id, value)`` (Hub.push with
    force, which sends the frame its sync binding listens for) at its time; a loop repeats every `seconds`, `loops`
    times (None: until cancelled). Status and connection are not wire events (the app derives them from what does or
    does not arrive) and acts are the user's, so those are skipped and named once, as are pushes no hub frame can
    carry. Returns the number of pushes sent. `sleep` and `clock` are asyncio.sleep and time.monotonic unless given."""
    import asyncio
    import time
    sleep = sleep or asyncio.sleep
    clock = clock or time.monotonic
    say = out or (lambda _: None)
    stream = compile(script, layout, docs_dir)
    s = load(script)
    period = float(s["seconds"])
    skipped = sorted({e["kind"] for e in stream if e["kind"] != "push"})
    if skipped:
        say(f"not sent: {', '.join(skipped)} (status and connection follow from what arrives; acts are the user's)")
    unframed = sorted({e["control"] for e in stream if e["kind"] == "push" and e["frame"] is None})
    if unframed:
        say(f"not sent: pushes to {', '.join(unframed)} (no hub frame drives them)")
    pushes = [e for e in stream if e["kind"] == "push" and e["frame"] is not None]
    sent, n, start = 0, 0, clock()
    while True:
        base = start + n * period
        for e in pushes:
            delay = base + e["t"] - clock()
            if delay > 0:
                await sleep(delay)
            await send(e["control"], e["value"])
            sent += 1
        n += 1
        if not s.get("loop") or (loops is not None and n >= loops) or not pushes:
            return sent
