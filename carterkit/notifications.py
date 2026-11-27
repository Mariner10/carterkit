"""Notification actions and targets shared by the HTTP, connected-client, and layout APIs."""
from dataclasses import dataclass
from typing import Optional, Union

from .links import app_link

_TARGET_KEYS = ("layout", "tab", "control", "big", "press")
_MAX_ID = 256
_MAX_LINK = 2048


@dataclass(frozen=True)
class Target:
    """Where a notification opens on the phone: ``notify(open=Target(...))`` for a tap
    on the notification, ``Button(..., open=Target(...))`` for one button.

    On the wire a target is one link (docs/LINKS.md): ``carter://glance?layout=…&tab=…&
    control=…&big=1&press=1``. ``layout`` defaults to the notification's ``layout_id``
    (one of the two is needed); ``tab`` is a tab id or a 0-based index; ``control``
    scrolls to that control and highlights it; ``big=True`` opens the control on its own
    sheet. ``press=True`` also runs its one tap (a button presses, a toggle flips; other
    kinds only focus), and only in the notification's own layout. It runs at once when it stays on the phone (expand, a
    form's entry sheet), or when it is a mesh action and the push is sealed for that
    layout's room (``notify`` in a room, ``encrypt`` left on; the phone checks the seal
    itself). Anything else asks first: an unsealed push, http, mqtt, a link or Shortcut,
    a message routed to another hub, and any press replayed from the app's inbox."""
    _fields_ = ("control", "tab", "layout", "big", "press")       # field order, for the phone engine
    control: Optional[str] = None
    tab: Optional[Union[str, int]] = None
    layout: Optional[str] = None
    big: bool = False
    press: bool = False

    def __post_init__(self):
        for key in ("control", "layout"):
            value = getattr(self, key)
            if value is not None and (not isinstance(value, str) or not value.strip()
                                      or len(value) > _MAX_ID):
                raise ValueError(f"target {key} must be a non-empty string <= {_MAX_ID} chars")
        tab = self.tab
        if tab is not None:
            if isinstance(tab, bool) or not isinstance(tab, (str, int)):
                raise ValueError("target tab must be a tab id (or a 0-based index)")
            if isinstance(tab, int) and tab < 0 or isinstance(tab, str) and (not tab.strip() or len(tab) > _MAX_ID):
                raise ValueError(f"target tab must be a non-empty tab id <= {_MAX_ID} chars or an index >= 0")
        for key in ("big", "press"):
            if not isinstance(getattr(self, key), bool):
                raise ValueError(f"target {key} must be a bool")
        if (self.big or self.press) and self.control is None:
            raise ValueError("big and press need a control")
        if self.control is None and self.tab is None and self.layout is None:
            raise ValueError("a target names a layout, tab or control")

    def to_wire(self, layout_id: Optional[str] = None) -> str:
        """The glance link the app reads as ``data.target`` / a ``data.buttonTargets``
        entry; ``layout_id`` (the notification's) fills a missing ``layout``."""
        layout = self.layout or layout_id
        if not layout:
            raise ValueError("a target needs a layout: Target(layout=...) or notify(layout_id=...)")
        query = {"layout": layout, "tab": self.tab, "control": self.control,
                 "big": 1 if self.big else None, "press": 1 if self.press else None}
        return app_link("glance", query=query, scheme=True)


def target_wire(open=None, link=None, layout_id=None):
    """``open=`` (a :class:`Target` or its dict) or ``link=`` (any link the app opens:
    carter://, its https link hosts, an https page, a Shortcut) as the one wire link; None
    when neither is given. ``layout_id`` fills a Target's missing layout."""
    target = _target(open, link)
    return target.to_wire(layout_id) if isinstance(target, Target) else target


def _target(open=None, link=None):
    """Validate ``open=``/``link=``: a link string, a :class:`Target` (made into a link once
    the notification's layout is known), or None."""
    if open is not None and link is not None:
        raise ValueError("pass open= or link=, not both")
    if link is not None:
        if not isinstance(link, str) or not link.strip() or len(link) > _MAX_LINK or ":" not in link:
            raise ValueError(f"link must be a URL <= {_MAX_LINK} chars")
        return link.strip()
    if open is None:
        return None
    if isinstance(open, str):
        return _target(link=open)
    if isinstance(open, dict):
        if "link" in open:
            if set(open) != {"link"}:
                raise ValueError("a link target carries only link")
            return _target(link=open["link"])
        unknown = set(open) - set(_TARGET_KEYS)
        if unknown:
            raise ValueError(f"unknown target fields: {sorted(unknown)}")
        open = Target(**open)
    if not isinstance(open, Target):
        raise ValueError("open must be a Target (or its dict)")
    return open


def notification_action(action_id, title, *, callback=None, destructive=False,
                        foreground=False, authentication_required=False,
                        text_input=False, text_input_button_title=None,
                        text_input_placeholder=None, open=None, link=None):
    """Build a button or inline reply for ``notify(actions=[...])``.

    ``callback(frame)`` receives the flat response, including ``userText`` for
    replies. Callbacks require a running CarterClient/Hub; omit them for HTTP-only
    senders and handle responses in your hub's ``on_notif_action`` handler.

    ``open=Target(...)`` or ``link=`` makes the button open that target in the app
    instead of calling back (it is always ``foreground``). A button opens or calls
    back, never both, and is not an inline reply.
    """
    for key, value, limit in (("id", action_id, 64), ("title", title, 48)):
        if not isinstance(value, str) or not value.strip() or len(value.encode("utf-8")) > limit:
            raise ValueError(f"action {key} must be non-empty and <= {limit} UTF-8 bytes")
    if action_id.startswith("com.apple."):
        raise ValueError("action id is reserved by iOS")
    if callback is not None and not callable(callback):
        raise ValueError("action callback must be callable")
    target = _target(open, link)
    if target is not None:
        if callback is not None:
            raise ValueError("a button opens its target or calls back, not both")
        if text_input:
            raise ValueError("an inline reply cannot open a target")
        foreground = True
    out = {"id": action_id, "title": title}
    for key, value in (("destructive", destructive), ("foreground", foreground),
                       ("authenticationRequired", authentication_required), ("textInput", text_input)):
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be a bool")
        if value:
            out[key] = value
    for key, value, limit in (("textInputButtonTitle", text_input_button_title, 48),
                               ("textInputPlaceholder", text_input_placeholder, 128)):
        if value is not None:
            if not text_input:
                raise ValueError(f"{key} requires text_input=True")
            if not isinstance(value, str) or len(value.encode("utf-8")) > limit:
                raise ValueError(f"{key} must be <= {limit} UTF-8 bytes")
            out[key] = value
    if callback is not None:
        out["callback"] = callback
    if target is not None:
        out["open"] = target      # moved into data.buttonTargets by notify; never on the button
    return out


def Button(action_id, title, *, open=None, link=None, callback=None, **options):
    """A notification button: ``notify(buttons=[Button("label", "Shower",
    open=Target(control="label-shower", press=True))])``. The same as
    :func:`notification_action`."""
    return notification_action(action_id, title, open=open, link=link, callback=callback, **options)
