# The script engine

The engine that runs a package's script: MicroPython v1.24.1 with carterkit's core built
in. One set of C sources serves the CAR-TER app and this computer.

    scripts/phone_engine/build-engine.sh [work-dir]      # prints the path of carter-engine
    CARTERKIT_MICROPYTHON=<path> pytest tests/test_phone_engine.py tests/test_phone_script.py

The work dir then holds:

- `CarterEngine/`: the C sources the app compiles. `include/carter_engine.h` is the whole
  interface: start an engine with a script, post messages to it, receive its messages.
- `carter-engine`: the same sources built for this computer plus `engine/main.c`, a bridge
  to stdin and stdout. `carterkit run --phone` and the tests start it.

| File | What it is |
|---|---|
| `engine/mpconfigport.h` | what the engine contains: exactly `carterkit._core.ENGINE_MODULES` |
| `engine/carter_engine.c` | one interpreter per script, each on its own thread; step limit; messages in and out |
| `engine/main.c` | the stdin/stdout bridge (not in the app) |
| `engine.patch` | two changes to MicroPython: dicts keep insertion order; the interpreter state sits behind a per-thread pointer |
| `manifest.py` | the Python built in as bytecode: asyncio, `carterkit/_phone/`, carterkit's core |

See `docs/core-and-host.md`.
