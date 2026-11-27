"""``lru_cache``, ``wraps``, ``partial`` and ``reduce``: the parts the core uses."""


def lru_cache(maxsize=128, typed=False):
    def deco(fn):
        cache = {}

        def wrapper(*args, **kwargs):
            key = (args, tuple(sorted(kwargs.items()))) if kwargs else args
            if key not in cache:
                cache[key] = fn(*args, **kwargs)
            return cache[key]

        wrapper.cache_clear = cache.clear
        wrapper.__wrapped__ = fn
        return wrapper

    if callable(maxsize):                # used bare: @lru_cache
        fn, maxsize = maxsize, 128
        return deco(fn)
    return deco


cache = lru_cache(None)


def wraps(wrapped):
    return lambda fn: fn


def partial(fn, *args, **kwargs):
    def call(*more, **kw):
        merged = dict(kwargs)
        merged.update(kw)
        return fn(*(args + more), **merged)
    return call


def reduce(fn, items, *initial):
    it = iter(items)
    acc = initial[0] if initial else next(it)
    for x in it:
        acc = fn(acc, x)
    return acc
