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
            "from carterkit.layout import Layout; from carterkit import validate_layout, tile, form\n"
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
    compiled = _resources.Packed.of(_resources.compile_vocabulary())
    assert dict(compiled.catalog(False).items()) == catalog.build_catalog(controldocs_dir())
    assert dict(compiled.catalog(True).items()) == catalog.build_catalog(controldocs_dir(), include_theme=True)
    assert compiled._entries and "nope" not in compiled.catalog(True) and compiled.catalog(True).get("nope") is None
    # one type asked for, one part read
    fresh = _resources.Packed.of(_resources.compile_vocabulary())
    assert fresh.catalog(False)["gauge"]["type"] == "gauge" and list(fresh._entries) == ["gauge"]
    with pytest.raises(OSError):
        compiled.text("nope.md")


def _kit_imports(name, top_level_only=False):
    import carterkit
    """The carterkit modules ``name`` imports (anywhere in the file, or at import time)."""
    import ast
    from pathlib import Path
    pkg = Path(carterkit.__file__).parent
    mods = {p.stem for p in pkg.glob("*.py")}
    tree = ast.parse((pkg / (name + ".py")).read_text(encoding="utf-8"))
    nodes = tree.body if top_level_only else list(ast.walk(tree))
    out = set()
    for n in nodes:
        if isinstance(n, ast.ImportFrom) and n.level == 1:
            out |= {n.module.split(".")[0]} if n.module else {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "carterkit":
            parts = n.module.split(".")
            out |= {parts[1]} if len(parts) > 1 else {a.name for a in n.names}
    return out & mods


def test_every_module_is_in_exactly_one_layer():
    import carterkit
    from pathlib import Path
    from carterkit._core import CORE, HOST, TOOLS
    listed = list(CORE) + list(HOST) + list(TOOLS)
    assert len(listed) == len(set(listed)), sorted(n for n in set(listed) if listed.count(n) > 1)
    on_disk = {p.stem for p in Path(carterkit.__file__).parent.glob("*.py")} - {"__init__", "_core"}
    assert on_disk == set(listed), (sorted(on_disk - set(listed)), sorted(set(listed) - on_disk))


def test_a_layer_never_uses_a_layer_below_it():
    from carterkit._core import CORE, HOST, TOOLS
    for name in HOST:
        below = _kit_imports(name) & set(TOOLS)
        assert not below, f"host module {name} imports tools: {sorted(below)}"
    for name in CORE:
        below = _kit_imports(name) & set(TOOLS)
        assert not below, f"core module {name} imports tools: {sorted(below)}"
        eager = _kit_imports(name, top_level_only=True) & set(HOST)
        assert not eager, f"core module {name} loads host code at import: {sorted(eager)}"


def test_the_catalog_loads_as_one_file():
    """The app's scripts/gen-capabilities.py loads carterkit/catalog.py by path, outside the package."""
    import importlib.util
    from pathlib import Path
    import carterkit
    path = Path(carterkit.__file__).parent / "catalog.py"
    spec = importlib.util.spec_from_file_location("carterkit_catalog_alone", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name in ("resolved_frontmatter", "load_shared", "introduced", "load_taxonomy", "load_profiles",
                 "profile_manifest", "profile_lint"):
        assert hasattr(mod, name), name
    assert mod.IO_TYPES == carterkit.catalog.IO_TYPES
