"""The script the engine is measured with (scripts/phone_engine/bench.py).

`level` is a typical handler: read the value, do a little work, update three controls.
`burn` is plain computation. `mem` reports the memory the script holds.
"""
import gc

from carterkit.layout import Layout

with Layout("Bench", id="bench", cols=4, rows=4) as ui:
    level = ui.slider("level", label="Level", min=0, max=100, send="level")
    gauge = ui.gauge("gauge", label="Gauge", min=0, max=100, listen="gauge")
    text = ui.label("text", label="Text", text="-", listen="text")
    bar = ui.gauge("bar", label="Average", min=0, max=100, listen="bar")
    burn = ui.button("burn", label="Burn", send="burn")
    mem = ui.button("mem", label="Memory", send="mem")


async def run(hub):
    seen = []

    @level.on
    async def on_level(frame):
        value = frame["value"]
        seen.append(value)
        if len(seen) > 50:
            del seen[0]
        await gauge.push(value)
        await bar.push(sum(seen) / len(seen))
        await text.push("level %s, %d seen" % (value, len(seen)))
        return {"ok": True}

    @burn.on
    async def on_burn(frame):
        total = 0
        for i in range(200000):
            total += i * i % 7
        return {"total": total}

    @mem.on
    async def on_mem(frame):
        gc.collect()
        return {"used": gc.mem_alloc(), "free": gc.mem_free()}
