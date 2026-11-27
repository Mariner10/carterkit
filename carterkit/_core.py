"""Which parts of carterkit are the core.

The **core** is everything a layout or a package script needs: build a layout, describe
its logic and data, check it. It runs on a computer (CPython) and inside the CAR-TER app
(MicroPython), from the same files. Everything else is the **host**: the hub server, the
relay, the direct link, encryption, the command line and the other tools. Host code runs
on a computer only and may use anything.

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
    "validate", "layout", "dynamic", "peer_caps", "hubcore", "hubcore_extras",
    "hubcore_surfaces", "link", "script",
)

#: Core by purpose, but still stopped by something the phone engine lacks. Each entry says
#: what; the list only ever shrinks.
CORE_PENDING = {
    "declare": "uses a metaclass, which the phone engine does not support",
    "drive": "reads files with pathlib at import",
}

#: Every module a package script can import in the CAR-TER app. The engine built into the
#: app contains these and nothing else: no files, no sockets, no threads, no processes.
#: ``carterkit check`` refuses a script that imports anything else, and ``carterkit run
#: --phone`` enforces the same list on the test engine (which, being a desktop build, has
#: more).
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
