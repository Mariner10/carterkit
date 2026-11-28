# Touch pad and wheel dial

Two controls for the hand rather than the eye (both unreleased in the app: `since: next`).

`ui.touchpad(...)` is a touch surface like a TV remote's. Every gesture reaches its action as one small JSON
event in `{{value}}` (`{"gesture":"swipe","dir":"left","step":2,"speed":640}`), and `touchpadConfig.events` gives a
gesture an action of its own, with the event's fields as tokens (`{{dir}}`, `{{step}}`, `{{zone}}`, ...). Push the
pad a small object (`title`, `symbol`, `hint`, `x`, `y`, `progress`) and it shows it:

```python
pad = ui.touchpad("pad", label="Remote", send="pad", listen="pad_status",
                  touchpadConfig={"mode": "remote",
                                  "events": {"swipe": bind.command("skip", payload={"dir": "{{dir}}"})}})
await pad.push({"title": "Living Room TV", "symbol": "tv", "hint": "swipe to browse"})
```

`ui.slider(style="wheel", ...)` is a ridged thumbwheel you roll and flick: `step` gives it detents,
`wheelWeight` its inertia and feel, `wheelSpacing` the distance between its lines, and `wheelFineStep` finer
values you reach by sliding your finger off the wheel's side. It sends like any slider.

```python
ui.slider("tune", label="Tuning", style="wheel", min=88, max=108, step=1,
          wheelSpacing=28, wheelFineStep=0.1, send="tune", listen="tune")
```

`validate` checks both (`bad_touchpad`, `bad_wheel`); `help(carterkit.build.touchpad)` and
`help(carterkit.build.slider)` print every field. Runnable: [examples/touchpad_remote.py](../examples/touchpad_remote.py),
[examples/wheel_dial.py](../examples/wheel_dial.py).
