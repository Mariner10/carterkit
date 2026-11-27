"""The rules that keep carterkit's core runnable inside the app (see carterkit/_core.py)."""
import dataclasses
import importlib
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from carterkit import _core

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("phone_compat", ROOT / "scripts" / "phone_compat.py")
assert _spec and _spec.loader
phone_compat = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(phone_compat)

MODULES = phone_compat.scan_package()
STAND_INS = {p.stem for p in (ROOT / "carterkit" / "_phone").iterdir() if p.name != "README.md"}
#: Forms the lint knows the core must not use. `str-method` and `step-slice` are advisory.
HARD_RULES = {"dict-unpack", "star-display", "posonly-args", "match", "async-comp", "hexdigest", "missing-attr"}


def test_core_lists_name_real_modules_once():
    names = list(_core.CORE) + list(_core.COMPUTER_ONLY)
    assert len(names) == len(set(names))
    assert not [n for n in names if n not in MODULES]


@pytest.mark.parametrize("name", _core.CORE)
def test_core_module_keeps_the_rules(name):
    info = MODULES[name]
    bad = [f for f in info["findings"] if f["rule"] in HARD_RULES]
    assert not bad, f"{name}: forms the phone engine cannot run: {bad}"
    for mod, use in info["imports"].items():
        if not use["top"]:
            continue                                   # an import inside a function loads only when called
        top = mod.split(".")[0]
        assert use["kind"] in ("phone", "shim"), f"{name} imports {mod} at import time ({use['kind']})"
        if use["kind"] == "shim" and top not in ("collections",):
            assert top in STAND_INS, f"{name} imports {mod}, which has no stand-in in carterkit/_phone/"
    outside = [d for d, at_top in info["internal"].items()
               if at_top and d != "__init__" and d not in _core.CORE]
    assert not outside, f"{name} imports non-core carterkit modules at import time: {outside}"


def test_core_dataclasses_name_their_fields():
    for name in _core.CORE:
        mod = importlib.import_module("carterkit." + name)
        for obj in vars(mod).values():
            if isinstance(obj, type) and dataclasses.is_dataclass(obj) and obj.__module__ == mod.__name__:
                want = tuple(f.name for f in dataclasses.fields(obj))
                assert getattr(obj, "_fields_", None) == want, f"{name}.{obj.__name__}._fields_ should be {want}"


def test_importing_carterkit_loads_no_network_code():
    code = ("import sys, carterkit\n"
            "from carterkit import Layout, validate_layout, tile, form\n"
            "ui = Layout('x', columns=4, rows=4)\n"
            "bad = sorted(m for m in ('asyncio', 'socket', 'ssl', 'meshsocket', 'cryptography', 'carterkit.hub',\n"
            "                         'carterkit.client', 'carterkit.relay') if m in sys.modules)\n"
            "print(bad)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.strip() == "[]", "building a layout pulled in host modules: " + out.stdout


def test_every_public_name_still_resolves():
    import carterkit
    missing = [n for n in carterkit.__all__ if not hasattr(carterkit, n)]
    assert not missing
    assert callable(carterkit.controls) and isinstance(carterkit.controls(), dict)
    importlib.import_module("carterkit.controls")      # loading the submodule must not replace the function
    assert callable(carterkit.controls) and hasattr(sys.modules["carterkit.controls"], "build")


def test_compiled_vocabulary_answers_like_the_bundled_docs():
    """The phone gets one stored catalog; both catalogs it serves equal the computer's."""
    from carterkit import _resources, catalog, controldocs_dir
    data = _resources.compile_vocabulary()
    assert "catalog" not in data
    compiled = _resources.Compiled(data)
    assert compiled.catalog(False) == catalog.build_catalog(controldocs_dir())
    assert compiled.catalog(True) == catalog.build_catalog(controldocs_dir(), include_theme=True)
    with pytest.raises(OSError):
        compiled.text("nope.md")
