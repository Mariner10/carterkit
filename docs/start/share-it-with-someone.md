---
id: share-it-with-someone
title: Share it with someone
answers: ["how do I share a counter with someone", "how do I keep a score with another person", "how do I make two phones show the same number", "how do I make a shared tally", "how do I let someone else add to it", "what happens if we both press at once", "how do I show a number that other people change"]
words: [layout, control, value, card]
see: [readouts, buttons, stat-tile, button]
---
# Share it with someone

A shared tally is for a number two people add to, such as a score, a shopping count or chores done, where each sees
the same figure on their own phone. Put the number in `layout.shared` and every copy of the layout keeps it.

```python
"""A tally two people share: either one presses, both see it. Build: carterkit build share.py; try it: carterkit run share.py."""
from carterkit import Layout

layout = Layout("Tally")
tally = layout.ui.statTile("Tally", value=0)
plus = layout.ui.button("+1")


@layout.every(3600, now=True)
async def show():
    layout.shared.bind("n", tally.id, 0)


@plus.on
async def add():
    await layout.shared.set("n", layout.shared.get("n", 0) + 1)
```

## How it works

- `layout.shared` holds named values that every copy of the layout shares. Here it holds one, named `"n"`.
- `layout.shared.bind("n", tally.id, 0)` shows it on the stat tile now and after every change, on your phone or the
  other. `0` is shown while nothing has been set. `every(..., now=True)` runs it when the layout starts.
- `@plus.on` runs `add` when the button is pressed; it reads the tally, adds one and writes it back with `layout.shared.set`.
- If both press at once, the newest write wins, so two near-simultaneous presses can count as one. For a score that
  must never lose a press, give each person their own value and add them up.
- Shared values are small, about 48 KB together: numbers and short words, not pictures.

## Pick something else when

- Only you press and nobody else needs to see it: [[make-it-remember]].
- You want to message the other person, not share a number: [[talk-to-people]].
- The number comes from a website: [[show-a-number-from-the-web]].

Controls used: [[stat-tile]], [[button]].
