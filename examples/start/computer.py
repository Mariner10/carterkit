"""How busy this computer is, every few seconds. Run it: carterkit run computer.py."""
import os
from carterkit import Layout

layout = Layout("Computer")
busy = layout.ui.gauge("Busy", value=0, min=0, max=100, unit="percent")


def reading():
    return min(100, round(100 * os.getloadavg()[0] / (os.cpu_count() or 1)))


@layout.every(5, now=True)
def look():
    busy.value = reading()
