---
id: share-it-with-someone
title: Share it with someone
answers: ["how do I share a counter with someone", "how do I keep a score with another person", "how do I make two phones show the same number", "how do I make a shared tally", "how do I let someone else add to it", "what happens if we both press at once", "how do I show a number that other people change"]
words: [layout, control, value, card]
see: [readouts, buttons, stat-tile, button]
---
# Share it with someone

A shared tally is for a number two people add to, such as a score, a shopping count or chores done, where each sees
the same figure on their own phone. Say `shared=True` on the control and every copy of the layout keeps it.

```python
"""A tally two people share: either one presses, both see it. Build: carterkit build share.py; try it: carterkit run share.py."""
from carterkit import Layout

layout = Layout("Tally")
tally = layout.ui.statTile("Tally", value=0, shared=True)
plus = layout.ui.button("+1")


@plus.on
def add():
    tally.value += 1
```

## How it works

- `shared=True` keeps the stat tile's value in `layout.shared`, which every copy of the layout has. A change on any
  copy, by pressing a button or by moving the control, shows on all of them.
- `@plus.on` runs `add` when the button is pressed. `tally.value += 1` is all it takes.
- If a copy is offline, it goes on alone and its changes go out when the copies meet again. The newest change wins.
- If both press at once, the newest write wins, so two near-simultaneous presses can count as one. For a score that
  must never lose a press, give each person their own value and add them up.
- Shared values are small, about 48 KB together: numbers and short words, not pictures. `shared=True` already
  remembers the value, so it is not used with `keep=True`.

## Pick something else when

- Only you press and nobody else needs to see it: [[make-it-remember]].
- You want to message the other person, not share a number: [[talk-to-people]].
- The number comes from a website: [[show-a-number-from-the-web]].

Controls used: [[stat-tile]], [[button]].
