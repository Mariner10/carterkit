---
id: keep-a-log
title: Keep a log
answers: ["how do I keep a log", "how do I record each time something happens", "how do I show a list of entries", "how do I chart my entries by day", "how do I add an entry with a form", "how do I count or total my entries", "how do I track what I drink or spend", "how do I keep records on the phone", "how do I save what I scan", "how do I log barcodes", "how do I save each value a control sends"]
words: [layout, control, value]
see: [what-a-control-can-do, count-today-start-fresh-tomorrow, lists, charts, list, chart, stat-tile, local-store, camera]
---
# Keep a log

A log is for things that happen one at a time and are worth keeping: each glass of water, each run, each reading.
Every entry is a row in a table the app keeps on the phone. A button adds a row, and a list, a chart and a total show
the rows. The app does all of it by itself, so a log runs on every phone, and the rows are still there after the
layout is closed, edited or replaced.

```python
"""A water log: each glass is a row the app keeps, with today's total, a chart by day and the latest rows. Build: carterkit build log.py; try it: carterkit run log.py."""
from carterkit import Layout

layout = Layout("Water log")
drinks = layout.records("drinks", ml="number", kind="string")
glass = layout.ui.button("Glass", does=drinks.add(ml=250, kind="water"))
tea = layout.ui.button("Tea", does=drinks.add(ml=200, kind="tea"))
today = layout.ui.statTile("Today", value=0, unit="ml", source=drinks.view(total="ml:sum", since="today"))
by_day = layout.ui.chart("By day", source=drinks.view(group="day", total="ml:sum"))
with layout.tab("Latest"):
    latest = layout.ui.list("Latest", source=drinks.view(order="newest", limit=20))
```

## How it works

- `layout.records("drinks", ml="number", kind="string")` declares the table: its name, then each field and its type.
  The types are `"string"`, `"number"`, `"integer"`, `"bool"`, `"date"` and `"json"`. Every row also gets the moment
  it was added, from the app.
- `does=drinks.add(ml=250, kind="water")` makes the button add one row with those values. A date field takes
  `"now"` or `"today"`. A field you leave out stays empty.
- `source=drinks.view(...)` says what a control shows of the rows:
  - nothing else: the rows themselves, for a list. `order="newest"` puts the latest first and `limit=20` keeps it short.
    The list gets a column per field.
  - `total="ml:sum"`: one number, for a stat tile, gauge, progress ring or label. Also `"ml:avg"`, `"ml:min"`,
    `"ml:max"` and `"count"`.
  - `group="day"`: one value per day the rows were added, for a chart, pie chart, sparkline or list. Also `"week"`,
    `"month"`, `"year"`, a field such as `group="kind"`, or a date field of your own by day, `group="when:day"`.
    Say what to work out per group with `total=`; without it the groups are counted. `fill=True` also shows the
    days with nothing.
  - `since="today"` keeps only the rows added today (`"week"`, `"month"`, `"year"`), and `where={"kind": "tea"}`
    only the rows that match.
- A control filled this way is the app's: a handler can't read or change it, and `carterkit check` says so. A table
  holds up to 50,000 rows.

## Type the entry in

When the person fills the entry in, put the inputs and the button in one group and give the inputs to `add`. The
group becomes a form: nothing is saved while the person types, and the button saves the whole row at once, then
clears the inputs.

```python
"""Log a reading you type in: the inputs and Save sit in one group, and Save adds them as one row. Build: carterkit build log_form.py; try it: carterkit run log_form.py."""
from carterkit import Layout

layout = Layout("Readings")
readings = layout.records("readings", temp={"type": "number", "unit": "°C"}, note="string")
with layout.ui.group("New reading", cols=4) as new:
    temp = new.ui.stepper("Temp", value=20, min=-30, max=50)
    note = new.ui.textInput("Note")
    save = new.ui.button("Save", does=readings.add(temp=temp, note=note))
count = layout.ui.statTile("Readings", value=0, source=readings.view(total="count"))
mean = layout.ui.statTile("Average", value=0, unit="°C", source=readings.view(total="temp:avg"))
with layout.tab("All"):
    rows = layout.ui.list("All readings", source=readings.view(order="newest", limit=100))
```

- An input can fill a field of its kind: a stepper, slider or text input a number, a text input or picker a text, a
  toggle an on or off, a date picker a date. A number typed into a text input is checked before it is saved.
- A field written with options, such as `temp={"type": "number", "unit": "°C"}`, shows its unit in the list. Other
  options are `label`, `required`, `default`, `choices` and `range`; `required` stops Save until the field is filled.
- Every input in that group belongs to the row, so keep other inputs outside the group. One group saves one row.

## Let the control add the row

A control that sends a value of its own can add the row by itself, with no Save button: give the field it fills
`codes.value`. Here each code the camera reads is a new row.

```python
"""Scan barcodes into a log the app keeps: each code the camera reads is a row, with no Save button. Build: carterkit build scan_log.py; try it: carterkit run scan_log.py."""
from carterkit import Layout

layout = Layout("Pantry scans")
codes = layout.records("codes", code="string", shelf="string")
scanner = layout.ui.camera("Scan", scan=["barcode"], debounce=5, haptic="success",
                           does=codes.add(code=codes.value, shelf="pantry"))
today = layout.ui.statTile("Scanned today", value=0, source=codes.view(total="count", since="today"))
with layout.tab("Scanned"):
    latest = layout.ui.list("Latest", source=codes.view(order="newest", limit=50))
```

- `codes.value` stands for what the control sends: the code or text a camera reads, the text of a text input when
  Return is pressed, the choice of a picker or segmented control, the number of a stepper (each step) or a slider
  (when you let go), the date of a date picker, on or off from a toggle. The field must be of that kind. The other
  fields take fixed values, like `shelf="pantry"`, or `"now"` for a date.
- The camera sends a code once it holds steady, and the same code again only after `debounce` seconds (3 unless you
  say). `sendMode="tap"` saves only the code you tap, and `scan=["text"]` reads printed text instead of barcodes.
- The control keeps nothing of its own, so it can't have `keep=`, `daily=`, `shared=` or a handler; `carterkit check`
  says so.

## Pick something else when

- You only need today's total, back to zero each morning: [[count-today-start-fresh-tomorrow]].
- One number that never resets: [[make-it-remember]].
- The entries come from a website: [[show-a-number-from-the-web]].

Controls used: [[button]], [[stat-tile]], [[chart]], [[list]], [[stepper]], [[text-input]], [[camera]].
