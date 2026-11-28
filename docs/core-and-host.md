# Core and host

carterkit is one package in three layers. A layer uses the ones above it in this list and
never the ones below.

| Layer | What it is | Runs |
|---|---|---|
| **core** | what a layout needs: build it, describe its logic and data, check it, drive its controls | on a computer and inside the CAR-TER app, from the same files |
| **host** | serving a layout from a computer to a phone: the hub, the relay, the direct link, encryption | on a computer |
| **tools** | the command line and what it calls: project folders, `.carter` files, starters, generators | on a computer |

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

One build-time module cannot run in the app (`COMPUTER_ONLY` says why): `drive`, which
checks demo scripts when a package is built. A package ships what it produces.

## One hub, two transports

A script's hub is core. `hubcore` holds it all: push, on, fill, fetch, store,
`confirm`, `pages`, `open_sheet`, `close_sheet`, and the surfaces (`progress`,
`toast`, `haptic`, `log`). It is one implementation that both hubs inherit: `carterkit.Hub` on
a computer and `carterkit.script.LinkHub` beside the layout (in the app, under
`carterkit run --phone`, in tests). They differ in a few hooks, for example `_hub_route`,
"hand this message to the app and give me its reply": the computer's hub sends it through
the relay, the script's hub posts a `route` call on its link. A script cannot tell which
hub it has. See `docs/scripts.md`.

What stays on the computer's hub only (`hub.py`): the `*_sync` calls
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
- One engine patch, `scripts/phone_engine/engine.patch`: dicts keep insertion order.
  Without it results differ (link query order, patch diffs). It makes lookups in very
  large dicts slower (a 2,000-key dict: about 4x); a proper ordered hash can replace it.
- The control vocabulary, packed on a computer by `_resources.compile_vocabulary()` (about
  560 KB) and installed with `_resources.set_provider(_resources.Packed(read))`. The pack
  stays in the app's memory; a script reads one control type's entry when it first uses it.
- Unicode normalisation for non-ASCII object keys, through `unicodedata.set_host(...)`.

## Proving it

`tests/test_phone_engine.py` runs one probe script on both engines and compares every
line: bindings, forms, glance, conditions, derive, patches, canonical JSON and digests, a
layout built with `Layout`, and full validation of the starter kits.

It needs the engine (`scripts/phone_engine/README.md`):

    scripts/phone_engine/build-engine.sh             # prints the path
    CARTERKIT_MICROPYTHON=<path> pytest tests/test_phone_engine.py

Without one the test is skipped, so a difference between the engines can go unseen. The
release gate should always have the binary.

`tests/test_phone_script.py` runs whole scripts the same way: one script, both engines, the
same frames, store and results. It also covers the package rules (declared hosts, no
files or sockets, a memory limit).

## Measured

`scripts/phone_engine/bench.py` measures the engine with `tests/phone_engine/bench/main.py`;
the app's package runs the same measurements on a phone (`DeviceBench`). On an iPhone 11 Pro
(iOS 18.3, release build, 2026-11-28), carterkit's core built in as bytecode:

| What | iPhone 11 Pro | Linux desktop |
|---|---|---|
| start a script, until its layout is ready | 30 ms (first ever: 86 ms) | 18 ms |
| a handler that updates three controls, round trip | 0.06 ms (95th: 0.08) | 0.03 ms |
| plain computation | 15 million steps a second | 45 million |
| memory per running script | 2.2 MB (1.5 MB of its 4 MB heap in use) | 2.0 MB |
| eight scripts started at once | 85 ms | 22 ms |
| a script that loops without waiting is stopped after | 20 million steps (about 1.3 s) | 0.4 s |
| the app stops a script | 0.01 to 0.02 ms | under 0.01 ms |
| 40 starts and stops | no memory growth | none |

Those numbers are from before the control vocabulary was loaded one control type at a time.
Since then a script reads only the types it uses, and on the Linux desktop the same
measurements give: start 2.7 ms (was 18), 0.33 MB of the heap in use (was 1.5), 0.5 MB per
running script (was 2.0). Not yet measured again on a phone.

## Not done yet

- The CAR-TER app does not start scripts yet. The engine and its Swift face
  (`Packages/CARTERScriptEngine` in the app's repository: `ScriptEngine`, `ScriptSession`,
  `ScriptOutside`) build and pass their tests on Linux, macOS and an iPhone; nothing in the
  app uses them.
- The probe covers the main paths, not the whole test suite. More of the existing tests
  should move into it.
