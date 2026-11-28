# __NAME__

One file, `hello.py`: the layout and what it does.

| Command | What happens |
|---|---|
| `carterkit run .` | Prints a QR. Scan it with the CAR-TER app (layout list -> Scan); the layout lands on the phone and every save of `hello.py` reaches it. |
| `carterkit run . --phone` | No phone needed: runs `hello.py` in the engine the app uses, on this computer. |
| `carterkit check .` | Says what is wrong, if anything. |
| `carterkit build .` | Writes the `.carter` file. |

`carterkit repl hello.py` adds a live prompt (`await gauge.push(7)`).
Have a Connect+ hub credential? Save it as `secrets/hub.json` (git-ignored) to use the managed relay instead of your LAN.
