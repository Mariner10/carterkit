# One carterkit language, phase 1: Layout, layout.ui, values and events

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One Python file (`layout = Layout("Water")`, `layout.ui.<controlType>(...)`, `.value`, `@control.on`) builds a checked `.carter`, runs in the app's engine, and runs as a hub on a computer, with full hover docs in editors.

**Architecture:** A generator reads the ControlDocs and writes a small runtime table (`smart_kinds.py`) and full editor stubs (`smart_ui.pyi`). `smart.py` builds the layout dict (flow placement, ids, wiring, house rules) on top of the existing `controls.control` validation and `bind` helpers. `smart_run.py` attaches a built `Layout` to today's `HubCore` (in-app `LinkHub` or desktop `Hub`), so no runtime is added.

**Tech Stack:** Python 3.11+ (CPython) and MicroPython 1.24 (the app's engine, core modules only), pytest, pyright (editor check), carterkit 2.0.2 line.

**Spec:** `docs/superpowers/specs/2026-11-29-unified-carterkit-design.md` (read it first). Later phases (records, migration and deletions, connector, website) get their own plans after phase 1 is measured.

## Global Constraints

- Branch `kit/unified-design` in `/cache/aif/work/kit-carterfile/carterkit-202`; commits start `[aif-r7532.9]`; end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Temp files under `TMPDIR=/cache/aif/work/kit-carterfile/tmp`, never `/tmp`.
- Test command (every task): `cd /cache/aif/work/kit-carterfile/carterkit-202 && source /cache/aif/work/kit-carterfile/tmp/tools/env.sh && /cache/aif/work/kit-carterfile/carterkit/.venv/bin/python -m pytest <tests> -q -rs`. A run is green only when the skipped count did not rise (9 today, each a missing outside tool).
- Core modules (`smart_kinds`, `smart_ui`, `smart`, `smart_run`) obey `carterkit/_core.py`: import only core modules, no `{**a}` / `[*a]` / regex flags (`scripts/phone_compat.py`), `_compat` replacements, `@dataclass` names `_fields_`.
- Control type names exactly as the JSON `type` (`statTile`, `cardList`, `segmentedControl`); no aliases in the kit.
- No tuple in the public API for position or size: keywords `row=`, `col=`, `rows=`, `cols=` only.
- The object is `layout`, never `app`. User-facing words: "smart layout", "layout logic"; never "mini app", "script" in messages a phone user sees.
- One source per fact: sizes, fields, defaults, value types come from the ControlDocs via the generator; no hand-kept copy.
- Every public name and keyword has hover text (description, type, default, example where the docs have one).
- No new house-rule code: placement (bounds, overlap, 10 rows per tab) is part of flow placement; every other rule
  comes from the kit's existing checker (`carterkit.validate`, the same one `carterkit check` runs). Giving each rule
  one definition with fixtures shared with the Swift SampleChecks and the studio's `judge.py` is its own bead in
  phase 3 (kit-guide's review point 5).
- Do not change `layout.py`, `typed.py`, `bind.py`, `hub.py`, `script.py` behaviour for existing callers in phase 1 (deletion is phase 3); additions only, except where a task names the change.

## Review Focus

1. **Ids from labels:** two controls with the same label, labels with accents or emoji, or no label (spacer, divider) must give distinct, valid ids (letters, digits, `_`; no `.`, which is a path separator) that stay the same across builds of an unchanged file. Kept values are stored by id. Pinned in Task 2.
2. **Phone closed over midnight:** a `daily=True` value last kept yesterday must open at its seed today, not show yesterday's total until the next midnight. Pinned in Task 4.
3. **Wrong value types:** `tile.value = "12"` on a number control, `True` on a number control (Python's bool is an int), `None`, a list of strings on a series. Each is refused at the assignment, with the control's label and what it takes, and nothing is sent. Pinned in Task 3.
4. **A handler that raises:** the layout keeps running, the lock is released, later presses still work, and the error is reported once with the handler's name. Pinned in Task 4.
5. **Many assignments in one handler or loop** (`for i in range(1000): tile.value = i`): one frame per loop turn carrying the last value, not 1000 frames. Pinned in Task 4.

## Files

| File | Responsibility |
|---|---|
| `scripts/gen-smart.py` (new) | Reads ControlDocs; writes `smart_kinds.py` and `smart_ui.pyi`; `--check` for freshness |
| `carterkit/smart_kinds.py` (generated, core) | Per control type: default size, wiring (receives, emits field and type), seed field, needs-seed |
| `carterkit/smart_ui.pyi` (generated) | Editor stubs: `UI` with one method per control type, a typed handle class per type, Google-style docs |
| `carterkit/smart_ui.py` (new, core) | Runtime `UI`: `__getattr__` factory onto `Layout._add` |
| `carterkit/smart.py` (new, core) | `Layout`, `Control`, tab/group scopes, flow placement, ids, wiring, values, house rules, `to_dict` |
| `carterkit/smart_run.py` (new, core) | Attach a `Layout` to a `HubCore`: handlers under one lock, frame flush, keep/daily, time/web/surfaces |
| `carterkit/_core.py` | Add the four core modules to `CORE` |
| `carterkit/script.py` | `find_layout` / `Session` accept a smart `Layout` |
| `carterkit/project.py`, `carterkit/cli.py` | One `.py` file as a project: build, check, run, new |
| `carterkit/__init__.py` | Export `Layout` from `smart` (the old builder stays importable as `carterkit.layout.Layout`) |
| `examples/start/*.py` (new) | Three start examples, built and run by tests |
| `docs/start/*.md` (new) | The kit's four start pages, one per request; every block is an example file |
| `tests/test_smart_*.py` (new) | One test file per task |

**Name collision note:** today `carterkit.Layout` is the old fluent builder and `script._is_layout` matches by class name `Layout`. Task 5 changes `_is_layout` to tell them apart by module (`type(v).__module__.endswith("smart")`); Task 6 switches the `carterkit.Layout` export.

---
### Task 1: Generator, runtime table and editor stubs

**Files:**
- Create: `scripts/gen-smart.py`, `carterkit/smart_kinds.py` (generated), `carterkit/smart_ui.pyi` (generated)
- Test: `tests/test_smart_generated.py`

**Interfaces:**
- Consumes: `carterkit.catalog.parse_all(controldocs_dir())` (keyed by doc file name, each with `type`, `fields`, `defaultSpan`, `io`, `friendlyName`, `oneLiner`, `examples`); `controls._catalog()` (the 50 placeable types).
- Produces: `smart_kinds.KINDS: dict[str, dict]`, one entry per placeable type:
  `{"span": (rows, cols), "receives": ("number", "json"), "emits": None | {"field": "action", "type": "bool", "what": "value"}, "needs_seed": bool}`.
  `receives` lists the distinct io `type`s of `receives` entries; `emits` is the first `emits` entry (its `field` is
  where the action goes, e.g. `chartConfig.datumAction`); `needs_seed` is true when every `receives` entry has type
  `json`. `smart_ui.pyi` defines `class UI` (one method per type), `class Control`, and one handle class per type
  named in PascalCase (`StatTile`, `SegmentedControl`) subclassing `Control`.

- [ ] **Step 1: Write the failing tests** in `tests/test_smart_generated.py`:
  - `test_kinds_cover_every_placeable_control`: `set(KINDS) == set(controls._catalog())`.
  - `test_kinds_values`: `KINDS["statTile"]["span"] == (3, 2)`; `KINDS["toggle"]["span"] == (2, 1)`;
    `KINDS["slider"]["emits"] == {"field": "action", "type": "number", "what": "value"}`;
    `KINDS["chart"]["emits"]["field"] == "chartConfig.datumAction"`; `KINDS["statTile"]["emits"] is None`;
    `KINDS["list"]["needs_seed"] is True`; `KINDS["gauge"]["needs_seed"] is False`.
  - `test_stub_has_every_type_and_no_blank_param`: parse `smart_ui.pyi` with `ast`; for each `UI` method: name in
    `KINDS`; docstring non-empty; it has an `Args:` section in which every parameter except `self` appears as
    `name:` followed by non-empty text.
  - `test_stub_enums_are_literals`: the `UI.gauge` parameter for an enum field in the gauge doc is annotated
    `Literal[...]` with exactly the doc's `values`.
  - `test_stub_is_fresh`: `scripts/gen-smart.py --check` exits 0.
  - `test_pyright_accepts_good_and_flags_bad` (skip only if `pyright` is not installed; install it in the venv with
    `pip install pyright` so it is not skipped): a file using `layout.ui.statTile("Glasses", value=0)` passes;
    `layout.ui.statTile("Glasses", colour="red")` and `layout.ui.gauge("x", style="nonsense")` (bad enum) report errors.

- [ ] **Step 2: Run them; expect import/attribute failures.**

- [ ] **Step 3: Implement `scripts/gen-smart.py`** (`generate() -> tuple[str, str]`, `main() -> int`, `--check`). Stub rules:
  - Method `def <type>(self, label: str = ..., *, id: str | None = None, row: int | None = None, col: int | None = None, rows: int | None = None, cols: int | None = None, value: <ValueT> | None = None, keep: bool = False, daily: bool = False, <field>: <T> | None = None, ...) -> <Handle>: ...`. `label` is required (`label: str`) unless the doc has no `label` field (spacer, divider).
  - Field types: reuse `gen-typed-controls.py`'s mapping (`pytype`, enum → `Literal`); skip fields named like the common keywords and `sync`, `action`, `position`, `span`, `defaultValue`, `type`, `id`.
  - Value type from `receives`: number → `float`, string/id → `str`, bool → `bool`, json with `shape: ["number"]` → `list[float]`, other json → `list[dict[str, Any]] | dict[str, Any]`; several receives → a union.
  - Handle class per type: `value: <ValueT>` with a docstring built from the receives' `says`; an `on` method only when `emits` is set: `def on(self, fn: Callable[[<EmitT>], Any]) -> Callable[[<EmitT>], Any]` when the emit `type` is not `string` with `what == "press"` (a button press: `Callable[[], Any]`); docstring from the emit's `title`, `says`, `also`.
  - Docstrings Google style: first line `"<friendlyName>: <oneLiner>"`, then `Args:` (fields via `field_doc` from `gen-typed-controls.py`; the common keywords' text is fixed in the generator: e.g. `rows: Height in grid rows. Default <span rows> for this control.`), then `Example:` with the first doc example converted to a `layout.ui.<type>(...)` call.
  - Share `pytype`, `field_doc`, `esc` with `gen-typed-controls.py` by importing them; do not copy.
  - `smart_kinds.py` header: `"""GENERATED by scripts/gen-smart.py from the ControlDocs; do not edit."""`; plain dict literals only (it is a core module).

- [ ] **Step 4: Run the tests; expect PASS. Also run `tests/test_core_boundary.py` (smart_kinds is not yet in CORE; Task 5 adds it).**

- [ ] **Step 5: Commit** `[aif-r7532.9] gen-smart: runtime control table and editor stubs with full hover docs`.

### Task 2: `Layout`, scopes, flow placement, ids

**Files:**
- Create: `carterkit/smart.py`, `carterkit/smart_ui.py`
- Test: `tests/test_smart_layout.py`

**Interfaces:**
- Consumes: `smart_kinds.KINDS`; `controls.control(ctype, id=..., **props) -> dict` (validates type, fields, enums).
- Produces:
  - `class LayoutError(ValueError)`.
  - `class Layout`: `__init__(self, name: str, *, id: str | None = None, version: str = "1.0.0", by: str | None = None, web: tuple = ())`; properties `name`, `id` (default: `slug(name)`; the package id prefix comes later from `carterkit config`), `version`, `ui -> UI`; `tab(title: str, *, icon: str | None = None)` and `ui.group(label: str | None = None, *, columns: int = 4, rows=None, cols=None, **group_fields)` (`columns` = its inner grid's columns; `rows`/`cols` = its own size, like any control) as context managers; `theme(*, pack: str | None = None, accent: str | None = None, appearance: str | None = None)` (a second call raises `LayoutError("theme is set once per layout; it was already set to …")`); `to_dict() -> dict` (schema 2 layout: `name`, `version`, `tabs`, wiring); `save(path: str) -> None`.
  - Controls added outside any `tab` go to an implicit first tab titled with the layout name.
  - `Layout._add(ctype: str, label, kw: dict) -> Control` (called by `UI.__getattr__`).
  - Flat settings fold into their parent object: for each keyword in `KINDS[ctype]["fold"]` (flat name -> parent field, e.g. `showLegend -> chartConfig`), `_add` moves it into `props[parent]` (merged with any `parent=` dict given; a key given both ways raises `LayoutError`). Test `test_flat_settings_fold`: `ui.chart("Sales", value=<seed>, showLegend=True)` gives `chartConfig == {"showLegend": True}`.
  - `slug(text: str) -> str`: lowercase ASCII letters/digits/`_`, accents folded (é→e), other runs → `_`, trimmed; empty → the control type in snake case. Duplicates in one layout get `_2`, `_3` in order of appearance.

- [ ] **Step 1: Write the failing tests** in `tests/test_smart_layout.py`:
  - `test_minimal_layout_dict`: `Layout("Water")` + `ui.statTile("Glasses today", value=0)` → `to_dict()` has `name == "Water"`, `version == "1.0.0"`, one tab, the control `id == "glasses_today"`, `position == [0, 0]`, `span == [3, 2]` (rows, cols as in the frontmatter), `defaultValue == 0`.
  - `test_flow_wraps_without_backfill`: in a 4-column tab add `statTile` (3×2), `statTile` (3×2), `toggle` (2×1), `slider` (2×2), `toggle`: positions `[0,0]`, `[0,2]`, `[3,0]`, `[3,1]`, `[3,3]`; then a `gauge` whose cols do not fit the rest of row 3 goes to `[5, 0]` and nothing fills the gap left of it.
  - `test_explicit_row_col_rows_cols`: `row=6, col=2, rows=2, cols=2` lands exactly there and does not move the flow cursor; overlap with an earlier control raises `LayoutError` naming both labels.
  - `test_ten_rows_per_tab`: a tab whose controls reach row 11 raises `LayoutError` whose text names the tab and says "another tab, or a group in a carousel".
  - `test_out_of_bounds`: `col=3, cols=2` in 4 columns raises `LayoutError` (sticks out past column 4).
  - `test_group_flows_on_its_own_columns`: a `group(columns=2)` places its children on a 2-column grid; the group gets no `sync`.
  - `test_unknown_field_lists_documented`: `ui.statTile("x", colour="red")` raises `LayoutError` whose text starts `statTile has no field 'colour'; documented:`.
  - `test_ids`: two "Total" labels → `total`, `total_2`; "Café ☕" → `cafe`; `ui.spacer()` → `spacer`; the same file built twice gives the same ids; no id contains `.`.
  - `test_needs_seed`: `ui.list("Errands")` with no `value=` raises `LayoutError` naming the control and showing the seed shape from the control's frontmatter io `sample` (one source; kit-guide checks its "Seeds that work" table against the same samples).
  - `test_theme_once`: a second `theme()` raises.

- [ ] **Step 2: Run; expect FAIL (no module).**

- [ ] **Step 3: Implement `smart.py` and `smart_ui.py`** (`class UI: def __getattr__(self, ctype: str) -> Callable[..., Control]` raising `AttributeError("no control type '<x>'; documented: …")` for unknown names, with close matches first via `difflib`-free prefix/edit-distance in `_compat` if needed). Flow algorithm: a cursor `(line_top, col)` and `line_height`; a control of `rows×cols` that does not fit `col + cols <= columns` moves to `line_top += line_height, col = 0, line_height = 0`; place at `[line_top, col]`; `col += cols`; `line_height = max(line_height, rows)`. Tab grid rows = the bottom of the lowest control.

- [ ] **Step 4: Run; expect PASS.**

- [ ] **Step 5: Commit** `[aif-r7532.9] smart.Layout: flow placement, ids, house rules at build`.

### Task 3: Wiring and values

**Files:**
- Modify: `carterkit/smart.py`
- Test: `tests/test_smart_values.py`

**Interfaces:**
- Consumes: `bind.listen(value_path, filter=...)`, `bind.command(name, payload=...)`, `KINDS[type]["receives"/"emits"]`.
- Produces:
  - `STATE = "state"`: the `msg_type` of the one frame the logic sends.
  - Every control whose type has `receives` gets `sync: [bind.listen(<id>, filter={"msg_type": STATE})]`; every control whose type has `emits` gets `bind.command(<id>)` (default payload `{"value": "{{value}}"}`) written at the emit's `field` path (`action`, or nested like `chartConfig.datumAction`).
  - `class Control`: `id`, `label`, `type`; `value` property; `on(fn)` decorator (returns `fn`; registers it; `on(together=True)` form returns a decorator); `keep: bool`, `daily: bool`.
  - Before the layout runs, assigning `value` changes the seed (`defaultValue`) written by `to_dict()`. While running, it marks the control changed (Task 4 sends it). Reading `value` gives the last value set or received.
  - `Control._convert(v)`: number → accepts `int`/`float` (not `bool`), returns it; string → `str` only; bool → `bool` only; json with `["number"]` shape → list of int/float; other json → `dict` or `list` that `json.dumps` accepts. Refusal raises `LayoutError("<label>: a <type> shows <says of first receive>; got <repr(v)[:60]>")`.
  - `keep=True` / `daily=True` are recorded on the control (not written into the JSON); `daily=True` without `value=` raises `LayoutError` ("daily needs a value to go back to").
  - `on` on a control whose type has no `emits` raises `LayoutError("<type> only shows values; nothing happens when it is used")`.

- [ ] **Step 1: Write the failing tests** in `tests/test_smart_values.py`:
  - `test_display_wiring`: a statTile's `sync == [{"method": "meshsocket", "type": "listen", "event": "broadcast", "valuePath": "glasses", "filter": {"msg_type": "state"}}]`, no `action`.
  - `test_input_wiring`: a toggle has both the sync and `action == bind.command("lamp")`; a chart's command sits at `chartConfig.datumAction`.
  - `test_value_before_run_sets_seed`: `t.value = 5` before running → `defaultValue == 5`.
  - `test_refusals` (Review Focus 3): on a number control `"12"`, `True`, `None` each raise `LayoutError` containing the label; on a statTile `["a"]` raises; `[1, 2.5]` is accepted.
  - `test_on_needs_an_input`: `@statTile.on` raises; `@button.on` returns the function unchanged.
  - `test_daily_needs_value`.

- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement in `smart.py`.**
- [ ] **Step 4: Run Tasks 1–3 tests; expect PASS.**
- [ ] **Step 5: Commit** `[aif-r7532.9] smart: wiring by name, typed values, seeds`.

### Task 4: Runtime: handlers, frames, keep and daily, the rest of the surface

**Files:**
- Create: `carterkit/smart_run.py`
- Modify: `carterkit/smart.py` (the `layout.*` methods delegate here)
- Test: `tests/test_smart_run.py`

**Interfaces:**
- Consumes: a `HubCore` (`LinkHub` in tests, through the recording-link pattern already used in `tests/test_script*.py`): `hub.on(control_dict, fn)`, `hub.broadcast(msg_type, data)`, `hub.store` (`get`/`set`), `hub.on_day(fn)`, `hub.every(seconds, fn, now=)`, `hub.daily(at, fn)`, `hub.on_wake(fn)`, `hub.now()`, `hub.fetch(...)`, `hub.feed(url, fn, every=...)`, `hub.shared`, `hub.peers`, `hub.files`, `hub.sensor`, `hub.toast(...)`, `hub.confirm(...)`, `hub.progress(...)`; `_compat.day_number`.
- Produces:
  - `async def attach(layout: Layout, hub) -> None`: restores kept values, registers handlers and decorators, sends one first frame, returns; `async def run_forever(layout, hub)` = `attach` then wait until the hub closes.
  - On `Layout`: decorators `every(seconds, *, now=False)`, `daily(at: str)`, `on_day`, `on_wake` record before running and register at `attach`; calls `now()`, `fetch(...)`, `feed(...)`, `toast(...)`, `confirm(...)`, `progress(...)` and properties `state`, `shared`, `peers`, `files`, `sensor` delegate to the hub and, before running, raise `LayoutError("<name> works once the layout runs: use it inside a handler")`. `state` is `hub.store` renamed. Names HubCore lacks today (e.g. a notification call) are left out, not invented.
  - Handler rules: every handler (`on`, `every`, `daily`, `on_day`, `on_wake`) runs under one `asyncio.Lock` per layout unless registered with `together=True`; sync or async handlers both work. An input's handler receives the event's `value` (already converted, and already stored as the control's `.value` without echoing a frame back); a press-type control's handler takes no argument.
  - Frames: assigning `.value` while running records `{id: value}` in a pending dict and, if no flush is pending, schedules one task; the flush sends `hub.broadcast(STATE, pending)` once and clears it. Kept controls are saved in `hub.store` under `"keep." + id` as `{"v": value, "day": day_number(today)}` after each flush.
  - Daily: at `attach`, a kept `daily` control whose stored `day` is not today starts at its seed; `hub.on_day` resets every `daily` control to its seed (one frame).
  - A handler that raises: the lock is released, the exception is logged on logger `carterkit.smart` with the handler's name, and in the app the error reaches the host the same way `Session` reports a failed `run` (one report per handler per distinct message).

- [ ] **Step 1: Write the failing tests** in `tests/test_smart_run.py`:
  - `test_press_changes_value_one_frame`: the Water file (spec's first example); simulate a press on `+1` → exactly one `state` frame `{"msg_type": "state", "glasses_today": 1}`.
  - `test_loop_of_assignments_is_one_frame` (Review Focus 5): a handler doing `for i in range(1000): t.value = i` → one frame with `999`.
  - `test_presses_do_not_lose_updates`: a handler `x = t.value; await asyncio.sleep(0); t.value = x + 1`; two presses delivered back to back → final value 2.
  - `test_together_runs_side_by_side`: two `together=True` handlers that each await an event the other sets both finish.
  - `test_input_handler_gets_value`: a toggle press with `{"value": true}` calls `fn(True)` and `lamp.value is True`, and no frame echoes it.
  - `test_keep_restores`: run, press twice, stop; a new run with the same store starts at 2 (first frame carries 2).
  - `test_daily_resets_at_midnight_and_on_stale_day` (Review Focus 2): firing `on_day` resets to the seed in one frame; a store holding yesterday's `day` opens at the seed.
  - `test_handler_error_keeps_running` (Review Focus 4): a handler raising `ValueError` once; the next press works and the value updates; the error is reported once with the handler name.
  - `test_surface_before_run_raises`: `layout.fetch("https://x")` at module level raises `LayoutError` with "works once the layout runs".
  - `test_every_registers`: `@layout.every(60)` is registered with `hub.every(60, …)` at attach.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement `smart_run.py`; wire `Layout` methods to it.**
- [ ] **Step 4: Run Tasks 1–4 tests; expect PASS.**
- [ ] **Step 5: Commit** `[aif-r7532.9] smart_run: one-at-a-time handlers, one frame per turn, keep and daily`.

### Task 5: In the app's engine

**Files:**
- Modify: `carterkit/_core.py` (`CORE` += `"smart_kinds", "smart_ui", "smart", "smart_run"`), `carterkit/script.py` (`_is_layout`, `find_layout`, `Session`)
- Test: `tests/test_smart_engine.py`

**Interfaces:**
- Consumes: `script.Session(source, link, layout=..., name=..., fetch_hosts=..., peers=..., woken=...)`; `phone.PhoneRun(path, engine=...)` with `start()`, `frames(msg_type)`, `wake(reason)`; `scripts/phone_engine/build-engine.sh` (builds the engine from `CARTERKIT_SRC`).
- Produces: `script._is_layout(v)` true for the old `layout.Layout` and for `smart.Layout`; `Session` with a smart `Layout` in the namespace and no `run` posts `{"t": "layout", "layout": layout.to_dict()}` and runs `smart_run.run_forever(layout, hub)` instead of `run(hub)`. A file with both a smart `Layout` and `run` raises `ScriptError("…: a smart layout needs no run(hub); move its body into handlers")`.

- [ ] **Step 1: Write the failing tests:** `test_session_runs_smart_layout` (CPython `Session` + recording link: a press gives one state frame); `test_engine_matches_cpython` (rebuild the engine with `scripts/phone_engine/build-engine.sh`, point `CARTERKIT_MICROPYTHON` at it; run the Water file in `PhoneRun`, press `+1` twice; the frames equal the CPython run's); `test_core_boundary` and `test_phone_engine` still pass with the new modules in `CORE`.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement; fix any phone-compat finding in the four modules (`scripts/phone_compat.py`).**
- [ ] **Step 4: Run the full suite; expect PASS with skips unchanged (9).** Update `tools/env.sh` only if the engine path changes, and say so in the commit.
- [ ] **Step 5: Commit** `[aif-r7532.9] smart layouts run in the app's engine`.

### Task 6: One file is a project: build, check, run, new

**Files:**
- Modify: `carterkit/project.py` (`load` accepts a `.py` file), `carterkit/cli.py` (`build`, `check`, `run`, `new`), `carterkit/__init__.py` (export `Layout` from `smart`; keep `carterkit.layout.Layout` importable)
- Test: `tests/test_smart_project.py`

**Interfaces:**
- Consumes: `project._run_layout_py` (runs the file on CPython in a subprocess and reads the layout); `project.build(path, out=None) -> str`.
- Produces:
  - `project.load("water.py")` with no `carter.toml` beside it: toml synthesised as `{"package": {"id", "name", "version", "kind": "layout"}, "script": {"entry": "main.py", "files": ["main.py"], "fetch_hosts": [...], "wake": [...]}}` from the `Layout`'s metadata; the file is packed as `script/main.py`. A `carter.toml` beside the file still adds package matters (privacy, gallery, keys, setup, locales, assets, update) and may not repeat `id`/`name`/`version` (a repeat is an error naming the line).
  - `fetch_hosts`: hosts of string-literal URLs passed as the first argument of `layout.fetch(`/`layout.feed(`, found with `ast`, plus `Layout(web=(...))`; a non-literal URL with no `web=` is a `check` error: "name the host: Layout(..., web=(\"host\",))".
  - `wake`: `"daily"` when `@layout.daily` or `daily=True` is used, `"refresh"` when `@layout.on_wake` is; otherwise none.
  - `project.layout_of(path: str) -> dict`: the layout dict a build of `path` (a `.py` file or a project folder) would pack, without writing a file. kit-guide's guide-check calls it to run each start example through the app's Swift layout-check.
  - `carterkit build water.py` → `water.carter` beside it; `carterkit check water.py` prints the same findings `build` would raise, in the app's words; `carterkit run water.py` runs it as a hub on this computer with layout id `<id>.hub`; `carterkit new <name>` writes one file `<name>.py` with the Water example adapted to the name.
- [ ] **Step 1: Write the failing tests:** `test_build_one_file` (the built package has `layout.json`, `script/main.py`, `sections.script`, `carter.json` id/name/version; `bundle` reader opens it); `test_fetch_hosts_from_literals`; `test_non_literal_url_needs_web`; `test_toml_may_not_repeat_name`; `test_run_uses_hub_id` (the layout `carterkit run` serves has id ending `.hub`); `test_new_writes_one_file_that_builds`; `test_layout_of_writes_nothing` (returns the same dict as the built package's `layout.json`, and the folder is unchanged).
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the full suite; expect PASS, skips unchanged.**
- [ ] **Step 5: Commit** `[aif-r7532.9] one .py file is a project: build, check, run, new`.

### Task 7: Start examples and the kit's start pages

**Files:**
- Create: `examples/start/counter.py`, `examples/start/web_gauge.py`, `examples/start/daily_total.py`, `examples/start/share.py`, and four pages `docs/start/make-it-remember.md`, `docs/start/show-a-number-from-the-web.md`, `docs/start/count-today-start-fresh-tomorrow.md`, `docs/start/share-it-with-someone.md`
- Test: `tests/test_smart_examples.py`

**Interfaces:**
- Consumes: everything above; `testing.PeerRoom` for `share.py`.
- Produces: four files under 20 lines each (excluding the docstring): a counter that remembers (`keep=True`); a gauge fed by `layout.feed` from Open-Meteo (`api.open-meteo.com`, a fixed place); a daily total with `daily=True` and a +250 button; a tally two people share through `layout.shared`. Four pages (kit-guide: one page per request, since models open the file named like the request), each with the guide's frontmatter (`id`, `title`, `answers` in the user's words, `words`, `see`), a first sentence saying what it is for, the example included verbatim, a short explanation, and `[[id]]` links to the control docs it uses (never relative `.md` links: `[[gauge]]` resolves in the app and on the website through doclinks). "Show a number from the web" and the guide's "Show a feed" link to each other under "Pick something else when". Vocabulary per the spec's table and kit-guide's words.md rows. These pages stay out of the public website ladder until layout logic ships in the App Store app (kit-guide adds them then).
- [ ] **Step 1: Write the failing tests:** each example builds with `project.build` and has no `check` findings; each is under 20 code lines; `counter` and `daily_total` run their press checks on CPython and in the engine; `share` run in a two-copy `PeerRoom` shows the same tally on both; each built example's `layout.json` has no `carterkit.validate` findings; every fenced `python` block in `docs/start/*.md` is one of the example files verbatim (test compares them); every `[[id]]` in those pages names an existing control doc or guide page.
- [ ] **Step 2: Run; expect FAIL.**
- [ ] **Step 3: Write the examples and the page.**
- [ ] **Step 4: Run the full suite; expect PASS, skips unchanged.**
- [ ] **Step 5: Commit** `[aif-r7532.9] start examples and the smart-layouts start page`.

### Task 8: Hand to kit-guide and measure

- [ ] **Step 1:** Push `kit/unified-design`; message kit-guide (atlas-32, SendMessage) the commit, the four examples, `docs/smart-layouts.md`, and the measurement asked for in the spec's "Measuring it": the six tasks × Haiku and Sonnet at low effort × 10 runs, plus the composition guard; the docs given are the new page plus the ControlDocs and the generated stubs.
      Ask for the files read per run and which pages, as the baseline recorded, and the composition guard's lopsided-tab count (line-based flow leaves holes beside taller controls).
- [ ] **Step 2:** Put kit-guide's numbers into the spec's "Measuring it" next to the baseline; commit.
- [ ] **Step 3:** Write the phase 2 plan (records on both sides) only after the numbers are in.
