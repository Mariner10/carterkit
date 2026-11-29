"""Small helpers for the Python that both engines run.

carterkit's core (see ``_core.py``) runs on CPython and, inside the CAR-TER app, on
MicroPython. MicroPython has no ``{**a, "k": v}``, no ``[*a, x]`` and no ``re`` flags, so the
core spells those through the helpers here. Host-only modules are free to use anything.
"""


def merged(*dicts):
    """One new dict: every key of every argument, later arguments winning.

    ``merged(a, {"k": v})`` is ``{**a, "k": v}``, with the same key order.
    """
    out = {}
    for d in dicts:
        out.update(d)
    return out


def hexdigest(h):
    """``h.hexdigest()`` for a hashlib object; MicroPython only has ``digest()``."""
    return "".join("%02x" % b for b in h.digest())


def is_ascii(text):
    """``text.isascii()``; MicroPython's str has no such method."""
    try:
        return text.isascii()
    except AttributeError:
        for ch in text:
            if ord(ch) > 127:
                return False
        return True


def is_whole(number):
    """``float.is_integer()``; MicroPython's float has no methods."""
    return number == number // 1 and number not in (float("inf"), float("-inf"))


def is_awaitable(value):
    """True for what an ``async def`` call returns (and anything else awaitable).

    MicroPython's asyncio has no ``iscoroutine``; its coroutines are generators.
    """
    if hasattr(value, "__await__"):
        return True
    import sys
    if sys.implementation.name != "micropython":
        return False                             # a plain generator is not awaitable on CPython
    return hasattr(value, "send") and hasattr(value, "throw")


def format_error(error):
    """The traceback of ``error`` as text, on either engine."""
    import sys
    if hasattr(sys, "print_exception"):          # MicroPython
        import io
        out = io.StringIO()
        sys.print_exception(error, out)
        return out.getvalue()
    import traceback
    return "".join(traceback.format_exception(type(error), error, error.__traceback__))


def random_hex(length):
    """``length`` random hex characters, for ids (``uuid.uuid4().hex[:length]`` where
    ``uuid`` exists; MicroPython has only ``random``)."""
    try:
        import uuid
        text = ""
        while len(text) < length:
            text += uuid.uuid4().hex
    except ImportError:
        import random
        text = ""
        while len(text) < length:
            text += "%08x" % random.getrandbits(32)
    return text[:length]


_ticks = [None, 0.0]        # the last ticks_ms() read, and the seconds counted so far


def monotonic():
    """Seconds on a clock that never goes back (``time.monotonic()``; MicroPython has only
    a millisecond counter that wraps, so its steps are added up)."""
    import time
    if hasattr(time, "monotonic"):
        return time.monotonic()
    now = time.ticks_ms()
    if _ticks[0] is not None:
        _ticks[1] += time.ticks_diff(now, _ticks[0]) / 1000
    _ticks[0] = now
    return _ticks[1]


def day_number(year, month, day):
    """Days since 1970-01-01 for a date: for counting days between dates and for keeping a
    history by day (MicroPython in the app has no calendar)."""
    y = year - (1 if month <= 2 else 0)
    era = y // 400
    yoe = y - era * 400
    doy = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def date_of(number):
    """``(year, month, day, weekday)`` for a day number (Monday is 0): the reverse of day_number."""
    z = int(number) + 719468
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month = mp + 3 if mp < 10 else mp - 9
    year = yoe + era * 400 + (1 if month <= 2 else 0)
    return year, month, day, (int(number) + 3) % 7


def iso_utc(epoch):
    """``2026-11-29T07:30:05Z`` for seconds since 1970 (MicroPython in the app has no calendar)."""
    seconds = int(epoch)
    days, rest = seconds // 86400, seconds % 86400
    z = days + 719468                              # days since 0000-03-01
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month = mp + 3 if mp < 10 else mp - 9
    year = yoe + era * 400 + (1 if month <= 2 else 0)
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % (year, month, day, rest // 3600, rest % 3600 // 60, rest % 60)


def awaiting(coroutine):
    """What ``__await__`` returns to make an object awaitable as ``coroutine``. On
    MicroPython a coroutine is its own iterator and the class also needs
    ``__iter__ = __await__``."""
    start = getattr(coroutine, "__await__", None)
    return start() if start is not None else coroutine


def cancel_task(task):
    """Cancel an asyncio task, unless it is None or the task now running (MicroPython
    refuses that; a task that stops itself just returns)."""
    import asyncio
    if task is None:
        return
    try:
        if task is asyncio.current_task():
            return
    except RuntimeError:                         # CPython, outside a running loop
        pass
    task.cancel()
