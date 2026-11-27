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
