# Core and host

carterkit is one package with two halves.

**Core** is what a layout needs: build it, describe its logic and data, check it. The core
runs on a computer and inside the CAR-TER app, from the same files. A script in a `.carter`
package uses it exactly as a script on a computer does.

**Host** is what a computer adds: the hub server, the relay, the direct link, encryption,
the command line, the pager and the other tools. It runs on a computer only.

`pip install carterkit` gives both. `import carterkit` loads nothing until you use it, so a
script that only builds a layout never loads the hub or the network code.

## Which module is which

`carterkit/_core.py` lists the core modules. Today that is the layout builder and typed
controls, the validator, derive, conditions, forms, local data, bindings, glance, patches,
canonical JSON and notification targets. Everything else is host.

A script's hub is core too. `hubcore` (push, on, fill, fetch, store), `hubcore_extras`
(`confirm`, `pages`, `open_sheet`, `close_sheet`) and `hubcore_surfaces` (`progress`,
`toast`, `haptic`, `log`) are one implementation that both hubs inherit: `carterkit.Hub` on
a computer and `carterkit.link.LinkHub` beside the layout. They differ in one hook each,
for example `_hub_route`, "hand this message to the app and give me its reply": the
computer's hub sends it through the relay, the script's hub posts a `route` call on its
link. What stays on the computer's hub only (`hub_extras`, `hub_surfaces`): the `*_sync`
calls for other threads, `LogStream.handler()` for Python's `logging`, the resend on
reconnect, and the customization store.

Two modules are core by purpose but not there yet (`CORE_PENDING` says why): `declare`
needs a metaclass, and `drive` reads files when imported.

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
  (about 880 KB of JSON today) and installed with `_resources.set_provider(...)`.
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

## Not done yet

- The engine has only been run on Linux. The iOS build and the app-side host are not built.
- The probe covers the main paths, not the whole test suite. More of the existing tests
  should move into it.
- Memory and speed inside a phone-sized interpreter are not measured.
