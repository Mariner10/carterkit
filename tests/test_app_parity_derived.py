"""aif-kh645.178 (c): what the kit reads from the app's published data instead of restating it.

The io vocabulary is the vendored controldocs.schema.json's; every vendored doc parses with the kit's vocabulary;
and where an app checkout is at hand, the vendored docs are the app's at the commit controldocs/SOURCE names."""
import json
import re
import subprocess
from pathlib import Path

import pytest

from carterkit import catalog

KIT = Path(__file__).resolve().parents[1]
VENDORED = KIT / "carterkit" / "controldocs"
DEFS = json.loads((VENDORED / "controldocs.schema.json").read_text())["$defs"]


def test_the_io_vocabulary_is_the_vendored_schemas():
    assert catalog.IO_WHEN == tuple(DEFS["ioWhen"]["enum"])
    types = tuple(DEFS["ioEmit"]["properties"]["type"]["enum"])
    assert catalog.IO_TYPES == types + tuple(w for w in catalog._IO_TYPES_AHEAD if w not in types)
    assert catalog.IO_SOURCES == tuple(DEFS["ioSource"]["enum"])
    assert catalog.IO_ROLES == tuple(DEFS["ioReceive"]["properties"]["role"]["enum"])


def test_a_word_ahead_of_the_vendored_schema_is_accepted_until_the_schema_has_it():
    # `scalar` (aif-kh645.173) is in the app's schema from batch 25; the vendored copy at 1bcf9ae8 lacks it, and the
    # kit must not reject the app's docs meanwhile. When a re-vendor brings a word, this fails: drop it from the list.
    types = DEFS["ioEmit"]["properties"]["type"]["enum"]
    assert "scalar" in catalog.IO_TYPES
    assert [w for w in catalog._IO_TYPES_AHEAD if w in types] == [], "the vendored schema has these now: remove them"


def test_the_io_vocabulary_is_read_not_restated():
    # a hand-kept tuple of these words in catalog.py is the drift this replaces (row 1: `player` was missing)
    src = (KIT / "carterkit" / "catalog.py").read_text()
    for name in ("IO_WHEN", "IO_TYPES", "IO_SOURCES", "IO_ROLES"):
        assert not re.search(rf'^{name} = \("', src, re.M), name


def test_every_vendored_doc_parses_with_the_kits_vocabulary():
    docs = catalog.parse_all(VENDORED)
    problems = {name: d["io"]["problems"] for name, d in docs.items() if d.get("io") and d["io"]["problems"]}
    assert problems == {}


def _pin():
    text = (VENDORED / "SOURCE").read_text()
    return re.search(r"^commit:\s*(\S+)", text, re.M).group(1)


def test_the_vendored_docs_are_the_app_at_the_source_pin():
    from tests.test_controldocs_freshness import _app_docs_at_ref, _docs, _find_app_docs, _is_git, _ref_exists, drift
    app = _find_app_docs()
    if app is None or not app.is_dir() or not _is_git(app):
        pytest.skip("no CAR-TER checkout (set CARTER_APP_CONTROLDOCS to its CAR-TER/ControlDocs)")
    pin = _pin()
    if not _ref_exists(app, pin):
        pytest.skip(f"the app checkout doesn't have the pinned commit {pin}")
    lines = drift(_app_docs_at_ref(app, pin), _docs(VENDORED))
    assert not lines, f"controldocs/SOURCE says {pin}, but the vendored docs differ from it:\n  " + "\n  ".join(lines)
