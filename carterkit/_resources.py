"""Where the core gets the control vocabulary from.

On a computer the vocabulary is the bundled ControlDocs markdown, parsed on first use
(``catalog.py`` is that parser). Inside the CAR-TER app there are no files and no parser:
the runtime installs a provider that answers the same four questions from data compiled
at build time. Core modules ask here and never open a file themselves.
"""

_provider = None
_cache = {}


def set_provider(provider):
    """Install the object that answers for this process (the phone runtime calls this once).

    It needs ``catalog(include_theme)``, ``doc(control)`` and ``text(name)``.
    """
    global _provider
    _provider = provider
    _cache.clear()


def _docs_dir():
    from . import controldocs_dir
    return controldocs_dir()


def catalog(include_theme=False):
    """Every placeable control's schema, keyed by layout ``type``. Cached; do not mutate."""
    key = ("catalog", bool(include_theme))
    if key not in _cache:
        if _provider is not None:
            _cache[key] = _provider.catalog(bool(include_theme))
        else:
            from . import catalog as parser
            _cache[key] = parser.build_catalog(_docs_dir(), include_theme=bool(include_theme))
    return _cache[key]


def doc(control):
    """The parsed doc of one control type or node id (None when unknown)."""
    if _provider is not None:
        return _provider.doc(control)
    from . import catalog as parser
    return parser.resolve_doc(_docs_dir(), control)


def text(name):
    """The text of one bundled ControlDocs file, e.g. ``"audio.md"``. Raises OSError if absent."""
    key = ("text", name)
    if key not in _cache:
        if _provider is not None:
            _cache[key] = _provider.text(name)
        else:
            with open(str(_docs_dir()) + "/" + name, encoding="utf-8") as f:
                _cache[key] = f.read()
    return _cache[key]


#: The bundled text files the core reads besides the control docs themselves.
TEXTS = ("document-contract.md", "audio.md", "capabilities.json")


def compile_vocabulary():
    """Everything the core asks this module for, packed for the phone runtime (bytes).

    Run on a computer when the phone runtime is built; ``Packed`` answers from the result.
    The pack is a 16-digit header length, a JSON header (``types`` and where each part is)
    and the parts end to end: every control type's catalog entry and doc, and the bundled
    texts. A script loads only the parts it touches: a layout with five control types
    reads five entries, not the whole vocabulary.
    """
    import json
    from . import catalog as parser
    docs_dir = _docs_dir()
    plain = parser.build_catalog(docs_dir)
    themed = parser.build_catalog(docs_dir, include_theme=True)
    if _without_theme(themed) != plain:
        raise ValueError("the themed catalog is no longer the plain one plus themeFields")
    parts = {}
    for ctype in themed:
        # One catalog is stored: the themed one. The plain one is it without `themeFields`.
        parts["c/" + ctype] = json.dumps(themed[ctype], separators=(",", ":"))
        d = parser.resolve_doc(docs_dir, ctype) or {}
        parts["d/" + ctype] = json.dumps({"node_id": d.get("node_id"), "io": d.get("io")}, separators=(",", ":"))
    for name in TEXTS:
        with open(str(docs_dir) + "/" + name, encoding="utf-8") as f:
            parts["t/" + name] = f.read()
    where, body, at = {}, [], 0
    for key in parts:
        raw = parts[key].encode("utf-8")
        where[key] = [at, len(raw)]
        body.append(raw)
        at += len(raw)
    header = json.dumps({"vocabulary": 3, "types": list(themed), "parts": where}, separators=(",", ":")).encode("utf-8")
    return ("%016d" % len(header)).encode("ascii") + header + b"".join(body)


def _without_theme(themed):
    """The plain catalog from the themed one. Entries are shallow copies: the big parts
    (fields, examples) are shared, so the second catalog costs little memory."""
    plain = {}
    for ctype in themed:
        plain[ctype] = _plain_entry(themed[ctype])
    return plain


def _plain_entry(entry):
    if "themeFields" in entry:
        entry = dict(entry)
        del entry["themeFields"]
    return entry


class _Catalog:
    """The catalog as ``Packed`` gives it: a read-only mapping of control type to schema
    that reads an entry the first time it is asked for."""

    def __init__(self, packed, include_theme):
        self._packed = packed
        self._theme = include_theme
        self._plain = {}

    def __contains__(self, ctype):
        return ctype in self._packed.known

    def __iter__(self):
        return iter(self._packed.types)

    def __len__(self):
        return len(self._packed.types)

    def __getitem__(self, ctype):
        if ctype not in self._packed.known:
            raise KeyError(ctype)
        entry = self._packed.entry(ctype)
        if self._theme:
            return entry
        if ctype not in self._plain:
            self._plain[ctype] = _plain_entry(entry)
        return self._plain[ctype]

    def get(self, ctype, default=None):
        return self[ctype] if ctype in self._packed.known else default

    def keys(self):
        return list(self._packed.types)

    def values(self):
        return [self[t] for t in self._packed.types]

    def items(self):
        return [(t, self[t]) for t in self._packed.types]


class Packed:
    """A provider that answers from ``compile_vocabulary()`` output. ``read(start, length)``
    returns that slice of the pack's bytes as text."""

    def __init__(self, read):
        import json
        self._json = json
        size = int(read(0, 16))
        header = json.loads(read(16, size))
        if header.get("vocabulary") != 3:
            raise ValueError("unknown vocabulary version")
        self._read = read
        self._base = 16 + size
        self._parts = header["parts"]
        self.types = header["types"]
        self.known = set(self.types)
        self._entries = {}
        self._catalogs = {}

    @classmethod
    def of(cls, data):
        """From the pack's bytes."""
        return cls(lambda start, length: bytes(data[start:start + length]).decode("utf-8"))

    def _part(self, key):
        at = self._parts.get(key)
        return None if at is None else self._read(self._base + at[0], at[1])

    def entry(self, ctype):
        if ctype not in self._entries:
            self._entries[ctype] = self._json.loads(self._part("c/" + ctype))
        return self._entries[ctype]

    def catalog(self, include_theme):
        key = bool(include_theme)
        if key not in self._catalogs:
            self._catalogs[key] = _Catalog(self, key)
        return self._catalogs[key]

    def doc(self, control):
        text = self._part("d/" + str(control))
        return None if text is None else self._json.loads(text)

    def text(self, name):
        text = self._part("t/" + name)
        if text is None:
            raise OSError("no bundled file " + name)
        return text
