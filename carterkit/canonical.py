"""One canonical JSON (RFC 8785 JCS) and the layout ``contentDigest``.

This is THE single canonical-JSON implementation in carterkit. Every digest a
layout carries (K11 patch ``layout_hash``, package ``baseDigest``, the "Modified
locally" check, provenance ``parents[].digest``, future attestations) calls
:func:`content_digest` — never ``json.dumps(sort_keys=True)``.

The app's twin is ``LayoutDigest`` (``CAR-TER/Services/LayoutDigest.swift``). Both
are held byte-identical by the shared golden fixtures in
``tests/fixtures/canonical-fixtures.json`` (copied verbatim into
``CAR-TERTests/Fixtures/``).

JCS in short:
  - objects: members sorted by key compared as UTF-16 code units, no whitespace
  - strings: only ``"`` ``\\`` and U+0000..U+001F are escaped (``\\b \\t \\n \\f \\r``
    short forms, else ``\\u00xx`` lowercase); everything else is raw UTF-8
  - numbers: IEEE-754 doubles printed as ECMAScript ``Number.prototype.toString``
    (``1e+21``, ``0.000001``, ``1e-7``, ``-0`` → ``0``); NaN/Infinity are errors
  - ``true`` / ``false`` / ``null`` as literals
  - member names must be unique (I-JSON, RFC 7493): an object with two names that
    are equal or Unicode canonically equivalent (NFC "é" vs NFD "e\u0301") is
    rejected with :class:`DuplicateKeyError`. Swift ``String`` keys compare by
    canonical equivalence, so the app's decoder silently merges such names (keeping
    the first) where Python would keep both, or the last; refusing them in both is
    the only way the two digests can agree (carter-9vo). Names and values are
    otherwise never normalized.

Digest scope (decision carter-m7s.2 Q3): SHA-256 over JCS of the layout with every
credential removed (the app's ``LayoutRedaction`` wire flavour: ``connection.token``,
``connection.e2eeKey``, ``sources.*.{username,password,token,headers}``, userinfo and
secret query items in ``sources.*.{url,baseURL}``, and in every ``http`` sync/action at
any depth its ``headers`` plus its ``url``'s userinfo / secret query items and its ``path``'s secret query items) and minus
``provenance``, ``attestations`` and ``extensions.editor``. So two people who
installed the same template with different tokens get the same digest.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import unicodedata
from typing import Any
from urllib.parse import unquote
from ._compat import hexdigest, is_ascii

__all__ = [
    "canonical_json", "canonical_bytes", "loads", "DuplicateKeyError",
    "strip_credentials", "digest_scope", "content_digest",
    "DIGEST_PREFIX", "CONNECTION_SECRET_KEYS", "SOURCE_SECRET_KEYS",
    "SOURCE_URL_KEYS", "SECRET_QUERY_NAMES", "scrubbed_url", "scrubbed_path_query",
    "EXCLUDED_TOP_LEVEL_KEYS", "EXCLUDED_EXTENSION_KEYS",
]

#: Every digest string is ``"sha256:" + 64 lowercase hex`` (algorithm-tagged so an
#: attestation can name what it signed).
DIGEST_PREFIX = "sha256:"

#: Mirrors ``LayoutRedaction.connectionSecretKeys`` / ``sourceSecretKeys`` in the app.
CONNECTION_SECRET_KEYS = ("token", "e2eeKey")
SOURCE_SECRET_KEYS = ("username", "password", "token", "headers")
#: Mirrors ``LayoutRedaction.sourceURLKeys``: source keys whose URL may carry a secret.
SOURCE_URL_KEYS = ("url", "baseURL")
#: Mirrors ``LayoutRedaction.secretQueryNames`` (compared case-insensitively).
SECRET_QUERY_NAMES = frozenset({
    "api_key", "apikey", "key", "token", "access_token", "auth", "auth_token",
    "password", "secret", "appid", "sig", "signature",
})

#: Top-level keys outside the digest (they describe the document, not its content).
EXCLUDED_TOP_LEVEL_KEYS = ("provenance", "attestations")
#: ``extensions.<key>`` entries outside the digest (editor-only state).
EXCLUDED_EXTENSION_KEYS = ("editor",)


# ── canonical JSON ───────────────────────────────────────────────────────────

class DuplicateKeyError(ValueError):
    """An object repeats a member name, exactly or up to Unicode canonical
    equivalence (see the module docstring)."""

    def __init__(self, key: str):
        super().__init__(f"canonical JSON object has duplicate or canonically "
                         f"equivalent member names: {key!r}")
        self.key = key


def _reject_constant(name: str):
    raise ValueError(f"canonical JSON has no {name}")


def _check_unique(keys) -> None:
    """Raise :class:`DuplicateKeyError` if two names are equal after NFC."""
    seen: set[str] = set()
    for key in keys:
        norm = key if is_ascii(key) else unicodedata.normalize("NFC", key)
        if norm in seen:
            raise DuplicateKeyError(key)
        seen.add(norm)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict:
    _check_unique(k for k, _ in pairs)
    return dict(pairs)


def loads(text: str | bytes) -> Any:
    """Parse JSON text for canonicalization. NaN/Infinity literals are rejected, and
    so are repeated or canonically equivalent member names
    (:class:`DuplicateKeyError`) — plain ``json.loads`` would keep the last one."""
    return json.loads(text, parse_constant=_reject_constant,
                      object_pairs_hook=_unique_object)


def _number(x: float | int) -> str:
    """ECMAScript Number.prototype.toString for an IEEE-754 double."""
    if isinstance(x, int):
        try:
            x = float(x)
        except OverflowError:
            raise ValueError("integer out of IEEE-754 double range") from None
    if not math.isfinite(x):
        raise ValueError("canonical JSON has no NaN or Infinity")
    if x == 0:
        return "0"                                  # also -0
    sign = "-" if x < 0 else ""
    digits, n = _shortest_digits(abs(x))
    return sign + _es_format(digits, n)


def _shortest_digits(x: float) -> tuple[str, int]:
    """(significant digits, decimal exponent n) with value = 0.DIGITS × 10^n,
    from the shortest round-trip repr."""
    text = repr(x)
    mantissa, _, exp = text.partition("e")
    exponent = int(exp) if exp else 0
    whole, _, frac = mantissa.partition(".")
    digits = whole + frac
    n = len(whole) + exponent
    stripped = digits.lstrip("0")
    n -= len(digits) - len(stripped)
    digits = stripped.rstrip("0")
    return digits, n


def _es_format(digits: str, n: int) -> str:
    k = len(digits)
    if k <= n <= 21:
        return digits + "0" * (n - k)
    if 0 < n <= 21:
        return digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return "0." + "0" * (-n) + digits
    e = n - 1
    mant = digits[0] + ("." + digits[1:] if k > 1 else "")
    return f"{mant}e{'+' if e >= 0 else '-'}{abs(e)}"


_SHORT_ESCAPES = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\t": "\\t",
                  "\n": "\\n", "\f": "\\f", "\r": "\\r"}


def _string(s: str) -> str:
    out = ['"']
    for ch in s:
        esc = _SHORT_ESCAPES.get(ch)
        if esc is not None:
            out.append(esc)
        elif ord(ch) < 0x20:
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _utf16_key(key: str) -> bytes:
    # Big-endian UTF-16 bytes compare exactly like UTF-16 code-unit sequences.
    return key.encode("utf-16-be", "surrogatepass")


def _serialize(value: Any, out: list[str]) -> None:
    if value is None:
        out.append("null")
    elif value is True:
        out.append("true")
    elif value is False:
        out.append("false")
    elif isinstance(value, (int, float)):
        out.append(_number(value))
    elif isinstance(value, str):
        out.append(_string(value))
    elif isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                raise TypeError(f"canonical JSON object keys must be str, got {type(key).__name__}")
        _check_unique(value)
        out.append("{")
        for i, key in enumerate(sorted(value, key=_utf16_key)):
            if i:
                out.append(",")
            out.append(_string(key))
            out.append(":")
            _serialize(value[key], out)
        out.append("}")
    elif isinstance(value, (list, tuple)):
        out.append("[")
        for i, item in enumerate(value):
            if i:
                out.append(",")
            _serialize(item, out)
        out.append("]")
    else:
        raise TypeError(f"not a JSON value: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """RFC 8785 canonical JSON text of a parsed JSON value."""
    out: list[str] = []
    _serialize(value, out)
    return "".join(out)


def canonical_bytes(value: Any) -> bytes:
    """RFC 8785 canonical JSON as UTF-8 bytes (what gets hashed)."""
    return canonical_json(value).encode("utf-8")


# ── layout digest ────────────────────────────────────────────────────────────

_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*:")


def scrubbed_url(raw: str) -> str:
    """``raw`` with its userinfo and every secret query item removed (the app's
    ``LayoutRedaction.scrubbedURL(_:marker: nil)``). The string is edited in place,
    never rebuilt, so a URL with nothing to scrub (or no scheme) comes back
    byte-identical."""
    if not _SCHEME.match(raw):
        return raw
    result = raw
    scheme_end = result.find("://")
    if scheme_end >= 0:
        start = scheme_end + 3
        end = next((i for i in range(start, len(result)) if result[i] in "/?#"), len(result))
        at = result.rfind("@", start, end)
        if at >= 0:
            result = result[:start] + result[at + 1:]
    return _scrubbed_query(result)


def _scrubbed_query(raw: str) -> str:
    """``raw`` without its secret query items: the query is the text after the first
    ``?`` and before the first ``#``, whatever precedes it. An item whose
    percent-decoded name, lower-cased, is in :data:`SECRET_QUERY_NAMES` goes, whatever
    its value (literal, placeholder, empty, bare name). Edited in place: other items,
    the text before ``?`` and the fragment stay byte for byte, and ``?`` is dropped when
    no item is left. Nothing to scrub returns ``raw`` unchanged."""
    result = raw
    frag_start = result.find("#")
    if frag_start < 0:
        frag_start = len(result)
    q = result.find("?", 0, frag_start)
    if q < 0:
        return result
    query = result[q + 1:frag_start]
    items = query.split("&") if query else []
    kept = []
    for item in items:
        name = item.split("=", 1)[0]
        if unquote(name).lower() in SECRET_QUERY_NAMES:
            continue
        kept.append(item)
    if len(kept) == len(items):
        return result
    return result[:q] + ("?" + "&".join(kept) if kept else "") + result[frag_start:]


def scrubbed_path_query(raw: str) -> str:
    """``raw`` (an http slot's ``path``) with every secret query item removed (the app's
    ``LayoutRedaction.scrubbedQuery(_:marker: nil, keepPlaceholders: false)``). Same item
    rule as :func:`scrubbed_url` but with no scheme gate: a path has none."""
    return _scrubbed_query(raw)


def _strip_inline_http(node: Any) -> None:
    """In place: every dict whose ``method`` is ``"http"`` loses ``headers`` and has
    its ``url`` scrubbed, at any depth (the app's generic inline-http walk)."""
    if isinstance(node, dict):
        for value in node.values():
            _strip_inline_http(value)
        method = node.get("method")
        if isinstance(method, str) and method.lower() == "http":
            if isinstance(node.get("headers"), dict):
                node.pop("headers")
            if isinstance(node.get("url"), str):
                node["url"] = scrubbed_url(node["url"])
            if isinstance(node.get("path"), str):
                node["path"] = scrubbed_path_query(node["path"])
    elif isinstance(node, list):
        for value in node:
            _strip_inline_http(value)


def strip_credentials(layout: dict) -> dict:
    """A deep copy of ``layout`` with every credential field removed (the app's
    ``LayoutRedaction.strippingCredentials``)."""
    out = copy.deepcopy(layout)
    conn = out.get("connection")
    if isinstance(conn, dict):
        for key in CONNECTION_SECRET_KEYS:
            conn.pop(key, None)
    sources = out.get("sources")
    if isinstance(sources, dict):
        for source in sources.values():
            if isinstance(source, dict):
                for key in SOURCE_SECRET_KEYS:
                    source.pop(key, None)
                for key in SOURCE_URL_KEYS:
                    if isinstance(source.get(key), str):
                        source[key] = scrubbed_url(source[key])
    _strip_inline_http(out)
    return out


def digest_scope(layout: dict) -> dict:
    """The part of a layout the digest covers: credentials stripped, minus
    ``provenance``, ``attestations``, the top-level ``secrets`` array and ``extensions.editor`` (an ``extensions``
    object left empty by that is dropped too)."""
    if not isinstance(layout, dict):
        raise TypeError("a layout digest needs a JSON object")
    out = strip_credentials(layout)
    for key in EXCLUDED_TOP_LEVEL_KEYS:
        out.pop(key, None)
    out.pop("secrets", None)  # the secret-slot declarations; their values live in the Keychain
    ext = out.get("extensions")
    if isinstance(ext, dict):
        for key in EXCLUDED_EXTENSION_KEYS:
            ext.pop(key, None)
        if not ext:
            out.pop("extensions")
    return out


def content_digest(layout: dict | str | bytes) -> str:
    """``"sha256:<hex>"`` over the JCS bytes of :func:`digest_scope`. Accepts a
    parsed layout or its JSON text."""
    doc: Any = loads(layout) if isinstance(layout, (str, bytes, bytearray)) else layout
    return DIGEST_PREFIX + hexdigest(hashlib.sha256(canonical_bytes(digest_scope(doc))))
