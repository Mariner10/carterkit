# Scripts

A script is the behaviour of a layout: what happens when a control is used, and what the
controls show over time. It is one Python file. The same file runs in three places:

| Where | How | What carries the frames |
|---|---|---|
| Your computer, driving a real phone | `carterkit run main.py` (or `carterkit run main.py --prompt` for a prompt) | a relay or the direct link |
| Your computer, in the app's engine | `carterkit run --phone main.py` | nothing: the script sits beside the layout |
| Inside the CAR-TER app, from a `.carter` package | the app starts it | nothing: the script sits beside the layout |

## What a script is, and what it is not

A script is a layout's own logic: it decides how the layout's controls respond and what they show,
using only what the app already does. It can drive the layout's controls, ask the person through the
app's own prompts and sheets, keep its own small store, read the web from the hosts its package
declares, get the phone's sensors the person allowed, and share values with other copies of the same
layout. It cannot reach anything else: the engine has no files, no sockets and no access to the
phone's system, it has a fixed amount of memory, and it adds nothing to the app itself. Everything it
does goes through the app's existing features, the same ones a layout uses without a script.

The CAR-TER app (from 2.0.2) carries the engine, and runs a package's script only when the package is
sealed with a key the app trusts and scripts are switched on in the app; for now they are switched
off. Everything on this page works today on a computer, in the same engine the app carries; that
engine has been run and measured on an iPhone (`docs/core-and-host.md`).

## The file

```python
from carterkit.layout import Layout

with Layout("Counter", id="counter", cols=2, rows=2) as ui:
    count = ui.label("count", label="Count", text="0", listen="count", span=[2, 1])
    more = ui.button("more", label="+1", icon="plus", send="more")

async def run(hub):
    n = await hub.store.get("n", 0)

    @more.on
    async def on_more(frame):
        nonlocal n
        n += 1
        await hub.store.set("n", n)
        await count.push(str(n))

    await count.push(str(n))

if __name__ == "__main__":
    from carterkit import livefile
    raise SystemExit(livefile.main(__file__))
```

- The `Layout` block is the layout. A project may keep the layout in `layout.json`
  instead; then the script has only `run(hub)` and names controls by id:
  `await hub.push("count", "3")`, `@hub.on("more")`.
- `async def run(hub)` is the behaviour. Handlers stay active after `run` returns.
- The last three lines only matter on a computer. The app never runs them.

## What `hub` gives a script

These calls are the same on a computer and in the app. They come from one file,
`carterkit/hubcore.py`.

| Call | Does |
|---|---|
| `await control.push(value)` / `await hub.push(id, value)` | shows a value on a control |
| `@control.on` / `@hub.on(id)` | runs your function when the control is used; it gets the frame the control sent |
| `await hub.fill(group, children)` | replaces the children of a dynamic group |
| `await hub.push_tab(event, tab)` | adds or replaces a runtime tab |
| `await hub.fetch(url, method=, headers=, json=, body=, timeout=)` | one web request; returns `status`, `ok`, `headers`, `text`, `json()` |
| `await hub.store.get(key, default)` / `set` / `delete` / `keys()` | a small store kept for this layout |
| `await hub.notify(title, body)` | a notification for this layout |
| `await hub.confirm(title, message)` | asks the person; returns `confirm`, `cancel`, `timeout` or `busy` |
| `await hub.toast(title, message)` / `await hub.haptic(pattern)` | a short message; a tap you can feel |
| `async with hub.progress(title) as task:` | a task the app shows, with `update`, `finish`, `fail` and cancel |
| `await hub.open_sheet(...)` / `close_sheet(id)` / `hub.pages(list)` / `hub.log(id)` | a sheet, paged lists, a live log (see `docs/hub-surfaces.md`) |
| `hub.on_broadcast(fn)` | every frame no handler took |

An identical push is skipped (pass `force=True` to send it anyway).
A script's first pushes replace the samples: each control shows its seed or `sampleValues` entry
until its first push (see "Sample values (required)" in `docs/project-folder.md`).

## The rules for a package script

A script in a `.carter` package runs on someone else's phone, so it gets less than a
script on your own computer:

- **Modules.** Only `carterkit`, `asyncio`, `json`, `math`, `cmath`, `random`, `re`, `time`,
  `struct`, `binascii`, `hashlib`, `collections`, `array`, `heapq`, `io`, `sys` and the
  script's own files. No files, sockets, threads or processes. `carterkit check` refuses
  any other import. The list is `ENGINE_MODULES` in `carterkit/_core.py`.
- **carterkit.** The core only: `Layout`, the typed controls, bindings, conditions, forms,
  derive, local data, validation, patches. Not `Hub`, the relay, the direct link or the
  command line.
- **Web.** `hub.fetch` reaches only the hosts in `[script].fetch_hosts`. A redirect to
  another host, another port, or from https to http is refused. Private and loopback addresses are refused. A reply over 1 MB
  is refused.
- **Keys.** A script never holds a key. Write `{{secret:name}}` in a header and the value
  is filled in outside the script, and only for the host of the connection that key
  belongs to:

  ```python
  reply = await hub.fetch(URL, headers={"X-Api-Key": "{{secret:weather_key}}"})
  ```

  On a computer the value comes from `CARTER_SECRET_WEATHER_KEY` or the file
  `secrets/weather_key`. In the app it comes from the Keychain.
- **Store.** `[script].store_kb` (default 64 KB) for the whole layout.
- **Built-ins.** No `exec`, `eval`, `compile` or `__import__`.
- **Python.** The engine is MicroPython. Ordinary scripts run unchanged. Not available:
  `match`, `{**a, "k": v}` and `[*a, x]` displays, class keyword arguments, and most of
  the standard library beyond the list above.

## Trying a script the way the app will run it

```
carterkit run --phone main.py                 # a script that defines its Layout
carterkit run --phone .                       # a project folder (reads carter.toml)
carterkit run --phone . --use more --use level=4 --seconds 5
```

It starts the engine, runs the script and prints what it does:

```
call    store.get n
layout  'Counter', 3 control(s); engine heap 16M
frame   {"count": "0"}
use     more
call    store.set n
frame   {"count": "1"}
```

`--use ID[=VALUE]` uses a control as a tap or a change would. `--heap 2M` runs with less
memory. A bare script has declared no hosts, so `hub.fetch` is refused until you pass
`--fetch-host api.example.com`; `--allow-private` lets it reach a server on this computer
(the app never allows that).

The engine on a computer is built from the same C sources as the one in the app, and
contains the same modules: no sockets, no files, none of this computer's environment. A script that imports something the engine lacks, raises, or runs out of memory
is reported with the script's own line number.

The engine is the `carter-engine` binary. Set `CARTERKIT_MICROPYTHON` to it;
`scripts/phone_engine/build-engine.sh` builds it (needs git, make and a C compiler).

## Testing a script

No engine and no phone needed:

```python
import asyncio
from carterkit.script import RecordingLink, Session

def test_counter():
    async def go():
        link = RecordingLink()
        s = Session(open("main.py").read(), link).start()
        await s.finished.wait()
        frame, routed = s.hub.sent_by("more")           # what the button sends
        await s.handle({"t": "event", "frame": frame})
        assert link.frames()[-1] == {"count": "1"} and link.stored == {"n": 1}
    asyncio.run(go())
```

`RecordingLink({"fetch": lambda args: {"status": 200, "text": "{}"}})` answers web
requests. `carterkit.phone.PhoneRun` does the same against the real engine.

## How it works

Beside its layout a script has no network. Its hub (`carterkit.script.LinkHub`) talks to
the outside through a **link**: `link.post(message)` one way, `hub.handle(message)` the
other. Messages are plain dicts (`frame`, `call`, `reply`, `event`...; the table is in
`carterkit/script.py`). In the app they are function calls; under `carterkit run --phone`
they are JSON lines on a pipe; in a test they are a list.

## Things worth knowing

- **A frame only changes what it names.** A control whose value path is not in a frame keeps what it
  shows. Anything that ticks can send just the number that changed instead of the whole screen.
- **The engine in the app is MicroPython.** Most Python works. Differences that have bitten real scripts:
  `str.strip(chars)`, `lstrip` and `rstrip` with non-ASCII characters in `chars` cut bytes, not letters
  (strip ASCII only, or compare characters yourself); `str.lower()` and `upper()` change ASCII letters only;
  `sorted` is not stable (add the original position to the key when ties must keep their order); there is
  no `str.capitalize`, `datetime` or `calendar` (use `hub.now`, `hub.day_number`, `hub.date_of`).
  `carterkit run --phone` and the engine tests find these before a phone does.
- **A locked phone suspends the script.** Timers do not fire then. Keep moments, not tick counts: store
  when something started and work out where it stands from `hub.now()` when the script runs again.
