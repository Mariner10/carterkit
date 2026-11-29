"""A tally two people share: either one presses, both see it. Build: carterkit build share.py; try it: carterkit run share.py."""
from carterkit import Layout

layout = Layout("Tally")
tally = layout.ui.statTile("Tally", value=0, shared=True)
plus = layout.ui.button("+1")


@plus.on
def add():
    tally.value += 1
