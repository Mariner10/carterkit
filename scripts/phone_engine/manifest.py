# What is built into the engine as bytecode: MicroPython's asyncio, the stand-ins in
# carterkit/_phone, and carterkit's core (the modules carterkit/_core.py lists in CORE).
import os
import sys

include("$(MPY_DIR)/extmod/asyncio")

KIT = os.environ["CARTERKIT_SRC"]                 # .../carterkit (the package folder)
sys.path.insert(0, os.path.dirname(KIT))
try:
    import importlib.util
    spec = importlib.util.spec_from_file_location("_carter_core", os.path.join(KIT, "_core.py"))
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
finally:
    sys.path.pop(0)

for name in sorted(os.listdir(os.path.join(KIT, "_phone"))):
    full = os.path.join(KIT, "_phone", name)
    if name.endswith(".py"):
        module(name, base_path=os.path.join(KIT, "_phone"), opt=0)
    elif os.path.isdir(full) and not name.startswith("__"):
        package(name, base_path=os.path.join(KIT, "_phone"), opt=0)

package("carterkit", files=["__init__.py", "_core.py"] + [m + ".py" for m in core.CORE], base_path=os.path.dirname(KIT), opt=0)
