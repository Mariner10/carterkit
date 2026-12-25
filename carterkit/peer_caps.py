"""Filter a layout to what the paired phone's app version supports.

The phone's hello (its ``control_sync_request``) carries ``appVersion`` and ``manifestHash`` (CAR-TER
aif-xd1w8.4). The vendored ``capabilities.json`` pins every field with ``since``: a
version, or ``next`` (unreleased: no shipped app has it). A hub keeps only fields with
``since <= appVersion``. With no phone seen yet nothing is filtered; a hello without appVersion is baseline 2.0."""
from __future__ import annotations

import copy
from typing import Optional

#: An older app sends no appVersion in its hello: treat it as the 2.0 baseline.
BASELINE_APP = "2.0"

from .validate import capabilities_manifest, _is_app_version, _version_newer


def field_supported(cap_id: str, app_version: Optional[str]) -> bool:
    """True when the phone at ``app_version`` supports capability ``cap_id``.

    Unknown version or unknown capability: supported (never strip what we cannot judge)."""
    if not _is_app_version(app_version):
        return True
    caps = capabilities_manifest().get("capabilities")
    entry = caps.get(cap_id) if isinstance(caps, dict) else None
    since = entry.get("since") if isinstance(entry, dict) else None
    if since is None:
        return True
    if since == "next":
        return False
    if not _is_app_version(since):
        return True
    return not _version_newer(since, app_version)


def manifest_matches(manifest_hash: Optional[str]) -> bool:
    """True when the phone's manifest hash equals the vendored one (no filtering needed)."""
    return bool(manifest_hash) and manifest_hash == capabilities_manifest().get("hash")


def filter_control(ctrl: dict, app_version: Optional[str]) -> list:
    """Strip, in place, the top-level fields of ``ctrl`` (and nested controls) the phone
    cannot read. Returns the dropped ``type.field`` ids."""
    dropped: list = []
    ctype = ctrl.get("type")
    if isinstance(ctype, str):
        for key in list(ctrl):
            if key in ("type", "id"):
                continue
            cap = f"{ctype}.{key}"
            if not field_supported(cap, app_version):
                del ctrl[key]
                dropped.append(cap)
    for child in ctrl.get("children") or []:
        if isinstance(child, dict):
            dropped += filter_control(child, app_version)
    for panel in ctrl.get("panels") or []:
        if isinstance(panel, dict):
            for child in panel.get("children") or []:
                if isinstance(child, dict):
                    dropped += filter_control(child, app_version)
    return dropped


#: The capability id of a background event type (capabilities.json, from background.md `eventTypes`).
BACKGROUND_EVENT = "background.event."


def background_unsupported(layout: dict, app_version: Optional[str],
                           manifest_hash: Optional[str] = None) -> list:
    """The ``background`` types in ``layout`` the phone's app cannot read, in order, each once.

    This matters more than an unread field: CAR-TER 2.0.1 to 2.0.3 refuse the whole layout when it
    names a background type they do not know (later versions leave the entry alone). Empty when the
    version is unknown or the manifest hash matches ours."""
    if not _is_app_version(app_version) or manifest_matches(manifest_hash):
        return []
    block = layout.get("background")
    out: list = []
    for entry in block if isinstance(block, list) else []:
        kind = entry.get("type") if isinstance(entry, dict) else None
        if isinstance(kind, str) and kind not in out and not field_supported(BACKGROUND_EVENT + kind, app_version):
            out.append(kind)
    return out


def filter_background(layout: dict, app_version: Optional[str]) -> list:
    """Drop, in place, the top-level ``background`` entries whose type the phone cannot read (the
    key goes with its last entry). Returns the dropped ``background.event.<type>`` ids."""
    gone = background_unsupported(layout, app_version)
    if not gone:
        return []
    kept = [e for e in layout["background"] if not (isinstance(e, dict) and e.get("type") in gone)]
    if kept:
        layout["background"] = kept
    else:
        del layout["background"]
    return [BACKGROUND_EVENT + kind for kind in gone]


def filter_layout(layout: dict, app_version: Optional[str],
                  manifest_hash: Optional[str] = None) -> tuple:
    """(filtered copy, dropped ids). Returns the layout untouched when the version is
    unknown or the phone's manifest hash matches ours."""
    if not _is_app_version(app_version) or manifest_matches(manifest_hash):
        return layout, []
    out = copy.deepcopy(layout)
    dropped: list = []
    for tab in out.get("tabs") or []:
        for ch in tab.get("children") or []:
            if isinstance(ch, dict):
                dropped += filter_control(ch, app_version)
    dropped += filter_background(out, app_version)
    return out, dropped
