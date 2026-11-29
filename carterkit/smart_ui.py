"""`layout.ui`: the runtime behind the editor stubs in `smart_ui.pyi`.

`UI.<controlType>(label, **settings)` adds one control to its scope (a tab, or a group's own
grid) and returns a `Control`. The real work (ids, placement, house rules) is in `smart.py`.
Written to run on the phone engine too: no regex flags, no `{**a}` or `[*a]`.
"""
from .smart_kinds import KINDS


def _distance(a, b):
    """Edit distance, enough to rank 'did you mean' names."""
    a = a.lower()
    b = b.lower()
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i]
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def near(name, names):
    """`names` with the closest to `name` first (prefix matches ahead of the rest)."""
    low = name.lower()
    return sorted(names, key=lambda n: (0 if (n.lower().startswith(low) or low.startswith(n.lower())) else 1,
                                        _distance(name, n), n))


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _json_ok(v):
    """True when `v` is JSON data: dict with str keys, list/tuple, str, bool, None, finite number.
    Checked by hand: `json.dumps` raises on odd objects on CPython but prints them on MicroPython."""
    if v is None or isinstance(v, (str, bool)):
        return True
    if isinstance(v, int):
        return True
    if isinstance(v, float):
        return v == v and v != float("inf") and v != float("-inf")
    if isinstance(v, (list, tuple)):
        for x in v:
            if not _json_ok(x):
                return False
        return True
    if isinstance(v, dict):
        for k in v:
            if not isinstance(k, str) or not _json_ok(v[k]):
                return False
        return True
    return False


def _copy(v):
    """A private copy: the seed and the current value never share a list or dict."""
    if isinstance(v, dict):
        return {k: _copy(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_copy(x) for x in v]
    return v


def convert(ctype, label, v):
    """A private copy of `v` if the control `ctype` can show it, else a LayoutError that says what
    it does show. Lives here (not in smart.py) so the constructor's `value=` and the setter share it."""
    from .smart import LayoutError
    kind = KINDS.get(ctype)
    recv = kind["receives"] if kind else ()
    ok = False
    for t in recv:
        if t == "number":
            ok = _is_num(v)
        elif t == "bool":
            ok = isinstance(v, bool)
        elif t in ("string", "id", "color", "date"):
            ok = isinstance(v, str)
        elif t == "scalar":
            ok = _is_num(v) or isinstance(v, (str, bool))
        elif t == "json":
            if kind["numbers"]:
                ok = isinstance(v, (list, tuple)) and all(_is_num(x) for x in v)
            else:
                ok = isinstance(v, (dict, list, tuple)) and _json_ok(v)
        if ok:
            break
    if not ok:
        if not recv:
            raise LayoutError("%s: a %s has no value to set; got %s" % (label or ctype, ctype, repr(v)[:60]))
        raise LayoutError("%s: a %s shows %s; got %s" % (label or ctype, ctype, kind["says"], repr(v)[:60]))
    return _copy(v)


class Control:
    """One control placed on the layout: what `layout.ui.<type>(...)` returns."""

    def __init__(self, layout, data, label, keep=False, daily=False, shared=False):
        self._layout = layout
        self._d = data
        self._label = label
        self.keep = keep
        self.daily = daily
        self.shared = shared
        self._value = _copy(data.get("defaultValue"))
        self._handlers = []            # (fn, together) pairs; the runtime calls them

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, v):
        v = convert(self._d["type"], self._label, v)
        if self.shared:
            from .peers import MAX_VALUE, fits
            if not fits(self.id, v):
                from .smart import LayoutError
                raise LayoutError("%s: this value is too big to share (one shared value can be at most %d KB); "
                                  "nothing was changed" % (self._label or self.id, MAX_VALUE // 1024))
        self._value = v
        runtime = self._layout._runtime
        if runtime is None:
            if not self._layout._ran:          # before the first run it sets the seed; after it, never
                self._d["defaultValue"] = _copy(v)
        else:
            runtime.changed(self, v)

    def _convert(self, v):
        return convert(self._d["type"], self._label, v)

    def on(self, fn=None, *, together=False):
        """`@ctl.on` or `@ctl.on(together=True)`: run the function when the control is used."""
        kind = KINDS.get(self._d["type"])
        if not kind or not kind["emits"]:
            from .smart import LayoutError
            raise LayoutError("%s only shows values; nothing happens when it is used" % self._d["type"])
        if fn is not None and callable(fn):
            self._handlers.append((fn, together))
            return fn

        def register(f):
            self._handlers.append((f, together))
            return f
        return register

    @property
    def id(self):
        return self._d["id"]

    @property
    def label(self):
        return self._label

    @property
    def type(self):
        return self._d["type"]

    def __repr__(self):
        return "<%s %s>" % (self._d["type"], self._d["id"])


class Group(Control):
    """A card that holds other controls, with its own grid: `with ui.group("Lights") as g:`."""

    def __init__(self, layout, data, label, scope):
        Control.__init__(self, layout, data, label)
        self._scope = scope
        self.ui = UI(layout, scope)

    def __enter__(self):
        self._layout._open.append(self._scope)
        return self

    def __exit__(self, *exc):
        self._layout._open.pop()
        if exc[0] is None:
            self._layout._finish_group(self)
        return None


class UI:
    """`layout.ui`: add controls to the layout, one method per control type."""

    def __init__(self, layout, scope=None):
        self._layout = layout
        self._scope = scope        # None: whatever tab is open on the layout

    def group(self, label=None, *, id=None, row=None, col=None, rows=None, cols=None, columns=4,
              spacing=None, rowHeight=None, scale=None, hideBackground=False):
        return self._layout._group(label, self._scope, id=id, row=row, col=col, rows=rows, cols=cols,
                                   columns=columns, spacing=spacing, rowHeight=rowHeight, scale=scale,
                                   hideBackground=hideBackground)

    def __getattr__(self, name):
        if name.startswith("_") or name not in KINDS:
            if name.startswith("_"):
                raise AttributeError(name)
            names = near(name, list(KINDS) + ["group"])
            raise AttributeError("no control type '%s'; documented: %s" % (name, ", ".join(names)))
        layout = self._layout
        scope = self._scope

        def make(label=None, **kw):
            return layout._add(name, label, kw, scope)
        return make
