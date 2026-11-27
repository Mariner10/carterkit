# Stand-ins for the phone engine

carterkit's core runs inside the CAR-TER app on MicroPython, which lacks some standard
modules the core imports. The files here are small versions of exactly what the core uses.
The phone runtime freezes them in under their standard names (`typing`, `copy`, ...).

They are never imported on a computer: CPython has the real modules. Keep each one to the
subset the core needs, and add a line to `tests/test_phone_engine.py` when one grows.
