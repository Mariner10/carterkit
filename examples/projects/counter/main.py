"""Counter: a layout and its behaviour in one file. No server, no network.

    python main.py                     serve it to a phone from this computer
    carterkit run --phone . --use more run it the way the app will
    carterkit build .                  make counter.carter
"""
from carterkit.layout import Layout

with Layout("Counter", id="counter", cols=2, rows=2) as ui:
    count = ui.label("count", label="Count", text="0", listen="count", span=[2, 1])
    more = ui.button("more", label="+1", icon="plus", send="more")
    clear = ui.button("clear", label="Clear", icon="trash", send="clear")


async def run(hub):
    n = await hub.store.get("n", 0)

    async def show(value):
        nonlocal n
        n = value
        await hub.store.set("n", n)
        await count.push(str(n))

    @more.on
    async def on_more(frame):
        await show(n + 1)

    @clear.on
    async def on_clear(frame):
        await show(0)

    await count.push(str(n))


if __name__ == "__main__":
    from carterkit import livefile
    raise SystemExit(livefile.main(__file__))
