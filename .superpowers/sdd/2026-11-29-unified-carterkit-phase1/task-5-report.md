# Task 5 report: smart layouts in the app's engine

Status: DONE_WITH_CONCERNS

Built: CORE += smart_kinds, smart_ui, smart, smart_run (removed from TOOLS; CORE 30 -> 34).
script.py: `_is_smart`/`_is_old`/`_is_layout`; find_layout raises ScriptError if both kinds exist ("keep one");
Script refuses smart Layout + run(hub); Session with a smart Layout posts `layout.to_dict()` and runs
`smart_run.run_forever` as its main task (stop() cancels -> detach in run_forever's finally; a restart test proves it).
project.py `_LAYOUT_OF`: one-line change, reads `to_dict()` for a smart Layout (tested), so Task 6 is unblocked.

RED: with script.py/project.py stashed, `pytest tests/test_smart_engine.py` -> 5 failed, 1 skipped.
GREEN (new engine): 6 passed; frames of the engine run equal the CPython Session's for the Water file with two presses.

Engine finding fixed: MicroPython closures have no writable `__name__`; `make.__name__ = name` in smart_ui.UI.__getattr__
raised AttributeError in the engine. Removed that line (nothing used it).

Engine (ruling P): /cache/aif/work/kit-carterfile/engine-unified/carter-engine; size before (spike-mpy-202) 1,314,728 B,
after 1,407,192 B (+92,464). Frozen modules: 72 carterkit/*.py names in the binary vs CORE 34 (+_core, __init__, plus _phone stand-ins).
Tests: `CARTERKIT_MICROPYTHON=<new> pytest tests -n auto` -> 1 failed (known controldocs), 2866 passed, 9 skipped, 1 xfailed.
Old engine (env.sh default): 1 failed (known), 2864 passed, 11 skipped: the 2 extra skips are test_smart_engine's engine
test and test_phone_engine's "built into the engine" case.
test_core_boundary / test_phone_engine had no hard-coded count (probe compares len(CORE) on both sides); the frozen
case failed on the old engine ("core-loaded 34 vs 30"), so it now skips with a reason naming the engine when the engine lacks smart_run.
phone_compat --strict smart_kinds smart_ui smart smart_run: ready, no findings.

Concerns: env.sh default engine not changed (ruling P) - the fleet keeps skipping the new engine tests until it is repointed.
