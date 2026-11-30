"""The static check behind `Layout.plan(used=...)`: which controls does the layout's own code reach?

Computer only (it needs `ast`, which the phone engine does not have). `project` and `check` call
`check(layout)` and pass the result to `Layout.plan(used=...)`.

A control the code never names, apart from its own declaration and the `does=` / `source=` of
other controls, can be run by the app alone. A control with no module-level name cannot be
traced, so when any handler exists it counts as used.

Code that can reach a control without naming it defeats a name search, so it trips a wire and
every control then counts as used: `globals`, `vars`, `locals`, `getattr`, `setattr`, `delattr`,
`eval`, `exec`, `__import__`, `sys.modules` (however `sys` is imported), `import __main__`, a private
attribute of the layout, its ui or a control (`_controls`, whatever the base), any import of the
project's own modules (a sibling file), and the layout used as a bare value (passed, returned, stored,
put in a container, a default argument): only `layout.<name>` is a safe use of it.
"""
import ast
import os

from .smart_does import Used
from .smart_ui import Control

_WIRE_NAMES = ("globals", "vars", "locals", "getattr", "setattr", "delattr", "eval", "exec", "__import__")


def _is_ui_call(node):
    """`<x>.ui.<method>(...)`: a control declaration, the only place does= / source= are not code."""
    f = node.func
    return isinstance(f, ast.Attribute) and isinstance(f.value, ast.Attribute) and f.value.attr == "ui"


class _Walk(ast.NodeVisitor):
    def __init__(self, names, layout_names, private, folder, control_names=()):
        self.names = names              # name -> control id
        self.layout_names = layout_names
        self.private = private          # Layout internals that reach controls, on any base
        self.control_names = set(control_names) | set(names)   # names bound to a control or group
        self.folder = folder            # the file's folder: siblings are the project's own modules
        self.found = {}                 # control id -> text
        self.stack = []                 # enclosing function names
        self.wire = None                # first trip-wire: text
        self.sys_names = set(["sys"])

    def trip(self, node, what):
        if self.wire is None:
            self.wire = "line %d: %s" % (node.lineno, what)

    def _own_module(self, top):
        return (os.path.isfile(os.path.join(self.folder, top + ".py"))
                or os.path.isfile(os.path.join(self.folder, top, "__init__.py")))

    def visit_Import(self, node):
        for a in node.names:
            top = a.name.split(".")[0]
            if top == "__main__":
                self.trip(node, "import __main__ reaches any control")
            elif top == "sys":
                self.sys_names.add(a.asname or "sys")
            elif self._own_module(top):
                self.trip(node, "import %s (the project's own module) could reach any control" % top)

    def visit_ImportFrom(self, node):
        top = (node.module or "").split(".")[0]
        if node.level:
            self.trip(node, "a relative import (the project's own module) could reach any control")
        elif top == "__main__":
            self.trip(node, "import from __main__ reaches any control")
        elif top == "sys" and any(a.name in ("modules", "*") for a in node.names):
            self.trip(node, "from sys import modules reaches any control")
        elif top and self._own_module(top):
            self.trip(node, "import from %s (the project's own module) could reach any control" % top)

    def visit_Call(self, node):
        ui = _is_ui_call(node)
        self.visit(node.func)
        for a in node.args:
            self.visit(a)
        for kw in node.keywords:
            if ui and kw.arg in ("does", "source"):
                continue                # the closed form, in a declaration: not code
            self.visit(kw.value)

    def visit_Assign(self, node):
        own = isinstance(node.value, ast.Call) and _is_ui_call(node.value)
        if own and all(isinstance(t, ast.Name) for t in node.targets):
            self.visit(node.value)
            return
        self.generic_visit(node)

    def _fn(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_FunctionDef = _fn
    visit_AsyncFunctionDef = _fn

    def visit_Attribute(self, node):
        if node.attr == "modules" and isinstance(node.value, ast.Name) and node.value.id in self.sys_names:
            self.trip(node, "sys.modules could reach any control")
        if node.attr.startswith("_") and not node.attr.endswith("__"):
            base = node.value
            ours = ((isinstance(base, ast.Name) and (base.id in self.layout_names or base.id in self.control_names))
                    or (isinstance(base, ast.Attribute) and base.attr == "ui"))
            if node.attr in self.private or ours:
                self.trip(node, "the private attribute .%s could reach any control" % node.attr)
        if isinstance(node.value, ast.Name) and node.value.id in self.layout_names:
            return                      # layout.<name>: the one safe use of the layout
        self.generic_visit(node)

    def visit_Name(self, node):
        if node.id in _WIRE_NAMES:
            self.trip(node, "%s could reach any control" % node.id)
        if node.id in self.layout_names and not isinstance(node.ctx, ast.Store):
            self.trip(node, "the layout is used as a value (%s), so code could reach any control" % node.id)
        cid = self.names.get(node.id)
        if cid is not None and cid not in self.found:
            if self.stack:
                self.found[cid] = "handler %s uses it (line %d)" % (self.stack[-1], node.lineno)
            else:
                self.found[cid] = "code at line %d uses it" % node.lineno


def check(layout, path=None):
    """`{control id: why}` for every control the code in `path` uses; None when it cannot be read."""
    path = path or layout._file
    if not path or layout._globals is None:
        return None
    try:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), path)
    except (OSError, SyntaxError, ValueError):
        return None
    names = {}
    layout_names = set()
    for key, val in list(layout._globals.items()):
        if val is layout:
            layout_names.add(key)
        for c in layout._controls:
            if val is c:
                names[key] = c.id
    internals = ("_controls", "_ids", "_tabs", "_runtime", "_decorators", "_groups", "_globals", "_open", "_implicit")
    private = set(a for a in internals if hasattr(layout, a))
    control_names = [k for k, v in list(layout._globals.items()) if isinstance(v, Control)]
    walk = _Walk(names, layout_names, private, os.path.dirname(os.path.abspath(path)), control_names)
    walk.visit(tree)
    found = Used(walk.found)
    guess = set()
    if walk.wire is not None:
        for c in layout._controls:
            if c.id not in found:
                found[c.id] = walk.wire
                guess.add(c.id)
    elif layout._decorators or any(c._handlers for c in layout._controls):
        for c in layout._controls:
            if c.id not in found and c.id not in set(names.values()):
                found[c.id] = "it has no name in the file, so a handler might use it"
                guess.add(c.id)
    found.suspected = frozenset(guess)
    return found


def planned(layout, path=None):
    """The one call a build makes: check the code, plan where each control runs, tell the layout.
    Returns the plan, for `layout.to_dict(plan)` and the package."""
    plan = layout.plan(used=check(layout, path))
    layout.apply_plan(plan)
    return plan
