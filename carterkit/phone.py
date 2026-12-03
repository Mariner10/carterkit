"""Run a script on a computer inside the same engine the CAR-TER app uses.

``carterkit run --phone main.py`` (or a project folder) starts the MicroPython engine with
carterkit's core, runs the script against its layout, and plays the outside: it prints
every frame the script sends, answers ``hub.fetch`` and ``hub.store`` under a package's
rules, accepts what the script routes to the app (``hub.confirm``, ``hub.toast``,
``hub.progress``...), and can send the script what a control would send. A script that runs here runs in
the app; one that needs a module the engine lacks fails here first.

The engine is the ``carter-engine`` binary: ``CARTERKIT_MICROPYTHON=<path>``, or
``carter-engine`` on PATH. ``scripts/phone_engine/build-engine.sh`` in the carterkit
repository builds it, from the same sources the app compiles.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import tempfile

from . import outside
from .hubcore import HubCore, HubError
from .script import prompt_answer

PKG = os.path.dirname(os.path.abspath(__file__))


class PhoneError(Exception):
    """The engine is missing, or the script could not be started in it."""


def find_engine() -> str | None:
    """The MicroPython binary to use, or None."""
    return os.environ.get("CARTERKIT_MICROPYTHON") or shutil.which("carter-engine")


def vocabulary_file() -> str:
    """The compiled control vocabulary as a file the engine reads (built once per version)."""
    from . import _resources, _version, controldocs_dir
    # a folder of our own (not one another user of this computer could have filled)
    folder = os.path.join(tempfile.gettempdir(), f"carterkit-phone-{os.getuid() if hasattr(os, 'getuid') else 0}")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    if hasattr(os, "getuid") and os.stat(folder).st_uid != os.getuid():
        raise PhoneError(f"{folder} belongs to someone else")
    docs = str(controldocs_dir())
    sources = [os.path.join(docs, n) for n in os.listdir(docs)] + [
        os.path.join(PKG, n) for n in ("catalog.py", "_resources.py")]
    stamp = max(int(os.path.getmtime(p) * 1000) for p in sources)      # any edit rebuilds it
    path = os.path.join(folder, f"vocabulary-{_version()}-{stamp}.pack")
    if not os.path.isfile(path):
        fd, tmp = tempfile.mkstemp(dir=folder)
        with os.fdopen(fd, "wb") as f:
            f.write(_resources.compile_vocabulary())
        os.replace(tmp, path)
    return path


def target(path: str) -> dict:
    """What to run for ``path``: a script file, or a project folder with ``carter.toml``.
    Returns ``{script, layout, fetch_hosts, store_kb, root}``."""
    if os.path.isdir(path):
        from . import project
        proj = project.load(path)
        sc = proj.toml.get("script") or {}
        entry = sc.get("entry") or "main.py"
        script = os.path.join(proj.root, entry)
        if not os.path.isfile(script):
            raise PhoneError(f"{path}: no script ({entry})")
        layout, _ = project._resolve_layout(proj.root, proj.toml)
        # a key goes only to the host of the connection it belongs to
        conns = proj.toml.get("connections") or {}
        key_hosts = {}
        for name, key in (proj.toml.get("keys") or {}).items():
            address = (conns.get((key or {}).get("connection") or "") or {}).get("address")
            if address:
                from urllib.parse import urlsplit
                key_hosts[name] = urlsplit(address).hostname
        return {"script": script, "layout": layout, "fetch_hosts": list(sc.get("fetch_hosts") or []),
                "store_kb": int(sc.get("store_kb") or outside.DEFAULT_STORE_KB), "root": proj.root,
                "key_hosts": key_hosts, "keys": sorted(proj.toml.get("keys") or {}),
                "files": project.script_data(proj)}
    if not os.path.isfile(path):
        raise PhoneError(f"{path}: no such file")
    # A bare script has declared no hosts, so, as in the app, it can fetch from none
    # (pass fetch_hosts= or --fetch-host to try one).
    hosts: list = []
    built = None
    if path.endswith(".py"):
        # a file that builds a Layout names its own hosts, as `build` reads them; any other
        # script is not run here. A problem in a smart file is the build's, so it shows now.
        from . import project
        with open(path, encoding="utf-8", errors="replace") as f:
            smart = project.builds_layout(f.read())
        if smart:
            try:
                proj = project.load(path)
            except project.ProjectError as e:
                raise PhoneError(f"{path}: {e}")
            bad = [f"{n['where']}: {n['detail']}" for n in proj.notes if n["severity"] == "error"]
            if bad:
                raise PhoneError(f"{path}: " + "; ".join(bad))
            hosts = list(proj.toml.get("script", {}).get("fetch_hosts") or [])
            built = proj.layout                            # what the build decided: the phone runs exactly this
    return {"script": os.path.abspath(path), "layout": built, "fetch_hosts": hosts,
            "store_kb": outside.DEFAULT_STORE_KB, "root": os.path.dirname(os.path.abspath(path)),
            "key_hosts": {}}


#: Built-ins a package script may not use: each can load code the checks never saw.
_NOT_FOR_SCRIPTS = ("__import__", "exec", "eval", "compile")


#: What ``import_problems`` reports for a decorator the phone's Python cannot parse.
DECORATOR = "@decorator"
DECORATOR_TEXT = ("the phone's Python can't use this decorator; name the control first: "
                  "plus = layout.ui.button(\"+1\") then @plus.on")


def import_problems(source: str, name: str, own=()) -> list:
    """Imports in a script that the app's engine cannot satisfy: ``[(line, module)]``.
    That is a module the engine lacks (``socket``) or a part of carterkit that only runs
    on a computer (``carterkit.relay``, ``carterkit.Hub``). ``own`` names the script's own
    modules. A file that does not parse gives ``[(line, None)]``."""
    import ast
    import carterkit
    from ._core import CORE, ENGINE_MODULES
    try:
        tree = ast.parse(source, name)
    except SyntaxError as e:
        return [(e.lineno or 0, None)]

    def kit_part(part: str) -> bool:
        """Is ``carterkit.<part>`` (a submodule or a public name) available in the app?"""
        if part in CORE:
            return True
        if part in carterkit._LAZY:
            return carterkit._LAZY[part][0] in CORE
        return part not in carterkit._SUBMODULES and hasattr(carterkit, part) and not _is_module(part)

    def _is_module(part: str) -> bool:
        return os.path.isfile(os.path.join(PKG, part + ".py"))

    def is_main_guard(test) -> bool:
        """Exactly `__name__ == "__main__"`: nothing cleverer is trusted."""
        return (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id == "__name__"
                and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)
                and isinstance(test.comparators[0], ast.Constant) and test.comparators[0].value == "__main__")

    def nodes(node):
        """Every node, except what sits under `if __name__ == "__main__":` (the app never
        runs that block; it is where a script starts itself on a computer)."""
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.If) and is_main_guard(child.test):
                for other in child.orelse:
                    yield other
                    yield from nodes(other)
                continue
            yield child
            yield from nodes(child)

    def plain_decorator(d) -> bool:
        """A name, a dotted name, or a call of one: all the phone's Python takes (no PEP 614)."""
        if isinstance(d, ast.Call):
            d = d.func
        while isinstance(d, ast.Attribute):
            d = d.value
        return isinstance(d, ast.Name)

    out = []
    for node in nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for d in node.decorator_list:
                if not plain_decorator(d):
                    out.append((d.lineno, DECORATOR))
            continue
        if isinstance(node, ast.Import):
            names = [(a.name, None) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [(node.module, a.name) for a in node.names]
        elif isinstance(node, ast.Name) and node.id in ("__import__", "exec", "eval", "compile"):
            out.append((node.lineno, node.id))
            continue
        elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "carterkit"
              and not kit_part(node.attr)):
            out.append((node.lineno, "carterkit." + node.attr))           # import carterkit; carterkit.Hub
            continue
        else:
            continue
        for mod, attr in names:
            parts = mod.split(".")
            if parts[0] == "carterkit":
                part = parts[1] if len(parts) > 1 else attr
                if part and part != "*" and not kit_part(part):
                    out.append((node.lineno, "carterkit." + part))
            elif parts[0] not in ENGINE_MODULES and parts[0] not in own:
                out.append((node.lineno, parts[0]))
    return sorted(set(out))


#: Hub calls that only do something when awaited.
_AWAITED = ("push", "fill", "push_tab", "toast", "notify", "haptic", "confirm", "fetch", "open_sheet", "close_sheet",
            "broadcast")
#: How to do without what the engine lacks.
_WAYS = {"time": "use `await hub.now()` (the phone's local date, time and UTC offset) with hub.day_number and "
                 "hub.date_of; time.ticks_ms() and time.ticks_diff() measure a span",
         "random": "swap items with random.randrange (Fisher-Yates), or pick with random.choice",
         "math": "write it out; it is a few lines",
         "str": "for a capital first letter: s[:1].upper() + s[1:]; for padding: '%05d' % n or '{:>8}'.format(s); "
                "for digits: s.isdigit()"}
_ZERO_ARG_TEXT = frozenset(("capitalize", "title", "swapcase", "casefold", "expandtabs", "isalnum", "istitle",
                            "isdecimal", "isnumeric", "isidentifier", "isprintable", "isascii"))
_NOT_TEXT = frozenset(("hub", "layout", "ui", "self"))


def _thousands_problem(spec: str) -> bool:
    """A format spec with ',' and a decimal type: the engine ignores the ',' (54853.08, not 54,853.08)."""
    import re
    return bool(re.search(r",[^{}]*[fFeEgG%]$", spec))


#: Events the app sends a script on its own (no control sends them): ``@hub.on`` takes them by name.
APP_EVENTS = frozenset(("sheet_closed", "toast_reply", "progress_reply", "prompt_reply"))
#: A line the check is wrong about says so: ``s.title()  # carterkit: ok``.
_OK_MARK = "# carterkit: ok"


def _own_nodes(scope):
    """The nodes of one function (or the module) itself, not of the functions and classes inside it."""
    import ast
    todo = list(ast.iter_child_nodes(scope))
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            todo.extend(ast.iter_child_nodes(n))


def logic_problems(source: str, name: str, layout: dict, others: str = "") -> list:
    """What a package script does that the phone runs differently from a computer, or never runs:
    ``[(line, text)]``. Only what is written out is judged (a literal id, a literal name) and only on the hub
    (``hub``, ``run(h)``'s own name for it, ``self.hub``); an id built in a variable is not guessed. ``layout``
    is the (wired) layout the script drives; ``others`` is the text of the package's other script files. A
    line ending in ``# carterkit: ok`` is not judged."""
    import ast
    import json as _json
    from ._core import ENGINE_LACKS
    from .bind import controls_of
    from .hubcore import HAPTICS, UNITS
    try:
        tree = ast.parse(source, name)
    except SyntaxError:
        return []
    ids = {c["id"] for c in controls_of(layout)}
    said = _json.dumps(layout)
    marked = {i + 1 for i, text in enumerate(source.split("\n")) if text.rstrip().endswith(_OK_MARK)}
    found = set()

    def add(line, text):
        if line not in marked:
            found.add((line, text))

    hubs = {"hub"} | {n.args.args[0].arg for n in ast.walk(tree)          # run(hub)'s own name for it
                      if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "run" and n.args.args}
    handles = set()                # names bound to a control of the Python form: x = ui.label(...)
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute):
            r = n.value.func.value
            if (isinstance(r, ast.Name) and r.id == "ui") or (isinstance(r, ast.Attribute) and r.attr == "ui"):
                handles |= {t.id for t in n.targets if isinstance(t, ast.Name)}

    def is_hub(r):
        return (isinstance(r, ast.Name) and r.id in hubs) or (isinstance(r, ast.Attribute) and r.attr in hubs)

    probed = {n.args[0].id for n in ast.walk(tree)       # hasattr(time, ...): the script checks first
              if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("hasattr", "getattr")
              and n.args and isinstance(n.args[0], ast.Name)}
    guarded = set()                                       # lines inside a try that catches AttributeError
    for n in ast.walk(tree):
        if isinstance(n, ast.Try) and any(h.type is None or any(
                isinstance(t, ast.Name) and t.id in ("AttributeError", "Exception", "ImportError")
                for t in (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type])) for h in n.handlers):
            for b in n.body:
                guarded |= set(range(b.lineno, (getattr(b, "end_lineno", None) or b.lineno) + 1))
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    try:
        strings += [n.value for n in ast.walk(ast.parse(others)) if isinstance(n, ast.Constant)
                    and isinstance(n.value, str)]
    except SyntaxError:
        pass

    def lack(line, mod, attr, shown=None):
        if line not in guarded:
            add(line, f"{shown or mod + '.' + attr} is not in the phone's engine (it runs on a computer and "
                      f"fails on the phone): {_WAYS[mod]}")

    mods = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name in ENGINE_LACKS:
                    mods[a.asname or a.name] = a.name
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module in ENGINE_LACKS:
            for a in node.names:
                if a.name in ENGINE_LACKS[node.module]:
                    lack(node.lineno, node.module, a.name)

    def is_confirm(n):
        return isinstance(n, ast.Await) and isinstance(n.value, ast.Call) and \
            isinstance(n.value.func, ast.Attribute) and n.value.func.attr == "confirm" and is_hub(n.value.func.value)

    def truths(nodes):
        for node in nodes:
            if isinstance(node, (ast.If, ast.While, ast.IfExp, ast.Assert)):
                yield node.test
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                yield node.operand
            elif isinstance(node, ast.BoolOp):
                yield from node.values
            elif isinstance(node, ast.comprehension):
                yield from node.ifs
    CONFIRM = ("hub.confirm returns 'confirm', 'cancel', 'timeout' or 'busy', and every one is true, so this "
               "goes ahead on Cancel: compare it, `if await hub.confirm(...) != \"confirm\": return`")
    for t in truths(ast.walk(tree)):
        if is_confirm(t):
            add(t.lineno, CONFIRM)
    # A name tested as true: only where every assignment to it in that function is what hub.confirm returned.
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        own = list(_own_nodes(scope))
        given = {}
        for a in getattr(getattr(scope, "args", None), "args", []):
            given.setdefault(a.arg, []).append(None)
        for n in own:
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    for x in ast.walk(t):
                        if isinstance(x, ast.Name):
                            given.setdefault(x.id, []).append(n.value if t is x else None)
            elif isinstance(n, (ast.AugAssign, ast.AnnAssign, ast.For, ast.AsyncFor, ast.NamedExpr)):
                for x in ast.walk(n.target):
                    if isinstance(x, ast.Name):
                        given.setdefault(x.id, []).append(None)
            elif isinstance(n, (ast.With, ast.AsyncWith)):
                for item in n.items:
                    if item.optional_vars is not None:
                        for x in ast.walk(item.optional_vars):
                            if isinstance(x, ast.Name):
                                given.setdefault(x.id, []).append(None)
        confirmed = {k for k, v in given.items() if v and all(x is not None and is_confirm(x) for x in v)}
        for t in truths(own):
            if isinstance(t, ast.Name) and t.id in confirmed:
                add(t.lineno, CONFIRM)

    def text(n):
        return n.value if isinstance(n, ast.Constant) and isinstance(n.value, str) else None
    import re
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in mods \
                and node.value.id not in probed and node.attr in ENGINE_LACKS[mods[node.value.id]]:
            lack(node.lineno, mods[node.value.id], node.attr)
        specs = []
        if isinstance(node, ast.FormattedValue) and isinstance(node.format_spec, ast.JoinedStr):
            specs = ["".join(text(v) or "" for v in node.format_spec.values)]
        elif text(node) is not None and "{" in node.value:
            specs = re.findall(r"\{[^{}]*:([^{}]*)\}", node.value)
        for spec in specs:
            if _thousands_problem(spec):
                add(node.lineno, f"':{spec}': the phone's engine ignores ',' in a decimal format, so the "
                                 "thousands are not grouped; group them yourself")
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and \
                isinstance(node.value.func, ast.Attribute):
            f = node.value.func
            store = f.attr in ("get", "set", "delete", "keys") and isinstance(f.value, ast.Attribute) and \
                f.value.attr == "store" and is_hub(f.value.value)
            control = f.attr == "push" and isinstance(f.value, ast.Name) and f.value.id in handles
            if store or control or (f.attr in _AWAITED and is_hub(f.value)):
                shown = ("hub.store." if store else "") + f.attr
                add(node.lineno, f"{shown}(...) does nothing without await: write `await ...{shown}(...)`")
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        attr, args, recv = node.func.attr, node.args, node.func.value
        if attr in ENGINE_LACKS["str"] and not (isinstance(recv, ast.Name) and
                                                (recv.id in _NOT_TEXT or recv.id in mods or recv.id in hubs)):
            if not (args or node.keywords) or attr not in _ZERO_ARG_TEXT:
                lack(node.lineno, "str", attr, f".{attr}()")
        if not is_hub(recv):
            continue
        if attr == "on" and len(args) == 1 and text(args[0]) is not None:
            cid = args[0].value
            if cid not in ids and cid not in APP_EVENTS and _json.dumps(cid) not in said and strings.count(cid) < 2:
                add(node.lineno, f"no control or command '{cid}' in the layout, so this handler never runs")
        elif attr == "push" and len(args) >= 2 and text(args[0]) is not None and args[0].value not in ids:
            add(node.lineno, f"no control with id '{args[0].value}' in the layout")
        elif attr == "haptic" and len(args) == 1 and text(args[0]) is not None and args[0].value not in HAPTICS:
            add(node.lineno, f"haptic '{args[0].value}' is not one of {', '.join(HAPTICS)}")
        elif attr == "progress":
            for k in node.keywords:
                if k.arg == "unit" and text(k.value) is not None and k.value.value not in UNITS:
                    add(node.lineno, f"progress unit '{k.value.value}' is not one of {', '.join(UNITS)} "
                                     "(seconds: 'none')")
    return sorted(found)


def _folder_modules(root: str) -> list:
    """``(module name, file name)`` of every module in a folder: ``util.py``, a package ``parts/``."""
    out = []
    for name in sorted(os.listdir(root)):
        full = os.path.join(root, name)
        if name.endswith(".py") and os.path.isfile(full):
            out.append((name[:-3], name))
        elif (os.path.isdir(full) and name.isidentifier()
              and any(n.endswith(".py") for n in os.listdir(full))):
            out.append((name, name + "/"))
    return out


def is_standard(module: str) -> bool:
    """A module of Python's standard library or of the app's engine (carterkit included)."""
    from ._core import ENGINE_MODULES
    return module in sys.stdlib_module_names or module in ENGINE_MODULES


def own_modules(root: str) -> list:
    """The modules a script can import from its own folder (``util.py``, ``parts/``). Never one named like a
    standard or engine module (``json.py``, ``carterkit/``): the real one is always the one imported."""
    return [m for m, _ in _folder_modules(root) if not is_standard(m)]


def standard_names(root: str) -> list:
    """The folder's files named like a standard or engine module (``os.py``, ``json/``): a project may not
    have one, because the script would import the real module, not the file."""
    return [f for m, f in _folder_modules(root) if is_standard(m)]


class _Index(HubCore):
    """Just enough hub to work out what a control sends (``sent_by``)."""

    def __init__(self, layout):
        self._init_core(layout)


class PhoneRun:
    """One script running in the engine. Use as ``async with PhoneRun(path) as run:``.

    ``run.layout`` is the layout it announced; ``run.messages`` everything it posted;
    ``run.frames()`` the frames it sent to the layout; ``run.routed(type)`` the payloads
    it routed to the app; ``run.errors`` what went wrong.

    There is no app here, so routed messages (``hub.confirm``, ``hub.toast``,
    ``hub.progress``, sheets...) are answered by this class. By default every one is
    accepted with ``{"ok": True}``. ``route`` changes the reply: a dict ``{type: reply}``,
    or a function ``(type, payload) -> reply`` (None: the default). ``answer`` is what the
    person chooses on a ``hub.confirm`` prompt (``"confirm"``, ``"cancel"``; None: nobody
    answers and the script's confirm times out)."""

    def __init__(self, path: str, *, engine: str | None = None, heap: str = "16M",
                 store_path: str | None = None, fetch_hosts=None, allow_private: bool = False,
                 on_message=None, secrets: dict | None = None, route=None, answer="confirm",
                 peers: dict | None = None, on_peer=None):
        self.engine = engine or find_engine()
        if not self.engine:
            raise PhoneError("no MicroPython engine: set CARTERKIT_MICROPYTHON to the binary "
                             "(scripts/phone_engine/build-engine.sh builds it)")
        self.target = target(path)
        if fetch_hosts is not None:
            self.target["fetch_hosts"] = list(fetch_hosts)
        self.heap = heap
        self.allow_private = allow_private
        self.on_message = on_message
        self.route = route
        self.answer = answer
        #: This copy's identity among the copies of the package (carterkit.peers), and where what it
        #: says to them goes: ``on_peer(to, data)``. ``testing.PeerRoom.phone`` sets both.
        self.peers = peers
        self.on_peer = on_peer
        self.store = outside.FileStore(
            store_path or os.path.join(self.target["root"], ".carterkit", "store", "phone.json"),
            self.target["store_kb"])
        self.secrets = outside.Secrets(self.target["root"], self.target["key_hosts"], secrets,
                                       declared=self.target.get("keys"))
        self.files = outside.PackageFiles(self.target.get("files"))
        self._tasks: set = set()
        self.messages: list[dict] = []
        self.layout: dict | None = None
        self.stderr = ""
        self.returncode: int | None = None
        self._proc = None
        self._reader = None
        self._ready = asyncio.Event()
        self._results: dict = {}
        self._next = 0
        self._tmp = None

    # ─── lifecycle ───────────────────────────────────────────────────────────
    async def start(self, timeout: float = 30.0) -> "PhoneRun":
        script = self.target["script"]
        with open(script, encoding="utf-8") as f:
            missing = [(line, mod) for line, mod in
                       import_problems(f.read(), script, own_modules(self.target["root"])) if mod]
        if missing and missing[0][1] == DECORATOR:
            raise PhoneError(f"{script}: line {missing[0][0]}: {DECORATOR_TEXT}")
        if missing:
            line, mod = missing[0]
            if not mod.startswith("carterkit."):
                from . import project
                if project.builds_layout(open(script, encoding="utf-8").read()):
                    raise PhoneError(project.hub_only_text(os.path.basename(script), mod))
            what = (f"{mod} runs on a computer only" if mod.startswith("carterkit.")
                    else f"{mod} is not available to a package script" if mod in _NOT_FOR_SCRIPTS
                    else f"no module named '{mod}' in the CAR-TER app's engine")
            raise PhoneError(f"{os.path.basename(script)} line {line}: {what}")
        try:
            return await self._start(timeout)
        except BaseException:
            await self.stop()                    # no engine or temp folder left behind
            raise

    async def _start(self, timeout: float) -> "PhoneRun":
        script = self.target["script"]
        self._tmp = tempfile.mkdtemp(prefix="carterkit-run-")
        options = os.path.join(self._tmp, "options.json")
        with open(options, "w", encoding="utf-8") as f:
            json.dump({"layout": self.target["layout"], "fetch_hosts": self.target["fetch_hosts"],
                       "name": os.path.basename(self.target["script"]), "peers": self.peers}, f)
        # The engine has no files of its own. It is handed carterkit (this copy, so the
        # engine and the package cannot disagree), the stand-ins, and the script's own
        # modules: nothing else that happens to be installed on this computer.
        root = self.target["root"]
        handed = ["--dev", "--files", os.path.join(PKG, "_phone"), "--files", PKG + "=carterkit"]
        for name in own_modules(root):
            full = os.path.join(root, name)
            handed += ["--files", full + "=" + name] if os.path.isdir(full) else ["--files", full + ".py"]
        # The engine gets no environment of ours: secrets live there (CARTER_SECRET_*).
        self._proc = await asyncio.create_subprocess_exec(
            self.engine, "--heap", self.heap, *handed,
            vocabulary_file(), self.target["script"], options,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env={}, limit=8 * 1024 * 1024)
        self._reader = asyncio.create_task(self._read())
        self._errs = asyncio.create_task(self._read_stderr())
        try:
            await asyncio.wait_for(self._ready.wait(), timeout)
        except asyncio.TimeoutError:
            raise PhoneError("the engine did not start the script in time\n" + self.stderr[-2000:]) from None
        if self.layout is None:
            await self.stop()
            raise PhoneError(self.errors[-1]["text"] + "\n" + (self.errors[-1].get("trace") or "")
                             if self.errors else "the engine stopped before the script started\n"
                             + self.stderr[-2000:])
        return self

    async def _read_stderr(self) -> None:
        """Keep stderr drained while the script runs, so a noisy script cannot block."""
        while True:
            chunk = await self._proc.stderr.read(65536)
            if not chunk:
                break
            if len(self.stderr) < 1024 * 1024:
                self.stderr += chunk.decode("utf-8", "replace")

    async def _read(self) -> None:
        try:
            await self._read_messages()
        except Exception as e:                   # e.g. one line longer than the pipe limit
            self.messages.append({"t": "error", "where": "engine", "text": f"{type(e).__name__}: {e}"})
            if self._proc.returncode is None:
                self._proc.kill()
            self.returncode = await self._proc.wait()
        finally:
            self._ready.set()

    async def _read_messages(self) -> None:
        proc = self._proc
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            try:
                message = json.loads(line)
            except ValueError:
                message = {"t": "print", "text": line.decode("utf-8", "replace").rstrip("\n")}
            if not isinstance(message, dict) or "t" not in message:
                message = {"t": "print", "text": line.decode("utf-8", "replace").rstrip("\n")}
            await self._take(message)
        if getattr(self, "_errs", None) is not None:
            await self._errs
        self.returncode = await proc.wait()
        if self.returncode not in (0, None) and self.stderr.strip() and not self.errors:
            await self._take({"t": "error", "where": "engine", "text": self.stderr.strip().splitlines()[-1],
                              "trace": self.stderr})
        self._ready.set()

    async def _take(self, message: dict) -> None:
        self.messages.append(message)
        t = message["t"]
        if t == "layout":
            self.layout = message.get("layout")
            self._ready.set()
        elif t == "error" and self.layout is None:
            self._ready.set()
        elif t == "call":
            task = asyncio.create_task(self._answer(message))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        elif t == "peer" and self.on_peer is not None:
            self.on_peer(message.get("to"), message.get("data"))
        elif t == "result":
            slot = self._results.get(message.get("id"))
            if slot is not None:
                slot[1] = message.get("value")
                slot[0].set()
        if self.on_message is not None:
            try:
                self.on_message(message)
            except Exception:                    # a watcher's bug must not stop the run
                pass

    def _route_reply(self, kind, payload) -> dict:
        reply = None
        if callable(self.route):
            reply = self.route(kind, payload)
        elif self.route:
            reply = self.route.get(kind)
        return {"ok": True} if reply is None else reply

    async def _answer(self, call: dict) -> None:
        if call.get("op") == "route":
            args = call.get("args") or {}
            reply = self._route_reply(args.get("type"), args.get("payload"))
            await self._send({"t": "reply", "id": call.get("id"), "result": reply})
            frame = prompt_answer(args, reply, self.answer)
            if frame is not None:
                await self._send({"t": "event", "frame": frame})
            return
        try:
            result = await outside.call(call.get("op") or "", call.get("args") or {}, store=self.store,
                                        fetch_hosts=self.target["fetch_hosts"],
                                        allow_private=self.allow_private, secrets=self.secrets, files=self.files)
            reply = {"t": "reply", "id": call.get("id"), "result": result}
        except outside.OutsideError as e:
            reply = {"t": "reply", "id": call.get("id"), "error": str(e)}
        except Exception as e:                   # the script must always get an answer
            reply = {"t": "reply", "id": call.get("id"), "error": f"{type(e).__name__}: {e}"}
        await self._send(reply)

    async def _send(self, message: dict) -> None:
        proc = self._proc
        if proc is None or proc.returncode is not None:
            return
        try:
            proc.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
            await proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            pass

    async def wake(self, reason: str = "refresh", timeout: float = 10.0):
        """Run the script's ``on_wake`` handlers as the app does in the background. Returns
        ``{"handlers": n}`` once they finished (None if they did not in ``timeout``)."""
        self._next += 1
        slot = [asyncio.Event(), None]
        self._results[self._next] = slot
        await self._send({"t": "wake", "reason": reason, "id": self._next})
        try:
            await asyncio.wait_for(slot[0].wait(), timeout)
        except asyncio.TimeoutError:
            return None
        finally:
            self._results.pop(self._next, None)
        return slot[1]

    async def peer(self, sender: str, data: dict) -> None:
        """One message from another copy of the package."""
        await self._send({"t": "peer", "from": sender, "data": data})

    async def stop(self) -> None:
        proc = self._proc
        if proc is not None and proc.returncode is None:
            await self._send({"t": "stop"})
            try:
                proc.stdin.close()
            except Exception:
                pass
            try:
                await asyncio.wait_for(proc.wait(), 5.0)
            except asyncio.TimeoutError:
                proc.kill()
        if self._reader is not None:
            try:
                await asyncio.wait_for(self._reader, 5.0)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                pass
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = None

    async def __aenter__(self) -> "PhoneRun":
        return await self.start()

    async def __aexit__(self, *exc) -> bool:
        await self.stop()
        return False

    # ─── what it said ────────────────────────────────────────────────────────
    def of(self, t: str) -> list:
        return [m for m in self.messages if m.get("t") == t]

    def frames(self, msg_type: str | None = None) -> list:
        out = [m["frame"] for m in self.of("frame")]
        return [f for f in out if msg_type is None or f.get("msg_type") == msg_type]

    def routed(self, kind: str) -> list:
        """The payloads of routed messages of one ``type`` (``prompt``, ``toast``...)."""
        return [m["args"]["payload"] for m in self.of("call")
                if m.get("op") == "route" and m["args"].get("type") == kind]

    @property
    def errors(self) -> list:
        return self.of("error")

    @property
    def finished(self) -> bool:
        return bool(self.of("done")) or self.returncode is not None

    # ─── what the phone does to it ───────────────────────────────────────────
    async def event(self, frame: dict, *, routed: str | None = None, wait: bool = True,
                    timeout: float = 10.0):
        """Deliver a frame as a control would. With ``wait`` it returns once the handler
        has finished, with the handler's return value."""
        message: dict = {"t": "event", "frame": frame}
        if routed:
            message["routed"] = routed
        if not wait:
            await self._send(message)
            return None
        self._next += 1
        message["id"] = self._next
        slot = [asyncio.Event(), None]
        self._results[self._next] = slot
        seen = len(self.errors)
        await self._send(message)
        waiter = asyncio.ensure_future(slot[0].wait())
        try:
            loop = asyncio.get_running_loop()
            end = loop.time() + timeout
            while not waiter.done() and loop.time() < end:
                if len(self.errors) > seen or self.returncode is not None:
                    break
                await asyncio.wait([waiter], timeout=0.02)
        finally:
            waiter.cancel()
            self._results.pop(message["id"], None)
        return slot[1]

    async def use(self, control_id: str, value=None, **kw):
        """Use a control: send what its action binding sends (``value`` fills ``{{value}}``)."""
        if self.layout is None:
            raise PhoneError("not started")
        index = _Index(self.layout)
        try:
            node = index._control(control_id)
            action = node.get("action")
            if isinstance(action, dict) and not action.get("event") and action.get("method") == "local":
                raise PhoneError(f"'{node.get('label') or node.get('id')}' runs in the app by itself: the app does "
                                 "its does= on the phone, and --phone runs only layout logic, so there is nothing "
                                 "to press here; press it on a phone (carterkit run)")
            frame, routed = index.sent_by(control_id, value)
        except HubError as e:
            raise PhoneError(str(e)) from None
        return await self.event(frame, routed=routed, **kw)


#: Lines a run does not print: they are true of nearly every frame and hide the rest.
_QUIET_LOGS = ("skipped: identical to the last push",)


async def run_cli(path: str, *, seconds: float | None = None, use: list | None = None,
                  heap: str = "16M", out=print, fetch_hosts=None, allow_private: bool = False,
                  keep_store: bool = False, answer: str = "confirm") -> int:
    """``carterkit run --phone``: run, print what the script does, return an exit code. Every run starts
    with an empty store unless ``keep_store``; ``answer`` is how hub.confirm is answered ("none": not at all)."""
    import tempfile
    answer = None if answer == "none" else answer

    def show(m: dict) -> None:
        t = m["t"]
        if t == "frame":
            out("frame   " + json.dumps(m["frame"], ensure_ascii=False))
        elif t == "notify":
            out(f"notify  {m.get('title')}: {m.get('body')}")
        elif t == "call" and m.get("op") == "route":
            a = m.get("args") or {}
            out(f"route   {a.get('type')} " + json.dumps(a.get("payload"), ensure_ascii=False))
            if a.get("type") == "prompt":
                out(f"answer  {answer or 'none (nobody answers)'}")
        elif t == "call":
            a = m.get("args") or {}
            out(f"call    {m.get('op')} {a.get('url') or a.get('key') or ''}".rstrip())
        elif t == "log" and m.get("text") not in _QUIET_LOGS:
            out(f"log     {m.get('level')}: {m.get('text')}")
        elif t == "print":
            out("print   " + m.get("text", ""))
        elif t == "error":
            out(f"error   in {m.get('where')}: {m.get('text')}")
            if m.get("trace"):
                out(m["trace"].rstrip())
        elif t == "done":
            out("done    run() returned")

    scratch = None if keep_store else tempfile.TemporaryDirectory(prefix="carterkit-store-")
    try:
        run = PhoneRun(path, heap=heap, on_message=show, fetch_hosts=fetch_hosts, allow_private=allow_private,
                       answer=answer, store_path=None if scratch is None else os.path.join(scratch.name, "phone.json"))
        if scratch is None:
            out(f"store   kept in {run.store.path}")
        await run.start()
    except (PhoneError, ValueError) as e:
        out(f"carterkit run: {e}")
        if scratch is not None:
            scratch.cleanup()
        return 2
    try:
        from .hubcore import index_controls
        out(f"layout  {run.layout.get('name')!r}, {len(index_controls(run.layout))} control(s); "
            f"engine heap {heap}")
        for spec in use or []:
            cid, _, raw = spec.partition("=")
            try:
                value = json.loads(raw) if raw else None
            except ValueError:
                value = raw
            await asyncio.sleep(0.2)
            out(f"use     {cid}" + (f" = {value!r}" if raw else ""))
            try:
                await run.use(cid, value)
            except PhoneError as e:
                out(f"carterkit run: {e}")
                return 2
        loop = asyncio.get_running_loop()
        end = None if seconds is None else loop.time() + seconds
        while run.returncode is None and not (seconds is None and run.of("done")):
            if end is not None and loop.time() >= end:
                break
            await asyncio.sleep(0.05)
        if seconds is not None and run.of("done"):
            await asyncio.sleep(0)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        await run.stop()
        if scratch is not None:
            scratch.cleanup()
    return 1 if run.errors else 0
