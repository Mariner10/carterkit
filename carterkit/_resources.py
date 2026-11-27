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
    """Everything the core asks this module for, as one JSON-ready dict.

    Run on a computer when the phone runtime is built; ``Compiled`` answers from the result.
    """
    from . import catalog as parser
    docs_dir = _docs_dir()
    plain = parser.build_catalog(docs_dir)
    themed = parser.build_catalog(docs_dir, include_theme=True)
    if _without_theme(themed) != plain:
        raise ValueError("the themed catalog is no longer the plain one plus themeFields")
    docs = {}
    for ctype in plain:
        d = parser.resolve_doc(docs_dir, ctype) or {}
        docs[ctype] = {"node_id": d.get("node_id"), "io": d.get("io")}
    texts = {}
    for name in TEXTS:
        with open(str(docs_dir) + "/" + name, encoding="utf-8") as f:
            texts[name] = f.read()
    # One catalog is stored: the themed one. The plain one is it without `themeFields`.
    return {"vocabulary": 2, "catalogTheme": themed, "docs": docs, "texts": texts}


def _without_theme(themed):
    """The plain catalog from the themed one. Entries are shallow copies: the big parts
    (fields, examples) are shared, so the second catalog costs little memory."""
    plain = {}
    for ctype in themed:
        entry = themed[ctype]
        if "themeFields" in entry:
            entry = dict(entry)
            del entry["themeFields"]
        plain[ctype] = entry
    return plain


class Compiled:
    """A provider that answers from ``compile_vocabulary()`` output."""

    def __init__(self, data):
        if data.get("vocabulary") != 2:
            raise ValueError("unknown vocabulary version")
        self._data = data
        self._plain = None

    def catalog(self, include_theme):
        if include_theme:
            return self._data["catalogTheme"]
        if self._plain is None:
            self._plain = _without_theme(self._data["catalogTheme"])
        return self._plain

    def doc(self, control):
        return self._data["docs"].get(control)

    def text(self, name):
        try:
            return self._data["texts"][name]
        except KeyError:
            raise OSError("no bundled file " + name)
