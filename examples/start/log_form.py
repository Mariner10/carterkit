"""Log a reading you type in: the inputs and Save sit in one group, and Save adds them as one row. Build: carterkit build log_form.py; try it: carterkit run log_form.py."""
from carterkit import Layout

layout = Layout("Readings")
readings = layout.records("readings", temp={"type": "number", "unit": "°C"}, note="string")
with layout.ui.group("New reading", cols=4) as new:
    temp = new.ui.stepper("Temp", value=20, min=-30, max=50)
    note = new.ui.textInput("Note")
    save = new.ui.button("Save", does=readings.add(temp=temp, note=note))
count = layout.ui.statTile("Readings", value=0, source=readings.view(total="count"))
mean = layout.ui.statTile("Average", value=0, unit="°C", source=readings.view(total="temp:avg"))
with layout.tab("All"):
    rows = layout.ui.list("All readings", source=readings.view(order="newest", limit=100))
