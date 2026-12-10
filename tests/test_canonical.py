"""carterkit.canonical — RFC 8785 JCS + layout contentDigest.

The RFC vectors below are independent of our implementation (straight from RFC
8785 §3.2.2/§3.2.3 and Appendix B). The golden fixture file is the cross-language
contract: CAR-TERTests/LayoutDigestTests.swift runs the very same file.
"""
import json
import re
from pathlib import Path

import pytest

from carterkit import canonical as c

FIXTURES = Path(__file__).parent / "fixtures" / "canonical-fixtures.json"


def _fixtures():
    return json.loads(FIXTURES.read_text(encoding="utf-8"))


# ── RFC 8785 vectors ─────────────────────────────────────────────────────────

def test_rfc8785_section_3_2_2_example():
    text = (r'{"numbers":[333333333.33333329,1E30,4.50,2e-3,0.000000000000000000000000001],'
            r'"string":"\u20ac$\u000F\u000aA' "'" r'\u0042\u0022\u005c\\\"\/",'
            r'"literals":[null,true,false]}')
    expected = ('{"literals":[null,true,false],"numbers":[333333333.3333333,1e+30,4.5,0.002,1e-27],'
                '"string":"€$\\u000f\\nA\'B\\"\\\\\\\\\\"/"}')
    assert c.canonical_json(c.loads(text)) == expected


def test_rfc8785_utf16_key_order():
    text = (r'{"€":"Euro Sign","\r":"Carriage Return","דּ":"Hebrew Letter Dalet With Dagesh",'
            r'"1":"One","😀":"Emoji: Grinning Face","\u0080":"Control",'
            r'"ö":"Latin Small Letter O With Diaeresis"}')
    keys = list(json.loads(c.canonical_json(c.loads(text))))
    assert keys == ["\r", "1", "\u0080", "ö", "€", "\U0001F600", "דּ"]


@pytest.mark.parametrize("value,expected", [
    (0.0, "0"), (-0.0, "0"), (1.0, "1"), (-1.0, "-1"), (100, "100"),
    (4.5, "4.5"), (0.002, "0.002"), (1e-27, "1e-27"), (1e30, "1e+30"),
    (1e21, "1e+21"), (1e20, "100000000000000000000"), (1e16, "10000000000000000"),
    (9007199254740992, "9007199254740992"), (5e-324, "5e-324"),
    (-5e-324, "-5e-324"), (1.7976931348623157e308, "1.7976931348623157e+308"),
    (0.000001, "0.000001"), (1e-7, "1e-7"), (123.456, "123.456"),
    (-1.5e-10, "-1.5e-10"), (333333333.33333329, "333333333.3333333"),
    (295147905179352830000, "295147905179352830000"),
    (1.2345e21, "1.2345e+21"), (0.1 + 0.2, "0.30000000000000004"),
])
def test_es6_number_serialization(value, expected):
    assert c.canonical_json(value) == expected


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), 10 ** 400])
def test_non_finite_numbers_are_errors(bad):
    with pytest.raises(ValueError):
        c.canonical_json(bad)


def test_nan_literal_rejected_on_parse():
    with pytest.raises(ValueError):
        c.loads('{"a": NaN}')


def test_bool_is_not_a_number():
    assert c.canonical_json([True, False, 1, 0]) == "[true,false,1,0]"


def test_string_escapes():
    assert c.canonical_json("\x00\x1f\b\t\n\f\r\"\\/é😀") == '"\\u0000\\u001f\\b\\t\\n\\f\\r\\"\\\\/é😀"'


# ── golden fixtures (shared with the app) ────────────────────────────────────

@pytest.mark.parametrize("case", _fixtures()["canonical"], ids=lambda k: k["name"])
def test_golden_canonical(case):
    assert c.canonical_json(c.loads(case["input"])) == case["output"]


@pytest.mark.parametrize("case", _fixtures()["digest"], ids=lambda k: k["name"])
def test_golden_digest(case):
    layout = c.loads(case["input"])
    assert c.canonical_json(c.digest_scope(layout)) == case["scope"]
    assert c.content_digest(layout) == case["digest"]
    assert c.content_digest(case["input"]) == case["digest"]
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", case["digest"])


@pytest.mark.parametrize("case", _fixtures()["reject"], ids=lambda k: k["name"])
def test_golden_reject(case):
    """carter-9vo: repeated or canonically equivalent member names are refused by
    both loads() and content_digest(text); the app refuses the very same inputs."""
    assert case["error"] == "duplicateKey"
    with pytest.raises(c.DuplicateKeyError):
        c.loads(case["input"])
    with pytest.raises(c.DuplicateKeyError):
        c.content_digest(case["input"])


def test_reject_fixtures_cover_normalization_and_exact():
    names = {k["name"] for k in _fixtures()["reject"]}
    assert {"duplicate-key-exact", "duplicate-key-nfc-nfd-raw"} <= names


def test_canonical_json_rejects_in_memory_equivalent_keys():
    """A dict built in Python can hold NFC and NFD spellings as two keys; Swift
    cannot, so canonicalizing it would diverge from the app."""
    with pytest.raises(c.DuplicateKeyError):
        c.canonical_json({"caf\u00e9": 1, "cafe\u0301": 2})
    with pytest.raises(c.DuplicateKeyError):
        c.content_digest({"title": "x", "tabs": [{"\u00e9": 1, "e\u0301": 2}]})


def test_equivalent_spellings_kept_verbatim_apart():
    """No normalization: NFC and NFD keys in different objects, and in values,
    survive byte for byte (and so digest differently)."""
    out = c.canonical_json(c.loads('{"a": {"e\\u0301": "e\\u0301"}}'))
    assert out == '{"a":{"e\u0301":"e\u0301"}}'
    assert c.content_digest({"title": "caf\u00e9"}) != c.content_digest({"title": "cafe\u0301"})
    assert c.DuplicateKeyError.__mro__[1] is ValueError


def test_same_template_different_tokens_same_digest():
    groups = {}
    for case in _fixtures()["digest"]:
        if case.get("group"):
            groups.setdefault(case["group"], set()).add(c.content_digest(case["input"]))
    assert groups, "fixtures must carry at least one same-digest group"
    for name, digests in groups.items():
        assert len(digests) == 1, name


def test_different_content_different_digest():
    a = {"title": "Fern", "tabs": []}
    b = {"title": "Fern!", "tabs": []}
    assert c.content_digest(a) != c.content_digest(b)


def test_digest_scope_does_not_mutate_input():
    layout = {"connection": {"url": "wss://x", "token": "t"}, "provenance": {"parents": []},
              "extensions": {"editor": {"zoom": 2}, "other": 1}}
    before = json.dumps(layout, sort_keys=True)
    scope = c.digest_scope(layout)
    assert json.dumps(layout, sort_keys=True) == before
    assert scope == {"connection": {"url": "wss://x"}, "extensions": {"other": 1}}


def test_key_order_and_whitespace_do_not_matter():
    a = '{"b": 1, "a": [1.0, 2.50], "c": {"y": true, "x": null}}'
    b = '{"c":{"x":null,"y":true},"a":[1,2.5],"b":1}'
    assert c.content_digest(a) == c.content_digest(b)


# ── one implementation ───────────────────────────────────────────────────────

def test_no_other_canonical_json_in_carterkit():
    """sort_keys-style digests must not creep back in: the only JSON canonicalizer
    (and the only sha256-of-JSON) lives in carterkit/canonical.py."""
    pkg = Path(c.__file__).parent
    offenders = []
    for path in pkg.rglob("*.py"):
        if path.name == "canonical.py":
            continue
        text = path.read_text(encoding="utf-8")
        if re.search(r"sort_keys\s*=\s*True|def\s+canonical_json|def\s+layout_hash", text):
            offenders.append(path.name)
    assert offenders == []


# ── carter-m22z: inline http secrets match the app's wire scrub ─────────────

@pytest.mark.parametrize("raw,want", [
    ("https://api.example.com/v1", "https://api.example.com/v1"),
    ("https://u:p@api.example.com/v1?q=1", "https://api.example.com/v1?q=1"),
    ("https://api.example.com/v1?API_KEY=x&q=1#f", "https://api.example.com/v1?q=1#f"),
    ("https://api.example.com/v1?token=x", "https://api.example.com/v1"),
    ("https://api.example.com/v1?%6Bey=x&q", "https://api.example.com/v1?q"),
    ("/relative?token=x", "/relative?token=x"),
    ("https://x/{{value}}?sig=1&a=b", "https://x/{{value}}?a=b"),
])
def test_scrubbed_url(raw, want):
    assert c.scrubbed_url(raw) == want


def test_inline_http_secrets_outside_digest_scope():
    for case in _fixtures()["digest"]:
        if case.get("group") == "same-http-template":
            scope = case["scope"]
            for secret in ("AAAA", "BBBB", "pw-a", "bob", "Token=", "sig=", "headers"):
                assert secret not in scope, (case["name"], secret)


def test_non_http_slots_keep_url_and_headers():
    layout = {"tabs": [{"children": [
        {"action": {"method": "meshsocket", "url": "https://x/?token=t", "headers": {"k": "v"}}},
        {"type": "image", "url": "https://u:p@x/a.png?key=1"}]}]}
    assert c.digest_scope(layout) == layout


TWIN_EXAMPLE = """
{"title":"Fern","secrets":[{"name":"weather_key","label":"Weather key","kind":"token"},{"name":"hub_pw","label":"Hub","kind":"password"}],
 "connection":{"token":"{{secret:connection.token}}","url":"wss://hub.example.net/ws"},
 "sources":{"weather":{"kind":"http","url":"https://u:%7B%7Bsecret:hub_pw%7D%7D@api.example.com/v1?api_key=%7B%7Bsecret:weather_key%7D%7D&units=metric",
                       "headers":{"Authorization":"Bearer {{secret:weather_key}}"}}},
 "tabs":[{"title":"Plants","grid":{"cols":4,"rows":6},"children":[{"id":"w","type":"button","label":"Water",
   "action":{"method":"http","url":"https://api.example.com/water?token=%7B%7Bsecret:weather_key%7D%7D","headers":{"X-Key":"{{secret:weather_key}}"}}}]}]}
"""
TWIN_DIGEST = "sha256:a6deaf5966888d9c4b02247370d5c8d61c6ddc12325cbb7ac1dd2e88599f8cea"


def test_stashed_layout_has_the_same_digest():
    """A layout whose credentials moved to the Keychain (secrets[] + placeholders)
    digests like the one that held them literally (twin of the app's .current scope)."""
    stashed = TWIN_EXAMPLE
    literal = (stashed.replace("{{secret:connection.token}}", "TOKEN-abcdefgh")
               .replace("%7B%7Bsecret:hub_pw%7D%7D", "pw1234567")
               .replace("%7B%7Bsecret:weather_key%7D%7D", "k-abcdefgh")
               .replace("{{secret:weather_key}}", "k-abcdefgh"))
    literal = c.loads(literal)
    literal["secrets"] = []
    assert c.content_digest(stashed) == TWIN_DIGEST
    assert c.content_digest(literal) == c.content_digest(stashed)
    assert "secrets" not in c.digest_scope(c.loads(stashed))


def test_encoded_and_plain_placeholder_urls_digest_alike():
    enc = {"sources": {"s": {"kind": "http", "url": "https://a.test/p?api_key=%7B%7Bsecret:k%7D%7D&units=metric"}}}
    plain = {"sources": {"s": {"kind": "http", "url": "https://a.test/p?api_key={{secret:k}}&units=metric"}}}
    assert c.content_digest(enc) == c.content_digest(plain)


# ── aif-nmyzw: secret query items in an http slot's `path` ──────────────────

@pytest.mark.parametrize("raw,want", [
    ("/data?q=Paris&appid=AAAA&units=metric", "/data?q=Paris&units=metric"),
    ("/data?q=1&appid=%7B%7Bsecret:k%7D%7D", "/data?q=1"),
    ("/data?q=1&key={{secret:k}}", "/data?q=1"),
    ("/data?API_KEY=x&q=1#f", "/data?q=1#f"),
    ("/data?%6Bey=x&q", "/data?q"),
    ("/data?q=1&appid=&key", "/data?q=1"),
    ("/data?token=x", "/data"),
    ("/data?token=x#frag", "/data#frag"),
    ("/data?keyword=x&apikeys=2", "/data?keyword=x&apikeys=2"),
    ("/data#?token=frag", "/data#?token=frag"),
    ("/data", "/data"),
    ("/data?", "/data?"),
    ("//other.test/x?key=k", "//other.test/x"),
    ("/login?next=https://x&key=K", "/login?next=https://x"),
])
def test_scrubbed_path_query(raw, want):
    assert c.scrubbed_path_query(raw) == want


def _slot_layout(path, method="http", key="sync", **extra):
    slot = {"method": method, "source": "w", "path": path} if path is not None else {"method": method}
    slot.update(extra)
    return {"sources": {"w": {"kind": "http", "url": "https://api.test"}},
            "tabs": [{"children": [{"id": "t", "type": "gauge", key: slot}]}]}


def test_stashed_path_key_has_the_same_digest():
    literal = _slot_layout("/weather?q=Paris&appid=abc12345&units=metric")
    encoded = _slot_layout("/weather?q=Paris&appid=%7B%7Bsecret:temp_appid%7D%7D&units=metric")
    encoded["secrets"] = [{"name": "temp_appid", "label": "appid", "kind": "apiKey"}]
    plain = _slot_layout("/weather?q=Paris&appid={{secret:temp_appid}}&units=metric")
    none = _slot_layout("/weather?q=Paris&units=metric")
    assert c.content_digest(literal) == c.content_digest(encoded) == c.content_digest(plain) == c.content_digest(none)


def test_path_changes_still_change_the_digest():
    base = c.content_digest(_slot_layout("/weather?q=Paris&appid=a"))
    assert c.content_digest(_slot_layout("/weather?q=Rome&appid=a")) != base      # non-secret item
    assert c.content_digest(_slot_layout("/forecast?q=Paris&appid=a")) != base    # the path itself
    assert c.content_digest(_slot_layout("/weather?q=Paris&appid=a#x")) != base   # fragment


def test_slot_with_url_instead_of_path_behaves_as_before():
    layout = _slot_layout(None, url="https://api.test/w?q=1&appid=a")
    assert c.digest_scope(layout)["tabs"][0]["children"][0]["sync"]["url"] == "https://api.test/w?q=1"


def test_non_http_slot_path_is_untouched():
    layout = _slot_layout("/x?key=1&token=t", method="mqtt")
    assert c.digest_scope(layout) == layout
