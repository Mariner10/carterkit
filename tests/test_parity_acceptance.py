"""Parity acceptance: the kit's validator must accept EVERY layout the app renders.

The app ships and renders all bundled SampleLayouts and every published template today;
if the kit's validator errors on any of them, the kit is wrong (not the file). This is
the definition of "up to spec." Skipped when the app repo (and docs-site) aren't adjacent,
so the test is a no-op on a standalone carterkit checkout / CI.

A WARNING INVENTORY is printed and soft-asserted so drift surfaces instead of hiding under
"warnings allowed": only a known-benign set of warning kinds may appear over the bundled
corpus, so a NEW warning kind fails loudly and gets reviewed.
"""
from __future__ import annotations

import collections
import glob
import subprocess
import json
import os
from pathlib import Path

import pytest

import carterkit

_ROOT = Path(__file__).resolve().parents[2]
# CARTER_SAMPLES_DIR points at an app checkout's SampleLayouts (e.g. from a worktree that
# is not next to the app repo); the default is the adjacent workspace layout.
_SAMPLES = Path(os.environ.get("CARTER_SAMPLES_DIR")
                or _ROOT / "CAR-TER" / "CAR-TER" / "SampleLayouts")


def _samples_at_the_pinned_branch(samples: Path) -> Path:
    """The samples as committed on the app branch this kit follows (`branch:` in
    carterkit/controldocs/SOURCE), not as checked out beside it: the checkout may be on another
    app line, whose samples use controls this kit's vendored docs do not have yet. Falls back to
    the files when the sibling is not a git checkout or lacks that branch."""
    import subprocess
    import tarfile
    import tempfile
    import io
    if os.environ.get("CARTER_SAMPLES_DIR") or not samples.is_dir():
        return samples
    pin = dict(line.split(":", 1) for line in
               (Path(carterkit.__file__).parent / "controldocs" / "SOURCE").read_text().splitlines()
               if ":" in line and not line.startswith("#"))
    branch = pin.get("branch", "master").strip()
    refs = ["origin/" + branch, branch]
    if pin.get("compare", "").strip() == "commit" and pin.get("commit", "").strip():
        refs.insert(0, pin["commit"].strip())      # the released line: the released app's samples
    top = subprocess.run(["git", "-C", str(samples), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if top.returncode != 0:
        return samples
    rel = samples.resolve().relative_to(Path(top.stdout.strip()).resolve()).as_posix()
    for ref in refs:
        got = subprocess.run(["git", "-C", top.stdout.strip(), "archive", ref, rel], capture_output=True)
        if got.returncode == 0:
            out = Path(tempfile.mkdtemp(prefix="carter-samples-"))
            tarfile.open(fileobj=io.BytesIO(got.stdout)).extractall(out)
            return out / rel
    return samples


_SAMPLES = _samples_at_the_pinned_branch(_SAMPLES)
_TEMPLATES = _ROOT / "carter-docs-site" / "CAR-TER" / "templates"

# Warning kinds the app's own bundled corpus is allowed to emit. Both are honest lint the
# app tolerates at runtime: a non-canonical enum value (app falls back to default) and a
# `mode:"request"` broadcast (fires fine, just awaits a reply that never comes). A NEW kind
# appearing here means real drift to review — hence the soft assertion.
_ALLOWED_WARNING_KINDS = {
    "bad_enum", "bad_action",
    # sync stages with keys the app ignores at runtime (habits/reading/workouts samples).
    "bad_stage",
    # deep-nest-test.json exists to exercise the nesting limit; its warning is intended.
    "deep_nesting",
    # glance-lab's pickers carry a legacy `valueMap` the app tolerates and ignores.
    "unknown_field",
    # Samples that show controls of the newest release (model3d, airplay, touchpad) without a
    # fallback: true for a layout sent to an older app, and these ship inside the app that has them.
    "needs_newer_app",
}

# Bundled samples that exist to exercise a refusal path: the error IS the expected
# verdict (same entry as the schema corpus KNOWN_ERRORS; the app renders the
# 'Nested too deeply' placeholder for it).
_EXPECTED_ERRORS = {"deep-nest-test.json": {"too_deep"}}


def _git_tracked(directory: Path):
    """Names git tracks in `directory`, or None when it is not inside a git checkout.
    SampleLayouts also holds gitignored local showcases on the author's Mac; only the
    tracked set ships in the app, so only it is the parity corpus (carter-pby)."""
    try:
        out = subprocess.run(["git", "-C", str(directory), "ls-files", "-z", "--", "."],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return {os.path.basename(n) for n in out.stdout.split("\0") if n}


def _layout_files(directory: Path) -> list[str]:
    tracked = _git_tracked(directory)
    return [p for p in sorted(glob.glob(str(directory / "*.json")))
            if os.path.basename(p) != "index.json"
            and (tracked is None or os.path.basename(p) in tracked)]


def _corpus() -> list[str]:
    files: list[str] = []
    if _SAMPLES.is_dir():
        files += _layout_files(_SAMPLES)
    if _TEMPLATES.is_dir():
        files += _layout_files(_TEMPLATES)
    return files


pytestmark = pytest.mark.skipif(
    not _SAMPLES.is_dir(),
    reason="app repo (CAR-TER/CAR-TER/SampleLayouts) not adjacent — parity corpus unavailable")


def test_every_bundled_layout_validates_without_errors(capsys):
    files = _corpus()
    assert files, "no layout files found in the parity corpus"

    failures: dict[str, list[str]] = {}
    warning_inventory: dict[str, dict] = {}
    warning_kinds: collections.Counter = collections.Counter()

    for path in files:
        name = os.path.basename(path)
        layout = json.loads(Path(path).read_text())
        findings = carterkit.validate_layout(layout)
        errors = [f for f in findings if f["severity"] == "error"
                  and f["kind"] not in _EXPECTED_ERRORS.get(name, set())]
        warns = [f for f in findings if f["severity"] == "warn"]
        if errors:
            failures[name] = [f"{f['kind']}@{f['where']}: {f['detail']}" for f in errors]
        if warns:
            by_kind = collections.Counter(f["kind"] for f in warns)
            warning_inventory[name] = dict(by_kind)
            warning_kinds.update(by_kind)

    # Emit the warning inventory for the CP report (file → {kind: count}).
    with capsys.disabled():
        print(f"\n[parity] validated {len(files)} layouts "
              f"({'samples+templates' if _TEMPLATES.is_dir() else 'samples only'})")
        print(f"[parity] warning kinds over corpus: {dict(warning_kinds)}")
        for fname in sorted(warning_inventory):
            print(f"[parity]   {fname}: {warning_inventory[fname]}")

    assert not failures, "kit rejects layouts the app renders:\n" + "\n".join(
        f"  {k}:\n    " + "\n    ".join(v) for k, v in failures.items())

    # Soft drift guard: only known-benign warning kinds may appear on the app's own corpus.
    unexpected = set(warning_kinds) - _ALLOWED_WARNING_KINDS
    assert not unexpected, (
        f"unexpected warning kind(s) over the bundled corpus (drift to review): {unexpected}; "
        f"inventory={warning_inventory}")


def test_templates_present_and_valid_when_adjacent():
    if not _TEMPLATES.is_dir():
        pytest.skip("carter-docs-site templates not adjacent")
    files = _layout_files(_TEMPLATES)
    assert files, "templates directory present but empty"
    for path in files:
        layout = json.loads(Path(path).read_text())
        errors = [f for f in carterkit.validate_layout(layout) if f["severity"] == "error"]
        assert not errors, f"{os.path.basename(path)} errors: {errors}"
