"""A counter that remembers its number, with a handler (layout logic). Build: carterkit build counter_handler.py; try it: carterkit run counter_handler.py."""
from carterkit import Layout

layout = Layout("Counter")
count = layout.ui.statTile("Count", value=0, keep=True)
plus = layout.ui.button("+1")


@plus.on
def add():
    count.value += 1
