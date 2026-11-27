"""carterkit — build and drive CAR-TER layouts from Python.

The control vocabulary *is* the bundled documentation: every control's schema,
fields, and examples are parsed at runtime from the ControlDocs markdown shipped
inside this package (``carterkit/controldocs/``) — the same docs the CAR-TER app
renders. So the docs never drift from the definitions; they are one and the same.

Quick map:
  - ``controls()`` / ``doc()`` / ``examples()`` — the docs-as-catalog surface
  - ``Layout`` / ``Fragment`` — the flat builder: controls as methods, live handles,
    context-manager tabs/groups (``declare.Screen`` is the declarative-class veneer)
  - ``LayoutBuffer`` — incrementally build a layout (auto-placement, dedupe)
  - ``validate_layout()`` — schema + grid lint against the bundled catalog
  - ``lint_dynamic_traffic()`` — check ``dynamic=`` groups against observed broadcasts
  - ``infer`` / ``codegen`` / ``theming`` / ``tune`` — generate layouts, servers, themes
  - ``Connection`` — ONE parser for every connection artifact (relay URL, pairing
    QR JSON, Connect+ Add-Device credential, layout connection block)
  - ``glance`` — ``tile``/``scene``/``widget``/``island``/``live``/``cc_*`` builders
    for the layout's iOS surfaces, driven live by ``hub.surfaces``
  - ``Hub`` / ``Layout.serve()`` — drive the layout you built: ``ctrl.push(value)``
    and ``@ctrl.on`` derived from the very sync/action bindings you authored
  - ``CarterClient`` / ``notify_http`` — the lower-level client: connect, push, alerts
"""
from typing import TYPE_CHECKING

# Nothing below is imported until it is first used. ``import carterkit`` therefore costs
# almost nothing, a script that only builds a layout never loads the hub or the network
# stack, and the layout-building half of the package can be loaded by the phone engine
# (MicroPython), which has no asyncio hub, sockets or files. See docs/core-and-host.md.
if TYPE_CHECKING:                                     # what editors and type checkers see
    from . import catalog, grid, codegen, infer, theming, tune, dynamic, contract
    from .contract import extract_contract
    from .sections import to_inline, to_sectioned, is_sectioned
    from .buffer import LayoutBuffer, BufferError
    from .validate import validate_layout as _validate_layout, format_findings, device_support_findings
    from .client import (CarterClient, notify_http, CarterNotifyError,
                         device_refresh_http, CarterDeviceRevoked, CommandDedupe)
    from . import ambient
    from .direct import HubDirect
    from . import history
    from .ambient import (CarterAmbientError, apple_date, slot, content_state,
                          activity_attributes, canonical_layout_id,
                          live_activity_register, live_activity_deregister,
                          live_activity_push, mesh_broadcast, glance_update,
                          surfaces_register_token, surfaces_deregister_token,
                          surfaces_get_state, surfaces_put_state, surfaces_publish)
    from . import glance
    from .glance import (tile, scene, widget, island, live,
                         cc_toggle, cc_button, cc_cycle, cc_step, cc_set)
    from .relay import LocalRelay, port_in_use, lan_ip
    from . import bind
    from . import derive
    from .controls import build, control
    from .layout import Layout, Fragment, Control, Condition, CompoundCondition
    from .connection import Connection
    from .hub import Hub
    from .hubcore import HubError
    from .link import Link, LinkHub, RecordingLink
    from .script import Script, ScriptError, Session
    from .notifications import notification_action, Target, Button
    from . import localdata
    from .localdata import LocalDataError, LocalChangeEvent, parse_local_event
    from .surfaces import LayoutSurfaces
    from . import canonical
    from .canonical import canonical_json, content_digest
    from . import patch
    from .forms import form, rules as form_rules
    from .bind import expand_block
    from .patch import PatchError


# The one eager import. The package exports a FUNCTION named `controls` (below) and also has
# a submodule of that name; Python points `carterkit.controls` at the submodule the first time
# it loads, which would replace the function. Loading it here, before the `def`, keeps the
# function on top for good.
from . import controls as _controls_module  # noqa: E402,F401

#: Submodules reachable as ``carterkit.<name>`` without an import statement.
_SUBMODULES = frozenset((
    "ambient",
    "bind",
    "canonical",
    "catalog",
    "codegen",
    "contract",
    "derive",
    "dynamic",
    "glance",
    "grid",
    "history",
    "infer",
    "localdata",
    "patch",
    "theming",
    "tune",
))

#: Public name -> (submodule, attribute there).
_LAZY = {
    "extract_contract": ("contract", "extract_contract"),
    "to_inline": ("sections", "to_inline"),
    "to_sectioned": ("sections", "to_sectioned"),
    "is_sectioned": ("sections", "is_sectioned"),
    "LayoutBuffer": ("buffer", "LayoutBuffer"),
    "BufferError": ("buffer", "BufferError"),
    "format_findings": ("validate", "format_findings"),
    "device_support_findings": ("validate", "device_support_findings"),
    "CarterClient": ("client", "CarterClient"),
    "notify_http": ("client", "notify_http"),
    "CarterNotifyError": ("client", "CarterNotifyError"),
    "device_refresh_http": ("client", "device_refresh_http"),
    "CarterDeviceRevoked": ("client", "CarterDeviceRevoked"),
    "CommandDedupe": ("client", "CommandDedupe"),
    "HubDirect": ("direct", "HubDirect"),
    "CarterAmbientError": ("ambient", "CarterAmbientError"),
    "apple_date": ("ambient", "apple_date"),
    "slot": ("ambient", "slot"),
    "content_state": ("ambient", "content_state"),
    "activity_attributes": ("ambient", "activity_attributes"),
    "canonical_layout_id": ("ambient", "canonical_layout_id"),
    "live_activity_register": ("ambient", "live_activity_register"),
    "live_activity_deregister": ("ambient", "live_activity_deregister"),
    "live_activity_push": ("ambient", "live_activity_push"),
    "mesh_broadcast": ("ambient", "mesh_broadcast"),
    "glance_update": ("ambient", "glance_update"),
    "surfaces_register_token": ("ambient", "surfaces_register_token"),
    "surfaces_deregister_token": ("ambient", "surfaces_deregister_token"),
    "surfaces_get_state": ("ambient", "surfaces_get_state"),
    "surfaces_put_state": ("ambient", "surfaces_put_state"),
    "surfaces_publish": ("ambient", "surfaces_publish"),
    "tile": ("glance", "tile"),
    "scene": ("glance", "scene"),
    "widget": ("glance", "widget"),
    "island": ("glance", "island"),
    "live": ("glance", "live"),
    "cc_toggle": ("glance", "cc_toggle"),
    "cc_button": ("glance", "cc_button"),
    "cc_cycle": ("glance", "cc_cycle"),
    "cc_step": ("glance", "cc_step"),
    "cc_set": ("glance", "cc_set"),
    "LocalRelay": ("relay", "LocalRelay"),
    "port_in_use": ("relay", "port_in_use"),
    "lan_ip": ("relay", "lan_ip"),
    "build": ("controls", "build"),
    "control": ("controls", "control"),
    "Layout": ("layout", "Layout"),
    "Fragment": ("layout", "Fragment"),
    "Control": ("layout", "Control"),
    "Condition": ("layout", "Condition"),
    "CompoundCondition": ("layout", "CompoundCondition"),
    "Connection": ("connection", "Connection"),
    "Hub": ("hub", "Hub"),
    "HubError": ("hubcore", "HubError"),
    "Link": ("link", "Link"), "LinkHub": ("link", "LinkHub"), "RecordingLink": ("link", "RecordingLink"),
    "Script": ("script", "Script"), "ScriptError": ("script", "ScriptError"), "Session": ("script", "Session"),
    "notification_action": ("notifications", "notification_action"),
    "Target": ("notifications", "Target"),
    "Button": ("notifications", "Button"),
    "LocalDataError": ("localdata", "LocalDataError"),
    "LocalChangeEvent": ("localdata", "LocalChangeEvent"),
    "parse_local_event": ("localdata", "parse_local_event"),
    "LayoutSurfaces": ("surfaces", "LayoutSurfaces"),
    "canonical_json": ("canonical", "canonical_json"),
    "content_digest": ("canonical", "content_digest"),
    "form": ("forms", "form"),
    "form_rules": ("forms", "rules"),
    "expand_block": ("bind", "expand_block"),
    "PatchError": ("patch", "PatchError"),
}


def _load(module: str):
    return __import__(__name__ + "." + module, None, None, (module,))


def __getattr__(name: str):
    if name in _SUBMODULES:
        value = _load(name)
    elif name in _LAZY:
        module, attr = _LAZY[name]
        value = getattr(_load(module), attr)
    elif name == "__version__":
        value = _version()
    elif name.startswith("__"):
        raise AttributeError("module 'carterkit' has no attribute " + repr(name))
    else:
        # Any other submodule, e.g. `from carterkit import local`. CPython finds those by
        # itself; MicroPython asks here first.
        try:
            value = _load(name)
        except ImportError:
            raise AttributeError("module 'carterkit' has no attribute " + repr(name))
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))


def _version() -> str:
    try:
        from importlib.metadata import PackageNotFoundError, version
    except ImportError:                                # the phone engine: no package metadata
        return "0+unknown"
    try:
        return version("carterkit")                    # single source of truth: pyproject
    except PackageNotFoundError:                       # source tree without an install
        return "0+unknown"


#: The layout/wire protocol version carterkit emits and understands. The JSON
#: contract — not this Python API — is the real compatibility boundary across the
#: app, the relay, and this library; unknown fields are tolerated on read.
PROTOCOL_VERSION = 1


def controldocs_dir() -> "Path":
    """Filesystem path to the bundled ControlDocs markdown (the source of truth)."""
    from importlib.resources import files
    from pathlib import Path
    return Path(str(files(__package__ or "carterkit") / "controldocs"))


def controls(types=None, include_theme: bool = False) -> dict:
    """Machine-readable schema for every placeable control, keyed by layout ``type``."""
    if types is None:
        return dict(_load("_resources").catalog(include_theme))
    return _load("catalog").build_catalog(controldocs_dir(), types=types, include_theme=include_theme)


def doc(control: str):
    """Full parsed doc (fields, themeFields, body, examples) for a control type or node_id."""
    return _load("_resources").doc(control)


def doc_markdown(control: str):
    """The control's human/AI documentation prose (the rendered markdown body)."""
    d = doc(control)
    return d["body"] if d else None


def examples(control: str):
    """Documented example snippets for a control: ``[{"name", "json"}, ...]``."""
    return _load("catalog").get_examples(controldocs_dir(), control)


def validate_layout(layout: dict, catalog_: "dict | None" = None, target_app: "str | None" = None) -> list:
    """Lint a layout (schema + grid). Defaults to the bundled control catalog.
    `target_app` (e.g. "1.2.4") is the oldest app to warn for; the layout's `requires.app`
    wins over it, and with neither the kit uses `validate.DEFAULT_TARGET_APP` (see
    validate.target_app_findings)."""
    return _load("validate").validate_layout(layout, catalog_ if catalog_ is not None else controls(include_theme=True),
                            target_app=target_app)


def lint_dynamic_traffic(layout: dict, observed, catalog_: "dict | None" = None) -> list:
    """Lint a layout's `dynamic=` groups against observed broadcast payloads. Returns
    `validate`-style findings (see `dynamic.lint_dynamic_traffic`)."""
    return _load("dynamic").lint_dynamic_traffic(layout, observed, catalog=catalog_)


__all__ = [
    "form", "form_rules", "expand_block",
    "__version__", "PROTOCOL_VERSION",
    "CarterClient", "notify_http", "CarterNotifyError",
    "device_refresh_http", "CarterDeviceRevoked", "CommandDedupe",
    "ambient", "CarterAmbientError", "apple_date", "slot", "content_state",
    "activity_attributes", "canonical_layout_id",
    "live_activity_register", "live_activity_deregister", "live_activity_push",
    "mesh_broadcast", "glance_update", "notification_action", "Target", "Button", "LayoutSurfaces",
    "canonical", "canonical_json", "content_digest",
    "patch", "PatchError",
    "surfaces_register_token", "surfaces_deregister_token", "surfaces_get_state",
    "surfaces_put_state", "surfaces_publish",
    "glance", "tile", "scene", "widget", "island", "live",
    "cc_toggle", "cc_button", "cc_cycle", "cc_step", "cc_set",
    "LayoutBuffer", "BufferError",
    "controls", "doc", "doc_markdown", "examples", "validate_layout",
    "lint_dynamic_traffic", "format_findings", "device_support_findings", "controldocs_dir",
    "build", "control", "bind", "derive", "Layout", "Fragment", "Control", "Condition", "CompoundCondition",
    "Connection", "Hub", "HubError", "HubDirect", "history",
    "Link", "LinkHub", "RecordingLink", "Script", "ScriptError", "Session",
    "catalog", "grid", "codegen", "infer", "theming", "tune", "dynamic",
    "contract", "extract_contract", "to_inline", "to_sectioned", "is_sectioned",
    "localdata", "LocalDataError", "LocalChangeEvent", "parse_local_event",
]
