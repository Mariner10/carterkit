"""What a script may ask of the outside, done on a computer: web requests and a store.

:class:`carterkit.Hub` answers ``hub.fetch`` and ``hub.store`` with this module, and so
does ``carterkit run --phone`` for a script running in the phone engine. In the CAR-TER app
the same requests are answered by the app, under the same rules:

* a request goes only to a host the script declared (when it declared any);
* a redirect to another host is refused;
* a package script cannot reach private or loopback addresses;
* replies and stored values have a size limit;
* the address is checked before the request; a name that resolves differently a moment
  later (DNS rebinding) is not defended against here. The app sends a plain ``http``
  request to the checked address itself, and for ``https`` relies on the certificate;
* a script never holds a secret. It writes ``{{secret:name}}`` in a header (or the
  address) and the value is filled in here, only for the host that key belongs to.

On a computer a secret's value comes from the environment (``CARTER_SECRET_<NAME>``) or a
file ``secrets/<name>`` beside the script. In the app it comes from the Keychain.
"""
from __future__ import annotations

import asyncio
import http.client
import ipaddress
import json
import os
import re
import socket
import tempfile
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .hubcore import host_allowed

#: The largest reply body a script is handed.
MAX_REPLY_BYTES = 1024 * 1024
#: The default size of one layout's store.
DEFAULT_STORE_KB = 64


class OutsideError(Exception):
    """A request that was refused or failed."""


def _is_private(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError as e:
        raise OutsideError(f"cannot find {host}: {e}") from None
    for info in infos:
        addr = ipaddress.ip_address(info[4][0].split("%")[0])
        if not addr.is_global:
            return True
    return False


def _origin(url: str) -> tuple:
    """``(scheme, host, port)`` of an address; raises OutsideError for one that is not http(s)."""
    try:
        parts = urlsplit(url)
        scheme, host = parts.scheme.lower(), (parts.hostname or "").lower().rstrip(".")
        port = parts.port or (443 if scheme == "https" else 80)
    except ValueError as e:
        raise OutsideError(f"not an address: {url!r} ({e})") from None
    if scheme not in ("http", "https") or not host:
        raise OutsideError(f"not an http(s) address: {url!r}")
    return scheme, host, port


class _SameOrigin(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to the same scheme, host and port. The headers (and any
    secret in them) go with a redirect, so another port or a drop to http is another place."""

    def __init__(self, origin):
        self.origin = origin

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if _origin(newurl) != self.origin:
            raise OutsideError("redirect to another address refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_SECRET = re.compile(r"\{\{secret:([A-Za-z0-9_][A-Za-z0-9_.-]*)\}\}")


class Secrets:
    """Values for ``{{secret:name}}``. ``hosts`` maps a name to the only host it may be
    sent to (None or absent: any host the script may reach)."""

    def __init__(self, root: str = ".", hosts: dict | None = None, values: dict | None = None,
                 declared=None):
        self.root, self.hosts, self.values = root, dict(hosts or {}), dict(values or {})
        #: The key names a package declared ([keys]); None: any name (your own script).
        self.declared = None if declared is None else set(declared)

    def value(self, name: str, host: str) -> str:
        if self.declared is not None and name not in self.declared:
            raise OutsideError(f"secret {name} is not declared in [keys]")
        only = self.hosts.get(name)
        if only and only.lower() != host:
            raise OutsideError(f"secret {name} belongs to {only}; it is not sent to {host}")
        if name in self.values:
            return str(self.values[name])
        env = "CARTER_SECRET_" + re.sub(r"[^A-Za-z0-9]", "_", name).upper()
        if os.environ.get(env):
            return os.environ[env]
        try:
            with open(os.path.join(self.root, "secrets", name), encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            raise OutsideError(f"secret {name} is not set: export {env}, or put the value in "
                               f"secrets/{name}") from None

    def fill(self, text: str, host: str) -> str:
        return _SECRET.sub(lambda m: self.value(m.group(1), host), text)


_OWN_HEADERS = ("host", "content-length", "transfer-encoding", "connection")


def _fetch(args: dict, fetch_hosts, allow_private: bool, secrets: Secrets | None = None) -> dict:
    url = str(args.get("url") or "")
    secrets = secrets or Secrets()
    host = _origin(_SECRET.sub("x", url))[1]
    url = secrets.fill(url, host)
    origin = _origin(url)
    if origin[1] != host:
        raise OutsideError("a secret cannot change the address")
    if fetch_hosts is not None and not host_allowed(host, fetch_hosts):
        raise OutsideError(f"{host} is not a declared host")
    if not allow_private and _is_private(host):
        raise OutsideError(f"{host} is a private address")
    body = args.get("body")
    if isinstance(body, str):
        body = secrets.fill(body, host)
    req = urllib.request.Request(url, data=body.encode("utf-8") if isinstance(body, str) else None,
                                 method=str(args.get("method") or "GET").upper())
    for k, v in (args.get("headers") or {}).items():
        if str(k).lower() in _OWN_HEADERS:      # another site on the same server
            raise OutsideError(f"a script cannot set the {k} header")
        req.add_header(str(k), secrets.fill(str(v), host))
    opener = urllib.request.build_opener(_SameOrigin(origin))
    try:
        timeout = min(float(args.get("timeout") or 10.0), 60.0)
        try:
            resp = opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            resp = e
        with resp:
            raw = resp.read(MAX_REPLY_BYTES + 1)
            if len(raw) > MAX_REPLY_BYTES:
                raise OutsideError(f"reply is larger than {MAX_REPLY_BYTES} bytes")
            return {"status": resp.status if hasattr(resp, "status") else resp.code,
                    "headers": {k.lower(): v for k, v in resp.headers.items()},
                    "text": raw.decode("utf-8", "replace")}
    except OutsideError:
        raise
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise OutsideError(str(getattr(e, "reason", e)) or type(e).__name__) from None


def default_store_path(layout) -> str:
    name = (layout or {}).get("id") or (layout or {}).get("name") or "layout"
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", str(name)).strip("-.") or "layout"
    return os.path.join(".carterkit", "store", slug + ".json")


class FileStore:
    """A JSON file of keys and values, with a total size limit."""

    def __init__(self, path: str, max_kb: int = DEFAULT_STORE_KB):
        self.path = str(path)
        self.max_bytes = int(max_kb) * 1024

    def _read(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as e:
            raise OutsideError(f"store {self.path} is unreadable: {e}") from None
        return data if isinstance(data, dict) else {}

    def _write(self, data: dict, shrinking: bool = False) -> None:
        try:
            text = json.dumps(data, allow_nan=False)
        except ValueError:
            raise OutsideError("a stored number must be finite (no NaN or infinity)") from None
        if len(text.encode("utf-8")) > self.max_bytes and not shrinking:
            raise OutsideError(f"the store is full ({self.max_bytes // 1024} KB)")
        folder = os.path.dirname(self.path) or "."
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".store-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def call(self, op: str, args: dict) -> dict:
        key = str(args.get("key") or "")
        if op == "store.keys":
            return {"keys": sorted(self._read())}
        if not key or len(key) > 128:
            raise OutsideError("a store key is 1 to 128 characters")
        data = self._read()
        if op == "store.get":
            return {"value": data.get(key)}
        if op == "store.set":
            data[key] = args.get("value")
        elif op == "store.delete":
            data.pop(key, None)
        else:
            raise OutsideError(f"unknown request {op}")
        self._write(data, shrinking=op == "store.delete")
        return {}


def clock(now: float | None = None) -> dict:
    """The answer to ``time.now``: the moment, and what the clock on the wall of this device
    shows (the engine in the app has no time zones of its own)."""
    import time
    epoch = time.time() if now is None else now
    local = time.localtime(epoch)
    return {"epoch": epoch, "offset": local.tm_gmtoff or 0, "year": local.tm_year, "month": local.tm_mon,
            "day": local.tm_mday, "hour": local.tm_hour, "minute": local.tm_min, "second": local.tm_sec,
            "weekday": local.tm_wday}                    # Monday is 0


#: The largest package file a script can read, in bytes.
MAX_FILE = 256 * 1024


class PackageFiles:
    """The files a package ships for its script besides the Python (``[script].files``):
    tables, word lists, templates. ``files`` maps the path a script uses to the bytes."""

    def __init__(self, files: dict | None = None):
        self.files = dict(files or {})

    def call(self, op: str, args: dict) -> dict:
        if op == "file.list":
            return {"files": sorted(self.files)}
        if op != "file.read":
            raise OutsideError(f"no such file request: {op}")
        path = args.get("path")
        if not isinstance(path, str) or path not in self.files:
            raise OutsideError(f"no file '{path}' in the package (list it under [script] files in carter.toml)")
        blob = self.files[path]
        if len(blob) > MAX_FILE:
            raise OutsideError(f"'{path}' is larger than {MAX_FILE // 1024} KB")
        try:
            return {"text": blob.decode("utf-8") if isinstance(blob, (bytes, bytearray)) else str(blob)}
        except UnicodeDecodeError:
            raise OutsideError(f"'{path}' is not text (UTF-8)") from None


async def call(op: str, args: dict, *, store: FileStore | None = None, fetch_hosts=None,
               allow_private: bool = False, secrets: Secrets | None = None,
               files: PackageFiles | None = None) -> dict:
    """Answer one ``call`` message. Raises :class:`OutsideError`."""
    args = args if isinstance(args, dict) else {}
    if op == "fetch":
        try:
            return await asyncio.to_thread(_fetch, args, fetch_hosts, allow_private, secrets)
        except OutsideError:
            raise
        except Exception as e:                   # a caller always gets an answer
            raise OutsideError(f"{type(e).__name__}: {e}") from None
    if op.startswith("store."):
        if store is None:
            raise OutsideError("no store")
        return store.call(op, args)
    if op.startswith("file."):
        return (files or PackageFiles()).call(op, args)
    if op == "time.now":
        return clock()
    raise OutsideError(f"unknown request {op}")
