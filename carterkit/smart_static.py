"""The static check behind `Layout.plan(used=...)`: which controls does the layout's own code reach?

Computer only (it needs `ast`, which the phone engine does not have). `project` and `check` call
`check(layout)` and pass the result to `Layout.plan(used=...)`.

A control the code never names, apart from its own declaration and the `does=` / `source=` of
other controls, can be run by the app alone. A control with no module-level name cannot be
traced, so when any handler exists it counts as used.

Code that can reach a control without naming it defeats a name search, so it trips a wire and
every control then counts as used: `globals`, `vars`, `locals`, `getattr`, `setattr`, `delattr`,
`eval`, `exec`, `__import__`, `sys.modules`, `import __main__`, a `_`-attribute of the layout
(`layout._controls`), the layout handed to a function from another module, or an alias of the layout.
"""
import ast

_WIRE_NAMES = ("globals", "vars", "locals", "getattr", "setattr", "delattr", "eval", "exec", "__import__")


def _is_ui_call(node):
    """`<x>.ui.<method>(...)`: a control declaration, the only place does= / source= are not code."""
    f = node.func
    return isinstance(f, ast.Attribute) and isinstance(f.value, ast.Attribute) and f.value.attr == "ui"


class _Walk(ast.NodeVisitor):
    def __init__(self, names, layout_names):
        self.names = names              # name -> control id
        self.layout_names = layout_names
        self.found = {}                 # control id -> text
        self.stack = []                 # enclosing function names
        self.wire = None                # first trip-wire: text
        self.imported = set()           # names bound by import

    def trip(self, node, what):
        if self.wire is None:
            self.wire = "line %d: %s could reach any control" % (node.lineno, what)

    def visit_Import(self, node):
        for a in node.names:
            if a.name.split(".")[0] == "__main__":
                self.trip(node, "import __main__")
            self.imported.add((a.asname or a.name).split(".")[0])

    def visit_ImportFrom(self, node):
        if (node.module or "").split(".")[0] == "__main__":
            self.trip(node, "import from __main__")
        for a in node.names:
            self.imported.add(a.asname or a.name)

    def visit_Call(self, node):
        ui = _is_ui_call(node)
        self.visit(node.func)
        for a in node.args:
            self.visit(a)
        for kw in node.keywords:
            if ui and kw.arg in ("does", "source"):
                continue                # the closed form, in a declaration: not code
            self.visit(kw.value)
        f = node.func
        root = f
        while isinstance(root, ast.Attribute):
            root = root.value
        if isinstance(root, ast.Name) and root.id in self.imported and not ui:
            for a in list(node.args) + [k.value for k in node.keywords]:
                base = a.value if isinstance(a, ast.Attribute) and a.attr == "ui" else a
                if isinstance(base, ast.Name) and base.id in self.layout_names:
                    self.trip(node, "the layout handed to %s from another module" % root.id)

    def visit_Assign(self, node):
        if isinstance(node.value, ast.Name) and node.value.id in self.layout_names:
            self.trip(node, "an alias of the layout")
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
        if node.attr == "modules" and isinstance(node.value, ast.Name) and node.value.id == "sys":
            self.trip(node, "sys.modules")
        if (node.attr.startswith("_") and isinstance(node.value, ast.Name)
                and node.value.id in self.layout_names):
            self.trip(node, "%s.%s" % (node.value.id, node.attr))
        self.generic_visit(node)

    def visit_Name(self, node):
        if node.id in _WIRE_NAMES:
            self.trip(node, node.id)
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
    walk = _Walk(names, layout_names)
    walk.visit(tree)
    if walk.wire is not None:
        return dict((c.id, walk.wire) for c in layout._controls)
    found = walk.found
    if layout._decorators or any(c._handlers for c in layout._controls):
        for c in layout._controls:
            if c.id not in found and c.id not in set(names.values()):
                found[c.id] = "it has no name in the file, so a handler might use it"
    return found
