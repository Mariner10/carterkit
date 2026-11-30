"""The temperature in Oslo now, from the web. Build: carterkit build web_gauge.py; try it: carterkit run web_gauge.py."""
from carterkit import Layout

layout = Layout("Oslo")
oslo = layout.web("https://api.open-meteo.com/v1/forecast?latitude=59.91&longitude=10.75&current=temperature_2m",
                  path="current.temperature_2m", every=900)
now = layout.ui.gauge("Oslo now", value=-99, min=-100, max=40, unit="celsius", source=oslo)
