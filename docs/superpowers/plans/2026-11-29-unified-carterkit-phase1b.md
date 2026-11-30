# One carterkit language, phase 1b: `does=` / `source=` and the fast path

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A control says what it does (`does=glasses.add(1)`) and what it shows (`source=layout.web(...)`) in one closed, documented form; `build` turns what the app can do itself into the app's own actions, so those layouts work on every phone today, and runs the rest as layout logic.

**Architecture:** A new core module `carterkit/smart_does.py` holds the closed set of actions and sources (plain objects that describe themselves). `smart.py` decides per control whether it runs on the app's own store (fast path) or as layout logic, and writes the layout JSON for the fast path (a `local` source with a singleton or a log collection, `local` sync and `local` ops; `http` sync for web sources). `smart_run.py` performs the same actions for controls that run as logic. Fixtures (one per action form) pin the JSON and the behaviour; a generated reference page is built from them.

**Tech Stack:** Python 3.11+ and MicroPython 1.24 (core modules), pytest, pyright; the app's existing local store and http sync (carterkit/controldocs/local-store.md, sync.md, sources.md).

**Spec:** `docs/superpowers/specs/2026-11-29-unified-carterkit-design.md`, section "Behaviours: one form that people and the app both write" (Carter, 2026-11-29), plus phase 1's plan `docs/superpowers/plans/2026-11-29-unified-carterkit-phase1.md` for the Global Constraints it inherits.

## Global Constraints

- Everything in phase 1's Global Constraints still binds (branch kit/unified-design, `[aif-r7532.9]` commits, TMPDIR, test command with `CARTERKIT_MICROPYTHON=/cache/aif/work/kit-carterfile/engine-unified/carter-engine`, core-module rules, names exactly as JSON types, no tuples, `layout` never `app`, one source per fact, hover text everywhere).
- The closed set is closed: an action or source not in `smart_does` is not a `does=` / `source=` (a callable or anything else there is a `LayoutError` naming the documented actions). Arbitrary behaviour is a handler.
- Same meaning on both paths: an action does the same thing whether the app performs it or layout logic does; fixtures prove it.
- A control runs on the fast path only when (a) every action and source touching it has a fast-path form in the table below, and (b) no handler or other code reads or writes it (static check with `ast`: any use of the control's name outside its own declaration and `does=` / `source=` expressions). Otherwise it runs as layout logic, and `check` says why.
- Only `keep=True` controls take the fast path for values (the app's store remembers; a control without `keep` must start at its seed each opening, which the store cannot do). `check` hints "add keep=True to run it on every phone" where that is the only blocker.
- `shared=True` and every handler run as layout logic (peers and Python need the engine).
- The Python file is always kept in the package: as `script/` when anything needs logic, else as a non-required `source` section the app keeps but does not run (LayoutPackage keeps unknown non-required sections: `CAR-TER/Packages/CARTERLayoutFile/Sources/CARTERLayoutFile/LayoutPackage.swift:170-182`), so the app's editor can read it back later.

## Fast-path table (the only lowerings in 1b)

| Python | Runs on the app's own store as |
|---|---|
| `x = ui.<number control>(..., value=v, keep=True)` | a `local` source (its `namespace` defaults to the layout id, so it is per layout) with one fixed singleton collection `kept`; field `<field(x)>` of type `number` (never `integer`: it rejects 1.5) with `defaults` `v`; the control's sync `{"method": "local", "collection": "kept", "valuePath": "first.<field(x)>"}` |
| `does=x.add(n)` / `x.sub(n)` / `x.set(v)` on such `x` | `{"method": "local", "collection": "kept", "op": "increment" / "decrement", "field": <field(x)>, "by": n}`; `set` is `{"method": "local", "collection": "kept", "op": "set", "set": {<field(x)>: v}}` |
| `x = ui.toggle(..., keep=True)`; `does=x.toggle()` | singleton bool field; `toggle` op; the toggle's own change is `set` from `{{value}}` |
| text/number input with `keep=True` | its own change is `set` from `{{value}}` |
| `x = ui.<number control>(..., value=0, keep=True, daily=True)` with only `x.add(n)` / `x.sub(n)` | a log collection `<field(x)>_log` (`by` number, `at` date); `add`/`sub` insert a row (`by` ±n, `at` `{{now}}`); the control's binding (a view cannot aggregate) is `{"method": "local", "collection": "<field(x)>_log", "where": {"at": {"gte": "{{today}}"}}, "aggregate": {"op": "sum", "field": "by"}}` with the default valuePath; a calendar-day change re-evaluates it, so it shows 0 at midnight with nothing running. Limit: 50,000 rows per collection and no delete-by-where (about 8 months at 200 presses a day): the reference row and `check`'s note say so. `set` on a daily control runs as logic. |
| `source=layout.web(url, path=p, every=s)` | `{"method": "http", "url": url, "interval": s, "valuePath": p, "staleAfter": 3 × s}`; the host joins `fetch_hosts` and privacy `sends` |
| several actions `does=[a, b]` | no fast path in 2.0.2 (no action array; the app refuses one): runs as layout logic |

Check every op name and field against carterkit/controldocs/local-store.md, sync.md and actions.md before writing it; where a row above is wrong about what the app supports, follow the docs and record it. (Corrected by kit-guide's review against the 2.0.2 ControlDocs and LayoutPackage.swift.)

`field(x)`: the control's id made a valid field name: matches `^[a-z][A-Za-z0-9_]{0,63}$` (hyphens become `_`, a leading non-letter gets an `f_` prefix, over-long ids are cut with a short stable hash); reserved names `id`, `createdAt`, `updatedAt`, `_hlc` and the payload keys `count`, `total`, `rows`, `first`, `value` get a `_kept` suffix. Stable across builds. A log collection's name `<field(x)>_log` must also match the collection rule `^[a-z][A-Za-z0-9_]{0,47}$` (48 characters, shorter than fields): cut with the same stable hash so it fits. A number input's `{{value}}` must arrive as a JSON number (an exact `"{{value}}"` keeps its type; writes reject, never coerce): pinned by a fixture.

**Rules kit-guide added:**
- **Renaming a kept control:** its id comes from its label, so a new label is a new field and the kept value is orphaned (the app's rule: a field's key never changes). `check` compares with the last build beside the file (the previous `.carter`, if there is one) and warns when a kept field disappeared: "the kept value of 'Glasses today' would start again; give the control id=\"glasses_today\" to keep it". The reference page says "give it id= before you rename it".
- **Web values offline:** sync.md does not say an http value survives a relaunch. Check what the app does (read-only: the app's http sync / value cache in CAR-TER) and make the web start page say only that; if a fresh open offline shows the seed, the page says so and suggests a seed that cannot be mistaken for a reading.
- **The kept Python and the layout drift:** the package records the sha256 of the built `layout.json` beside the Python (`source/layout.sha256`, and in the `script` case the same file under `script/`), so the kit and the future editor can tell whether the Python still describes the layout after edits in the app.
- **Two meanings of "shared":** the reference page says in one line that `shared=True` means every copy of the layout (between phones), while the local store's `"shared": true` means between layouts on one phone.

## Review Focus

1. A control on the fast path that a handler also changes: must fall back to logic for that control (and say so), never be written twice by two paths.
2. A `daily=True` counter on the fast path opened the next morning: shows 0 without anything running (view by `{{today}}`), and yesterday's presses are still in the log.
3. A file whose controls are all fast path: the package has no `script/` section, does not need a signature or the logic switch, still carries the Python in `source`, and `check` says "runs on every phone".
4. `source=layout.web(...)` with a non-literal URL: same host rules as `fetch` (constants resolved; otherwise `web=` needed).
5. Ids in local collection and field names: the app's naming rules for collections/fields (local-store.md) vs the kit's ids (hyphens are now allowed in ids): a hyphenated id must still give a valid field name.

## Files

| File | Responsibility |
|---|---|
| `carterkit/smart_does.py` (new, core) | The closed set: `Action` (`Add`, `Sub`, `Set`, `Toggle`, `Steps` for lists) and `WebSource`; each has `describe() -> dict` (for check and the reference), `fast(control) -> dict | None` (the app action/sync, or None), and `run(control)` (what logic does) |
| `carterkit/smart_ui.py` | `Control.add(n)`, `sub(n)`, `set(v)`, `toggle()` return Actions (only where the control's value type allows; documented in the stub); `does=` / `source=` accepted by `UI` methods |
| `carterkit/smart.py` | `layout.web(url, *, path, every)`; the per-control fast-path decision; writing the local source, collections, views, ops and http syncs in `to_dict()`; `Layout.plan() -> dict` (which controls run where and why) |
| `carterkit/smart_run.py` | Performs `does=` actions for controls that run as logic, under the lock, like a handler |
| `carterkit/project.py`, `carterkit/cli.py` | `project.needs_logic(path) -> bool`, `project.logic_report(path) -> dict` (`{"needs_logic": bool, "handlers": [...], "controls": {id: {"runs": "app" or "logic", "why": str}}}`); build omits `script/` and writes `source/main.py` + a non-required `source` section when nothing needs logic; check prints "runs on every phone" or "uses layout logic: <why>" |
| `scripts/gen-smart.py` | Stub entries for the new methods and keywords; the generated reference page |
| `tests/fixtures/does/*.json` (new) | One fixture per table row: `{"python": ..., "layout": <expected fragment>, "presses": [...], "values": [...]}` |
| `docs/start/what-a-control-can-do.md` (generated) | The reference page, from the fixtures and the stubs, with guide frontmatter |
| `examples/start/*.py`, `docs/start/*.md` | Start examples in the closed form where it fits; the first example on each page on the fast path when one exists |
| `tests/test_smart_does.py` (new) | Actions, decisions, lowering, fixtures both ways, needs_logic, package sections |

---

### Task 0: Phase 1 residuals (from the final review's re-review)

**Files:** modify `carterkit/smart.py`, `carterkit/smart_ui.py`, `carterkit/smart_run.py`, `carterkit/project.py`, `carterkit/livefile.py`, `scripts/gen-smart.py`, `docs/start/share-it-with-someone.md`; tests in the matching `tests/test_smart_*.py`. Re-review probes: `/tmp/claude-1000/-nas-home-Atlas/aa393ec7-7191-450f-8820-68134d302040/scratchpad/rv2/` (`strand.py`, `groups.py`, `reload_more.py`).

- [ ] **Step 1: Failing tests, one per item:**
  - `test_history_fields_refused`: `chart("Power", value=..., series=["kWh"], limit=50)` raises `LayoutError` naming `history=` (the runtime `_fields` must not accept the history group's fields as keywords; same for sparkline). The `history` hover no longer says they can be given directly.
  - `test_flush_retries_after_failure`: `strand.py`'s case (a slow then failing keep save, a handler awaiting between two sets) ends with the phone showing the code's value: a failing pass retries with backoff (bounded) instead of `break`; closing cancels it.
  - `test_hub_check_still_checks`: a single-file hub (imports `os`) with a typo'd control field, with no Layout, or with an import that exists nowhere (`import jsonn`) fails `check`; a correct one gets the hub note; a sibling `import helper` next to the file is allowed for a hub. The hub is run and validated the way `carterkit run` would load it.
  - `test_group_without_with`: `g = layout.ui.group("W"); g.ui.statTile(...)` ×3; `layout.ui.divider("After")` builds, with the divider below the grown group; nested groups without `with` give the right spans on the first `to_dict()`. A labelled group gets room for its title if groups.md says it needs it (check the doc).
  - `test_reload_keeps_phone_wake`: after a live reload, a wake from the phone's background entry is still handled (`_woken_by_phone`).
  - Hover/doc agreement: the stub's group `rows` text matches the runtime default; the `keep` hover says it needs `value=`; the share page says what the setter really does with a value too big (refused, the handler stops), matching the hover.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: PASS; full suite once (engine rebuilt).**
- [ ] **Step 5: Commit** `[aif-r7532.9] phase 1 residuals: history keywords, flush retry, hub check, groups without with, reload wake`.

### Task 1: The closed set and the per-control decision

**Files:** create `carterkit/smart_does.py`; modify `carterkit/smart_ui.py`, `carterkit/smart.py`, `scripts/gen-smart.py`; test `tests/test_smart_does.py`.

**Interfaces:** Produces `smart_does.Action` subclasses and `WebSource` with `describe()`, `fast(control)`, `run(control)`; `Control.add/sub/set/toggle`; `does=` and `source=` keywords on `UI` methods (stub + hover); `layout.web(url, *, path: str, every: float = 900)`; `Layout.plan() -> dict` as in Files.

- [ ] **Step 1: Failing tests:** `test_actions_describe` (each action's `describe()` names the control and the amount); `test_does_must_be_an_action` (a lambda or a string in `does=` → `LayoutError` listing add, sub, set, toggle); `test_add_only_on_numbers` (`toggle.add(1)` → `LayoutError`); `test_plan_fast_path` (kept counter + `does=c.add(1)` → `plan()["c"]["runs"] == "app"`); `test_plan_handler_reads_it` (same plus `@layout.every(60)` that reads `c.value` → `"logic"` with a why naming the handler); `test_plan_not_kept` (no `keep` → `"logic"`, why says "add keep=True"); `test_plan_shared_is_logic`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.** The static check parses the layout's source file (path from the module that built it, or passed in by project) with `ast` to find uses of each control's bound name; when the source is not available (a Layout built interactively), every control with a handler anywhere is logic.
- [ ] **Step 4: Run Task 1 tests + phase 1 smart tests; PASS.**
- [ ] **Step 5: Commit** `[aif-r7532.9] does=/source=: the closed set and where each control runs`.

### Task 2: Writing the fast path into the layout

**Files:** modify `carterkit/smart.py`; create `tests/fixtures/does/*.json` (one per table row); test `tests/test_smart_does.py`.

**Interfaces:** Consumes Task 1's `fast(control)` and `plan()`. Produces `to_dict()` output with the local source, collections, views, ops and http syncs of the table.

- [ ] **Step 1: Failing tests:** `test_field_names` (hyphen, leading digit, 80 characters, `count`, `id` → valid, distinct, stable); `test_number_value_is_a_number` (fixture); `test_fixture_layouts` (parametrized over `tests/fixtures/does/*.json`: building the fixture's `python` gives the fixture's `layout` fragment exactly); `test_fast_layout_validates` (every fixture's built layout has no `carterkit.validate` findings and passes `carterkit check`); `test_daily_log_view` (the daily counter's view filters `at >= {{today}}` and sums `by`); `test_web_source_sync` (interval, valuePath, staleAfter = 3 × every, host in fetch_hosts and privacy sends); `test_hyphen_id_field_name` (Review Focus 5; includes a 60-character label whose field fits 64 but whose `_log` collection must be cut to 48).
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement** to the table, checking each op and field against local-store.md and sync.md.
- [ ] **Step 4: PASS.**
- [ ] **Step 5: Commit** `[aif-r7532.9] does=/source=: the app's own actions in the layout`.

### Task 3: The same actions as layout logic

**Files:** modify `carterkit/smart_run.py`; test `tests/test_smart_does.py`.

**Interfaces:** Consumes Task 1's `run(control)`; runs it for controls whose plan says `"logic"`, under the layout's lock, one frame per turn.

- [ ] **Step 1: Failing tests:** `test_fixture_behaviour_as_logic` (parametrized over the fixtures, with the control forced to logic: the presses give the fixture's `values` through a `Session`, on CPython and in the engine); `test_mixed_layout` (one fast-path control and one logic control in one file: each written by exactly one path — Review Focus 1).
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: PASS (engine rebuilt after core-module changes).**
- [ ] **Step 5: Commit** `[aif-r7532.9] does=: the same actions as layout logic`.

### Task 4: Packages, `needs_logic` and `check`

**Files:** modify `carterkit/project.py`, `carterkit/cli.py`; test `tests/test_smart_does.py`, `tests/test_smart_project.py`.

**Interfaces:** Produces `project.needs_logic(path) -> bool`, `project.logic_report(path) -> dict` (shape in Files); build output per Global Constraints; check's line.

- [ ] **Step 1: Failing tests:** `test_all_fast_package_has_no_script` (Review Focus 3: no `script/` entries, `sections` has no `script`, has `source` with `required` false, `source/main.py` equals the file); `test_needs_logic_true_with_handler`; `test_logic_report_shape`; `test_check_says_where_it_runs` (both sentences); `test_web_source_hosts` (Review Focus 4); `test_layout_hash_kept` (sha256 of the built layout.json beside the Python, both package shapes); `test_rename_warns` (build, rename the label of a kept control, check → the warning with the id= fix; with id= given, no warning).
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: PASS; full suite once.**
- [ ] **Step 5: Commit** `[aif-r7532.9] packages without logic when nothing needs it; needs_logic and check say so`.

### Task 5: The reference page and the start pages

**Files:** modify `scripts/gen-smart.py` (generate `docs/start/what-a-control-can-do.md` from the fixtures and stubs); modify `examples/start/*.py`, `docs/start/*.md`; test `tests/test_smart_examples.py`, `tests/test_smart_does.py`.

**Interfaces:** Consumes the fixtures and `logic_report`.

- [ ] **Step 1: Failing tests:** `test_reference_is_fresh` (`gen-smart.py --check` covers the page); `test_reference_lists_every_action` (each action and source with: meaning, arguments, controls it applies to, "runs on every phone" or "uses layout logic", and its fixture's example; the daily row states the 50,000-row limit; the page has the line on the two meanings of "shared" and "give it id= before you rename it"); `test_reference_frontmatter` (id `what-a-control-can-do`, title, answers in a person's words, see; `[[id]]` links resolve; words.md Not-column words absent); `test_first_example_fast` (on make-it-remember, count-today-start-fresh-tomorrow and show-a-number-from-the-web, the first example's `logic_report` says `needs_logic` False); the share page still says it uses layout logic.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement:** counter → `does=count.add(1)`; daily total → `does=total.add(250)`; web gauge → `source=layout.web(...)`; each page keeps a short "Need more? Write a handler" section showing the handler form (the old example), marked as layout logic. Pages stay out of every publish list.
- [ ] **Step 4: PASS; full suite once.**
- [ ] **Step 5: Commit** `[aif-r7532.9] what a control can do; start pages on the fast path`.

### Task 6: Hand to kit-guide and measure

- [ ] **Step 1:** Push; message kit-guide (atlas-32) the commit, `project.needs_logic` / `logic_report` for its "works today" column, and the reference page; ask it to re-score the saved 120 + 40 answers and to rerun the same prompts.
- [ ] **Step 2:** Put the numbers in the spec's "Measuring it" beside phase 1's; commit.
