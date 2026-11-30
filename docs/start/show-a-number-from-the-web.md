---
id: show-a-number-from-the-web
title: Show a number from the web
answers: ["how do I show the temperature", "how do I show a number from a website", "how do I show something that updates by itself", "how do I read a web address and show the result", "how do I show a number on a dial", "what happens when the website is down", "how often does it refresh"]
words: [layout, control, value, hub]
see: [readouts, data, gauge, stat-tile]
---
# Show a number from the web

A web number is for a figure that lives somewhere else, such as the weather, a price or a water level, and that you
want on a dial without typing it in. The app reads an address every few minutes and shows what it finds, on every
phone, with nothing running.

```python
"""The temperature in Oslo now, from the web. Build: carterkit build web_gauge.py; try it: carterkit run web_gauge.py."""
from carterkit import Layout

layout = Layout("Oslo")
oslo = layout.web("https://api.open-meteo.com/v1/forecast?latitude=59.91&longitude=10.75&current=temperature_2m",
                  path="current.temperature_2m", every=900)
now = layout.ui.gauge("Oslo now", value=-99, min=-20, max=40, unit="celsius", source=oslo)
```

## How it works

- `layout.web(address, path=..., every=900)` reads that address every 900 seconds (15 minutes; 60 to 86400). The address
  is written out in full, so the layout can tell the app which site it talks to.
- `path` says where the number is in the answer, as dotted names: `current.temperature_2m` is the `temperature_2m`
  inside `current`.
- `source=oslo` puts that number on the gauge. `min`, `max` and `unit` give the dial its range; a unit like `celsius`
  shows in the viewer's own scale.
- A fresh open with no network shows the starting `value`, not the last reading. So the starting value here is `-99`,
  which can't be mistaken for a temperature. -99 is past the bottom of the dial, so the needle sits at the bottom until the first reading. If the site stops answering, the app marks the value stale after three missed reads. Nothing is made up.

## Need more? Write a handler

To change the number before it is shown, such as a unit or a sum of two values, write a handler. It runs as layout
logic ("uses layout logic" in `carterkit check`).

```python
"""The temperature in Oslo now, read by a handler (layout logic). Build: carterkit build web_gauge_feed.py; try it: carterkit run web_gauge_feed.py."""
from carterkit import Layout

layout = Layout("Oslo")
now = layout.ui.gauge("Oslo now", value=0, min=-20, max=40, unit="celsius")


@layout.feed("https://api.open-meteo.com/v1/forecast?latitude=59.91&longitude=10.75&current=temperature_2m",
             every=900, into=now)
def read(raw):
    return raw["current"]["temperature_2m"]
```

## Pick something else when

- The numbers arrive from your own hub and change while you watch, with warning levels: [[show-a-feed]].
- More about what a control can do without code: [[what-a-control-can-do]].
- The number comes from your presses: [[make-it-remember]].
- Two people should see the same number: [[share-it-with-someone]].

Controls used: [[gauge]]. Dials and stat tiles: [[readouts]]; where values come from: [[data]].
