"""A tally two people share: either one presses, both see it. Build: carterkit build share.py; try it: carterkit run share.py."""
from carterkit import Layout

layout = Layout("Tally")
tally = layout.ui.statTile("Tally", value=0)
plus = layout.ui.button("+1")


@layout.every(3600, now=True)
async def show():
    layout.shared.bind("n", tally.id, 0)


@plus.on
async def add():
    await layout.shared.set("n", layout.shared.get("n", 0) + 1)
