"""Run one script on the engine. This is the engine's first module.

The host (the CAR-TER app, or the bridge that ``carterkit run --phone`` starts) hands over
the script, its options and the control vocabulary, then exchanges the messages of
:mod:`carterkit.script` with it through the built-in ``_carterhost`` module.
"""
import _boot  # noqa: F401  (first: names the engine lacks)
import gc
import json
import asyncio
import _carterhost


class HostLink:
    def post(self, message):
        _carterhost.send(json.dumps(message))


class _Inbox:
    """Messages from the host. It stands where asyncio keeps its sockets: when no task is
    ready, the loop waits here, for the next message or the next timer."""

    def __init__(self):
        self.map = {0: 0}                        # never empty: the loop runs until told to stop
        self.lines = []
        self.arrived = asyncio.Event()

    def wait_io_event(self, dt):
        line = _carterhost.recv(dt)
        if line is not None:
            self.lines.append(line)
            self.arrived.set()

    async def get(self):
        while not self.lines:
            self.arrived.clear()
            await self.arrived.wait()
        return self.lines.pop(0)


_tasks = []


def _fatal(link, where, e):
    from carterkit._compat import format_error
    link.post({"t": "error", "where": where, "text": type(e).__name__ + ": " + str(e),
               "trace": format_error(e)})


async def _serve(link, inbox, source, options):
    from carterkit.script import Session
    try:
        session = Session(source, link, layout=options.get("layout"), name=options.get("name") or "main.py",
                          fetch_hosts=options.get("fetch_hosts"))
    except Exception as e:
        _fatal(link, "load", e)
        return 2
    session.start()
    while True:
        line = await inbox.get()
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if message.get("t") == "stop":
            break
        _tasks.append(asyncio.create_task(session.handle(message)))
        if len(_tasks) > 64:
            _tasks[:] = [t for t in _tasks if not t.done()]
    await session.stop()
    return 1 if session.failed is not None else 0


def _load_vocabulary():
    text = _carterhost.vocabulary()
    if text is not None:
        from carterkit import _resources
        _resources.set_provider(_resources.Compiled(json.loads(text)))


def main():
    link = HostLink()
    import logging
    logging.set_sink(lambda level, name, text: link.post({"t": "log", "level": level, "name": name, "text": text}))
    _load_vocabulary()
    gc.collect()                                 # the vocabulary's text is no longer needed
    options = json.loads(_carterhost.options() or "{}")
    if options.get("plain"):
        # a plain program: no hub, no messages (the two-engine tests)
        exec(compile(_carterhost.source() or "", options.get("name") or "main.py", "exec"),
             {"__name__": "__main__"})
        return 0
    inbox = _Inbox()
    import asyncio.core
    asyncio.core._io_queue = inbox
    return asyncio.run(_serve(link, inbox, _carterhost.source() or "", options))
