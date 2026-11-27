"""The phone engine's ``re`` stand-in agrees with CPython's ``re``.

It is pure Python, so it runs here on CPython beside the real module. Patterns: every
literal pattern in the carterkit package, plus a set that exercises each feature.
"""
import ast
import importlib.util
import random
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("phone_re", ROOT / "carterkit" / "_phone" / "re.py")
assert _spec and _spec.loader
phone_re = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(phone_re)

FLAGS = {"I": (re.I, phone_re.I), "IGNORECASE": (re.I, phone_re.I), "M": (re.M, phone_re.M),
         "MULTILINE": (re.M, phone_re.M), "S": (re.S, phone_re.S), "DOTALL": (re.S, phone_re.S)}

EXTRA = [
    r"a{2}$", r"a{2,3}", r"a{,2}b", r"x{", r"(a|ab)(c|bcd)(d*)", r"(a+)+b", r"(?:ab)*c", r"(?P<y>\d{4})-(?P<m>\d\d)",
    r"\bfoo\b", r"\Bfoo", r"[^\W\d_]+", r"[a-c-]+", r"[]a]+", r"[^]a]+", r"a.*?b", r"a.+?", r"(a)?b\1?", r"(.)\1",
    r"foo(?=bar)", r"foo(?!bar)", r"(?<=a)b", r"(?<![a-z0-9])x", r"(?<=[a-z0-9])(?=[A-Z])", r"^\s*$", r"\A\d+\Z",
    r"(a*)*", r"(a|b)*?c", r"\.\*\+\?", r"[\d.]+", r"a|", r"|a", r"()", r"(a)|(b)", r"[\x41-\x43]+", r"é+",
    r"\s+", r"\S+", r"\w+@\w+\.\w+", r"-?\d+(\.\d+)?([eE][+-]?\d+)?", r"#?[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?",
    r"(?i)straSSe", r"(?m)^b", r"a{0}", r"(ab){2,}", r"a??b", r"a*?", r"[a-z]*", r"\d*",
]
ALPHABET = "aAbBcC xyzZ019_-.#@\n\té{}()[]+*?|\\/:=,é$^fo"


def package_patterns():
    """(pattern, flag names) for every literal ``re.<fn>(pattern, ...)`` in the package."""
    out = set()
    for path in sorted((ROOT / "carterkit").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "re" and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                names = tuple(sorted({n.attr for a in list(node.args[1:]) + [k.value for k in node.keywords]
                                      for n in ast.walk(a) if isinstance(n, ast.Attribute) and n.attr in FLAGS}))
                out.add((node.args[0].value, names))
    return sorted(out)


def subjects(pattern, rng):
    """Strings likely to match, nearly match and not match."""
    seeds = ["", "a", "aa", "ab", "abc", "foobar", "foo bar", "aXb", "2026-11-27", "#A1b2C3", "#A1b2C3ff",
             "primary@0.5", "$name", "temp_C", "HelloWorld", "a\nb\n", " \t ", "x@y.z", "-12.5e+3", "Straße", "éé",
             "- { key: a.b }\n- { key: c }", "{{secret:room}} and {{secret:token}}", "abab", "aab", "bcd", "abcd"]
    literal = "".join(c for c in pattern if c.isalnum() or c in " _-.")
    seeds += [literal, literal[:3], literal + literal]
    for _ in range(60):
        seeds.append("".join(rng.choice(ALPHABET) for _ in range(rng.randrange(0, 12))))
    return seeds


def shape(m):
    return None if m is None else (m.span(), m.groups(), m.group(0))


CASES = [(p, f) for p, f in package_patterns()] + [(p, ()) for p in EXTRA] + [(p, ("I",)) for p in EXTRA[:20]] \
    + [(p, ("M", "S")) for p in (r"^a.b$", r"a.b", r"^\w+$", r"\s$")]


@pytest.mark.parametrize("pattern,flag_names", CASES, ids=[repr(p)[:50] + "".join(f) for p, f in CASES])
def test_agrees_with_cpython(pattern, flag_names):
    real_flags = phone_flags = 0
    for name in flag_names:
        real_flags |= FLAGS[name][0]
        phone_flags |= FLAGS[name][1]
    try:
        real = re.compile(pattern, real_flags)
    except re.error:
        pytest.skip("not a valid pattern on CPython either")
    mine = phone_re.compile(pattern, phone_flags)
    assert mine.groups == real.groups
    assert dict(mine.groupindex) == dict(real.groupindex)
    rng = random.Random(pattern)
    for s in subjects(pattern, rng):
        where = f"pattern {pattern!r} flags {flag_names} on {s!r}"
        assert shape(mine.match(s)) == shape(real.match(s)), "match: " + where
        assert shape(mine.search(s)) == shape(real.search(s)), "search: " + where
        assert shape(mine.fullmatch(s)) == shape(real.fullmatch(s)), "fullmatch: " + where
        assert mine.findall(s) == real.findall(s), "findall: " + where
        assert [m.span() for m in mine.finditer(s)] == [m.span() for m in real.finditer(s)], "finditer: " + where
        assert mine.sub("<>", s) == real.sub("<>", s), "sub: " + where
        assert mine.split(s) == real.split(s), "split: " + where
        if real.groups:
            assert mine.sub(r"[\1]", s) == real.sub(r"[\1]", s), "sub with group: " + where
        assert mine.sub(lambda m: m.group(0).upper(), s) == real.sub(lambda m: m.group(0).upper(), s), where


def test_module_functions_and_escape():
    assert phone_re.sub(r"(?P<a>\d)", r"\g<a>\g<a>", "a1b2") == re.sub(r"(?P<a>\d)", r"\g<a>\g<a>", "a1b2")
    assert phone_re.search(r"(?P<y>\d+)-(?P<m>\d+)", "on 2026-11").groupdict() == {"y": "2026", "m": "11"}
    assert phone_re.match("a", "b") is None
    for text in ("a.b*c", "x y", "[1]", "50%", "a-b", "é"):
        assert re.fullmatch(phone_re.escape(text), text)
        assert phone_re.fullmatch(phone_re.escape(text), text)
    with pytest.raises(phone_re.error):
        phone_re.compile("(a")
    with pytest.raises(phone_re.error):
        phone_re.compile("*a")
