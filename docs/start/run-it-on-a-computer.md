---
id: run-it-on-a-computer
title: Run it on a computer
answers: ["how do I show something from my computer on my phone", "how do I show how busy my computer is", "how do I read something every few seconds", "how do I make a layout that runs on my laptop", "how do I run a layout on a computer instead of the phone", "where does my code run"]
words: [layout, control, value, hub]
see: [readouts, data, gauge, show-a-feed]
---
# Run it on a computer

A layout that runs on a computer is for something only the computer can see, such as how busy it is, a folder that
fills up or a printer's state. The computer reads it every few seconds and the phone shows what it found.

```python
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
```

## How it works

- `carterkit run computer.py` makes this computer the hub: it runs your code and keeps the layout alive. The phone
  shows the gauge while the computer runs it; close it and the phone keeps the last value it had.
- `@layout.every(5, now=True)` runs `look` every 5 seconds, and once at the start.
- `busy.value = reading()` puts the number on the gauge. `reading` is plain Python; it asks the computer for its load
  and turns it into a percentage of its cores. Swap in anything the computer can read, such as `psutil.cpu_percent()`
  if you have psutil installed.
- Reading the system is fine here because the code runs on the computer. For the same reason this is a hub, not a
  package: `carterkit check computer.py` passes with a note saying so, and `carterkit build computer.py` refuses it,
  since the phone's Python cannot ask a computer about itself. Plain `check` does not run the file;
  `carterkit check --hub computer.py` runs it to check the layout it builds, so use that only on files you trust.
- Building or checking a file runs it. With the phone engine installed (`carter-engine`) it runs inside the
  engine, which has no files and no network; without it, it runs on this computer's Python with your rights, so
  only do that with files you trust (`check` and `build` say in one line when that happened). That goes for every
  layout file, not only a hub: `carterkit unpack` hands back the Python of a package as `.txt`
  (`counter.py.txt`), so you read it before you rename it and build it.

## Pick something else when

- The number lives on a website, not on your computer: [[show-a-number-from-the-web]].
- The numbers arrive from your own hub and change while you watch: [[show-a-feed]].
- The layout should run on the phone alone, and remember: [[make-it-remember]].

Controls used: [[gauge]]. Dials and stat tiles: [[readouts]]; where values come from: [[data]].
