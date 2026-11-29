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


class Control:
    """One control placed on the layout: what `layout.ui.<type>(...)` returns."""

    def __init__(self, layout, data, label, keep=False, daily=False):
        self._layout = layout
        self._d = data
        self._label = label
        self.keep = keep
        self.daily = daily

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
        return self

    def __exit__(self, *exc):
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
        make.__name__ = name
        return make
