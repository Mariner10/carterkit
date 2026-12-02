---
id: what-a-control-can-do
title: What a control can do
answers: ["how do I make a button add one", "how do I show a number from a website", "what can a button do without code", "when does my layout need layout logic", "how do I change a number with a button", "what runs on every phone", "why does my layout need layout logic", "how do I rename a control and keep its value", "how do I add a row to a log with a button", "how do I show a chart of a log", "how do I save each code I scan"]
words: [layout, control, value]
see: [make-it-remember, count-today-start-fresh-tomorrow, show-a-number-from-the-web, keep-a-log, put-it-on-the-home-screen, share-it-with-someone, buttons, button, stat-tile]
---
# What a control can do

A control can do a small set of things without any code of yours running: a button adds to a number, takes from it,
sets it or flips it, a control keeps what a person does to it, a control shows a number read from a website, and a
button, or a control with the value it sends, adds a row to a log that a list, a chart and a total show. Those
run in the app, so they run on every phone, with nothing to switch on. This page lists each one, and says when a
layout needs layout logic instead.

Say it with `does=` on a button or on the control that sends the value (or `source=` on a control that shows one).
`carterkit check` says, control by control, whether each one "runs on every phone" or "uses layout logic", and why.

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

## Add a row to a log

`does=drinks.add(field=value, ...)`

- Arguments: one value for each field to fill: a number, text, `True` or `False`, and `"now"` or `"today"` for a date field. `drinks` is what `layout.records("drinks", ml="number", kind="string")` returned.
- Applies to: a button: `button`.
- Runs on every phone, always: the app adds the row by itself. It has no layout logic form in this version, so a handler on that button, or `add` in a list of actions, is a build error.

```python
from carterkit import Layout
layout = Layout("Water log", id="water_log")
drinks = layout.records("drinks", ml="number", kind="string")
glass = layout.ui.button("Glass", does=drinks.add(ml=250, kind="water"))
total = layout.ui.statTile("Total", value=0, source=drinks.view(total="ml:sum"))
```

## Save what a person fills in as a row

`does=readings.add(field=an_input, ...)`

- Arguments: an input control for each field the person fills in (fixed values can be mixed in). The inputs and the button sit in one group, which becomes a form: the button saves the row and clears the inputs.
- Applies to: a button, with these inputs: `colorPicker`, `datePicker`, `picker`, `segmentedControl`, `slider`, `stepper`, `textInput`, `toggle`.
- Runs on every phone, always. Every input in the group belongs to the row, an input there can't have `keep=`, `daily=`, `shared=`, `does=`, `source=` or a handler, and one group saves one row; each is refused with a message.

```python
from carterkit import Layout
layout = Layout("Readings", id="readings")
readings = layout.records("readings", temp="number", note="string")
with layout.ui.group("New reading") as new:
    temp = new.ui.stepper("Temp", value=20, min=-30, max=50)
    note = new.ui.textInput("Note")
    save = new.ui.button("Save", does=readings.add(temp=temp, note=note))
count = layout.ui.statTile("Count", value=0, source=readings.view(total="count"))
```

## Add a row with what a control sends

`does=codes.add(field=codes.value, ...)`

- Arguments: `codes.value` for the field the control's own value goes in, of the kind it sends: text from a camera (each code or line of text it reads), a text input (on Return), a picker or a segmented control (each pick); a number from a stepper (each step) or a slider (when you let go); a date from a date picker; on or off from a toggle. Other fields take fixed values, as for a button. No Save button.
- Applies to: a control that sends a value of its own: `camera`, `datePicker`, `picker`, `segmentedControl`, `slider`, `stepper`, `textInput`, `toggle`.
- Runs on every phone, always: the app adds a row each time the control sends. A camera sends the same code again only after its `debounce` (3 seconds unless you say), and a slider is given `continuous=False`, so it adds one row when you let go. The control keeps nothing of its own: `keep=`, `daily=`, `shared=`, a handler or a field of another kind are refused with a message. A color picker sends while you drag through colors, so it saves its choice through a form (above).

```python
from carterkit import Layout
layout = Layout("Scans", id="scans")
codes = layout.records("codes", code="string")
scan = layout.ui.camera("Scan", scan=["barcode"], does=codes.add(code=codes.value))
count = layout.ui.statTile("Count", value=0, source=codes.view(total="count"))
```

## Show a log: rows, a total or a chart

`source=drinks.view(where=, since=, order=, limit=, group=, total=, fill=)`

- Arguments: nothing: the rows. `total`: one number, `"count"` or a field and `sum`, `avg`, `min` or `max`, like `"ml:sum"`. `group`: one value per group, a field, a date field by `day`, `week`, `month` or `year` like `"when:day"`, or just `"day"` for when each row was added. `since`: only rows added since the start of `"today"`, `"week"`, `"month"` or `"year"`. `where`: only rows that match, like `{"kind": "tea"}`. `order`: `"newest"`, `"oldest"` or a field. `limit`: 1 to 1000. `fill`: also the empty days of a chart.
- Applies to: rows: `list`, `logConsole`. One number: a control that shows a number, such as `statTile`, `gauge`, `progressRing` or `label`. Groups: `chart`, `pieChart`, `heatmap`, `sparkline`, `list`.
- Runs on every phone, always: the app reads the rows by itself and refreshes when one is added. A handler or a button that reads or changes this control is a build error. A chart or list filled this way needs no starting `value`.

```python
from carterkit import Layout
layout = Layout("Water log", id="water_log")
drinks = layout.records("drinks", ml="number", kind="string")
glass = layout.ui.button("Glass", does=drinks.add(ml=250, kind="water"))
today = layout.ui.statTile("Today", value=0, source=drinks.view(total="ml:sum", since="today"))
by_day = layout.ui.chart("By day", source=drinks.view(group="day", total="ml:sum"))
latest = layout.ui.list("Latest", source=drinks.view(order="newest", limit=20))
```

## Chart the past days of a daily count

`source=glasses.history(by)`

- Arguments: by: `"day"` (the default), `"week"`, `"month"` or `"year"`.
- Applies to: `chart`, `sparkline`, `list`, reading a number control with `keep=True, daily=True`.
- Runs on every phone while the app counts the number by itself (see Count each day). When the count uses layout logic there is no log to read, and that is a build error that says why.

```python
from carterkit import Layout
layout = Layout("Water", id="water")
glasses = layout.ui.statTile("Glasses today", value=0, keep=True, daily=True)
plus = layout.ui.button("Plus", does=glasses.add(1))
past = layout.ui.chart("Past days", source=glasses.history())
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
