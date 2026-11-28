# Core and host

carterkit is one package in three layers. A layer uses the ones above it in this list and
never the ones below.

| Layer | What it is | Runs |
|---|---|---|
| **core** | what a layout needs: build it, describe its logic and data, check it, drive its controls | on a computer and inside the CAR-TER app, from the same files |
| **host** | serving a layout from a computer to a phone: the hub, the relay, the direct link, encryption | on a computer |
| **tools** | the command line and what it calls: project folders, `.carter` files, starters, generators, the explorer, tutorials, the pager | on a computer |

A script in a `.carter` package uses the core exactly as a script on a computer does.

`pip install carterkit` gives all three. `import carterkit` loads nothing until you use it,
so a script that only builds a layout never loads the hub or the network code.

## Which module is which

`carterkit/_core.py` names every module's layer (`CORE`, `HOST`, `TOOLS`), and
`tests/test_core_boundary.py` fails when a module is in none, or when one reaches down:
core never imports tools, and loads host code only when asked to serve; host never imports
tools. A new module has to say where it belongs.

The core today: the layout builder and typed controls, the validator, derive, conditions,
forms, local data, bindings, glance, patches, canonical JSON, notification targets, and the
script side of a hub (`hubcore`, `link`, `script`).

Two authoring modules cannot run in the app (`COMPUTER_ONLY` says why): `declare`, whose
class style needs class keyword arguments, and `drive`, which checks demo scripts at
build time. A package ships what they produce.

## One hub, two transports

A script's hub is core. `hubcore` (push, on, fill, fetch, store), `hubcore_extras`
(`confirm`, `pages`, `open_sheet`, `close_sheet`) and `hubcore_surfaces` (`progress`,
`toast`, `haptic`, `log`) are one implementation that both hubs inherit: `carterkit.Hub` on
a computer and `carterkit.link.LinkHub` beside the layout (in the app, under
`carterkit run --phone`, in tests). They differ in a few hooks, for example `_hub_route`,
"hand this message to the app and give me its reply": the computer's hub sends it through
the relay, the script's hub posts a `route` call on its link. A script cannot tell which
hub it has. See `docs/scripts.md`.

What stays on the computer's hub only (`hub_extras`, `hub_surfaces`): the `*_sync` calls
for other threads, `LogStream.handler()` for Python's `logging`, the resend on reconnect,
and the customization store.

## Rules for core code

The app runs the core on MicroPython, which is a smaller Python. Core code:

- does not use `{**a, "k": v}`, `[*a, x]`, `match`, or positional-only `/` arguments.
  `carterkit._compat` has `merged`, `hexdigest`, `is_ascii` and `is_whole` for the common cases;
- does not use `uuid`, `inspect`, `time.monotonic`, `asyncio.Future`, `loop.call_later` or
  `self.__dict__`: `_compat` has `random_hex`, `is_awaitable`, `monotonic`, `awaiting` and
  `cancel_task`; wait on an `asyncio.Event` and keep the result beside it;
- imports, at the top of the file, only other core modules, modules MicroPython has, and
  the stand-ins in `carterkit/_phone/`;
- reads the control vocabulary through `carterkit._resources`, never from a file;
- names the fields of a `@dataclass` in `_fields_`;
- does not compare or combine dict views (`a.keys() == b.keys()`, `s & d.keys()`): use `set(d)`;
- does not rely on `isinstance(True, int)`: MicroPython's `bool` is not an `int`.

`python scripts/phone_compat.py` reports every module against these rules.
`tests/test_core_boundary.py` enforces them.

## What the phone runtime supplies

- The stand-ins in `carterkit/_phone/`: small versions of `typing`, `copy`, `functools`,
  `dataclasses`, `datetime`, `urllib.parse`, `unicodedata` and a full `re`. MicroPython's
  own `re` mis-matches patterns such as `a{2}` without an error, so it is replaced.
  `tests/test_phone_re.py` checks the replacement against CPython on every pattern in
  the package.
- `_boot.py`, run first: built-in names MicroPython lacks.
- One engine patch, `scripts/phone_engine/ordered-dict.patch`: dicts keep insertion order.
  Without it results differ (link query order, patch diffs). It makes lookups in very
  large dicts slower (a 2,000-key dict: about 4x); a proper ordered hash can replace it.
- The control vocabulary, compiled on a computer by `_resources.compile_vocabulary()`
  (about 600 KB of JSON today) and installed with `_resources.set_provider(...)`.
- Unicode normalisation for non-ASCII object keys, through `unicodedata.set_host(...)`.

## Proving it

`tests/test_phone_engine.py` runs one probe script on both engines and compares every
line: bindings, forms, glance, conditions, derive, patches, canonical JSON and digests, a
layout built with `Layout`, and full validation of the starter kits and tutorials.

It needs a MicroPython binary:

    scripts/phone_engine/build-test-engine.sh        # prints the path
    CARTERKIT_MICROPYTHON=<path> pytest tests/test_phone_engine.py

Without one the test is skipped, so a difference between the engines can go unseen. The
release gate should always have the binary.

`tests/test_phone_script.py` runs whole scripts the same way: one script, both engines, the
same frames, store and results. It also covers the package rules (declared hosts, no
files or sockets, a memory limit).

## Not done yet

- The engine has only been run on Linux. The iOS build and the app-side host are not built:
  the app must answer the link's messages (`carterkit/link.py`) and build an engine that
  contains exactly `ENGINE_MODULES`.
- The probe covers the main paths, not the whole test suite. More of the existing tests
  should move into it.
- Memory and speed are measured on the Linux test engine only: with the core loaded from
  source the engine holds about 2.1 MB (1.6 MB of it the control vocabulary) and a small
  script runs in a 3 MB heap; loading takes about 0.2 s. Not measured on a phone. Loading
  the vocabulary one control type at a time would cut most of the 1.6 MB.
