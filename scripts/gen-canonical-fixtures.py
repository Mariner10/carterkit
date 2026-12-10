#!/usr/bin/env python3
"""Regenerate tests/fixtures/canonical-fixtures.json — the golden JCS/contentDigest
fixtures shared with the app (CAR-TERTests/Fixtures/canonical-fixtures.json).

Inputs are JSON *text* (so number parsing is part of the contract). Outputs come
from carterkit.canonical; the RFC 8785 vectors in tests/test_canonical.py pin that
implementation independently. After regenerating, copy the file verbatim:

    cp tests/fixtures/canonical-fixtures.json \\
       ../CAR-TER/CAR-TERTests/Fixtures/canonical-fixtures.json

Run with the venv: carterkit/.venv/bin/python scripts/gen-canonical-fixtures.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from carterkit import canonical as c  # noqa: E402

CANONICAL = {
    "literals": '[null, true, false]',
    "empty-containers": '{"a": {}, "b": [], "c": [{}, []]}',
    "integers": '[0, -0, 1, -1, 42, 100, 1000000, 9007199254740992, 9007199254740993, 1E2]',
    "floats": '[4.50, 0.1, 0.30000000000000004, 123.456, -1.5e-10, 2e-3, 1.0, -0.0]',
    "exponent-boundaries": '[1e20, 1e21, 1e-6, 1e-7, 0.000001, 0.0000001, 1.2345e21, 1e16, 1e+30]',
    "float-extremes": '[5e-324, -5e-324, 1.7976931348623157e308, 2.2250738585072014e-308]',
    "rfc8785-numbers": '[333333333.33333329, 1E30, 4.50, 2e-3, 0.000000000000000000000000001]',
    "string-escapes": r'["\u0000\u0001\u001f", "\b\t\n\f\r", "quote \" backslash \\ slash \/", "\u007f"]',
    "unicode-strings": r'["café", "€$", "😀 grin", "דּ", "日本語"]',
    "unicode-key-order": (r'{"€":"Euro Sign","\r":"Carriage Return",'
                          r'"דּ":"Hebrew Letter Dalet With Dagesh","1":"One",'
                          r'"😀":"Emoji: Grinning Face","\u0080":"Control",'
                          r'"ö":"Latin Small Letter O With Diaeresis"}'),
    "key-order-ascii": '{"b": 1, "a": 2, "B": 3, "A": 4, "aa": 5, "_": 6, "0": 7, "": 8}',
    "nested": ('{"z": {"y": [3, {"c": true, "b": null, "a": [1.5, "x"]}], "x": {}},'
               ' "a": [[[]], {"k": {"k": {"k": 0.5}}}]}'),
    "whitespace": ' {\n\t"a" : [ 1 , 2 ] ,\r\n "b" : { } \n} ',
    # NFC and NFD spellings in *different* objects and in values are kept exactly
    # as written: JCS never normalizes (carter-9vo).
    "unicode-no-normalization": ('{"a": {"\u00e9": "\u00e9"}, "b": {"e\u0301": "e\u0301"},'
                                 ' "c": ["\ud55c", "\u1112\u1161\u11ab"]}'),
}

# Documents both implementations must REFUSE (carter-9vo): an object whose member
# names repeat, exactly or up to Unicode canonical equivalence. Swift String keys
# merge such names (keeping the first), Python dicts keep both or the last, so no
# digest of them can agree.
REJECT = {
    "duplicate-key-exact": '{"a": 1, "a": 2}',
    "duplicate-key-escaped": r'{"\u0061": 1, "a": 2}',
    "duplicate-key-nfc-nfd-escaped": r'{"\u00e9": 1, "e\u0301": 2}',
    "duplicate-key-nfc-nfd-raw": '{"caf\u00e9": 1, "cafe\u0301": 2}',
    "duplicate-key-hangul": '{"\ud55c": 1, "\u1112\u1161\u11ab": 2}',
    "duplicate-key-nested": '{"title": "x", "tabs": [{"grid": {"cols": 4, "cols": 2}}]}',
    "duplicate-key-layout-sources": ('{"title": "x", "sources": {"m\u00fcnchen": {"url": "a"},'
                                     ' "mu\u0308nchen": {"url": "b"}}}'),
}

TEMPLATE = {
    "id": "8C1F6A0E-2B7D-4B8E-9E1A-5D2C3B4A1F00",
    "title": "Fern",
    "schemaVersion": 1,
    "connection": {"url": "wss://connect.example.net/ws", "mode": "room",
                   "identity": {"name": "phone", "channel": "plants", "role": "client"}},
    "sources": {"weather": {"kind": "http", "url": "https://api.example.com/v1",
                            "interval": 600.0}},
    "tabs": [{"title": "Plants", "icon": "leaf", "grid": {"cols": 4, "rows": 6},
              "children": [{"id": "fern", "type": "label", "label": "Fern: last watered",
                            "position": [0, 0], "span": [1, 4]},
                           {"id": "water", "type": "button", "label": "Watered now",
                            "position": [1, 0], "span": [1, 2]}]}],
}


def _with(base, **patch):
    doc = json.loads(json.dumps(base))
    for path, value in patch.items():
        keys = path.split("__")
        node = doc
        for k in keys[:-1]:
            node = node.setdefault(k, {})
        node[keys[-1]] = value
    return doc


# aif-nmyzw: a secret query item in an http slot's `path` is outside the digest, whatever its value.
PATH_TEMPLATE = _with(
    TEMPLATE,
    sources__weather={"kind": "http", "baseURL": "https://api.example.com", "interval": 600.0},
    tabs=[{"title": "Plants", "grid": {"cols": 4, "rows": 6}, "children": [
        {"id": "temp", "type": "gauge",
         "sync": {"method": "http", "source": "weather", "path": "/data/2.5/weather?q=Paris&units=metric"}},
        {"id": "refresh", "type": "button", "label": "Refresh",
         "action": {"method": "http", "path": "/refresh?city=Paris#now", "httpMethod": "POST"}}]}],
)


def _path(base, sync=None, action=None, **patch):
    doc = _with(base, **patch)
    children = doc["tabs"][0]["children"]
    if sync is not None:
        children[0]["sync"]["path"] = sync
    if action is not None:
        children[1]["action"]["path"] = action
    return doc


HTTP_TEMPLATE = _with(
    TEMPLATE,
    tabs=[{"title": "Plants", "grid": {"cols": 4, "rows": 6}, "children": [
        {"id": "water", "type": "button", "label": "Water",
         "action": {"method": "http", "url": "https://api.example.com/water?plant=fern#now",
                    "httpMethod": "POST"}},
        {"id": "chart", "type": "chart",
         "sync": {"method": "HTTP", "url": "https://api.example.com/history"},
         "chartConfig": {"datumAction": {"method": "http",
                                         "url": "https://api.example.com/pick?x=1"}}}]}],
)


def _http(base, headers=None, url=None, datum_url=None, source_url=None):
    doc = json.loads(json.dumps(base))
    children = doc["tabs"][0]["children"]
    if headers is not None:
        children[0]["action"]["headers"] = headers
        children[1]["sync"]["headers"] = dict(headers)
    if url is not None:
        children[0]["action"]["url"] = url
    if datum_url is not None:
        children[1]["chartConfig"]["datumAction"]["url"] = datum_url
    if source_url is not None:
        doc["sources"]["weather"]["url"] = source_url
    return doc


DIGEST = [
    ("template-plain", None, TEMPLATE),
    ("template-user-a-token", "same-template",
     _with(TEMPLATE, connection__token="tok-AAAA-user-a", connection__e2eeKey="a2V5LWE=")),
    ("template-user-b-token", "same-template",
     _with(TEMPLATE, connection__token="tok-BBBB-user-b", connection__e2eeKey="a2V5LWI=")),
    ("template-no-token", "same-template", TEMPLATE),
    ("template-source-credentials", "same-template",
     _with(TEMPLATE, sources__weather__username="me", sources__weather__password="hunter2",
           sources__weather__token="abc", sources__weather__headers={"X-Key": "k"})),
    ("template-provenance-editor", "same-template",
     _with(TEMPLATE, provenance={"parents": [{"id": "tpl-fern", "relation": "copy",
                                              "digest": "sha256:" + "0" * 64}]},
           attestations=[{"issuer": "carter", "sig": "xyz"}],
           extensions__editor={"zoom": 1.5, "selected": "fern"})),
    # carter-m22z: inline http headers and URL secrets are outside the digest too.
    ("http-plain", "same-http-template", HTTP_TEMPLATE),
    ("http-user-a-inline-secrets", "same-http-template",
     _http(HTTP_TEMPLATE, headers={"Authorization": "Bearer AAAA"},
           url="https://user-a:pw-a@api.example.com/water?plant=fern&api_key=AAAA#now",
           datum_url="https://api.example.com/pick?Token=a1&x=1",
           source_url="https://api.example.com/v1?appid=AAAA")),
    ("http-user-b-inline-secrets", "same-http-template",
     _http(HTTP_TEMPLATE, headers={"X-Key": "BBBB", "Authorization": "Bearer BBBB"},
           url="https://api.example.com/water?access_token=BBBB&plant=fern#now",
           datum_url="https://api.example.com/pick?x=1&sig=b2",
           source_url="https://bob:pw@api.example.com/v1")),
    ("http-templated-url-secret", None,
     _http(HTTP_TEMPLATE, url="https://api.example.com/water/{{value}}?plant=fern&api_key=CCCC#now")),
    # carter-m22z odd URLs: two '@', '%40' in userinfo, empty secret value, bare '?', fragment-only '#?'.
    ("http-userinfo-two-at", "same-http-template",
     _http(HTTP_TEMPLATE, url="https://user@corp:CCCC@api.example.com/water?plant=fern#now")),
    ("http-userinfo-pct40", "same-http-template",
     _http(HTTP_TEMPLATE, url="https://user%40corp:DDDD@api.example.com/water?plant=fern#now")),
    ("http-empty-secret-value", "same-http-template",
     _http(HTTP_TEMPLATE, url="https://api.example.com/water?plant=fern&api_key=#now")),
    ("http-placeholder-header", "same-http-template",
     _http(HTTP_TEMPLATE, headers={"Authorization": "Bearer {{secret:water_key}}"})),
    # aif-jsfoa (twin of the app's aif-z8hg7 scope): top-level `secrets` is outside the digest, and a
    # placeholder URL part digests like the literal one, written plain or %7B%7B-encoded.
    ("http-secrets-array", "same-http-template",
     _with(HTTP_TEMPLATE, secrets=[{"name": "water_key", "label": "Water key", "kind": "token"},
                                   {"name": "hub_pw", "label": "Hub", "kind": "password"}])),
    ("http-placeholder-url-encoded", "same-http-template",
     _http(HTTP_TEMPLATE, url="https://u:%7B%7Bsecret:hub_pw%7D%7D@api.example.com/water?plant=fern"
                              "&api_key=%7B%7Bsecret:water_key%7D%7D#now")),
    ("http-placeholder-url-plain-braces", "same-http-template",
     _http(HTTP_TEMPLATE, url="https://u:{{secret:hub_pw}}@api.example.com/water?plant=fern"
                              "&api_key={{secret:water_key}}#now")),
    ("http-bare-query", None, _http(HTTP_TEMPLATE, url="https://api.example.com/water?")),
    ("http-fragment-only-query", None,
     _http(HTTP_TEMPLATE, url="https://api.example.com/water#?api_key=EEEE")),
    ("http-other-method-kept", None,
     _with(HTTP_TEMPLATE, tabs=[{"title": "Mesh", "children": [
         {"id": "m", "type": "button", "action": {"method": "meshsocket", "url": "https://x/?token=t",
                                                  "headers": {"k": "v"}}},
         {"id": "img", "type": "image", "url": "https://u:p@img.example.com/a.png?key=1"}]}])),
    ("template-extensions-kept", None, _with(TEMPLATE, extensions={"editor": {"z": 1}, "kiosk": {"on": True}})),
    ("template-edited-title", None, _with(TEMPLATE, title="Fern (mine)")),
    # aif-nmyzw: secret query items in an http slot's `path` (plan: followup-plan.md, "carterkit").
    ("path-plain", "same-path-template", PATH_TEMPLATE),
    ("path-key-literal-a", "same-path-template",
     _path(PATH_TEMPLATE, sync="/data/2.5/weather?q=Paris&appid=AAAA&units=metric",
           action="/refresh?city=Paris&Token=t1#now")),
    ("path-key-literal-b", "same-path-template",
     _path(PATH_TEMPLATE, sync="/data/2.5/weather?q=Paris&api_key=BBBB&units=metric")),
    ("path-key-placeholder-encoded", "same-path-template",
     _path(PATH_TEMPLATE, sync="/data/2.5/weather?q=Paris&appid=%7B%7Bsecret:temp_appid%7D%7D&units=metric",
           action="/refresh?city=Paris&Token=%7B%7Bsecret:refresh_token%7D%7D#now",
           secrets=[{"name": "temp_appid", "label": "temp.sync appid", "kind": "apiKey"},
                    {"name": "refresh_token", "label": "refresh.action Token", "kind": "apiKey"}])),
    ("path-key-placeholder-plain-braces", "same-path-template",
     _path(PATH_TEMPLATE, sync="/data/2.5/weather?q=Paris&appid={{secret:temp_appid}}&units=metric",
           action="/refresh?city=Paris&Token={{secret:refresh_token}}#now")),
    ("path-key-empty-and-bare", "same-path-template",
     _path(PATH_TEMPLATE, sync="/data/2.5/weather?q=Paris&appid=&units=metric&key")),
    ("path-non-secret-kept", None,
     _path(PATH_TEMPLATE, sync="/data/2.5/weather?q=Paris&keyword=x&apikeys=2&units=metric")),
    ("path-fragment-only-query", None, _path(PATH_TEMPLATE, action="/refresh#?token=EEEE")),
    ("path-other-method-kept", None,
     _with(PATH_TEMPLATE, tabs=[{"title": "Mesh", "children": [
         {"id": "m", "type": "button", "action": {"method": "mqtt", "path": "/x?key=1"}}]}])),
]


def main() -> None:
    out = {
        "_about": ("Golden RFC 8785 (JCS) + layout contentDigest fixtures. Source of truth: "
                   "carterkit/tests/fixtures/canonical-fixtures.json, regenerated by "
                   "carterkit/scripts/gen-canonical-fixtures.py and copied verbatim to "
                   "CAR-TER/CAR-TERTests/Fixtures/. Swift (LayoutDigest) and Python "
                   "(carterkit.canonical) must both reproduce every output byte for byte, "
                   "and both must refuse every `reject` input (duplicate or canonically "
                   "equivalent member names)."),
        "canonical": [],
        "digest": [],
        "reject": [],
    }
    for name, text in CANONICAL.items():
        out["canonical"].append({"name": name, "input": text,
                                 "output": c.canonical_json(c.loads(text))})
    for name, group, doc in DIGEST:
        text = json.dumps(doc, indent=2, ensure_ascii=False)
        case = {"name": name, "input": text,
                "scope": c.canonical_json(c.digest_scope(doc)),
                "digest": c.content_digest(doc)}
        if group:
            case["group"] = group
        out["digest"].append(case)
    for name, text in REJECT.items():
        try:
            c.loads(text)
        except c.DuplicateKeyError:
            out["reject"].append({"name": name, "input": text, "error": "duplicateKey"})
        else:
            raise SystemExit(f"reject fixture {name!r} was accepted")
    dest = ROOT / "tests" / "fixtures" / "canonical-fixtures.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {dest} ({len(out['canonical'])} canonical, {len(out['digest'])} digest, "
          f"{len(out['reject'])} reject)")


if __name__ == "__main__":
    main()
