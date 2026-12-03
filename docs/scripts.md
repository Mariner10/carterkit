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

The CAR-TER app (from 2.0.2) carries the engine. In 2.0.2 it runs the layout logic of a package that
CAR-TER's cloud built for the person's own space (the AI connector); other packages, signed ones
included, open as layouts without their logic until that wider switch is turned on. Everything on this
page works today on a computer, in the same engine the app carries; that engine has been run and
measured on an iPhone (`docs/core-and-host.md`).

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
  `await hub.push("count", 3)`, `@hub.on("more")`. You write no wiring for that: `check`,
  `build` and `run` connect every control the script handles with `@hub.on("id")` (it sends its
  value) and every control it pushes to by a written id (`"count"`, or a pattern that starts with
  written text, such as `f"cell-{i}"`). A control that already has a `sync` or an `action` keeps
  it; a control the script never names keeps working on the phone alone. An id held only in a
  variable is not seen: write it out.
- `async def run(hub)` is the behaviour. Handlers stay active after `run` returns.
- The last three lines only matter on a computer. The app never runs them.

## What `hub` gives a script

These calls are the same on a computer and in the app. They come from one file,
`carterkit/hubcore.py`.

| Call | Does |
|---|---|
| `await control.push(value)` / `await hub.push(id, value)` | shows a value on a control |
| `@control.on` / `@hub.on(id)` | runs your function when the control is used. It gets the frame the control sent; the value is `frame.get("value")`: `True`/`False` from a toggle, a number from a stepper, slider or knob, text from a picker, segmented control or text input, an ISO 8601 date and time from a date picker |
| `await hub.fill(group, children)` | replaces the children of a dynamic group |
| `await hub.push_tab(event, tab)` | adds or replaces a runtime tab |
| `await hub.fetch(url, method=, headers=, json=, body=, timeout=)` | one web request; returns `status`, `ok`, `headers`, `text`, `json()` |
| `await hub.store.get(key, default)` / `set` / `delete` / `keys()` | a small store kept for this layout |
| `await hub.notify(title, body)` | a notification for this layout |
| `await hub.confirm(title, message)` | asks the person; returns `"confirm"`, `"cancel"`, `"timeout"` or `"busy"`, all true, so compare: `if await hub.confirm(...) != "confirm": return` |
| `await hub.toast(title, message)` / `await hub.haptic(pattern)` | a short message; a tap you can feel (`selection`, `light`, `medium`, `heavy`, `success`, `warning`, `error`) |
| `async with hub.progress(title, unit=) as task:` | a task the app shows, with `update`, `finish`, `fail` and cancel; `unit` is `bytes`, `items` or `none` (seconds: `none`) |
| `await hub.now()` | the phone's local date and time and its UTC offset (`year`, `month`, `day`, `hour`, `minute`, `weekday`...); `hub.day_number` and `hub.date_of` count days |
| `await hub.open_sheet(...)` / `close_sheet(id)` / `hub.pages(list)` / `hub.log(id)` | a sheet, paged lists, a live log (see `docs/hub-surfaces.md`) |
| `hub.on_broadcast(fn)` | every frame no handler took |

An identical push is skipped. Pass `force=True` to send it anyway, for example to put back a value the
script refused (a toggle the person flipped that must stay off).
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
  the standard library beyond the list above. `time` has no `localtime`, `gmtime`, `mktime` or
  `strftime` (use `hub.now()`); `random` has no `shuffle`, `sample` or `choices`; text has no
  `title`, `capitalize`, `zfill`, `ljust` or `rjust`; a `,` in a decimal format (`{:,.2f}`) is
  ignored. `carterkit check` refuses these (the list is `ENGINE_LACKS` in `carterkit/_core.py`) and
  says what to write instead; a use behind `hasattr` or in a `try` that catches `AttributeError` is
  left alone, and so is a line ending in `# carterkit: ok` (for the rare line the check reads wrong).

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

`--use ID[=VALUE]` uses a control as a tap or a change would. Every run starts with an empty
`hub.store`; `--keep-store` keeps it between runs, to try how the script picks up where it left off.
`hub.confirm` is answered "confirm"; `--answer cancel` (or `none`: nobody answers) tries the other
way. `--heap 2M` runs with less memory. A bare script has declared no hosts, so `hub.fetch` is refused until you pass
`--fetch-host api.example.com`; `--allow-private` lets it reach a server on this computer
(the app never allows that).

The engine on a computer is built from the same C sources as the one in the app, and
contains the same modules: no sockets, no files, none of this computer's environment. A script that imports something the engine lacks, raises, or runs out of memory
is reported with the script's own line number.

The engine is the `carter-engine` binary. Set `CARTERKIT_MICROPYTHON` to it;
`scripts/phone_engine/build-engine.sh` builds it (needs git, make and a C compiler).

## Testing a script

No engine and no phone needed. For a project with `layout.json`, pass the layout as it is built:

```python
import asyncio, pathlib
from carterkit import project
from carterkit.script import RecordingLink, Session

HERE = pathlib.Path(__file__).parent.parent
SRC = (HERE / "main.py").read_text()
LAYOUT = project.load(str(HERE)).layout              # as it is built: wired, with every page

async def use(s, cid, value=None):
    frame, _ = s.hub.sent_by(cid, value)            # what the control sends when it is used
    await s.handle({"t": "event", "frame": frame})
    await asyncio.sleep(0.05)                        # let a confirm's answer arrive

def test_cancel_keeps_the_count():
    async def go():
        link = RecordingLink(answer="cancel")        # the person taps Cancel
        s = Session(SRC, link, layout=LAYOUT).start()
        await s.finished.wait()
        await use(s, "add", 2)
        await use(s, "reset")
        assert link.frames()[-1] == {"count": 2}
        assert link.routed("toast")[-1]["title"] == "Kept"
    asyncio.run(go())
```

- `s.hub.sent_by(id, value)` raises for an id no control has, so a test cannot use a control
  that is not there.
- An error the script hits (in a handler, `run`, a timer or a task) fails the test: `ScriptError` is
  raised by the next `s.handle(...)`, when the test reads `link.frames()`, `link.routed(...)` or
  `link.of(...)`, and by `await s.stop()`. The script itself goes on, as on the phone. A test about the
  error itself uses `RecordingLink(errors=True)` and reads `link.of("error")`.
- What the script asked of the app: `link.routed("toast")`, `link.routed("prompt")` (a confirm),
  `link.routed("haptic")`; notifications are `link.of("notify")`; the store is `link.stored`.
- `RecordingLink({"fetch": lambda args: {"status": 200, "text": "{}"}})` answers web requests.
- A `while True` timer loop inside `run` means `run` never returns and `s.finished` never fires:
  end `run` with `asyncio.create_task(loop())` instead, and test what one tick does.
- `carterkit.phone.PhoneRun` does the same against the real engine.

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
  `sorted` and `list.sort` are not stable (add the original position to the key when ties must keep
  their order); `str(64.1)` prints `64.09999999999999` (format numbers: `"%.1f" % x`); there is no
  `calendar`, and `datetime` only turns an ISO date into a UTC timestamp (use `hub.now`,
  `hub.day_number`, `hub.date_of`).
  `carterkit run --phone` and the engine tests find these before a phone does.
- **A locked phone suspends the script.** Timers do not fire then. Keep moments, not tick counts: store
  when something started and work out where it stands from `hub.now()` when the script runs again.
- **Handlers and timers take turns at every `await`.** A refresh that awaits a fetch can be overtaken by
  a tap that changes the same state; guard shared state with one `asyncio.Lock()`.
- **Every handler ends in something the person sees.** A tap that changes nothing (a no-op in this
  state, a refused value) should still answer: a toast, a haptic, or the value pushed back with `force=True`.
