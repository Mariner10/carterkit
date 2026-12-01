---
id: put-it-on-the-home-screen
title: Put it on the Home Screen
answers: ["how do I make a widget", "how do I show a number on the Home Screen", "how do I show it on the Lock Screen", "how do I add a Live Activity", "how do I show it in the Dynamic Island", "how do I add a button to Control Center", "how do I use the Action button", "how do I see my layout without opening the app"]
words: [layout, control, value]
see: [glance, widgets, live-activity, lock-screen, control-center, count-today-start-fresh-tomorrow]
---
# Put it on the Home Screen

A layout can show its controls outside the app: in a widget on the Home Screen or Lock Screen, in a Live Activity
(the Dynamic Island and a banner on the Lock Screen), and as a button in Control Center. You name the controls to
show; each keeps its look, so a gauge is a gauge and a ring is a ring.

```python
"""Water today on the Home Screen, the Lock Screen and in Control Center. Build: carterkit build surfaces.py; try it: carterkit run surfaces.py."""
from carterkit import Layout

layout = Layout("Water today")
total = layout.ui.progressRing("Today", value=0, min=0, max=2000, keep=True, daily=True)
plus = layout.ui.button("+250", does=total.add(250))
layout.widget(total, size="small")
layout.widget([total, plus], size="medium")
layout.widget(total, size="circle")
layout.live_activity(total, buttons=[plus])
layout.lock_screen(total)
layout.control_center(plus, label="Glass of water", icon="drop.fill")
```

## How it works

- `layout.widget(total, size="small")` offers a widget that shows the control. Each argument is one row; a list is
  one row of several, as in `layout.widget([total, plus], size="medium")`. The sizes are `"small"`, `"medium"` and
  `"large"` for the Home Screen and `"lock"`, `"circle"` and `"inline"` for the Lock Screen. Small, lock, circle and
  inline show one row; circle and inline one control. `title=` names it in the widget gallery.
- `layout.live_activity(total, buttons=[plus])` shows the control in the Dynamic Island and on the Lock Screen while
  the layout is open. There is room for two rows, and the buttons share the last one. A button, toggle, stepper or
  slider can go in `buttons=`.
- `layout.lock_screen(total)` chooses what the Lock Screen banner shows; without it the banner shows what the Live
  Activity shows.
- `layout.control_center(plus, label="Glass of water", icon="drop.fill")` offers a button for Control Center, the
  Lock Screen corners and the Action button. It takes a toggle or a button. A stepper or slider becomes a button that
  moves it: `layout.control_center(volume, step=10)`, and again with `step=-10` for down.
- These are offers. The person adds each widget and Control Center button themselves, can turn Live Activities off,
  and iOS decides how often a widget refreshes.
- Naming a control here does not make it use layout logic: the example still runs on every phone.

## Pick something else when

- You want more than a row of controls can say: the widget pages in the reference list every size and its limits,
  [[widgets]], [[live-activity]], [[lock-screen]] and [[control-center]].

Controls used: [[progress-ring]], [[button]].
