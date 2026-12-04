"""Every smart layout CAR-TER ships comes back from its package as a folder that builds the same logic and layout
(spec 2026-12-04-customizable-smart-layouts §8.2; contract §1)."""
import glob
import json
import os

import pytest
from carterkit import bundle, phone, project
from carterkit.project import ProjectError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# CARTERKIT_SMART_DIST, when set, is the only place looked (so a wrong value skips); else the sibling folder of a
# workspace checkout, else the NAS copy (a /cache worktree has no sibling)
DIST = os.environ.get("CARTERKIT_SMART_DIST") or next(
    (d for d in (os.path.join(ROOT, "..", "smart-layouts", "_dist"),
                 "/nas/home/Atlas/projects/CAR-TER-workspace/smart-layouts/_dist") if os.path.isdir(d)), None)
PACKAGES = sorted(glob.glob(os.path.join(DIST, "*.carter"))) if DIST and os.path.isdir(DIST) else []
pytestmark = [pytest.mark.skipif(not phone.find_engine(), reason="no MicroPython binary (set CARTERKIT_MICROPYTHON)"),
              pytest.mark.skipif(not PACKAGES, reason="no smart-layouts/_dist packages (set CARTERKIT_SMART_DIST)")]


def round_trip_problem(raw: bytes) -> str | None:
    """None, or the first difference: script/* entries (bytes), layout (JSON), member names, manifest project block."""
    new = project.build_files(project.folder_from_package(raw))["package"]
    old_b, new_b = (bundle.read_bundle(p, known=project.SECTIONS) for p in (raw, new))
    old_s, new_s = ((b["sections"].get("script") or {}).get("entries") or {} for b in (old_b, new_b))
    if old_s != new_s:
        return "script/ differs: " + ", ".join(sorted(p for p in set(old_s) | set(new_s) if old_s.get(p) != new_s.get(p)))
    if json.loads(old_b["layout"]) != json.loads(new_b["layout"]):
        return "layout.json differs"
    old_n, new_n = (sorted(n for n, _ in bundle.read_zip(p)[0]) for p in (raw, new))
    if old_n != new_n:
        return f"members differ: only before {sorted(set(old_n) - set(new_n))}, only after {sorted(set(new_n) - set(old_n))}"
    if old_b["manifest"].get("project") != new_b["manifest"].get("project"):
        return "carter.json project block differs"
    return None


def test_every_smart_layout_package_builds_back_from_its_folder():
    failed = {}
    for path in PACKAGES:
        try:
            why = round_trip_problem(open(path, "rb").read())
        except ProjectError as e:
            why = f"ProjectError: {e}"
        if why:
            failed[os.path.basename(path)] = why
    assert not failed, f"{len(failed)} of {len(PACKAGES)} packages do not round-trip:\n" + \
        "\n".join(f"  {n}: {w}" for n, w in sorted(failed.items()))
