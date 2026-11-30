"""Water drunk today, back to zero each morning. Build: carterkit build daily_total.py; try it: carterkit run daily_total.py."""
from carterkit import Layout

layout = Layout("Water today")
total = layout.ui.statTile("Millilitres today", value=0, keep=True, daily=True)
plus = layout.ui.button("+250", does=total.add(250))
