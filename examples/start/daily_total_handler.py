"""Water drunk today, with a handler (layout logic). Build: carterkit build daily_total_handler.py; try it: carterkit run daily_total_handler.py."""
from carterkit import Layout

layout = Layout("Water today")
total = layout.ui.statTile("Millilitres today", value=0, keep=True, daily=True)
plus = layout.ui.button("+250")


@plus.on
def add():
    total.value += 250
