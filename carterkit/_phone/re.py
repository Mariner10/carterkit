"""``re`` for the phone engine: a small backtracking matcher with Python's semantics.

MicroPython's built-in ``re`` has no flags, no ``{m,n}``, no named groups, no lookaround
and no ``findall``/``finditer``/``fullmatch``, and it mis-matches some patterns without an
error. carterkit's core and package scripts get this module instead, so a pattern means
the same thing on a phone as on a computer.

Supported: literals, ``.``, classes, ``\\d \\w \\s \\b`` and their negations, ``^ $ \\A \\Z``,
groups (capturing, ``(?:...)``, ``(?P<name>...)``), ``|``, ``* + ? {m} {m,} {m,n}`` and their
lazy forms, lookahead and lookbehind, back-references ``\\1``, inline ``(?i)``-style flags at
the start, and the flags ``I``, ``M``, ``S``. Text is matched by code point; ``\\w``, ``\\d``
and case-insensitivity follow ASCII plus whatever ``str.lower`` does on the engine.

``tests/test_phone_re.py`` runs this file on CPython against the real ``re``.
"""

I = IGNORECASE = 2
M = MULTILINE = 8
S = DOTALL = 16
X = VERBOSE = 64
A = ASCII = 256

_DIGITS = "0123456789"
_WORD = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"
_SPACE = " \t\n\r\f\v"
_SPECIAL = ".^$*+?{}[]\\|()"
_INF = 1 << 30


class error(Exception):
    pass


def _class_code(c):
    """('d', negated) style item for an escape letter, or None."""
    if c in "dws":
        return (c, False)
    if c in "DWS":
        return (c.lower(), True)
    return None


def _in_class(code, ch):
    kind, neg = code
    if kind == "d":
        hit = ch in _DIGITS
    elif kind == "w":
        hit = ch in _WORD or ord(ch) > 127 and (ch.isalpha() or ch.isdigit())
    else:
        hit = ch in _SPACE
    return hit != neg


_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "f": "\f", "v": "\v", "a": "\a", "0": "\0"}


class _Parser:
    def __init__(self, pattern, flags):
        self.p = pattern
        self.i = 0
        self.flags = flags
        self.ngroups = 0
        self.names = {}

    def peek(self):
        return self.p[self.i] if self.i < len(self.p) else ""

    def take(self):
        c = self.p[self.i]
        self.i += 1
        return c

    def parse(self):
        while self.p.startswith("(?", self.i):          # leading inline flags: (?i) (?ms)
            j = self.p.find(")", self.i)
            body = self.p[self.i + 2:j] if j > 0 else "x!"
            if not body or any(c not in "imsxa" for c in body):
                break
            for c in body:
                self.flags |= {"i": I, "m": M, "s": S, "x": X, "a": A}[c]
            self.i = j + 1
        node = self.alt()
        if self.i != len(self.p):
            raise error("unbalanced parenthesis")
        return node

    def alt(self):
        branches = [self.seq()]
        while self.peek() == "|":
            self.i += 1
            branches.append(self.seq())
        return ("alt", branches)

    def seq(self):
        items = []
        while self.i < len(self.p) and self.peek() not in "|)":
            atom = self.atom()
            items.append(self.quantified(atom))
        return items

    def quantified(self, atom):
        c = self.peek()
        lo = hi = None
        if c == "*":
            lo, hi = 0, _INF
        elif c == "+":
            lo, hi = 1, _INF
        elif c == "?":
            lo, hi = 0, 1
        elif c == "{":
            j = self.p.find("}", self.i)
            body = self.p[self.i + 1:j] if j > 0 else ""
            parts = body.split(",")
            if j > 0 and len(parts) in (1, 2) and all(x == "" or x.isdigit() for x in parts) and parts[0] + parts[-1]:
                lo = int(parts[0]) if parts[0] else 0
                hi = lo if len(parts) == 1 else (int(parts[1]) if parts[1] else _INF)
                self.i = j
            else:
                return atom                                 # a literal "{", as in Python
        if lo is None:
            return atom
        self.i += 1
        greedy = True
        if self.peek() == "?":
            greedy = False
            self.i += 1
        if atom[0] in ("bol", "eol", "wordb", "look"):
            raise error("nothing to repeat")
        return ("rep", atom, lo, hi, greedy)

    def atom(self):
        c = self.take()
        if c == ".":
            return ("any",)
        if c == "^":
            return ("bol",)
        if c == "$":
            return ("eol",)
        if c == "(":
            return self.group()
        if c == "[":
            return self.cls()
        if c == "\\":
            return self.escape()
        if c in "*+?":
            raise error("nothing to repeat")
        return ("lit", c)

    def group(self):
        index = None
        if self.peek() == "?":
            self.i += 1
            c = self.take()
            if c == ":":
                pass
            elif c == "P" and self.peek() == "<":
                self.i += 1
                j = self.p.find(">", self.i)
                name = self.p[self.i:j]
                self.i = j + 1
                self.ngroups += 1
                index = self.ngroups
                self.names[name] = index
            elif c in "=!":
                node = ("look", True, c == "!", self.alt())
                self.expect_close()
                return node
            elif c == "<" and self.peek() in "=!":
                neg = self.take() == "!"
                node = ("look", False, neg, self.alt())
                self.expect_close()
                return node
            else:
                raise error("unsupported group (?" + c)
        else:
            self.ngroups += 1
            index = self.ngroups
        node = ("group", index, self.alt())
        self.expect_close()
        return node

    def expect_close(self):
        if self.peek() != ")":
            raise error("missing )")
        self.i += 1

    def hexchar(self, n):
        text = self.p[self.i:self.i + n]
        self.i += n
        return chr(int(text, 16))

    def escape(self):
        c = self.take()
        code = _class_code(c)
        if code:
            return ("set", False, [code])
        if c == "b":
            return ("wordb", False)
        if c == "B":
            return ("wordb", True)
        if c == "A":
            return ("bos",)
        if c == "Z":
            return ("eos",)
        if c in "123456789":
            return ("backref", int(c))
        if c == "x":
            return ("lit", self.hexchar(2))
        if c == "u":
            return ("lit", self.hexchar(4))
        return ("lit", _ESCAPES.get(c, c))

    def cls(self):
        neg = False
        if self.peek() == "^":
            neg = True
            self.i += 1
        items = []
        first = True
        while True:
            if self.i >= len(self.p):
                raise error("unterminated character set")
            c = self.take()
            if c == "]" and not first:
                break
            first = False
            if c == "\\":
                e = self.take()
                code = _class_code(e)
                if code:
                    items.append(code)
                    continue
                if e == "x":
                    c = self.hexchar(2)
                elif e == "u":
                    c = self.hexchar(4)
                elif e == "b":
                    c = "\b"
                else:
                    c = _ESCAPES.get(e, e)
            if self.peek() == "-" and self.i + 1 < len(self.p) and self.p[self.i + 1] != "]":
                self.i += 1
                hi = self.take()
                if hi == "\\":
                    e = self.take()
                    hi = self.hexchar(2) if e == "x" else (self.hexchar(4) if e == "u" else _ESCAPES.get(e, e))
                if ord(hi) < ord(c):
                    raise error("bad character range")
                items.append((ord(c), ord(hi)))
            else:
                items.append((ord(c), ord(c)))
        return ("set", neg, items)


def _width(node):
    """Fixed width of a node for lookbehind, or None."""
    t = node[0]
    if t in ("lit", "any", "set"):
        return 1
    if t in ("bol", "eol", "bos", "eos", "wordb", "look"):
        return 0
    if t == "group":
        return _width(node[2])
    if t == "alt":
        widths = [_seq_width(b) for b in node[1]]
        return widths[0] if all(w is not None and w == widths[0] for w in widths) else None
    if t == "rep":
        w = _width(node[1])
        return w * node[2] if w is not None and node[2] == node[3] else None
    return None


def _seq_width(seq):
    total = 0
    for n in seq:
        w = _width(n)
        if w is None:
            return None
        total += w
    return total


class Match:
    def __init__(self, pattern, string, caps):
        self.re = pattern
        self.string = string
        self._caps = caps

    def _index(self, g):
        if isinstance(g, str):
            if g not in self.re.groupindex:
                raise IndexError("no such group")
            return self.re.groupindex[g]
        if not 0 <= g <= self.re.groups:
            raise IndexError("no such group")
        return g

    def _one(self, g, default=None):
        a, b = self._caps[self._index(g)]
        return default if a < 0 else self.string[a:b]

    def group(self, *groups):
        if not groups:
            return self._one(0)
        if len(groups) == 1:
            return self._one(groups[0])
        return tuple(self._one(g) for g in groups)

    def __getitem__(self, g):
        return self._one(g)

    def groups(self, default=None):
        return tuple(self._one(g, default) for g in range(1, self.re.groups + 1))

    def groupdict(self, default=None):
        return {name: self._one(i, default) for name, i in self.re.groupindex.items()}

    def start(self, g=0):
        return self._caps[self._index(g)][0]

    def end(self, g=0):
        return self._caps[self._index(g)][1]

    def span(self, g=0):
        a, b = self._caps[self._index(g)]
        return (a, b)

    def __repr__(self):
        return "<re.Match span=" + repr(self.span()) + " match=" + repr(self.group()) + ">"


class Pattern:
    def __init__(self, pattern, flags=0):
        parser = _Parser(pattern, flags)
        self._root = [("group", 0, parser.parse())]
        self.pattern = pattern
        self.flags = parser.flags
        self.groups = parser.ngroups
        self.groupindex = parser.names
        self._icase = bool(self.flags & I)
        self._multi = bool(self.flags & M)
        self._dotall = bool(self.flags & S)

    # -- matching -----------------------------------------------------------------------
    def _char(self, node, ch):
        t = node[0]
        if t == "lit":
            return ch == node[1] or self._icase and ch.lower() == node[1].lower()
        if t == "any":
            return self._dotall or ch != "\n"
        hit = False
        o = ord(ch)
        if self._icase:
            alts = (o, ord(str(ch.lower())[0]), ord(str(ch.upper())[0]))
        else:
            alts = (o,)
        for item in node[2]:
            if isinstance(item[0], str):
                if _in_class(item, ch):
                    hit = True
                    break
            else:
                for x in alts:
                    if item[0] <= x <= item[1]:
                        hit = True
                        break
                if hit:
                    break
        return hit != node[1]

    def _m(self, seq, i, s, pos, caps, k):
        """Match ``seq[i:]`` at ``pos`` then the continuation ``k``; the final end or None."""
        while True:
            if i == len(seq):
                return k(pos)
            node = seq[i]
            t = node[0]
            if t in ("lit", "any", "set"):
                if pos < len(s) and self._char(node, s[pos]):
                    pos += 1
                    i += 1
                    continue
                return None
            if t == "bol":
                if pos == 0 or self._multi and s[pos - 1] == "\n":
                    i += 1
                    continue
                return None
            if t == "eol":
                n = len(s)
                if pos == n or pos == n - 1 and s[pos] == "\n" or self._multi and s[pos] == "\n":
                    i += 1
                    continue
                return None
            if t == "bos":
                if pos == 0:
                    i += 1
                    continue
                return None
            if t == "eos":
                if pos == len(s):
                    i += 1
                    continue
                return None
            if t == "wordb":
                before = pos > 0 and _in_class(("w", False), s[pos - 1])
                after = pos < len(s) and _in_class(("w", False), s[pos])
                if (before != after) != node[1]:
                    i += 1
                    continue
                return None
            break
        nxt = i + 1
        if t == "group":
            index = node[1]

            def after_group(end):
                if index is None:
                    return self._m(seq, nxt, s, end, caps, k)
                old = caps[index]
                caps[index] = (pos, end)
                r = self._m(seq, nxt, s, end, caps, k)
                if r is None:
                    caps[index] = old
                return r

            for branch in node[2][1]:
                r = self._m(branch, 0, s, pos, caps, after_group)
                if r is not None:
                    return r
            return None
        if t == "alt":
            for branch in node[1]:
                r = self._m(branch, 0, s, pos, caps, lambda end: self._m(seq, nxt, s, end, caps, k))
                if r is not None:
                    return r
            return None
        if t == "rep":
            return self._rep(node, seq, nxt, s, pos, caps, k)
        if t == "look":
            ahead, neg, alt = node[1], node[2], node[3]
            if ahead:
                saved = list(caps)
                found = self._m([alt], 0, s, pos, caps, lambda end: end) is not None
            else:
                width = _seq_width([alt])
                if width is None:
                    raise error("look-behind requires fixed-width pattern")
                saved = list(caps)
                found = False
                if pos >= width:
                    start = pos - width
                    found = self._m([alt], 0, s, start, caps, lambda end: end if end == pos else None) is not None
            if found == neg:
                caps[:] = saved
                return None
            if neg:
                caps[:] = saved
            r = self._m(seq, nxt, s, pos, caps, k)
            if r is None:
                caps[:] = saved
            return r
        if t == "backref":
            a, b = caps[node[1]] if node[1] < len(caps) else (-1, -1)
            if a < 0:
                return None
            text = s[a:b]
            chunk = s[pos:pos + len(text)]
            if chunk == text or self._icase and chunk.lower() == text.lower():
                return self._m(seq, nxt, s, pos + len(text), caps, k)
            return None
        raise error("bad node " + t)

    def _rep(self, node, seq, nxt, s, pos, caps, k):
        inner, lo, hi, greedy = node[1], node[2], node[3], node[4]
        if inner[0] in ("lit", "any", "set"):               # one character each: count, no recursion
            n = len(s)
            count = 0
            limit = hi if hi < n - pos else n - pos
            if greedy:
                while count < limit and self._char(inner, s[pos + count]):
                    count += 1
                while count >= lo:
                    r = self._m(seq, nxt, s, pos + count, caps, k)
                    if r is not None:
                        return r
                    count -= 1
                return None
            while count < lo:
                if count >= limit or not self._char(inner, s[pos + count]):
                    return None
                count += 1
            while True:
                r = self._m(seq, nxt, s, pos + count, caps, k)
                if r is not None:
                    return r
                if count >= limit or not self._char(inner, s[pos + count]):
                    return None
                count += 1
        one = [inner]

        def attempt(count, at):
            def more(end):
                if end == at and count >= lo:                 # an empty repeat: keep it, stop looping
                    return self._m(seq, nxt, s, end, caps, k)
                return attempt(count + 1, end)

            if count < lo:
                return self._m(one, 0, s, at, caps, more)
            if greedy:
                if count < hi:
                    r = self._m(one, 0, s, at, caps, more)
                    if r is not None:
                        return r
                return self._m(seq, nxt, s, at, caps, k)
            r = self._m(seq, nxt, s, at, caps, k)
            if r is not None:
                return r
            if count < hi:
                return self._m(one, 0, s, at, caps, more)
            return None

        return attempt(0, pos)

    def _at(self, s, pos, full=False):
        caps = [(-1, -1)] * (self.groups + 1)
        k = (lambda end: end if end == len(s) else None) if full else (lambda end: end)
        end = self._m(self._root, 0, s, pos, caps, k)
        return None if end is None else Match(self, s, caps)

    # -- public API ---------------------------------------------------------------------
    def match(self, string, pos=0):
        return self._at(string, pos)

    def fullmatch(self, string, pos=0):
        return self._at(string, pos, True)

    def search(self, string, pos=0):
        for start in range(pos, len(string) + 1):
            m = self._at(string, start)
            if m is not None:
                return m
        return None

    def finditer(self, string, pos=0):
        n = len(string)
        after_empty = False          # the last match was empty and ended at `pos`
        while pos <= n:
            m = None
            for start in range(pos, n + 1):
                if after_empty and start == pos:
                    # Python: a match may start where an empty one ended, if it is not empty.
                    caps = [(-1, -1)] * (self.groups + 1)
                    end = self._m(self._root, 0, string, start, caps, lambda e: e if e > start else None)
                    m = None if end is None else Match(self, string, caps)
                else:
                    m = self._at(string, start)
                if m is not None:
                    break
            if m is None:
                return
            yield m
            a, b = m.span()
            after_empty = a == b
            pos = b

    def findall(self, string, pos=0):
        out = []
        for m in self.finditer(string, pos):
            if self.groups == 0:
                out.append(m.group())
            elif self.groups == 1:
                out.append(m.group(1) or "")
            else:
                out.append(tuple(g or "" for g in m.groups()))
        return out

    def _expand(self, template, m):
        if "\\" not in template:
            return template
        out = []
        i = 0
        n = len(template)
        while i < n:
            c = template[i]
            if c != "\\" or i + 1 >= n:
                out.append(c)
                i += 1
                continue
            d = template[i + 1]
            if d in _DIGITS:
                j = i + 1
                while j < n and j < i + 3 and template[j] in _DIGITS:
                    j += 1
                out.append(m.group(int(template[i + 1:j])) or "")
                i = j
            elif d == "g" and i + 2 < n and template[i + 2] == "<":
                j = template.find(">", i)
                name = template[i + 3:j]
                out.append(m.group(int(name) if name.isdigit() else name) or "")
                i = j + 1
            else:
                out.append(_ESCAPES.get(d, d) if d in _ESCAPES or d == "\\" else "\\" + d)
                i += 2
        return "".join(out)

    def subn(self, repl, string, count=0):
        out = []
        last = 0
        done = 0
        for m in self.finditer(string):
            a, b = m.span()
            out.append(string[last:a])
            out.append(repl(m) if callable(repl) else self._expand(repl, m))
            last = b
            done += 1
            if count and done >= count:
                break
        out.append(string[last:])
        return "".join(out), done

    def sub(self, repl, string, count=0):
        return self.subn(repl, string, count)[0]

    def split(self, string, maxsplit=0):
        out = []
        last = 0
        done = 0
        for m in self.finditer(string):
            a, b = m.span()
            out.append(string[last:a])
            for g in m.groups():
                out.append(g)
            last = b
            done += 1
            if maxsplit and done >= maxsplit:
                break
        out.append(string[last:])
        return out

    def __repr__(self):
        return "re.compile(" + repr(self.pattern) + ")"


_cache = {}


def compile(pattern, flags=0):
    if isinstance(pattern, Pattern):
        return pattern
    key = (pattern, flags)
    p = _cache.get(key)
    if p is None:
        if len(_cache) > 200:
            _cache.clear()
        p = _cache[key] = Pattern(pattern, flags)
    return p


def match(pattern, string, flags=0):
    return compile(pattern, flags).match(string)


def fullmatch(pattern, string, flags=0):
    return compile(pattern, flags).fullmatch(string)


def search(pattern, string, flags=0):
    return compile(pattern, flags).search(string)


def findall(pattern, string, flags=0):
    return compile(pattern, flags).findall(string)


def finditer(pattern, string, flags=0):
    return compile(pattern, flags).finditer(string)


def sub(pattern, repl, string, count=0, flags=0):
    return compile(pattern, flags).sub(repl, string, count)


def subn(pattern, repl, string, count=0, flags=0):
    return compile(pattern, flags).subn(repl, string, count)


def split(pattern, string, maxsplit=0, flags=0):
    return compile(pattern, flags).split(string, maxsplit)


def escape(text):
    return "".join("\\" + c if c in _SPECIAL or c in " \t\n\r\v\f#&~-" else c for c in text)
