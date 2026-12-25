"""`Layout`: author a CAR-TER layout as Python objects, one method per control type.

    layout = Layout("Water")
    layout.ui.statTile("Glasses today", value=0)
    with layout.tab("Log"):
        layout.ui.toggle("Reminders")

Controls flow left to right and wrap at the tab's edge; `row=`/`col=` pin one. Ids come from
labels. The house rules that cost nothing to check run when a control is added, so the error
points at the line that caused it. Written to run on the phone engine too (no regex flags,
no `{**a}` or `[*a]`).
"""
import json

from . import _resources
from . import bind
from . import sensors
from .controls import control
from .smart_kinds import KINDS, THEMES
from . import smart_does
from .smart_ui import Control, Group, UI, convert, near

STATE = "state"                # msg_type of the one frame the logic sends
MAX_ROWS = 10
_DEFAULT_ICON = "square.grid.2x2"
_GROUP_SPAN = (3, 2)           # group-def defaultSpan
#: Widget sizes: the app's family, the most rows and the most tiles it shows (None: as many as given).
#: The same numbers as the `constraints` of controldocs/widgets.md; a test holds them together.
WIDGET_SIZES = {"small": ("systemSmall", 1, None), "medium": ("systemMedium", None, None),
                "large": ("systemLarge", None, None), "lock": ("accessoryRectangular", 1, None),
                "circle": ("accessoryCircular", 1, 1), "inline": ("accessoryInline", 1, 1)}
LIVE_ROWS = 2                  # rows the Live Activity has room for (live-activity.md, expandedBottomMaxRows)
_TILES = {"progressRing": "ring", "gauge": "gauge", "chart": "sparkline", "sparkline": "sparkline",
          "statusLight": "light", "toggle": "toggle", "button": "button", "stepper": "step", "slider": "step"}
_PRESSABLE = ("button", "toggle", "stepper", "slider")
#: Can a surface outside the app press a control of a smart layout? Not yet: the app's surfaces only run a
#: hub's actions, and a smart layout's presses are the app's own store or layout logic. False: a surface shows
#: values only, and asking for a button there is a LayoutError. True (once CAR-TER runs them): they are written.
SURFACE_PRESSES = False
SURFACE_PRESSES_SAYS = ("surfaces can show values in this version; buttons on them arrive with a later CAR-TER")
# Accent folding with both cases spelled out: str.lower() is ASCII-only on the phone engine,
# so the table must not depend on it (ids have to come out the same on both engines).
_FOLD = {}
for _lo, _up, _to in (
    ('aàáâãäåāăą', 'AÀÁÂÃÄÅĀĂĄ', "a"),
    ('cçćč', 'CÇĆČ', "c"),
    ('dďđ', 'DĎĐ', "d"),
    ('eèéêëēėęě', 'EÈÉÊËĒĖĘĚ', "e"),
    ('gğ', 'GĞ', "g"),
    ('iìíîïīį', 'IÌÍÎÏĪĮ', "i"),
    ('lłľ', 'LŁĽ', "l"),
    ('nñńň', 'NÑŃŇ', "n"),
    ('oòóôõöøō', 'OÒÓÔÕÖØŌ', "o"),
    ('rř', 'RŘ', "r"),
    ('sśšş', 'SŚŠŞ', "s"),
    ('tťţ', 'TŤŢ', "t"),
    ('uùúûüūůű', 'UÙÚÛÜŪŮŰ', "u"),
    ('yýÿ', 'YÝŸ', "y"),
    ('zźżž', 'ZŹŻŽ', "z"),
):
    for _c in _lo + _up:
        _FOLD[_c] = _to
for _c, _to in (("ß", "ss"), ("æ", "ae"), ("œ", "oe"), ("Æ", "ae"), ("Œ", "oe")):
    _FOLD[_c] = _to


class LayoutError(ValueError):
    """A layout that cannot be built as written; the message says what to change."""


_FEED_KEYWORDS = ("every", "name", "text", "headers", "empty")     # what hub.feed takes
_SENSORS = sensors.NAMES
_OLD_BUILDER = ("cols", "rows", "columns", "accent", "connection", "target_app")
_OLD_BUILDER_SAYS = ("this is the new Layout; the builder you used is now carterkit.layout.Layout "
                     "(from carterkit.layout import Layout)")


def _hosts(web):
    """`hosts=` as a tuple of host names: one text is one host; every entry must look like a host name
    (`api.example.com`, or `*.example.com` for every name under it)."""
    if isinstance(web, str):
        web = [web]
    if not isinstance(web, (list, tuple)):
        raise LayoutError('hosts is the web hosts the layout reads, like hosts=["host"], for example "api.example.com"; got %r' % (web,))
    out = []
    for host in web:
        name = host[2:] if isinstance(host, str) and host.startswith("*.") else host
        if not smart_does.host_name_ok(name):
            raise LayoutError('hosts takes host names only, like hosts=["host"] (for example "api.example.com"; no https://, path or '
                              'spaces); got %r' % (host,))
        out.append(host)
    return tuple(out)


def snake(text):
    """`statTile` -> `stat_tile`."""
    out = ""
    for i, ch in enumerate(text):
        if ch.isupper() and i and not text[i - 1].isupper():
            out += "_"
        out += ch.lower()
    return out


def slug(text, ctype="control"):
    """Lowercase ASCII letters, digits and `_`; accents folded, other runs become one `_`.
    Empty gives the control type in snake case."""
    out = ""
    for ch in text:
        if "A" <= ch <= "Z":
            ch = chr(ord(ch) + 32)
        elif ch in _FOLD:
            ch = _FOLD[ch]
        elif "̀" <= ch <= "ͯ":
            continue
        for c in ch:
            if ("a" <= c <= "z") or ("0" <= c <= "9"):
                out += c
            elif out and out[-1] != "_":
                out += "_"
    out = out.strip("_")
    return out or snake(ctype)


def _clone(v):
    if isinstance(v, dict):
        return {k: _clone(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clone(x) for x in v]
    return v


def _wire_emit(data, field, action):
    """Write `action` at `field` ('action' or nested 'chartConfig.datumAction'), keeping settings
    already folded into the parent object. An action the author gave is left alone."""
    parts = field.split(".")
    node = data
    for key in parts[:-1]:
        if not isinstance(node.get(key), dict):
            node[key] = {}
        node = node[key]
    if parts[-1] not in node:
        node[parts[-1]] = action


class _Scope:
    """One grid being filled: a tab, or a group's own inner grid."""

    def __init__(self, title, columns, limit_rows, grid, children):
        self.title = title
        self.columns = columns
        self.limit_rows = limit_rows
        self.grid = grid               # the dict written to JSON; "rows" is kept current
        self.children = children
        self.rects = []                # (row, col, rows, cols, name)
        self.line_top = 0
        self.col = 0
        self.line_height = 0
        self.bottom = 0
        self.last = None
        self.owner = None              # the Group this grid belongs to (it grows as controls land in it)

    def place(self, name, rows, cols, row, col):
        if (row is None) != (col is None):
            raise LayoutError("%s: give both row= and col=, or neither" % name)
        if cols > self.columns:
            raise LayoutError("%s is %d columns wide; %s has only %d" % (name, cols, self.title, self.columns))
        explicit = row is not None
        if explicit:
            if row < 0 or col < 0:
                raise LayoutError("%s: row and col start at 0" % name)
            if col + cols > self.columns:
                raise LayoutError("%s at column %d with %d columns sticks out past column %d of %s"
                                  % (name, col, cols, self.columns, self.title))
        else:
            if self.col + cols > self.columns:
                self.line_top += self.line_height
                self.col = 0
                self.line_height = 0
            row, col = self.line_top, self.col
        for r, c, rr, cc, other in self.rects:
            if row < r + rr and r < row + rows and col < c + cc and c < col + cols:
                raise LayoutError("%s at [%d, %d] overlaps %s at [%d, %d] in %s"
                                  % (name, row, col, other, r, c, self.title))
        if self.limit_rows and row + rows > self.limit_rows:
            raise LayoutError("%s would reach row %d; a tab holds %d rows and %s is full. Put it on "
                              "another tab, or a group in a carousel" % (name, row + rows, self.limit_rows, self.title))
        if not explicit:
            self.col = col + cols
            if rows > self.line_height:
                self.line_height = rows
        self.rects.append((row, col, rows, cols, name))
        self.last = len(self.rects) - 1
        if row + rows > self.bottom:
            self.bottom = row + rows
        self.grid["rows"] = self.bottom
        return row, col

    def resize(self, index, rows):
        """Make the placed control number `index` `rows` tall (a group sized to its contents)."""
        row, col, old, cols, name = self.rects[index]
        if rows == old:
            return
        for i, (r, c, rr, cc, other) in enumerate(self.rects):
            if i != index and row < r + rr and r < row + rows and col < c + cc and c < col + cols:
                raise LayoutError("%s needs %d rows for what is in it and then overlaps %s at [%d, %d] in %s; "
                                  "move it, or give it fewer controls" % (name, rows, other, r, c, self.title))
        if self.limit_rows and row + rows > self.limit_rows:
            raise LayoutError("%s needs %d rows for what is in it and would reach row %d; a tab holds %d rows. "
                              "Give it more columns=, or fewer controls" % (name, rows, row + rows, self.limit_rows))
        self.rects[index] = (row, col, rows, cols, name)
        self.bottom = 0
        self.line_height = 0
        for r, c, rr, cc, other in self.rects:
            if r + rr > self.bottom:
                self.bottom = r + rr
            if r == self.line_top and rr > self.line_height:
                self.line_height = rr
        self.grid["rows"] = self.bottom


class Tab:
    """`with layout.tab("Log") as t:`: controls added meanwhile land on this tab (or via `t.ui`).

    Attributes:
        ui: The same `layout.ui`, but its controls always land on this tab, in or out of the `with`.
    """

    def __init__(self, layout, scope):
        self._layout = layout
        self._scope = scope
        self.ui = UI(layout, scope)

    def __enter__(self):
        self._layout._open.append(self._scope)
        return self

    def __exit__(self, *exc):
        self._layout._open.pop()
        return None


class Layout:
    """One CAR-TER smart layout: its controls, its look and the logic that runs while it is open.

    `layout = Layout("Water")`, then add controls with `layout.ui.<control>(...)`, group them in `layout.tab(...)`,
    and write what happens as decorated functions (`@layout.every(60)`, `@layout.feed(...)`, `@button.on`).

    Args:
        name: The layout's name, shown in the app. It also makes the default id.
        id: The layout's id: letters, digits, _ and -. Leave out to derive it from the name.
        version: The layout's version text, for example "1.0.0". Copies of one layout only share
            values with the same build.
        by: Who made it, shown with the layout.
        hosts: The web hosts this layout may read from, as one host or a list of hosts, for example
            ["api.example.com"]. Addresses written in `@layout.feed(...)` are added for you.
        **old: Not used. Settings of the older builder (cols, rows, accent, connection) are refused with a
            message saying where that builder went.
    """
    def __init__(self, name: str, *, id: str | None = None, version: str = "1.0.0", by: str | None = None,
                 hosts: str | list | tuple = (), **old: object) -> None:
        if old:
            if "web" in old:
                raise LayoutError("Layout(web=...) is now Layout(hosts=...): web is the name of layout.web(url, path=...), the web source")
            if any(k in _OLD_BUILDER for k in old):
                raise LayoutError(_OLD_BUILDER_SAYS)
            raise LayoutError("Layout has no setting '%s'; it takes name, id, version, by and hosts" % sorted(old)[0])
        self.name = name
        self.id = id if id is not None else slug(name, "layout")
        self.version = version
        self.by = by
        self.hosts = _hosts(hosts)
        self._file = None              # the file that built this layout (CPython only), for the static check
        self._globals = None
        try:
            import sys
            getter = getattr(sys, "_getframe", None)
            if getter is not None:
                g = getter(1).f_globals
                self._globals = g
                self._file = g.get("__file__")
        except (ImportError, ValueError, AttributeError):
            pass
        self._groups = []              # every Group made, finished (sized to its contents) at exit or to_dict
        self._tabs = []                # (scope, dict)
        self._open = []
        self._implicit = None
        self._ids = {}
        self._theme = None
        self._ui = UI(self)
        self._runtime = None           # set while the layout runs (smart_run.attach)
        self._ran = False              # True once the layout has run: the seeds are then fixed
        self._controls = []            # every Control added, in order
        self._sensors = []             # sensors a handler reads: written as `publishers`
        self._decorators = []          # (kind, args, fn, together) recorded before the layout runs
        self._records = []             # tables the app keeps (layout.records)
        self._glance = {}              # the surfaces outside the app (widget, live_activity, lock_screen, control_center)

    def __enter__(self):
        raise LayoutError(_OLD_BUILDER_SAYS)

    def __exit__(self, *exc):
        return None

    @property
    def ui(self) -> UI:
        """Add controls: `layout.ui.statTile("Count", value=0)`, one method per control type (`group` makes a card).

        Controls land on the open tab, or on a first tab named like the layout when none is open.
        """
        return self._ui

    # ---- tabs and theme -------------------------------------------------
    def tab(self, title: str, *, icon: str | None = None, columns: int = 4) -> Tab:
        """A page of the layout: `with layout.tab("Log"):` puts the controls made inside it on that page.

        Args:
            title: The tab's name in the app.
            icon: An SF Symbols name for the tab, for example "list.bullet". Leave out for a plain grid icon.
            columns: How many columns the tab's grid has; controls wrap at the edge.

        Returns:
            The tab, for `with`; its `ui` adds controls to it directly.
        """
        return Tab(self, self._new_tab(title, icon, columns))

    def _new_tab(self, title, icon, columns=4):
        grid = {"columns": columns, "rows": 1}
        children = []
        d = {"title": title, "icon": icon or _DEFAULT_ICON, "grid": grid, "children": children}
        scope = _Scope('tab "%s"' % title, columns, MAX_ROWS, grid, children)
        self._tabs.append((scope, d))
        return scope

    def _current(self, scope):
        if scope is not None:
            return scope
        if self._open:
            return self._open[-1]
        if self._implicit is None:
            self._implicit = self._new_tab(self.name, None)
            self._tabs.insert(0, self._tabs.pop())
        return self._implicit

    def theme(self, *, pack: str | None = None, accent: str | None = None,
              appearance: str | dict | None = None) -> None:
        """Set the layout's look once: a ready theme pack, an accent colour and light or dark.

        Args:
            pack: The name of a theme pack, for example "midnight". An unknown name lists the real ones.
            accent: The one highlight colour, as "#RRGGBB" or a palette name, on top of the pack.
            appearance: "system", "dark" or "light"; or the appearance object, like {"colorScheme": "dark"}.
        """
        if self._theme is not None:
            raise LayoutError("theme is set once per layout; it was already set to %s" % json.dumps(self._theme))
        theme = {}
        look = {}
        if pack is not None:
            if pack not in THEMES:
                raise LayoutError("no theme pack '%s'; documented: %s" % (pack, ", ".join(sorted(THEMES))))
            theme = _clone(THEMES[pack]["theme"])
            look = _clone(THEMES[pack]["appearance"])
        if accent is not None:
            theme["accentColor"] = accent
        if appearance is not None:
            if isinstance(appearance, dict):
                scheme = appearance.get("colorScheme")
                if scheme is not None and scheme not in ("system", "dark", "light"):
                    raise LayoutError("appearance colorScheme is 'system', 'dark' or 'light', not %r" % (scheme,))
                for key in appearance:
                    look[key] = _clone(appearance[key])
            elif isinstance(appearance, str):
                if appearance not in ("system", "dark", "light"):
                    raise LayoutError("appearance is 'system', 'dark' or 'light', not %r" % (appearance,))
                look["colorScheme"] = appearance
            else:
                raise LayoutError("appearance is 'system', 'dark' or 'light', or the appearance object "
                                  "like {\"colorScheme\": \"dark\"}; got %r" % (appearance,))
        self._theme = {"theme": theme, "appearance": look}

    # ---- adding ---------------------------------------------------------
    def _make_id(self, want, ctype, given):
        if given is not None:
            ok = isinstance(given, str) and given != "" and all(("a" <= c <= "z") or ("A" <= c <= "Z") or ("0" <= c <= "9") or c in "_-" for c in given)
            if not ok:
                raise LayoutError("id %r: use letters, digits, _ and -" % (given,))
            if given in self._ids:
                raise LayoutError("id '%s' is already used by %s" % (given, self._ids[given]))
            return given
        base = slug(want or "", ctype)
        if base[0].isdigit():
            base = snake(ctype) + "_" + base
        out = base
        n = 2
        while out in self._ids:
            out = "%s_%d" % (base, n)
            n += 1
        return out

    def _fields(self, ctype):
        names = set(["id", "label", "position", "span", "type"])
        for f in _resources.catalog()[ctype].get("fields", []):
            names.add(f["name"])
        fold = KINDS[ctype]["fold"]
        for f in _resources.catalog()[ctype].get("fields", []):
            if f.get("group") == "history" and f["name"] not in fold:
                names.discard(f["name"])           # the history's own settings: written inside history=
        names.update(fold)
        names.update(fold.values())
        return names

    def _history_keys(self, ctype):
        """The names that belong inside this control's history=, from the catalog (empty: it has none)."""
        fields = _resources.catalog()[ctype].get("fields", [])
        return [f["name"] for f in fields if f.get("group") == "history"]

    def _add(self, ctype, label, kw, scope=None):
        kind = KINDS[ctype]
        kw = dict(kw)
        if label is not None and not isinstance(label, str):
            raise LayoutError("%s: the label is text, like layout.ui.%s(\"Name\"); got %r" % (ctype, ctype, label))
        name = '%s "%s"' % (ctype, label) if label else ctype
        row = kw.pop("row", None)
        col = kw.pop("col", None)
        rows = kw.pop("rows", None)
        cols = kw.pop("cols", None)
        given_id = kw.pop("id", None)
        keep = kw.pop("keep", False)
        daily = kw.pop("daily", False)
        shared = kw.pop("shared", False)
        does = kw.pop("does", None)
        source = kw.pop("source", None)
        known = self._fields(ctype)
        for key in kw:
            if key not in known and key != "value":
                if key in self._history_keys(ctype):
                    raise LayoutError("%s: '%s' is a setting of the %s's history; write it inside history=, "
                                      "for example history={'%s': ...}" % (ctype, key, ctype, key))
                names = near(key, sorted(known - set(["type", "id", "position", "span"])))
                raise LayoutError("%s has no field '%s'; documented: %s" % (ctype, key, ", ".join(names)))
        props = {}
        fold = kind["fold"]
        for key, val in kw.items():
            if key == "value":
                if "defaultValue" in kw:
                    raise LayoutError("%s: give value= or defaultValue=, not both" % name)
                props["defaultValue"] = convert(ctype, label, val)
            elif key in fold:
                parent = fold[key]
                inner = props.get(parent)
                if inner is None:
                    inner = props[parent] = _clone(kw[parent]) if isinstance(kw.get(parent), dict) else {}
                elif inner is kw.get(parent):
                    inner = props[parent] = _clone(inner)
                if key in inner:
                    raise LayoutError("%s: '%s' is given both as %s= and inside %s=" % (name, key, key, parent))
                inner[key] = val
            elif key not in props:
                props[key] = _clone(val)
        if shared:
            if keep:
                raise LayoutError("%s: shared=True already remembers the value on every copy; drop keep=True" % name)
            if daily:
                raise LayoutError("%s: shared and daily do not combine: each copy would reset the same value; "
                                  "reset it from one handler with @layout.daily" % name)
            if not kind["receives"]:
                raise LayoutError("%s shows no value, so there is nothing to share" % name)
        if daily and "defaultValue" not in props:
            raise LayoutError("%s: daily needs a value to go back to: pass value=" % name)
        if keep and "defaultValue" not in props:
            raise LayoutError("%s: keep needs a value to go back to: pass value=" % name)
        if kind["needs_seed"] and "defaultValue" not in props and not isinstance(source, (smart_does.View, smart_does.History)):
            raise LayoutError("%s needs a starting value: pass value=. It shows until real data arrives, "
                              "for example value=%s" % (name, json.dumps(kind["sample"])))
        if label is not None:
            props["label"] = label
        tab = self._current(scope)
        if shared:
            from .peers import MAX_KEY
            if len(self._make_id(label, ctype, given_id)) > MAX_KEY:
                raise LayoutError("%s: its id is longer than %d characters, the most a shared value's name can be; "
                                  "give a shorter id=" % (name, MAX_KEY))
        rows = rows if rows is not None else kind["span"][0]
        cols = cols if cols is not None else kind["span"][1]
        cid = self._make_id(label, ctype, given_id)
        try:
            data = control(ctype, id=cid, **props)
        except ValueError as e:
            raise LayoutError(str(e))
        ctl = Control(self, data, label, keep, daily, shared)
        ctl._scope = tab
        if does is not None and source is not None:
            raise LayoutError("%s: a control that reads %s can't also have does=; put does= on a separate button"
                              % (name, "the web" if isinstance(source, smart_does.WebSource) else "records"))
        if does is not None:                   # checked before anything is placed: a refusal leaves no trace
            ctl._does = smart_does.check_does(self, ctl, does)
            ctl._does_many = isinstance(does, (list, tuple))
        hosts = self.hosts
        if source is not None:
            ctl._source = smart_does.check_source(ctl, source)
            if ctl._source.host() is not None and ctl._source.host() not in hosts:
                hosts = _hosts(tuple(hosts) + (ctl._source.host(),))      # the web host the app reads from
        r, c = tab.place(name, rows, cols, row, col)
        smart_does.claim_form(ctl, tab)
        data["position"] = [r, c]
        data["span"] = [rows, cols]
        if kind["receives"] and "sync" not in data:
            data["sync"] = [bind.listen(cid, filter={"msg_type": STATE})]
        if kind["emits"]:
            _wire_emit(data, kind["emits"]["field"], bind.command(cid))
        self._ids[cid] = name
        tab.children.append(data)
        self._controls.append(ctl)
        self.hosts = hosts
        self._grow(tab)
        return ctl

    def _grow(self, scope):
        """A control landed in `scope`: the group that owns it (and the group around that) grows to fit now,
        so what is added next flows below it, with or without `with`."""
        while scope is not None and scope.owner is not None:
            group = scope.owner
            if not group._sized:
                return                 # rows= was given: checked when the group is finished
            self._finish_group(group)
            scope = group._parent

    def _group(self, label, scope, *, id, row, col, rows, cols, columns, spacing, rowHeight, scale, hideBackground):
        parent = self._current(scope)
        name = 'group "%s"' % label if label else "group"
        if not isinstance(columns, int) or columns < 1 or columns > 12:
            raise LayoutError("%s: columns is 1 to 12, not %r" % (name, columns))
        given_rows = rows
        rows = rows if rows is not None else _GROUP_SPAN[0]
        cols = cols if cols is not None else min(_GROUP_SPAN[1], parent.columns)
        gid = self._make_id(label, "group", id)
        grid = {"columns": columns, "rows": 1}
        for key, val in (("spacing", spacing), ("rowHeight", rowHeight), ("scale", scale)):
            if val is not None:
                grid[key] = val
        children = []
        data = {"type": "group", "id": gid}
        if label is not None:
            data["label"] = label
        r, c = parent.place(name, rows, cols, row, col)
        data["position"] = [r, c]
        data["span"] = [rows, cols]
        data["grid"] = grid
        if hideBackground:
            data["hideBackground"] = True
        data["children"] = children
        self._ids[gid] = name
        parent.children.append(data)
        inner = _Scope(name, columns, None, grid, children)
        group = Group(self, data, label, inner)
        inner.owner = group
        group._parent = parent
        group._rect = parent.last
        group._name = name
        group._sized = given_rows is None         # no rows=: it takes the height of what is in it
        self._groups.append(group)
        self._grow(parent)                        # a group that lands in a group grows that one
        return group

    def _finish_group(self, group):
        """Size a group to its contents (no rows=), or refuse contents that do not fit (rows= given)."""
        need = group._scope.bottom
        have = group._d["span"][0]
        if not need:
            return
        if group._sized:
            if group._d.get("label"):
                need += 1              # the title above the controls takes a row (groups.md: rows for what it holds, plus its title)
            if need != have:
                group._parent.resize(group._rect, need)
                group._d["span"][0] = need
        elif need > have:
            raise LayoutError("%s: what is in it is %d rows tall but rows=%d; give rows=%d or more, or "
                              "give the group more columns= so the controls sit side by side"
                              % (group._name, need, have, need))

    # ---- logic: timers and wake-ups, recorded now, registered when the layout runs ----
    def _record(self, kind, args, together):
        def register(fn):
            entry = (kind, args, fn, together)
            self._decorators.append(entry)
            if self._runtime is not None:
                self._runtime.register_decorator(entry)
            return fn
        return register

    def every(self, seconds: int | float, *, now: bool = False, together: bool = False):
        """`@layout.every(60)`: run the function every that many seconds while the layout runs.

        Args:
            seconds: Time between runs, at least 1.
            now: Also run once when the layout starts.
            together: Let it run while another handler is running, instead of waiting its turn.
        """
        if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or seconds < 1:
            raise LayoutError("every: at least 1 second between runs, not %r" % (seconds,))
        return self._record("every", (seconds, bool(now)), together)

    def daily(self, at: str, *, together: bool = False):
        """`@layout.daily("07:30")`: run the function at that time of day on the phone's clock.

        Args:
            at: The time as "HH:MM", 24 hours.
            together: Let it run while another handler is running, instead of waiting its turn.
        """
        ok = False
        if isinstance(at, str):
            parts = at.split(":")
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                ok = int(parts[0]) < 24 and int(parts[1]) < 60
        if not ok:
            raise LayoutError('daily: the time is "HH:MM", like "07:30"; got %r' % (at,))
        return self._record("daily", (at,), together)

    def _bare_or_called(self, kind, fn, together, args=()):
        if fn is not None and callable(fn):
            return self._record(kind, args, together)(fn)
        return self._record(kind, args, together)

    def on_start(self, fn: object = None, *, together: bool = False):
        """`@layout.on_start`: run the function once each time the layout starts, before the first screen is sent.

        Kept and shared values are back by then, so the function can read them, set a value or `bind` a shared one.
        It runs alone, like every handler (unless `together`), and the screen first shows what it set.

        Args:
            fn: The function, when used without brackets.
            together: Let it run while another handler is running, instead of waiting its turn.
        """
        return self._bare_or_called("on_start", fn, together)

    def on_day(self, fn: object = None, *, together: bool = False):
        """`@layout.on_day`: run the function with the clock when the date changes while the layout runs.

        Args:
            fn: The function, when used without brackets.
            together: Let it run while another handler is running, instead of waiting its turn.
        """
        return self._bare_or_called("on_day", fn, together)

    def on_wake(self, fn: object = None, *, together: bool = False):
        """`@layout.on_wake`: run the function with the reason when the app wakes the layout in the background.

        Args:
            fn: The function, when used without brackets.
            together: Let it run while another handler is running, instead of waiting its turn.
        """
        return self._bare_or_called("on_wake", fn, together)

    def feed(self, url: str, fn: object = None, *, together: bool = False, into: Control | None = None, **kw: object):
        """`@layout.feed(url, every=900)`: read an address on a schedule while the layout runs; the function turns the answer into values to show.

        Registered when the layout starts, like `every`; use it at the top level, not inside a handler.

        Args:
            url: The address to read.
            fn: Turns the parsed answer into a dict of values, when not used as a decorator.
            together: Let it run while another handler is running, instead of waiting its turn.
            into: A control to show the answer: the function then returns the one value, and the control
                shows it with its own stale look when the address stops answering (after three reads
                missed). The last answer is shown at once when the layout opens, also offline. The control
                listens to the feed only, so do not also set its `.value`.
            **kw: `every` seconds (at least 60), `name`, `text`, `headers`, `empty`.
        """
        for key in kw:
            if key not in _FEED_KEYWORDS:
                raise LayoutError("feed has no keyword '%s'; its keywords are: %s"
                                  % (key, ", ".join(_FEED_KEYWORDS + ("together", "into"))))
        every = kw.get("every", 900)
        if not isinstance(every, (int, float)) or isinstance(every, bool) or every < 60:
            raise LayoutError("feed: at least 60 seconds between reads, not %r" % (every,))
        if into is not None:
            kind = KINDS.get(getattr(into, "type", None))
            if not isinstance(into, Control) or not kind or not kind["receives"]:
                raise LayoutError("feed: into= takes a control that shows a value, like layout.ui.gauge(...)")
            kw.setdefault("name", "feed_" + into.id)
            into._d["sync"] = [dict(bind.listen("value", filter={"msg_type": kw["name"]}),
                                    timestampPath="fetched_at", staleAfter=int(every * 3))]
            return self._bare_or_called("feed", fn, together, (url, kw, into))
        return self._bare_or_called("feed", fn, together, (url, kw))

    def sensor(self, name: str, fn: object = None, *, together: bool = False):
        """`@layout.sensor("heading")`: run the function with each reading of a phone sensor while the layout runs.

        The reading is a dict: `reading["value"]` is the sensor's main reading (None when this one has none),
        `reading["values"]` all of its fields, `reading["observed_at_ms"]` when it was taken, `reading["device_id"]` the phone.
        It is the same however the reading left the phone; `reading["route"]` says which way.

        Registered when the layout starts, like `every`; use it at the top level, not inside a handler.

        Args:
            name: The sensor, by its name on the sensors page (`carterkit doc sensors`), like heading, location,
                steps or network.
            fn: The function, when not used as a decorator.
            together: Let it run while another handler is running, instead of waiting its turn.
        """
        if not isinstance(name, str) or not name:
            raise LayoutError("sensor: give the sensor's name, like \"heading\"")
        if name not in _SENSORS:
            raise LayoutError("sensor: no phone sensor '%s'; they are: %s" % (name, ", ".join(_SENSORS)))
        if name not in self._sensors:
            self._sensors.append(name)           # the layout publishes it: the app only sends what the layout asks for
        return self._bare_or_called("sensor", fn, together, (name,))

    # ---- the rest of the hub, once the layout runs ----------------------
    def _hub(self, name):
        if self._runtime is None:
            raise LayoutError("%s works once the layout runs: use it inside a handler" % name)
        return self._runtime.hub

    @property
    def state(self):
        """A small store that outlives restarts: `await layout.state.get("k")`, `set`, `delete`, `keys`."""
        return self._hub("state").store

    @property
    def shared(self):
        """Named values every copy of this layout keeps; the newest change wins."""
        return self._hub("shared").shared

    @property
    def peers(self):
        """The other copies of this layout: who is here, messages, the host."""
        return self._hub("peers").peers

    @property
    def files(self):
        """The package's data files: `await layout.files.text(path)`."""
        return self._hub("files").files

    def now(self):
        """The phone's clock: `clock = await layout.now()` gives epoch, year, month, day, hour, minute, second, weekday."""
        return self._hub("now").now()

    def fetch(self, url: str, **kw: object):
        """One web request: `r = await layout.fetch(url)`; `r.json()` reads the answer.

        Args:
            url: The address; its host must be one the package declares.
            **kw: `method`, `headers`, `json` (a JSON body), `body` (text), `timeout` seconds.
        """
        return self._hub("fetch").fetch(url, **kw)

    def toast(self, title: str, message: str | None = None, **kw: object):
        """A short message in the app: `await layout.toast("Saved")`.

        Args:
            title: The headline.
            message: A line under it.
            **kw: `style`, `duration_s`, `haptic`, `icon`, `action`, `on_action`, `id`.
        """
        return self._hub("toast").toast(title, message, **kw)

    def confirm(self, title: str, message: str | None = None, **kw: object):
        """Ask the person to confirm: `await layout.confirm("Reset?")` gives "confirm", "cancel", "timeout" or "busy".

        Args:
            title: The question.
            message: More detail.
            **kw: `confirm_label`, `destructive`, `cancel_label`, `timeout_s`.
        """
        return self._hub("confirm").confirm(title, message, **kw)

    def progress(self, title: str, **kw: object):
        """A task the app shows: `async with layout.progress("Syncing") as p:`.

        Args:
            title: What is happening.
            **kw: `value`, `done`, `total`, `unit`, `detail`, `cancellable`, `show` and the rest of the hub's progress options.
        """
        return self._hub("progress").progress(title, **kw)

    # ---- surfaces outside the app: widgets, the Live Activity, the lock screen, Control Center ----
    def _tile(self, control, what, plain=False):
        if not isinstance(control, Control) or isinstance(control, Group):
            raise LayoutError("%s shows controls of this layout, like layout.%s(total); got %s"
                              % (what, what, "a group (name the controls in it)" if isinstance(control, Group)
                                 else repr(control)))
        if control._layout is not self:
            raise LayoutError("%s: %s is a control of another layout" % (what, control.label or control.id))
        kind = "value" if plain else _TILES.get(control.type, "value")
        if kind in ("toggle", "button", "step") and not SURFACE_PRESSES:
            if control.type == "button":
                raise LayoutError("%s: %s is a button, and %s" % (what, control.label or control.id, SURFACE_PRESSES_SAYS))
            kind = "value"              # a toggle, stepper or slider still shows what it holds
        tile = {"tile": kind, "control": control.id}
        if kind == "step":
            step = control._d.get("step")
            tile["delta"] = step if isinstance(step, (int, float)) and not isinstance(step, bool) and step else 1
        return tile

    def _scene(self, show, what, plain=False):
        """Rows of tiles from controls: each argument is one row, a control or a list of controls side by side."""
        if not show:
            raise LayoutError("%s needs at least one control to show, like layout.%s(total)" % (what, what))
        rows = []
        for item in show:
            row = item if isinstance(item, (list, tuple)) else [item]
            if not row:
                raise LayoutError("%s: a row needs at least one control" % what)
            rows.append([self._tile(c, what, plain) for c in row])
        return rows

    def _surface(self, rows):
        g = self._glance
        if "hero" not in g:
            for row in rows:
                for tile in row:
                    if tile["tile"] not in ("button", "toggle", "step"):
                        g.setdefault("hero", tile["control"])
        return g

    def widget(self, *show: object, title: str | None = None, size: str = "medium", id: str | None = None,
               icon: str | None = None, **other: object) -> None:
        """A widget for the Home Screen or Lock Screen that shows these controls: `layout.widget(total, size="small")`.

        Each argument is one row: a control, or a list of controls side by side. The person adds the widget
        themselves (the "Layout Scene" widget) and picks it by its title. A gauge shows as a gauge, a ring as a
        ring; everything else shows its value. A widget shows values only in this version: a button on it is
        refused (buttons on surfaces arrive with a later CAR-TER).

        Args:
            *show: The controls, one row each; a list is one row of several.
            title: The name in the widget gallery. Default: the layout's name.
            size: "small", "medium" or "large" for the Home Screen; "lock", "circle" or "inline" for the Lock
                Screen. small, lock, circle and inline show one row; circle and inline one control.
            id: A fixed id for the widget. Default: made from the title and the size.
            icon: An SF Symbols name shown in the gallery.
        """
        for key in other:
            raise LayoutError("widget has no keyword '%s'; its keywords are: title, size, id, icon" % key)
        if size not in WIDGET_SIZES:
            raise LayoutError("widget: size is one of small, medium, large, lock, circle, inline; got %r" % (size,))
        family, most_rows, most_tiles = WIDGET_SIZES[size]
        rows = self._scene(show, "widget", plain=size in ("lock", "inline"))
        if most_tiles is not None and (len(rows) > 1 or len(rows[0]) > most_tiles):
            raise LayoutError("widget: a %s widget shows one control; give it one, or use size=\"small\"" % size)
        if most_rows is not None and len(rows) > most_rows:
            raise LayoutError("widget: a %s widget shows one row; put the controls side by side in a list, like "
                              "layout.widget([a, b], size=\"%s\"), or use size=\"medium\"" % (size, size))
        if size == "circle" and rows[0][0]["tile"] not in ("gauge", "ring", "value"):
            rows[0][0] = {"tile": "value", "control": rows[0][0]["control"]}
        wid = id if id is not None else "%s_%s" % (slug(title or self.name, "widget"), size)
        widgets = self._glance.get("widgets", [])
        for w in widgets:
            if w["id"] == wid:
                raise LayoutError("widget: there is already a %s widget '%s'; give this one its own title= or id="
                                  % (size, wid))
        entry = {"id": wid, "title": title or self.name}
        if icon is not None:
            entry["icon"] = icon
        entry["families"] = [family]
        entry["scene"] = {"rows": rows}
        self._surface(rows).setdefault("widgets", widgets).append(entry)

    def live_activity(self, *show: object, buttons: list | tuple = (), tier: str | None = None) -> None:
        """A Live Activity while the layout is open: these controls in the Dynamic Island and on the Lock Screen.

        `layout.live_activity(progress, buttons=[pause])`. The first control is also the small one beside the
        island. There is room for two rows; the buttons share the last one.

        Args:
            *show: The controls, one row each; a list is one row of several.
            buttons: Controls the person can press there: a button, toggle, stepper or slider. Not in this
                version: it is refused until a later CAR-TER can run them.
            tier: How fresh it is kept: "realtime", "fresh" (the default), "periodic" or "manual".
        """
        from .glance import LIVE_TIERS
        if tier is not None and tier not in LIVE_TIERS:
            raise LayoutError("live_activity: tier is one of %s; got %r" % (", ".join(LIVE_TIERS), tier))
        if "island" in self._glance:
            raise LayoutError("live_activity is set once per layout; name every control in the one call")
        rows = self._scene(show, "live_activity")
        if not isinstance(buttons, (list, tuple)):
            buttons = [buttons]
        pressed = []
        if buttons and not SURFACE_PRESSES:
            raise LayoutError("live_activity: buttons= can't be used yet: %s" % SURFACE_PRESSES_SAYS)
        for b in buttons:
            tile = self._tile(b, "live_activity")
            if not isinstance(b, Control) or b.type not in _PRESSABLE:
                raise LayoutError("live_activity: buttons= takes controls a person presses: a button, toggle, stepper "
                                  "or slider; %s is a %s" % (b.label or b.id, b.type))
            pressed.append(tile)
        if pressed:
            rows.append(pressed)
        if len(rows) > LIVE_ROWS:
            raise LayoutError("live_activity: the Live Activity has room for %d rows (the buttons are one); got %d. "
                              "Put controls side by side in a list, like layout.live_activity([a, b])"
                              % (LIVE_ROWS, len(rows)))
        first = rows[0][0]
        small = {"tile": first["tile"] if first["tile"] in ("ring", "light", "value") else "value",
                 "control": first["control"]}
        g = self._surface(rows)
        g["liveActivity"] = True
        if tier is not None:
            g["live"] = {"tier": tier}
        g["island"] = {"compactLeading": {"tile": "icon"}, "compactTrailing": small, "minimal": dict(small),
                       "expanded": {"bottom": {"rows": rows}}}

    def lock_screen(self, *show: object) -> None:
        """The banner on the Lock Screen while the layout's Live Activity runs: `layout.lock_screen(total, [a, b])`.

        Without it the banner shows what `live_activity` shows. Calling it turns the Live Activity on.

        Args:
            *show: The controls, one row each; a list is one row of several.
        """
        if "lockScreen" in self._glance:
            raise LayoutError("lock_screen is set once per layout; name every control in the one call")
        rows = self._scene(show, "lock_screen")
        g = self._surface(rows)
        g["liveActivity"] = True
        g["lockScreen"] = {"rows": rows}

    def control_center(self, control: Control, *, label: str | None = None, icon: str | None = None,
                       step: int | float | None = None) -> None:
        """A tile the person can add to Control Center, the Lock Screen corners or the Action button.

        Not in this version: it is refused with a message until a later CAR-TER can run a smart layout's
        buttons from there.

        `layout.control_center(lamp)` for a toggle or a button. A stepper or slider becomes a button that
        moves it by `step`: `layout.control_center(volume, step=10)`, and again with `step=-10` for down.

        Args:
            control: A toggle, a button, a stepper or a slider of this layout.
            label: The tile's name. Default: the control's label.
            icon: An SF Symbols name for the tile.
            step: For a stepper or slider: how much one press adds (negative to take away).
        """
        if not SURFACE_PRESSES:
            raise LayoutError("control_center can't be used yet: %s" % SURFACE_PRESSES_SAYS)
        self._tile(control, "control_center")
        name = control.label or control.id
        if control.type not in _PRESSABLE:
            raise LayoutError("control_center: iOS offers only switches and buttons there, so it takes a toggle, a "
                              "button, a stepper or a slider; %s is a %s" % (name, control.type))
        numeric = control.type in ("stepper", "slider")
        if numeric != (step is not None) or (numeric and (isinstance(step, bool) or not isinstance(step, (int, float)) or step == 0)):
            raise LayoutError("control_center: %s" % (
                "a %s becomes a button that moves it: pass step=, like layout.control_center(%s, step=10), and "
                "again with step=-10 for down" % (control.type, control.id) if numeric else
                "step= is for a stepper or slider; %s is a %s" % (name, control.type)))
        kind = "step" if numeric else control.type
        cid = control.id if not numeric else "%s_%s" % (control.id, "up" if step > 0 else "down")
        entries = self._glance.get("controls", [])
        for e in entries:
            if e["id"] == cid:
                raise LayoutError("control_center: %s is already there" % name)
        entry = {"id": cid, "kind": kind,
                 "label": label if label is not None else ("%s %s%s" % (name, "+" if step > 0 else "", step) if numeric else name)}
        if icon is not None:
            entry["icon"] = icon
        entry["control"] = control.id
        if numeric:
            entry["delta"] = step
        self._glance.setdefault("controls", entries).append(entry)

    # ---- records: tables the app keeps -----------------------------------
    def records(self, name: str, **fields: str | dict) -> "smart_does.Records":
        """A table the app keeps on the phone: `drinks = layout.records("drinks", ml="number", kind="string")`.

        A button adds a row with `does=drinks.add(ml=250)`, and a camera, text input, picker or the like adds one
        with the value it sends, `does=codes.add(code=codes.value)`; a list, a chart or a number shows the rows with
        `source=drinks.view(...)`. The app does all of it by itself, so a log runs on every phone with no layout
        logic. Rows stay when the layout is closed, edited or replaced.

        Args:
            name: The table's name: a lower-case letter, then letters, digits and _.
            **fields: Each field and its type: "string", "number", "integer", "bool", "date" or "json". Or the
                type with options, like `ml={"type": "number", "unit": "ml", "label": "Amount"}` (label,
                unit, required, default, choices, range, decimals and the rest of the app's field options).

        Returns:
            The records, for `does=` (`add`, with `.value` for the value of the control that adds the row) and
            `source=` (`view`).
        """
        r = smart_does.make_records(self, name, fields)
        self._records.append(r)
        return r

    # ---- output ---------------------------------------------------------
    def web(self, url: str, *, path: str, every: int | float = 900) -> "smart_does.WebSource":
        """A source for `source=`: the app reads `path` of the JSON at `url` every `every` seconds and shows it.

        `layout.ui.gauge("Temp", value=0, source=layout.web("https://api.example.com/t", path="main.temp"))`.
        The app reads it by itself, on every copy, whether or not layout logic runs; the address's host is
        added to the layout's hosts for you. Code cannot read or change a control filled this way (use
        `@layout.feed(url, every=..., into=...)` for that).

        Args:
            url: The address to read.
            path: Where the value is in the answer, as dotted names, like "main.temp".
            every: Seconds between reads, 60 to 86400.
        """
        return smart_does.web(url, path, every)

    def plan(self, used: dict | None = None) -> dict:
        """Where each control runs: `{id: {"runs": "app" | "logic", "why": text}}`.

        "app" means the app does it by itself (the fast path); "logic" means the layout's Python runs it,
        and `why` says what to change to make it "app" when that is possible.

        Args:
            used: Which code uses each control, `{id: text}`, from `carterkit.smart_static.check(layout)`.
                Leave out when unknown: then every control with a handler anywhere runs as layout logic.
        """
        return smart_does.plan(self, used)

    def apply_plan(self, plan: dict) -> None:
        """Remember which controls the app runs by itself, from `plan()`. While the layout then runs as
        logic, reading or setting the `.value` of such a control raises an error saying so, so a use the
        static check missed fails loudly instead of being lost.

        Args:
            plan: What `plan()` returned.
        """
        for c in self._controls:
            c._on_app = plan[c.id]["runs"] == "app"

    def to_dict(self, plan: dict | None = None) -> dict:
        """The layout as the JSON-ready dict the app reads: name, id, theme and tabs with their controls.

        Groups are sized to their contents first, so call it after the controls are added.

        Args:
            plan: What `plan()` returned. Controls it puts in the app get the app's own store and actions
                (a `local` source, `increment`, `toggle`...) instead of wiring for layout logic. Leave out
                and every control is wired for layout logic, except one with `source=`: the app always
                reads the web for that one itself.
        """
        if not self._tabs:
            self._current(None)
        for group in self._groups:
            self._finish_group(group)
        out = {"name": self.name, "id": self.id, "version": 1}
        if self._theme is not None:
            if self._theme["theme"]:
                out["theme"] = _clone(self._theme["theme"])
                if "accentColor" in out["theme"]:
                    out["accentColor"] = out["theme"]["accentColor"]
            if self._theme["appearance"]:
                out["appearance"] = _clone(self._theme["appearance"])
        if self._sensors:
            out["publishers"] = [{"sensor": n} for n in self._sensors]
        if self._glance:
            glance = {"title": self.name}
            if self._theme is not None and self._theme["theme"].get("accentColor"):
                glance["tint"] = self._theme["theme"]["accentColor"]
            for key in ("hero", "liveActivity", "live", "controls", "widgets", "island", "lockScreen"):
                if key in self._glance:
                    glance[key] = _clone(self._glance[key])
            out["glance"] = glance
        out["tabs"] = [_clone(d) for _, d in self._tabs]
        if plan is not None:
            smart_does.lower(self, plan, out)
        else:
            smart_does.lower_sources(self, out)
        return out

    def save(self, path: str) -> None:
        """Write the layout as JSON to a file, ready to open in the editor or push to a hub.

        Args:
            path: The file to write, for example "water.json".
        """
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(self.to_dict(), indent=2) + "\n")
