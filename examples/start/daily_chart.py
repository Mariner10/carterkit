"""Water drunk today, with a chart of the past days. Build: carterkit build daily_chart.py; try it: carterkit run daily_chart.py."""
from carterkit import Layout

layout = Layout("Water today")
total = layout.ui.statTile("Millilitres today", value=0, keep=True, daily=True)
plus = layout.ui.button("+250", does=total.add(250))
past = layout.ui.chart("Past days", source=total.history())
