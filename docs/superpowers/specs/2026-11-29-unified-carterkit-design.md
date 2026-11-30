# One carterkit: smart layouts, hubs and records in one language

Date: 2026-11-29. Bead: aif-r7532.9. Author: kit-carterfile, with kit-guide (LLM layout guide).
Status: approved by Carter 2026-11-29 ("go forth"); docs side agreed with kit-guide.

## Why

Carter, 2026-11-29: "the bottom level of this needs to unify the layout language, the DB language (i.e built-in
support on regular hubs too?), the scripting language, etc... It needs to all share things, be easy to maintain and
add onto, share a single unified documentation that humans and AI can read, and it needs to all exist under the
'carterkit' umbrella, without being bloated." The floor must be so low that an LLM makes simple things from a
one-line ask; the ceiling must let someone with Python go as deep as the app allows. "Don't worry about past
practices." It must fit the `.carter` package format.

What this week showed:

- Thirteen packages built by agents failed on wiring, not logic: `listen=`/`send=` value paths, the exact value
  shape each control wants (a key-value table given pairs instead of rows), handlers that run side by side and lose
  a write, push versus broadcast, a separate `carter.toml`.
- kit-guide's evaluation: models write clean layouts from the guide's real control names (39 of 40) and do badly
  with the connector's 15 simplified kinds (4 or 5 of 9). The easy level should use the names models already know.
- An inventory of today (2026-11-29): seven ways to write a layout (raw JSON, `Layout`, `build`, `typed`, `bind`,
  `infer`, the connector spec), two hub classes (`Hub`, `LinkHub`) over one shared core, three ways to keep records
  and none on a computer hub, ten names that mean different things in different places ("store" three, "shared"
  two, "hub" six), and documentation in at least seven sets with three copies of the guide.

## Goals

1. **One language.** One Python model for a layout, what its controls show, what happens when they are used, what
   it remembers and the records it keeps. The same file runs as a smart layout in the app or as a hub on a computer.
2. **Low floor.** A useful smart layout in about five lines, one file, no settings file, no wiring. The common
   mistakes cannot be written: they are build errors that say what to do.
3. **High ceiling.** Everything the app and the kit can do today stays reachable from the same file: time, the
   web, files, sensors, other people's copies, background wake, notifications, hub-only powers.
4. **Records where the logic runs** (Carter's choice B). A smart layout's records live on the phone; a hub's records
   live in a database file beside the hub. One API and one query language for both, so code moves unchanged.
5. **One documentation set** for people and AI, one source per fact, every example executed by a check.
6. **Smaller kit.** The result has fewer modules, fewer public names and fewer doc pages than today.
7. **Fits `.carter`.** Building the file gives an ordinary package that the 2.0.2 app already opens.

## Non-goals

- No change to what the app reads: layout JSON (schema 2) stays the wire format. The app learns only what records
  need (see Records).
- No new runtime: the engine, `hubcore` and the transports stay; this is the authoring layer and the docs.
- Not a visual editor; not a new control set.

## Anti-goals (it fails even if it works when)

- A third vocabulary appears beside the JSON names and the guide's words.
- The easy level and the full level are two APIs that drift: the easy level must be the full level with defaults.
- The kit grows: a new layer on top of the four layout APIs instead of replacing them.
- Docs say one thing and the code another (every example is run).
- User-facing words drift from "smart layout" / "layout logic" (App Review framing, see the 2.0.2 note).

## Constraints

- The logic runs in MicroPython 1.24 inside the app (4 MB, no `datetime`, no `re` flags, no `{**a}`; carterkit's
  core rules in `_core.py`). The app-side half of the kit must stay inside those rules.
- One source per fact: control fields, value shapes, sizes and colour slots live in the ControlDocs frontmatter;
  everything else is generated from it (typed controls, schema, capabilities, guide tables, the API reference).
- Layout logic stays switched off in shipped apps until Carter turns it on (after the iPhone 11 Pro measurement below);
  the fast path (see Behaviours) is what makes simple layouts work on phones until then.
- carterkit is the umbrella for the language and the published docs: one tree to read, two homes to write. Each
  fact lives next to the code that makes it true and the tests that check it, so a control change stays one commit
  and one check (kit-guide's review). App facts (control frontmatter and pages, the layout schema, house rules, the
  guide's composition pages) stay in CAR-TER; kit facts (the Python API, records, CLI, running as a hub, the Python
  halves of the start pages) live in carterkit. carterkit's docs build assembles both into the one tree from the
  pinned ControlDocs it already vendors (`sync_controldocs.py`). Vendored renders are fine (generated, never
  edited); hand-edited forks are deleted.

## Approaches (Carter picked 1)

1. **One Python kit whose nouns are the layout's own nouns.** Typed constructors per control type, generated from
   the docs, with the house rules as defaults; values and events wired by name; one runtime for phone and computer;
   records where the logic runs; JSON written out. Picked: one vocabulary (the one models already use well), the
   wiring mistakes become impossible, and it replaces four APIs instead of adding one.
2. **JSON stays the layout language; a small Python layer refers to controls by id.** Least churn, but it keeps two
   languages joined by hand-written ids and value paths, which is where this week's bugs came from.
3. **A new simplified spec language as the easy level** (like the connector's kinds). Dropped: evidence says worse.

## The model

### One file is a project

```python
from carterkit import Layout

layout = Layout("Water")
glasses = layout.ui.statTile("Glasses today", value=0, keep=True, daily=True)

plus = layout.ui.button("+1")

@plus.on
def drink():
    glasses.value += 1
```

- `Layout(name, *, id=None, version="1.0.0", by=None)`: the package. `id` defaults to a stable slug of the name under
  the author's prefix (`carterkit config`), so nothing else is required.
- `carterkit build water.py` → `water.carter`. `carterkit run water.py` → runs it as a hub on this computer, driving
  the phone. `carterkit check water.py` → the house rules and the logic rules, in the app's own words.
  `carterkit new` writes this file, not a folder.
- A folder project is the same file plus what one file cannot say: `carter.toml` becomes optional and holds only
  package matters (privacy, gallery, keys and the setup questions that fill them, locales, assets, update rules).
  Anything `Layout(...)` can say, `carter.toml` does not repeat.

### Layout: the control types are the vocabulary

- `layout.ui.<type>(label, **fields)` for every placeable control in the ControlDocs (about 50), named exactly as the
  JSON `type` (`statTile`, `gauge`, `toggle`, `cardList`, `heatmap`). Generated from the frontmatter: each field is a
  typed keyword with its documented default; unknown keywords are errors listing the documented ones.
- Structure: `with layout.tab("Today"):`, `with layout.ui.group("Weather"):` (a group has no value of its own and
  takes no sync), `layout.theme(pack=..., accent=...)` once per layout.
- **Placement by flow**: controls fill the 4-column grid in reading order at each type's `defaultSpan` from its
  frontmatter (labelled inputs are already two rows there: toggle and statusLight [2,1], stepper, picker, slider,
  datePicker and segmentedControl [2,2]). The frontmatter is the only source of sizes; where the guide's "Sizes that
  work" asks for more (a hero control at full width), that goes into the frontmatter first, not into the kit.
- Overrides are keywords only: `row=`, `col=`, `rows=`, `cols=`. No tuple exists anywhere in the API, so neither
  `[x, y]` nor `[rows, cols]` can be transposed.
- A control that does not fit the rest of a row wraps to the next row, with no backfill (reordering surprises
  authors); `check` warns about the hole it leaves. Inside a group, flow uses the group's own `grid.columns`.
- **House rules at build**: grid bounds, the 10-row limit per tab (the error names the tab and the way out: another
  tab, or a group in a carousel), one accent, a seed for every display that needs one, contrast of the chosen pack.
  Each failure is an error naming the fix, in the connector's option-error shape ("statTile has no field 'color';
  documented: tint, …").
- **One definition per house rule.** Today the rules exist in the Swift SampleChecks and the studio's `judge.py`, and
  they have already disagreed once (the accent rule, found only by the eval). The build checks are not a third copy:
  each rule has one id and its parameters (e.g. the status hue ranges) in the style-rules data, and one shared set
  of fixtures that every checker must judge the same way, tested in CAR-TER where the Swift checker and carterkit
  both run.
- The constructors are the full level too: every documented field is reachable, so there is no second builder.
  JSON stays writable by hand with the same names, and `carterkit check` gives it the same rules.

### Editors: every name explains itself

Carter, 2026-11-29: "keep in mind the type generator stuff that auto fills out properties and definitions on like
VScode. I don't want like blank things on hover... people should be able to understand what everything does."

- **No blank hover.** Every public name (each `layout.ui.<type>` constructor, each of its keywords, each `layout.*`
  method and property, `.value`, `.on`, each records method and query keyword) has a description, its type, its
  default and, where the docs give one, a one-line example. A check fails the build of the kit when any public name
  or keyword lacks one.
- **Generated from the same source.** The control constructors' descriptions, types, defaults and allowed values
  come from the ControlDocs frontmatter and prose (the field tables, `io` shapes, states), so the hover says exactly
  what the control doc says. Hand-written names (`Layout`, records, time, web) carry their docs in the kit's source.
- **Real types, not `Any`.** Allowed values are `Literal[...]` (so `formatValue=` completes `"percent"`,
  `"decimal:1"`...), value shapes are named types (`ListRow`, `KeyValueRow`, `ChartSeries`) so `.value` completes
  its fields, colours and icons are typed strings with the documented slots, and handlers' arguments are typed per
  control (`on(text: str)` for a text box, `on(row: ListRow)` for a list tap).
- **Shipped as stubs.** The kit ships `.pyi` stubs (PEP 561, `py.typed`) generated with the constructors, so VS Code
  (Pylance) and other editors show the full docs on hover and complete fields, while the runtime copy that goes into
  the phone's engine stays small (docstrings do not cost the 4 MB engine anything).
- **Checked like the docs.** The stub generator runs in the kit's tests; a test opens the stubs with a type checker
  (pyright) on every start-page example and every template package, so a wrong field or shape shows as an editor
  error, not a phone surprise.

### Values and events: wired by name

- A constructor's `value=` is the starting value (the JSON's `defaultValue`, the guide's "seed"), written into the
  layout so the control is never empty before the logic runs. `.value` is the live value.
- Every control has `.value`, typed from its doc's `io` shape (a key-value table takes rows or a dict; a list takes
  rows with the fields its template uses). Assigning converts or refuses with a message, at the moment of
  assignment, in both engines.
- Decorators are a name or a dotted name: the phone's MicroPython has no PEP 614 decorator expressions, so a
  control is named first (`plus = layout.ui.button("+1")`, then `@plus.on`); `check` refuses the one-line form.
- `@control.on` receives what the person did (a press, a new slider value, a submitted text, a tapped row).
- The kit writes the wiring into the layout: every control listens to the app's frame at its own id; every input
  sends its event under its own id. Authors never see `listen`, `send`, `msg_type` or `valuePath`. A frame carries
  only what changed.
- `shared=True` keeps a control's value in `layout.shared`: every copy of the layout shows the same value (refused with `keep`, which it already implies, and with `daily`). `@layout.on_start` runs once per run after restore, before the first frame. `@layout.feed(url, every=..., into=control)` gives the control its own stale look (`staleAfter`, `timestampPath`).
- `keep=True` remembers a value on this device and restores it at the next opening; `daily=True` resets it at the
  device's midnight (`on_day`). Handlers run one at a time unless an author asks for `@x.on(together=True)`, so a
  read-change-write cannot lose an update.
- Hand-written JSON and other hubs (an ESP32, a bridge, someone's server) still wire by `sync` paths and actions.
  The "values and events" concept page teaches both halves: by name in the kit, by path in JSON.
- The rest of today's surface is reached from `layout`: `layout.every`, `layout.daily`, `layout.on_day`, `layout.now`,
  `layout.fetch`, `layout.feed`, `layout.files`, `layout.sensor`, `layout.on_wake`, `layout.notify`, `layout.confirm`, `layout.toast`,
  `layout.sheet`, `layout.progress`, `layout.state` (key-value, this device), `layout.shared` (values every copy keeps),
  `layout.peers` (the other copies). These are today's `hub.*` behaviours renamed once (see Vocabulary).

### Behaviours: one form that people and the app both write

Carter, 2026-11-29, after kit-guide's measurement showed every simple Python answer doing nothing on an App Store
phone (layout logic off) while the JSON answers worked: "maybe we make these things all defined like the python, but
when the user is adding those behaviours in the app, it writes the python in the backend side, then makes that what
is ran? which means we're baking the layout logic in, while keeping is distinct" — then "that sounds good, continue
on. i want everything unified and documented".

- **Every behaviour is Python**, whoever writes it: a person, a model, or the app's own editor. There is no separate
  JSON-only or app-only way to say what a control does.
- **Two forms in one file, kept distinct:**
  - **`does=` and `source=`**, the shared form: a control says what it does with a closed set of documented actions,
    and what it shows with a documented source. `plus = layout.ui.button("+1", does=glasses.add(1))`,
    `layout.ui.toggle("Lamp", does=lamp.toggle())`, `does=[total.add(250), note.set("")]`,
    `layout.ui.gauge("Outside", source=layout.web(URL, path="current.temperature_2m", every=900))`. The app's editor
    writes exactly this form when someone adds a behaviour by tapping, and reads it back to edit it.
  - **Handlers** (`@plus.on`, `@layout.every`, `@layout.on_day`, ...) for everything else. Written by hand; the app
    shows them as "written by hand" and never rewrites them.
- **Round trip:** the app changes only control declarations and `does=` / `source=` expressions in the closed form;
  every other byte of the file is kept as it was.
- **What runs (fast path, my call):** where an action or source is one the app performs itself (a kept number's set,
  increment, decrement, toggle; records' insert, update, delete; an http source with a value path and interval; a
  day bucket), `build` writes it as the app's own action or sync in `layout.json`. A layout whose behaviour is only
  that carries no logic to start, works on every phone today, and costs no engine. Handlers run as layout logic.
  The meaning is the same either way; `check` says which ("runs on every phone" or "uses layout logic: handler
  drink").
- **One grammar, documented once:** a generated reference page, "What a control can do", lists every action and
  source: its meaning, arguments, the controls it applies to, and the app action it becomes. Each action has a
  fixture (source line → expected `layout.json` fragment → expected behaviour) that the kit's tests and the app's
  parser tests both run, so the kit and the app cannot drift.
- **Layout logic for everyone, later:** the aim is layout logic on in a release. Python the app's editor writes on
  the phone from the person's own taps is their own work; downloaded packages from other people still need Carter's
  signature (`TemplateSignature.scriptSigners`). Turning it on is Carter's call after measuring on the iPhone 11 Pro:
  engine start, memory per open layout, and battery over an hour with a layout that ticks.

### Records: where the logic runs (B)

```python
readings = layout.records("readings", when="date", temp="number", note="string")

log_button = layout.ui.button("Log")

@log_button.on
def log():
    readings.add(when=layout.now(), temp=thermometer.value)

layout.ui.chart("By day", source=readings.view(group="when:day", total="temp:avg"))
layout.ui.list("Latest", source=readings.view(order="-when", limit=20))
```

- **Only bindings the app already reads** (builder check, my call): rows feed a list or carousel, an aggregate feeds
  a single value, a `groupBy` feeds a chart. Anything else is a build error that names the form that works. No new
  app work for charts (no x/y fields, no hour buckets); a finer chart is the logic's job (`chart.value = ...`) and
  then needs the logic running, which `check` says.
- **On a hub, records replace the chart history ring** (`hub.history`, `hub.record`, `history_query`, a SQLite
  ring in `history.py`): one records API, served to the phone's charts and lists the same way. `history.py` joins
  "What goes away" once phase 2 lands.

- `layout.records(name, **fields)` declares a table: field types are today's local-store types (string, number,
  integer, bool, date, json) with their options. `add`, `update`, `delete`, `rows(where=..., order=..., limit=...)`,
  `count(...)` and `view(...)` use the local store's existing query stage (where / orderBy / groupBy / aggregate /
  limit), so there is one query language.
- **In the app** (smart layout): the table becomes a `type: "local"` collection in the layout, kept by the app's
  store as today; controls bound to `view(...)` read it directly (sync method `local`), so lists and charts work even
  while the logic is not running. The logic reaches the same table through `local.*` requests that the app answers
  for the layout's own logic without the studio consent sheet (app work, listed below).
- **On a hub**: the table is SQLite (Python's `sqlite3`) in the project's `.carterkit/` folder, with the same stage
  evaluated in SQL. Controls bound to `view(...)` are served by the hub over the paged list protocol the kit already
  has (`pages`), so they fill as the phone scrolls. A Pi logs all night with no phone near.
- Seeds: `layout.records(..., seed="readings.csv")` or `[data]` in a folder project, built into the package's data
  section as today.
- Moving between the two is a change of where the file runs, not of its code.

### One runtime

`Layout` wraps today's `HubCore`. The two outer classes (`Hub`, `LinkHub`) become two transports behind it: the in-app
link (smart layout) and the computer link (relay, direct link or loopback). A feature that only a computer has (its
files, its long-running services, installing a layout on a phone) is on `layout.computer` and is refused with a plain
message when the same file runs in the app, so a smart layout cannot reach for it by accident.

Builder-check calls (mine, 2026-11-29):

- **Layouts the kit did not write keep working.** `Layout.from_json("layout.json")` gives the same handles over an
  existing layout's ids, driven through the control's own `sync` paths and actions (today's `HubCore.push` / `on`
  already do this). Hand-written and connector-built layouts and the layouts on Carter's phone are not rewritten;
  the workspace bridges (tmux, cider, printer, drive, companion, duo, asc-stats) move to `Layout` / `from_json` in
  step 3. carter-cloud's imports of `grid`, `validate`, `theming` and `catalog` are not authoring APIs and stay.
- **One file, two places: two layouts.** A file built as a package and the same file run as a hub are separate
  layouts on the phone (the hub run's id is the package id plus `.hub`), so neither replaces the other and no data
  is overwritten. Records and kept values stay where they were written; moving them (export/import) is not in this
  project.
- **The template packages finish on today's API** and move in step 3, each keeping the picture Carter reviewed
  (explicit `row=`/`col=` where flow would differ), checked by new simulator pictures beside the old ones.

### The package

`carterkit build` writes an ordinary `.carter`:

| From the file | In the package |
|---|---|
| `Layout(name, id, version, by)` | `carter.json` bundle block |
| `layout.ui...` and tabs | `layout.json` (schema 2), with the wiring the kit wrote |
| `layout.records(...)` | `layout.json` `sources` (a `local` source) |
| seeds | the package's data section |
| the file and its own modules | `script/` (entry `main.py`) |
| `layout.fetch` / `feed` hosts used | `project.script.fetchHosts` (read from the code, confirmed by `check`) |
| `layout.on_wake` / `daily` | `project.script.wake` |
| logic present | `sections.script.required = true`: a reader without layout logic says "needs a newer app" |

Nothing in the format changes. A package without logic (only `layout.ui`) builds without a `script/` section.

### Vocabulary (one list, lint-enforced in the docs and in the kit's public names)

| Word | Means | Replaces |
|---|---|---|
| smart layout | a layout with its own logic (user-facing) | mini app, script package |
| layout logic | the Python part (user-facing) | script |
| layout | the whole document; `layout = Layout("Water")` is that document with its logic, as authored | project, app object, `Layout` fluent chain |
| the app | CAR-TER on the phone, only | (the object is never called "app") |
| hub | the server a layout talks to (words.md's meaning). A layout file run on a computer is one kind of hub; ESP32s, bridges and other people's servers are hubs too | Hub, LinkHub, hub.py as a class name |
| seed | a control's starting value, `value=` in the kit, `defaultValue` in JSON | defaultValue (for authors), sample |
| value | the live value, `.value` | pushed value |
| sync | how hand-written JSON and other hubs wire a control to a path (JSON authors only) | listen, valuePath (in the kit) |
| control, `.value`, `.on` | a control, what it shows, what it does | push, send, listen, broadcast_request, valuePath |
| `layout.state` | small key-value memory on this device | hub.store, FileStore |
| `layout.records` | tables with queries | local source, hub.data, `[data]`, local.* |
| `layout.shared` | values every copy of the layout keeps | hub.shared (the local-store namespace keeps "shared" only inside records options) |
| package | the built `.carter` | bundle, template package (for the file) |
| does | what a control does when used, in the closed action form (`does=glasses.add(1)`) | action, local_op, command (for authors) |
| handler | hand-written Python that runs when something happens (`@plus.on`) | callback, run(hub) |

kit-guide's `words.md` becomes the one list; the lint checks the guide, the docs, the kit's docstrings and the app's
user-facing strings against it.

## Documentation: one tree

Spine (kit-guide's design, from its evaluation):

1. **Start pages, named the way people ask** ("track a habit", "show a feed", "keep records", "make it remember",
   "share it with someone", "run it on a computer"). Each has a minimal file to copy, the short check, and links
   down. Today's purpose pages are the base; tutorials become worked examples here.
2. **Concept pages** in the one vocabulary: compose, look, values and events, records, time, the web, sharing,
   packages.
3. **Reference, generated**: one page per control (today's control docs), the Python API (from the same
   frontmatter plus the kit's docstrings), the JSON schema, the wire protocol (maintainers only).

Rules: one source per fact; every example runs in a check (a Python block builds and passes the house rules, a
`json` block opens, a `wrong` block fails), in CAR-TER's pytest, where carterkit and the Swift layout-check both
run; maintainer pages are kept apart so models are not routed to them.

Homes (see Constraints): app pages are written in CAR-TER, kit pages in carterkit; carterkit's docs build
assembles the one tree. The app bundles only its own pages, as today. The connector (`get_catalog('guide:<id>')`),
pip users and the website read the assembled tree. The website renderer exists (CAR-TER branch
`kit/0ar9c.3.1-web`, `gen-guide.py web OUT`: raw markdown plus an `llms.txt` ladder, open to crawlers, approved by
Carter 2026-11-29) and renders whatever pages the tree holds.

Folded in or deleted: kit `docs/*.md` (into concepts and start pages), `dev-guide/` (into "run it on a computer"
and the protocol reference), tutorials (worked examples on the start page they serve), the hand-edited guide fork
(`tpl/guide`), `PROTOCOL.md` (into the protocol reference). Any page that restates control fields is replaced by
the generated one.

## What goes away (the kit gets smaller)

- Layout APIs: `layout.Layout` fluent chain, `build`, `typed` as a public module, `bind` as a public module, `infer`,
  `codegen` → one generated `layout.ui` (the generator stays, private).
- Hub classes: `Hub` and `LinkHub` as public classes → transports behind `Layout`.
- Records: `client.local_*` for authors, `hub.data`, `hub.store` → `layout.records`, `layout.state` (the studio verbs stay
  as protocol, not API).
- Commands: `codegen`, `drive`, `add-hub`, `local ...` fold into `new`, `run`, `check`, `build`.
- Docs: as above. Target: public names down by half, doc pages down by a third, kit lines down.

## The connector (claude.ai)

Its 15 kinds become aliases resolved onto `layout.ui` constructors (a % with a range becomes a gauge), and its option
errors come from the same generated metadata. It keeps sending layout JSON change sets to the phone, built with the
kit internally (builder check, my call): it does not send Python or packages, since their logic runs only for
signed packages. Its good ideas stay: intent resolution, fuzzy matching to documented names, errors that list
options. carter-cloud is deployed separately; deploying it and the website needs Carter's go ("nothing published
untested").

## App work this needs (next build, behind the layout-logic switch)

- Answer `local.*` for a layout's own logic (no consent sheet; that layout's collections only).
- Start a smart layout's peer link in the Room it is shared in (bead aif-r7532.11).
- The editor writes and reads the `does=` / `source=` form: a parser and writer for the closed grammar, run against
  the shared fixtures, and a "written by hand" view for handlers (later phase, its own design).
- Layout logic on for everyone: Carter's call after the iPhone 11 Pro measurement.

## Measuring it

kit-guide's harness scores six tasks before and after (a counter that remembers, records to add and tick, a web
value on a gauge, a computer hub driving the phone, a smart layout with a daily total, a shared list) on: opens and
passes the house rules, wiring works (the kit's package harness on CPython and in the engine), lines written.
**Baseline** (kit-guide, 2026-11-29; Haiku and Sonnet 5.5 at low effort, 2 runs each, 24 answers; write-up
`/cache/aif/work/kit-guide/eval/wiring-baseline/RESULTS.md`, tools in workspace `tools/guide-eval`):

| Task | works (Haiku a/b, Sonnet a/b) | opens | median lines | median pages read |
|---|---|---|---|---|
| counter that remembers | 4/4 | 4/4 | 67 | 5 |
| records, tick off | 4/4 | 4/4 | 89 | 4.5 |
| gauge from a web API | 3/4 | 3/4 | 38.5 | 4 |
| hub on a computer | 4/4 | 4/4 | 59.5 | 9.5 |
| smart layout, daily total | 4/4 | 4/4 | 49.5 | 7.5 |
| shared records | 0/4 (3 partial) | 4/4 | 97 | 11 |

What it says: simple asks already work, but at 38–89 lines; the gain to show is under 20. Wiring mistakes seen:
a push to a control with no sync (empty list), a computer hub declared as a package (`pathlib` refused; nothing
told the two `run(hub)` forms apart), no name/version, column-first positions; the design removes all four.
Sharing is the biggest gap and mostly a docs gap: none of the four used `hub.shared` / `hub.peers`, one read the
sharing page, all four built a computer hub both phones scan. So the "share it with someone" start page and its
example are in phase 1 and measured first.

- **Clean** means: it opens, it has no house-rule findings, and its wiring passes the harness.
- Reported per model, with Haiku at low effort as the floor model and Sonnet at low effort beside it.
- **Success:** every task clean in at least 9 of 10 runs per model, and the median file under 20 lines for the first
  three tasks. That is 120 runs per measurement (6 tasks × 2 models × 10); a move of one or two clean results
  between single runs is noise, so nobody reads one run per task.
- **Guard:** the composition eval (the 10 layout prompts, 19/20 and 20/20 today) must not get worse when models
  write Python. Flow placement could cost groups and hero controls while the checks still pass.
- Also measured: the website path (`llms.txt`), and how many pages a model reads (3–8 today; a start page that
  needs more is a regression).

**Phase 1 result** (kit-guide, 2026-11-29, kit cf478d0, 10 runs per model; write-up
`/cache/aif/work/kit-guide/eval/p1/RESULTS.md`). Clean (Haiku | Sonnet) and works on today's phone alone:

| Task | clean | works today (yes/partial/no) | median lines | pages read |
|---|---|---|---|---|
| counter | 10 \| 10 | 0/10/0 \| 10/0/0 (Sonnet wrote JSON) | 13 \| 67 | 8.5 \| 3 |
| records | 2 \| 8 | 8/1/1 \| 10/0/0 (mostly JSON) | 68.5 \| 86 | 9 \| 5 |
| gauge from the web | 9 \| 10 | 2/8/0 \| 0/10/0 | 8 \| 8 | 4 \| 2 |
| hub on a computer | 2 \| 5 | 5/0/5 \| 5/0/5 | 63.5 \| 78 | 12.5 \| 10 |
| daily total | 10 \| 10 | 10/0/0 \| 10/0/0 | 8 \| 8 | 6.5 \| 4 |
| shared | 9 \| 9 | 0/9/1 \| 0/9/1 | 32 \| 36.5 | 13 \| 8 |

The page named like the request decides the answer (read on 20/20 runs for gauge, daily total and sharing). Daily
total is the clear win (8 lines against 49.5, every one resets). Sharing now uses `shared=True` (19/19, baseline 0/4)
and states its limit. But all 29 Python answers to the first three tasks do nothing on an App Store phone (logic off),
which led to the Behaviours section. The hub regressed (10/20): no start page said `carterkit run` is the hub.
Composition with Python required: Haiku 11/20, Sonnet 16/20 built, each failure where the Python differs from the
JSON the docs teach (hyphen ids, chat with no seed, `appearance` as an object); flow made slightly more lopsided tabs
and fewer hero tabs.

## Order of work

1. `Layout`, generated `layout.ui`, values and events, keep/daily, one-at-a-time handlers, `build`/`run`/`check` for one
   file; start pages for the first three tasks. Measure. (Done 2026-11-29; results below.)
1b. `does=` / `source=` with the fast path, `check` saying what runs where, the "What a control can do" reference
   and its fixtures; start pages rewritten to the closed form where it fits. Measure with both of kit-guide's
   columns (clean, and works on today's phone alone).
2. Records on both sides; the app's `local.*` answer for own logic; the records start page. Measure.
3. Move the 13 template packages, the tutorials and examples to the new form; delete the old APIs and pages.
4. The connector's kinds as aliases; the website from the one tree; the lint over every surface.
5. Measure again; write down the numbers.

## Left to the builder

- Which of the guide's size rules move into the frontmatter, and the exact defaults per control type (the
  frontmatter is their only home).
- How the generated API reference pages are laid out (the stubs and their hover text are decided above).
- How `check` reports a value-shape refusal found by running the logic's tests.
- The SQLite schema details and migration when a table's fields change.

## Decided by Carter

- Approach 1 (2026-11-29); records where the logic runs (B); "smart layout" as the user-facing name; past practices
  are no constraint; it must fit the `.carter` format; every public name has full hover docs and real types in
  editors (no blank hover).
- 2026-11-29: every behaviour is Python; the app's editor writes a closed `does=` / `source=` form it can read back;
  hand-written handlers stay separate; layout logic on for everyone later (his call, after measuring); "everything
  unified and documented". The fast path for simple actions is my call within that.
