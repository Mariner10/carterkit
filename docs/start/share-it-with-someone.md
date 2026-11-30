---
id: share-it-with-someone
title: Share it with someone
answers: ["how do I share a counter with someone", "how do I keep a score with another person", "how do I make two phones show the same number", "how do I make a shared tally", "how do I let someone else add to it", "what happens if we both press at once", "how do I show a number that other people change"]
words: [layout, control, value]
see: [readouts, buttons, stat-tile, button]
---
# Share it with someone

A shared tally is for a number two people add to, such as a score, a shopping count or chores done, where each sees
the same figure on their own phone. Say `shared=True` on the control and every copy of the layout keeps it. A shared control uses layout logic, and
`carterkit check` says so; the app's own `does=` forms are in [[what-a-control-can-do]].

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

Name the control first, then decorate the name: the phone's Python can't take `@layout.ui.button(...).on`.

## How the other person gets it

The copies meet through a Room the layout is shared in; the app's part of that is still to come. Today the tally is
the same on every copy that meets, which means the kit's two-copy test (`testing.PeerRoom`); `carterkit run` starts
one copy and does not connect it to others.

Copies must be the same build of the layout. A copy of another build is not listened to, and it is reported once;
update the older copy and they meet again.

## How it works

- `shared=True` keeps the stat tile's value in `layout.shared`, which every copy of the layout has. A change on any
  copy, by pressing a button or by moving the control, shows on all of them.
- `@plus.on` runs `add` when the button is pressed. `tally.value += 1` is all it takes.
- If a copy is away, it goes on alone with what it had and catches up when the copies find each other again. A drop
  too short to notice may only catch up at the next change.
- If both press at once, the newest write wins, so two near-simultaneous presses can count as one. A score that must
  never lose a press does not fit `shared=True`.
- A shared value is small: numbers, short words, short lists, not pictures. When your code assigns one that is too
  big to share, the assignment is refused: nothing changes, the handler stops there, and the error names the limit.
  A too-big value that comes from a person moving the control is put back to what it was and reported. So is a
  change that would take all the shared values together past 48 KB, and the tool names the limit.
  `shared=True` already remembers the value, so it is not used with `keep=True`.

## Pick something else when

- Only you press and nobody else needs to see it: [[make-it-remember]].
- You want to message the other person, not share a number: [[talk-to-people]].
- The number comes from a website: [[show-a-number-from-the-web]].

Controls used: [[stat-tile]], [[button]].
