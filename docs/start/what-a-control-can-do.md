---
id: what-a-control-can-do
title: What a control can do
answers: ["how do I make a button add one", "how do I show a number from a website", "what can a button do without code", "when does my layout need layout logic", "how do I change a number with a button", "what runs on every phone", "why does my layout need layout logic", "how do I rename a control and keep its value"]
words: [layout, control, value]
see: [make-it-remember, count-today-start-fresh-tomorrow, show-a-number-from-the-web, share-it-with-someone, buttons, button, stat-tile]
---
# What a control can do

A control can do a small set of things without any code of yours running: a button adds to a number, takes from it,
sets it or flips it, a control keeps what a person does to it, and a control shows a number read from a website. Those
run in the app, so they run on every phone, with nothing to switch on. This page lists each one, and says when a
layout needs layout logic instead.

Say it with `does=` on a button (or `source=` on a control that shows a value). `carterkit check` says, control by
control, whether each one "runs on every phone" or "uses layout logic", and why.

## Add to a number

`does=glasses.add(n)`

- Arguments: n: how much to add, a number. Default 1.
- Applies to: a control that holds a number: `compass`, `gauge`, `progressRing`, `slider`, `sparkline`, `statTile`, `stepper`.
- Runs on every phone when a button does it, the control it changes has `keep=True`, no handler reads or changes either control and neither is `shared=True`. Otherwise it uses layout logic; `carterkit check` says which of these it was, and without `keep=True` it says to add it.

```python
from carterkit import Layout
layout = Layout("Water", id="water")
glasses = layout.ui.statTile("Glasses", value=0, keep=True)
plus = layout.ui.button("Plus", does=glasses.add(1))
```

## Take from a number

`does=glasses.sub(n)`

- Arguments: n: how much to take, a number. Default 1.
- Applies to: a control that holds a number: `compass`, `gauge`, `progressRing`, `slider`, `sparkline`, `statTile`, `stepper`.
- Runs on every phone when a button does it, the control it changes has `keep=True`, no handler reads or changes either control and neither is `shared=True`. Otherwise it uses layout logic; `carterkit check` says which of these it was, and without `keep=True` it says to add it.

```python
from carterkit import Layout
layout = Layout("Water", id="water")
glasses = layout.ui.statTile("Glasses", value=10, keep=True)
minus = layout.ui.button("Minus", does=glasses.sub(2))
```

## Set a value

`does=glasses.set(value)`

- Arguments: value: what to put in the control, the same kind of value it starts with.
- Applies to: a control that holds a value: `button`, `compass`, `gauge`, `image`, `label`, `progressRing`, `qrCode`, `slider`, `sparkline`, `statTile`, `statusLight`, `stepper`, `textInput`, `toggle`, `webView`.
- Runs on every phone when a button does it, the control it changes has `keep=True`, no handler reads or changes either control and neither is `shared=True`. Otherwise it uses layout logic; `carterkit check` says which of these it was, and without `keep=True` it says to add it. Setting a different kind of value than the control starts with (text on a number, say) uses layout logic, and so does `set` on a control with `daily=True`.

```python
from carterkit import Layout
layout = Layout("Water", id="water")
glasses = layout.ui.statTile("Glasses", value=3, keep=True)
reset = layout.ui.button("Reset", does=glasses.set(0))
```

## Flip a switch

`does=lamp.toggle()`

- Arguments: No arguments.
- Applies to: an on-off control: `toggle`.
- Runs on every phone when a button does it, the control it changes has `keep=True`, no handler reads or changes either control and neither is `shared=True`. Otherwise it uses layout logic; `carterkit check` says which of these it was, and without `keep=True` it says to add it. A control with `daily=True` uses layout logic for this one.

```python
from carterkit import Layout
layout = Layout("Water", id="water")
lamp = layout.ui.toggle("Lamp", value=False, keep=True)
flip = layout.ui.button("Flip", does=lamp.toggle())
```

## Count each day

`daily=True` with `add` or `sub`

- Arguments: No extra arguments.
- Applies to: a control that holds a number: `compass`, `gauge`, `progressRing`, `sparkline`, `statTile`.
- Runs on every phone for a control that starts at 0, has `keep=True`, and is changed with `add` or `sub`. A daily control that starts elsewhere or is changed with `set` uses layout logic. A daily control that a person changes by hand uses layout logic.
- How it works: The number starts at 0 each morning, by the phone's clock, with nothing running. Every press is a row in a log that keeps the day it happened, so yesterday's presses stay, and the control shows only today's. The log holds up to 50,000 rows; after that new presses are refused, and there is no clean-up in this version.

```python
from carterkit import Layout
layout = Layout("Water", id="water")
glasses = layout.ui.statTile("Glasses today", value=0, keep=True, daily=True)
plus = layout.ui.button("Plus", does=glasses.add(1))
minus = layout.ui.button("Minus", does=glasses.sub(1))
```

## Keep what a person does

`keep=True` on the control

- Arguments: No extra arguments: a text input keeps its text, a toggle its state, a slider or stepper its number.
- Applies to: controls a person changes by hand that the app can keep by itself: `slider`, `stepper`, `textInput`, `toggle`.
- Runs on every phone with `keep=True`. A daily control that a person changes by hand uses layout logic. Any other control that a person changes (a picker, a date picker and the like) uses layout logic.

```python
from carterkit import Layout
layout = Layout("Water", id="water")
volume = layout.ui.slider("Volume", value=5, step=1, keep=True)
```

## Show a number from a website

`source=layout.web(url, path=..., every=...)`

- Arguments: url: the address, written in full (`https://...`). path: where the number is in the answer, as dotted names such as `main.temp`. every: seconds between reads, 60 to 86400, default 900.
- Applies to: a control that shows a number: `gauge`, `progressRing`, `sparkline`, `statTile`.
- Runs on every phone: the app reads the address by itself, on every copy, and the address's host is added to the layout's hosts for you. A handler or a button that reads or changes this control is a build error. The control can't have `does=` itself; put `does=` on a separate button. Read the number in Python with `@layout.feed(url, every=..., into=...)` instead (that uses layout logic). A fresh open with no network shows the starting `value`, not the last reading, so give it a starting value that can't be mistaken for a reading.

```python
from carterkit import Layout
layout = Layout("Water", id="water")
temp = layout.ui.gauge("Temp", value=0, source=layout.web("https://api.example.com/now", path="main.temp", every=600))
```

## Two meanings of "shared"

`shared=True` on a control means every copy of the layout, between phones, has the same value, and that uses layout
logic. The local store's `"shared": true` means a collection several layouts on the same phone can use. They are
different things.

## Give it id= before you rename it

A control's id comes from its label, so a new label is a new field, and the value kept under the old one stays behind.
Give the control `id="glasses_today"` before you rename its label and the kept value carries on. A control that starts
being used by a handler, or stops, moves between the app and layout logic and its kept value starts again from its
starting value too; `carterkit check` warns about both when an earlier build sits beside the file.

## Need more? Write a handler

Anything outside this list is a handler: code that runs when something happens. A layout with a handler uses layout
logic, and the handler form of the first examples is on [[make-it-remember]], [[count-today-start-fresh-tomorrow]] and
[[show-a-number-from-the-web]]. A control the handler never touches stays on the app's own path. [[share-it-with-someone]]
needs layout logic.
