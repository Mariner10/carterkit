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
    """One control placed on the layout: what `layout.ui.<type>(...)` returns.

    Read or set `.value` to change what it shows; use `.on` to run a function when it is pressed or changed.
    """

    def __init__(self, layout, data, label, keep=False, daily=False, shared=False):
        self._layout = layout
        self._d = data
        self._label = label
        self.keep = keep
        self.daily = daily
        self.shared = shared
        self._value = _copy(data.get("defaultValue"))
        self._handlers = []            # (fn, together) pairs; the runtime calls them
        self._on_app = False           # set by Layout.apply_plan: the app runs it alone
        self._does_many = False
        self._does = []                # actions from does=
        self._source = None            # the source= it is filled from
        self._scope = None             # the grid it was placed in (a tab's, or a group's)

    @property
    def value(self):
        """What the control shows or holds. Setting it updates the screen; `+=` works on numbers.

        Before the layout first runs, setting it changes the starting value. Read it as the control's
        current value; a value that is not valid for this control type is refused with a message.
        """
        self._guard()
        return self._value

    def _guard(self):
        """A control the app runs on its own store cannot be read or changed by layout logic."""
        if self._on_app and self._layout._runtime is not None:
            from .smart import LayoutError
            used = bool(self._does) or self._source is not None
            for other in self._layout._controls:
                for a in other._does:
                    if a.control is self:
                        used = True
            raise LayoutError("'%s' runs on the app's own store, so layout logic can't read or change it in this "
                              "version; use it in code (a handler) to run it as layout logic%s"
                              % (self._label or self.id, ", or leave it to its does=/source=" if used else ""))

    @value.setter
    def value(self, v):
        self._guard()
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

    def on(self, fn: object = None, *, together: bool = False):
        """`@ctl.on` or `@ctl.on(together=True)`: run the function when the control is used.

        Name the control first, then decorate the name; the phone's Python can't take `@layout.ui.button(...).on`.

        Args:
            fn: The function, when used without brackets. It gets the new value, or nothing for a button.
            together: Let it run while another handler is running, instead of waiting its turn.
        """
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

    def _no_runtime(self, call, instead):
        """Refuse an action builder once the layout runs: it would build an action nobody uses."""
        if self._layout._runtime is not None:
            from .smart import LayoutError
            raise LayoutError("%s.%s builds an action for does=; to change it now write %s"
                              % (self.id, call, instead))

    def add(self, n: int | float = 1) -> "smart_does.Add":
        """An action for `does=`: add `n` to this control's number when the button is pressed.

        `does=glasses.add(1)`. It builds the action; it does not change the value now (set that with `.value`).

        Args:
            n: The amount to add.
        """
        self._no_runtime("add(%r)" % (n,), "%s.value += %r" % (self.id, n))
        from . import smart_does
        return smart_does.make_add(self, n)

    def sub(self, n: int | float = 1) -> "smart_does.Sub":
        """An action for `does=`: subtract `n` from this control's number when the button is pressed.

        Args:
            n: The amount to subtract.
        """
        self._no_runtime("sub(%r)" % (n,), "%s.value -= %r" % (self.id, n))
        from . import smart_does
        return smart_does.make_add(self, n, True)

    def set(self, v: object) -> "smart_does.SetTo":
        """An action for `does=`: put `v` in this control when the button is pressed, like `does=glasses.set(0)`.

        This builds an action; it is not an assignment. To set the value from code, write `glasses.value = 0`.

        Args:
            v: The value, checked now by the control's own rules (a value it cannot show is refused).
        """
        self._no_runtime("set(%r)" % (v,), "%s.value = %r" % (self.id, v))
        from . import smart_does
        return smart_does.make_set(self, v)

    def toggle(self) -> "smart_does.Toggle":
        """An action for `does=`: flip this on/off control when the button is pressed, like `does=lamp.toggle()`."""
        self._no_runtime("toggle()", "%s.value = not %s.value" % (self.id, self.id))
        from . import smart_does
        return smart_does.make_toggle(self)

    def history(self, by: str = "day") -> "smart_does.History":
        """A source for `source=`: what this daily number came to on each past day, for a chart or sparkline.

        `layout.ui.chart("Past days", source=total.history())`. It reads the log the app keeps for a number with
        `keep=True, daily=True` that buttons change with `add` or `sub`, so it runs on every phone.

        Args:
            by: Total by "day", "week", "month" or "year".
        """
        from . import smart_does
        return smart_does.make_history(self, by)

    @property
    def id(self) -> str:
        """The control's id in the layout, made from its label unless you gave `id=`."""
        return self._d["id"]

    @property
    def label(self) -> str | None:
        """The text the control shows as its label, as given when it was made."""
        return self._label

    @property
    def type(self) -> str:
        """The control's type name, for example "statTile" or "button"."""
        return self._d["type"]

    def __repr__(self):
        return "<%s %s>" % (self._d["type"], self._d["id"])


class Group(Control):
    """A card that holds other controls, with its own grid: `with ui.group("Lights") as g:`.

    Controls made inside the `with` land in the group. Without `rows=` the group grows to its contents as they are added (plus one row for its title when it has a label).
    """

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
    """`layout.ui`: add controls to the layout, one method per control type.

    `layout.ui.gauge("Temp", min=0, max=40)` returns the control; `layout.ui.group("Lights")` makes a card.
    """

    def __init__(self, layout, scope=None):
        self._layout = layout
        self._scope = scope        # None: whatever tab is open on the layout

    def group(self, label: str | None = None, *, id: str | None = None, row: int | None = None,
              col: int | None = None, rows: int | None = None, cols: int | None = None, columns: int = 4,
              spacing: int | float | None = None, rowHeight: int | float | None = None,
              scale: int | float | None = None, hideBackground: bool = False) -> "Group":
        """A card that holds controls on its own grid: `with layout.ui.group("Lights") as g:`.

        Args:
            label: The card's title.
            id: The group's id: letters, digits, _ and -. Leave out to derive it from the label.
            row: Row to pin the card to. Leave out to place it after the last control.
            col: Column to pin the card to.
            rows: How many grid rows tall the card is. Leave out to size it to its contents (plus one row for the title of a labelled group); if you give it
                and the contents are taller, adding them is refused.
            cols: How many columns wide the card is.
            columns: How many columns the card's own grid has.
            spacing: Gap between the controls inside.
            rowHeight: Height of one grid row inside.
            scale: Scale of the controls inside.
            hideBackground: Draw no card background.
        """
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
