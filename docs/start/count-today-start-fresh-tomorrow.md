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
plus = layout.ui.button("+250")


@plus.on
def add():
    total.value += 250
```

Name the control first, then decorate the name: the phone's Python can't take `@layout.ui.button(...).on`.

## How it works

- `value=0` is the number the day starts with; `daily=True` puts it back there at the start of each day, by the phone's
  clock.
- `keep=True` makes the total survive closing the layout, so it is still right at supper after a morning of glasses.
- `@plus.on` runs `add` each time the `+250` button is pressed, and it adds 250. Change the number in `add` for another amount.
- If the phone was off at midnight, the total is reset the next time the layout opens.

## Pick something else when

- The number should never reset: [[make-it-remember]].
- You want each day kept, to see a week or a streak: [[track-a-habit]].
- The amount is typed in rather than a fixed step: a stepper or entry in [[inputs]].

Controls used: [[stat-tile]], [[button]].
