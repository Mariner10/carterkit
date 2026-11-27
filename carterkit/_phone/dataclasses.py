"""``@dataclass`` for the phone engine.

MicroPython throws annotations away, so the field order cannot be read from the class
body. A dataclass in carterkit's core therefore also names its fields:

    @dataclass
    class Point:
        _fields_ = ("x", "y")
        x: int
        y: int = 0

CPython's real ``dataclass`` ignores ``_fields_``; ``tests/test_core_boundary.py`` checks
that it matches the real field order. This stand-in builds ``__init__`` from it.
"""

MISSING = object()


class _Field:
    def __init__(self, default, default_factory):
        self.default = default
        self.default_factory = default_factory


def field(default=MISSING, default_factory=MISSING, **ignored):
    return _Field(default, default_factory)


def _process(cls, frozen):
    names = cls._fields_
    defaults = {}
    for name in names:
        if name in cls.__dict__:
            defaults[name] = cls.__dict__[name]

    def __init__(self, *args, **kwargs):
        if len(args) > len(names):
            raise TypeError("too many positional arguments")
        values = dict(zip(names, args))
        for key in kwargs:
            if key not in names or key in values:
                raise TypeError("unexpected argument " + repr(key))
        values.update(kwargs)
        for name in names:
            if name in values:
                value = values[name]
            elif name in defaults:
                d = defaults[name]
                if isinstance(d, _Field):
                    if d.default_factory is not MISSING:
                        value = d.default_factory()
                    elif d.default is not MISSING:
                        value = d.default
                    else:
                        raise TypeError("missing argument " + repr(name))
                else:
                    value = d
            else:
                raise TypeError("missing argument " + repr(name))
            setattr(self, name, value)
        post = getattr(self, "__post_init__", None)
        if post is not None:
            post()

    def _key(self):
        return tuple(getattr(self, n) for n in names)

    def __repr__(self):
        return cls.__name__ + "(" + ", ".join(n + "=" + repr(getattr(self, n)) for n in names) + ")"

    def __eq__(self, other):
        return type(other) is type(self) and _key(self) == _key(other)

    cls.__init__ = __init__
    cls.__repr__ = __repr__
    cls.__eq__ = __eq__
    if frozen:
        cls.__hash__ = lambda self: hash(_key(self))
    return cls


def dataclass(cls=None, frozen=False, **ignored):
    if cls is None:
        return lambda c: _process(c, frozen)
    return _process(cls, frozen)


def fields(obj):
    cls = obj if isinstance(obj, type) else type(obj)
    return tuple(cls._fields_)


def asdict(obj):
    return {n: getattr(obj, n) for n in type(obj)._fields_}
