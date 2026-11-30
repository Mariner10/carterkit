"""The static check behind `Layout.plan()`: which controls does the layout's own code read or write?

Computer only (it needs `ast`, which the phone engine does not have). Importing this module
installs the check into `smart_does.CHECK`; `carterkit.project` imports it.

A control the code never names, apart from its own declaration and the `does=` / `source=` of
other controls, can be run by the app alone. A control with no module-level name cannot be
traced, so when any handler exists it counts as used.
"""
import ast

from . import smart_does


class _Walk(ast.NodeVisitor):
    def __init__(self, names):
        self.names = names          # name -> control id
        self.found = {}             # control id -> text
        self.stack = []             # enclosing function names

    def visit_Call(self, node):
        self.visit(node.func)
        for a in node.args:
            self.visit(a)
        for kw in node.keywords:
            if kw.arg in ("does", "source"):
                continue            # the closed form: not code
            self.visit(kw.value)

    def visit_Assign(self, node):
        own = (isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute)
               and isinstance(node.value.func.value, ast.Attribute) and node.value.func.value.attr == "ui")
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

    def visit_Name(self, node):
        cid = self.names.get(node.id)
        if cid is not None and cid not in self.found:
            if self.stack:
                self.found[cid] = "handler %s uses it (line %d)" % (self.stack[-1], node.lineno)
            else:
                self.found[cid] = "code at line %d uses it" % node.lineno


def check(layout, path):
    """`{control id: why}` for every control the code in `path` uses; None when it cannot be read."""
    if not path or layout._globals is None:
        return None
    try:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), path)
    except (OSError, SyntaxError, ValueError):
        return None
    names = {}
    for key, val in list(layout._globals.items()):
        for c in layout._controls:
            if val is c:
                names[key] = c.id
    walk = _Walk(names)
    walk.visit(tree)
    found = walk.found
    if layout._decorators or any(c._handlers for c in layout._controls):
        for c in layout._controls:
            if c.id not in set(names.values()) and c.id not in found:
                found[c.id] = "it has no name in the file, so a handler might use it"
    return found


smart_does.CHECK = check
