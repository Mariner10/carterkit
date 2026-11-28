"""Run one script on the engine, talking JSON lines on stdin and stdout.

This is what ``carterkit run --phone`` starts (see ``carterkit/phone.py``). Each line is one
message of :mod:`carterkit.script`. The CAR-TER app does not use this file: there the same
messages are passed as calls. Arguments: vocabulary file, script file, options file.
"""
import _boot  # noqa: F401  (first: names the engine lacks)
import sys
import json
import asyncio


class StdioLink:
    def post(self, message):
        sys.stdout.write(json.dumps(message))
        sys.stdout.write("\n")


#: Modules this desktop build of the engine has and the app's engine does not.
_NOT_IN_THE_APP = ("_thread", "btree", "deflate", "ffi", "framebuf", "machine", "os", "platform", "select",
                   "socket", "ssl", "termios", "tls", "uctypes", "vfs", "websocket")


class _Absent:
    def __init__(self, name):
        self._name = name

    def __getattr__(self, attr):
        raise ImportError("no module named '%s' in the CAR-TER app's engine" % self._name)


def _guard():
    """Make the test engine refuse what the app's engine does not contain.

    The app's engine simply lacks these modules (see ``carterkit._core.ENGINE_MODULES``).
    This desktop build has sockets and files, so they are taken away here. It keeps a
    script honest; the safety boundary is the app's own engine build, not this function.
    """
    import builtins

    def no_files(*args, **kwargs):
        raise OSError("a script has no files; use hub.store")

    for name in _NOT_IN_THE_APP:
        sys.modules[name] = _Absent(name)
    builtins.open = no_files
    import io

    class _MemoryIo:                             # io without io.open
        StringIO = io.StringIO
        BytesIO = io.BytesIO
        IOBase = io.IOBase
        open = no_files

    sys.modules["io"] = _MemoryIo()


_tasks = []


def _fatal(link, where, e):
    from carterkit._compat import format_error
    link.post({"t": "error", "where": where, "text": type(e).__name__ + ": " + str(e),
               "trace": format_error(e)})


async def _serve(link, source, options):
    from carterkit.script import Session
    try:
        session = Session(source, link, layout=options.get("layout"), name=options.get("name") or "main.py",
                          fetch_hosts=options.get("fetch_hosts"))
    except Exception as e:
        _fatal(link, "load", e)
        return 2
    session.start()
    reader = asyncio.StreamReader(sys.stdin)
    while True:
        line = await reader.readline()
        if not line:
            break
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


def main(vocabulary, script, options_file):
    link = StdioLink()
    import logging
    logging.set_sink(lambda level, name, text: link.post({"t": "log", "level": level, "name": name, "text": text}))
    from carterkit import _resources
    with open(vocabulary) as f:
        _resources.set_provider(_resources.Compiled(json.load(f)))
    with open(script) as f:
        source = f.read()
    with open(options_file) as f:
        options = json.load(f)
    _guard()
    return asyncio.run(_serve(link, source, options))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
