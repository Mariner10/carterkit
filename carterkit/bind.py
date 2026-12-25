"""Helpers that build the (verbose, easy-to-get-wrong) sync / action / connection
dicts controls use. Shapes mirror the bundled ControlDocs (sync.md, actions.md).

    from carterkit import bind
    bind.listen("cpu", filter={"msg_type": "telemetry"})
    bind.command("set_power", payload={"state": "{{value}}"})
    bind.connection("ws://192.168.1.50:8765", channel="home")

The one wire fact everything here encodes: the relay dispatches ONLY its own verbs
(`WIRE_VERBS` plus housekeeping like `ping`). An action whose `event` is any other
name is silently dropped at the relay — the control does nothing. Commands therefore
ride `broadcast_request` with the command name as the payload's `msg_type`, and the
server demuxes on that (`Hub.on` does it automatically).
"""
from __future__ import annotations

import re

from . import sensors as _sensors

#: The only frame types the relay forwards between peers. An action's `event`
#: must be one of these (or be built by :func:`command`) to go anywhere.
WIRE_VERBS = ("broadcast_request", "route_msg", "route_msg_noreply")

#: Frame types the relay itself answers (housekeeping) — legal, but not data-plane.
#: `identify` re-identifies the sender (name/channel switching from a control).
RELAY_SERVICE_VERBS = ("ping", "handshake", "status_request", "get_nodes", "identify")


def listen(value_path: str, *, event: str = "broadcast", filter: dict | None = None,
           method: str = "meshsocket") -> dict:
    """A `sync` entry: subscribe to `event`, match `filter`, extract `value_path`
    (dot-notation). Returns one sync dict — controls take a list of them."""
    s: dict = {"method": method, "type": "listen", "event": event, "valuePath": value_path}
    if filter is not None:
        s["filter"] = filter
    return s


def action(event: str, *, payload: dict | None = None, mode: str = "broadcast",
           method: str = "meshsocket") -> dict:
    """A raw `action` dict: fire the frame `event` on tap/change. `mode` is
    "broadcast" (fire and forget) or "request" (await reply). `payload` strings
    support `{{value}}`.

    This is the power-user escape hatch — `event` goes on the wire as the frame
    type verbatim, so it must be a relay verb (`WIRE_VERBS`) to be forwarded.
    For a named command, use :func:`command` instead."""
    if mode not in ("broadcast", "request"):
        raise ValueError(f"mode must be 'broadcast' or 'request', got {mode!r}")
    a: dict = {"method": method, "mode": mode, "event": event}
    if payload is not None:
        a["payload"] = payload
    return a


def expand(group_id: str) -> dict:
    """An `action` that opens group `group_id`'s expanded view (app-local, no transport).
    From a control inside a list row, pass the list's id to open that row."""
    return {"expand": group_id}


def collapse(group_id: str) -> dict:
    """An `action` that closes the expanded view opened from `group_id`."""
    return {"collapse": group_id}


def toggle_expand(group_id: str) -> dict:
    """An `action` that opens `group_id`'s expanded view, or closes it when open."""
    return {"toggleExpand": group_id}


def place(ref: str, position, span=None, **overlay) -> dict:
    """An `expand.children` placement: move the group's child `ref` to `position`
    (and `span`) while expanded; extra keywords (a bigger `size`, another `style`)
    are laid over it. Controls that exist only when expanded are plain dicts with a `type`."""
    p: dict = {"ref": ref, "position": list(position)}
    if span is not None:
        p["span"] = list(span)
    p.update(overlay)
    return p


def expand_block(*, trigger=None, style: str | None = None, grid: dict | None = None,
                 children: list | None = None, title: str | None = None) -> dict:
    """A group's `expand` block (pass to ``ui.group(expand=...)``). `trigger` is
    ``"tap"|"hold"|"both"|"none"``, a control id, or a list mixing them; `style` is
    ``"fullScreen"`` or ``"sheet"``; `children` mixes :func:`place` placements and
    expanded-only controls."""
    if style is not None and style not in ("fullScreen", "sheet"):
        raise ValueError(f"style must be 'fullScreen' or 'sheet', got {style!r}")
    e: dict = {}
    for k, v in (("trigger", trigger), ("style", style), ("grid", grid),
                 ("children", children), ("title", title)):
        if v is not None:
            e[k] = list(v) if k == "children" else v
    return e


def command(name: str, *, payload: dict | None = None, method: str = "meshsocket") -> dict:
    """An `action` for a named command that actually crosses the relay.

    Compiles to `broadcast_request` with `name` as the payload's `msg_type` — the
    fan-out shape every server can demux on (`Hub.on(handle)` derives it back).
    Default payload adds `{"value": "{{value}}"}` so the control's value rides
    along; pass `payload=` to replace that (the `msg_type` key always stays the
    command name).

    There is deliberately no request/reply variant: the relay only routes replies
    for `route_msg`, which needs a live `target_id` no layout can know at author
    time. Use the round-trip idiom instead — fire the command, and `listen=` for
    the state broadcast the server sends back."""
    body = dict(payload) if payload is not None else {"value": "{{value}}"}
    body["msg_type"] = name
    return {"method": method, "mode": "broadcast", "event": "broadcast_request",
            "payload": body}


#: The phone's sensors a control can bind (see sensors.md). Dotted keys pick a reading
#: (`motion.roll`); a bare name is shorthand for its `.value`.
SENSOR_PIPELINES = _sensors.NAMES


def sensor(name: str, *, value_path: str | None = None) -> dict:
    """A `sync` entry bound to a device sensor — no backend needed (the app streams
    the reading locally). `name` is a sensor or one of its readings (`"heading"`,
    `"motion.roll"`, `"steps.distance_m"`); one the page does not list is a ValueError
    that names the valid ones. See sensors.md."""
    wrong = _sensors.problem(name)
    if wrong:
        raise ValueError("sensor: " + wrong)
    s: dict = {"method": "sensor", "sensor": name}
    if value_path is not None:
        s["valuePath"] = value_path
    return s


def mqtt(topic: str, *, value_path: str = "", filter: dict | None = None,
         source: str | None = None) -> dict:
    """A `sync` entry that subscribes an MQTT topic (see sources.md). `value_path`
    extracts from a JSON payload (leave empty for bare number/bool/string payloads);
    `source` names the declared broker (omit when the layout has exactly one)."""
    s: dict = {"method": "mqtt", "topic": topic}
    if value_path:
        s["valuePath"] = value_path
    if filter is not None:
        s["filter"] = filter
    if source is not None:
        s["source"] = source
    return s


def mqtt_publish(topic: str, *, payload="{{value}}", retain: bool | None = None,
                 source: str | None = None) -> dict:
    """An `action` that publishes to an MQTT topic. String payloads publish raw bytes
    (`ON`, not `"ON"`); objects publish as JSON. `{{value}}` rides the control value."""
    a: dict = {"method": "mqtt", "topic": topic, "payload": payload}
    if retain is not None:
        a["retain"] = retain
    if source is not None:
        a["source"] = source
    return a


def http(path: str | None = None, *, url: str | None = None, interval: float | None = None,
         value_path: str = "", filter: dict | None = None, source: str | None = None) -> dict:
    """A `sync` entry that polls an HTTP endpoint (see sources.md). Give `path`
    (against a source's baseURL) or an absolute `url`; `interval` is seconds."""
    if not path and not url:
        raise ValueError("http() needs a 'path' (against a source baseURL) or an absolute 'url'")
    s: dict = {"method": "http"}
    if path:
        s["path"] = path
    if url:
        s["url"] = url
    if interval is not None:
        s["interval"] = interval
    if value_path:
        s["valuePath"] = value_path
    if filter is not None:
        s["filter"] = filter
    if source is not None:
        s["source"] = source
    return s


def http_request(path: str | None = None, *, url: str | None = None,
                 http_method: str | None = None, payload=None, source: str | None = None) -> dict:
    """An `action` that fires an HTTP request. `http_method` defaults to POST when a
    payload is present, else GET. Object payloads send as JSON, strings as text."""
    if not path and not url:
        raise ValueError("http_request() needs a 'path' or an absolute 'url'")
    a: dict = {"method": "http"}
    if path:
        a["path"] = path
    if url:
        a["url"] = url
    if http_method is not None:
        a["httpMethod"] = http_method
    if payload is not None:
        a["payload"] = payload
    if source is not None:
        a["source"] = source
    return a


def local(collection: str, *, where: dict | None = None, group_by=None, aggregate=None,
          order_by=None, limit: int | None = None, value_path: str | None = None,
          source: str | None = None) -> dict:
    """A `sync` entry that reads the on-device local store (see local-store.md).
    `collection` names a declared collection or view; the other keywords are the query
    stage — `where` (JSON operator object), `group_by` (field name or
    ``{"field", "bucket"|"width"}``), `aggregate` (``"count"`` or ``{"op", "field"}``),
    `order_by` (``"title"`` / ``"-finished"`` or a list), `limit` (1..1000). Leave
    `value_path` empty for the store's default (`value` / whole payload / `rows`);
    `source` names the store when the layout declares several."""
    s: dict = {"method": "local", "collection": collection}
    if where is not None:
        s["where"] = where
    if group_by is not None:
        s["groupBy"] = group_by
    if aggregate is not None:
        s["aggregate"] = aggregate
    if order_by is not None:
        s["orderBy"] = order_by
    if limit is not None:
        s["limit"] = limit
    if value_path:
        s["valuePath"] = value_path
    if source is not None:
        s["source"] = source
    return s


def derive(source) -> dict:
    """A `sync` entry that shows a value the phone computes from the layout's
    top-level `derive` block (see derive.md). `source` is the derive id or the
    ref ``Layout.derive`` returned. No event, filter or valuePath: the value never
    travels on the wire."""
    frm = getattr(source, "id", source)
    if not isinstance(frm, str) or not frm:
        raise ValueError("bind.derive needs a derive id")
    return {"method": "derive", "from": frm}


def local_op(op: str, collection: str, *, id: str | None = None, set: dict | None = None,
             field: str | None = None, by=None, source: str | None = None) -> dict:
    """An `action` that writes the local store: `op` is insert / update / upsert /
    delete / select; `id` a literal or token (``"{{selected}}"``); `set` maps declared
    fields to values (``"{{value}}"`` rides the control value). `select` with ``id=None``
    clears the cursor. On a ``singleton: true`` collection (one row): ``set`` (with
    `set`), ``increment`` / ``decrement`` (`field`, optional `by`, default 1) and
    ``toggle`` (a bool `field`). No wire, no server — the app commits it itself."""
    a: dict = {"method": "local", "op": op, "collection": collection}
    if id is not None or op == "select":
        a["id"] = id
    if set is not None:
        a["set"] = set
    if field is not None:
        a["field"] = field
    if by is not None:
        a["by"] = by
    if source is not None:
        a["source"] = source
    return a

#: The `{{secret:name}}` token grammar (the app's `TokenContext`): the key is
#: everything up to the first ``}}``. `secret.name` is the same token.
SECRET_TOKEN = re.compile(r"\{\{secret[:.](.*?)\}\}")
_SECRET_NAME = re.compile(r"^[A-Za-z0-9_.\-]+$")


def secret(name: str) -> str:
    """The `{{secret:name}}` placeholder for a credential the phone keeps in its
    Keychain. Put it where the credential goes (a source's ``headers`` / MQTT
    ``password``, an action ``payload`` or url path) instead of the literal value,
    and declare it with ``Layout.secret(name, ...)``. The app fills it in when the
    request goes out, only for a destination the declaration allows (see
    layout-config.md#Secrets)::

        ui.source_http("ha", "https://ha.local:8123",
                       headers={"Authorization": "Bearer " + bind.secret("ha_token")})
        ui.secret("ha_token", label="Home Assistant token", kind="token")
    """
    if not isinstance(name, str) or not _SECRET_NAME.match(name):
        raise ValueError(f"secret name must be letters, digits, '_', '-' or '.', got {name!r}")
    return "{{secret:" + name + "}}"


def secret_names(value) -> list[str]:
    """Every `{{secret:name}}` name in a string or JSON tree, first-seen order."""
    out: list[str] = []
    stack = [value]
    while stack:
        node = stack.pop()
        if isinstance(node, str):
            for m in SECRET_TOKEN.finditer(node):
                if m.group(1) not in out:
                    out.append(m.group(1))
        elif isinstance(node, dict):
            stack.extend(reversed(list(node.values())))
        elif isinstance(node, list):
            stack.extend(reversed(node))
    return out


def connection(url: str | None, *, channel: str = "home", name: str = "CAR-TER",
               role: str = "controller", token: str | None = None,
               hub: str | None = None, mode: str | None = None,
               e2ee_key: str | None = None, can_broadcast: bool | None = None) -> dict:
    """A layout `connection` block (relay URL + identity). `hub` names the mesh
    identity of the server that will drive this layout (`Layout.serve` adopts it),
    so both sides of the contract live in one artifact.

    `mode="room"` + `e2ee_key` (base64 group key, emitted as `e2eeKey`) author the
    Connect+ room shape — see `carterkit.connection.Connection.layout_block`, whose
    output this mirrors. In a room, `url=None` omits the URL entirely: the app dials
    its own Connect+ relay with its own account session, and a raw url/token here
    would make it hand the wrong credential to the wrong host (reconnect loop)."""
    conn: dict = {"identity": {"name": name, "channel": channel, "role": role}}
    if e2ee_key is not None:
        from .e2ee import decode_key_b64
        decode_key_b64(e2ee_key)          # strict base64, exactly 32 bytes — or ValueError
    if url is not None:
        conn["url"] = url
    if token is not None:
        conn["token"] = token
    if hub is not None:
        conn["hub"] = hub
    if e2ee_key is not None:
        conn["mode"] = mode or "room"
        conn["e2eeKey"] = e2ee_key
    elif mode is not None:
        conn["mode"] = mode
    if can_broadcast is not None:
        conn["identity"]["can_broadcast"] = can_broadcast
    return conn


#: Control types a person changes or taps: each one sends (its value rides as ``value``).
INPUT_TYPES = frozenset({
    "button", "stepper", "slider", "toggle", "segmentedControl", "picker", "textInput", "datePicker", "colorPicker",
    "knob", "sortboard", "pinboard", "touchpad", "joystick", "dpad"})
_VALUE_KEYS = frozenset({"defaultValue", "value", "rows", "sync", "action", "longPressAction", "sampleValues"})


def _glob(pattern: str, s: str) -> bool:
    """``*`` matches any run of characters (the formatted parts of an f-string id)."""
    parts = pattern.split("*")
    if len(parts) == 1:
        return s == pattern
    if not (s.startswith(parts[0]) and s.endswith(parts[-1])) or len(s) < len(parts[0]) + len(parts[-1]):
        return False
    i = len(parts[0])
    for p in parts[1:-1]:
        j = s.find(p, i, len(s) - len(parts[-1]))
        if j < 0:
            return False
        i = j + len(p)
    return True


def controls_of(layout: dict) -> list:
    """Every dict with an id under the layout's tabs (groups, panels, expand blocks included), not walking into
    values, bindings or actions."""
    found: list = []

    def walk(o) -> None:
        if isinstance(o, dict):
            if isinstance(o.get("id"), str) and o["id"] and isinstance(o.get("type"), str):
                found.append(o)
            for k, v in o.items():
                if k not in _VALUE_KEYS:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk([t for t in layout.get("tabs") or [] if isinstance(t, dict)])
    return found


def _matches(names, cid: str) -> bool:
    """Is ``cid`` one of ``names``: an id, or a pattern such as ``"cell-*"``? A pattern must start with written
    text (``"*_*"`` from ``f"{side}_{i}"`` says nothing about which controls it means)."""
    for n in names:
        if "*" not in n:
            if n == cid:
                return True
        elif re.match(r"[A-Za-z0-9]", n) and _glob(n, cid):
            return True
    return False


def wire_by_id(layout: dict, pushed=(), handled=()) -> list:
    """Wire a hand-written layout to its layout logic by control id, the way ``listen=`` / ``send=`` do in the
    Python form. A control the logic pushes to (``pushed``: ids, or patterns such as ``"cell-*"``) with no
    ``sync`` listens on ``listen(id)``; a control it handles (``handled``, from ``@hub.on("id")``) with no
    ``action`` sends ``command(id)``, its value riding as ``value``. Each key is filled only where the control
    has none; a group or a control holding panels is never wired, and a control the logic never names keeps
    working on its own. Changes ``layout`` in place; returns the ids it wired."""
    pushed, handled = list(pushed), list(handled)
    wired = []
    for c in controls_of(layout):
        cid, did = c["id"], False
        if c["type"] == "group" or "children" in c or "panels" in c:
            continue                                         # holds controls; never pushed or handled itself
        if "action" not in c and _matches(handled, cid):
            c["action"] = command(cid)
            did = True
        if "sync" not in c and _matches(pushed, cid):
            c["sync"] = [listen(cid)]
            did = True
        if did:
            wired.append(cid)
    return wired


def _id_shape(node):
    """A control id written in the source: the text, or a pattern such as ``"cell-*"`` for an f-string, a ``%``
    format, ``"cell-{}".format(i)`` or a ``+`` of text and values; None when nothing of it is written out."""
    import ast
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        text = "".join(v.value if isinstance(v, ast.Constant) else "*" for v in node.values)
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant) \
            and isinstance(node.left.value, str):
        text = re.sub(r"%[-+ #0-9.]*[a-zA-Z]", "*", node.left.value)
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format" \
            and isinstance(node.func.value, ast.Constant) and isinstance(node.func.value.value, str):
        text = re.sub(r"\{[^{}]*\}", "*", node.func.value.value)
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = _id_shape(node.left), _id_shape(node.right)
        text = (a or "*") + (b or "*")
    else:
        return None
    while "**" in text:
        text = text.replace("**", "*")
    return text if text.strip("*") else None


def logic_refs(source: str) -> tuple:
    """The controls a script names by a written id: ``(pushed, handled)``. ``hub.push("t", v)`` pushes ``"t"``,
    ``hub.push(f"cell-{i}", v)`` the pattern ``"cell-*"``; ``@hub.on("go")`` handles ``"go"`` (not
    ``hub.peers.on``, whose names are topics). An id held in a variable is not seen."""
    import ast
    pushed, handled = set(), set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return pushed, handled
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        f, recv = node.func, node.func.value
        peers = (isinstance(recv, ast.Attribute) and recv.attr == "peers") or \
            (isinstance(recv, ast.Name) and recv.id == "peers")
        if f.attr == "push" and len(node.args) >= 2:
            shape = _id_shape(node.args[0])
            if shape:
                pushed.add(shape)
        elif f.attr == "on" and len(node.args) == 1 and not peers:
            shape = _id_shape(node.args[0])
            if shape:
                handled.add(shape)
    return pushed, handled
