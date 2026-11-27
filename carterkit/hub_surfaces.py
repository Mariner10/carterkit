"""What a computer's hub adds to :mod:`carterkit.hubcore_surfaces`.

``HubSurfaces`` is mixed into :class:`carterkit.hub.Hub`. ``progress()``, ``toast()``,
``haptic()`` and ``log()`` come from ``CoreSurfaces`` (the same code a script in the app
runs). Added here, for a computer only: the ``*_sync`` calls for code on another thread,
``LogStream.handler()`` for Python's ``logging``, and the resend of what is live when the
socket reconnects or the phone comes back. See docs/hub-surfaces.md.
"""
from __future__ import annotations

import asyncio
import logging

from . import hubcore_surfaces as _core
from .hubcore_surfaces import (  # noqa: F401
    HAPTICS, LEVELS, LOG_BATCH_S, LOG_LINES_PER_S, LOG_QUEUE_MAX, PROGRESS_MIN_INTERVAL, SHOWS,
    STATES, STYLES, TASK_HAPTICS, TERMINAL, UNITS, CoreSurfaces, _enum, _err, _id, _maybe, _num,
    _text)

log = logging.getLogger("carterkit.hub")


class Progress(_core.Progress):
    __doc__ = _core.Progress.__doc__

    def update_sync(self, **fields):
        """:meth:`update` for code on another thread than the hub's loop."""
        return self.hub._run_sync(self.update(**fields))


class LogStream(_core.LogStream):
    __doc__ = _core.LogStream.__doc__

    def handler(self, level: int = logging.INFO) -> logging.Handler:
        """A :class:`logging.Handler` that writes records to this stream (thread-safe)."""
        return _LogStreamHandler(self, level)


class _LogStreamHandler(logging.Handler):
    _MAP = ((logging.ERROR, "error"), (logging.WARNING, "warn"),
            (logging.INFO, "info"), (0, "debug"))

    def __init__(self, stream: LogStream, level: int):
        super().__init__(level)
        self.stream = stream

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = next(n for t, n in self._MAP if record.levelno >= t)
            msg = self.format(record)
            loop = self.stream.hub.__dict__.get("_loop")
            try:
                here = asyncio.get_running_loop()
            except RuntimeError:
                here = None
            if loop is not None and loop.is_running() and here is not loop:
                loop.call_soon_threadsafe(self.stream._enqueue, msg, level)   # another thread
            else:
                self.stream._enqueue(msg, level)
        except Exception:
            self.handleError(record)


class HubSurfaces(CoreSurfaces):
    """Mixin: CoreSurfaces plus the ``*_sync`` calls and the reconnect resend."""

    _progress_class = Progress
    _log_class = LogStream

    def _run_sync(self, coro):
        loop = self.__dict__.get("_loop")
        if loop is None or not loop.is_running():
            coro.close()
            raise _err("the *_sync calls need a started hub whose event loop is running")
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            coro.close()
            raise _err("a *_sync call would block the hub's own loop; await the async form")
        return asyncio.run_coroutine_threadsafe(coro, loop).result()

    # ─── reconnect: resend what is live ──────────────────────────────────────
    def _install_surface_resend(self) -> None:
        sock = self.client._sock
        previous = getattr(sock, "on_reconnect_callback", None)

        async def on_reconnect():
            if previous is not None:
                await _maybe(previous)
            await self.resend_surfaces()

        sock.on_reconnect_callback = on_reconnect

        # The phone coming back: the app broadcasts control_sync_request when a layout
        # (re)joins. Resend what is running so a resumed task is not "unmentioned".
        async def on_phone_back(_frame):
            await self.resend_surfaces()

        hooks = self.client._join_hooks
        if on_phone_back not in hooks:
            hooks.append(on_phone_back)

    def toast_sync(self, *args, **kw) -> dict:
        """Blocking :meth:`toast` for code on another thread."""
        return self._run_sync(self.toast(*args, **kw))

    def haptic_sync(self, pattern: str) -> bool:
        return self._run_sync(self.haptic(pattern))
