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
