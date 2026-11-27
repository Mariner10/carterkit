"""__NAME__: the script that runs beside the layout in the CAR-TER app.

The layout is layout.json. This file drives its controls by id.

Try it on this computer, in the engine the app uses:

    carterkit run --phone . --use go
"""


async def run(hub):
    taps = await hub.store.get("taps", 0)

    @hub.on("go")
    async def go(frame):
        nonlocal taps
        taps += 1
        await hub.store.set("taps", taps)
        await hub.push("hello", "Tapped %d time%s" % (taps, "" if taps == 1 else "s"))

    await hub.push("hello", "Tapped %d times so far" % taps)
