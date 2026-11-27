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
    "validate", "layout", "dynamic", "peer_caps",
)

#: Core by purpose, but still stopped by something the phone engine lacks. Each entry says
#: what; the list only ever shrinks.
CORE_PENDING = {
    "declare": "uses a metaclass, which the phone engine does not support",
    "drive": "reads files with pathlib at import",
}
