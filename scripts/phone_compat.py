#!/usr/bin/env python3
"""Report what in carterkit the phone engine (MicroPython) cannot run.

One carterkit serves the desktop (CPython) and package scripts on the phone (MicroPython).
This tool reads the package with ``ast`` and lists, per module:

* syntax and library calls MicroPython 1.24 rejects (each rule was proven against a real
  MicroPython binary on 2026-11-27; see ``RULES``),
* standard-library imports, sorted into ``phone`` (built in), ``shim`` (a small pure-Python
  stand-in the runtime can carry) and ``host`` (desktop only),
* which other carterkit modules it pulls in at import time.

From that it answers the question the core/host split needs: which modules could be frozen
into the phone runtime today, and what stops each of the others.

    python carterkit/scripts/phone_compat.py                 # summary table
    python carterkit/scripts/phone_compat.py --module derive # every finding in one module
    python carterkit/scripts/phone_compat.py --json          # machine readable
    python carterkit/scripts/phone_compat.py --strict derive conditions   # exit 1 on findings
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "carterkit"

# Built into the phone engine.
PHONE = {"json", "math", "re", "struct", "time", "random", "hashlib", "binascii", "collections",
         "io", "builtins", "gc", "array", "errno",
         # the engine's own asyncio: sleep, create_task, Event, Lock, gather, wait_for.
         # No Queue, no Future, no run_in_executor.
         "asyncio"}
# Absent from MicroPython, but small enough to carry as pure Python inside the runtime.
SHIM = {"__future__", "typing", "copy", "functools", "dataclasses", "itertools", "enum", "base64",
        "string", "operator", "abc", "collections.abc", "contextlib", "textwrap", "keyword",
        # stand-ins the phone runtime carries (carterkit/_phone/): a subset, or a call to the host
        "urllib.parse", "datetime", "unicodedata", "logging"}
LOOP = set()
# Needs real work: no MicroPython equivalent and too big to stand in for casually.
HARD = {"uuid", "secrets", "hmac"}

RE_FLAGS = {"I", "IGNORECASE", "M", "MULTILINE", "S", "DOTALL", "X", "VERBOSE", "A", "ASCII"}
RE_MISSING_FUNCS = {"fullmatch", "findall", "finditer", "subn", "escape", "split"}
RE_BAD_PATTERN = (("(?P<", "named group"), ("(?i)", "inline flag"), ("(?=", "lookahead"),
                  ("(?!", "lookahead"), ("(?<", "lookbehind"))
STR_MISSING = {"casefold", "title", "zfill", "ljust", "rjust", "isidentifier", "expandtabs",
               "swapcase", "capitalize", "translate", "maketrans", "isalnum", "isdecimal",
               "isnumeric", "removeprefix", "removesuffix"}
MISSING_ATTRS = {("math", "hypot"), ("math", "prod"), ("math", "comb"), ("math", "dist"),
                 ("collections", "defaultdict"), ("collections", "Counter"),
                 ("collections", "ChainMap")}

# rule id -> what to write instead
RULES = {
    "dict-unpack": "{**a, 'k': v} in a dict literal; build with dict(a) then assign, or a helper",
    "star-display": "[*a, x] / (*a, x) / {*a}; use list(a) + [x]",
    "posonly-args": "def f(a, /): positional-only marker",
    "match": "match statement",
    "async-comp": "async comprehension",
    "re-flag": "re flags do not exist; normalise the text or widen the pattern",
    "re-func": "re.fullmatch/findall/finditer/subn/escape are missing",
    "re-pattern": "named groups, inline flags and lookaround are not supported",
    "str-method": "string method missing on MicroPython (verify, some exist in larger builds)",
    "hexdigest": "hash.hexdigest() is missing; use binascii.hexlify(h.digest())",
    "missing-attr": "attribute missing from the MicroPython module",
    "step-slice": "slice with a step fails on str/bytes (fine on lists); check the operand",
}


def _stdlib_name(node: ast.AST) -> list[tuple[str, int]]:
    """Imported module names (absolute only) with their relative level."""
    out = []
    if isinstance(node, ast.Import):
        out += [(a.name, 0) for a in node.names]
    elif isinstance(node, ast.ImportFrom):
        if node.level:
            if node.module:
                out.append((node.module, node.level))
            else:
                out += [(a.name, node.level) for a in node.names]
        else:
            out.append((node.module or "", 0))
            if node.module == "collections":
                out += [("collections." + a.name, -1) for a in node.names
                        if a.name in {"defaultdict", "Counter", "ChainMap"}]
    return out


def classify(mod: str) -> str:
    top = mod.split(".")[0]
    if mod in SHIM or (top in SHIM and top != "urllib"):
        return "shim"
    if top in LOOP:
        return "loop"
    if top in HARD:
        return "hard"
    if top in PHONE:
        return "phone"
    return "host"


class Scan(ast.NodeVisitor):
    def __init__(self, names: set[str]):
        self.names = names          # carterkit module names
        self.findings: list[dict] = []
        self.ext: dict[str, dict] = {}     # stdlib/third-party module -> {"top": bool, "line": int}
        self.internal: dict[str, bool] = {}  # carterkit module -> imported at top level?
        self.depth = 0
        self.type_checking = 0

    def add(self, rule: str, node: ast.AST, detail: str = ""):
        self.findings.append({"rule": rule, "line": getattr(node, "lineno", 0), "detail": detail})

    # -- scope tracking: an import inside a function is lazy and does not block import ------
    def _scoped(self, node):
        self.depth += 1
        self.generic_visit(node)
        self.depth -= 1

    def visit_FunctionDef(self, node):
        if node.args.posonlyargs:
            self.add("posonly-args", node, node.name)
        self._scoped(node)

    def visit_AsyncFunctionDef(self, node):
        if node.args.posonlyargs:
            self.add("posonly-args", node, node.name)
        self._scoped(node)

    def visit_Lambda(self, node):
        self._scoped(node)

    def visit_If(self, node):
        test = ast.unparse(node.test)
        if test in ("TYPE_CHECKING", "typing.TYPE_CHECKING"):
            self.type_checking += 1
            for n in node.body:
                self.visit(n)
            self.type_checking -= 1
            for n in node.orelse:
                self.visit(n)
            return
        self.generic_visit(node)

    def _imp(self, node):
        if self.type_checking:
            return
        top_level = self.depth == 0
        for name, level in _stdlib_name(node):
            if level == -1:
                self.add("missing-attr", node, name)
            elif level or name == "carterkit" or name.startswith("carterkit."):
                short = name.split(".")[-1] if name != "carterkit" else "__init__"
                if short in self.names:
                    self.internal[short] = self.internal.get(short, False) or top_level
                elif level and isinstance(node, ast.ImportFrom) and not node.module:
                    pass
                elif level:
                    self.internal["__init__"] = self.internal.get("__init__", False) or top_level
            else:
                cur = self.ext.setdefault(name, {"top": False, "line": node.lineno})
                cur["top"] = cur["top"] or top_level

    visit_Import = visit_ImportFrom = _imp

    # -- syntax -----------------------------------------------------------------------------
    def visit_Dict(self, node):
        if any(k is None for k in node.keys):
            self.add("dict-unpack", node)
        self.generic_visit(node)

    def _display(self, node):
        if isinstance(node.ctx, ast.Load) and any(isinstance(e, ast.Starred) for e in node.elts):
            self.add("star-display", node)
        self.generic_visit(node)

    visit_List = visit_Tuple = _display

    def visit_Set(self, node):
        if any(isinstance(e, ast.Starred) for e in node.elts):
            self.add("star-display", node)
        self.generic_visit(node)

    def visit_Match(self, node):
        self.add("match", node)
        self.generic_visit(node)

    def _comp(self, node):
        if any(g.is_async for g in node.generators):
            self.add("async-comp", node)
        self.generic_visit(node)

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = _comp

    def visit_Subscript(self, node):
        s = node.slice
        if isinstance(s, ast.Slice) and s.step is not None:
            self.add("step-slice", node, ast.unparse(node)[:60])
        self.generic_visit(node)

    # -- library ----------------------------------------------------------------------------
    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name):
            base, attr = node.value.id, node.attr
            if base == "re" and attr in RE_FLAGS:
                self.add("re-flag", node, "re." + attr)
            elif base == "re" and attr in RE_MISSING_FUNCS:
                self.add("re-func", node, "re." + attr)
            elif (base, attr) in MISSING_ATTRS:
                self.add("missing-attr", node, f"{base}.{attr}")
        self.generic_visit(node)

    def visit_Call(self, node):
        f = node.func
        if isinstance(f, ast.Attribute):
            if f.attr == "hexdigest":
                self.add("hexdigest", node)
            elif f.attr in STR_MISSING:
                self.add("str-method", node, "." + f.attr)
            if isinstance(f.value, ast.Name) and f.value.id == "re" and node.args:
                pat = node.args[0]
                if isinstance(pat, ast.Constant) and isinstance(pat.value, str):
                    for needle, what in RE_BAD_PATTERN:
                        if needle in pat.value:
                            self.add("re-pattern", node, what)
        self.generic_visit(node)


def scan_package(pkg: Path = PKG) -> dict[str, dict]:
    files = sorted(p for p in pkg.glob("*.py"))
    names = {p.stem for p in files}
    out = {}
    for p in files:
        src = p.read_text(encoding="utf-8")
        s = Scan(names)
        s.visit(ast.parse(src))
        ext = {m: dict(v, kind=classify(m)) for m, v in s.ext.items()}
        out[p.stem] = {
            "lines": src.count("\n") + 1,
            "findings": s.findings,
            "imports": ext,
            "internal": s.internal,
        }
    return out


def own_blockers(info: dict) -> dict[str, list[str]]:
    """What in this module alone stops it loading on the phone."""
    top = {m: v for m, v in info["imports"].items() if v["top"]}
    return {
        "host": sorted(m for m, v in top.items() if v["kind"] == "host"),
        "hard": sorted(m for m, v in top.items() if v["kind"] == "hard"),
        "loop": sorted(m for m, v in top.items() if v["kind"] == "loop"),
        "shim": sorted(m for m, v in top.items() if v["kind"] == "shim"),
        "lazy_host": sorted(m for m, v in info["imports"].items()
                            if not v["top"] and v["kind"] in ("host", "loop", "hard")),
    }


def closure(mods: dict[str, dict], name: str) -> set[str]:
    """carterkit modules loaded when ``name`` is imported (top-level imports only)."""
    seen, todo = set(), [name]
    while todo:
        m = todo.pop()
        if m in seen or m not in mods:
            continue
        seen.add(m)
        todo += [d for d, top in mods[m]["internal"].items() if top and d != "__init__"]
    return seen


def verdicts(mods: dict[str, dict]) -> dict[str, dict]:
    res = {}
    for name, info in mods.items():
        b = own_blockers(info)
        hard_findings = [f for f in info["findings"] if f["rule"] != "step-slice"]
        own_clean = not (b["host"] or b["hard"] or b["loop"])
        deps = closure(mods, name) - {name}
        dep_block = sorted(d for d in deps
                           if any(own_blockers(mods[d])[k] for k in ("host", "hard", "loop")))
        if not own_clean:
            state = "host"            # needs the desktop as written
        elif dep_block:
            state = "tied"            # clean itself, imports a module that is not
        elif hard_findings or any(f for d in deps for f in mods[d]["findings"]
                                  if f["rule"] != "step-slice"):
            state = "fix"             # only source forms to rewrite
        else:
            state = "ready"
        res[name] = {"state": state, "blockers": b, "tied_to": dep_block,
                     "fixes": len(hard_findings), "lines": info["lines"]}
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--module", help="print every finding in one module")
    ap.add_argument("--strict", nargs="+", metavar="MODULE",
                    help="exit 1 if any of these modules is not 'ready'")
    args = ap.parse_args(argv)

    mods = scan_package()
    ver = verdicts(mods)

    if args.json:
        print(json.dumps({"modules": mods, "verdicts": ver}, indent=1, sort_keys=True))
        return 0
    if args.module:
        info = mods[args.module]
        print(f"{args.module}: {ver[args.module]['state']}")
        for m, v in sorted(info["imports"].items()):
            print(f"  import {m:<22} {v['kind']:<6} {'top' if v['top'] else 'lazy'}  line {v['line']}")
        for d, top in sorted(info["internal"].items()):
            print(f"  uses   .{d:<21} {'top' if top else 'lazy'}")
        for f in sorted(info["findings"], key=lambda f: f["line"]):
            print(f"  line {f['line']:<5} {f['rule']:<13} {f['detail']}")
        return 0
    if args.strict:
        bad = [m for m in args.strict if ver[m]["state"] != "ready"]
        for m in bad:
            v = ver[m]
            print(f"{m}: {v['state']} fixes={v['fixes']} host={v['blockers']['host']} "
                  f"hard={v['blockers']['hard']} tied_to={v['tied_to']}")
        return 1 if bad else 0

    order = {"ready": 0, "fix": 1, "tied": 2, "host": 3}
    counts, lines = {}, {}
    print(f"{'module':<19}{'lines':>6}  {'state':<6}{'fixes':>5}  why")
    for name, v in sorted(ver.items(), key=lambda kv: (order[kv[1]["state"]], kv[0])):
        b = v["blockers"]
        why = []
        if b["host"]:
            why.append("host: " + ",".join(b["host"]))
        if b["hard"]:
            why.append("hard: " + ",".join(b["hard"]))
        if b["loop"]:
            why.append("asyncio")
        if v["tied_to"]:
            why.append("imports: " + ",".join(v["tied_to"]))
        if b["lazy_host"]:
            why.append("lazy: " + ",".join(b["lazy_host"]))
        print(f"{name:<19}{v['lines']:>6}  {v['state']:<6}{v['fixes']:>5}  {'; '.join(why)[:110]}")
        counts[v["state"]] = counts.get(v["state"], 0) + 1
        lines[v["state"]] = lines.get(v["state"], 0) + v["lines"]
    print()
    for s in order:
        print(f"{s:<6} {counts.get(s, 0):>3} modules {lines.get(s, 0):>6} lines")
    rules = {}
    for info in mods.values():
        for f in info["findings"]:
            rules[f["rule"]] = rules.get(f["rule"], 0) + 1
    print()
    for r, n in sorted(rules.items(), key=lambda kv: -kv[1]):
        print(f"{n:>5}  {r:<13} {RULES[r]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
