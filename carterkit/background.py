"""The layout `background` block: what a layout may ask the phone to do while the app is
closed or behind (app doc background.md). One rule set, used by `validate` (findings) and
by `Layout.background` (raises on an error-level finding).

    "background": [
      {"type": "location.visits", "send": {"hub": "tracker", "event": "visit"}},
      {"type": "sensors.motion", "interval": 30, "send": {...}, "store": "motion"},
      {"type": "audio.playback", "keepAlive": true}
    ]
"""

from __future__ import annotations

import math

#: Types the app runs. `kind` decides when it runs: a wake type relaunches the app for
#: seconds, a keeper keeps it running, a passenger runs only beside a keeper or in front.
TYPES = {
    "location.visits": "wake", "location.travel": "wake", "location.places": "wake",
    "location.continuous": "keeper", "location.live": "keeper", "audio.playback": "keeper",
    "sensors.motion": "passenger", "sensors.barometer": "passenger",
    "sensors.heading": "passenger", "sensors.device": "passenger",
    "sensors.activity": "passenger", "sensors.steps": "passenger",
    "sensors.network": "passenger", "sensors.headphones": "passenger",
}
#: Types the app decodes and ignores (background.md, "Not shipped").
NOT_SHIPPED = {"hub.push", "refresh"}
INTERVAL_MIN, INTERVAL_MAX = 1, 3600
#: iOS monitors at most this many regions per app, across every layout.
PLACE_LIMIT = 20


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _keepable(kind: str) -> bool:
    return kind == "audio.playback" or kind.startswith("sensors.")


def _place_issues(place, where: str) -> list[tuple[str, str, str]]:
    if not isinstance(place, dict):
        return [("error", where, "a place must be an object: {name, latitude, longitude, radius}")]
    out = []
    lat, lon = place.get("latitude"), place.get("longitude")
    if not isinstance(lat, (int, float)) or not _number(lat) or not -90 <= lat <= 90:
        out.append(("error", where, f"latitude must be a number from -90 to 90, got {lat!r}"))
    if not isinstance(lon, (int, float)) or not _number(lon) or not -180 <= lon <= 180:
        out.append(("error", where, f"longitude must be a number from -180 to 180, got {lon!r}"))
    radius = place.get("radius")
    if radius is not None and (not _number(radius) or radius <= 0):
        out.append(("error", where, f"radius must be a positive number of metres, got {radius!r}"))
    if "name" in place and not isinstance(place["name"], str):
        out.append(("error", where, "name must be a string"))
    return out


def entry_issues(entry, where: str) -> list[tuple[str, str, str]]:
    """(severity, where, detail) for one registration."""
    if not isinstance(entry, dict):
        return [("error", where, "a background entry must be an object with a 'type'")]
    kind = entry.get("type")
    if kind in NOT_SHIPPED:
        return [("warn", where, f"type '{kind}' is not shipped: the app loads the layout and ignores this entry")]
    if kind not in TYPES:
        return [("error", where, f"type {kind!r} is not one of {sorted(TYPES)}")]
    out = []
    send, store = entry.get("send"), entry.get("store")
    if send is not None:
        ok = isinstance(send, dict) and all(isinstance(send.get(k), str) and send.get(k) for k in ("hub", "event"))
        if not ok:
            out.append(("error", where, "send must be {\"hub\": <hub name>, \"event\": <msg_type>}"))
    if store is not None and (not isinstance(store, str) or not store):
        out.append(("error", where, "store must be the name of a local-store collection"))
    if send is None and store is None and kind != "audio.playback":
        out.append(("warn", where, f"'{kind}' has no send and no store: its readings go nowhere"))
    interval = entry.get("interval")
    if interval is not None:
        if not _number(interval):
            out.append(("error", where, f"interval must be a number of seconds, got {interval!r}"))
        elif TYPES[kind] != "passenger":
            out.append(("info", where, f"interval is only used by sensors.* types; '{kind}' ignores it"))
        elif not INTERVAL_MIN <= interval <= INTERVAL_MAX:
            out.append(("warn", where, f"interval {interval} is outside {INTERVAL_MIN}-{INTERVAL_MAX} s; "
                                       "the app holds it to that range"))
    keep = entry.get("keepAlive")
    if keep is not None:
        if not isinstance(keep, bool):
            out.append(("error", where, "keepAlive must be true or false"))
        elif keep and not _keepable(kind):
            out.append(("info", where, f"keepAlive applies to audio.playback and sensors.* types; '{kind}' ignores it"))
    places = entry.get("places")
    if kind == "location.places":
        if not isinstance(places, list) or not places:
            out.append(("warn", where, "location.places needs a 'places' list; without one nothing is watched"))
        else:
            for i, place in enumerate(places):
                out.extend(_place_issues(place, f"{where}.places[{i}]"))
    elif places is not None:
        out.append(("warn", where, f"places belongs to location.places; '{kind}' ignores it"))
    return out


def _place_key(place) -> tuple:
    return (place.get("name"), place.get("latitude"), place.get("longitude"), place.get("radius"))


def block_issues(block) -> list[tuple[str, str, str]]:
    """(severity, where, detail) for a whole `background` block (a list)."""
    out, seen, places = [], set(), set()
    for i, entry in enumerate(block):
        where = f"background[{i}]"
        out.extend(entry_issues(entry, where))
        if not isinstance(entry, dict):
            continue
        kind = entry.get("type")
        if kind in TYPES and kind in seen:
            out.append(("warn", where, f"type '{kind}' is listed twice; the app keeps one registration per type"))
        seen.add(kind)
        if kind == "location.places" and isinstance(entry.get("places"), list):
            places.update(_place_key(p) for p in entry["places"] if isinstance(p, dict))
    if len(places) > PLACE_LIMIT:
        out.append(("error", "background", f"{len(places)} places: {PLACE_LIMIT} is the most iOS allows "
                                           "across every layout on the phone"))
    return out
