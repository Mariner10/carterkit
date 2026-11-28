#!/usr/bin/env python3
"""Measure the script engine.

    python scripts/phone_engine/bench.py WORK            # build carter-bench there and run it
    python scripts/phone_engine/bench.py WORK --inputs   # only write WORK/bench-inputs

WORK is the folder given to build-engine.sh. The inputs (the bench script, its options, the
control vocabulary and three events) are the same files the app's tests feed the engine on a
phone, so the numbers compare.
"""
import asyncio
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)


def write_inputs(folder: str) -> None:
    from carterkit import _resources
    from carterkit.phone import PhoneRun, _Index
    project = os.path.join(ROOT, "tests", "phone_engine", "bench")

    async def layout():
        async with PhoneRun(project, store_path=os.path.join(folder, "store.json")) as run:
            return run.layout, run.target

    os.makedirs(folder, exist_ok=True)
    doc, target = asyncio.run(layout())
    index = _Index(doc)

    def event(control, value, n):
        frame, routed = index.sent_by(control, value)
        message = {"t": "event", "frame": frame, "id": n}
        if routed:
            message["routed"] = routed
        return json.dumps(message)

    files = {
        "main.py": open(target["script"], encoding="utf-8").read(),
        "options.json": json.dumps({"layout": target["layout"], "fetch_hosts": [], "name": "main.py"}),
        "level.json": event("level", 42, 1),
        "burn.json": event("burn", None, 2),
        "mem.json": event("mem", None, 3),
    }
    with open(os.path.join(folder, "vocabulary.pack"), "wb") as f:
        f.write(_resources.compile_vocabulary())
    for name, text in files.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)


def main(argv) -> int:
    if not argv:
        print(__doc__)
        return 2
    work = os.path.abspath(argv[0])
    inputs = os.path.join(work, "bench-inputs")
    write_inputs(inputs)
    if "--inputs" in argv:
        print(inputs)
        return 0
    pkg = os.path.join(work, "CarterEngine")
    sources = [os.path.join(d, n) for sub in ("py", "extmod", "shared/runtime", "")
               for d in [os.path.join(pkg, sub)] for n in sorted(os.listdir(d)) if n.endswith(".c")]
    binary = os.path.join(work, "carter-bench")
    cc = os.environ.get("CC", "cc")
    subprocess.run([cc, "-O2", "-std=gnu99", "-DNDEBUG", "-fno-strict-aliasing", "-w", "-DCARTER_BENCH_MAIN",
                    "-I" + pkg, "-I" + pkg + "/include", "-I" + os.path.join(HERE, "engine"), "-o", binary,
                    *sources, os.path.join(HERE, "engine", "bench.c"), "-lm", "-lpthread"], check=True)
    return subprocess.run([binary, inputs, *[a for a in argv[1:] if a.isdigit()]]).returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
