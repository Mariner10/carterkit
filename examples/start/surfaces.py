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
