"""carter_connect — minimal Connect+ hub client. Wraps MeshSocket + E2EE so a maker
connects hardware to the Connect+ relay in a few lines. When an e2ee_key is provided
every frame this client SENDS (broadcasts AND request replies) is sealed, and every
sealed frame it receives is opened, freshness- and replay-checked, before a handler
sees it. Cleartext otherwise.

Receive-side policy in an E2EE session (`strict_e2ee`, default True): a plaintext
frame from a peer is DROPPED and counted. `strict_e2ee=False` passes such frames
through with a one-time warning per msg_type — a debugging aid for mixed deployments,
not a supported mode. Relay control frames (`_RELAY_CONTROL_TYPES`) are always
plaintext and always allowed. Room mode does not authenticate the sender: every
member holds the same key.

Also exposes `notify_http(...)` and `CarterClient.notify(...)` for sending a one-shot
push to every device on a Connect+ account (POST /alerts/notify). `notify_http` is
stdlib-only (urllib) so a cron job can fire a notification without the MeshSocket stack."""
import asyncio
import base64
import inspect
import json
import logging
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from collections import OrderedDict
from urllib.parse import urlsplit

from .notifications import notification_action, target_wire
from . import localdata
from .localdata import LocalDataError

log = logging.getLogger(__name__)

# A device token refresh that comes back 403 is NOT on its own proof the device is
# gone: the validator answers 401 for an unknown or bad credential, so 403 also
# covers edge/WAF/gateway rejections that clear on their own. Treating a single one
# as permanent revocation once killed a hub's link for ~30 h. Require the rejection
# to repeat before believing it.
REFRESH_CONFIRM_ATTEMPTS = 3      # consecutive 403s before declaring revocation
REFRESH_CONFIRM_DELAY = 60.0      # gap between confirmation attempts (background)
REFRESH_CONNECT_DELAY = 2.0       # ...and at connect(), where boot latency matters

try:
    from meshsocket import MeshSocket          # pip install meshsocket
    from .e2ee import E2EESession
except ImportError:  # keep notify_http importable without the MeshSocket/crypto stack
    MeshSocket = None
    E2EESession = None


class CarterNotifyError(Exception):
    """Raised when /alerts/notify rejects a send. `status` is the HTTP code (0 for a
    client-side/config error); `detail` is the server body or a description."""
    def __init__(self, status, detail):
        super().__init__(f"notify failed ({status}): {detail}")
        self.status = status
        self.detail = detail


DOCS_URL = "https://carterbeaudoin.net/CAR-TER"

#: Studio guide (vendored: ``carterkit studio guide``): verbs, push vs save, failures.
STUDIO_GUIDE = "carterkit/docs/STUDIO.md"

#: First CAR-TER release that answers the routed ``layout-save``/``save-layout`` with a
#: ``version`` and honours ``base`` (aif-y8nou.8). Older builds: install via apply-layout.
STUDIO_SAVE_MIN_APP = "2.1"
#: First release whose ``carter://import`` link reads the hosted-link ``exp`` (share/import QR).
IMPORT_QR_MIN_APP = "2.1"


class StudioError(Exception):
    """A Studio verb failed or could not be confirmed. See the Studio guide
    (``carterkit studio guide``). `reply` is the phone's reply, if any."""
    def __init__(self, message, reply=None):
        super().__init__(message)
        self.reply = reply


class StudioConflict(StudioError):
    """save with `base` while the file on the phone moved on. `version` is the
    phone's current version: read the layout, merge, retry with base=version."""
    def __init__(self, version, reply=None):
        super().__init__(f"save conflict: the phone's layout is now at version {version!r}; "
                         "get-layout, merge, retry with base=<that version>", reply)
        self.version = version


def needs_app_version(feature, minimum, app_version):
    """None when the phone's app (``app_version``, or None if unknown) can do
    ``feature``; else the one-line "needs CAR-TER >= X" message."""
    from .validate import _is_app_version, _version_newer
    if _is_app_version(app_version) and _version_newer(minimum, app_version):
        return f"{feature} needs CAR-TER >= {minimum} (this phone runs {app_version}); update the app"
    return None


class MissingCredentialError(CarterNotifyError, ValueError):
    """A hub credential is missing. One class for every such path (also a
    ``ValueError``, so older ``except ValueError`` callers keep working)."""
    def __init__(self, why=""):
        msg = ("needs a credential: on the phone open Hubs -> Add Hub, then pass it "
               f"to Hub(...) (see {DOCS_URL})")
        if why:
            msg = f"{msg} [{why}]"
        Exception.__init__(self, msg)
        self.status = 0
        self.detail = msg


#: interruption-levels the relay accepts; "critical" needs Apple approval and is
#: rejected server-side, so fail fast here with the same story.
_INTERRUPTION_LEVELS = ("passive", "active", "time-sensitive")


def _normalize_sender(sender):
    """Accept `"Monroe"`, `("Monroe", avatar_url)`, or `{"name": ..., "avatarURL"/
    "avatar_url"/"avatar": ...}` → the wire `{"name", "avatarURL"?}` dict."""
    if sender is None:
        return None
    out: dict
    if isinstance(sender, str):
        out = {"name": sender}
    elif isinstance(sender, (tuple, list)):
        parts = list(sender)
        if not parts or len(parts) > 2:
            raise ValueError("sender tuple must be (name,) or (name, avatar_url)")
        out = {"name": parts[0]}
        if len(parts) == 2 and parts[1]:
            out["avatarURL"] = parts[1]
    elif isinstance(sender, dict):
        out = {"name": sender.get("name")}
        avatar = sender.get("avatarURL") or sender.get("avatar_url") or sender.get("avatar")
        if avatar:
            out["avatarURL"] = avatar
    else:
        raise ValueError("sender must be a name, (name, avatar_url), or dict")
    name = out.get("name")
    if not name or len(name) > 64:
        raise ValueError("sender name must be non-empty and <= 64 chars")
    if len(out.get("avatarURL") or "") > 512:
        raise ValueError("sender avatar URL must be <= 512 chars")
    return out


def _normalize_actions(actions):
    """Preserve every iOS action option while retaining legacy shorthand forms."""
    if actions is None:
        return None, {}
    items = []
    if isinstance(actions, dict):
        for aid, spec in actions.items():
            if isinstance(spec, str):
                items.append({"id": aid, "title": spec})
            elif callable(spec):
                items.append({"id": aid, "title": aid, "callback": spec})
            elif isinstance(spec, (tuple, list)) and len(spec) == 2:
                items.append({"id": aid, "title": spec[0], "callback": spec[1]})
            elif isinstance(spec, dict):
                items.append({**spec, "id": aid, "title": spec.get("title") or spec.get("name") or aid})
            else:
                raise ValueError(f"action {aid!r}: expected title, callable, (title, fn), or dict")
    elif isinstance(actions, (list, tuple)):
        items = list(actions)
    else:
        raise ValueError("actions must be a dict or a list of dicts")
    if len(items) > 4:
        raise ValueError("at most 4 actions per notification")
    wire, callbacks, seen = [], {}, set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("wire-style actions need dicts with id and title")
        fn = item.get("func") or item.get("funct") or item.get("callback")
        action = notification_action(item.get("id"), item.get("title"), callback=fn,
            destructive=item.get("destructive", False), foreground=item.get("foreground", False),
            authentication_required=item.get("authentication_required", item.get("authenticationRequired", False)),
            text_input=item.get("text_input", item.get("textInput", False)),
            text_input_button_title=item.get("text_input_button_title", item.get("textInputButtonTitle")),
            text_input_placeholder=item.get("text_input_placeholder", item.get("textInputPlaceholder")),
            open=item.get("open"), link=item.get("link"))
        aid = action["id"]
        if aid in seen:
            raise ValueError("action ids must be unique")
        seen.add(aid)
        if "callback" in action:
            callbacks[aid] = action.pop("callback")
        wire.append(action)
    return wire, callbacks


#: Longest `expires_in` a notification's buttons may stay live in the inbox.
_MAX_EXPIRES_IN = 30 * 24 * 3600


def _with_routing(data, wire_actions, open=None, link=None, expires_in=None, now=None, layout_id=None):
    """Move T1 routing into `data` (the relay copies `data` keys to the payload top level and
    drops unknown fields on actions): `target` from `open=`/`link=`, `buttonTargets` from
    buttons that open something, `expiresAt` from `expires_in`. Every target is one link
    (a Target becomes a glance link, its layout defaulting to `layout_id`). Returns
    (data, actions)."""
    routing = {}
    target = target_wire(open, link, layout_id)
    if target is not None:
        routing["target"] = target
    button_targets = {}
    if wire_actions is not None:
        clean = []
        for action in wire_actions:
            action = dict(action)
            opens = action.pop("open", None)
            if opens is not None:
                button_targets[action["id"]] = target_wire(opens, layout_id=layout_id)
            clean.append(action)
        wire_actions = clean
    if button_targets:
        routing["buttonTargets"] = button_targets
    if expires_in is not None:
        if isinstance(expires_in, bool) or not isinstance(expires_in, (int, float)) \
                or not (0 < expires_in <= _MAX_EXPIRES_IN):
            raise ValueError(f"expires_in must be seconds in (0, {_MAX_EXPIRES_IN}]")
        routing["expiresAt"] = int((time.time() if now is None else now) + expires_in)
    if not routing:
        return data, wire_actions
    if data is not None and not isinstance(data, dict):
        raise ValueError("data must be a dict")
    clash = sorted(set(routing) & set(data or {}))
    if clash:
        raise ValueError(f"data already carries {clash}; use open=/link=/buttons/expires_in")
    return {**(data or {}), **routing}, wire_actions


def notify_http(validator_url, session_jwt, title, body, *, subtitle=None, channel=None,
                category=None, badge=None, sound="default", interruption=None,
                relevance=None, thread_id=None, image=None, sender=None, actions=None,
                notif_id=None, data=None, glance=None, silent=False, layout_id=None, timeout=10,
                open=None, link=None, buttons=None, expires_in=None, _send=None):
    """Send a one-shot push to every device on the account (POST /alerts/notify).

    Stdlib-only. `validator_url` is the Connect+ validator base URL; `session_jwt` is the
    owner session or an authorized Add Hub device token (the argument name is legacy).
    A local relay key or room membership token cannot authorize this endpoint. Returns the parsed
    `{"sent": N, "stale": M, "notifId"?: id}` response. Raises CarterNotifyError on an
    HTTP error or ValueError on an invalid field. `_send` is a test seam: a callable
    (url, headers, body_bytes) -> dict that bypasses the network.

    Personalization fields (all optional): `subtitle` (2nd alert line);
    `interruption` "passive" | "active" | "time-sensitive" ("critical" requires Apple
    approval and is rejected); `relevance` 0..1 orders stacked notifications;
    `thread_id` groups notifications (use one id per layout/conversation); `image` is an
    https URL the device downloads and attaches; `sender` renders the push as a
    Communication Notification "from" that persona — name + circular avatar (see
    `_normalize_sender` for accepted shapes); `actions` adds up to 4 buttons (wire-style
    list from `notification_action(...)`, including inline replies and authentication
    options — callback dispatch lives on
    `CarterClient.notify`, not here); `notif_id` is echoed back by button taps. `sound`
    is a sound file name bundled in the app, "default", or "none" (silent) — remote
    sound URLs are not a thing APNs supports.

    Where a tap opens (here they ride in `data`, unsealed; `CarterClient.notify` in a room
    seals them with the content): `open` is a
    `Target(control=..., tab=..., big=..., press=...)` for the body tap, `link` any link
    the app opens instead. `buttons` is `actions` by its other name; a button built with
    `Button(id, title, open=Target(...))` (or `link=`) opens that target rather than
    calling back. `expires_in` (seconds) is when the in-app inbox stops offering the
    buttons; a callback button replayed there arrives with `late: True` and `ageSeconds`.

    Ambient-surface fields:

    `glance` is a glance-refresh object (see `carterkit.ambient`) placed at the
    payload's top level; it updates the device's widgets and Control Center values.

    `silent=True` sends a BACKGROUND push instead of a user-visible one: no
    notification is shown, and `title`/`body` are ignored (pass empty strings).
    It needs `glance` or `data` to carry something.

    Delivery is best-effort: iOS may throttle background pushes and suppress them
    after force-quit. Visible alerts can refresh through the notification service
    extension, but neither presentation nor extension execution is guaranteed.
    `sent` counts APNs acceptance, not on-device application. `channel` and
    `layout_id` route taps; they do not limit the account's recipient devices."""
    from .ambient import _finite_number, _json_size
    _finite_number(timeout, "timeout")
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    if layout_id is not None and (not isinstance(layout_id, str) or not layout_id or len(layout_id.encode("utf-8")) > 128):
        raise ValueError("layout_id must be non-empty and <= 128 UTF-8 bytes")
    if silent:
        if not glance and not data:
            raise ValueError("a silent push needs glance= or data= to deliver "
                             "(it shows nothing, so title/body carry nothing)")
    else:
        if not title or len(title) > 256:
            raise ValueError("title must be non-empty and <= 256 chars")
        if not body or len(body) > 256:
            raise ValueError("body must be non-empty and <= 256 chars")
    if glance is not None and not isinstance(glance, dict):
        raise ValueError("glance must be a dict")
    if glance is not None:
        _json_size(glance, 2048, "glance")
    if subtitle is not None and len(subtitle) > 256:
        raise ValueError("subtitle must be <= 256 chars")
    if interruption is not None and interruption not in _INTERRUPTION_LEVELS:
        if interruption == "critical":
            raise ValueError('interruption "critical" requires Apple approval and is not enabled')
        raise ValueError(f"interruption must be one of {_INTERRUPTION_LEVELS}")
    if relevance is not None and not (0 <= relevance <= 1):
        raise ValueError("relevance must be within 0..1")
    if thread_id is not None and len(thread_id) > 128:
        raise ValueError("thread_id must be <= 128 chars")
    if image is not None and len(image) > 512:
        raise ValueError("image URL must be <= 512 chars")
    if notif_id is not None and len(notif_id) > 64:
        raise ValueError("notif_id must be <= 64 chars")
    sender = _normalize_sender(sender)
    if buttons is not None:
        if actions is not None:
            raise ValueError("pass actions= or buttons=, not both")
        actions = buttons
    wire_actions, callbacks = _normalize_actions(actions)
    if callbacks:
        raise ValueError("action callbacks need a mesh connection — use "
                         "CarterClient.notify(); notify_http sends buttons only")
    data, wire_actions = _with_routing(data, wire_actions, open=open, link=link, expires_in=expires_in,
                                       layout_id=layout_id)

    if silent:
        # A background push must carry NO alert/sound/badge — including any of
        # them makes APNs treat it as user-visible and the silence is lost. So a
        # silent request carries only what a background push can act on, and every
        # presentation field is deliberately dropped rather than sent and ignored.
        payload: dict = {"silent": True}
    else:
        payload = {"title": title, "body": body, "sound": sound}
        if subtitle is not None:
            payload["subtitle"] = subtitle
        if category is not None:
            payload["category"] = category
        if badge is not None:
            payload["badge"] = badge
        if interruption is not None:
            payload["interruption"] = interruption
        if relevance is not None:
            payload["relevance"] = relevance
        if thread_id is not None:
            payload["threadId"] = thread_id
        if image is not None:
            payload["imageURL"] = image
        if sender is not None:
            payload["sender"] = sender
        if wire_actions is not None:
            payload["actions"] = wire_actions
        if notif_id is not None:
            payload["notifId"] = notif_id
    # Carried by both routes: the client applies a glance block through one code
    # path whether it arrived silently or on an alert.
    if glance is not None:
        payload["glance"] = glance
    if channel is not None:
        payload["channel"] = channel
    if data is not None:
        payload["data"] = data
    if layout_id is not None:
        payload["layoutId"] = layout_id

    url = validator_url.rstrip("/") + "/alerts/notify"
    headers = {"Authorization": session_jwt, "Content-Type": "application/json",
               "User-Agent": "carterkit/python"}
    body_bytes = json.dumps(payload, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode()

    if _send is not None:
        return _send(url, headers, body_bytes)

    req = urllib.request.Request(url, data=body_bytes, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            result = json.loads(resp.read().decode())
            if not isinstance(result, dict):
                raise ValueError("notify endpoint returned a non-object JSON response")
            return result
    except urllib.error.HTTPError as e:
        raise CarterNotifyError(e.code, e.read().decode(errors="replace")) from None
    except (OSError, ValueError) as e:
        raise CarterNotifyError(0, str(e)) from None


class CarterDeviceRevoked(Exception):
    """Raised when an external device's refresh is denied (HTTP 403) — the owner revoked the
    device or their Connect+ lapsed. Terminal: the device should stop trying to reconnect."""


_LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


def check_validator_url(validator_url, *, allow_insecure=False) -> str:
    """The validator base URL a long-lived credential may be POSTed to. Must be
    ``https``; ``http`` is accepted only for loopback hosts and only when the caller
    passes ``allow_insecure=True``. Raises ValueError otherwise. A device.json pasted
    from a chat saying ``"validator": "http://10.0.0.9"`` must never receive the
    refresh secret in the clear."""
    if not isinstance(validator_url, str) or not validator_url:
        raise ValueError("validator URL must be a non-empty string")
    parts = urlsplit(validator_url)
    if parts.scheme == "https" and parts.hostname:
        return validator_url
    if parts.scheme == "http" and parts.hostname in _LOOPBACK_HOSTS and allow_insecure:
        return validator_url
    raise ValueError(
        f"validator URL must be https (got {parts.scheme or 'no scheme'}://{parts.hostname}); "
        f"plain http is allowed only for 127.0.0.1/localhost with allow_insecure_validator=True")


def device_refresh_http(validator_url, device_id, refresh_token, *, timeout=10,
                        allow_insecure=False, _send=None):
    """Re-mint an external device's short-lived relay token (POST /devices/sessions/refresh).

    Stdlib-only, mirroring `notify_http`. `validator_url` is the Connect+ validator base URL
    (https required — see `check_validator_url`); `device_id` + `refresh_token` are the
    long-lived credential handed to the device at mint time. Returns the parsed
    `{"deviceToken": ..., "expiresAt": ...}`. Raises CarterDeviceRevoked on HTTP 403
    (revoked / owner lapsed); other HTTP errors propagate so a caller can retry transient
    failures. `_send` is a test seam: (url, headers, body) -> dict."""
    check_validator_url(validator_url, allow_insecure=allow_insecure)
    url = validator_url.rstrip("/") + "/devices/sessions/refresh"
    headers = {"Content-Type": "application/json"}
    body_bytes = json.dumps({"deviceId": device_id, "refreshToken": refresh_token}).encode()

    def _do():
        if _send is not None:
            return _send(url, headers, body_bytes)
        req = urllib.request.Request(url, data=body_bytes, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())

    try:
        return _do()
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise CarterDeviceRevoked(e.read().decode(errors="replace")) from None
        raise CarterNotifyError(e.code, e.read().decode(errors="replace")) from None


#: The relay-only sender key (MeshSocket >= 0.4.1): set by the relay on routed payloads and
#: stripped from every payload it forwards, so only the relay can put it there. `_open` keeps
#: it from beside a sealed frame's ciphertext and drops a copy sealed inside.
RELAY_SENDER_KEY = "_relayFrom"

#: Frame key a hub stamps with its send time (epoch ms); the app's HubHealth reads it.
SENT_AT_KEY = "_sentAt"


def stamp_sent_at(frame):
    """Return `frame` with `_sentAt` (integer epoch ms, taken now) added. A copy: the
    caller's dict is untouched. A `_sentAt` the caller already set is kept as is."""
    if not isinstance(frame, dict) or SENT_AT_KEY in frame:
        return frame
    return {**frame, SENT_AT_KEY: int(time.time() * 1000)}

#: Frames the relay itself emits (or answers) in plaintext even inside an E2EE room.
#: Always passed through `_open` untouched, whatever `strict_e2ee` says.
_RELAY_CONTROL_TYPES = frozenset({
    "welcome", "server_client_list", "node_status", "roster", "error", "ack", "pong",
    "handshake", "status_request", "get_nodes", "ping", "identify",
})

#: Inbound dispatch defaults: at most this many handlers run concurrently, and each
#: msg_type is admitted at most `DEFAULT_RATE_PER_TYPE` frames per second (burst = 2x).
DEFAULT_MAX_INFLIGHT = 32
DEFAULT_RATE_PER_TYPE = 20.0


class _TokenBucket:
    __slots__ = ("rate", "burst", "tokens", "last")

    def __init__(self, rate, burst):
        self.rate, self.burst, self.tokens, self.last = rate, burst, burst, time.monotonic()

    def take(self) -> bool:
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.last) * self.rate)
        self.last = now
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False


#: Response keys the validator may use for a rotated refresh secret. Both are accepted
#: until the relay pins one (see docs/security-audit-2026-09-22/progress-relay.md).
_ROTATED_REFRESH_KEYS = ("refreshToken", "refresh_token")


def rotated_refresh_secret(response):
    """The new refresh secret in a `/devices/sessions/refresh` response, or None."""
    if not isinstance(response, dict):
        return None
    for key in _ROTATED_REFRESH_KEYS:
        v = response.get(key)
        if isinstance(v, str) and v:
            return v
    return None


def persist_refresh_secret(path, secret):
    """Rewrite the device.json at `path` with the rotated `refresh` secret: read, replace
    only that key, write to a temp file in the same directory with mode 0600, then
    `os.replace` so a crash never leaves a truncated credential. Raises OSError or
    ValueError (not a JSON object / not a device credential)."""
    with open(path) as f:
        doc = json.load(f)
    if not isinstance(doc, dict) or not ("did" in doc or "refresh" in doc):
        raise ValueError("not an Add-Device credential file")
    doc["refresh"] = secret
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".device-", suffix=".json.tmp", dir=directory)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(doc, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


#: Command dedupe defaults. The TTL sits above the app's 300 s outbox window so a
#: queued command drained after a reconnect still hits the seen-set.
CMD_DEDUPE_MAX = 1024
CMD_DEDUPE_TTL = 900.0


def cmd_dedupe_path_for(credential_path):
    """`<dir>/.<basename>.cmd-seen.json` beside a credential file, or None."""
    if not credential_path:
        return None
    path = os.path.abspath(os.fspath(credential_path))
    return os.path.join(os.path.dirname(path), "." + os.path.basename(path) + ".cmd-seen.json")


class CommandDedupe:
    """Seen-set of `_cmd` ids a hub has already run, so relay re-delivery, outbox
    drains and post-restart replays never run a phone command twice.

    A bounded LRU (`max_entries`, oldest evicted) of `{cmd_id: (ts, ok)}` where `ok`
    is the outcome that was acked (True/False) or None when acks are off. Entries
    older than `ttl` seconds are forgotten. `clock` is injectable (wall-clock seconds,
    so persisted timestamps survive a restart). With a `path`, every `record` rewrites
    the JSON file atomically at mode 0600; a missing path or any IO error leaves it
    memory-only (logged once) — never raises into dispatch."""

    _MISSING = object()

    def __init__(self, path=None, *, max_entries=CMD_DEDUPE_MAX, ttl=CMD_DEDUPE_TTL,
                 clock=time.time):
        self.path = os.fspath(path) if path else None
        self.max_entries = max(1, int(max_entries))
        self.ttl = float(ttl)
        self._clock = clock
        self._seen = OrderedDict()
        self._inflight = set()
        self._warned = False

    def _expire(self, now):
        cutoff = now - self.ttl
        for cmd_id in [k for k, (ts, _ok) in self._seen.items() if ts < cutoff]:
            del self._seen[cmd_id]

    def lookup(self, cmd_id):
        """The stored outcome (True/False/None) for a seen id, else `CommandDedupe._MISSING`."""
        now = self._clock()
        entry = self._seen.get(cmd_id)
        if entry is None:
            return self._MISSING
        if entry[0] < now - self.ttl:
            del self._seen[cmd_id]
            return self._MISSING
        self._seen.move_to_end(cmd_id)
        return entry[1]

    def seen(self, cmd_id):
        return self.lookup(cmd_id) is not self._MISSING

    def begin(self, cmd_id):
        """Mark `cmd_id` in flight. False when it already is (a concurrent duplicate)."""
        if cmd_id in self._inflight:
            return False
        self._inflight.add(cmd_id)
        return True

    def end(self, cmd_id):
        self._inflight.discard(cmd_id)

    def record(self, cmd_id, ok):
        now = self._clock()
        self._seen[cmd_id] = (now, ok)
        self._seen.move_to_end(cmd_id)
        self._expire(now)
        while len(self._seen) > self.max_entries:
            self._seen.popitem(last=False)
        self.save()

    def _warn(self, what, exc):
        if not self._warned:
            self._warned = True
            log.warning("command dedupe: cannot %s %s (%s); running memory-only",
                        what, self.path, exc)

    def load(self):
        """Read the persisted seen-set, dropping expired and malformed entries."""
        if not self.path:
            return
        try:
            with open(self.path) as f:
                doc = json.load(f)
        except FileNotFoundError:
            return
        except (OSError, ValueError) as exc:
            self._warn("read", exc)
            return
        entries = doc.get("seen") if isinstance(doc, dict) else None
        if not isinstance(entries, list):
            return
        cutoff = self._clock() - self.ttl
        rows = []
        for row in entries:
            if (isinstance(row, list) and len(row) == 3 and isinstance(row[0], str)
                    and isinstance(row[1], (int, float)) and row[2] in (True, False, None)
                    and row[1] >= cutoff):
                rows.append(row)
        rows.sort(key=lambda r: r[1])
        for cmd_id, ts, ok in rows[-self.max_entries:]:
            self._seen[cmd_id] = (float(ts), ok)

    def save(self):
        """Atomically rewrite the file at 0600. Errors switch to memory-only."""
        if not self.path:
            return
        doc = {"v": 1, "seen": [[k, ts, ok] for k, (ts, ok) in self._seen.items()]}
        tmp = None
        try:
            directory = os.path.dirname(os.path.abspath(self.path)) or "."
            fd, tmp = tempfile.mkstemp(prefix=".cmd-seen-", suffix=".json.tmp", dir=directory)
            with os.fdopen(fd, "w") as f:
                json.dump(doc, f)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
        except OSError as exc:
            if tmp is not None:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
            self._warn("write", exc)
            self.path = None


class CarterClient:
    def __init__(self, gateway_url, token, channel, role="device", name="hub", e2ee_key=None,
                 validator_url=None, session_jwt=None, room=False,
                 device_id=None, refresh_token=None, refresh_interval=2400,
                 can_route=False, can_monitor=False, *, strict_e2ee=True,
                 allow_insecure_validator=False, max_inflight=DEFAULT_MAX_INFLIGHT,
                 rate_per_type=DEFAULT_RATE_PER_TYPE, credential_path=None,
                 cmd_dedupe_path=None, cmd_dedupe_ttl=CMD_DEDUPE_TTL,
                 cmd_dedupe_max=CMD_DEDUPE_MAX, cmd_dedupe_clock=time.time):
        """`strict_e2ee=True` (default) drops every non-envelope frame from a peer while
        an E2EE session exists; `False` passes them through with one warning per
        msg_type (debugging aid only). `allow_insecure_validator` permits an http:// validator on loopback
        only. `max_inflight` bounds concurrent inbound handler runs; `rate_per_type` is
        a per-msg_type admission rate (frames/s, 0 disables) — excess frames are dropped
        and counted in `dropped`. `credential_path` is the device.json this credential
        came from: when the validator rotates the refresh secret, the file is rewritten
        (atomically, 0600) so the next start uses the new one.

        `_cmd`-stamped command broadcasts are deduplicated (see `CommandDedupe`): the
        seen-set persists to `cmd_dedupe_path`, by default
        `<dir>/.<credential>.cmd-seen.json` beside `credential_path`, so a restarted
        hub never re-runs a replayed command. With neither path it is memory-only."""
        if MeshSocket is None:
            raise ImportError("MeshSocket is unavailable; run `pip install meshsocket`. "
                              "(notify_http does not need it.)")
        if validator_url is not None:
            check_validator_url(validator_url, allow_insecure=allow_insecure_validator)
        self._allow_insecure_validator = allow_insecure_validator
        # can_route lets this client SEND routed requests (route_msg); can_monitor
        # unlocks get_nodes roster reads. Both off by default — a plain data hub
        # needs neither; Hub turns them on to resolve and push to devices.
        self._sock = MeshSocket(url=gateway_url, name=name, auth_token=token,
                                channel=channel, role=role, can_broadcast=True,
                                can_route=can_route, can_monitor=can_monitor)
        self.name = name
        self._can_route = bool(can_route)
        self._can_monitor = bool(can_monitor)
        #: The mesh channel — also the default tap-routing key notify() stamps on
        #: pushes, so tapping one opens the pinned layout for this connection.
        self.channel = channel
        # `room=True` matches the app's `mode: room`: a symmetric group cipher so the hub
        # shares an encrypted room with several members. Otherwise the directional 1:1 cipher.
        if e2ee_key:
            from .e2ee import decode_key_b64
            secret = decode_key_b64(e2ee_key)          # strict base64, exactly 32 bytes
            ctx = {"channel": channel, "sender": name}
            session_cls = E2EESession
            if session_cls is None:      # pragma: no cover - crypto stack missing
                raise ImportError("e2ee_key needs the crypto stack; run `pip install meshsocket`.")
            self._session = (session_cls.group(secret, **ctx) if room
                             else session_cls(secret, is_device_side=(role in ("device", "hub")), **ctx))
        else:
            self._session = None
        self.strict_e2ee = strict_e2ee
        #: Inbound frames refused before any handler ran, by reason.
        self.dropped = {"plaintext": 0, "e2ee_open": 0, "rate": 0}
        self._warned_plaintext = set()
        self._inflight = asyncio.Semaphore(max(1, int(max_inflight)))
        self._rate_per_type = float(rate_per_type or 0)
        self._buckets = {}
        self._last_rate_warning = 0.0
        # Connect+ validator credentials for notify(); distinct from the mesh auth token.
        self._validator_url = validator_url
        self._session_jwt = session_jwt
        # External-device self-refresh: a headless device provisioned via POST /devices holds
        # a long-lived refresh secret and re-mints its short-lived relay token before expiry,
        # updating the socket's auth_token so any reconnect uses the fresh one. Revocation
        # (HTTP 403) surfaces as `revoked = True` and tears the socket down.
        self._device_id = device_id
        self._refresh_token = refresh_token
        self._credential_path = credential_path
        self._refresh_interval = refresh_interval
        self._refresh_task = None
        self.revoked = False
        # Control-state authority (matches the app's Phase 2): when enabled, this hub answers
        # a replica's control_sync_request with a snapshot of set_control_state() values.
        self._control_state = {}
        self._state_version = 0
        # Boot epoch (matches the app's T3): minted once per process and stamped on every
        # snapshot + hello, so replicas order `v` per epoch and a restarted hub (new epoch,
        # `v` back at 1) is not dropped as stale.
        self._state_epoch = uuid.uuid4().hex
        self._is_state_authority = False
        self._hello_installed = False
        self._broadcast_handler = None
        self._broadcast_registered = False
        self._join_handler = None
        self._join_hooks: list = []      # kit-owned (hub surfaces); survive on_sync_request()
        self._ack_commands = False
        # `_cmd` seen-set: never run the same phone command twice (relay re-delivery,
        # outbox drains, replays after a hub restart). Active with or without acks.
        self._cmd_dedupe = CommandDedupe(
            cmd_dedupe_path or cmd_dedupe_path_for(credential_path),
            max_entries=cmd_dedupe_max, ttl=cmd_dedupe_ttl, clock=cmd_dedupe_clock)
        self._cmd_dedupe.load()
        # Notification action-button plumbing: per-send callbacks keyed by
        # (notifId, actionId), plus an optional catch-all. Fed by the app's flat
        # `notif_action` broadcast when a user taps a button on a push.
        self._handlers = {}
        self._notif_callbacks = {}
        self._notif_action_handler = None

    def _open(self, payload):
        """Decrypt an inbound payload. Returns None when the frame must be DROPPED: a
        sealed frame that fails to open (bad tag, replay, stale, malformed) never
        reaches a handler; a plaintext frame in an E2EE session is dropped under
        `strict_e2ee` and passed through (with a one-time warning per msg_type)
        otherwise. Relay control frames are always passed through. Never raises."""
        if not self._session:
            return payload
        if isinstance(payload, dict) and E2EESession is not None and E2EESession.is_envelope(payload):
            try:
                data = self._session.open(payload)
            except ValueError as exc:
                self.dropped["e2ee_open"] += 1
                log.warning("dropped undecryptable frame: %s", exc)
                return None
            if isinstance(data, dict):
                # Reply addressing: MeshSocket >= 0.4.0 relays stamp a ROUTED frame's outer
                # `_from` with the sender's relay name; on a broadcast it is whatever the peer
                # wrote there (acks match it). Prefer it for `to`, never as proof of who sent.
                if isinstance(payload.get("_from"), str):
                    data["_from"] = payload["_from"]
                # Who sent it: the relay-only key (MeshSocket >= 0.4.1) beside the ciphertext. The
                # relay sets it on routed frames and strips a peer's copy from everything it
                # forwards; a copy sealed inside is the peer's own claim and is dropped.
                relay_from = payload.get(RELAY_SENDER_KEY)
                if isinstance(relay_from, str):
                    data[RELAY_SENDER_KEY] = relay_from
                else:
                    data.pop(RELAY_SENDER_KEY, None)
            return data
        if isinstance(payload, dict) and payload.get("type") in _RELAY_CONTROL_TYPES:
            return payload
        mt = payload.get("msg_type") if isinstance(payload, dict) else None
        if self.strict_e2ee:
            self.dropped["plaintext"] += 1
            if mt not in self._warned_plaintext:
                self._warned_plaintext.add(mt)
                log.warning("dropped plaintext frame (msg_type=%r) in an E2EE session "
                            "(strict_e2ee=True)", mt)
            return None
        if mt not in self._warned_plaintext:
            self._warned_plaintext.add(mt)
            log.warning("plaintext frame (msg_type=%r) accepted in an E2EE session "
                        "because strict_e2ee=False — this peer is not sealing; fix the "
                        "peer rather than relying on this", mt)
        return payload

    def _admit(self, data) -> bool:
        """Per-msg_type token bucket. False means drop (counted, warning rate-limited)."""
        if self._rate_per_type <= 0 or not isinstance(data, dict):
            return True
        mt = data.get("msg_type")
        bucket = self._buckets.get(mt)
        if bucket is None:
            if len(self._buckets) >= 1024:          # bounded: a peer inventing msg_types
                self._buckets.clear()
            bucket = self._buckets[mt] = _TokenBucket(self._rate_per_type, self._rate_per_type * 2)
        if bucket.take():
            return True
        self.dropped["rate"] += 1
        now = time.monotonic()
        if now - self._last_rate_warning > 5.0:
            self._last_rate_warning = now
            log.warning("inbound rate limit: dropping msg_type=%r (%d dropped so far)",
                        mt, self.dropped["rate"])
        return False

    def _seal(self, data):
        return self._session.seal(data) if (self._session and data is not None) else data

    def on(self, msg_type, handler):
        """Register a command handler. handler(data: dict) gets DECRYPTED data and may return a
        dict reply (auto-encrypted). Sync or async handlers are supported."""
        self._handlers[msg_type] = handler

        async def wrapper(payload):
            data = self._open(payload)
            if data is None or not self._admit(data):
                return None
            return await self._run_handler(handler, data, True)
        self._sock.on(msg_type, wrapper)

    async def _run_handler(self, handler, data, sealed):
        async with self._inflight:
            result = handler(data)
            if asyncio.iscoroutine(result):
                result = await result
        if result is None:
            return None
        if sealed:
            if isinstance(result, dict) and isinstance(result.get("data"), (bytes, bytearray)):
                result = dict(result, data=base64.b64encode(bytes(result["data"])).decode())
            return self._seal(result)
        return result

    async def dispatch_request(self, msg_type, payload, ctx, *, sealed=True):
        """Run the handler registered with `on(msg_type)` for a request that did not arrive
        over MeshSocket (the direct link). `ctx` (e.g. `_relayFrom`, `_from`) is merged into the
        payload. `sealed=False` skips open/seal and the per-type bucket but keeps the in-flight
        cap. Returns the handler's reply, or None when there is no handler/reply."""
        handler = self._handlers.get(msg_type)
        if handler is None:
            return None
        data = dict(payload) if isinstance(payload, dict) else {}
        data.update(ctx or {})
        if sealed and not self._admit(data):
            return None
        return await self._run_handler(handler, data, sealed)

    def on_broadcast(self, handler):
        """Register a handler for relayed broadcasts. handler(data: dict) gets DECRYPTED data."""
        self._broadcast_handler = handler
        self._ensure_broadcast_listener()

    def _ensure_broadcast_listener(self):
        """Arm the single 'broadcast' socket listener (one handler per event) that dispatches
        to the control-state responder and then the user's on_broadcast handler."""
        if self._broadcast_registered:
            return
        self._broadcast_registered = True

        async def wrapper(payload):
            data = self._open(payload)
            if data is None or not self._admit(data):
                return None
            async with self._inflight:
                await self._dispatch_broadcast(data)
            return None
        self._sock.on("broadcast", wrapper)

    #: Broadcast msg_types that are protocol plane, not app data — consumed by
    #: _dispatch_broadcast and never handed to on_broadcast handlers. command_ack
    #: is app-directed (a hub's reply to a phone), so hubs must not see each
    #: other's acks as data. control_authority_hello is a peer authority announcing
    #: its boot epoch — replicas (the app) act on it; hubs just swallow it.
    _PROTOCOL_BROADCASTS = ("control_sync_request", "control_snapshot", "command_ack",
                            "control_authority_hello")

    async def _dispatch_broadcast(self, data):
        # A phone publishing with `batchPublishers: true` sends one `sensor_batch`
        # frame per tick; every element of `readings` is a complete `sensor` frame,
        # so hubs see exactly what they'd see unbatched.
        if isinstance(data, dict) and data.get("msg_type") == "sensor_batch":
            for reading in data.get("readings") or []:
                if isinstance(reading, dict):
                    await self._dispatch_broadcast(reading)
            return
        # Notification action taps (the app's flat `notif_action` frame) are kit
        # plane, like protocol frames: dispatched to the per-send callback
        # registered by notify(actions=...) and the on_notif_action catch-all,
        # never to on_broadcast handlers.
        if isinstance(data, dict) and data.get("msg_type") == "notif_action":
            fn = self._notif_callbacks.get((data.get("notifId"), data.get("actionId")))
            for handler in (fn, self._notif_action_handler):
                if handler is not None:
                    result = handler(data)
                    if asyncio.iscoroutine(result):
                        await result
            return
        # Protocol frames are consumed here so they never reach the user's
        # on_broadcast handler. A sync request is answered by an authority AND
        # surfaced via on_sync_request (the join signal); snapshots/acks are for
        # replicas (the app), not for us.
        if isinstance(data, dict) and data.get("msg_type") in self._PROTOCOL_BROADCASTS:
            if data.get("msg_type") == "control_sync_request":
                for hook in list(self._join_hooks):
                    try:
                        result = hook(data)
                        if asyncio.iscoroutine(result):
                            await result
                    except Exception:
                        log.warning("join hook failed", exc_info=True)
                if self._is_state_authority:
                    await self._answer_control_sync(data)
                if self._join_handler is not None:
                    result = self._join_handler(data)
                    if asyncio.iscoroutine(result):
                        await result
            return
        if self._broadcast_handler is None:
            return
        # Ack'd-command layer (the app's layout `state.acks`): a `_cmd`-stamped frame
        # is acknowledged only when the handler REPORTS it handled it (returns True) —
        # a hub whose demux matched nothing must stay silent so the app times out and
        # reverts (and so another hub on the channel can be the one that answers).
        # ok:false on a raised exception, which still propagates unchanged.
        #
        # Dedupe (acks on or off): a `_cmd` already run is never run again — relay
        # re-delivery, outbox drains and replays after a restart skip the handler and,
        # with acks on, get the first run's ack re-sent. A duplicate that arrives while
        # the first run is still awaiting is dropped silently. With acks on only a
        # handled (True) or raised run is recorded, so an unhandled command stays free
        # for another hub; with acks off every dispatched `_cmd` is recorded (ok=None).
        raw_cmd = data.get("_cmd") if isinstance(data, dict) else None
        ack_id = raw_cmd if self._ack_commands else None
        dedupe = self._cmd_dedupe if (isinstance(raw_cmd, str) and raw_cmd) else None
        if dedupe is not None:
            stored = dedupe.lookup(raw_cmd)
            if stored is not CommandDedupe._MISSING:
                if ack_id is not None and stored is not None:
                    await self.broadcast("command_ack", {
                        "cmd_id": raw_cmd, "to": data.get("_from"), "ok": stored})
                return
            if not dedupe.begin(raw_cmd):
                return
        try:
            try:
                result = self._broadcast_handler(data)
                if asyncio.iscoroutine(result):
                    result = await result
            except Exception:
                if dedupe is not None:
                    dedupe.record(raw_cmd, False if self._ack_commands else None)
                if ack_id is not None:
                    await self.broadcast("command_ack", {
                        "cmd_id": ack_id, "to": data.get("_from"), "ok": False})
                raise
            if dedupe is not None and (result is True or not self._ack_commands):
                dedupe.record(raw_cmd, True if self._ack_commands else None)
            if ack_id is not None and result is True:
                await self.broadcast("command_ack", {
                    "cmd_id": ack_id, "to": data.get("_from"), "ok": True})
        finally:
            if dedupe is not None:
                dedupe.end(raw_cmd)

    def on_sync_request(self, handler):
        """Register the deterministic "a replica just joined / came back" signal: the
        app broadcasts `control_sync_request` when a layout with synced or dynamic
        content loads AND on every reconnect. handler(data: dict) gets the decrypted
        frame (`{from, dynamic?: [...]}` — `dynamic` lists the layout's dynamic slot
        events); sync or async. Use it to re-push dynamic decks and any full-state
        snapshot a late joiner needs. (Distinct from LocalRelay.on_join, which is the
        relay-auth join of a socket, not a layout replica asking for state.)"""
        self._join_handler = handler
        self._ensure_broadcast_listener()

    def enable_command_acks(self):
        """Acknowledge `_cmd`-stamped command broadcasts (the app's opt-in ack'd
        commands, layout `state.acks: true`) with `command_ack {cmd_id, to, ok}`.
        The on_broadcast handler must return True for frames it actually handled —
        only those are acked ok:true; a raised exception acks ok:false; anything
        else gets NO ack, so the app's pending control times out and reverts (and a
        different hub on the channel may be the one that answers). Frames without
        `_cmd` are untouched, so servers stay compatible with plain layouts.

        Duplicates are deduplicated whether or not acks are on (see `CommandDedupe`):
        a `_cmd` already handled never re-runs the handler, and its first ack (ok
        true/false) is re-sent to `_from`, so a re-delivered command settles the
        phone's pending control the same way. Unhandled commands are not recorded.
        A concurrent duplicate that arrives while the first run awaits gets no ack."""
        self._ack_commands = True
        self._ensure_broadcast_listener()

    def set_control_state(self, control_id, value):
        """Record the authoritative current value of a control so the hub can answer a
        replica's control_sync_request. Call this alongside your normal broadcast of the
        value — it only updates the snapshot served to late joiners / reconnecting devices."""
        self._control_state[control_id] = value

    def enable_state_authority(self):
        """Declare this hub the source of truth for control state. It will answer replicas'
        control_sync_request broadcasts with a control_snapshot of set_control_state()
        values — the hub side of the app's Phase 2 designated-authority sync.

        It also announces its boot epoch with a sealed ``control_authority_hello
        {epoch, from}`` broadcast on connect and after every reconnect, so phones that
        never disconnected re-request state from a restarted hub within a second."""
        self._is_state_authority = True
        self._ensure_broadcast_listener()
        self._install_authority_hello()

    def _install_authority_hello(self):
        if self._hello_installed:
            return
        self._hello_installed = True
        sock = self._sock
        previous = getattr(sock, "on_reconnect_callback", None)

        async def on_reconnect():
            # Chain whatever callback was there before (sync or async), then say hello.
            if previous is not None:
                result = previous()
                if inspect.isawaitable(result):
                    await result
            await self._send_authority_hello()

        sock.on_reconnect_callback = on_reconnect
        # Already connected (authority enabled late): the reconnect hook won't fire
        # until the next reconnect, so announce once now.
        event = getattr(sock, "_connected_event", None)
        if event is not None and event.is_set():
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is not None:
                self._hello_task = loop.create_task(self._send_authority_hello())

    async def _send_authority_hello(self):
        if not self._is_state_authority:
            return
        sender = getattr(self._sock, "name", None) or self.name
        await self.broadcast("control_authority_hello",
                             {"epoch": self._state_epoch, "from": sender})

    async def _answer_control_sync(self, data):
        to = data.get("from")
        if not to or not self._control_state:
            return
        self._state_version += 1
        await self.broadcast("control_snapshot",
                             {"to": to, "v": self._state_version, "epoch": self._state_epoch,
                              "controls": dict(self._control_state)})

    async def broadcast(self, msg_type, data):
        await self.broadcast_frame({**data, "msg_type": msg_type})

    async def broadcast_frame(self, frame):
        """Broadcast a pre-assembled payload verbatim (no msg_type is forced on it) —
        the escape hatch for frames whose shape a control's sync filter dictates.
        Stamps `_sentAt` (see :func:`stamp_sent_at`) unless the caller supplied one."""
        await self._sock.send("broadcast_request", self._seal(stamp_sent_at(frame)))

    async def chat(self, text, *, name="Server", role="device", channel=None, msg_id=None, **extra):
        """Send a channel chat message a chat control will display, as a bubble from `name`.

        Builds the exact shape the app requires — a unique `id`, a `sender.name`, an
        ISO-8601 `timestamp`, and the `chat_message` type — which is easy to get subtly
        wrong by hand (a missing `id` is silently dropped). Extra keys pass through
        (e.g. `_from=` to tag your own echo). Returns the message id."""
        mid = msg_id or uuid.uuid4().hex
        payload = {
            "id": mid,
            "text": text,
            "sender": {"name": name, "role": role},
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        if channel is not None:
            payload["channel"] = channel
        payload.update(extra)
        await self.broadcast("chat_message", payload)
        return mid

    async def request(self, command, data, timeout=5.0):
        reply = await self._sock.request(command, self._seal(data), timeout=timeout)
        return self._open(reply) if reply is not None else None

    def on_notif_action(self, handler):
        """Catch-all for notification button taps: handler(data) gets the flat
        `notif_action` frame with notifId, actionId, optional threadId and userText.
        A button pressed later from the app's inbox carries `late: True` and
        `ageSeconds` (since the notification arrived); decide whether it still applies.
        The handler can be used as a decorator and should be restored at startup.
        Per-send callbacks passed via notify(actions=...) fire first."""
        self._notif_action_handler = handler
        self._ensure_broadcast_listener()
        return handler

    async def notify(self, title, body, *, subtitle=None, channel=None, category=None,
                     badge=None, sound="default", interruption=None, criticality=None,
                     relevance=None, thread_id=None, image=None, sender=None,
                     actions=None, notif_id=None, data=None, glance=None, silent=False,
                     encrypt=None, placeholder_title="", placeholder_body="New notification",
                     layout_id=None, timeout=10, open=None, link=None, buttons=None,
                     expires_in=None):
        """Send a one-shot push to every device on the account. Requires `validator_url`
        and either an owner `session_jwt` or Add Hub device credentials. Device
        authorization follows the socket's renewed token. Returns
        `{"sent": N, "stale": M, "notifId"?: id}`.

        On top of `notify_http`'s fields this adds the mesh-connected conveniences:

        - `channel` defaults to this client's mesh channel, so tapping the push opens
          the pinned layout for this connection.
        - `actions` may carry callbacks — `{"ack": ("Acknowledge", fn)}` or
          `{"ack": {"name": "Acknowledge", "func": fn}}`; when the user taps the
          button, the app broadcasts `notif_action` on the channel and the callback
          fires with the flat frame (inline replies include `userText`). iOS may
          queue actions for retry; delivery and execution are best-effort. The hub
          must be listening. A `notif_id` is minted per send to key the dispatch.
          Callbacks live in memory; register `on_notif_action` at startup for a
          stable handler that can also handle responses to earlier notifications.
        - `sender` (persona) defaults `thread_id` to the sender's name so avatar
          grouping and thread grouping agree.
        - `criticality` is an alias for `interruption`.
        - `open=Target(control="scan", big=True)` (or `link=`) is where a tap opens;
          `buttons=[Button("label", "Shower", open=Target(control="label-shower",
          press=True))]` opens a target from one button; `expires_in` dims the
          buttons in the app's inbox after that many seconds. A callback replayed
          from the inbox arrives with `late: True` and `ageSeconds`. See `notify_http`.
        - E2EE: in a room (`room=True` + e2ee_key) the content fields — title, body,
          subtitle, image, sender — and the routing (`open`/`link`, button targets,
          `expires_in`) are sealed into the `enc` envelope the app's push extension
          decrypts on-device; APNs and the relay carry only
          `placeholder_title`/`placeholder_body`. That is the default in a room
          (`encrypt=None`); pass `encrypt=False` to send in the clear, `encrypt=True`
          to fail loudly when no room cipher is available. Delivery hints
          (interruption/relevance/thread/sound/badge/channel/actions) always ride in
          the clear.
        - `glance` refreshes the device's widgets and Control Center values, and
          `silent=True` delivers it as a background push instead of a visible one.
          Both routes are best-effort; silent pushes can be suppressed after
          force-quit. E2EE never
          seals `glance` — it is surface values, not message content, and the
          extension applies it before the decrypt step."""
        authorization = self._ambient_authorization()
        if interruption is None:
            interruption = criticality
        if channel is None:
            channel = self.channel
        sender = _normalize_sender(sender)
        if sender is not None and thread_id is None:
            thread_id = sender["name"]
        if buttons is not None:
            if actions is not None:
                raise ValueError("pass actions= or buttons=, not both")
            actions = buttons
        wire_actions, callbacks = _normalize_actions(actions)
        # Register before sending so an immediate reply cannot race registration.
        # Restore any previous callbacks if validation or the HTTP request fails.
        if callbacks and silent:
            raise ValueError("silent pushes cannot carry action callbacks")
        if callbacks and notif_id is None:
            notif_id = "n" + uuid.uuid4().hex[:16]

        can_seal = self._session is not None and getattr(self._session, "is_group", False)
        if encrypt is None:
            encrypt = can_seal
        elif encrypt and not can_seal:
            raise CarterNotifyError(0, "encrypted notifications need a room cipher "
                                       "(e2ee_key + room=True) — the push extension "
                                       "only opens the group construction")
        if encrypt:
            sealed = {"title": title, "body": body}
            if subtitle is not None:
                sealed["subtitle"] = subtitle
            if image is not None:
                sealed["imageURL"] = image
            if sender is not None:
                sealed["sender"] = sender
            # T1 routing (open=, link=, button targets, expires_in) is sealed with the
            # content, so a replayed envelope can't be given a new target; the app reads
            # routing only from inside a seal (aif-8j4xt.2).
            routing, wire_actions = _with_routing(None, wire_actions, open=open, link=link,
                                                  expires_in=expires_in, layout_id=layout_id)
            if routing:
                clash = sorted(set(routing) & set(data or {}))
                if clash:
                    raise ValueError(f"data already carries {clash}; use open=/link=/buttons/expires_in")
                sealed.update(routing)
            open = link = expires_in = None
            data = dict(data or {})
            # Notification content rides APNs, not the mesh: no freshness/replay stamps.
            seal_session = self._session
            if seal_session is None:
                raise CarterNotifyError(0, "encrypted notifications need a room cipher "
                                           "(e2ee_key + room=True)")
            data["enc"] = seal_session.seal(sealed, stamp=False)
            title, body = placeholder_title or "CAR-TER", placeholder_body
            subtitle = image = sender = None

        keys = {(notif_id, aid): fn for aid, fn in callbacks.items()}
        previous = {key: self._notif_callbacks[key] for key in keys if key in self._notif_callbacks}
        self._notif_callbacks.update(keys)
        if callbacks:
            self._ensure_broadcast_listener()
        try:
            return await asyncio.to_thread(
                notify_http, self._validator_url, authorization, title, body,
                subtitle=subtitle, channel=channel, category=category, badge=badge,
                sound=sound, interruption=interruption, relevance=relevance,
                thread_id=thread_id, image=image, sender=sender, actions=wire_actions,
                notif_id=notif_id, data=data, glance=glance, silent=silent,
                layout_id=layout_id, timeout=timeout, open=open, link=link,
                expires_in=expires_in)
        except BaseException:
            for key, fn in keys.items():
                if self._notif_callbacks.get(key) is fn:
                    self._notif_callbacks.pop(key, None)
                    if key in previous:
                        self._notif_callbacks[key] = previous[key]
            raise

    def _ambient_authorization(self):
        """Owner session or the current, refreshable Add Hub credential."""
        if self.revoked:
            raise CarterNotifyError(0, "this hub credential has been revoked")
        token = self._session_jwt
        if not token and self._device_id and self._refresh_token:
            token = self._sock.auth_token
        if not self._validator_url or not token:
            raise MissingCredentialError(
                "ambient APIs need validator_url and session_jwt or an Add Hub "
                "device credential; a local relay key is not sufficient")
        return token

    async def push_live_activity(self, *, layout_id, event, content_state, **options):
        """Async ActivityKit connector using this hub's current authorization."""
        from .ambient import live_activity_push
        token = self._ambient_authorization()
        return await asyncio.to_thread(live_activity_push, self._validator_url, token,
            layout_id=layout_id, event=event, content_state=content_state, **options)

    async def _ambient_call(self, request, **kwargs):
        """Run one `carterkit.ambient` request builder off the event loop with this
        client's current authorization — the same credential resolution
        `push_live_activity` uses, so a renewed Add Hub device token is picked up on
        every call rather than captured once at construction."""
        token = self._ambient_authorization()
        return await asyncio.to_thread(request, self._validator_url, token, **kwargs)

    async def refresh_glance(self, *, layout_id, values=None, controls=None, **options):
        """Request a silent widget/control refresh. iOS may delay or suppress it.

        Use ``notify(glance=glance_update(...))`` to attach data to a visible alert.
        This is explicit; ``push()`` never spends a push budget automatically.
        """
        from .ambient import glance_update
        update = glance_update(layout_id=layout_id, values=values, controls=controls, **options)
        return await self.notify("", "", layout_id=layout_id, glance=update, silent=True, encrypt=False)


    async def refresh_device_token(self):
        """Re-mint this device's relay token from its refresh secret and apply it to the
        socket, so any reconnect uses the fresh token. Returns the parsed response. Raises
        CarterDeviceRevoked if the device was revoked or the owner's Connect+ lapsed."""
        if not (self._validator_url and self._device_id and self._refresh_token):
            raise CarterNotifyError(0, "refresh_device_token() needs validator_url, device_id, "
                                       "and refresh_token on the CarterClient constructor")
        res = await asyncio.to_thread(device_refresh_http, self._validator_url,
                                      self._device_id, self._refresh_token,
                                      allow_insecure=self._allow_insecure_validator)
        token = res.get("deviceToken") if isinstance(res, dict) else None
        if token:
            self._sock.auth_token = token  # MeshSocket re-sends this on every (re)connect
        # Rotation: the validator may hand back a NEW refresh secret (the old one is spent).
        # Adopt it immediately and persist it, or the next restart is locked out.
        rotated = rotated_refresh_secret(res)
        if rotated and rotated != self._refresh_token:
            self._refresh_token = rotated
            await asyncio.to_thread(self._persist_rotated_secret, rotated)
        return res

    def _persist_rotated_secret(self, secret):
        if not self._credential_path:
            log.warning("validator rotated this device's refresh secret but the credential "
                        "was not loaded from a file — the new secret lives only in memory; "
                        "the next restart will be refused. Load the credential from a "
                        "device.json path (Connection.parse(path)) so it can be persisted.")
            return
        try:
            persist_refresh_secret(self._credential_path, secret)
            log.info("rotated refresh secret persisted to %s", self._credential_path)
        except (OSError, ValueError) as exc:
            log.error("could not persist the rotated refresh secret to %s: %s — the hub "
                      "keeps running on the in-memory secret but will be refused after a "
                      "restart", self._credential_path, exc)

    async def _stop_socket(self, reason):
        """Stop the socket, marking it a fault. meshsocket >= 0.1.2 records the reason
        and logs the supervisor's exit; older builds only accept the bare call."""
        try:
            takes_reason = "reason" in inspect.signature(self._sock.stop).parameters
        except (TypeError, ValueError):
            takes_reason = False
        if takes_reason:
            await self._sock.stop(reason=reason)
        else:
            await self._sock.stop()

    async def _refresh_confirming_revocation(self, delay):
        """Refresh the device token, treating 403 as suspect until it repeats.

        Returns normally on success. Raises CarterDeviceRevoked only after
        REFRESH_CONFIRM_ATTEMPTS consecutive 403s — a genuinely revoked device keeps
        being refused, a transient rejection does not. Non-403 errors (network, 5xx)
        propagate immediately for the caller to treat as transient."""
        for attempt in range(1, REFRESH_CONFIRM_ATTEMPTS + 1):
            try:
                await self.refresh_device_token()
                if attempt > 1:
                    log.warning("device token refresh recovered after %d rejection(s) "
                                "— the 403 was transient, not a revocation", attempt - 1)
                return
            except CarterDeviceRevoked as exc:
                log.warning("device token refresh rejected 403 (%d/%d): %s",
                            attempt, REFRESH_CONFIRM_ATTEMPTS, exc)
                if attempt == REFRESH_CONFIRM_ATTEMPTS:
                    raise
                await asyncio.sleep(delay)

    async def _device_refresh_loop(self):
        """Keep the short-lived device token fresh ahead of expiry. On *confirmed*
        revocation, stop the socket and flag `revoked`; transient errors — including
        an isolated 403 — are retried rather than treated as fatal."""
        while True:
            await asyncio.sleep(self._refresh_interval)
            try:
                await self._refresh_confirming_revocation(REFRESH_CONFIRM_DELAY)
            except CarterDeviceRevoked as exc:
                log.error("device revoked after %d consecutive 403s — stopping the "
                          "client; it will not reconnect: %s",
                          REFRESH_CONFIRM_ATTEMPTS, exc)
                self.revoked = True
                await self._stop_socket(f"device token revoked: {exc}")
                return
            except Exception as exc:
                log.warning("device token refresh failed, retrying next tick: %s", exc)

    # ── Local store readback/seed (studio socket; readback spec §2, §3.1, §6.1) ──
    # The phone registers local.* ONLY on the studio socket, so this client must be
    # joined to the studio channel (the local relay a Studio Session pairs with), not a
    # layout channel. Calls are plaintext route_msg requests like Hub.push_layout —
    # never self.request(), which would seal the route_msg envelope itself.

    #: Injectable for tests: the consent poll's sleep, clock and interval.
    _local_sleep = staticmethod(asyncio.sleep)
    _local_clock = staticmethod(time.monotonic)
    _local_poll = localdata.CONSENT_POLL

    async def _local_device(self, device_id):
        if not self._can_route:
            raise LocalDataError(
                "not-capable", "local_* sends routed requests: construct "
                "CarterClient(..., can_route=True, can_monitor=True)")
        if device_id:
            return device_id
        if not self._can_monitor:
            raise LocalDataError(
                "not-capable", "finding the phone needs a get_nodes roster read: construct "
                "CarterClient(..., can_monitor=True) or pass device_id=")
        res = await self._sock.request("get_nodes", None, timeout=5.0)
        for c in (res or {}).get("clients", []) if isinstance(res, dict) else []:
            if c.get("name") != self.name and c.get("id"):
                return c["id"]
        raise LocalDataError("no-device", f"no other member on channel '{self.channel}' — "
                                          "is the phone's Studio Session connected?")

    async def _local_call(self, verb, payload, device_id, *, allow_pending=False):
        reply = await self._sock.request(
            "route_msg", {"target_id": device_id, "type": verb, "payload": payload},
            timeout=5.0)
        if reply is not None and self._session is not None:
            opened = self._open(reply)
            if opened is None:
                raise LocalDataError("bad-reply", "the reply could not be opened with this "
                                                  "client's E2EE key")
            reply = opened
        return localdata.unwrap(reply, allow_pending=allow_pending)

    async def _local_wait_consent(self, device_id, wait_consent):
        """Poll local.describe until its `consent` leaves `pending` (§3.1)."""
        deadline = self._local_clock() + float(wait_consent)
        while True:
            if self._local_clock() >= deadline:
                raise LocalDataError("denied", "timeout")
            await self._local_sleep(self._local_poll)
            desc = await self._local_call(localdata.VERB_DESCRIBE,
                                          localdata.describe_request(), device_id)
            if desc.get("consent") != "pending":
                return desc.get("consent")

    async def _local_consented(self, verb, payload, device_id, wait_consent):
        """Send a record verb; on consent-pending wait for the sheet, then re-send once."""
        reply = await self._local_call(verb, payload, device_id, allow_pending=True)
        if not localdata.is_consent_pending(reply):
            return reply
        await self._local_wait_consent(device_id, wait_consent)
        return await self._local_call(verb, payload, device_id)

    async def local_describe(self, device_id=None) -> dict:
        """Schema, counts and consent state of the paired phone's local store.
        Needs no consent. Raises LocalDataError('no-layout'|'no-local-source')."""
        device_id = await self._local_device(device_id)
        return await self._local_call(localdata.VERB_DESCRIBE,
                                      localdata.describe_request(), device_id)

    async def local_query(self, collection, stage=None, *, namespace=None,
                          cursor=None, device_id=None, wait_consent=localdata.WAIT_CONSENT) -> dict:
        """One page of records (<=200). `stage` is the opaque stage object from the
        local-store spec. Blocks through the phone's consent sheet up to
        `wait_consent` seconds. Returns {rows, count, total, cursor}.

        Aggregate stages come back unchanged in their own shape: scalar
        `{collection, value}` or groups `{collection, categories, series, rows}`
        (see `localdata.reply_shape`)."""
        payload = localdata.query_request(collection, stage, namespace=namespace, cursor=cursor)
        device_id = await self._local_device(device_id)
        return await self._local_consented(localdata.VERB_QUERY, payload, device_id, wait_consent)

    async def local_query_all(self, collection, stage=None, **kw) -> list[dict]:
        """Follow `cursor` until exhausted. Convenience for asserts and exports.
        Only row stages page; a scalar/groups stage raises LocalDataError('bad-request')
        — call local_query for those."""
        kw.pop("cursor", None)
        kw["device_id"] = await self._local_device(kw.get("device_id"))
        rows, cursor, seen = [], None, set()
        while True:
            reply = await self.local_query(collection, stage, cursor=cursor, **kw)
            shape = localdata.reply_shape(reply)
            if shape != "rows":
                raise LocalDataError(
                    "bad-request", f"local_query_all pages row stages only; this stage "
                                   f"returns a {shape} reply — use local_query", reply=reply)
            page = reply.get("rows")
            if not isinstance(page, list):
                raise LocalDataError("bad-reply", "query reply has no rows list", reply=reply)
            rows.extend(page)
            cursor = reply.get("cursor")
            if cursor is None:
                return rows
            if cursor in seen:
                raise LocalDataError("bad-reply", f"cursor {cursor!r} repeated", reply=reply)
            seen.add(cursor)

    async def local_upsert(self, collection, records, *, mode="upsert",
                           namespace=None, device_id=None,
                           wait_consent=localdata.WAIT_CONSENT) -> dict:
        """Seed or replace records, 100 per routed call (the client pages larger
        lists and merges the replies). Records may carry `id`; the reply's `ids`
        line up with the input order.

        A record is either the wire form `{"id"?, "fields": {...}}` or a flat
        `{field: value, "id"?: ...}` dict. `mode` is upsert | insert | patch."""
        pages = localdata.page_records(records, localdata.UPSERT_PAGE)
        payloads = [localdata.upsert_request(collection, p, mode=mode, namespace=namespace)
                    for p in pages]
        device_id = await self._local_device(device_id)
        replies = []
        for payload in payloads:
            replies.append(await self._local_consented(
                localdata.VERB_UPSERT, payload, device_id, wait_consent))
        return localdata.merge_upsert_replies(replies, [len(p) for p in pages])

    async def local_delete(self, collection, ids=None, *, where=None,
                           confirm_total=None, namespace=None, device_id=None,
                           wait_consent=localdata.WAIT_CONSENT) -> dict:
        """Delete by id list, or by `where` with `confirm_total` (the live count
        you just read). Refuses `where` without `confirm_total`."""
        if ids is not None and where is not None:
            raise LocalDataError("bad-request", "pass exactly one of ids or where")
        if ids is not None:
            ids = list(ids)
            payloads = [localdata.delete_request(collection, chunk, namespace=namespace)
                        for chunk in localdata.page_records(ids, localdata.DELETE_PAGE)]
        else:
            payloads = [localdata.delete_request(collection, where=where,
                                                 confirm_total=confirm_total,
                                                 namespace=namespace)]
        if not payloads:
            raise LocalDataError("bad-request", "ids must be a non-empty list of strings")
        device_id = await self._local_device(device_id)
        merged = {"ok": True, "deleted": 0, "total": None}
        for payload in payloads:
            reply = await self._local_consented(
                localdata.VERB_DELETE, payload, device_id, wait_consent)
            merged["deleted"] += int(reply.get("deleted") or 0)
            if "total" in reply:
                merged["total"] = reply["total"]
        return merged

    # ── Studio verbs (see docs/STUDIO.md, `carterkit studio guide`) ──

    async def studio_request(self, verb, payload=None, *, device_id=None, timeout=5.0) -> dict:
        """Routed Studio verb → the phone's reply dict. An ``ok: false`` reply raises
        StudioError (StudioConflict for ``error: conflict``); never returns a failure.
        No reply raises StudioError("no reply") — callers that can read back use
        :meth:`studio_save`. See docs/STUDIO.md."""
        device_id = await self._local_device(device_id)
        reply = await self._sock.request(
            "route_msg", {"target_id": device_id, "type": verb, "payload": payload or {}},
            timeout=timeout)
        if reply is not None and self._session is not None:
            reply = self._open(reply)
        if not isinstance(reply, dict):
            raise StudioError(f"{verb}: no reply from the phone (unconfirmed)")
        if reply.get("ok") is False or reply.get("error"):
            if reply.get("error") == "conflict":
                raise StudioConflict(reply.get("version"), reply)
            raise StudioError(f"{verb} failed: {reply.get('error') or 'rejected'}"
                              + (f" ({reply['detail']})" if reply.get("detail") else ""), reply)
        return reply

    async def studio_broadcast(self, msg_type, payload) -> dict:
        """Fire-and-forget broadcast (the phone sends no reply). Returns
        ``{"ok": None, "confirmed": False}`` — it was sent, NOT known to have landed;
        prefer :meth:`studio_request`. See docs/STUDIO.md."""
        await self.broadcast(msg_type, dict(payload))
        return {"ok": None, "confirmed": False,
                "note": f"{msg_type} broadcast sent; the phone does not confirm it"}

    async def studio_save(self, layout, *, file=None, base=None, route="save-layout",
                          device_id=None) -> dict:
        """Save `layout` on the phone (routed ``save-layout`` or ``layout-save``).
        Sends `base` when given; a moved file raises :class:`StudioConflict`. On a
        timeout, reads back ONCE (``get-current-layout``): the reply then has
        ``confirmed: "readback"`` and the version, or StudioError("unconfirmed")."""
        payload = dict(layout)
        if file:
            payload["file"] = file
        if base is not None:
            payload["base"] = base
        device_id = await self._local_device(device_id)
        try:
            return await self.studio_request(route, payload, device_id=device_id)
        except StudioError as exc:
            if exc.reply is not None or "no reply" not in str(exc):
                raise
        try:
            cur = await self.studio_request("get-current-layout", {}, device_id=device_id)
        except StudioError:
            raise StudioError(f"{route}: no reply and the read-back failed (unconfirmed); "
                              "check the phone before retrying") from None
        return dict(cur, ok=True, confirmed="readback",
                    note=f"{route} timed out; read back the phone's current layout once")

    async def connect(self):
        # A hub that sat stopped past its short-lived token's expiry can never
        # identify (the relay drops it with "not admitted" forever) — when we hold
        # a refresh credential, pre-mint a fresh token so (re)starts self-heal.
        # A transient validator error falls through to the stored token; only a
        # CONFIRMED revocation aborts the connect, so a momentary 403 can't turn
        # startup into a crash-loop for the consumer.
        if self._device_id and self._refresh_token and self._validator_url:
            try:
                await self._refresh_confirming_revocation(REFRESH_CONNECT_DELAY)
            except CarterDeviceRevoked:
                self.revoked = True
                raise
            except Exception as exc:
                log.warning("device token pre-mint failed, using stored token: %s", exc)
        await self._sock.start()
        await self._sock.wait_until_ready()
        # Auto-start the refresh loop only for a self-refreshing external device.
        if self._device_id and self._refresh_token and self._validator_url and self._refresh_task is None:
            self._refresh_task = asyncio.create_task(self._device_refresh_loop())

    async def close(self):
        if self._refresh_task is not None:
            self._refresh_task.cancel()
            self._refresh_task = None
        await self._sock.stop()

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *exc):
        await self.close()
        return False
