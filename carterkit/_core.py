"""The three layers of carterkit, and which module is in which.

* **core**: everything a layout or a package script needs: build a layout, describe its
  logic and data, check it, drive its controls. It runs on a computer (CPython) and inside
  the CAR-TER app (MicroPython), from the same files.
* **host**: serving a layout from a computer to a phone: the hub, the relay, the direct
  link, encryption. Computer only.
* **tools**: the command line and what it calls: project folders and `.carter` files,
  starters, code generation, tutorials. Computer only.

A layer uses the layers above it in this list and never the ones below: core knows nothing
of host or tools (it reaches the hub only when asked to serve, inside a function), and host
knows nothing of tools. ``tests/test_core_boundary.py`` enforces this and that every module
is in exactly one layer, so a new module has to say where it belongs.

Rules for a core module, enforced by ``tests/test_core_boundary.py``:

* at import time it loads only other core modules, modules the phone engine has, and the
  stand-ins in ``carterkit/_phone/``;
* it avoids the forms listed in ``scripts/phone_compat.py`` (``{**a}``, ``[*a]``, regex
  flags, ...); ``carterkit._compat`` has the replacements;
* it reads the control vocabulary through ``carterkit._resources``, never from a file;
* a ``@dataclass`` names its fields in ``_fields_``.
"""

#: Loads and runs on the phone engine today (``tests/test_phone_engine.py`` proves it).
CORE = (
    "_compat", "_resources", "typed", "controls", "bind", "conditions", "forms", "sections",
    "grid", "derive", "local", "local_compute", "localdata", "contract", "links",
    "secrets_lint", "notifications", "glance", "palette", "buffer", "canonical", "patch",
    "validate", "layout", "dynamic", "peer_caps", "hubcore",
    "peers", "script", "background", "sensor_table", "sensors",
    "smart_kinds", "smart_ui", "smart_does", "smart", "smart_run",
)

#: Serving a layout from a computer to a phone.
HOST = (
    "hub", "client", "connection", "relay", "direct", "e2ee",
    "history", "ambient", "surfaces", "customize", "outside", "catalog",
    "audio", "audio_player", "direct_doctor",
)

#: The command line and what it calls.
TOOLS = (
    "cli", "__main__", "project", "bundle", "phone", "drive", "scaffold", "livefile", "repl",
    "start", "playground", "share", "provision", "qr", "codegen", "infer", "theming", "tune",
    "layout_schema", "testing", "tutorials", "smart_static",
)

#: Modules for writing a layout on a computer that cannot run in the app, and why. A
#: package ships what they produce (a layout, a checked demo script), not the module.
#: ``carterkit check`` refuses a package script that imports one.
COMPUTER_ONLY = {
    "drive": "checks and compiles demo scripts when a package is built; the app plays the result",
}

#: Every module a package script can import in the CAR-TER app. The engine built into the
#: app contains these and nothing else: no files, no sockets, no threads, no processes.
#: ``carterkit check`` refuses a script that imports anything else. ``carterkit run
#: --phone`` uses an engine built from the same sources (``scripts/phone_engine``).
ENGINE_MODULES = frozenset((
    # the engine's own
    "array", "asyncio", "binascii", "builtins", "cmath", "collections", "errno", "gc", "hashlib",
    "heapq", "io", "json", "math", "micropython", "random", "re", "struct", "sys", "time",
    # the stand-ins in carterkit/_phone/
    "__future__", "copy", "dataclasses", "datetime", "functools", "logging", "typing",
    "unicodedata", "urllib",
    # this package
    "carterkit",
))


#: What the app's engine (CAR-TER 2.0.2) lacks of modules a package script may import, and of text methods,
#: although a computer's Python has them: `carterkit check` refuses them in a package script. Measured in the
#: engine; tests/test_logic_lints.py keeps the list true.
ENGINE_LACKS = {
    "time": frozenset(("localtime", "gmtime", "mktime", "strftime", "strptime", "asctime", "ctime", "monotonic",
                       "perf_counter", "timezone")),
    "random": frozenset(("shuffle", "sample", "choices", "gauss")),
    "math": frozenset(("comb", "perm", "prod", "dist", "hypot", "gcd", "lcm", "isqrt", "cbrt", "exp2", "fsum")),
    "str": frozenset(("capitalize", "title", "swapcase", "casefold", "zfill", "ljust", "rjust", "expandtabs",
                      "isalnum", "istitle", "removeprefix", "removesuffix", "format_map", "translate", "maketrans",
                      "isdecimal", "isnumeric", "isidentifier", "isprintable", "isascii")),
}
