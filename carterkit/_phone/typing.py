"""Enough of ``typing`` for annotations and casts to be no-ops."""
TYPE_CHECKING = False


class _Any:
    def __getitem__(self, key):
        return self

    def __call__(self, *args, **kwargs):
        return self

    def __or__(self, other):
        return self

    def __ror__(self, other):
        return self


_any = _Any()
Any = Optional = Union = List = Dict = Tuple = Set = FrozenSet = Callable = Iterable = _any
Iterator = Sequence = Mapping = MutableMapping = Awaitable = Coroutine = Literal = Type = _any
Generic = Protocol = ClassVar = Final = NoReturn = TypeGuard = TypeAlias = Self = _any


def TypeVar(name, *constraints, **kwargs):
    return _any


def cast(tp, value):
    return value


def overload(fn):
    return fn


def final(fn):
    return fn
