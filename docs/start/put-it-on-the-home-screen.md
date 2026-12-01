---
id: put-it-on-the-home-screen
title: Put it on the Home Screen
answers: ["how do I make a widget", "how do I show a number on the Home Screen", "how do I show it on the Lock Screen", "how do I add a Live Activity", "how do I show it in the Dynamic Island", "can I put a button in Control Center", "can a widget have a button", "how do I see my layout without opening the app"]
words: [layout, control, value]
see: [glance, widgets, live-activity, lock-screen, count-today-start-fresh-tomorrow]
---
# Put it on the Home Screen

A layout can show its controls outside the app: in a widget on the Home Screen or Lock Screen, and in a Live Activity
(the Dynamic Island and a banner on the Lock Screen). You name the controls to show; each keeps its look, so a gauge
is a gauge and a ring is a ring.

```python
"""Water today on the Home Screen and the Lock Screen. Build: carterkit build surfaces.py; try it: carterkit run surfaces.py."""
from carterkit import Layout

layout = Layout("Water today")
total = layout.ui.progressRing("Today", value=0, min=0, max=2000, keep=True, daily=True)
goal = layout.ui.label("Goal", value="2000 ml")
plus = layout.ui.button("+250", does=total.add(250))
layout.widget(total, size="small")
layout.widget([total, goal], size="medium")
layout.widget(total, size="circle")
layout.live_activity([total, goal])
layout.lock_screen(total)
```

## How it works

- `layout.widget(total, size="small")` offers a widget that shows the control. Each argument is one row; a list is
  one row of several, as in `layout.widget([total, goal], size="medium")`. The sizes are `"small"`, `"medium"` and
  `"large"` for the Home Screen and `"lock"`, `"circle"` and `"inline"` for the Lock Screen. Small, lock, circle and
  inline show one row; circle and inline one control. `title=` names it in the widget gallery.
- `layout.live_activity([total, goal])` shows the controls in the Dynamic Island and on the Lock Screen while the
  layout is open. There is room for two rows.
- `layout.lock_screen(total)` chooses what the Lock Screen banner shows; without it the banner shows what the Live
  Activity shows.
- These are offers. The person adds each widget themselves, can turn Live Activities off, and iOS decides how often
  a widget refreshes.
- Naming a control here does not make it use layout logic: the example still runs on every phone.

## What it can't do yet

- Surfaces show values in this version. A button on a widget or in the Live Activity (`buttons=`), and
  `layout.control_center(...)`, are refused when you build; they arrive with a later CAR-TER. A toggle, stepper or
  slider named for a surface shows what it holds and can't be pressed there.
- A widget shows the last value the app wrote. A daily number goes back to zero when the app is next opened, not at
  midnight on the widget: until then the widget still shows yesterday's total.

## Pick something else when

- You want more than a row of controls can say: the reference lists every size and its limits, [[widgets]],
  [[live-activity]] and [[lock-screen]].

Controls used: [[progress-ring]], [[label]], [[button]].
