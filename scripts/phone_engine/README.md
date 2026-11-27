# The test engine

`build-test-engine.sh` builds the MicroPython binary the two-engine tests run carterkit's
core on. It is MicroPython v1.24.1 with one patch (`ordered-dict.patch`: dicts keep
insertion order) and `asyncio` built in (`manifest.py`).

    scripts/phone_engine/build-test-engine.sh        # prints the binary's path
    CARTERKIT_MICROPYTHON=<path> pytest tests/test_phone_engine.py tests/test_phone_script.py

See `docs/core-and-host.md`.
