"""``normalize``: answered by the host (Swift has Unicode normalisation; MicroPython does not)."""

_host_normalize = None


def set_host(fn):
    global _host_normalize
    _host_normalize = fn


def normalize(form, text):
    for ch in text:
        if ord(ch) > 127:
            if _host_normalize is None:
                raise NotImplementedError("unicodedata.normalize needs the host for non-ASCII text")
            return _host_normalize(form, text)
    return text
