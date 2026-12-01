---
id: count-today-start-fresh-tomorrow
title: Count today, start fresh tomorrow
answers: ["how do I count something each day", "how do I reset a number at midnight", "how do I track water I drink today", "how do I make a daily total", "how do I add a fixed amount with one button", "how do I start again every morning"]
words: [layout, control, value]
see: [readouts, buttons, stat-tile, button]
---
# Count today, start fresh tomorrow

A daily total is for something you add to through the day, such as water, steps or cups of tea, that begins at zero
again each morning. Say `daily=True` on the control and it goes back to its starting `value` when the day changes.

```python
"""Water drunk today, back to zero each morning. Build: carterkit build daily_total.py; try it: carterkit run daily_total.py."""
from carterkit import Layout

layout = Layout("Water today")
total = layout.ui.statTile("Millilitres today", value=0, keep=True, daily=True)
plus = layout.ui.button("+250", does=total.add(250))
```

## How it works

- `value=0` is the number the day starts with; `daily=True` puts it back there at the start of each day, by the phone's
  clock, without anything running. If the phone was off at midnight, the total shows 0 when the layout opens.
- `keep=True` makes the total survive closing the layout, so it is still right at supper after a morning of glasses.
- `does=total.add(250)` makes the button add 250 each time it is pressed. Change the number for another amount. The
  app does this by itself, so it runs on every phone.
- Each press is a row in a log that keeps its day, so yesterday's presses are still there; the control shows today's.
  The log holds up to 50,000 rows; after that new presses are refused, and there is no clean-up in this version.
  `carterkit check` says so for each daily count.

## See the past days

Because each press is kept with its day, a chart can show what the total came to on each past day. Give a chart or
sparkline `source=total.history()`; `history("week")` totals by week, and `"month"` and `"year"` work too.

```python
"""Water drunk today, with a chart of the past days. Build: carterkit build daily_chart.py; try it: carterkit run daily_chart.py."""
from carterkit import Layout

layout = Layout("Water today")
total = layout.ui.statTile("Millilitres today", value=0, keep=True, daily=True)
plus = layout.ui.button("+250", does=total.add(250))
past = layout.ui.chart("Past days", source=total.history())
```

The chart reads the log the app keeps, so it works while the app counts by itself: with `keep=True`, `daily=True`,
a start of 0 and buttons that `add` or `sub`. With a handler on the total there is no log, and `carterkit check`
says so.

## Need more? Write a handler

When pressing should do more than add, write a handler. It runs as layout logic, so layout logic keeps the total
instead of the app. Switching a layout you already use to the handler form starts the kept total again from its
starting value, and `carterkit check` warns when an earlier build sits beside the file.

```python
"""Water drunk today, with a handler (layout logic). Build: carterkit build daily_total_handler.py; try it: carterkit run daily_total_handler.py."""
from carterkit import Layout

layout = Layout("Water today")
total = layout.ui.statTile("Millilitres today", value=0, keep=True, daily=True)
plus = layout.ui.button("+250")


@plus.on
def add():
    total.value += 250
```

Name the control first, then decorate the name: the phone's Python can't take `@layout.ui.button(...).on`.

## Pick something else when

- The number should never reset: [[make-it-remember]].
- You want each entry kept, with its own fields, a list and a chart: [[keep-a-log]].
- You want each day kept, to see a week or a streak: [[track-a-habit]].
- The amount is typed in rather than a fixed step: a stepper or entry in [[inputs]].

Controls used: [[stat-tile]], [[button]].
