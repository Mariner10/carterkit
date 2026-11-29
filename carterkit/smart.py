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
from .controls import control
from .smart_kinds import KINDS, THEMES
from .smart_ui import Control, Group, UI, convert, near

STATE = "state"                # msg_type of the one frame the logic sends
MAX_ROWS = 10
_DEFAULT_ICON = "square.grid.2x2"
_GROUP_SPAN = (3, 2)           # group-def defaultSpan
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
        if row + rows > self.bottom:
            self.bottom = row + rows
        self.grid["rows"] = self.bottom
        return row, col


class Tab:
    """`with layout.tab("Log") as t:`: controls added meanwhile land on this tab (or via `t.ui`)."""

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
    def __init__(self, name, *, id=None, version="1.0.0", by=None, web=()):
        self.name = name
        self.id = id if id is not None else slug(name, "layout")
        self.version = version
        self.by = by
        self.web = tuple(web)
        self._tabs = []                # (scope, dict)
        self._open = []
        self._implicit = None
        self._ids = {}
        self._theme = None
        self._ui = UI(self)
        self._runtime = None           # set while the layout runs (Task 4)

    @property
    def ui(self):
        return self._ui

    # ---- tabs and theme -------------------------------------------------
    def tab(self, title, *, icon=None, columns=4):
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

    def theme(self, *, pack=None, accent=None, appearance=None):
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
            if appearance not in ("system", "dark", "light"):
                raise LayoutError("appearance is 'system', 'dark' or 'light', not %r" % (appearance,))
            look["colorScheme"] = appearance
        self._theme = {"theme": theme, "appearance": look}

    # ---- adding ---------------------------------------------------------
    def _make_id(self, want, ctype, given):
        if given is not None:
            ok = given != "" and all(("a" <= c <= "z") or ("A" <= c <= "Z") or ("0" <= c <= "9") or c == "_" for c in given)
            if not ok:
                raise LayoutError("id %r: use letters, digits and _" % (given,))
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
        names.update(fold)
        names.update(fold.values())
        return names

    def _add(self, ctype, label, kw, scope=None):
        kind = KINDS[ctype]
        kw = dict(kw)
        name = '%s "%s"' % (ctype, label) if label else ctype
        row = kw.pop("row", None)
        col = kw.pop("col", None)
        rows = kw.pop("rows", None)
        cols = kw.pop("cols", None)
        given_id = kw.pop("id", None)
        keep = kw.pop("keep", False)
        daily = kw.pop("daily", False)
        known = self._fields(ctype)
        for key in kw:
            if key not in known and key != "value":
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
        if daily and "defaultValue" not in props:
            raise LayoutError("%s: daily needs a value to go back to: pass value=" % name)
        if kind["needs_seed"] and "defaultValue" not in props:
            raise LayoutError("%s needs a starting value: pass value=. It shows until real data arrives, "
                              "for example value=%s" % (name, json.dumps(kind["sample"])))
        if label is not None:
            props["label"] = label
        tab = self._current(scope)
        rows = rows if rows is not None else kind["span"][0]
        cols = cols if cols is not None else kind["span"][1]
        cid = self._make_id(label, ctype, given_id)
        try:
            data = control(ctype, id=cid, **props)
        except ValueError as e:
            raise LayoutError(str(e))
        r, c = tab.place(name, rows, cols, row, col)
        data["position"] = [r, c]
        data["span"] = [rows, cols]
        if kind["receives"] and "sync" not in data:
            data["sync"] = [bind.listen(cid, filter={"msg_type": STATE})]
        if kind["emits"]:
            _wire_emit(data, kind["emits"]["field"], bind.command(cid))
        self._ids[cid] = name
        tab.children.append(data)
        return Control(self, data, label, keep, daily)

    def _group(self, label, scope, *, id, row, col, rows, cols, columns, spacing, rowHeight, scale, hideBackground):
        parent = self._current(scope)
        name = 'group "%s"' % label if label else "group"
        if not isinstance(columns, int) or columns < 1 or columns > 12:
            raise LayoutError("%s: columns is 1 to 12, not %r" % (name, columns))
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
        return Group(self, data, label, inner)

    # ---- output ---------------------------------------------------------
    def to_dict(self):
        if not self._tabs:
            self._current(None)
        out = {"name": self.name, "id": self.id, "version": 1}
        if self._theme is not None:
            if self._theme["theme"]:
                out["theme"] = _clone(self._theme["theme"])
                if "accentColor" in out["theme"]:
                    out["accentColor"] = out["theme"]["accentColor"]
            if self._theme["appearance"]:
                out["appearance"] = _clone(self._theme["appearance"])
        out["tabs"] = [_clone(d) for _, d in self._tabs]
        return out

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(self.to_dict(), indent=2) + "\n")
