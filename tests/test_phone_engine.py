"""carterkit's core gives the same answers on the phone engine as on a computer.

Needs a MicroPython binary: ``CARTERKIT_MICROPYTHON=/path/to/micropython`` or ``micropython``
on PATH (built with f-strings; see docs/core-and-host.md). Skipped without one.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PROBE = ROOT / "tests" / "phone_engine" / "probe.py"
ENGINE = os.environ.get("CARTERKIT_MICROPYTHON") or shutil.which("micropython")

pytestmark = pytest.mark.skipif(not ENGINE, reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)")


def _phone(args, **kw):
    env = dict(os.environ, MICROPYPATH=f".frozen:{ROOT / 'carterkit' / '_phone'}:{ROOT}")
    return subprocess.run([ENGINE, "-X", "heapsize=32M", *args], env=env, capture_output=True,
                          text=True, timeout=120, **kw)


def test_every_core_module_loads_on_the_phone_engine(tmp_path):
    from carterkit import _core
    import json

    from carterkit import _resources
    vocab = tmp_path / "vocabulary.json"
    vocab.write_text(json.dumps(_resources.compile_vocabulary(), separators=(",", ":")))
    code = ("import _boot, json\nfrom carterkit import _resources\n"
            f"_resources.set_provider(_resources.Compiled(json.load(open({str(vocab)!r}))))\n"
            + "\n".join(f"import carterkit.{m}" for m in _core.CORE))
    r = _phone(["-c", code])
    assert r.returncode == 0, r.stderr[-2000:]


def _layouts():
    pkg = ROOT / "carterkit"
    return [str(p) for p in sorted(pkg.glob("scaffold_templates/kits/*/layout.json"))
            + sorted(pkg.glob("tutorials/*.layout.json"))]


def test_core_answers_match_between_engines(tmp_path):
    """One probe script, run by both engines with the same compiled control vocabulary."""
    import json

    from carterkit import _resources
    vocab = tmp_path / "vocabulary.json"
    vocab.write_text(json.dumps(_resources.compile_vocabulary(), separators=(",", ":")))
    layouts = _layouts()
    assert len(layouts) >= 8
    desktop = subprocess.run([sys.executable, str(PROBE), str(ROOT), str(vocab), *layouts],
                             capture_output=True, text=True, timeout=120)
    assert desktop.returncode == 0, desktop.stderr[-2000:]
    phone = _phone([str(PROBE), "", str(vocab), *layouts])
    assert phone.returncode == 0, phone.stderr[-2000:]
    want, got = desktop.stdout.splitlines(), phone.stdout.splitlines()
    differ = [f"{w[:300]}\n   phone: {g[:300]}" for w, g in zip(want, got) if w != g]
    assert not differ, "\n".join(differ)
    assert len(want) == len(got) and len(want) > 60


def test_pending_modules_really_are_blocked():
    """When one starts loading, move it from CORE_PENDING to CORE."""
    from carterkit import _core
    now_loading = [m for m in _core.CORE_PENDING if _phone(["-c", f"import carterkit.{m}"]).returncode == 0]
    assert not now_loading, f"these load on the phone engine now; move them to CORE: {now_loading}"
