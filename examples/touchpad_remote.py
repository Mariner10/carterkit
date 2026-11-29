"""A touch pad as a media remote: every gesture reaches the hub, and the hub says what it controls.
Run: python3 examples/touchpad_remote.py

The pad sends each gesture as one small JSON event (`{"gesture":"swipe","dir":"left","step":2}`) to its own
action. Two gestures also have an action of their own (`touchpadConfig.events`), so the hub handles them
without parsing: a double tap is play/pause, and one binding covers every swipe direction through `{{dir}}`.
The hub answers with a status the pad shows: a title, a symbol, a hint and a progress bar."""
import asyncio
import json
import sys

from carterkit.layout import Layout
from carterkit import bind
from _common import main

TRACKS = ["Blue in Green", "So What", "Flamenco Sketches"]
state = {"track": 0, "playing": False}

with Layout("Remote", id="remote", cols=4, rows=6) as ui:
    pad = ui.touchpad(
        "pad", label="Remote", span=(6, 4), send="pad", listen="pad_status",
        touchpadConfig={
            "mode": "remote",
            "gestures": ["tap", "doubleTap", "longPress", "swipe", "flick", "edgeTap", "ring"],
            "events": {
                "doubleTap": bind.command("play_pause"),
                "swipe": bind.command("skip", payload={"dir": "{{dir}}", "step": "{{step}}"}),
            },
        })


def status():
    """What the pad shows: every key is optional."""
    return {"title": TRACKS[state["track"]], "symbol": "pause.fill" if state["playing"] else "play.fill",
            "hint": "double tap to play or pause, swipe to skip",
            "progress": (state["track"] + 1) / len(TRACKS)}


async def run(hub, forever=True):
    @pad.on
    async def gesture(frame):
        event = frame["value"]                     # the pad's {{value}}: one event, as a JSON string
        if isinstance(event, str):
            event = json.loads(event)
        if event["gesture"] == "ring":             # a finger circling the rim: 1 clockwise, -1 back
            state["track"] = (state["track"] + event["step"]) % len(TRACKS)
            await pad.push(status())
        return {"ok": True}

    @hub.on("play_pause")
    async def play_pause(frame):
        state["playing"] = not state["playing"]
        await pad.push(status())
        return {"ok": True}

    @hub.on("skip")
    async def skip(frame):
        step = {"left": 1, "right": -1}.get(frame["dir"], 0)
        state["track"] = (state["track"] + step) % len(TRACKS)
        await pad.push(status())
        return {"ok": True}

    async with hub:
        await hub.push_layout()
        await pad.push(status())
        print("Swipe, double tap or circle the pad on the phone; Ctrl-C stops.")
        while forever:
            await asyncio.sleep(1)


if __name__ == "__main__":
    sys.exit(main(run, ui))
