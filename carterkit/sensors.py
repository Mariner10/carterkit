"""The phone's sensors: their names and readings, and one shape for a reading however it left the phone.

The names come from the app's own page (``carterkit doc sensors``): ``sensor_table.py`` is generated
from it when the ControlDocs are vendored, so nothing here or elsewhere in the kit lists sensors by hand.

A reading leaves the phone by one of three routes, and :func:`receive` gives the same dict for all of them:

- ``"publisher"``: the layout's ``publishers``, while it is open (``msg_type: "sensor"``);
- ``"background"``: a ``background`` entry with a ``send``, as a message of the type its ``event`` names;
- ``"service"``: a device service the person turned on (``msg_type: "carter_telemetry"``).

``@hub.sensor("steps")`` and ``@layout.sensor("steps")`` are called with that dict.
"""
from .sensor_table import ROWS

PUBLISHER, BACKGROUND, SERVICE = "publisher", "background", "service"

#: Every sensor, in the order of the page.
NAMES = tuple(row[0] for row in ROWS if "." not in row[0])

_ROWS = {row[0]: row for row in ROWS}
_READINGS = {}
for _row in ROWS:
    if "." in _row[0]:
        _READINGS.setdefault(_row[0].split(".", 1)[0], []).append(_row[0].split(".", 1)[1])


def readings(sensor):
    """The reading keys of one sensor, its headline first: ``readings("steps")[0]`` is ``"steps"``."""
    return tuple(_READINGS[sensor])


def describe(name):
    """What a control bound to ``name`` shows: ``{"name", "valueType", "unit"}`` (``unit`` None without one).
    ``name`` is a sensor (``"steps"``) or one of its readings (``"steps.distance_m"``)."""
    wrong = problem(name)
    if wrong:
        raise ValueError(wrong)
    row = _ROWS[name[:-6] if name.endswith(".value") else name]
    return {"name": row[1], "valueType": row[2], "unit": row[3]}


def problem(name):
    """Why ``name`` cannot be bound to a control, in words that name the valid ones; None when it can.
    ``"steps"`` and ``"steps.value"`` are the same: the sensor's headline reading."""
    if not isinstance(name, str) or not name:
        return "give the sensor's name, like \"heading\" or \"motion.roll\""
    sensor, dot, reading = name.partition(".")
    if sensor not in _READINGS:
        return "no phone sensor '%s'; they are: %s" % (sensor, ", ".join(NAMES))
    if dot and reading != "value" and reading not in _READINGS[sensor]:
        return "the sensor '%s' has no reading '%s'; it has: %s" % (sensor, reading, ", ".join(_READINGS[sensor]))
    return None


def of_background(kind):
    """The sensor whose readings a ``background`` type sends (``"sensors.steps"`` -> ``"steps"``, every
    ``location.*`` type -> ``"location"``), or None."""
    if not isinstance(kind, str):
        return None
    group, _, name = kind.partition(".")
    if group == "location":
        return "location"
    return name if group == "sensors" and name in _READINGS else None


# ─── one reading, whichever way it came ──────────────────────────────────────

#: What the app adds around a sensor's own fields, on any route. Everything else is in ``values``.
_ENVELOPE = ("msg_type", "sensor", "device", "device_id", "value", "ts_ms", "observed_at_ms", "queued_at_ms", "event_id",
             "service_id", "schema_version", "layout_id", "layout_name", "usable", "importance", "freshness_s",
             "missing_optional_inputs")


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e17


def _route(frame):
    kind = frame.get("msg_type")
    if kind == "sensor":
        return PUBLISHER
    if kind == "carter_telemetry":
        return SERVICE
    # A background record is a message of the author's own type: what the app adds to it tells it apart.
    if "event_id" in frame and "service_id" in frame and "observed_at_ms" in frame:
        return BACKGROUND
    return None


def _fill(out, name):
    """The names a control binds, where a reading from the background or a device service has only its own
    (CAR-TER 2.0.4 sends both; an older app does not)."""
    if name == "location":
        for ours, theirs in (("accuracy", "horizontal_accuracy_m"), ("altitude", "altitude_m")):
            if out.get(ours) is None and out.get(theirs) is not None:
                out[ours] = out[theirs]
        speed = out.get("speed")
        if _number(speed) and speed >= 0:
            out.setdefault("speedKmh", speed * 3.6)
            out.setdefault("speedMph", speed * 2.23694)
    elif name == "activity":
        batch = out.get("activities")
        if "activity" not in out and isinstance(batch, list) and batch and isinstance(batch[-1], dict):
            for key in batch[-1]:
                out.setdefault(key, batch[-1][key])


def receive(frame):
    """One sensor reading from a frame of any of the three routes, or None when the frame is not one.

    The answer is a new dict: the frame's own fields as they came, and on every route

    - ``sensor``: the sensor's name;
    - ``device_id``: the phone's own id, the same on every route: match one phone's readings by this. None on
      a publisher frame of CAR-TER 2.0.3 and older, which does not have it;
    - ``device``: on a publisher frame the layout's name for the phone, on the other two the phone's id, or None;
    - ``value``: the sensor's headline reading, or None when this reading does not have it;
    - ``observed_at_ms``: when it was taken (Unix time, milliseconds), or None;
    - ``ts_ms``: the same, except on a publisher's location frame, where it is when the frame was made;
    - ``values``: the sensor's own fields, without what the app adds around them;
    - ``route``: ``"publisher"``, ``"background"`` or ``"service"``.

    Frames from an older CAR-TER are read too: a missing time name or ``value`` is filled from what the
    frame has. A background record without ``sensor`` (CAR-TER 2.0.3 and older) gives None. A
    ``sensor_batch`` holds several readings; hand each of its ``readings`` here (the hub does)."""
    if not isinstance(frame, dict):
        return None
    name, route = frame.get("sensor"), _route(frame)
    if route is None or not isinstance(name, str) or not name:
        return None
    out = dict(frame)
    if route != PUBLISHER:
        _fill(out, name)
    if out.get("value") is None:
        out["value"] = out.get(_READINGS[name][0]) if name in _READINGS else None
    when = out.get("ts_ms") if _number(out.get("ts_ms")) else out.get("observed_at_ms")
    if not _number(when):
        when = None
    out["ts_ms"] = None if when is None else when if isinstance(when, int) else int(when + 0.5)
    if not _number(out.get("observed_at_ms")):
        out["observed_at_ms"] = out["ts_ms"]
    out.setdefault("device", None)
    if out.get("device_id") is None:
        out["device_id"] = None if route == PUBLISHER else out["device"]    # an older app: the id is in `device`
    out["values"] = {k: v for k, v in out.items() if k not in _ENVELOPE and k[:1] != "_"}
    out["route"] = route
    return out


def moment(reading):
    """The time two readings of one sample share: a location fix carries its own as ``timestamp_ms`` (an older
    app's publisher frame has it nowhere else), any other reading has ``observed_at_ms``. None without a time."""
    fix = reading["values"].get("timestamp_ms")
    if _number(fix):
        return int(fix)
    taken = reading["observed_at_ms"]
    return taken if taken is None or isinstance(taken, int) else int(taken + 0.5)


#: Rounded on the way out by one route and not by another, so they do not tell two samples apart.
_ROUNDED = ("latitude", "longitude", "lat", "lon")


def same(a, b):
    """True when two readings (from :func:`receive`) are one sample that came by two ways: the same sensor
    at the same moment, agreeing in every field both have. Two from one source are never the same: a
    layout's publisher may repeat itself, and a record sent again keeps its ``event_id``."""
    if a["sensor"] != b["sensor"] or moment(a) is None or moment(a) != moment(b):
        return False
    if a["route"] == b["route"] and (a["route"] == PUBLISHER or a.get("service_id") == b.get("service_id")):
        return False
    if a["device_id"] is not None and b["device_id"] is not None and a["device_id"] != b["device_id"]:
        return False                        # two phones
    if (a["value"] is None) != (b["value"] is None):
        return False                        # a visit or an arrival beside a fix
    both = [k for k in a["values"] if k in b["values"] and k not in _ROUNDED]
    if not both:
        return a["value"] == b["value"]
    return all(a["values"][k] == b["values"][k] for k in both)


def receipt(readings):
    """The message that tells the phone its device-service readings are stored, so it stops sending them:
    ``await hub.broadcast("telemetry_ack", sensors.receipt([reading]))``. Send it only for readings you have
    saved: the phone then drops its copy. The kit never sends one by itself.

    ``readings`` is a list of what :func:`receive` returns (or the frames themselves). Only device-service
    readings need an answer; those of the other two routes are left out."""
    ids = []
    for reading in readings:
        sent = reading.get("event_id")
        if sent is not None and _route(reading) == SERVICE and sent not in ids:
            ids.append(sent)
    return {"msg_type": "telemetry_ack", "status": "committed", "event_ids": ids}
