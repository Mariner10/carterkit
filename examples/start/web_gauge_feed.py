"""The temperature in Oslo now, read by a handler (layout logic). Build: carterkit build web_gauge_feed.py; try it: carterkit run web_gauge_feed.py."""
from carterkit import Layout

layout = Layout("Oslo")
now = layout.ui.gauge("Oslo now", value=0, min=-20, max=40, unit="celsius")


@layout.feed("https://api.open-meteo.com/v1/forecast?latitude=59.91&longitude=10.75&current=temperature_2m",
             every=900, into=now)
def read(raw):
    return raw["current"]["temperature_2m"]
