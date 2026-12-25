# carterkit

[![PyPI](https://img.shields.io/pypi/v/carterkit.svg)](https://pypi.org/project/carterkit/)
[![Downloads](https://static.pepy.tech/badge/carterkit)](https://pepy.tech/project/carterkit)
[![Python versions](https://img.shields.io/pypi/pyversions/carterkit.svg)](https://pypi.org/project/carterkit/)

Build and drive [CAR-TER](https://carterbeaudoin.net/CAR-TER) layouts from Python.
One Python file holds a layout and what it does. It runs live on your phone from your
computer, and the same file packs into a `.carter` file that anyone can open in the app.

```bash
pip install carterkit
carterkit new demo
carterkit run demo.py
```

`carterkit run` prints a QR. In CAR-TER open the layout list (tap the title), tap **Scan**
and point it at the QR. The layout lands on the phone, and every save of `demo.py`
reaches it. No account and no credential: the hub runs on your LAN.

## The file

```python
import asyncio
import random

from carterkit.layout import Layout

with Layout("demo", cols=4, rows=3) as ui:
    gauge = ui.gauge("level", label="Level", min=0, max=100, listen="level", defaultValue=40)
    button = ui.button("reset", label="Reset", send="reset")


async def run(hub):
    @button.on
    async def reset(frame):
        await gauge.push(0)

    while True:
        await gauge.push(random.randint(0, 100))
        await asyncio.sleep(2)
```

That is the whole shape: a `Layout` block says what is on screen, `run(hub)` says what it
does. Controls are methods on the layout (`ui.gauge`, `ui.button`, `ui.slider`, ...);
`carterkit catalog` lists them and `carterkit doc gauge` documents one. The control
documentation inside the package is the same text the app shows, so it cannot drift.

## Five commands

| Command | What it does |
|---|---|
| `carterkit new NAME` | a starter: one `NAME.py` file (`--folder` for the old project folder) |
| `carterkit run` | run it live on your phone |
| `carterkit run --phone` | run it without a phone, in the engine the app uses and under the app's rules |
| `carterkit check` | say what is wrong, if anything |
| `carterkit build` | write the `.carter` file |

`carterkit` alone prints these and groups the rest by what you came to do.

## What `hub` gives you

| | |
|---|---|
| `await control.push(value)`, `hub.push(id, value)` | change what a control shows |
| `@control.on`, `@hub.on(id)` | react to a tap or a change |
| `hub.confirm`, `hub.toast`, `hub.haptic`, `hub.progress`, `hub.log` | ask, tell, buzz, show a task, stream a log |
| `hub.store` | a few values kept between runs |
| `hub.fetch` | a web request, to the hosts the project declared |
| `hub.notify` | a push notification |

These work the same in all three places a script runs: served from your computer, in the
engine on your computer, and inside the app. Guide: [docs/scripts.md](docs/scripts.md).

## A project folder

The folder `new` makes is a project: `carter.toml` describes it, and anything that travels
with the layout goes beside it (assets, example photos, demo data, starting rows,
translations, the keys it needs by name, never by value). `carterkit build` packs it into
one `.carter` file. Reference: [docs/project-folder.md](docs/project-folder.md). Examples:
`examples/projects/counter` (one file) and `examples/projects/weather-desk` (every section).

The CAR-TER app opens these packages as layouts today; it does not run their scripts yet.

## How it is put together

carterkit is one package in three layers, and a layer never reaches down the list:

| Layer | What it is | Runs |
|---|---|---|
| core | build a layout, check it, drive its controls | on a computer and in the app, from the same files |
| host | serve a layout from a computer to a phone | on a computer |
| tools | the command line: projects, `.carter` files, starters, generators | on a computer |

More: [docs/core-and-host.md](docs/core-and-host.md).

## Going further

| You want to | Read |
|---|---|
| write the script and know what it may do on someone else's phone | [docs/scripts.md](docs/scripts.md) |
| lay out controls, tabs, data sources, dynamic groups | [docs/layouts.md](docs/layouts.md) |
| push, handle, confirm, page, show progress from your computer | [docs/driving.md](docs/driving.md), [docs/hub-surfaces.md](docs/hub-surfaces.md) |
| start from a kit, generate a hub for a layout | [docs/starters.md](docs/starters.md) |
| play audio from a hub, the touch pad and the wheel dial | [docs/hub-audio.md](docs/hub-audio.md), [docs/touchpad-and-wheel.md](docs/touchpad-and-wheel.md) |
| get the phone's sensors on a hub: compass, location, steps, network and eight more | [docs/background.md](docs/background.md#one-handler-for-a-sensor) |
| keep them coming while the app is behind | [docs/background.md](docs/background.md) |
| connect away from home, and what is protected | [docs/connections.md](docs/connections.md), [docs/direct-link.md](docs/direct-link.md) |
| widgets, Live Activities, the Dynamic Island | [docs/ios-surfaces.md](docs/ios-surfaces.md), [docs/film-island.md](docs/film-island.md) |
| approve Claude Code tool calls from the phone | [pager/](pager/README.md), a separate small package built on carterkit |
| see every command | [docs/cli.md](docs/cli.md) |

## Built on

[`meshsocket`](https://pypi.org/project/meshsocket/), the WebSocket mesh transport.

The ControlDocs are vendored from the CAR-TER app repo; refresh them with
`scripts/sync-controldocs.sh`.
