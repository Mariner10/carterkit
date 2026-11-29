"""carterkit's core gives the same answers on the phone engine as on a computer.

Needs the engine: ``CARTERKIT_MICROPYTHON=/path/to/carter-engine`` or ``carter-engine`` on
PATH (scripts/phone_engine/build-engine.sh builds it). Skipped without one.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PROBE = ROOT / "tests" / "phone_engine" / "probe.py"
ENGINE = os.environ.get("CARTERKIT_MICROPYTHON") or shutil.which("carter-engine")

pytestmark = pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")


def _phone(source: Path, vocab: Path, tmp_path, options=None, frozen=False):
    """Run a plain program on the engine. ``frozen``: with the carterkit built into the
    engine, as in the app; otherwise with this checkout's carterkit."""
    import json
    opts = tmp_path / "options.json"
    opts.write_text(json.dumps(dict(options or {}, plain=True, name=source.name)))
    kit = ROOT / "carterkit"
    handed = [] if frozen else ["--dev", "--files", str(kit / "_phone"), "--files", f"{kit}=carterkit"]
    return subprocess.run([ENGINE, "--heap", "32M", "--plain", *handed, str(vocab), str(source), str(opts)],
                          env={}, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)


def _vocabulary(tmp_path) -> Path:
    import json

    from carterkit import _resources
    vocab = tmp_path / "vocabulary.pack"
    vocab.write_bytes(_resources.compile_vocabulary())
    return vocab


def test_every_core_module_loads_on_the_phone_engine(tmp_path):
    from carterkit import _core
    code = tmp_path / "load.py"
    code.write_text("import json, _carterhost\nfrom carterkit import _resources\n"
                    "_resources.set_provider(_resources.Packed(_carterhost.vocabulary))\n"
                    + "\n".join(f"import carterkit.{m}" for m in _core.CORE))
    r = _phone(code, _vocabulary(tmp_path), tmp_path)
    assert r.returncode == 0, r.stderr[-2000:]


def _layouts():
    pkg = ROOT / "carterkit"
    return [str(p) for p in sorted(pkg.glob("scaffold_templates/kits/*/layout.json"))
            + sorted(pkg.glob("tutorials/*.layout.json"))]


@pytest.mark.parametrize("frozen", [False, True], ids=["this checkout", "built into the engine"])
def test_core_answers_match_between_engines(tmp_path, frozen):
    """One probe script, run by both engines with the same compiled control vocabulary.
    ``built into the engine`` is what the app runs; it fails when the engine was built from
    an older carterkit (rebuild it: scripts/phone_engine/build-engine.sh)."""
    if frozen:
        with open(ENGINE, "rb") as f:
            if b"smart_run" not in f.read():
                pytest.skip("the engine in CARTERKIT_MICROPYTHON was built before the smart modules joined "
                            "the core; rebuild it with scripts/phone_engine/build-engine.sh")
    vocab = _vocabulary(tmp_path)
    layouts = _layouts()
    assert len(layouts) >= 8
    desktop = subprocess.run([sys.executable, str(PROBE), str(ROOT), str(vocab), *layouts],
                             capture_output=True, text=True, timeout=120)
    assert desktop.returncode == 0, desktop.stderr[-2000:]
    phone = _phone(PROBE, vocab, tmp_path, {"layouts": [[p, Path(p).read_text()] for p in layouts]},
                   frozen=frozen)
    assert phone.returncode == 0, phone.stderr[-2000:]
    want, got = desktop.stdout.splitlines(), phone.stdout.splitlines()
    differ = [f"{w[:300]}\n   phone: {g[:300]}" for w, g in zip(want, got) if w != g]
    assert not differ, "\n".join(differ)
    assert len(want) == len(got) and len(want) > 60


def test_the_engine_contains_only_the_listed_modules(tmp_path):
    """Nothing a script may not import is in the engine at all (not hidden: absent)."""
    from carterkit import _core
    code = tmp_path / "absent.py"
    names = ["os", "socket", "select", "_thread", "ssl", "machine", "vfs", "ffi", "subprocess", "uctypes",
             "deflate", "platform", "framebuf", "termios", "btree", "websocket", "tls"]
    code.write_text("found = []\nfor n in %r:\n    try:\n        __import__(n)\n        found.append(n)\n"
                    "    except ImportError:\n        pass\nprint(found)\n"
                    "try:\n    open('/etc/hostname')\nexcept OSError as e:\n    print('open:', e)\n"
                    "for n in %r:\n    __import__(n)\nprint('listed ok')\n"
                    % (names, sorted(_core.ENGINE_MODULES - {"urllib", "builtins"})))
    r = _phone(code, _vocabulary(tmp_path), tmp_path, frozen=True)
    assert r.returncode == 0, r.stderr[-2000:]
    out = r.stdout.splitlines()
    assert out[0] == "['select']", out          # asyncio's empty stand-in, not sockets
    assert out[1].startswith("open:") and out[2] == "listed ok"


def test_computer_only_modules_are_refused_in_a_package_script():
    """`drive` cannot run in the app; a script that imports it is told so."""
    from carterkit import _core
    from carterkit.phone import import_problems
    assert set(_core.COMPUTER_ONLY) == {"drive"} and not set(_core.COMPUTER_ONLY) & set(_core.CORE)
    src = ("import json\nfrom carterkit import drive, Layout, Hub\n"
           "import carterkit.relay\nfrom carterkit.layout import Layout\nfrom carterkit import HubError, bind\n")
    assert import_problems(src, "main.py") == [(2, "carterkit.Hub"), (2, "carterkit.drive"),
                                               (3, "carterkit.relay")]
