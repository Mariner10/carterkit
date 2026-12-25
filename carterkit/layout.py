"""A flat layout builder with live control handles — the ergonomic front door.

Controls are methods on the layout, ids are positional, bindings fold into kwargs,
and tabs/groups are context managers, so nesting reads the way Python nests:

    from carterkit.layout import Layout

    with Layout("Bench", cols=4, rows=4) as ui:
        ui.connect("ws://192.168.1.50:8765", channel="lab")

        with ui.tab("Main", icon="gauge"):
            cpu = ui.gauge("cpu", label="CPU", min=0, max=100, span=(2, 2),
                           listen="cpu", when={"msg_type": "metrics"})
            ui.status_light("warn", visible=cpu > 90)  # handle -> visibility cond
            ui.button("refresh", label="Refresh", send="refresh")

            with ui.group("Motors", span=(4, 2)) as motors:   # dynamic generation
                for i in range(4):
                    motors.slider(f"m{i}", min=0, max=255)

    ui.save("bench.json")

Every control method returns a :class:`Control` handle — use it as a binding target
(``visible=cpu > 90``) or to patch the control later (``cpu.update(max=200)``).

Binding sugar (folded into any control method):
    listen="cpu"                 -> sync that subscribes to the `cpu` value path
    when={"msg_type": "metrics"} -> filter on that listen
    event="telemetry"            -> the listen event (default "broadcast")
    send="refresh"               -> named command: compiles to a broadcast_request
                                    tagged msg_type="refresh" (the only shape the
                                    relay forwards; `Hub.on` demuxes it back)
    payload={"v": "{{value}}"}   -> command payload (default {"value": "{{value}}"})
For anything fancier (multiple syncs, custom shapes) pass `sync=[...]` / `action={...}`
built with `carterkit.bind` directly — they win over the sugar. There is no
request/reply sugar: replies can't ride the relay's fan-out, so use the round-trip
idiom (send= the command, listen= for the state broadcast the server answers with).

Dynamic groups have two senses, both first-class here:
  • author-time generation — build groups/controls in `for`/`if` (see above);
  • runtime injection — a group with ``dynamic="event"`` whose children are replaced
    live by a broadcast. Build that replacement payload with :class:`Fragment`.

Back-compat: the old fluent chain (``.connect().tab().add(build.x(), default_span=)``)
still works; the new style is just nicer. Auto-placement, id de-dup, and grid
bookkeeping come from LayoutBuffer; `.validate()` lints against the bundled catalog.
"""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

from . import bind as _bind
# By name, not `from . import controls`: the package also exports a function called `controls`.
from .controls import _resolve_type as _controls__resolve_type, control as _controls_control
from . import grid as _grid
from . import validate as _validate
from .buffer import LayoutBuffer, BufferError
from .typed import ScopeControls

if TYPE_CHECKING:
    from .hub import Hub

_OPS = {"gt": "gt", "ge": "gte", "lt": "lt", "le": "lte"}


class Condition:
    """A visibility condition: show/hide a control based on another's value.

    Usually built by comparing a control handle (``power > 50``, ``mode.eq("auto")``);
    serialises to the device's ``visible`` shape ``{when, operator, value}``."""

    def __init__(self, when: str, operator: str, value):
        self.when, self.operator, self.value = when, operator, value

    def to_dict(self) -> dict:
        return {"when": self.when, "operator": self.operator, "value": self.value}

    def __repr__(self) -> str:
        return f"<Condition {self.when} {self.operator} {self.value!r}>"

    # Conditions v2 (carter-c1n.18): combine with `&` (all), `|` (any), `~` (not).
    def __and__(self, other) -> "Condition":
        return CompoundCondition("all", [self, other])

    def __or__(self, other) -> "Condition":
        return CompoundCondition("any", [self, other])

    def __invert__(self) -> "Condition":
        return CompoundCondition("not", [self])


def _cond_dict(c):
    return c.to_dict() if isinstance(c, Condition) else c


class CompoundCondition(Condition):
    """An ``all``/``any``/``not`` node over conditions (or raw condition dicts).
    ``(power > 50) & mode.eq("auto")`` → ``{"all": [...]}``; nested same-kind nodes
    flatten, so ``a & b & c`` is one ``all`` of three."""

    def __init__(self, kind: str, parts: list):
        self.kind = kind
        flat: list = []
        for p in parts:
            if kind != "not" and isinstance(p, CompoundCondition) and p.kind == kind:
                flat.extend(p.parts)
            else:
                flat.append(p)
        self.parts = flat

    def to_dict(self) -> dict:
        if self.kind == "not":
            return {"not": _cond_dict(self.parts[0])}
        return {self.kind: [_cond_dict(p) for p in self.parts]}

    def __repr__(self) -> str:
        return f"<Condition {self.kind} {self.parts!r}>"


def ref(kind: str, key: str, operator: str, value) -> dict:
    """A raw conditions-v2 leaf: ``ref("selected", "plants", "ne", None)``."""
    return {"ref": {kind: key}, "operator": operator, "value": value}


class Control:
    """A handle to a placed control. Use it as a binding target or to patch the
    control after the fact. `==`/`!=` keep normal Python semantics on purpose —
    use `.eq()`/`.neq()` to build equality visibility conditions."""

    def __init__(self, scope: "_GridScope", d: dict):
        self._scope, self._d = scope, d

    @property
    def id(self) -> str:
        return self._d["id"]

    @property
    def ref(self) -> dict:
        """The underlying control dict (live — edits show in the layout)."""
        return self._d

    def update(self, **props) -> "Control":
        """Patch props in place (``None`` removes a key). Returns self."""
        for k, v in props.items():
            if v is None:
                self._d.pop(k, None)
            else:
                self._d[k] = v
        return self

    def _cond(self, op: str, other) -> Condition:
        return Condition(self.id, op, other)

    def __gt__(self, o):  return self._cond("gt", o)
    def __ge__(self, o):  return self._cond("gte", o)
    def __lt__(self, o):  return self._cond("lt", o)
    def __le__(self, o):  return self._cond("lte", o)

    def eq(self, o) -> Condition:  return self._cond("eq", o)
    def neq(self, o) -> Condition: return self._cond("neq", o)

    # ─── driving (live, via the layout's active Hub) ─────────────────────────
    def _hub(self):
        hub = getattr(self._scope._owner, "_active_hub", None)
        if hub is None:
            raise RuntimeError(
                "no active hub for this layout — create one with ui.serve(...) and "
                "enter it (`async with ui.serve() as hub:`) before driving controls")
        return hub

    async def push(self, value):
        """Drive this control live: broadcast the frame its sync binding listens
        for (needs an active `ui.serve()` hub)."""
        return await self._hub().push(self, value)

    def on(self, fn=None):
        """Handle this control's action (decorator-friendly): the demux is derived
        from the action binding (needs an active `ui.serve()` hub)."""
        return self._hub().on(self, fn)

    def __repr__(self) -> str:
        return f"<Control {self._d.get('type','?')} {self.id!r}>"


def _fallback_spec(fb, label=None, _hops: int = 0) -> dict:
    """Normalize `fallback=` (layout-config.md "Requires and fallback") into the object
    the app's decoder swaps in for a control type it doesn't know. Takes a control type
    name ("slider"), a dict, or a builder spec (`build.slider(id=..., ...)`). Drops
    id/position/span (the app gives the fallback the original's), copies the original's
    `label` onto a control fallback that has none, and normalizes a nested `fallback`
    the same way. Raises on a placed Control, an unknown type or a chain the app would
    never finish (more than validate.MAX_FALLBACK_DEPTH hops)."""
    if isinstance(fb, Control):
        raise TypeError("fallback= takes a control spec, not a placed control: pass a type "
                        "name, a dict like {'type': 'slider', ...}, or build.slider(id=..., ...)")
    if isinstance(fb, str):
        fb = {"type": fb}
    if not isinstance(fb, dict):
        raise TypeError(f"fallback= must be a type name or a control dict, not {type(fb).__name__}")
    if _hops >= _validate.MAX_FALLBACK_DEPTH:
        raise ValueError(f"a fallback chain may be at most {_validate.MAX_FALLBACK_DEPTH} "
                         f"hops; the app never reaches the rest")
    out = {k: v for k, v in fb.items() if k not in ("id", "position", "span")}
    t = out.get("type")
    if t != "group":
        resolved = _controls__resolve_type(t) if isinstance(t, str) else None
        if resolved is None:
            raise ValueError(f"fallback type {t!r} is not a known control type")
        out["type"] = resolved
        if label is not None and "label" not in out:
            out["label"] = label
    if out.get("fallback") is not None:
        out["fallback"] = _fallback_spec(out["fallback"], out.get("label", label), _hops + 1)
    return out


def _check_scale(scale):
    """grid.scale: "auto" or a number in 0.3-1.5."""
    if scale == "auto":
        return scale
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 0.3 <= scale <= 1.5:
        raise ValueError(f'scale must be "auto" or a number 0.3-1.5, got {scale!r}')
    return scale


class _GridScope(ScopeControls):
    """A placeable grid (a tab's children, a group's children, or a Fragment).

    Control methods resolve off the bundled catalog via attribute access
    (``scope.gauge(...)``); `owner` supplies global id de-dup."""

    def __init__(self, children: list, cols: int, rows: int, owner):
        self._children, self._cols, self._rows, self._owner = children, cols, rows, owner

    # ─── placement ───────────────────────────────────────────────────────────
    def _place(self, node: dict, position, span) -> None:
        sp = [int(span[0]), int(span[1])] if span else (node.get("span") or [1, 1])
        if span:
            node["span"] = sp
        if position is not None:
            node["position"] = [int(position[0]), int(position[1])]
            return
        slot = _grid.find_slot(self._children, self._cols, self._rows, sp)
        if slot is None:
            raise BufferError(
                f"no free {sp} slot in this {self._rows}x{self._cols} grid — grow it "
                f"(cols=/rows=) or pass position=")
        node["position"] = slot

    # ─── controls ────────────────────────────────────────────────────────────
    def _make(self, ctype: str, *, id=None, position=None, span=None,
              listen=None, when=None, event: str = "broadcast",
              send=None, request: bool = False, payload=None, sensor=None,
              sync=None, action=None, visible=None, enabled=None, pulse=None,
              fallback=None, **props) -> Control:
        syncs = list(sync) if sync else []
        if listen is not None:
            for v in ([listen] if isinstance(listen, str) else listen):
                syncs.append(_bind.listen(v, event=event, filter=when))
        if sensor is not None:
            # Bind to a device sensor (no backend). `sensor="heading"` / "motion.roll".
            for s in ([sensor] if isinstance(sensor, str) else sensor):
                syncs.append(_bind.sensor(s))
        if syncs:
            props["sync"] = syncs
        if action is not None:
            props["action"] = action
        elif send is not None:
            if send in _bind.WIRE_VERBS or send in _bind.RELAY_SERVICE_VERBS:
                # Raw wire/service verb: pass through untouched (power users own the
                # payload; service verbs like "ping" are answered by the relay itself).
                props["action"] = _bind.action(
                    send, mode="request" if request else "broadcast", payload=payload)
            elif request:
                raise ValueError(
                    f"request=True can't ride a broadcast: the relay only routes replies "
                    f"for route_msg, which needs a live target_id no layout can know at "
                    f"author time. Use the round-trip idiom — send={send!r} and listen= "
                    f"for the state broadcast the server answers with — or pass a raw "
                    f"action=bind.action(...) if you really hold a target_id.")
            else:
                props["action"] = _bind.command(send, payload=payload)
        if visible is not None:
            props["visible"] = visible.to_dict() if isinstance(visible, Condition) else visible
        if enabled is not None:
            props["enabled"] = _cond_dict(enabled)
        if pulse is not None:
            props["pulse"] = pulse
        if fallback is not None:
            props["fallback"] = _fallback_spec(fallback, props.get("label"))
        cid = self._owner._unique_id(id or ctype)
        ctrl = _controls_control(ctype, id=cid, **props)   # validates type + enums
        self._place(ctrl, position, span)
        self._children.append(ctrl)
        return Control(self, ctrl)

    def group(self, label=None, *, id=None, span=None, position=None, cols: int = 4,
              rows: int = 4, dynamic=None, visible=None, enabled=None, pulse=None,
              hide_background=None, mode: str | None = None, row_height: int | None = None,
              scale: float | str | None = None, name: str | None = None, form: dict | None = None,
              expand: dict | None = None, action: dict | None = None,
              scroll: str | None = None, snap: str | None = None, peek: float | None = None,
              edge: str | None = None, edge_size: float | None = None,
              customize: str | dict | None = None) -> "GroupHandle":
        """Add a group container and return a handle you can `with`-enter to fill.

        `dynamic="event"` makes the group's children runtime-injectable (replaced by a
        broadcast with matching `msg_type` — build that payload with :class:`Fragment`).
        `mode="flow"` opts this group out of the default 2-D grid; `row_height` sets the
        2-D row unit in points (default 56). `scale` sets grid.scale (a number 0.3-1.5
        or "auto"). `name` is the readable name the app's
        editor shows (never identity; controls take `name=` the same way). `form` is a
        block from :func:`carterkit.form` making the group a form (draft + submit).
        `expand` lets the group grow into a foreground container: build it with
        :func:`carterkit.expand_block` (trigger keyword/control id/list, style, grid,
        children of {ref, position, span} placements and expanded-only controls).
        `action` is what a tap no child claims fires. `scroll="horizontal"|"vertical"`
        makes a scrolling strip (children may run past `cols`/`rows` along that axis);
        `snap` is none|item|page, `peek` the 0..0.3 share of the next item shown,
        `edge`/`edge_size` the soft edge. `customize` is none|look|arrange for the
        phone's edits of this group."""
        gid = self._owner._unique_id(id or "group")
        grid: dict = {"columns": cols, "rows": rows}
        if mode is not None:
            grid["mode"] = mode
        if row_height is not None:
            grid["rowHeight"] = row_height
        if scale is not None:
            grid["scale"] = _check_scale(scale)
        for k, v in (("scroll", scroll), ("snap", snap), ("peek", peek)):
            if v is not None:
                grid[k] = v
        g: dict = {"type": "group", "id": gid, "grid": grid, "children": []}
        if edge is not None:
            g["edge"] = edge
        if edge_size is not None:
            g["edgeSize"] = edge_size
        if customize is not None:
            g["customize"] = customize
        if name is not None:
            g["name"] = name
        if label is not None:
            g["label"] = label
        if dynamic is not None:
            g["dynamic"] = dynamic
        if visible is not None:
            g["visible"] = visible.to_dict() if isinstance(visible, Condition) else visible
        if enabled is not None:
            g["enabled"] = _cond_dict(enabled)
        if pulse is not None:
            g["pulse"] = pulse
        if form is not None:
            g["form"] = form
        if hide_background is not None:
            g["hideBackground"] = hide_background
        if expand is not None:
            g["expand"] = expand
        if action is not None:
            g["action"] = action
        self._place(g, position, span)
        self._children.append(g)
        gscope = _GridScope(g["children"], cols, rows, self._owner)
        return GroupHandle(self._owner, gscope, Control(self, g))

    def add(self, control: dict, *, position=None, span=None, default_span=None) -> "_GridScope":
        """Back-compat: place a pre-built control dict (from `build.x()`)."""
        control = dict(control)
        control["id"] = self._owner._unique_id(control.get("id") or control.get("type", "control"))
        sp = span or default_span
        self._place(control, position, sp)
        self._children.append(control)
        return self

    def _ctl(self, ctype: str, kw: dict, props: dict) -> Control:
        """Entry point of the generated typed methods (carterkit/typed.py)."""
        return self._make(ctype, **{k: v for k, v in kw.items() if v is not None}, **props)

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        ctype = _controls__resolve_type(name)
        if ctype is None:
            raise AttributeError(f"no control type {name!r}")

        def make(id=None, **kw) -> Control:
            return self._make(ctype, id=id, **kw)
        make.__name__ = ctype
        return make


class _ScopeProxy(ScopeControls):
    """Shared base for tab/group handles: a context manager that activates its scope,
    forwarding control-method calls to it."""

    def __init__(self, layout: "Layout", scope: "_GridScope"):
        self._layout, self._scope, self._prev = layout, scope, None

    def __enter__(self):
        self._prev = self._layout._scope
        self._layout._scope = self._scope
        return self

    def __exit__(self, *exc):
        if self._prev is not None:
            self._layout._scope = self._prev
        return False

    def _ctl(self, ctype: str, kw: dict, props: dict) -> Control:
        self._layout._scope = self._scope     # keep flat (non-`with`) usage targeting us
        return self._scope._ctl(ctype, kw, props)

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        self._layout._scope = self._scope     # keep flat (non-`with`) usage targeting us
        return getattr(self._scope, name)


class GroupHandle(_ScopeProxy):
    def __init__(self, layout, scope, handle: Control):
        super().__init__(layout, scope)
        self._handle = handle

    @property
    def id(self) -> str:
        return self._handle.id

    @property
    def control(self) -> Control:
        return self._handle


class TabHandle(_ScopeProxy):
    def __init__(self, layout, scope, index: int):
        super().__init__(layout, scope)
        self._index = index

    # chaining / back-compat (return types preserved for the old fluent style)
    def add(self, control, **kw):
        self._layout._scope = self._scope
        self._scope.add(control, **kw)
        return self

    def tab(self, *a, **kw):
        return self._layout.tab(*a, **kw)

    def connect(self, *a, **kw):
        self._layout.connect(*a, **kw)
        return self

    @property
    def layout(self) -> dict:
        return self._layout.layout

    def validate(self):
        return self._layout.validate()

    def findings(self) -> str:
        return self._layout.findings()

    def json(self, indent: int = 2) -> str:
        return self._layout.json(indent)


class Layout(ScopeControls):
    def __init__(self, name: str = "Layout", *, cols: int | None = None, rows: int = 6,
                 columns: int | None = None, accent: str = "#667eea", id: str | None = None,
                 target_app: str | None = None):
        if target_app is not None and not _validate._is_app_version(target_app):
            raise ValueError(f"target_app must be a dotted version like \"1.2.4\", not {target_app!r}")
        # Lint-only: the oldest app validate() warns for (a layout's requires.app wins).
        # Never written into the JSON.
        self._target_app = target_app
        cols = cols if cols is not None else (columns if columns is not None else 4)
        self._buf = LayoutBuffer.blank(name=name, columns=cols, rows=rows, accent=accent)
        if id is not None:
            if not isinstance(id, str) or not id or len(id.encode("utf-8")) > 128:
                raise ValueError("id must be non-empty and <= 128 UTF-8 bytes")
            self._buf.layout["id"] = id
        # Remember the layout's grid so tabs inherit it unless they override — otherwise
        # `Layout(rows=12)` would be silently ignored and every tab would fall back to a
        # fixed 6-row grid, surprising callers who sized the grid on the Layout.
        self._default_cols = cols
        self._default_rows = rows
        self._tab_index = 0
        self._first_tab_used = False
        self._active_hub: Hub | None = None          # set by Hub when this layout is served
        self._scope = self._scope_for_tab(0)

    # ─── internals ───────────────────────────────────────────────────────────
    def _scope_for_tab(self, i: int) -> _GridScope:
        tab = self._buf.tabs[i]
        cols, rows = self._buf._grid_dims(tab)
        return _GridScope(tab.setdefault("children", []), cols, rows, self)

    def _unique_id(self, base: str) -> str:
        return self._buf.unique_id(base)

    # ─── structure ───────────────────────────────────────────────────────────
    def connect(self, source: str | None = None, **identity) -> "Layout":
        """Attach a `connection` block. `source` is a relay URL (identity kwargs as
        in bind.connection, including `hub=` to name the serving side) — or anything
        `Connection.parse` accepts: a pairing/Add-Device JSON path or dict, an
        existing Connection, or nothing at all for the embedded local relay."""
        if isinstance(source, str) and source.startswith(("ws://", "wss://")):
            self._buf.layout["connection"] = _bind.connection(source, **identity)
            return self
        from .connection import Connection
        name = identity.pop("name", "CAR-TER")
        role = identity.pop("role", None)
        conn = Connection.parse(source, **identity)
        self._buf.layout["connection"] = conn.layout_block(name=name, role=role)
        return self

    def customize(self, mode: str = "look", *, save: bool = False) -> "Layout":
        """Let the phone restyle (``"look"``) or restyle and rearrange (``"arrange"``)
        this hub's UI; ``"none"`` turns it off. With ``save=True`` the phone sends its
        edits to the hub, which stores them beside the script (or hands them to
        ``hub.on_customize``), acks, and re-applies them to every later push."""
        from .customize import MODES
        if mode not in MODES:
            raise ValueError(f"customize mode must be one of {list(MODES)}, got {mode!r}")
        conn = self._buf.layout.setdefault("connection", {})
        conn["customize"] = {"mode": mode, "save": True} if save else mode
        return self

    def state(self, *, sync: bool = True, authority: str | None = None,
              acks: bool | None = None, ack_timeout_ms: int | None = None) -> "Layout":
        """Attach the layout `state` block — the app's device-held shared-state
        opt-in. With `sync` on, the app broadcasts a `control_sync_request` when the
        layout loads and on every reconnect (the deterministic join signal servers
        catch with `CarterClient.on_sync_request` / `Hub.on_sync_request`), and
        adopts the authority's `control_snapshot` of current control values.
        `authority` names the source-of-truth node (match the serving hub's mesh
        name or role); `acks=True` additionally opts every control action into
        ack'd commands — the app stamps `_cmd`/`_from` onto each fired payload and
        reverts the control unless a `command_ack` arrives within `ack_timeout_ms`
        (emitted as `ackTimeoutMs`, app default 2000 — raise it for slow links).
        Serve with `CarterClient.enable_command_acks` (`Hub` does it for you)."""
        block: dict = {"sync": sync}
        if authority is not None:
            block["authority"] = authority
        if acks is not None:
            block["acks"] = acks
        if ack_timeout_ms is not None:
            block["ackTimeoutMs"] = int(ack_timeout_ms)
        self._buf.layout["state"] = block
        return self

    # ─── data sources (MQTT / HTTP — app-side runtimes, no server code) ─────────
    def source_mqtt(self, name: str, url: str, *, username: str | None = None,
                    password: str | None = None, client_id: str | None = None) -> "Layout":
        """Declare an MQTT broker source. Controls bind topics with
        ``bind.mqtt("home/temp")`` (sync) / ``bind.mqtt_publish("home/lamp/set")``
        (action). The app speaks MQTT directly — no server code. See sources.md."""
        src: dict = {"type": "mqtt", "url": url}
        if username is not None:
            src["username"] = username
        if password is not None:
            src["password"] = password
        if client_id is not None:
            src["clientId"] = client_id
        self._buf.layout.setdefault("sources", {})[name] = src
        return self

    def source_http(self, name: str, base_url: str, *, headers: dict | None = None,
                    interval: float | None = None) -> "Layout":
        """Declare an HTTP API source. Controls poll it with
        ``bind.http("/status", interval=5)`` and act with ``bind.http_request(...)``.
        The app polls directly — no server code. See sources.md."""
        src: dict = {"type": "http", "baseURL": base_url}
        if headers is not None:
            src["headers"] = headers
        if interval is not None:
            src["interval"] = interval
        self._buf.layout.setdefault("sources", {})[name] = src
        return self

    def source_local(self, name: str, collections: dict, *, namespace: str | None = None,
                     views: dict | None = None, week_starts_on: str | None = None) -> "Layout":
        """Declare an on-device local store (see local-store.md). `collections` maps a
        name to either the full ``{"fields": {...}, "shared": bool, "mirror": bool,
        "singleton": bool, "defaults": {...}, "order": [...]}`` declaration or the shorthand ``{field: type}``; a field may also be ``{"type": ..., "required": ..., "default": ..., "choices": [...], ...}`` (see local-store.md Field options; types: string number integer
        bool date json). Controls read it with ``bind.local("books", aggregate="count")``
        and write it with ``bind.local_op("insert", "books", set={...})``. Records live in
        the app — no server, no broker, and they survive the layout."""
        src: dict = {"type": "local"}
        if namespace is not None:
            src["namespace"] = namespace
        if week_starts_on is not None:
            src["weekStartsOn"] = week_starts_on
        colls: dict = {}
        for cname, cdef in (collections or {}).items():
            if isinstance(cdef, dict) and "fields" in cdef:
                colls[cname] = dict(cdef)
            else:
                colls[cname] = {"fields": dict(cdef or {})}
        src["collections"] = colls
        if views is not None:
            src["views"] = views
        self._buf.layout.setdefault("sources", {})[name] = src
        return self

    # ─── secrets ({{secret:name}} credentials the phone keeps in its Keychain) ──
    def secret(self, name: str, *, label: str | None = None, kind: str | None = None,
               hosts: list | None = None, mesh: bool | None = None,
               allow_insecure_http: bool | None = None) -> str:
        """Declare a credential a ``{{secret:name}}`` placeholder refers to and return
        that placeholder. The layout carries only the name; the value lives in the
        phone's Keychain and is filled in when a request goes out. By default the
        secret may only be sent to the hosts of the layout's declared sources;
        ``hosts`` replaces that set (list any host an action ``url`` names), and
        ``mesh=True`` also allows it in a MeshSocket action payload, which every peer
        in the room reads. ``allow_insecure_http=True`` lets it go over plain ``http://``
        or a non-TLS ``mqtt://`` broker (default: refused). ``kind`` is ``token``, ``password`` or ``apiKey``.
        Re-declaring a name replaces it. See layout-config.md#Secrets::

            key = ui.secret("ha_token", label="Home Assistant token", kind="token")
            ui.source_http("ha", "https://ha.local:8123",
                           headers={"Authorization": f"Bearer {key}"})
        """
        placeholder = _bind.secret(name)            # validates the name
        decl: dict = {"name": name}
        if label is not None:
            decl["label"] = label
        if kind is not None:
            decl["kind"] = kind
        if hosts is not None:
            if isinstance(hosts, str) or not all(isinstance(h, str) and h for h in hosts):
                raise ValueError("hosts must be a list of host names, e.g. ['api.example.com']")
            decl["hosts"] = list(hosts)
        if mesh is not None:
            decl["mesh"] = bool(mesh)
        if allow_insecure_http is not None:
            decl["allowInsecureHTTP"] = bool(allow_insecure_http)
        decls = [d for d in self._buf.layout.get("secrets", []) if d.get("name") != name]
        decls.append(decl)
        self._buf.layout["secrets"] = decls
        return placeholder

    # ─── publishers (stream this device's sensors over the connection) ──────────
    def publisher(self, sensor: str, *, interval: float | None = None) -> "Layout":
        """Stream one of the phone's [[sensors]] over the layout's connection, so a hub
        device or server can watch this phone's compass/speed/steps live. `sensor` is its name
        on the sensors page (`carterkit.sensors.NAMES`); a hub gets the readings with
        `@hub.sensor(name)`. See publishers.md."""
        pub: dict = {"sensor": sensor}
        if interval is not None:
            pub["interval"] = interval
        self._buf.layout.setdefault("publishers", []).append(pub)
        return self

    # ─── background (what the phone does while the app is closed or behind) ─────
    def background(self, type: str, *, hub: str | None = None, event: str | None = None,
                   store: str | None = None, interval: float | None = None,
                   keep_alive: bool | None = None, places: list | None = None) -> "Layout":
        """Ask the phone to keep doing one thing while the app is closed or behind: the
        top-level `background` block (background.md). The person is asked once, in the app's
        top bar, and can allow each entry separately.

        `type`: location.visits / .travel / .places / .continuous / .live, audio.playback, or
        sensors.motion / .barometer / .heading / .device / .activity / .steps / .network /
        .headphones. `hub` + `event` send each reading to
        that hub as a frame with that msg_type; `store` writes it to a local-store collection
        (either or both). `interval`: seconds between readings for sensors.* (1-3600, default
        30). `keep_alive`: keep audio.playback or a sensor going after the layout is closed
        (Connect+). `places`: for location.places, [{name, latitude, longitude, radius}], at
        most 20 across every layout on the phone."""
        from . import background as _background
        if type in _background.NOT_SHIPPED:
            raise ValueError(f"background: '{type}' is not shipped in the app yet")
        if (hub is None) != (event is None):
            raise ValueError("background: give hub and event together (where readings go, and as what)")
        entry: dict = {"type": type}
        if hub is not None:
            entry["send"] = {"hub": hub, "event": event}
        for key, value in (("store", store), ("interval", interval), ("keepAlive", keep_alive),
                           ("places", places)):
            if value is not None:
                entry[key] = value
        block = self._buf.layout.get("background", []) + [entry]
        mine = f"background[{len(block) - 1}]"
        problems = [detail for severity, where, detail in _background.block_issues(block)
                    if severity != "info" and (where == "background" or where == mine or where.startswith(mine + "."))]
        if problems:
            raise ValueError("background: " + "; ".join(problems))
        self._buf.layout["background"] = block
        return self

    def audio(self, hub: str, *, mode: str | None = None, quality: dict | None = None,
              commands=None, now_playing: dict | None = None,
              normalize: bool | None = None) -> "Layout":
        """Turn the layout into a music system: the top-level `audio` block (audio.md). `hub` is
        the name of the hub that serves the audio (`Hub(name=...)` running `hub.audio(folder)`).
        `mode`: "listen" (this phone plays) or "remote" (the hub plays on its own output).
        `quality`: {"local" | "wifi" | "cellular": "best" | "lossless" | "lossy" | [rendition ids]}.
        `commands`: "hub", or {slot: "hub" | action | {"seconds": n}} for the lock screen and
        headset. `now_playing`: {"title", "subtitle"} templates. Controls bind the player with
        `sync=[{"method": "player", "key": "title"}]` and `action={"method": "player", "verb": "toggle"}`."""
        if not isinstance(hub, str) or not hub:
            raise ValueError("audio: hub must be the serving hub's name")
        if mode is not None and mode not in ("listen", "remote"):
            raise ValueError(f"audio: mode must be 'listen' or 'remote', got {mode!r}")
        block: dict = {"hub": hub}
        for key, value in (("mode", mode), ("quality", quality), ("commands", commands),
                           ("nowPlaying", now_playing), ("normalize", normalize)):
            if value is not None:
                block[key] = value
        self._buf.layout["audio"] = block
        return self

    # ─── alerts (relay-watcher push rules) ──────────────────────────────────────
    def alert(self, *, event: str, value_path: str, operator: str, value,
              title: str, body: str, id: str | None = None, cooldown: int | None = None,
              acknowledge_server_readable: bool | None = None) -> "Layout":
        """Add a relay-side alert rule: when a broadcast on `event` whose `value_path`
        `operator`-compares to `value` lands, the relay's alert-watcher pushes a
        notification (`title`/`body`) — even with the app closed. `operator` is one of
        eq/neq/gt/lt/gte/lte. `cooldown` (seconds) rate-limits repeats. See AlertRule."""
        ops = {"eq", "neq", "gt", "lt", "gte", "lte"}
        if operator not in ops:
            raise ValueError(f"operator must be one of {sorted(ops)}, got {operator!r}")
        rule: dict = {"id": id or f"alert-{len(self._buf.layout.get('alerts', []))}",
                      "event": event, "valuePath": value_path, "operator": operator,
                      "value": value, "title": title, "body": body}
        if cooldown is not None:
            rule["cooldown"] = int(cooldown)
        if acknowledge_server_readable is not None:
            rule["acknowledgeServerReadable"] = acknowledge_server_readable
        self._buf.layout.setdefault("alerts", []).append(rule)
        return self

    # ─── glance (widgets / lock screen / Dynamic Island / Live Activity) ────────
    def glance(self, *, enabled: bool | None = None, title: str | None = None, icon: str | None = None,
               tint: str | None = None, hero: str | None = None, slots: list | None = None,
               live_activity: bool | None = None, controls: list | None = None,
               live: dict | None = None, widgets: list | None = None, island: dict | None = None,
               lock_screen: dict | None = None) -> "Layout":
        """Project this layout onto glance surfaces (widgets, lock screen, Dynamic
        Island, Live Activities, Control Center). See glance.md.

        `hero`/`slots` name the controls that represent the layout on the smallest
        surfaces, and `live_activity` lets the relay push a running Live Activity.

        The rest is the v2 vocabulary, and `carterkit.glance` builds each piece so
        the key spellings and per-kind required fields are checked here rather than
        on a phone:

        - `controls` — Control Center / Action-button tiles: `cc_toggle`,
          `cc_button`, `cc_cycle`, `cc_step`, `cc_set`.
        - `widgets` — `widget(id, …, scene=scene(row, row))` entries the user can
          place on the Home or Lock Screen.
        - `island` / `lock_screen` — `island(compact_leading=tile(…), …)` and a
          `scene` for the lock-screen banner (defaults to `island.expanded.bottom`).
        - `live` — `live(tier="fresh", …)`, how fresh each surface should be.

        Control ids and `Layout` control handles are interchangeable everywhere,
        including inside hand-written dicts."""
        from .glance import CONTROL_KINDS, normalize
        def control_id(value):
            return value.id if isinstance(value, Control) else value
        hero = control_id(hero)
        slots = [control_id(value) for value in slots] if slots is not None else None
        if controls is not None:
            for index, entry in enumerate(controls):
                if not isinstance(entry, dict) or not entry.get("id"):
                    raise ValueError(f"glance.controls[{index}] must be a dict with an "
                                     f"'id' — build it with carterkit.cc_toggle() etc.")
                kind = entry.get("kind")
                if kind is not None and kind not in CONTROL_KINDS:
                    raise ValueError(f"glance.controls[{index}] kind must be one of "
                                     f"{list(CONTROL_KINDS)}, got {kind!r}")
        if widgets is not None:
            for index, entry in enumerate(widgets):
                if not isinstance(entry, dict) or not entry.get("id"):
                    raise ValueError(f"glance.widgets[{index}] must be a dict with an "
                                     f"'id' — build it with carterkit.widget()")
        block: dict = {}
        for k, v in (("enabled", enabled), ("title", title), ("icon", icon),
                     ("tint", tint), ("hero", hero), ("slots", slots),
                     ("liveActivity", live_activity), ("controls", controls),
                     ("live", live), ("widgets", widgets), ("island", island),
                     ("lockScreen", lock_screen)):
            if v is not None:
                block[k] = normalize(v)
        self._buf.layout["glance"] = block
        return self

    # ─── derive (values computed on the phone) ─────────────────────────────────
    def derive(self, derive_id: str, node) -> "DeriveRef":
        """Declare a value the phone computes from other values (see derive.md)::

            from carterkit.derive import ops
            watts = ui.derive("watts", ops.mul(volts, amps))
            ui.gauge("w", min=0, max=1800, sync=watts.sync)

        `node` is a derive op tree (a dict or an ``ops.*`` result; control handles
        and other derive refs are accepted as arguments). Returns a
        :class:`carterkit.derive.DeriveRef`: an argument for further nodes, and
        ``.sync`` binds a control to it. Derived values never go on the wire."""
        from .derive import DeriveRef, arg
        if not isinstance(derive_id, str) or not derive_id:
            raise ValueError("derive id must be a non-empty string")
        self._buf.layout.setdefault("derive", {})[derive_id] = arg(node)
        return DeriveRef(derive_id)

    # ─── keep awake (hold the screen on while this layout is open) ──────────────
    def keep_awake(self, enabled: bool = True) -> "Layout":
        """Ask the app to suppress the iOS auto screen lock while this layout is on
        screen — for a layout that *is* the display (car dashboard, wall panel,
        telemetry source). A request the user can veto in Permissions → Data Pipe;
        the header shows a sun pill whenever the screen is being held. See
        layout-config.md."""
        if enabled:
            self._buf.layout["keepAwake"] = True
        else:
            self._buf.layout.pop("keepAwake", None)
        return self

    # ─── batched publishing (one sensor_batch frame per tick of the fastest stream) ──
    def batch_publishers(self, enabled: bool = True) -> "Layout":
        """Publish this layout's sensors as ONE `sensor_batch` frame per tick of the
        fastest declared interval, each sensor riding the ticks where its own
        interval is due — far fewer radio wake-ups at identical cadences. Receivers
        loop over `readings` (CarterClient does this for you). See publishers.md."""
        if enabled:
            self._buf.layout["batchPublishers"] = True
        else:
            self._buf.layout.pop("batchPublishers", None)
        return self

    # ─── poll groups (server-timer polling) ─────────────────────────────────────
    def poll_group(self, name: str, *, event: str, interval: float, payload=None) -> "Layout":
        """Fire `event` (with optional `payload`) every `interval` seconds so a server
        answers on a timer — a layout-driven poll. Servers catch it like any broadcast."""
        grp: dict = {"event": event, "interval": interval}
        if payload is not None:
            grp["payload"] = payload
        self._buf.layout.setdefault("pollGroups", {})[name] = grp
        return self

    # ─── dynamic tabs (runtime-injected tabs) ───────────────────────────────────
    def dynamic_tab(self, event: str) -> "Layout":
        """Register an `event` that can inject a whole tab at runtime (the tab analog of
        a dynamic group). A server broadcasts a matching payload to add the tab live."""
        self._buf.layout.setdefault("dynamicTabs", []).append({"event": event})
        return self

    # ─── appearance (chrome overrides) ──────────────────────────────────────────
    def appearance(self, *, color_scheme: str | None = None, show_header: bool | None = None,
                   status_bar_style: str | None = None, background_image: str | None = None) -> "Layout":
        """Set the layout's `appearance` chrome: `color_scheme` ("light"/"dark"/"system"),
        whether the header shows, status-bar style, and a background image URL."""
        block: dict = {}
        for k, v in (("colorScheme", color_scheme), ("showHeader", show_header),
                     ("statusBarStyle", status_bar_style), ("backgroundImage", background_image)):
            if v is not None:
                block[k] = v
        self._buf.layout["appearance"] = block
        return self

    def serve(self, connection=None, *, name: str | None = None, **overrides) -> "Hub":
        """The driving side of THIS layout: a Hub bound to these control handles
        (`async with ui.serve() as hub:` connects; then `ctrl.push(v)` /
        `@ctrl.on`). `connection` defaults to the layout's own connection block,
        else an embedded LocalRelay. Also stamps the connection into the layout so
        the saved JSON dials the same relay the hub serves on."""
        from .hub import Hub
        hub = Hub(self, connection=connection, name=name, **overrides)
        from .customize import needs_connection, with_connection
        if needs_connection(self.layout):
            self._buf.layout["connection"] = with_connection(
                self.layout, hub.connection.layout_block(for_layout=self.layout))["connection"]
        else:
            from .hub import fill_room_placeholders
            filled = fill_room_placeholders(self.layout, hub.connection)
            if filled is not self.layout:
                self._buf.layout["connection"] = filled["connection"]
        return hub

    async def notify(self, title, body, **kw):
        """Send a push scoped to THIS layout, through its serving hub:

            await ui.notify("Door open", "Bay 2 since 14:02",
                            image="https://…/door.jpg", criticality="time-sensitive",
                            sender=("Monroe", "https://…/monroe.jpg"),
                            actions={"ack": ("Acknowledge", on_ack)})

        Defaults that make the push *belong* to the layout: `thread_id` is the layout
        name (all of this layout's notifications stack together on the lock screen)
        and `channel` is the layout's connection channel (tapping the push opens this
        layout, and action-button taps come back to this hub). Everything else —
        subtitle, image, sender persona, criticality, sound, relevance, actions with
        callbacks, E2EE — as in `CarterClient.notify`. Requires the hub's connection
        to carry Connect+ validator credentials (`validator_url` + `session_jwt`)."""
        if self._active_hub is None:
            raise RuntimeError("layout.notify() sends through the layout's hub — serve "
                               "it first (`async with ui.serve() as hub:`) or use "
                               "CarterClient.notify / notify_http directly")
        kw.setdefault("thread_id", self._buf.layout.get("name"))
        return await self._active_hub.notify(title, body, **kw)

    def tab(self, title: str, *, icon: str = "square.grid.2x2",
            cols: int | None = None, rows: int | None = None, columns: int | None = None,
            mode: str | None = None, row_height: int | None = None,
            scale: float | str | None = None) -> TabHandle:
        """Start a tab and make it current. First call configures the default tab;
        later calls append. `with ui.tab(...)` scopes controls to it; the flat form
        ``ui.tab("Main"); ui.gauge(...)`` works too. `mode="flow"` opts the tab out of
        the default 2-D grid; `row_height` sets the 2-D row unit (points, default 56).

        Grid size defaults to the Layout's own `cols`/`rows`; pass `cols=`/`rows=` here
        to override for just this tab."""
        cols = cols if cols is not None else (columns if columns is not None else self._default_cols)
        rows = rows if rows is not None else self._default_rows
        grid: dict = {"columns": cols, "rows": rows}
        if mode is not None:
            grid["mode"] = mode
        if row_height is not None:
            grid["rowHeight"] = row_height
        if scale is not None:
            grid["scale"] = _check_scale(scale)
        if not self._first_tab_used:
            t = self._buf.tabs[0]
            t["title"], t["icon"] = title, icon
            t["id"] = self._buf.tab_id_for(title, skip_index=0)
            t["grid"] = grid
            self._tab_index = 0
            self._first_tab_used = True
        else:
            self._tab_index = self._buf.add_tab(title, icon=icon, columns=cols, rows=rows,
                                                mode=mode, row_height=row_height, scale=scale)
        self._scope = self._scope_for_tab(self._tab_index)
        return TabHandle(self, self._scope, self._tab_index)

    def group(self, label=None, **kw):
        """New style: ``with ui.group("Motors", span=(4,2)) as g:`` returns a GroupHandle.
        Back-compat: ``ui.group(prebuilt_dict)`` places a group dict and returns self."""
        if isinstance(label, dict):
            self._buf.add_group(label, tab_index=self._tab_index, position=kw.get("position"))
            return self
        return self._scope.group(label, **kw)

    def add(self, control: dict, *, position=None, span=None, default_span=None) -> "Layout":
        """Back-compat: add a pre-built control (from `build.x()`) to the current tab."""
        self._buf.add_control(control, tab_index=self._tab_index, position=position,
                              default_span=default_span or span)
        return self

    # ─── outputs ─────────────────────────────────────────────────────────────
    @property
    def layout(self) -> dict:
        """The composed layout dict (ready to push/save)."""
        return self._buf.layout

    @property
    def buffer(self) -> LayoutBuffer:
        """The underlying LayoutBuffer, for advanced ops (update/move/remove)."""
        return self._buf

    def requires(self, app: str | None = None, features=None) -> "Layout":
        """Declare what this layout needs from the app (layout-config.md "Requires and
        fallback"): `app` a minimum version ("1.3"), `features` names like
        "control.symbol" or "name@N". A soft gate — an older app still renders what it
        can under one update banner. `requires.app` is also the target validate() lints
        against. With neither argument the block is removed."""
        if app is not None and not _validate._is_app_version(app):
            raise ValueError(f"app must be a dotted version like \"1.3\", not {app!r}")
        feats = [features] if isinstance(features, str) else list(features or [])
        for f in feats:
            if not isinstance(f, str) or not _validate._FEATURE.match(f):
                raise ValueError(f"feature {f!r} should be 'name' or 'name@N' (e.g. 'control.symbol')")
        req = {}
        if app is not None:
            req["app"] = app
        if feats:
            req["features"] = feats
        if req:
            self._buf.layout["requires"] = req
        else:
            self._buf.layout.pop("requires", None)
        return self

    def validate(self, target_app: str | None = None) -> list:
        """Lint against the bundled control catalog. `target_app` overrides the one given
        to Layout(); the layout's requires.app wins over both."""
        import carterkit
        return carterkit.validate_layout(
            self.layout, target_app=target_app if target_app is not None else getattr(self, "_target_app", None))

    def findings(self) -> str:
        """Human-readable lint report."""
        return _validate.format_findings(self.validate())

    def json(self, indent: int = 2) -> str:
        return json.dumps(self.layout, indent=indent)

    def to_sectioned(self) -> dict:
        """The layout as a sectioned document (schemaVersion 2): placements / styles /
        connectivity keyed by id. The builder itself keeps writing the inline form."""
        from .sections import to_sectioned
        return to_sectioned(self.layout)

    def save(self, path: str, indent: int = 2) -> str:
        """Write the layout JSON to `path` (live push to a device is the app/MCP's job —
        `push_layout` — not this offline builder). The file is created owner-only
        (0600): a layout may carry a relay key or room key. Returns the path."""
        import os
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(self.json(indent))
        try:
            os.chmod(path, 0o600)          # pre-existing files keep their mode otherwise
        except OSError:
            pass
        return path

    @classmethod
    def load(cls, source) -> "Layout":
        """A Layout over a saved layout JSON (a path, or the dict itself): serve, validate
        and push it like a built one, and drive its controls by id (``hub.push("level", 3)``,
        ``hub.on("reset", fn)``). A file served by ``livefile`` (``python hub.py``) is
        watched too: each save of it reaches the phone."""
        import os
        path = None
        if isinstance(source, (str, os.PathLike)):
            path = os.path.abspath(os.fspath(source))
            with open(path, encoding="utf-8") as f:
                source = json.load(f)
        buf = LayoutBuffer.from_layout(source)
        if not buf.tabs:
            raise ValueError("the layout has no tabs")
        cols, rows = buf._grid_dims(buf.tabs[0])
        ui = cls(buf.layout.get("name") or "Layout", cols=cols, rows=rows)
        ui._buf = buf
        ui._first_tab_used = True                # ui.tab() appends after the loaded tabs
        ui._scope = ui._scope_for_tab(0)
        ui._source_path = path
        return ui

    # context-manager sugar so `with Layout(...) as ui:` reads cleanly
    def __enter__(self) -> "Layout":
        return self

    def __exit__(self, *exc) -> bool:
        return False

    def _ctl(self, ctype: str, kw: dict, props: dict) -> Control:
        scope = self.__dict__.get("_scope")
        if scope is None:
            raise AttributeError(ctype)
        return scope._ctl(ctype, kw, props)

    def __getattr__(self, name: str):
        # delegate control-method calls (ui.gauge(...)) to the active scope
        if name.startswith("_"):
            raise AttributeError(name)
        scope = self.__dict__.get("_scope")
        if scope is None:
            raise AttributeError(name)
        return getattr(scope, name)

    def __repr__(self) -> str:
        n = sum(len(t.get("children", [])) for t in self._buf.tabs)
        return (f"<Layout {self.layout.get('name')!r}: "
                f"{len(self._buf.tabs)} tab(s), {n} control(s)>")


class Fragment(ScopeControls):
    """A detached grid of controls whose `.children` array is what you broadcast to
    fill a ``dynamic=`` group at runtime. Same control methods as a layout scope:

        frag = Fragment(cols=4, rows=3)
        frag.label("title", text="Now Playing", span=(1, 4))
        for t in tracks:
            frag.button(t.id, label=t.name, send="play", payload={"id": t.id})
        await client.broadcast("player_state", {"children": frag.children})
        # or: frag.payload("player_state")  ->  {"msg_type", "children"}

    Keep injected ids STABLE across re-pushes of the same surface: the app diffs a
    dynamic group's children by id and preserves the live value (and container
    state) of every id it already has — a renamed id is a brand-new control that
    resets to its defaultValue.
    """

    def __init__(self, *, cols: int = 4, rows: int = 4):
        self._children: list = []
        self._scope = _GridScope(self._children, cols, rows, self)

    def _unique_id(self, base: str) -> str:
        ids = self._ids()
        if base not in ids:
            return base
        i = 2
        while f"{base}-{i}" in ids:
            i += 1
        return f"{base}-{i}"

    def _ids(self) -> set:
        out: set = set()

        def walk(children):
            for c in children or []:
                if isinstance(c, dict):
                    if "id" in c:
                        out.add(c["id"])
                    if c.get("type") == "group":
                        walk(c.get("children"))
        walk(self._children)
        return out

    @property
    def children(self) -> list:
        return self._children

    def _ctl(self, ctype: str, kw: dict, props: dict) -> Control:
        return self._scope._ctl(ctype, kw, props)

    def payload(self, msg_type: str) -> dict:
        """The broadcast body to replace a dynamic group's children: `{msg_type, children}`."""
        return {"msg_type": msg_type, "children": self._children}

    def json(self, indent: int = 2) -> str:
        return json.dumps(self._children, indent=indent)

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._scope, name)

    def __repr__(self) -> str:
        return f"<Fragment: {len(self._children)} child(ren)>"
