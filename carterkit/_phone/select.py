"""Nothing to select on: the engine has no sockets. asyncio imports this module; the
engine replaces asyncio's socket queue with its message inbox (``_engine.py``)."""
POLLIN = 1
POLLOUT = 4


class poll:
    def register(self, *args):
        raise OSError("the engine has no sockets")

    modify = register
    unregister = register

    def ipoll(self, *args):
        return ()
