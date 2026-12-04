"""Project folders: `carter.toml` + files -> a `.carter` v1 archive, and back.

A project folder holds `carter.toml` (the project file), a layout (`layout.json`, or `layout.py`), and optional
`main.py`/`script/`, `assets/`, `examples/`, `data/`, `demo/`, `locales/`, `server/` (or `hub/`), `keyart/`,
`history/`, `info.json`, `info.generated.json`, `preview.png`, `README.md`. `tests/` is never packed.

A project's Python (a one-file project, a `layout.py`, a script that defines a `Layout`) is run to get its layout:
inside the phone engine when one is found (no files, no network, memory and step limits: safe for a file from
anyone), else in a child Python on this computer with the person's rights. `sandbox="engine"` / `"python"` on the
calls below, or `CARTERKIT_SANDBOX`, picks one. `build_source` builds a file given as text and `build_files` a
folder given as files, for servers.

The old `layout.py` contract (Python only): `python layout.py` (cwd = the project folder, 60 s limit,
PYTHONDONTWRITEBYTECODE=1) prints the layout JSON object to stdout and exits 0. Anything else is an error finding.

The build is deterministic: it never reads the clock (`created`/`updated` come from carter.toml) and walks files in
sorted order, so the same folder always gives the same bytes. Archive writing and reading are `bundle.py`'s.

`python -m carterkit.project` prints the JSON Schema for carter.toml (regenerates `project.schema.json`).
"""
from __future__ import annotations

import csv
import dataclasses
import fnmatch
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from typing import Any

from . import bundle as _bundle

try:
    import tomllib as _toml
except ImportError:  # Python 3.10
    try:
        import tomli as _toml  # type: ignore
    except ImportError:
        _toml = None


class ProjectError(ValueError):
    """One clear message."""


class HubOnly(ProjectError):
    """A single-file layout that imports what a phone package cannot: it runs as a hub on a computer."""

    def __init__(self, rel: str, mod: str):
        super().__init__(hub_only_text(rel, mod))
        self.rel, self.mod = rel, mod


def hub_only_text(rel: str, mod: str) -> str:
    return (f"{rel} uses {mod}, which a phone package can't, so it runs as a hub on a computer "
            "(carterkit run) and can't be built into a package")


def hub_check_text(rel: str, mod: str) -> str:
    """What a plain `check` says of a hub file: it was not run, and how to run it."""
    return (f"{rel} uses {mod}, so it runs as a hub on a computer; `carterkit check --hub {rel}` runs it "
            "to check it (only for files you trust)")


ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"
DOTTED = r"^[0-9]+(\.[0-9]+)*$"
VALUE_LIKE = ("value", "default", "secret", "token", "password", "key", "example", "sample")
DEFAULT_TIMESTAMP = "2000-01-01T00:00:00Z"
PYTHON_TIMEOUT = 60

# -- SPEC: the single table of sections and keys. Types: str, int, bool, str_list, str_map, scalar, {"enum": [...]},
# {"array": {...keys}}. "shape": table (one), map (name -> table), the schema comes from this.

_INCLUDE = {"type": "str_list"}
SPEC: dict[str, dict] = {
    "package": {"shape": "table", "required": True, "keys": {
        "id": {"type": "str", "required": True, "pattern": ID_PATTERN},
        "name": {"type": "str", "required": True},
        "version": {"type": "str", "required": True},
        "revision": {"type": "int", "minimum": 1, "default": 1},
        "kind": {"type": {"enum": ["layout", "pack", "theme", "backup"]}, "default": "layout"},
        "subtitle": {"type": "str"}, "author": {"type": "str"}, "licence": {"type": "str"},
        "min_app": {"type": "str", "pattern": DOTTED}, "designed_for": {"type": "str", "pattern": DOTTED},
        "created": {"type": "str"}, "updated": {"type": "str"}}},
    "layout": {"shape": "table", "keys": {"file": {"type": "str"}, "pages": {"type": "str_list"}}},
    "script": {"shape": "table", "keys": {
        "entry": {"type": "str"}, "files": {"type": "str_list"}, "fetch_hosts": {"type": "str_list"},
        "wake": {"type": "str_list"}, "store_kb": {"type": "int", "minimum": 0},
        "required": {"type": "bool", "default": False}}},
    "connections": {"shape": "map", "keys": {
        "type": {"type": {"enum": ["hub", "http", "mqtt", "websocket"]}, "required": True},
        "address": {"type": "str"}, "label": {"type": "str"}, "help": {"type": "str"},
        "keys": {"type": "str_list"}}},
    "keys": {"shape": "map", "keys": {
        "label": {"type": "str", "required": True}, "help": {"type": "str"}, "connection": {"type": "str"}}},
    "setup": {"shape": "table", "keys": {"questions": {"type": {"array": {
        "id": {"type": "str", "required": True}, "label": {"type": "str", "required": True},
        "kind": {"type": {"enum": ["text", "number", "choice", "toggle", "key"]}, "required": True},
        "fills": {"type": "str", "required": True}, "options": {"type": "str_list"},
        "default": {"type": "scalar"}}}}}},
    "assets": {"shape": "table", "keys": {"include": _INCLUDE, "for": {"type": "str_map"}}},
    "examples": {"shape": "table", "keys": {"include": _INCLUDE, "for": {"type": "str_map"}}},
    "data": {"shape": "table", "keys": {"include": _INCLUDE, "for": {"type": "str_map"},
                                        "timestamp": {"type": "str", "default": DEFAULT_TIMESTAMP}}},
    "demo": {"shape": "table", "keys": {"include": _INCLUDE, "for": {"type": "str_map"},
                                        "default": {"type": "str"}}},
    "gallery": {"shape": "table", "keys": {"category": {"type": "str"}, "tags": {"type": "str_list"},
                                           "description": {"type": "str"}, "cover": {"type": "str"}}},
    "privacy": {"shape": "table", "keys": {"reads": {"type": "str_list"}, "sends": {"type": "str_list"},
                                           "tracking": {"type": "bool", "default": False}}},
    "glance": {"shape": "table", "keys": {"presets": {"type": {"array": {
        "name": {"type": "str", "required": True},
        "kind": {"type": {"enum": ["widget", "liveActivity"]}, "required": True},
        "controls": {"type": "str_list"}, "size": {"type": "str"}}}}}},
    "locales": {"shape": "table", "keys": {"default": {"type": "str"}, "include": _INCLUDE}},
    "update": {"shape": "table", "keys": {
        "rows": {"type": {"enum": ["keep", "replace", "merge"]}, "default": "keep"},
        "layout_edits": {"type": {"enum": ["keep", "replace"]}, "default": "keep"},
        "notes": {"type": "str"}}},
}


def _type_schema(spec: dict) -> dict:
    t = spec["type"]
    if t == "str":
        out: dict = {"type": "string"}
        if "pattern" in spec:
            out["pattern"] = spec["pattern"]
    elif t == "int":
        out = {"type": "integer"}
        if "minimum" in spec:
            out["minimum"] = spec["minimum"]
    elif t == "bool":
        out = {"type": "boolean"}
    elif t == "str_list":
        out = {"type": "array", "items": {"type": "string"}}
    elif t == "str_map":
        out = {"type": "object", "additionalProperties": {"type": "string"}}
    elif t == "scalar":
        out = {"type": ["string", "integer", "number", "boolean"]}
    elif "enum" in t:
        out = {"enum": list(t["enum"])}
    else:
        out = {"type": "array", "items": _table_schema(t["array"])}
    if "default" in spec:
        out["default"] = spec["default"]
    return out


def _table_schema(keys: dict) -> dict:
    out: dict = {"type": "object", "additionalProperties": False,
                 "properties": {k: _type_schema(v) for k, v in keys.items()}}
    required = [k for k, v in keys.items() if v.get("required")]
    if required:
        out["required"] = required
    return out


def json_schema() -> dict:
    """JSON Schema (draft 2020-12) for carter.toml, generated from SPEC."""
    props, required = {}, []
    for name, sec in SPEC.items():
        if sec["shape"] == "map":
            props[name] = {"type": "object", "additionalProperties": _table_schema(sec["keys"])}
        else:
            props[name] = _table_schema(sec["keys"])
        if sec.get("required"):
            required.append(name)
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "https://carter.app/carter.toml.schema.json",
            "title": "carter.toml", "type": "object", "additionalProperties": False,
            "required": required, "properties": props}


# -- reading and type-checking carter.toml ---------------------------------------------------------------------------

def _type_name(v: Any) -> str:
    return {str: "text", bool: "true/false", int: "a whole number", float: "a number", list: "a list",
            dict: "a table"}.get(type(v), type(v).__name__)


def _check_value(where: str, v: Any, spec: dict, out: list[str]) -> None:
    t = spec["type"]
    if t == "str":
        if not isinstance(v, str):
            out.append(f"{where}: needs text, has {_type_name(v)}")
        elif "pattern" in spec and not re.match(spec["pattern"], v):
            out.append(f"{where}: does not match {spec['pattern']}")
    elif t == "int":
        if isinstance(v, bool) or not isinstance(v, int):
            out.append(f"{where}: needs a whole number, has {_type_name(v)}")
        elif "minimum" in spec and v < spec["minimum"]:
            out.append(f"{where}: at least {spec['minimum']}")
    elif t == "bool":
        if not isinstance(v, bool):
            out.append(f"{where}: needs true or false, has {_type_name(v)}")
    elif t == "str_list":
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            out.append(f"{where}: needs a list of text")
    elif t == "str_map":
        if not isinstance(v, dict) or not all(isinstance(x, str) for x in v.values()):
            out.append(f"{where}: needs a table of text")
    elif t == "scalar":
        if isinstance(v, (list, dict)) or v is None:
            out.append(f"{where}: needs text, a number or true/false")
    elif "enum" in t:
        if v not in t["enum"] or isinstance(v, bool):
            out.append(f"{where}: is not one of {', '.join(t['enum'])}")
    else:
        if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
            out.append(f"{where}: needs a list of tables ([[{where}]])")
            return
        for i, row in enumerate(v):
            _check_table(f"{where}[{i}]", row, t["array"], out)


def _check_table(where: str, doc: Any, keys: dict, out: list[str], is_keys_section: bool = False) -> None:
    if not isinstance(doc, dict):
        out.append(f"{where}: needs a table, has {_type_name(doc)}")
        return
    for k in sorted(doc):
        if k not in keys:
            if is_keys_section and k in VALUE_LIKE:
                out.append(f"{where}.{k}: a key holds a name, a label and help only, never a value; "
                           "the app asks for it at install")
            else:
                out.append(f"{where}.{k}: unknown key (known: {', '.join(keys)})")
            continue
        _check_value(f"{where}.{k}", doc[k], keys[k], out)
    for k, spec in keys.items():
        if spec.get("required") and k not in doc:
            out.append(f"{where}.{k}: required")


def toml_problems(doc: dict) -> list[str]:
    """Every problem with a parsed carter.toml: unknown sections/keys, wrong types, missing required keys."""
    out: list[str] = []
    for name in sorted(doc):
        if name not in SPEC:
            out.append(f"{name}: unknown section (known: {', '.join(SPEC)})")
    for name, sec in SPEC.items():
        if name not in doc:
            if sec.get("required"):
                out.append(f"[{name}]: required")
            continue
        if sec["shape"] == "map":
            if not isinstance(doc[name], dict):
                out.append(f"{name}: needs a table of tables")
                continue
            for item in sorted(doc[name]):
                _check_table(f"{name}.{item}", doc[name][item], sec["keys"], out, name == "keys")
        else:
            _check_table(name, doc[name], sec["keys"], out)
    return out


def _parse_toml(text: str) -> dict:
    if _toml is None:
        raise ProjectError("carter.toml needs Python 3.11+ or `pip install tomli`")
    try:
        return _toml.loads(text)
    except ValueError as e:
        raise ProjectError(f"carter.toml: {e}")


# -- the folder ------------------------------------------------------------------------------------------------------

@dataclasses.dataclass
class Project:
    root: str
    toml: dict
    layout: dict
    layout_bytes: bytes
    files: dict = dataclasses.field(default_factory=dict)   # section -> [(arcpath, bytes)]; assets: (name, bytes)
    keyart: list = dataclasses.field(default_factory=list)  # [(record, bytes)]
    notes: list = dataclasses.field(default_factory=list)   # findings found while reading the folder

    def note(self, severity: str, where: str, detail: str) -> None:
        self.notes.append({"severity": severity, "where": where, "detail": detail})

    def section(self, name: str) -> dict:
        return self.toml.get(name) or {}


def _skip(name: str) -> bool:
    return name.startswith(".") or name == "__pycache__"


def _not_regular(rel: str, what: str = "a symlink") -> ProjectError:
    return _fail([f"{rel}: {rel} is {what}; carterkit packs regular files only"])


def _walk(base: str, check_base: bool = True) -> list[str]:
    """Relative '/' paths of every file under `base`, sorted, hidden files and __pycache__ skipped. A symlinked
    folder is listed as one path (so packing it is refused by _read), never silently skipped."""
    out: list[str] = []
    if check_base and os.path.islink(base):
        raise _not_regular(os.path.basename(base))
    if not os.path.isdir(base):
        return out
    for dirpath, dirs, files in os.walk(base):
        linked = [d for d in dirs if not _skip(d) and os.path.islink(os.path.join(dirpath, d))]
        dirs[:] = sorted(d for d in dirs if not _skip(d) and d not in linked)
        for f in sorted(files + linked):
            if not _skip(f):
                out.append(os.path.relpath(os.path.join(dirpath, f), base).replace(os.sep, "/"))
    return sorted(out)


def _matches(rel: str, patterns: list[str] | None) -> bool:
    if patterns is None:
        return True
    for p in patterns:
        if fnmatch.fnmatchcase(rel, p) or (("**/" in p) and fnmatch.fnmatchcase(rel, p.replace("**/", ""))):
            return True
    return False


def _read(root: str, rel: str) -> bytes:
    path = os.path.join(root, rel)
    try:
        mode = os.lstat(path).st_mode
    except OSError:
        mode = stat.S_IFREG
    if stat.S_ISLNK(mode):
        raise _not_regular(rel)
    if not stat.S_ISREG(mode):
        raise _not_regular(rel, "not a regular file")
    with open(path, "rb") as fh:
        return fh.read()


def _toml_path(path: str) -> tuple[str, str]:
    path = os.path.abspath(str(path))
    if os.path.isdir(path):
        return path, os.path.join(path, "carter.toml")
    return os.path.dirname(path), path


def _layout_json(obj: dict) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode()


#: Run in a child process: load a Python file and print the layout it defines. A file that
#: defines a ``Layout`` (a script, or a layout.py) gives that layout; a layout.py that prints
#: JSON itself still works.
_LAYOUT_OF = """
import os, sys
# run with -I: nothing beside the file is on the path yet, so carterkit and the standard library are the
# real ones; the file's folder goes last, for its own modules only
sys.path[:0] = [p for p in sys.argv[4].split(os.pathsep) if p]
if sys.argv[5]:
    import site
    site.addsitedir(sys.argv[5])        # the person's own site-packages (pip install --user), as without -I
import io, json
path, as_main, want_meta = sys.argv[1], sys.argv[2] == "1", sys.argv[3] == "meta"
sys.argv = [path]
from carterkit.script import _is_smart, find_layout
sys.path.append(os.getcwd())
out, real = io.StringIO(), sys.stdout
ns = {"__name__": "__main__" if as_main else "carter_script", "__file__": path}
sys.stdout = out
try:
    with open(path, encoding="utf-8") as f:
        exec(compile(f.read(), path, "exec"), ns)
finally:
    sys.stdout = real
ui = find_layout(ns)
if want_meta:
    if not _is_smart(ui):
        sys.stderr.write("a single .py file is a project when it builds a Layout: from carterkit import Layout\\n")
        sys.exit(3)
    from carterkit import smart_does, smart_static
    sys.stdout.write(json.dumps(smart_does.package_of(ui, smart_static.check(ui, path))))
else:
    sys.stdout.write(json.dumps(ui.to_dict() if _is_smart(ui) else ui.layout) if ui is not None else out.getvalue())
"""


#: The program the phone engine runs for a build (``--plain``: no hub, no files, no network). It execs the
#: file, finds its Layout and answers with ONE line on the message channel, which starts with a key the host
#: wrote to its input a moment before: the file never sees that key, so nothing it prints or sends can pass
#: for the answer. What the file prints goes nowhere. Floats travel as their eight bytes, so a number is the
#: same number on both sides.
_ENGINE_DRIVER = """
import json, struct, binascii, sys, io, _carterhost


def _main():
    send, dumps, pack, hexlify = _carterhost.send, json.dumps, struct.pack, binascii.hexlify
    line = _carterhost.recv(-1) or ""
    key, fkey = line[:32], line[32:64]
    job = json.loads(_carterhost.options())["build"]
    name = job["name"]

    def plain(v):
        if v is None or isinstance(v, (str, bool, int)):
            return v
        if isinstance(v, float):
            return {fkey: hexlify(pack(">d", v)).decode()}
        if isinstance(v, dict):
            out = {}
            for k in v:
                if not isinstance(k, str):
                    raise TypeError("a layout's keys are text, not %r" % (k,))
                out[k] = plain(v[k])
            return out
        if isinstance(v, (list, tuple)):
            return [plain(x) for x in v]
        raise TypeError("%s is not something a layout can hold" % type(v).__name__)

    def answer():
        ns = {"__name__": "__main__" if job["as_main"] else "carter_script", "__file__": name}
        exec(compile(job["source"], name, "exec"), ns)
        from carterkit.script import _is_smart, find_layout
        from carterkit import smart_does
        ui = find_layout(ns)
        if ui is None:
            return {"smart": False, "layout": None}
        if not _is_smart(ui):
            return {"smart": False, "layout": ui.layout}
        if job["want"] == "layout":
            return {"smart": True, "layout": ui.to_dict()}
        if job["want"] == "names":
            return {"smart": True, "names": smart_does.static_names(ui, ns)}
        used = None
        if job["used"] is not None:
            used = smart_does.Used(job["used"]["found"])
            used.suspected = frozenset(job["used"]["suspected"])
        return dict(smart_does.package_of(ui, used), smart=True)

    try:
        text = dumps(plain(answer()))
    except BaseException as e:
        at = 0
        try:
            trace = io.StringIO()
            sys.print_exception(e, trace)
            mark = 'File "%s", line ' % name
            for row in trace.getvalue().split("\\n"):
                if mark in row:
                    at = int(row.split(mark)[1].split(",")[0])
        except Exception:
            pass
        text = dumps({"error": type(e).__name__ + ": " + str(e), "line": at})
    send(key + text)


_main()
"""

ENGINE_HEAP = "8M"                  # the file's whole memory, with carterkit in it
ENGINE_STEPS = 20000000             # the app's own limit for one turn (CARTER_TURN_STEPS): well under a second here
ENGINE_TIMEOUT = 10                 # seconds; the step limit ends an endless loop long before, but a step
                                    # can be slow (a loop that prints): the clock is the ceiling
ENGINE_ANSWER_MAX = 4 * 1024 * 1024
SANDBOXES = ("engine", "python")
_FELL_BACK = [False]


def fell_back() -> bool:
    """Did a check or build in this process run a file on this computer's Python only because no phone
    engine was found (nobody asked for that with ``sandbox=`` or ``CARTERKIT_SANDBOX``)?"""
    return _FELL_BACK[0]


def _sandbox(sandbox: str | None) -> tuple[str, bool]:
    """Where a project's Python runs: ``engine`` (the phone engine: no files, no network, a memory and a step
    limit; safe for a file from anyone) or ``python`` (a child Python with your rights; only files you trust).
    None: ``CARTERKIT_SANDBOX`` if set, else the engine when there is one, else Python. Second value: True
    when Python was picked only for want of an engine."""
    choice = sandbox if sandbox is not None else (os.environ.get("CARTERKIT_SANDBOX") or None)
    if choice is None:
        from .phone import find_engine
        return ("engine", False) if find_engine() else ("python", True)
    if choice not in SANDBOXES:
        raise ProjectError(f"sandbox is 'engine' or 'python', not {choice!r}")
    return choice, False


def _computer_only(rel: str, why: str) -> ProjectError:
    return ProjectError(f"{rel}: {why}, so it runs on a computer only and is not run in the phone engine; for a "
                        "file you trust, pass sandbox=\"python\" (or set CARTERKIT_SANDBOX=python) to run it "
                        "on this computer's Python")


def _need_engine() -> str:
    from .phone import find_engine
    engine = find_engine()
    if not engine:
        raise ProjectError("no phone engine on this computer: set CARTERKIT_MICROPYTHON to a carter-engine binary "
                           "(scripts/phone_engine/build-engine.sh in the carterkit repository builds it), or, for "
                           "files you trust, pass sandbox=\"python\" (or set CARTERKIT_SANDBOX=python)")
    return engine


def _engine_ask(root: str, rel: str, job: dict) -> dict:
    """One run of the build program in the phone engine; its answer, decoded."""
    import secrets
    import struct
    import threading
    from . import phone
    engine = _need_engine()
    key, fkey = secrets.token_hex(16), secrets.token_hex(16)
    # The engine has no files of its own: it is handed carterkit (this copy), the stand-ins and the project's
    # own modules, as `carterkit run --phone` does.
    handed = ["--dev", "--files", os.path.join(phone.PKG, "_phone"), "--files", phone.PKG + "=carterkit"]
    for name in job.pop("own", ()):
        full = os.path.join(root, name)
        handed += ["--files", full + "=" + name] if os.path.isdir(full) else ["--files", full + ".py"]
    tmp = tempfile.mkdtemp(prefix="carterkit-build-")
    proc = None
    try:
        with open(os.path.join(tmp, "build.py"), "w", encoding="utf-8") as f:
            f.write(_ENGINE_DRIVER)
        with open(os.path.join(tmp, "options.json"), "w", encoding="utf-8") as f:
            json.dump({"plain": True, "name": "carterkit-build", "build": job}, f, ensure_ascii=False)
        try:
            proc = subprocess.Popen(
                [engine, "--plain", "--heap", ENGINE_HEAP, "--steps", str(ENGINE_STEPS), *handed,
                 phone.vocabulary_file(), os.path.join(tmp, "build.py"), os.path.join(tmp, "options.json")],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env={}, cwd=tmp)
        except OSError as e:
            raise ProjectError(f"{rel}: the phone engine did not start ({e})")
        got = bytearray()

        def read():
            while True:
                chunk = proc.stderr.read1(65536)
                if not chunk:
                    return
                got.extend(chunk)
                if len(got) > ENGINE_ANSWER_MAX:
                    proc.kill()
                    return

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            proc.stdin.write((key + fkey + "\n").encode())
            proc.stdin.close()
        except OSError:
            pass
        reader.join(ENGINE_TIMEOUT)
        if reader.is_alive():
            proc.kill()
            reader.join(5)
            raise ProjectError(f"{rel}: took longer than {ENGINE_TIMEOUT} s")
        try:
            code = proc.wait(ENGINE_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise ProjectError(f"{rel}: took longer than {ENGINE_TIMEOUT} s")
    finally:
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            for pipe in (proc.stdin, proc.stderr):
                try:
                    pipe.close()
                except OSError:
                    pass
        shutil.rmtree(tmp, ignore_errors=True)
    if len(got) > ENGINE_ANSWER_MAX:
        raise ProjectError(f"{rel}: wrote more than {ENGINE_ANSWER_MAX // (1024 * 1024)} MB; nothing was built")
    mine = [row for row in bytes(got).split(b"\n") if row.startswith(key.encode())]
    if not mine:
        if code == 3:
            raise ProjectError(f"{rel}: ran too long (an endless loop?); it was stopped after "
                               f"{ENGINE_STEPS:,} steps")
        raise ProjectError(f"{rel}: the phone engine stopped without an answer (exit {code}); the file may need "
                           f"more than the {ENGINE_HEAP} of memory a build gives it")

    def number(d: dict):
        if len(d) == 1 and fkey in d:
            v = struct.unpack(">d", bytes.fromhex(d[fkey]))[0]
            if v != v or v in (float("inf"), float("-inf")):
                raise ValueError("a number that is not finite")
            return v
        return d

    try:
        doc = _bundle.strict_loads(mine[0][len(key):].decode("utf-8"), object_hook=number)
    except (ValueError, TypeError) as e:
        raise ProjectError(f"{rel}: not JSON ({e})")
    if not isinstance(doc, dict):
        raise ProjectError(f"{rel}: the phone engine's answer is not a build result")
    if "error" in doc:
        line = doc.get("line")
        raise ProjectError(f"{rel}: " + (f"line {line}: " if isinstance(line, int) and line > 0 else "")
                           + str(doc["error"])[:2000])
    return doc


def _is_text_list(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _result_ok(doc: dict) -> bool:
    """Is this the shape a build result has? The engine ran someone's file, so its answer is read as data."""
    meta = doc.get("meta")
    if not (isinstance(doc.get("layout"), dict) and isinstance(meta, dict)):
        return False
    plan = meta.get("plan")
    kept = meta.get("kept")
    return (all(isinstance(meta.get(k), str) for k in ("id", "name"))
            and isinstance(meta.get("version"), (int, str)) and not isinstance(meta.get("version"), bool)
            and _is_text_list(meta.get("hosts")) and _is_text_list(meta.get("handlers"))
            and _is_text_list(meta.get("wake")) and all(w in WAKE for w in meta["wake"])
            and isinstance(plan, dict) and all(
                isinstance(v, dict) and v.get("runs") in ("app", "logic") and isinstance(v.get("why"), str)
                for v in plan.values())
            and isinstance(meta.get("plan_errors"), list) and all(
                _is_text_list(e) and len(e) == 2 for e in meta["plan_errors"])
            and isinstance(kept, dict) and set(kept) <= set(plan) and all(
                isinstance(v, dict) and isinstance(v.get("label"), str) and v.get("runs") in ("app", "logic")
                and isinstance(v.get("type"), str) and isinstance(v.get("daily"), bool) for v in kept.values()))


def _run_in_engine(root: str, rel: str, as_main: bool, meta: bool) -> bytes:
    """`_run_layout_py` inside the phone engine: nothing of the file runs on this computer's Python."""
    from . import phone, smart_static
    source = _read(root, rel).decode("utf-8", "replace")
    own = [] if meta else phone.own_modules(root)
    bad = phone.import_problems(source, rel, own)
    if bad:
        line, mod = bad[0]
        raise (ProjectError(f"{rel}: line {line}: does not parse as Python") if mod is None else
               ProjectError(f"{rel}: line {line}: {phone.DECORATOR_TEXT}") if mod == phone.DECORATOR else
               _computer_only(rel, f"line {line}: it uses '{mod}'"))
    job = {"source": source, "name": rel, "as_main": as_main, "want": "names" if meta else "layout",
           "used": None, "own": own}
    first = _engine_ask(root, rel, dict(job))
    if not meta:
        if not isinstance(first.get("layout"), dict):
            raise _computer_only(rel, "it defines no Layout (a layout.py that prints its JSON is the old form)")
        return json.dumps(first["layout"]).encode()
    if first.get("smart") is not True or not isinstance(first.get("names"), dict):
        raise ProjectError(f"{rel}: a single .py file is a project when it builds a Layout: "
                           "from carterkit import Layout")
    try:
        used = smart_static.used_from(first["names"], source, os.path.join(root, rel))
    except (KeyError, TypeError, AttributeError, ValueError):
        raise ProjectError(f"{rel}: the phone engine's answer is not a build result")
    job["want"] = "meta"
    job["used"] = None if used is None else {"found": dict(used), "suspected": sorted(used.suspected)}
    second = _engine_ask(root, rel, dict(job))
    if not _result_ok(second):
        raise ProjectError(f"{rel}: the phone engine's answer is not a build result")
    return json.dumps({"layout": second["layout"], "meta": second["meta"]}).encode()


def _run_layout_py(root: str, rel: str, as_main: bool = True, meta: bool = False, sandbox: str | None = None) -> bytes:
    """Run one Python file of a project and return the layout JSON it gives (with ``meta``: the layout and
    what the build takes from the file). ``sandbox`` says where (see `_sandbox`): inside the phone engine,
    which is safe for a file from anyone, or in a child Python on this computer, with what the person can
    do: only files they trust. That child is isolated (-I): nothing beside the file can stand in for
    carterkit or a standard module, and the file's folder comes after them. -I drops PYTHONUTF8, so -X utf8
    keeps its text UTF-8 whatever the locale."""
    where, fallback = _sandbox(sandbox)
    if where == "engine":
        return _run_in_engine(root, rel, as_main, meta)
    if fallback:
        _FELL_BACK[0] = True
    kit = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # the kit, then the person's own PYTHONPATH (absolute entries only: a relative one would be the file's folder)
    path = [kit] + [p for p in (os.environ.get("PYTHONPATH") or "").split(os.pathsep) if os.path.isabs(p)]
    import site
    user = site.getusersitepackages() if site.ENABLE_USER_SITE else ""
    user = user if user and os.path.isdir(user) else ""
    # The project's Python does not get the secrets kept in the environment for scripts (CARTER_SECRET_*).
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("CARTER_SECRET_")}
    try:
        r = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", _LAYOUT_OF, rel, "1" if as_main else "0",
                            "meta" if meta else "", os.pathsep.join(path), user], cwd=root, env=env,
                           capture_output=True, timeout=PYTHON_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ProjectError(f"{rel}: took longer than {PYTHON_TIMEOUT} s")
    except OSError as e:
        raise ProjectError(f"{rel}: {e}")
    if r.returncode == 3 and meta:
        raise ProjectError(f"{rel}: " + r.stderr.decode("utf-8", "replace").strip())
    if r.returncode != 0:
        tail = r.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
        raise ProjectError(f"{rel}: exited {r.returncode}: {tail[0]}")
    if not r.stdout.strip():
        raise ProjectError(f"{rel}: defines no Layout and prints no layout JSON")
    return r.stdout


def _parse_obj(raw: bytes, rel: str) -> dict:
    try:
        obj = _bundle.strict_loads(raw)
    except ValueError as e:
        raise ProjectError(f"{rel}: not JSON ({e})")
    if not isinstance(obj, dict):
        raise ProjectError(f"{rel}: not a JSON object")
    return obj


def _wire_by_id(root: str, entry: str, layout: dict) -> list:
    """A hand-written layout with layout logic beside it is wired to that logic by control id
    (`bind.wire_by_id`) from what the packed script files push to and handle: the entry, the folder's own
    modules beside it and `script/`. Links and other folders (a venv, tools) are not read."""
    if not os.path.isfile(os.path.join(root, entry)):
        return []
    from .bind import logic_refs, wire_by_id
    files = [os.path.join(root, entry)] + [os.path.join(root, n) for n in sorted(os.listdir(root))
                                           if n.endswith(".py") and n != entry]
    for folder, dirs, names in os.walk(os.path.join(root, "script")):
        dirs[:] = sorted(d for d in dirs if not _skip(d))
        files += [os.path.join(folder, n) for n in sorted(names) if n.endswith(".py")]
    pushed, handled = set(), set()
    for f in files:
        if os.path.islink(f) or not os.path.isfile(f):
            continue
        with open(f, encoding="utf-8", errors="replace") as fh:
            a, b = logic_refs(fh.read())
        pushed |= a
        handled |= b
    return wire_by_id(layout, pushed, handled)


def _resolve_layout(root: str, toml: dict, sandbox: str | None = None) -> tuple[dict, bytes]:
    sec = toml.get("layout") or {}
    rel = sec.get("file")
    entry = (toml.get("script") or {}).get("entry") or "main.py"
    if rel is None:
        for rel in ("layout.json", "layout.py", entry):
            if os.path.isfile(os.path.join(root, rel)):
                break
        else:
            rel = "layout.json"
    if not os.path.isfile(os.path.join(root, rel)):
        raise ProjectError(f"layout: '{rel}' is missing (layout.json, a layout.py, or a script that "
                           "defines a Layout)")
    # The script is loaded the way the app loads it (not as __main__), so its
    # `if __name__ == "__main__":` block does not run during a build.
    if rel == entry and rel.endswith(".py"):
        # A package script is only run for its layout once it passes the script rules
        # (no os, no sockets...): a folder from someone else cannot use `check` to run more.
        from .phone import DECORATOR, DECORATOR_TEXT, import_problems, own_modules
        bad = import_problems(_read(root, rel).decode("utf-8", "replace"), rel, own_modules(root))
        if bad:
            line, mod = bad[0]
            raise ProjectError(f"{rel}: line {line}: " + ("does not parse as Python" if mod is None else
                               DECORATOR_TEXT if mod == DECORATOR else
                               f"uses '{mod}', which a package script cannot; nothing was run"))
    raw = _run_layout_py(root, rel, as_main=rel != entry, sandbox=sandbox) if rel.endswith(".py") else _read(root, rel)
    obj = _parse_obj(raw, rel)
    pages = sec.get("pages") or []
    if pages or rel.endswith(".py"):
        obj = dict(obj)
        tabs = list(obj.get("tabs") or [])
        for p in pages:
            if not os.path.isfile(os.path.join(root, p)):
                raise ProjectError(f"layout.pages: '{p}' is missing")
            tabs.append(_parse_obj(_read(root, p), p))
        if pages:
            obj["tabs"] = tabs
        raw = _layout_json(obj)
    if not rel.endswith(".py") and _wire_by_id(root, entry, obj):       # after the pages: their controls too
        raw = _layout_json(obj)
    return obj, raw


def _collect(project: Project) -> None:
    root, toml, files = project.root, project.toml, project.files
    top = {name for name in os.listdir(root) if not _skip(name)} if os.path.isdir(root) else set()

    def tree(folder: str, section: str, include=None, arc: str | None = None) -> None:
        arc = arc or folder
        for rel in _walk(os.path.join(root, folder)):
            if _matches(rel, include):
                files.setdefault(section, []).append((f"{arc}/{rel}", _read(root, f"{folder}/{rel}")))

    # script: entry plus files (default script/**)
    sc = toml.get("script")
    entry = (sc or {}).get("entry")
    if entry is None and os.path.isfile(os.path.join(root, "main.py")):
        entry = "main.py"
    if entry is not None or sc:
        picked: dict[str, bytes] = {}
        if entry is not None:
            if os.path.isfile(os.path.join(root, entry)):
                picked[entry] = _read(root, entry)
            else:
                project.note("error", "script.entry", f"'{entry}' is missing")
        patterns = (sc or {}).get("files")
        everything = [r for r in _walk(root, False) if r.split("/", 1)[0] not in ("tests", "dist")]
        for rel in everything:
            if _matches(rel, patterns if patterns is not None else ["script/**"]):
                picked[rel] = _read(root, rel)
        if picked:
            files["script"] = [("script/" + rel, picked[rel]) for rel in sorted(picked)]
    tree("examples", "examples", (toml.get("examples") or {}).get("include"))
    tree("locales", "locales", (toml.get("locales") or {}).get("include"))
    tree("server" if "server" in top else "hub", "server", None, "server")
    tree("demo", "demo", (toml.get("demo") or {}).get("include"))
    asset_inc = (toml.get("assets") or {}).get("include")
    files["assets"] = [(rel, _read(root, "assets/" + rel)) for rel in _walk(os.path.join(root, "assets"))
                       if _matches(rel, asset_inc)]
    # key art and gallery art
    records: list[dict] = []
    ka = os.path.join(root, "keyart", "keyart.json")
    if os.path.isfile(ka):
        try:
            records = _bundle.strict_loads(_read(root, "keyart/keyart.json"))
            if not isinstance(records, list) or not all(isinstance(r, dict) and isinstance(r.get("path"), str)
                                                        for r in records):
                raise ValueError("a list of records with a path")
        except ValueError as e:
            project.note("error", "keyart/keyart.json", f"not a list of key art records ({e})")
            records = []
    real = set()
    for r in records:
        p = r["path"]
        if not os.path.isfile(os.path.join(root, p)):
            project.note("error", p, "key art record names a file that is missing")
            continue
        if r.get("layoutSha256") != _bundle.sha256(project.layout_bytes):
            project.note("error", p, "key art is stale: it was drawn from another version of the layout")
        real.add(p)
        project.keyart.append((r, _read(root, p)))
    for rel in _walk(os.path.join(root, "keyart")):
        if rel != "keyart.json" and "keyart/" + rel not in real:
            files.setdefault("gallery", []).append(("gallery/" + rel, _read(root, "keyart/" + rel)))
    if os.path.isfile(os.path.join(root, "README.md")):
        files.setdefault("gallery", []).insert(0, ("gallery/README.md", _read(root, "README.md")))
    hist = _walk(os.path.join(root, "history"))
    hist.sort(key=lambda r: (r != "index.json", r))
    files["history"] = [("history/" + r, _read(root, "history/" + r)) for r in hist]
    for name in ("info.json", "info.generated.json", "preview.png"):
        if os.path.isfile(os.path.join(root, name)):
            files.setdefault("root", []).append((name, _read(root, name)))


# -- data ------------------------------------------------------------------------------------------------------------

def _local_collections(layout: dict, fallback_ns: str) -> dict[str, tuple[str, Any]]:
    """collection name -> (namespace, declaration) from the layout's `type: local` sources."""
    out: dict[str, tuple[str, Any]] = {}
    sources = layout.get("sources")
    for name in sorted(sources) if isinstance(sources, dict) else []:
        src = sources[name]
        if isinstance(src, dict) and src.get("type") == "local" and isinstance(src.get("collections"), dict):
            ns = src.get("namespace") if isinstance(src.get("namespace"), str) else fallback_ns
            for cname in sorted(src["collections"]):
                out.setdefault(cname, (ns, src["collections"][cname]))
    return out


_INT_CELL = re.compile(r"-?(0|[1-9][0-9]*)\Z")
_FLOAT_CELL = re.compile(r"-?(0|[1-9][0-9]*)\.[0-9]+\Z")


def _cast(v: str) -> Any:
    """A number only when the whole cell is a plain decimal; true/false -> bool; anything else stays text."""
    if _INT_CELL.match(v):
        return int(v)
    if _FLOAT_CELL.match(v):
        f = float(v)
        return f if abs(f) != float("inf") else v
    return {"true": True, "false": False}.get(v.strip().lower(), v)


def _csv_rows(raw: bytes) -> list[dict]:
    rows = []
    for rec in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")):
        rows.append({k: _cast(v) for k, v in rec.items() if k and v not in (None, "")})
    return rows


def _finish_row(row: Any, cname: str, n: int, stamp: str) -> dict:
    if isinstance(row, dict) and isinstance(row.get("fields"), dict):
        fields, meta = row["fields"], row
    elif isinstance(row, dict):
        fields = {k: v for k, v in row.items() if k not in ("id", "createdAt", "updatedAt")}
        meta = row
    else:
        raise ProjectError(f"a row of '{cname}' is not an object")
    rid = meta.get("id")
    rid = rid if isinstance(rid, str) and rid else (str(rid) if isinstance(rid, int) else f"{cname}-{n}")
    return {"id": rid, "createdAt": meta.get("createdAt") or stamp, "updatedAt": meta.get("updatedAt") or stamp,
            "fields": fields}


def _build_data(project: Project) -> None:
    root = project.root
    names = _walk(os.path.join(root, "data"))
    if not names:
        return
    if "collections.json" in names:
        if len(names) > 1:
            project.note("error", "data", "data/collections.json is used as it is; remove the other files in data/")
        project.files["data"] = [("data/collections.json", _read(root, "data/collections.json"))]
        return
    sec = project.section("data")
    stamp = sec.get("timestamp") or DEFAULT_TIMESTAMP
    remap = sec.get("for") or {}
    layout_id = project.layout.get("id") if isinstance(project.layout.get("id"), str) else None
    package_id = project.section("package")["id"]
    known = _local_collections(project.layout, layout_id or package_id)
    grouped: dict[str, list] = {}
    for rel in names:
        stem, _, ext = rel.rpartition(".")
        if ext not in ("json", "csv") or "/" in rel:
            project.note("warn", f"data/{rel}", "not a .json or .csv file; left out")
            continue
        cname = remap.get(rel, stem)
        try:
            raw = _read(root, "data/" + rel)
            rows = _csv_rows(raw) if ext == "csv" else _bundle.strict_loads(raw)
            if not isinstance(rows, list):
                raise ProjectError("must be a list of rows")
            grouped.setdefault(cname, []).extend(rows)
        except (ValueError, UnicodeDecodeError, csv.Error, ProjectError) as e:
            project.note("error", f"data/{rel}", str(e))
    collections = []
    for cname in sorted(grouped):
        if cname not in known:
            project.note("error", f"data.{cname}", "no `local` source in the layout declares this collection")
            continue
        ns, decl = known[cname]
        try:
            rows = [_finish_row(r, cname, i, stamp) for i, r in enumerate(grouped[cname], 1)]
        except ProjectError as e:
            project.note("error", f"data.{cname}", str(e))
            continue
        collections.append({"namespace": ns, "collection": cname, "declaration": decl, "rows": rows})
    if collections:
        doc = {"version": 1, "layoutId": layout_id or package_id, "collections": collections}
        project.files["data"] = [("data/collections.json",
                                  (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode())]


# -- load ------------------------------------------------------------------------------------------------------------

def _fail(problems: list[str]) -> ProjectError:
    err = ProjectError("; ".join(problems))
    err.problems = problems  # type: ignore[attr-defined]
    return err


def _is_py_file(path) -> bool:
    return os.path.isfile(str(path)) and str(path).endswith(".py")


def _layout_names(tree) -> set:
    """The module-level names assigned from the smart ``Layout(...)`` (plain or annotated): the
    one from ``carterkit`` or ``carterkit.smart``, however imported (``carterkit.layout`` is the
    older builder)."""
    import ast
    smart, kit, smart_mods = set(), set(), set()      # Layout names; carterkit aliases; carterkit.smart aliases
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module in ("carterkit", "carterkit.smart"):
            for a in n.names:
                if a.name == "Layout":
                    smart.add(a.asname or a.name)
                elif a.name == "smart" and n.module == "carterkit":
                    smart_mods.add(a.asname or a.name)
        elif isinstance(n, ast.Import):
            for a in n.names:
                if a.name == "carterkit":
                    kit.add(a.asname or a.name)
                elif a.name == "carterkit.smart":
                    (smart_mods.add(a.asname) if a.asname else kit.add("carterkit"))
    mods = kit | smart_mods

    def is_layout(f) -> bool:
        if isinstance(f, ast.Name):
            return f.id in smart
        if not (isinstance(f, ast.Attribute) and f.attr == "Layout"):
            return False
        v = f.value
        if isinstance(v, ast.Name):
            return v.id in mods
        return (isinstance(v, ast.Attribute) and v.attr == "smart" and isinstance(v.value, ast.Name)
                and v.value.id in kit)

    names = set()
    for node in tree.body:
        value = node.value if isinstance(node, (ast.Assign, ast.AnnAssign)) else None
        if isinstance(value, ast.Call) and is_layout(value.func):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names.update(x.id for x in targets if isinstance(x, ast.Name))
    return names


def builds_layout(src: str) -> bool:
    """Does the file bind a module-level ``Layout(...)``? Read from the source; nothing is run."""
    import ast
    try:
        return bool(_layout_names(ast.parse(src)))
    except SyntaxError:
        return False


def _literal_hosts(src: str, rel: str) -> tuple[list[str], list[str]]:
    """Hosts of the string-literal addresses given to ``x.fetch(...)`` / ``x.feed(...)``, and one
    finding for each address that is not a literal."""
    import ast
    from urllib.parse import urlsplit
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return [], [f"line {e.lineno}: does not parse as Python"]
    hosts: list[str] = []
    loose: list[str] = []
    # only calls on the name(s) the Layout is bound to: `session.fetch(...)` is someone else's
    bound = _layout_names(tree)
    consts: dict = {}                    # module-level NAME = "https://..." (or a sum of such)

    def text_of(n):
        """The text an expression starts with when that is written out in the file, else None:
        a string, a module-level constant, ``left + more`` (the left part), an f-string's first piece."""
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            return n.value
        if isinstance(n, ast.Name):
            return consts.get(n.id)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            left = text_of(n.left)
            right = text_of(n.right)
            return left + right if left is not None and right is not None else left
        if isinstance(n, ast.JoinedStr):
            out = ""
            for part in n.values:                       # the written-out start of an f-string
                if isinstance(part, ast.Constant):
                    out += str(part.value)
                elif isinstance(part, ast.FormattedValue) and text_of(part.value) is not None:
                    out += text_of(part.value)
                else:
                    break
            return out or None
        return None

    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            got = text_of(node.value)
            if got is not None and isinstance(node.value, (ast.Constant, ast.Name, ast.BinOp)):
                consts[node.targets[0].id] = got
            else:
                consts.pop(node.targets[0].id, None)
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("fetch", "feed") and isinstance(node.func.value, ast.Name)):
            continue
        if node.func.value.id not in bound:
            first = node.args[0] if node.args else None
            if not (isinstance(first, ast.Constant) and isinstance(first.value, str)
                    and first.value.startswith(("http://", "https://"))):
                continue                 # some other object's fetch: not an address
            loose.append(f"line {node.lineno}: {node.func.attr} is called on '{node.func.value.id}', not on the "
                         f"layout, so its host is not allowed; call {(sorted(bound) or ['layout'])[0]}."
                         f"{node.func.attr}(...) or name the host in Layout(hosts=...)")
            continue
        arg = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "url"), None)
        if arg is None:
            continue
        written = text_of(arg)
        if written is not None and urlsplit(written).hostname:
            hosts.append(urlsplit(written).hostname.lower())
        elif written is not None and isinstance(arg, ast.Constant):
            loose.append(f"line {node.lineno}: '{written[:40]}' has no host; write the whole address, "
                         "https://host/path")
        else:
            loose.append(f"line {node.lineno}: the address is not written out, so the host is unknown; "
                         "name the host: Layout(..., hosts=(\"host\",))")
    return hosts, loose


def _line_of(text: str, key: str) -> int:
    for n, line in enumerate(text.splitlines(), 1):
        if re.match(r"\s*" + re.escape(key) + r"\s*=", line):
            return n
    return 1


def _load_file(path, sandbox: str | None = None) -> Project:
    """One ``.py`` file that builds a Layout is a project: the package's id, name and version come
    from the Layout, the hosts it fetches from its source, the wake-ups from its decorators."""
    path = os.path.abspath(str(path))
    root, rel = os.path.dirname(path), os.path.basename(path)
    source = _read(root, rel).decode("utf-8", "replace")
    from .phone import DECORATOR, DECORATOR_TEXT, import_problems
    bad = import_problems(source, rel, ())
    if bad:
        line, mod = bad[0]
        if mod is not None and mod != DECORATOR and not mod.startswith("carterkit."):
            raise HubOnly(rel, mod)
        raise ProjectError(f"{rel}: line {line}: " + ("does not parse as Python" if mod is None else
                           DECORATOR_TEXT if mod == DECORATOR else
                           f"uses '{mod}', which a package script cannot; nothing was run"))
    got = _parse_obj(_run_layout_py(root, rel, as_main=False, meta=True, sandbox=sandbox), rel)
    layout, meta = got["layout"], got["meta"]
    toml_file = os.path.join(root, "carter.toml")
    text, extra = "", {}
    if os.path.isfile(toml_file):
        text = _read(root, "carter.toml").decode("utf-8", "replace")
        extra = _parse_toml(text)
        for k in ("id", "name", "version"):
            if k in (extra.get("package") or {}):
                raise _fail([f"carter.toml: line {_line_of(text, k)}: [package] {k} comes from "
                             f"Layout(...) in {rel}; remove it from carter.toml"])
        if "file" in (extra.get("layout") or {}):
            raise _fail([f"carter.toml: line {_line_of(text, 'file')}: [layout] file: a one-file project's layout "
                         f"is {rel} itself; remove it from carter.toml"])
    literal, loose = _literal_hosts(source, rel)
    hosts = sorted(set(literal) | set(meta["hosts"]))
    doc = {k: dict(v) if isinstance(v, dict) else v for k, v in extra.items()}
    pkg = doc.setdefault("package", {})
    pkg.update(id=meta["id"], name=meta["name"], version=meta["version"])
    pkg.setdefault("kind", "layout")
    plan = meta["plan"]
    logic = bool(meta["handlers"]) or any(v["runs"] == "logic" for v in plan.values())
    keep_script = logic                                  # nothing needs logic: the app keeps the Python, does not run it
    sc = doc.setdefault("script", {})
    sc["fetch_hosts"] = sorted(set(sc.get("fetch_hosts") or []) | set(hosts))
    sc["wake"] = [w for w in WAKE if w in set(sc.get("wake") or []) | set(meta["wake"])]
    for k in ("fetch_hosts", "wake"):
        if not sc[k]:
            del sc[k]
    if not text and hosts:
        doc["privacy"] = {"reads": [], "sends": hosts}      # the file's own hosts, said once (web sources too)
    if not keep_script:
        del doc["script"]
    problems = toml_problems(doc)
    if problems:
        raise _fail(problems)
    for k, spec in SPEC["package"]["keys"].items():
        if "default" in spec:
            pkg.setdefault(k, spec["default"])
    # the user's [script] keys are kept; the packed file is always script/main.py
    if keep_script:
        sc["entry"], sc["files"] = "main.py", ["main.py"]
    obj = dict(layout)
    if (doc.get("layout") or {}).get("pages"):
        raise _fail([f"carter.toml: a one-file project has its tabs in the file; move the page into {rel} or use "
                     "a folder project"])
    project = Project(root=root, toml=doc, layout=obj, layout_bytes=_layout_json(obj))
    project.toml_text = text  # type: ignore[attr-defined]
    project.single = os.path.splitext(rel)[0]  # type: ignore[attr-defined]
    project.hosts = list(hosts)  # type: ignore[attr-defined]
    if "script" in extra and not logic:
        project.note("warn", "carter.toml", f"carter.toml's [script] is ignored: nothing in {rel} needs layout logic")
    project.logic = {"needs_logic": logic, "handlers": list(meta["handlers"]),       # type: ignore[attr-defined]
                     "controls": {cid: {"runs": v["runs"], "why": v["why"]} for cid, v in plan.items()}}
    project.kept = dict(meta["kept"])  # type: ignore[attr-defined]
    for cid, why in meta["plan_errors"]:
        project.note("error", "layout:" + cid, why)
    if text:
        # a carter.toml beside the file adds package matters: gather the folder as a project would
        if keep_script:
            doc["script"] = dict(sc, entry=rel, files=[rel])
        _collect(project)
        if keep_script:
            doc["script"] = sc
            project.files["script"] = [("script/main.py", _read(root, rel))] + [
                (p, b) for p, b in project.files.get("script", []) if p != "script/" + rel]
    else:
        project.files["assets"], project.files["history"] = [], []
    for msg in loose:
        if not meta["hosts"]:
            project.note("error", rel, msg)
    if keep_script:
        if not text:
            project.files["script"] = [("script/main.py", source.encode("utf-8"))]
        _script_connection(project)
    else:
        project.files.pop("script", None)
    if text:
        _build_data(project)
    # the Python is always kept; what it was built against is recorded beside it
    folder, extras = ("script", []) if keep_script else ("source", [("source/main.py", source.encode("utf-8"))])
    extras += [(folder + "/file.json", _json_bytes({"name": rel, "toml": text or None})),
               (folder + "/layout.sha256", (_bundle.sha256(project.layout_bytes) + "\n").encode()),
               (folder + "/kept.json", _json_bytes(project.kept))]
    project.files[folder] = [(p, b) for p, b in project.files.get(folder, []) if p not in dict(extras)] + extras
    return project


def _json_bytes(obj) -> bytes:
    return (json.dumps(obj, indent=2) + "\n").encode()


def layout_of(path, sandbox: str | None = None) -> dict:
    """The layout a build of ``path`` (a ``.py`` file or a project folder) would pack, without
    writing a file."""
    return load(path, sandbox=sandbox).layout


def load(path, sandbox: str | None = None) -> Project:
    """Read a project folder (or its carter.toml, or one ``.py`` file): type-check the file, resolve the layout,
    gather the files. ``sandbox`` says where the project's Python runs: ``"engine"`` (the phone engine: safe for
    a file from anyone), ``"python"`` (this computer's Python, with your rights: only files you trust), or None:
    ``CARTERKIT_SANDBOX`` if set, else the engine when one is found, else Python."""
    if _is_py_file(path):
        return _load_file(path, sandbox)
    root, tp = _toml_path(path)
    if not os.path.isfile(tp):
        raise ProjectError(f"{tp}: no carter.toml here")
    try:
        text = _read(os.path.dirname(tp), os.path.basename(tp)).decode("utf-8")
    except UnicodeDecodeError:
        raise ProjectError("carter.toml: not UTF-8 text")
    doc = _parse_toml(text)
    problems = toml_problems(doc)
    if problems:
        raise _fail(problems)
    from .phone import standard_names
    clash = standard_names(root)
    if clash:                       # said before anything runs: the real module would be the one imported
        raise _fail([f"{n}: {n} has the same name as a standard module; rename it" for n in clash])
    toml = {k: dict(v) if isinstance(v, dict) else v for k, v in doc.items()}
    pkg = toml["package"]
    for k, spec in SPEC["package"]["keys"].items():
        if "default" in spec:
            pkg.setdefault(k, spec["default"])
    layout, raw = _resolve_layout(root, toml, sandbox)
    project = Project(root=root, toml=toml, layout=layout, layout_bytes=raw)
    project.toml_text = text  # type: ignore[attr-defined]
    _collect(project)
    _script_connection(project)
    _build_data(project)
    return project


def _script_connection(project: Project) -> None:
    """A layout with a packaged script is driven by that script: its connection names the script."""
    if not project.files.get("script"):
        return
    from .script import APP_URL, app_connection
    conn = project.layout.get("connection")
    if conn is None:
        project.layout = dict(project.layout, connection=app_connection())
        project.layout_bytes = _layout_json(project.layout)
    elif not (isinstance(conn, dict) and conn.get("url") == APP_URL):
        project.note("warn", "layout.connection", "the layout has its own connection, so the app dials that and "
                     "does not run the packaged script; remove the connection to have the script drive it")


#: When the app may run a script whose layout is not open (``[script] wake``). ``refresh``: now and
#: then in the background, when the phone decides it is a good moment, for a few seconds.
#: ``daily``: the same, at most once a day. ``push``: when the layout's hub or the relay sends the
#: phone a silent push for this layout. ``places``: when the phone arrives at or leaves one of the
#: places the layout watches (its ``background`` block, ``location.places``).
WAKE = ("refresh", "daily", "push", "places")


def script_data(project) -> dict:
    """The files the script can read with ``hub.files``: what ``[script] files`` picks, minus the
    Python. Keyed by the path the script uses (the path in the project folder)."""
    if not isinstance(project, Project):
        project = load(project)
    return {rel[len("script/"):]: blob for rel, blob in project.files.get("script", []) if not rel.endswith(".py")}


def default_output(project) -> str:
    """dist/<id>-<version>.carter under the project dir. `project` is a Project or a path."""
    if not isinstance(project, Project):
        project = load(project)
    pkg = project.toml["package"]
    if getattr(project, "single", None):
        return os.path.join(project.root, project.single + ".carter")
    return os.path.join(project.root, "dist", f"{pkg['id']}-{pkg['version']}.carter")


# -- names: snake_case <-> camelCase ---------------------------------------------------------------------------------

def _camel(k: str) -> str:
    head, *rest = k.split("_")
    return head + "".join(w.capitalize() for w in rest)


def _all_keys() -> set[str]:
    out: set[str] = set()

    def walk(keys: dict) -> None:
        out.update(keys)
        for spec in keys.values():
            if isinstance(spec["type"], dict) and "array" in spec["type"]:
                walk(spec["type"]["array"])
    for sec in SPEC.values():
        walk(sec["keys"])
    return out


_SNAKE = {_camel(k): k for k in _all_keys() if _camel(k) != k}


def _camel_table(t: dict) -> dict:
    return {_camel(k): v for k, v in t.items()}


def _snake_table(t: dict) -> dict:
    return {_SNAKE.get(k, k): v for k, v in t.items()}


def control_types(layout: dict) -> list[str]:
    """Sorted control types: every dict with a str "type" under each tab's "children"."""
    found: set[str] = set()

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            if isinstance(o.get("type"), str):
                found.add(o["type"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for tab in layout.get("tabs") or []:
        if isinstance(tab, dict):
            walk(tab.get("children"))
    return sorted(found)


def control_ids(layout: dict) -> set[str]:
    found: set[str] = set()

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            if isinstance(o.get("id"), str):
                found.add(o["id"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for tab in layout.get("tabs") or []:
        if isinstance(tab, dict):
            walk(tab.get("children"))
    return found


def _project_block(project: Project) -> dict:
    toml = project.toml
    block: dict = {"format": 1, "kind": toml["package"]["kind"]}
    sc = toml.get("script")
    entry = (sc or {}).get("entry") or ("main.py" if any(p == "script/main.py" for p, _ in project.files.get("script", []))
                                         else None)
    script = dict(sc or {})
    if entry:
        script["entry"] = entry
    if script:
        block["script"] = _camel_table(script)
    for name in ("connections", "keys"):
        if toml.get(name):
            block[name] = {n: _camel_table(t) for n, t in sorted(toml[name].items())}
    if (toml.get("setup") or {}).get("questions"):
        block["setup"] = {"questions": [_camel_table(q) for q in toml["setup"]["questions"]]}
    if (toml.get("glance") or {}).get("presets"):
        block["glance"] = {"presets": [_camel_table(p) for p in toml["glance"]["presets"]]}
    for name in ("gallery", "privacy", "locales", "update"):
        if toml.get(name):
            block[name] = _camel_table(toml[name])
    for name in ("assets", "examples", "data", "demo"):
        sec = {k: v for k, v in (toml.get(name) or {}).items() if k in ("for", "default")}
        if sec:
            block[name] = sec
    return block


# -- the archive -----------------------------------------------------------------------------------------------------

SECTIONS = ("script", "source", "examples", "locales", "server", "demo", "gallery")


def _json_entry(project: Project, name: str) -> Any:
    for p, b in project.files.get("root", []):
        if p == name:
            if name.endswith(".png"):
                return b
            return _parse_obj(b, name)
    return None


def _assemble(project: Project) -> dict:
    """The keyword arguments of bundle.write_bundle for this project."""
    import carterkit
    toml, layout = project.toml, project.layout
    pkg = toml["package"]
    requires: dict = {"controls": control_types(layout)}
    feats = (layout.get("requires") or {}).get("features") if isinstance(layout.get("requires"), dict) else None
    if isinstance(feats, list) and all(isinstance(f, str) for f in feats):
        requires["features"] = feats
    info = {"id": pkg["id"], "revision": pkg["revision"], "title": pkg["name"], "subtitle": pkg.get("subtitle"),
            "version": pkg["version"], "author": {"name": pkg["author"]} if pkg.get("author") else None,
            "licence": pkg.get("licence"), "created": pkg.get("created"), "updated": pkg.get("updated"),
            "provenance": {"tool": "carterkit " + carterkit.__version__}, "requires": requires}
    app = {k: v for k, v in (("minimum", pkg.get("min_app")), ("designedFor", pkg.get("designed_for"))) if v}
    sections = {}
    for name in SECTIONS:
        entries = dict(project.files.get(name) or [])
        if entries:
            sections[name] = {"version": 1, "entries": entries}
            if name == "script" and project.section("script").get("required"):
                sections[name]["required"] = True
    data = project.files.get("data")
    return dict(layout=project.layout_bytes, bundle={k: v for k, v in info.items() if v is not None},
                app=app or None, keyart=project.keyart, info=_json_entry(project, "info.json"),
                info_generated=_json_entry(project, "info.generated.json"),
                preview=_json_entry(project, "preview.png"), data=data[0][1] if data else None,
                assets=project.files.get("assets") or [], history=project.files.get("history") or [],
                sections=sections, extra={"project": _project_block(project)})


SECRET_PATTERNS = [
    ("AWS access key", r"AKIA[0-9A-Z]{16}"), ("GitHub token", r"gh[pousr]_[A-Za-z0-9]{30,}"),
    ("GitHub fine-grained token", r"github_pat_\w{30,}"), ("Slack token", r"xox[abposr]-[A-Za-z0-9-]{10,}"),
    ("private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("API secret key", r"(?<![A-Za-z0-9_])sk-[A-Za-z0-9_-]{20,}"),
    ("Google API key", r"AIza[0-9A-Za-z_-]{35}"), ("Stripe live key", r"sk_live_[0-9a-zA-Z]{20,}"),
    ("JSON web token", r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
]
_SECRET_RES = [(n, re.compile(p)) for n, p in SECRET_PATTERNS]


def _host(s: str) -> str:
    from urllib.parse import urlparse
    s = s.strip()
    if "://" in s:
        return (urlparse(s).hostname or "").lower()
    return s.split("/")[0].rsplit("@", 1)[-1].split(":")[0].lower()


def _shown_host(h: str) -> str:
    """A host name to print: only a plain short host name, never anything that could be a pasted value."""
    h = _host(h)
    return f"'{h}'" if re.fullmatch(r"[a-z0-9.-]{1,80}", h) and not any(rx.search(h) for _, rx in _SECRET_RES) else "(hidden)"


def _split_problem(p: str) -> tuple[str, str]:
    where, _, detail = p.partition(": ")
    return (where, detail) if detail else ("carter.toml", p)


def _add(out: list, severity: str, where: str, detail: str, **extra) -> None:
    out.append({"severity": severity, "where": where, "detail": detail, **extra})


def _check_semantics(project: Project, out: list) -> None:
    toml = project.toml
    conns, keys = toml.get("connections") or {}, toml.get("keys") or {}
    ids = control_ids(project.layout)
    if "." not in toml["package"]["id"] and not getattr(project, "single", False):
        _add(out, "warn", "package.id", "a reverse-DNS id (net.example.my-layout) avoids clashes")
    for n, c in sorted(conns.items()):
        for k in c.get("keys") or []:
            if k not in keys:
                _add(out, "error", f"connections.{n}.keys", "a key name that is not declared in [keys]")
    for n, k in sorted(keys.items()):
        if k.get("connection") and k["connection"] not in conns:
            _add(out, "error", f"keys.{n}.connection", "the connection is not declared in [connections]")
    for i, q in enumerate((toml.get("setup") or {}).get("questions") or []):
        w, fills = f"setup.questions[{i}]", q["fills"]
        m = re.match(r"^connections\.([^.]+)\.address$", fills)
        k = re.match(r"^keys\.([^.]+)$", fills)
        c = re.match(r"^layout:([^.]+)\.(.+)$", fills)
        if m:
            ok = m.group(1) in conns
        elif k:
            ok = k.group(1) in keys
        elif c:
            ok = c.group(1) in ids
        else:
            _add(out, "error", w + ".fills", "fills is not connections.<n>.address, keys.<n> or layout:<id>.<field>")
            continue
        if not ok:
            _add(out, "error", w + ".fills", "fills names something that does not exist")
        if (q["kind"] == "key" or k) and "default" in q:
            _add(out, "error", w + ".default", "a question that fills a key has no default (the app asks at install)")
        if q["kind"] == "key" and not k:
            _add(out, "error", w + ".fills", "a key question fills keys.<n>")
        if q["kind"] == "choice" and not q.get("options"):
            _add(out, "warn", w + ".options", "a choice question lists its options")
    for name in ("assets", "examples", "demo"):
        for f, cid in sorted((toml.get(name) or {}).get("for", {}).items()):
            if cid not in ids:
                _add(out, "warn", f"{name}.for.{f}", "no control with that id in the layout")
    cover = (toml.get("gallery") or {}).get("cover")
    if cover and not os.path.isfile(os.path.join(project.root, "keyart", cover.removeprefix("keyart/"))):
        _add(out, "error", "gallery.cover", "the cover is not a file in keyart/")
    # script: only modules the app's engine has, or the package's own files
    scripts = {rel[len("script/"):]: blob for rel, blob in project.files.get("script", []) if rel.endswith(".py")}
    from .outside import MAX_FILE
    for rel, blob in sorted(script_data(project).items()):      # what the script reads with hub.files
        if len(blob) > MAX_FILE:
            _add(out, "error", rel, f"a file for the script can be at most {MAX_FILE // 1024} KB")
        else:
            try:
                blob.decode("utf-8")
            except UnicodeDecodeError:
                _add(out, "error", rel, "a file for the script must be text (UTF-8); pictures belong in assets/")
    if scripts:
        from .phone import DECORATOR, DECORATOR_TEXT, import_problems, logic_problems
        own = {rel.split("/")[0].removesuffix(".py") for rel in scripts}
        for rel, blob in sorted(scripts.items()):
            others = "\n".join(b.decode("utf-8", "replace") for r, b in sorted(scripts.items()) if r != rel)
            for line, text in logic_problems(blob.decode("utf-8", "replace"), rel, project.layout, others):
                _add(out, "error", f"script:{rel}", f"line {line}: {text}")
            for line, mod in import_problems(blob.decode("utf-8", "replace"), rel, own):
                if mod is None:
                    _add(out, "error", f"script:{rel}", f"line {line}: does not parse as Python")
                elif mod == DECORATOR:
                    _add(out, "error", f"script:{rel}", f"line {line}: {DECORATOR_TEXT}")
                elif mod in ("__import__", "exec", "eval", "compile"):
                    _add(out, "error", f"script:{rel}", f"line {line}: {mod} is not available to a package script")
                elif mod.startswith("carterkit."):
                    _add(out, "error", f"script:{rel}", f"line {line}: {mod} runs on a computer only; "
                         "a package script cannot use it")
                else:
                    _add(out, "error", f"script:{rel}", f"line {line}: imports '{mod}', which the app's "
                         "engine does not have (carterkit, asyncio, json, math, random, re, time and "
                         "the script's own files are available)")
    # privacy
    for when in (toml.get("script") or {}).get("wake") or []:
        if when not in WAKE:
            _add(out, "error", "script.wake", f"'{when}' is not a time a script can wake; use one of {list(WAKE)}")
    fetch = sorted(set((toml.get("script") or {}).get("fetch_hosts") or []) | set(getattr(project, "hosts", [])))
    addrs = [(n, c["address"]) for n, c in sorted(conns.items()) if c.get("address")]
    if "privacy" in toml:
        sends = set()
        for entry in toml["privacy"].get("sends") or []:
            sends.add(_host(entry))         # a bare host, or a sentence that names it: "Your city goes to x.com"
            sends |= {h.lower().rstrip(".") for h in re.findall(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\.?", entry)}
        for h in fetch:
            if _host(h) not in sends:
                if toml.get("script"):
                    _add(out, "error", "privacy.sends", f"script.fetch_hosts {_shown_host(h)} is not listed in [privacy].sends")
                else:
                    _add(out, "error", "privacy.sends", f"the host {_shown_host(h)} of a web source the app reads is "
                         "not listed in [privacy].sends")
        for n, a in addrs:
            if _host(a) not in sends:
                _add(out, "error", "privacy.sends", f"connections.{n}.address host {_shown_host(_host(a))} is not listed")
    elif fetch or any(c.get("type") == "http" for c in conns.values()):
        if toml.get("script") or not fetch:
            _add(out, "warn", "privacy", "the script fetches from the web or a connection uses http: add a [privacy] section")
        else:
            _add(out, "warn", "privacy", "the app reads a web source from the web: add a [privacy] section naming its host")


def _check_renames(project: Project, out: list) -> None:
    """A kept control's id comes from its label, so a new label is a new field and the kept value is
    left behind; a control that moves between the app and layout logic keeps its count in another
    place. The last build beside the file says which kept fields there were and who kept them."""
    kept = getattr(project, "kept", None)
    if kept is None or not getattr(project, "single", None):
        return
    try:
        with zipfile.ZipFile(default_output(project)) as z:
            name = next(n for n in z.namelist() if n.endswith("/kept.json") and n.split("/")[0] in ("script", "source"))
            old = json.loads(z.read(name))
    except (OSError, StopIteration, KeyError, ValueError, zipfile.BadZipFile):
        return
    ids = control_ids(project.layout)
    controls = (getattr(project, "logic", None) or {}).get("controls", {})
    for cid, rec in sorted(old.items()):
        label = rec.get("label") if isinstance(rec, dict) else rec
        was = rec.get("runs") if isinstance(rec, dict) else None
        if not isinstance(label, str):
            continue
        where = "layout:" + cid
        if cid in kept:
            now = kept[cid]["runs"]
            changed = _kept_change(rec, kept[cid]) if was == now == "app" else None
            if changed is not None:
                _add(out, "warn", where, f"'{label}' {changed[0]}; the app refuses a changed field type: every kept "
                     f"value in this layout would stop; {changed[1]}")
            if was in ("app", "logic") and was != now:
                if now == "logic":
                    why = controls.get(cid, {}).get("why") or "layout logic uses it"
                    msg = (f"'{label}' is now kept by layout logic, because {why}; its value starts again from its "
                           "starting value; the value the app kept stays behind")
                else:
                    msg = (f"'{label}' is now kept by the app; its value starts again from its starting value; "
                           "the value layout logic kept stays behind")
                _add(out, "warn", where, msg)
        elif cid in ids:
            _add(out, "warn", where, f"'{label}' is no longer kept (keep=True is gone), so its value starts again "
                 "from its starting value")
        else:
            _add(out, "warn", where, f"the kept value of '{label}' would start again, because its id '{cid}' is "
                 f"not in the layout now; if you renamed it, give the control id=\"{cid}\" to keep it")


_KIND_WORDS = {"number": "a number", "string": "text", "bool": "on or off", "json": "a list or table"}


def _kept_change(old: dict, new: dict) -> tuple[str, str] | None:
    """What changed in how the app keeps a control since the last build (its field type, or daily or not),
    and the fix, or None. A record from before field types were recorded says nothing."""
    if "type" not in old or "daily" not in old:
        return None
    if bool(old["daily"]) != bool(new["daily"]):
        if new["daily"]:
            return "is now daily=True, so the app keeps it as a daily count instead of a plain value", "drop daily=True"
        return "is no longer daily=True, so the app keeps it as a plain value instead of a daily count", \
            "put daily=True back"
    if old["type"] != new["type"]:
        return (f"was kept by the app as {_KIND_WORDS.get(old['type'], old['type'])} and is now "
                f"{_KIND_WORDS.get(new['type'], new['type'])}",
                "give it a starting value of the same kind as before")
    return None


def _check_daily(project: Project, out: list) -> None:
    """Each daily count the app keeps writes one row per press, up to the app's limit."""
    from .smart_does import DAILY_LOG_ROWS
    for cid, rec in sorted((getattr(project, "kept", None) or {}).items()):
        if rec.get("daily") and rec.get("runs") == "app":
            _add(out, "info", "layout:" + cid, f"{rec['label']} keeps one row per press; after {DAILY_LOG_ROWS:,} rows "
                 "new presses are refused, and there is no clean-up in this version")


def logic_report(path, sandbox: str | None = None) -> dict:
    """Where each control runs: ``{"needs_logic": bool, "handlers": [names], "controls": {id: {"runs":
    "app" | "logic", "why": text}}}``. A file that builds no Layout is a ProjectError."""
    project = load(path, sandbox=sandbox)
    got = getattr(project, "logic", None)
    if got is None:
        raise ProjectError(f"{path}: not a file that builds a Layout, so nothing says where it runs")
    return {"needs_logic": got["needs_logic"], "handlers": list(got["handlers"]),
            "controls": {k: dict(v) for k, v in got["controls"].items()}}


def needs_logic(path, sandbox: str | None = None) -> bool:
    """Does anything in this file need layout logic on the phone? False: every control runs in the app by itself."""
    return logic_report(path, sandbox=sandbox)["needs_logic"]


def _check_demo(project: Project, out: list) -> None:
    from . import drive
    for path, blob in project.files.get("demo", []):
        if not path.endswith(".json"):
            continue
        try:
            problems, warnings = drive.check(json.loads(blob), project.layout)
        except ValueError as e:
            problems, warnings = [f"not JSON ({e})"], []
        for p in problems:
            _add(out, "error", path, p)
        for w in warnings:
            _add(out, "warn", path, w)


# Sample values (Carter, 2026-12-02): a project only becomes a .carter when every control that shows data has
# something to show before data. The app shows a layout's `sampleValues` entry on a control with nothing of its own
# until the first real value (CAR-TER App/AppState+SampleValues.swift, layout-config.md "Sample values").
_DATA_TYPES = frozenset({
    "list", "cardList", "chart", "sparkline", "statTile", "gauge", "progressRing", "logConsole", "map", "keyValue",
    "heatmap", "pieChart", "radar", "boxPlot", "gantt", "treemap", "chord", "statusLight",
    "table", "timeline", "calendar", "leaderboard"})
from .bind import INPUT_TYPES as _INPUT_TYPES
_SEED_ONLY = frozenset({"logConsole", "sparkline"})   # no display cell holds a sample of these shapes
_VALUE_KEYS = frozenset({"defaultValue", "value", "rows", "sync", "action", "sampleValues"})   # data, not controls


def _shown_controls(layout: dict) -> list[dict]:
    """Every tab, and every dict with an id under a tab, without walking into values, bindings or actions."""
    found: list[dict] = []

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            if isinstance(o.get("id"), str) and o["id"]:
                found.append(o)
            for k, v in o.items():
                if k not in _VALUE_KEYS:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk([t for t in layout.get("tabs") or [] if isinstance(t, dict)])
    return found


def _shows(v) -> bool:
    """Does a seed or a sample show something? `[]`, `{}` and `""` show nothing."""
    return v is not None and v != "" and v != [] and v != {}


def _check_samples(layout: dict, out: list) -> None:
    samples = layout.get("sampleValues") if isinstance(layout.get("sampleValues"), dict) else {}
    controls = _shown_controls(layout)
    for c in controls:
        cid, typ = c["id"], c.get("type")
        if c.get("dynamic") and not c.get("children"):
            _add(out, "error", f"layout:{cid}", "a dynamic group shows nothing until its first deck arrives: "
                 "give it seed children (the deck replaces them)")
            continue
        listens = isinstance(c.get("sync"), list) and any(
            isinstance(b, dict) and b.get("type") == "listen" for b in c["sync"])
        if not (typ in _DATA_TYPES or (listens and isinstance(typ, str) and typ not in _INPUT_TYPES)):
            continue
        seeded = [f for f in ("defaultValue", "value") if _shows(c.get(f))]
        if seeded and cid in samples:
            _add(out, "warn", f"layout:sampleValues.{cid}", f"never shows: the control's own {seeded[0]} wins "
                 "over a sample; keep one of the two")
        if seeded:
            continue
        if typ == "label" and c.get("text") not in (None, ""):
            continue
        if typ in _SEED_ONLY:
            _add(out, "error", f"layout:{cid}", f"shows data but has nothing to show before data arrives: give the "
                 f"{typ} a defaultValue (a seed); a sampleValues entry does not show on a {typ}")
        elif not _shows(samples.get(cid)):
            _add(out, "error", f"layout:{cid}", "shows data but has nothing to show before data arrives: give it a "
                 "defaultValue (a seed) or a sampleValues entry")
    ids = {c["id"] for c in controls}
    for sid in sorted(set(samples) - ids):
        _add(out, "warn", f"layout:sampleValues.{sid}", "no control with that id in the layout")


def _scan_secrets(project: Project, out: list, toml_text: str, archive: list | None = None) -> None:
    """Every text file that would be packed, and every text entry of the finished archive (carter.json included),
    is searched for secret patterns. A finding names the file and the kind, never the value."""
    texts = [("carter.toml", toml_text.encode())]
    if archive is not None:
        texts += [(p, b) for p, b in archive if p != "mimetype"]
    else:
        texts.append(("layout.json", project.layout_bytes))
        for name in ("root", "history", "data", "script", "source", "examples", "locales", "server", "demo", "gallery"):
            texts += project.files.get(name, [])
    seen = set()
    for path, blob in texts:
        try:
            text = blob.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for kind, rx in _SECRET_RES:
            if rx.search(text) and (path, kind) not in seen:
                seen.add((path, kind))
                _add(out, "error", f"secret:{path}", f"looks like a secret ({kind}); secrets never go in a project "
                     "(declare a [keys.<name>] and the app asks for it at install)")


def _layout_findings(layout: dict, out: list) -> None:
    """The validator's findings for a layout dict, as check findings (one place maps the severities)."""
    import carterkit
    for f in carterkit.validate_layout(layout):
        sev = "error" if f.get("kind") == "embedded_secret" else f.get("severity", "warn")
        _add(out, sev, "layout:" + str(f.get("where", "")), f.get("detail", ""), kind=f.get("kind"))


def _check_hub(path, out: list) -> bool:
    """A single-file hub is the author's own program, so `check` loads it the way `carterkit run` does
    (here, on this computer; a build or a phone run never does) and validates the layout it builds: a typo'd
    field, a file that builds no Layout and an import found nowhere are errors, not a silent pass.
    The old builder (`carterkit.layout.Layout`) is a hub layout too. True when it found an error."""
    path = os.path.abspath(str(path))
    root, rel = os.path.dirname(path), os.path.basename(path)
    try:
        try:
            got = _parse_obj(_run_layout_py(root, rel, as_main=False, meta=True, sandbox="python"), rel)["layout"]
        except ProjectError as e:
            if "a single .py file is a project when it builds" not in str(e):
                raise
            # not a new Layout: the old builder's (it prints its layout), or none at all
            try:
                got = _parse_obj(_run_layout_py(root, rel, as_main=False, sandbox="python"), rel)
            except ProjectError:
                raise ProjectError(f"{rel}: builds no Layout (from carterkit import Layout)")
    except ProjectError as e:
        text = str(e)
        if "ModuleNotFoundError" in text:
            name = text.rsplit("No module named", 1)[-1].strip().strip("'\"")
            text = f"{rel}: no module named {name}; is it spelled right?"
        where, detail = _split_problem(text)
        _add(out, "error", where, detail)
        return True
    _layout_findings(got, out)
    return any(f["severity"] == "error" for f in out)


def _check(path, hub: bool = False, building: bool = False,
           sandbox: str | None = None) -> tuple[list[dict], Project | None]:
    """`hub`: a file that uses what a phone can't is run here, on this computer, to check it (`check --hub`).
    Without it, such a file is never run: the note says how to run it (or, `building`, why it can't be built)."""
    out: list[dict] = []
    try:
        project = load(path, sandbox=sandbox)
    except HubOnly as e:
        if not hub:
            _add(out, "info", e.rel, str(e) if building else hub_check_text(e.rel, e.mod))
        elif not _check_hub(path, out):
            _add(out, "info", e.rel, str(e))
        return out, None
    except ProjectError as e:
        for p in getattr(e, "problems", None) or [str(e)]:
            where, detail = _split_problem(p)
            _add(out, "error", where, detail)
        return out, None
    out.extend(project.notes)
    _layout_findings(project.layout, out)
    _check_semantics(project, out)
    _check_demo(project, out)
    _check_renames(project, out)
    _check_daily(project, out)
    if os.path.isdir(path):        # project folders; one-file sources (the AI connector) are not held to it yet
        _check_samples(project.layout, out)
    archive = None
    try:
        archive = _bundle.read_zip(_assemble_and_write(project))[0]
    except _bundle.BundleError as e:
        _add(out, "error", "bundle", str(e))
    except ProjectError as e:
        where, detail = _split_problem(str(e))
        _add(out, "error", where, detail)
    _scan_secrets(project, out, project.toml_text, archive)  # type: ignore[attr-defined]
    return out, project


def _assemble_and_write(project: Project) -> bytes:
    return _bundle.write_bundle(**_assemble(project))


def check(path, hub: bool = False, sandbox: str | None = None) -> list[dict]:
    """Findings {severity: error|warn|info, where, detail}. Never raises for content problems. A .py file
    that uses what a phone can't (a hub) is run to check it only with ``hub=True``, on this computer's
    Python: only for files you trust. ``sandbox``: where any other Python of the project runs (see `load`)."""
    try:
        return _check(path, hub, sandbox=sandbox)[0]
    except ProjectError as e:
        return [{"severity": "error", "where": "project", "detail": str(e)}]


def check_with_report(path, hub: bool = False, sandbox: str | None = None) -> tuple[list[dict], dict | None]:
    """`check`'s findings and, for a file that builds a Layout, where each control runs: one load of the file."""
    try:
        findings, project = _check(path, hub, sandbox=sandbox)
    except ProjectError as e:
        return [{"severity": "error", "where": "project", "detail": str(e)}], None
    got = getattr(project, "logic", None)
    report = None if got is None else {"needs_logic": got["needs_logic"], "handlers": list(got["handlers"]),
                                       "controls": {k: dict(v) for k, v in got["controls"].items()}}
    return findings, report


def _built(path, sandbox: str | None = None) -> tuple[list[dict], Project, bytes]:
    """Check, refuse on any error finding, assemble: the findings, the project and the archive's bytes."""
    findings, project = _check(path, building=True, sandbox=sandbox)
    errors = [f for f in findings if f["severity"] == "error"]
    if project is None and not errors and findings:
        raise ProjectError(findings[0]["detail"])
    if errors or project is None:
        raise _fail([f"{f['where']}: {f['detail']}" for f in errors])
    return findings, project, _assemble_and_write(project)


def build_bytes(path, sandbox: str | None = None) -> bytes:
    return _built(path, sandbox)[2]


def build(path, out: str | None = None, warnings: list | None = None, sandbox: str | None = None) -> str:
    """Check, refuse on any error finding, write the archive atomically, return its path.
    `warnings`, when given, receives the warning findings. ``sandbox``: see `load`."""
    findings, project, data = _built(path, sandbox)
    if warnings is not None:
        warnings.extend(f for f in findings if f["severity"] == "warn")
    out = os.path.abspath(out or default_output(project))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(out), prefix=".carter-build-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, out)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return out


def _answer(findings: list[dict], project: Project, data: bytes) -> dict:
    """What `build_source` and `build_files` answer. A one-file build knows its handlers, controls and hosts; a
    folder's layout logic is its `run(hub)` files, so it names none and its hosts are carter.toml's."""
    got = getattr(project, "logic", None)
    if got is not None:
        logic = {"needs_logic": got["needs_logic"], "handlers": list(got["handlers"]),
                 "controls": {k: dict(v) for k, v in got["controls"].items()}}
    else:
        logic = {"needs_logic": any(p.endswith(".py") for p, _ in project.files.get("script") or []),
                 "handlers": [], "controls": {}}
    script = project.toml.get("script") or {}
    hosts = getattr(project, "hosts", None)
    return {"package": data, "layout": project.layout, "logic": logic,
            "hosts": list(hosts) if hosts is not None else sorted(set(script.get("fetch_hosts") or [])),
            "wake": list(script.get("wake") or []),
            "meta": {k: project.toml["package"][k] for k in ("id", "name", "version")},
            "findings": [dict(f) for f in findings]}


def build_source(source: str, *, name: str = "main.py", toml: str | None = None, sandbox: str = "engine") -> dict:
    """Build one Layout file given as text (for a server that builds what it is sent).

    Returns ``{"package": bytes (the unsealed .carter), "layout": dict, "logic": what `logic_report` returns,
    "hosts": [...], "wake": [...], "meta": {"id", "name", "version"}, "findings": [{"severity", "where",
    "detail"}, ...]}``. Raises ProjectError (its ``problems`` lists them) when it does not build: an error
    finding raises, warnings are returned. ``toml`` is the text of a ``carter.toml`` to go beside the file.

    With ``sandbox="engine"`` (the default here) the text is only ever run inside the phone engine, never on
    this computer's Python: no files, no network, a memory and a step limit. The text is written to a private
    temporary folder, which is removed again."""
    if not (isinstance(name, str) and re.match(r"[A-Za-z_][A-Za-z0-9_]{0,63}\.py\Z", name)):
        raise ProjectError("name: a Python file name such as main.py")
    if not isinstance(source, str) or (toml is not None and not isinstance(toml, str)):
        raise ProjectError("source and toml are text")
    if _sandbox(sandbox)[0] == "engine":
        _need_engine()
    tmp = tempfile.mkdtemp(prefix="carterkit-source-")         # 0700, ours alone
    try:
        with open(os.path.join(tmp, name), "w", encoding="utf-8", newline="") as f:
            f.write(source)
        if toml is not None:
            with open(os.path.join(tmp, "carter.toml"), "w", encoding="utf-8", newline="") as f:
                f.write(toml)
        return _answer(*_built(os.path.join(tmp, name), sandbox))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def build_files(files: dict[str, str | bytes], *, sandbox: str = "engine") -> dict:
    """Build a project folder given as {project path: text or bytes} (carter.toml, layout.json, main.py, other
    modules, data files). Same return shape and errors as build_source (package, layout, logic, hosts, wake,
    meta, findings; ProjectError). Written to a private temp folder, removed again; engine sandbox as there.

    A folder is held to the folder rules (sample values required); the layout logic of a folder is its
    `run(hub)` files, so `logic` names no handlers or controls."""
    if not isinstance(files, dict) or not files:
        raise ProjectError("files: a project folder given as {path: text or bytes}")
    raw: dict[str, bytes] = {}
    for rel, blob in files.items():
        if not isinstance(rel, str):
            raise ProjectError(f"{rel!r}: a project path is text")
        _target_ok(rel, script=True)
        if not isinstance(blob, (str, bytes)):
            raise ProjectError(f"{rel}: text or bytes")
        try:
            raw[rel] = blob.encode("utf-8") if isinstance(blob, str) else blob      # as written, no newline change
        except UnicodeError:
            raise ProjectError(f"{rel}: text that cannot be written as UTF-8") from None
    _clash_free(raw)
    if "carter.toml" not in files:
        raise ProjectError("carter.toml: a folder build starts from its carter.toml")
    if _sandbox(sandbox)[0] == "engine":
        _need_engine()
    tmp = tempfile.mkdtemp(prefix="carterkit-files-")          # 0700, ours alone
    try:
        for rel, blob in raw.items():
            target = os.path.join(tmp, *rel.split("/"))
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as f:
                    f.write(blob)
            except OSError as e:
                raise ProjectError(f"{rel}: cannot be written ({e.strerror})") from None   # names no temp folder
        return _answer(*_built(tmp, sandbox))          # findings and errors name project paths, never tmp
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# -- to_toml ---------------------------------------------------------------------------------------------------------

_ESCAPES = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}


def _tstr(v: str) -> str:
    """A TOML basic string: every control character (and DEL) escaped; a lone surrogate cannot be written."""
    out = ['"']
    for ch in v:
        o = ord(ch)
        if 0xD800 <= o <= 0xDFFF:
            raise ProjectError("carter.toml cannot hold text with a lone surrogate")
        out.append(_ESCAPES.get(ch) or (f"\\u{o:04X}" if o < 0x20 or o == 0x7F else ch))
    out.append('"')
    return "".join(out)


def _tkey(k: str) -> str:
    return k if re.fullmatch(r"[A-Za-z0-9_-]+", k) else _tstr(k)


def _tval(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return _tstr(v)
    if isinstance(v, list):
        return "[" + ", ".join(_tval(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{_tkey(k)} = {_tval(x)}" for k, x in v.items()) + "}"
    raise ProjectError(f"carter.toml cannot hold {type(v).__name__}")


def _is_aot(v: Any) -> bool:
    return isinstance(v, list) and bool(v) and all(isinstance(x, dict) for x in v)


def _emit(path: list[str], table: dict, out: list[str], array: bool = False) -> None:
    scalars = {k: v for k, v in table.items() if not isinstance(v, dict) and not _is_aot(v)}
    subs = {k: v for k, v in table.items() if isinstance(v, dict)}
    arrays = {k: v for k, v in table.items() if _is_aot(v)}
    if path and (array or scalars or not (subs or arrays)):
        if out and out[-1] != "":
            out.append("")
        name = ".".join(_tkey(p) for p in path)
        out.append(f"[[{name}]]" if array else f"[{name}]")
    for k, v in scalars.items():
        out.append(f"{_tkey(k)} = {_tval(v)}")
    for k, v in subs.items():
        _emit(path + [k], v, out)
    for k, rows in arrays.items():
        for row in rows:
            _emit(path + [k], row, out, array=True)


def to_toml(doc: dict) -> str:
    """A minimal TOML writer for carter.toml: tables, arrays of tables, scalars and lists."""
    out: list[str] = []
    _emit([], doc, out)
    return "\n".join(out) + "\n"


# -- unpack ----------------------------------------------------------------------------------------------------------

def _toml_from_manifest(m: dict) -> dict:
    b, app, proj = m.get("bundle") or {}, m.get("app") or {}, dict(m.get("project") or {})
    pkg = {"id": b.get("id") or m.get("layoutId") or "unpacked", "name": b.get("title") or m.get("layoutName") or "Unpacked",
           "version": b.get("version") or str(b.get("revision", 1)), "revision": b.get("revision", 1),
           "kind": proj.get("kind", "layout"), "subtitle": b.get("subtitle"),
           "author": (b.get("author") or {}).get("name"), "licence": b.get("licence"),
           "min_app": app.get("minimum"), "designed_for": app.get("designedFor"),
           "created": b.get("created"), "updated": b.get("updated")}
    doc: dict = {"package": {k: v for k, v in pkg.items() if v is not None}}
    if proj.get("script"):
        doc["script"] = _snake_table(proj["script"])
    for name in ("connections", "keys"):
        if proj.get(name):
            doc[name] = {n: _snake_table(t) for n, t in proj[name].items()}
    if proj.get("setup"):
        doc["setup"] = {"questions": [_snake_table(q) for q in proj["setup"].get("questions", [])]}
    if proj.get("glance"):
        doc["glance"] = {"presets": [_snake_table(p) for p in proj["glance"].get("presets", [])]}
    for name in ("gallery", "privacy", "locales", "update"):
        if proj.get(name):
            doc[name] = _snake_table(proj[name])
    for name in ("assets", "examples", "data", "demo"):
        if proj.get(name):
            doc[name] = dict(proj[name])
    return doc


_ROOT_FILES = ("carter.toml", "layout.json", "README.md", "info.json", "info.generated.json", "preview.png")
_ROOT_DIRS = ("data", "assets", "keyart", "history", "examples", "locales", "server", "demo")
_CAUGHT = (_bundle.BundleError, ValueError, KeyError, TypeError, AttributeError, UnicodeError, RecursionError)


def _target_ok(rel: str, script: bool = False) -> None:
    parts = rel.split("/")
    if not _bundle.is_safe_name(rel) or any(p.startswith(".") for p in parts):
        raise ProjectError(f"entry '{rel}' would leave the project folder or be hidden")
    if not (script or rel in _ROOT_FILES or (len(parts) > 1 and parts[0] in _ROOT_DIRS)):
        raise ProjectError(f"entry '{rel}' is not a place a project keeps files")


def _clash_free(paths) -> None:
    """Refuse a path that is a file and also the folder of another."""
    paths = list(paths)
    names = set(paths)
    for target in paths:
        parts = target.split("/")
        for i in range(1, len(parts)):
            if "/".join(parts[:i]) in names:
                raise ProjectError(f"'{'/'.join(parts[:i])}' is both a file and a folder")


def _one_file(b: dict) -> tuple[str, dict] | None:
    """`(folder, record)` of a package one .py file built: the record `file.json` (name of the file, the
    carter.toml text beside it) with main.py and layout.sha256 next to it, in script/ or source/."""
    for folder in ("source", "script"):
        entries = (b["sections"].get(folder) or {}).get("entries") or {}
        raw = entries.get(f"{folder}/file.json")
        if raw is None or f"{folder}/main.py" not in entries or f"{folder}/layout.sha256" not in entries:
            continue
        try:
            rec = json.loads(raw)
        except ValueError:
            continue
        if (isinstance(rec, dict) and set(rec) == {"name", "toml"} and isinstance(rec["name"], str)
                and rec["name"].endswith(".py") and (rec["toml"] is None or isinstance(rec["toml"], str))):
            return folder, rec
    return None


def _not_built(blob: bytes, rel: str, own=()) -> str | None:
    """Why no build packs this Python file (it breaks the script rules), or None: a file that says so is a
    stranger's, so unpack sets it aside instead of writing it where `check` or `run` would load it."""
    from .phone import DECORATOR, import_problems
    bad = import_problems(blob.decode("utf-8", "replace"), rel, own)
    if not bad:
        return None
    mod = bad[0][1]
    return ("does not parse as Python" if mod is None else
            "uses a decorator the phone's Python can't read" if mod == DECORATOR else f"uses {mod}")


def _set_aside_text(rel: str, why: str) -> str:
    return (f"{rel} {why}, which a built package never has, so it is kept as {rel}.txt and was not run; "
            "look at it before you use it")


def _toml_not_built(text: str | None) -> str | None:
    """Why no one-file build records this carter.toml (it names the layout or the package's identity, which
    come from the file), or None."""
    if text is None:
        return None
    try:
        doc = _parse_toml(text)
    except ProjectError:
        return None                         # said by the toml check below, as for any archive
    if doc.get("layout"):
        return "has a [layout] table"
    if set(doc.get("package") or {}) & {"id", "name", "version"}:
        return "sets [package] id, name or version"
    return None


def _without_script_connection(layout_bytes: bytes) -> bytes:
    """The layout without the in-app script connection: the folder it unpacks to has no script to dial."""
    from .script import APP_URL
    try:
        doc = json.loads(layout_bytes)
    except ValueError:
        return layout_bytes
    conn = doc.get("connection") if isinstance(doc, dict) else None
    if isinstance(conn, dict) and conn.get("url") == APP_URL:
        del doc["connection"]
        return _layout_json(doc)
    return layout_bytes


#: Files Python would run or import. Unpack writes them as <name>.txt unless the person trusts the package.
PYTHON_SUFFIXES = (".py", ".pyc", ".pyo", ".pyw", ".pyd", ".so", ".pyz")
UNTRUSTED_TEXT = ("the Python in this package was set aside as .txt (counter.py → counter.py.txt); read it, then "
                  "drop the .txt to build or check it — or unpack with --trust if you made this package")


def _unpack_files(b: dict, warnings: list | None = None, trust: bool = False) -> tuple[dict, list, str | None]:
    """Every file of the project folder (target -> bytes), the skipped section names and how the package
    came back: "file" (one .py, as it was built), "edited" (its layout was changed since: a folder project)
    or None (a folder project). Refuses clashes. Without `trust`, every Python file (and, in a one-file
    package, anything else in script/ that is not a record of the build) is written as <name>.txt."""
    files: dict[str, bytes] = {}
    aside: list[str] = []

    def put(target: str, blob: bytes, script: bool = False, untrusted: bool = False) -> None:
        if not trust and (untrusted or target.lower().endswith(PYTHON_SUFFIXES)):
            target += ".txt"                 # someone else's Python: nothing writes it where it would run
            aside.append(target)
        _target_ok(target, script)
        if target in files:
            raise ProjectError(f"two entries unpack to '{target}'")
        files[target] = blob

    mode = None
    one = _one_file(b)
    skip: tuple = ()
    if one is not None:
        folder, rec = one
        entries = b["sections"][folder]["entries"]
        name = rec["name"]
        if "/" in name or "\\" in name:
            raise ProjectError(f"the package records its file as '{name}', which is not a plain file name")
        skip = (folder, ("main.py", "file.json", "layout.sha256", "kept.json"))
        recorded = entries[f"{folder}/layout.sha256"].decode("utf-8", "replace").strip()
        why = _not_built(entries[f"{folder}/main.py"], name)
        if why is not None or recorded != _bundle.sha256(b["layout"]):
            # a file no build packs (a stranger's code), or the layout was edited after the Python was built:
            # the Python is no longer a layout source, and it is not written where anything would run it
            put(name + ".txt", entries[f"{folder}/main.py"], True)
            if warnings is not None:
                warnings.append(_set_aside_text(name, why) if why is not None else
                                "the layout was changed after its Python was built; the Python is kept as "
                                f"{name}.txt for reference")
            put("layout.json", _without_script_connection(b["layout"]))
            b = dict(b, sections={k: v for k, v in b["sections"].items() if k not in ("script", "source")})
            mode = "edited"
        else:
            put(name, entries[f"{folder}/main.py"], True)
            toml_why = _toml_not_built(rec["toml"])
            if toml_why is not None:
                put("carter.toml.txt", rec["toml"].encode("utf-8"), True)
                if warnings is not None:
                    warnings.append(f"the carter.toml recorded with {name} {toml_why}, which a build of one file "
                                    "never records, so it is kept as carter.toml.txt and not used")
            elif rec["toml"] is not None:
                put("carter.toml", rec["toml"].encode("utf-8"))
            mode = "file"
    else:
        put("layout.json", b["layout"])
    for path, blob in b["entries"].items():
        top = path.split("/", 1)[0]
        if path in ("info.json", "info.generated.json", "preview.png", "data/collections.json") \
                or (top in ("history", "assets") and "/" in path):
            put(path, blob)
    if b["keyart"]:
        for record, still in b["keyart"]:
            put(record["path"], still)
        put("keyart/keyart.json", (json.dumps([r for r, _ in b["keyart"]], indent=2, ensure_ascii=False)
                                   + "\n").encode())
    skipped = []
    own = {p.split("/")[1].removesuffix(".py") for p in ((b["sections"].get("script") or {}).get("entries") or {})}
    for name, sec in sorted(b["sections"].items()):
        if name not in SECTIONS:
            skipped.append(name)
            continue
        for path, blob in sorted(sec["entries"].items()):
            rel = path[len(name) + 1:]
            if skip and name == skip[0] and rel in skip[1]:
                continue                      # written above, or a record of the build
            if name == "source":
                if warnings is not None:
                    warnings.append("the source/ section is not from a one-file build (it has no file record), so it "
                                    "stays in the archive and is not unpacked")
                break
            if name == "script":
                if rel.startswith(".") or rel in _ROOT_FILES or rel.split("/", 1)[0] in _ROOT_DIRS:
                    raise ProjectError(f"script file '{rel}' would unpack over a project file")
                why = _not_built(blob, rel, own) if mode == "file" and rel.endswith(".py") else None
                if why is not None:
                    put(rel + ".txt", blob, True)
                    if warnings is not None:
                        warnings.append(_set_aside_text(rel, why))
                    continue
                put(rel, blob, True, untrusted=mode == "file")     # a one-file build packs nothing else here
                continue
            elif name == "gallery":
                target = "README.md" if rel == "README.md" else "keyart/" + rel
            else:
                target = path
            put(target, blob)
    _clash_free(files)
    if aside and warnings is not None:
        warnings.append(UNTRUSTED_TEXT)
    return files, skipped, mode


def _unpacked(raw: bytes, warnings: list | None, trust: bool) -> tuple[dict[str, bytes], list[str], str | None]:
    """The project folder a package unpacks to, in memory: its files (carter.toml included), the skipped section
    names and how it came back (`_unpack_files`' mode). Raises what `unpack` catches (`_CAUGHT`)."""
    b = _bundle.read_bundle(raw, known=SECTIONS)   # carterkit understands its own sections, required or not
    files, skipped, mode = _unpack_files(b, warnings, trust)
    doc = _toml_from_manifest(b["manifest"])
    if mode == "file":
        beside = _parse_toml(files["carter.toml"].decode("utf-8")) if "carter.toml" in files else {}
        check_doc = {k: dict(v) if isinstance(v, dict) else v for k, v in beside.items()}
        check_doc["package"] = dict(doc["package"], **check_doc.get("package", {}))    # id, name, version: from the file
    else:
        if mode == "edited":
            doc.pop("script", None)
        check_doc = doc
        files["carter.toml"] = to_toml(doc).encode()
    problems = toml_problems(check_doc)
    if problems:
        raise ProjectError("the archive's project fields make no valid carter.toml: " + "; ".join(problems))
    return files, skipped, mode


def unpack(archive_path, dest, warnings: list | None = None, trust: bool = False) -> tuple[list[str], list[str]]:
    """An archive -> a project folder. `dest` must not exist or be empty. Returns (files written (relative),
    section names skipped because carterkit does not build them). The folder is built beside `dest` and renamed
    into place, so a refusal leaves nothing behind. A package one .py file built comes back as that file
    (its own name) and the carter.toml that stood beside it, exactly as it was. `warnings`, when given,
    receives what the person should know.

    Checking or building a .py file runs it, so without `trust` (the person made this package) every Python
    file comes back as <name>.py.txt: nothing from someone else's package runs until they rename it."""
    with open(archive_path, "rb") as fh:
        raw = fh.read()
    dest = os.path.abspath(str(dest))
    if os.path.exists(dest) and (not os.path.isdir(dest) or os.listdir(dest)):
        raise ProjectError(f"{dest} exists and is not empty")
    try:
        files, skipped, _ = _unpacked(raw, warnings, trust)
    except _CAUGHT as e:
        raise ProjectError(f"{archive_path}: {e}")
    parent = os.path.dirname(dest)
    os.makedirs(parent, exist_ok=True)
    tmp = tempfile.mkdtemp(dir=parent, prefix=".carter-unpack-")
    try:
        mask = os.umask(0)
        os.umask(mask)
        os.chmod(tmp, 0o777 & ~mask)
        for rel in sorted(files):
            target = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(files[rel])
        if os.path.isdir(dest):
            os.rmdir(dest)
        os.rename(tmp, dest)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return sorted(files), skipped

def folder_from_package(package: bytes) -> dict[str, str | bytes]:
    """A built .carter back into the project files build_files takes: carter.toml rebuilt from carter.json
    (package id/name/version/author, [script] entry/fetch_hosts/store/wake/files), layout.json, script/* at the
    project paths the manifest names. ProjectError for a file that is not a package or carries no logic.

    The files are exactly what `unpack(..., trust=True)` writes: text (str) when they read as UTF-8, else bytes.
    A package built from one Layout file is refused (its layout logic is that file, not a folder); sections
    carterkit does not build are left out, as unpack leaves them. The seal and provenance claims are not read."""
    if not isinstance(package, (bytes, bytearray)):
        raise ProjectError("not a package carterkit can read: a package is bytes")
    try:
        one_file = any(n.startswith("source/") for n, _ in _bundle.read_zip(bytes(package))[0])
        files, _, mode = _unpacked(bytes(package), None, trust=True)
        toml = _parse_toml(files["carter.toml"].decode("utf-8")) if mode is None else {}
    except _CAUGHT as e:
        raise ProjectError(f"not a package carterkit can read: {e}") from None
    if mode is not None or one_file:          # source/: the cloud's one-file packages (contract §1)
        raise ProjectError("this package was built from one Layout file; its layout logic is that file, not a "
                           "folder (build it with build_source)")
    script = toml.get("script")
    entry = script.get("entry", "main.py") if isinstance(script, dict) else None
    if not (isinstance(entry, str) and entry.endswith(".py") and entry in files):
        raise ProjectError("this package carries no layout logic")
    out: dict[str, str | bytes] = {}
    for rel, blob in sorted(files.items()):
        try:
            out[rel] = blob.decode("utf-8")
        except UnicodeDecodeError:
            out[rel] = blob
    return out


if __name__ == "__main__":
    print(json.dumps(json_schema(), indent=2))
