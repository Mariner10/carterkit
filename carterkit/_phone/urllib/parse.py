"""``urlsplit``, ``quote``, ``unquote`` and ``urlencode`` for the URLs the core inspects."""

_SAFE = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-~"


class SplitResult:
    def __init__(self, scheme, netloc, path, query, fragment):
        self.scheme, self.netloc, self.path, self.query, self.fragment = scheme, netloc, path, query, fragment

    @property
    def _hostport(self):
        return self.netloc.rsplit("@", 1)[-1]

    @property
    def hostname(self):
        hp = self._hostport
        if hp.startswith("["):
            host = hp[1:].split("]", 1)[0]
        else:
            host = hp.split(":", 1)[0]
        return host.lower() or None

    @property
    def port(self):
        hp = self._hostport
        tail = hp.rsplit("]", 1)[-1] if hp.startswith("[") else hp
        if ":" not in tail:
            return None
        text = tail.rsplit(":", 1)[1]
        if not text:
            return None
        port = int(text)
        if not 0 <= port <= 65535:
            raise ValueError("Port out of range 0-65535")
        return port


def urlsplit(url, scheme="", allow_fragments=True):
    url = url.strip()
    fragment = query = netloc = ""
    i = url.find(":")
    if i > 0 and all(c.isalpha() or c.isdigit() or c in "+-." for c in url[:i]) and url[0].isalpha():
        scheme, url = url[:i].lower(), url[i + 1:]
    if url.startswith("//"):
        end = len(url)
        for c in "/?#":
            j = url.find(c, 2)
            if j >= 0:
                end = min(end, j)
        netloc, url = url[2:end], url[end:]
    if allow_fragments and "#" in url:
        url, fragment = url.split("#", 1)
    if "?" in url:
        url, query = url.split("?", 1)
    return SplitResult(scheme, netloc, url, query, fragment)


def quote(s, safe="/", encoding="utf-8", errors="strict"):
    out = []
    for b in str(s).encode(encoding):
        c = chr(b)
        out.append(c if (c in _SAFE or c in safe) else "%%%02X" % b)
    return "".join(out)


def unquote(s, encoding="utf-8", errors="replace"):
    if "%" not in s:
        return s
    raw = s.encode(encoding)
    out = bytearray()
    i = 0
    while i < len(raw):
        if raw[i] == 0x25 and i + 2 < len(raw):
            try:
                out.append(int(bytes(raw[i + 1:i + 3]).decode(), 16))
                i += 3
                continue
            except ValueError:
                pass
        out.append(raw[i])
        i += 1
    return bytes(out).decode(encoding)


def urlencode(query, doseq=False, safe="", encoding=None, errors=None, quote_via=quote):
    items = query.items() if hasattr(query, "items") else query
    return "&".join(quote_via(str(k), safe=safe) + "=" + quote_via(str(v), safe=safe) for k, v in items)
