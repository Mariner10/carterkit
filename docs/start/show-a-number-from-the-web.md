---
id: show-a-number-from-the-web
title: Show a number from the web
answers: ["how do I show the temperature", "how do I show a number from a website", "how do I show something that updates by itself", "how do I read a web address and show the result", "how do I show a number on a dial", "what happens when the website is down", "how often does it refresh"]
words: [layout, control, value, card, hub]
see: [readouts, data, gauge, stat-tile]
---
# Show a number from the web

A web number is for a figure that lives somewhere else, such as the weather, a price or a water level, and that you
want on a dial without typing it in. The layout reads an address every few minutes and shows what it finds.

```python
"""The temperature in Oslo now, from the web. Build: carterkit build web_gauge.py; try it: carterkit run web_gauge.py."""
from carterkit import Layout

layout = Layout("Oslo")
now = layout.ui.gauge("Oslo now", value=0, min=-20, max=40, unit="celsius", keep=True)


@layout.feed("https://api.open-meteo.com/v1/forecast?latitude=59.91&longitude=10.75&current=temperature_2m",
             every=900)
def read(raw):
    now.value = raw["current"]["temperature_2m"]
    return {}
```

## How it works

- `@layout.feed(address, every=900)` reads that address every 900 seconds (15 minutes; at least 60). The address is
  written out in full, so the layout can tell the app which site it talks to.
- The function gets the answer, already read as data, and picks the number out of it.
- `now.value = ...` puts it on the gauge. `min`, `max` and `unit` give the dial its range; a unit like `celsius` shows
  in the viewer's own scale.
- `keep=True` keeps the last number, so the dial shows it when there is no connection. If the site does not answer, the
  last number stays and nothing is made up.

## Pick something else when

- The numbers arrive from your own hub and change while you watch, with warning levels: [[show-a-feed]].
- The number comes from your presses: [[make-it-remember]].
- Two people should see the same number: [[share-it-with-someone]].

Controls used: [[gauge]]. Dials and tiles: [[readouts]]; where values come from: [[data]].
