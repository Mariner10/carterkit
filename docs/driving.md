# Driving a layout from your computer

Your computer serves the layout to the phone: push values, react to taps, show progress, ask for confirmation, page long lists, serve chart history. The same `run(hub)` code runs inside the app when it is packed into a `.carter` file: see [scripts.md](scripts.md).

## The live prompt

```bash
pip install carterkit
carterkit run
```

`carterkit run` prints a QR. On the phone open CAR-TER, open the layout list (tap the
title) and tap **Scan** (or Settings -> Studio Session -> Open Scanner), and point it at
the QR. The Playground layout lands on the phone and you are at a live prompt with its
controls bound by id:

```
>>> await level.push(42)        # the gauge moves
>>> await hello.push("hi there") # the label changes
>>> @tap.on
... async def tapped(frame): print("tapped!")
```

Tab completes names, `help(level)` says what a control can do, Ctrl-D disconnects. The
pairing is kept in `.carterkit/session.json`, so the next `carterkit run` in the same
folder reconnects without a scan (`--fresh` starts over). No account and no credential:
the hub runs on your LAN and the QR carries its address and a random key.

**Linked, or kept.** A pushed layout is *linked* on the phone: it is the layout on screen,
every push updates it in place, its taps and slider moves come back to Python, and it is
not written into the phone's layouts (it waits for your laptop when the hub is away).
`await hub.install()` at the prompt, or `carterkit run --install`, keeps it as a real
layout; from then on pushes update that file. (An app older than the linked loop shows
the push in its Studio session; `carterkit` says which happened.)

**Make it yours, live.** Scaffold a project and edit `hello.py` while it runs:

```bash
carterkit new demo
cd demo
carterkit run --prompt   # QR once, then a live prompt on that layout
```

Every save of `hello.py` is pushed to the phone: the layout (a new label, a moved
gauge) and the behaviour (`async def run(hub)` holds the handlers and loops; it is
restarted on each save). `python hello.py` does the same without the prompt. An import
error prints one line and keeps the last good version running.

**Connect+ instead of the LAN** (a managed relay, works away from home): in CAR-TER open
**Hubs -> Add Hub** and save the JSON it shows as `secrets/hub.json`; `hello.py` and
`carterkit run --prompt` pick it up.

## Drive the layout you just built

The layout already declares every control's wire contract, so the same object that
authored the UI also drives it — `ctrl.push(value)` derives the broadcast from the
control's `sync` binding, and `@ctrl.on` derives the demux from its `action`:

```python
import asyncio
import random
from carterkit.layout import Layout

with Layout("Thermostat") as ui:
    with ui.tab("Main"):
        temp   = ui.gauge("temp", label="Temp", min=0, max=40,
                          listen="temp", when={"msg_type": "climate"})
        target = ui.slider("target", min=10, max=30, send="set_target")

setpoint = 20.0
reading = 18.0

async def main():
    global setpoint, reading
    # host="0.0.0.0": the phone on your LAN must be able to reach the QR address
    async with ui.serve(host="0.0.0.0") as hub:   # embedded LocalRelay
        print("pair the app with:", hub.qr_json())
        await hub.wait_for_device()
        await hub.push_layout()          # routed apply-layout; echoes what rendered

        @target.on
        async def _(data):
            global setpoint
            setpoint = data["value"]     # your heater control goes here

        while True:
            reading += (setpoint - reading) * 0.1 + random.uniform(-0.2, 0.2)
            await temp.push(round(reading, 1))
            await asyncio.sleep(2)

asyncio.run(main())
```

The same surface works cross-process off the saved JSON — the layout file is the
contract: `Hub("dashboard.json").push("temp", 21.5)`. Dynamic groups fill with
`hub.fill(group, fragment)`; the hub answers late joiners with the last pushed values
(control-state authority) by default.

### Progress, toasts, haptics and a live log

`hub.progress(...)` shows a task in the app (pill, sheet, Dynamic Island) with an optional Cancel
that sets `task.cancelled`; `hub.toast(...)`, `hub.haptic(...)` and `hub.log(...)` draw the rest.
Updates coalesce to 4 frames/s and a running task is resent when the hub reconnects;
`ambient.task(...)` plus `content_state(tasks=)` feeds the Island while the app sleeps. See
[docs/hub-surfaces.md](hub-surfaces.md).

```python
async with hub.progress("Installing Example package", total=48, unit="items", cancellable=True) as task:
    await task.update(done=12, detail="Downloading")
await hub.toast("Example package installed", style="success", haptic="success")
```

### Ask the user to confirm, and page long lists

`hub.confirm()` shows the app's own confirm frame (it names this hub) and returns
`'confirm'`, `'cancel'`, `'timeout'` or `'busy'`. `hub.confirm_sync()` is the blocking form
for code on another thread than the hub's loop.

```python
choice = await hub.confirm("Remove the package?", "You can add it again later.",
                           confirm_label="Remove", destructive=True, timeout_s=60)
if choice == "confirm":
    remove_package()
```

A list with `paging` asks for rows a page at a time. `@hub.pages` answers it: the handler
gets `(offset, limit, cursor, query)` and returns the items, or `(items, next_cursor, total)`.
The reply is broadcast as the list's `replyType` with `req` and `query` echoed.

```python
@hub.pages("my-list")            # the list's id, or its paging.replyType
async def _(offset, limit, cursor, query):
    rows = search(query)         # your data source
    return rows[offset:offset + limit], None, len(rows)
```

`hub.open_sheet()` opens a group in the app's foreground container (full screen or a
sheet; app doc `HUB-SHEET.md`) and returns the sheet id; `hub.close_sheet(id)` closes it.
Open a group of the layout (laid out by its `expand` block) or one of your own, and listen
for the close:

```python
from carterkit.layout import Layout
from carterkit import expand_block, bind

with Layout("Packages") as ui:
    with ui.tab("Main"):
        ui.button("more", label="More", action=bind.expand("pkg"))
        with ui.group("Example package", id="pkg", cols=4, rows=1,
                      expand=expand_block(trigger=["tap", "more"], style="sheet",
                                          grid={"columns": 4, "rows": 3},
                                          children=[bind.place("name", [0, 0], [1, 4]),
                                                    {"type": "label", "position": [1, 0],
                                                     "span": [2, 4], "text": "Only when expanded"}])) as g:
            g.label("name", position=[0, 0], span=[1, 4])
hub = ui.serve()

@hub.on("sheet_closed")
def closed(data):                      # {"id": ..., "reason": "user"|"hub"|"replaced"|"busy"}
    print(data["id"], data["reason"])

# inside an async handler:
sid = await hub.open_sheet(group_id="pkg", title="Example package", style="sheet")
sid = await hub.open_sheet(group={"grid": {"columns": 4, "rows": 1},
                                  "children": [{"type": "label", "position": [0, 0],
                                                "span": [1, 4], "text": "Hello"}]})
await hub.close_sheet(sid)
```

`bind.expand(id)`, `bind.collapse(id)` and `bind.toggle_expand(id)` are the matching action
kinds (a control inside a list row names the list's id). A refused sheet (`not-hub`,
`invalid`, `not-found`, `busy`) raises `HubError`; sending `open_sheet(..., id=sid)` again
replaces an open sheet in place.

## Readings without a phone

`drive.sensor_frame` makes a frame as the phone sends it, for a test or a dry run, by any of the three
routes a reading can take ([background.md](background.md#one-handler-for-a-sensor)):

```python
from carterkit import drive
from carterkit.testing import FakeHub

fake = FakeHub(ui)
await fake.dispatch(drive.sensor_frame("steps", steps=5000))
await fake.dispatch(drive.sensor_frame("presence", route="service", state="outside"))
```

## Hub history

The hub can serve chart history to the phone. Register a provider, or just record values
and let the built-in store (a bounded ring, plus an optional sqlite file) answer:

```python
hub.history("temp", lambda frm, to, limit, step: read_points(frm, to), unit="C")
hub.record("humidity", 41.2)                 # t defaults to now
hub.record("cpu", 0.3, path="history.db")    # persists across restarts
```

Routed requests: `history_series` lists `{id, name, unit, kind, earliest, latest}`;
`history_query` takes `{series, from, to, limit, downsample: auto|none|<seconds>, cursor}`
and returns `{ok, series, points: [[t, v], ...] | events, cursor, truncated, step}`, or
`{ok: false, error}` with `unknown-series`, `range-too-large` or `busy`. Numeric series are
downsampled by bucket mean; `kind="event"` series return event dicts.
