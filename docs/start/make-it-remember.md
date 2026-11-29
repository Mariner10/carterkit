---
id: make-it-remember
title: Make it remember
answers: ["how do I make a number stay after I close the app", "how do I keep a count", "how do I make a counter", "how do I add one each time I press a button", "why did my number go back to zero", "will my count still be there tomorrow"]
words: [layout, control, value]
see: [readouts, buttons, stat-tile, button]
---
# Make it remember

A layout that remembers is for a number you add to over days, such as a count of coffees or laps, where it must still be
there when you open the layout again. Say `keep=True` on the control and its value comes back after you close the
layout, restart the phone or turn it off.

```python
"""A counter that remembers its number. Build: carterkit build counter.py; try it: carterkit run counter.py."""
from carterkit import Layout

layout = Layout("Counter")
count = layout.ui.statTile("Count", value=0, keep=True)
plus = layout.ui.button("+1")


@plus.on
def add():
    count.value += 1
```

Name the control first, then decorate the name: the phone's Python can't take `@layout.ui.button(...).on`.

## How it works

- `layout.ui.statTile("Count", value=0, keep=True)` puts a stat tile on the layout. `value=0` is what it shows the
  first time.
- `keep=True` saves the value each time it changes and puts it back when the layout starts again.
- `@plus.on` runs the function under it each time the `plus` button is pressed.
- `count.value += 1` changes the number on screen. Nothing else is needed to show it.

## Pick something else when

- The number should start again each morning: [[count-today-start-fresh-tomorrow]].
- The number comes from the web, not from your presses: [[show-a-number-from-the-web]].
- Two people press the same count: [[share-it-with-someone]].
- You want a record of every press, with the time, rather than one number: [[plan-and-keep-records]].

Controls used: [[stat-tile]], [[button]].
