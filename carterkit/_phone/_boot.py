"""Run once by the phone runtime before any carterkit or script code.

Fills in built-in names that Python code expects and MicroPython lacks.
"""
import builtins

if not hasattr(builtins, "RecursionError"):
    builtins.RecursionError = RuntimeError          # MicroPython raises RuntimeError at its depth limit
for _name in ("ModuleNotFoundError",):
    if not hasattr(builtins, _name):
        setattr(builtins, _name, ImportError)
