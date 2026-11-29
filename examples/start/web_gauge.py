"""The temperature in Oslo now, from the web. Build: carterkit build web_gauge.py; try it: carterkit run web_gauge.py."""
from carterkit import Layout

layout = Layout("Oslo")
now = layout.ui.gauge("Oslo now", value=0, min=-20, max=40, unit="celsius", keep=True)


@layout.feed("https://api.open-meteo.com/v1/forecast?latitude=59.91&longitude=10.75&current=temperature_2m",
             every=900)
def read(raw):
    now.value = raw["current"]["temperature_2m"]
    return {}
