"""Schema-driven layout validation — catch broken layouts before pushing.

Drives off the control catalog (catalog.build_catalog(..., include_theme=True)) so
the field/enum schema stays in sync with the docs. Reports structural problems
(missing required keys), id collisions, unknown control types, unknown fields,
bad enum values, and grid overlaps/out-of-bounds (via grid.validate_placement).

Findings are dicts: {"severity": "error"|"warn", "kind", "where", "detail"}.

`validate_layout` NEVER raises on hostile input: a non-integer span/grid/position, a
non-finite number, absurd nesting or control counts, dangerous URL schemes, embedded
credentials and oversized strings all come back as findings (`bad_span`, `bad_grid`,
`bad_position`, `non_finite`, `too_deep`, `too_many_controls`, `bad_url`,
`embedded_secret`, `long_string`), and cell enumeration is capped so a 1500x1500 span
is reported, not built.
"""

from __future__ import annotations

import functools
import json
import math
import re
from typing import Any, Optional, TypeGuard
from urllib.parse import urlsplit

from . import contract as contractmod
from . import _resources
from . import derive as derivemod
from . import grid as gridmod
from . import local as localmod
from . import palette as palettemod
from . import sections as sectionsmod
from . import sensors as _sensors
from .bind import WIRE_VERBS, RELAY_SERVICE_VERBS
from .conditions import check_condition, condition_refs, has_stale_leaf
from .secrets_lint import is_placeholder_only, lint_secrets
from ._compat import is_whole, merged

# Base/shared properties every control may carry (from the layout schema /
# ChildDefinition), independent of its type. Type-specific fields come from the catalog.
SHARED_FIELDS = {
    "type", "id", "name", "position", "span", "label", "defaultValue", "icon", "tint",
    "hideLabel", "hideBackground", "action", "sync", "visible", "enabled", "haptic",
    "animation", "longPressGroup", "longPressAction", "theme", "config",
    # Shared display/range/format properties the app decodes on ControlDefinition
    # (not per-control config) — any control may carry them; unused ones are ignored.
    # Mirrors CAR-TER/CAR-TER/Models/ControlDefinition.swift.
    "min", "max", "step", "formatValue", "controlHeight", "hideValue", "pulse",
    # Per-presentation placement variants (grid-dimensions.md#Landscape and iPad).
    "landscape", "regular",
    # Form membership: an input's draft-field name, a button's `role: "submit"` (form.md).
    "field", "role",
    # Tool data (document-contract.md#Extensions): preserved, never interpreted.
    "extensions",
    # Colour slots (theming.md "Colour roles", app aif-5g98i.1): {slot: value} or a series list.
    "colors",
    # What an older app shows when it doesn't know this type (layout-config.md
    # "Requires and fallback"); checked by _fallback_findings.
    "fallback",
}
GROUP_FIELDS = {
    "type", "id", "name", "position", "span", "label", "grid", "children", "dynamic",
    "visible", "enabled", "theme", "hideBackground", "pulse", "icon", "tint", "controlHeight",
    "landscape", "regular", "extensions",
    # Expand (group-def.md): grow into a foreground container; `action` = unclaimed tap.
    "expand", "action",
    # A group with a `form` block is a form (form.md).
    "form",
}


#: Measurement units a control `unit` converts (values.md "Units"), and the symbols
#: that alias them. Mirrors CapabilityUnit in the app. Anything else is shown
#: literally, which is allowed — but a near-miss of a name is probably a typo.
UNIT_NAMES = {
    "degrees", "kilopascals", "hectopascals", "meters", "kilometers", "miles", "feet",
    "metersPerSecond", "kilometersPerHour", "milesPerHour", "gravity",
    "celsius", "fahrenheit", "kelvin", "seconds", "minutes", "hours", "percent",
}
UNIT_ALIASES = {
    "°": "degrees", "kPa": "kilopascals", "hPa": "hectopascals",
    "m": "meters", "km": "kilometers", "mi": "miles", "ft": "feet",
    "m/s": "metersPerSecond", "km/h": "kilometersPerHour", "kph": "kilometersPerHour",
    "mph": "milesPerHour", "°C": "celsius", "°F": "fahrenheit", "K": "kelvin",
    "s": "seconds", "min": "minutes", "h": "hours", "%": "percent",
}


def unit_name(unit: str) -> Optional[str]:
    """The values.md unit a control `unit` string means, or None for a literal."""
    if unit in UNIT_NAMES:
        return unit
    if unit in UNIT_ALIASES:
        return UNIT_ALIASES[unit]
    return next((n for n in UNIT_NAMES if n.lower() == unit.lower()), None)


#: A colour slot value (theming.md "Colour roles"): a role, a theme colour key, a `$name` or a
#: hex colour, optionally `@<opacity 0-1>`. Mirrors the app's ColorSpec and the
#: controldocs.schema.json `colorValue`.
_COLOR_VALUE_RE = re.compile(
    r"^(primary|secondary|tertiary|neutral|accentColor|foregroundColor|secondaryColor|tertiaryColor"
    r"|surfacePrimary|surfaceSecondary|surfaceTertiary|borderColor|trackColor|statusOK|statusWarn"
    r"|statusError|statusInfo|scrimColor|\$[A-Za-z_][A-Za-z0-9_-]*|#?[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?)"
    r"(@(0(\.[0-9]+)?|1(\.0+)?))?$")


def _colors_findings(ctype: str, value, entry: dict, spot: str, findings: list) -> None:
    """A control's `colors`: `{slot: value | [values]}` or a bare list for its series slot.
    Warns on a value the app cannot resolve (it falls back to the slot default) and on a
    slot the control's doc does not declare (when it declares any)."""
    slots = {s.get("slot"): s for s in entry.get("colorSlots") or [] if isinstance(s, dict)}
    if isinstance(value, list):
        pairs = [("", value)]
    elif isinstance(value, dict):
        pairs = list(value.items())
    else:
        findings.append(_f("warn", "bad_colors", spot,
                           f"{ctype}.colors must be an object of slots or a list of colours"))
        return
    for slot, v in pairs:
        where = f"{ctype}.colors" + (f".{slot}" if slot else "")
        if slot and slots and slot not in slots:
            findings.append(_f("warn", "bad_colors", spot,
                               f"{where}: {ctype} has no colour slot '{slot}' (has {sorted(slots)})"))
        for item in v if isinstance(v, list) else [v]:
            if not isinstance(item, str) or not _COLOR_VALUE_RE.match(item.strip()):
                findings.append(_f("warn", "bad_colors", spot,
                                   f"{where} = {item!r} is not a role, theme colour or colour; "
                                   f"the app draws the slot's default"))


def _unit_findings(ctype: str, value, spot: str, findings: list) -> None:
    """A known unit or a literal is fine; a near-miss of a unit name warns."""
    if not isinstance(value, str):
        findings.append(_f("warn", "bad_unit", spot,
                           f"{ctype}.unit must be a string, got {value!r}"))
        return
    if not value.strip() or unit_name(value.strip()):
        return
    import difflib
    close = difflib.get_close_matches(value.strip().lower(),
                                      [n.lower() for n in UNIT_NAMES], n=1, cutoff=0.8)
    if close:
        name = next(n for n in UNIT_NAMES if n.lower() == close[0])
        findings.append(_f("warn", "unit_typo", spot,
                           f"{ctype}.unit = '{value}' is shown literally, with no locale "
                           f"conversion — did you mean '{name}'?"))


def _f(severity: str, kind: str, where: str, detail: str) -> dict:
    return {"severity": severity, "kind": kind, "where": where, "detail": detail}


#: The document contract's Limits table (controldocs/document-contract.md#Limits) is
#: the ONE source for the structural caps: the app's unit tests pin its sanitizer to the
#: same table, so a layout this lint accepts is a layout the device renders. The
#: fallback values below only matter if the vendored doc is missing or unparseable.
_LIMIT_DEFAULTS = {
    "maxTabs": 24, "maxControls": 2000, "maxNestingDepth": 8, "maxStringBytes": 4096,
    "maxDataImageBytes": 524288, "maxExtensionsBytes": 65536, "maxPosition": 256,
    "maxSpan": 64, "maxGridColumns": 64, "maxGridRows": 512, "minTimerSeconds": 0.25,
    "minSendRateSeconds": 0.02, "minPublisherIntervalSeconds": 0.05,
    "maxBufferPoints": 5000, "maxWireBytes": 2097152, "maxFileBytes": 8388608,
    "softDataImageBytes": 65536,
}


def _load_limits() -> dict:
    """Parse the `| `name` | value | … |` rows under `## Limits` in the vendored
    document-contract.md; unknown or missing rows keep their defaults."""
    limits = dict(_LIMIT_DEFAULTS)
    try:
        text = _resources.text("document-contract.md")
    except OSError:
        return limits
    in_limits = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_limits = line.strip() == "## Limits"
            continue
        if not in_limits or not line.startswith("| `"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        name = cells[0].strip("`")
        try:
            value = float(cells[1])
        except ValueError:
            continue
        limits[name] = int(value) if is_whole(value) else value
    return limits


#: Every limit from the contract, by its table name.
LIMITS = _load_limits()
#: How many groups/containers may enclose a control (a tab's own children are nesting
#: 0). ONE number with the app: LayoutLimits.maxNestingDepth, which bounds both its
#: sanitizer and its renderer (carter-m7s.7) — past it the device refuses a pushed
#: layout and renders "Nested too deeply" for a stored one.
MAX_DEPTH = LIMITS["maxNestingDepth"]
MAX_CONTROLS = LIMITS["maxControls"]
MAX_STRING = LIMITS["maxStringBytes"]
MAX_DATA_IMAGE = LIMITS["maxDataImageBytes"]
MAX_EXTENSIONS = LIMITS["maxExtensionsBytes"]
# The device's LayoutSanitizer caps (CAR-TER/CAR-TER/Services/LayoutSanitizer.swift). A
# strict source (wire push, import, join) refuses a layout past any of them, so the kit
# reports each as an error. Pinned by the shared conformance fixtures (carter-c1n.11);
# the numbers come from the contract's Limits table like the rest.
MAX_TABS = LIMITS["maxTabs"]
MAX_GRID_COLUMNS = LIMITS["maxGridColumns"]
MAX_GRID_ROWS = LIMITS["maxGridRows"]
POSITION_RANGE = (0, LIMITS["maxPosition"])
SPAN_RANGE = (1, LIMITS["maxSpan"])
MIN_TIMER = LIMITS["minTimerSeconds"]
# Mirrors the app's LayoutSanitizer (carter-ml2 / carter-n1u): joystick `sendRate` is an
# event throttle (documented 0.05/0.1), sensor `publishers[].interval` has its own floor,
# and carousel `autoAdvance` / web `webRefreshInterval` 0 means "off".
MIN_SEND_RATE = LIMITS["minSendRateSeconds"]
MIN_PUBLISHER_INTERVAL = LIMITS["minPublisherIntervalSeconds"]
_TIMER_KEYS = {"interval", "webRefreshInterval", "autoAdvance", "sendRate"}
_OFF_TIMER_KEYS = {"autoAdvance", "webRefreshInterval"}


def _timer_floor(key: str, path: str) -> float:
    if key == "sendRate":
        return MIN_SEND_RATE
    if key == "interval" and ".publishers[" in path:
        return MIN_PUBLISHER_INTERVAL
    return MIN_TIMER
#: URL schemes a layout may point the phone at, by where the URL sits, as the app's LayoutSanitizer.checkURL judges
#: them: a source's broker `url` takes mqtt/mqtts/ssl (brokerSchemes); every other URL key http/https (webSchemes;
#: `http` allowed but warned here); the connection's ws/wss is _check_socket_url's (socketSchemes).
_BROKER_SCHEMES = {"mqtt", "mqtts", "ssl"}
SAFE_URL_SCHEMES = {"https"}
_WARN_URL_SCHEMES = {"http"}
_URL_KEYS = {"url", "baseURL", "imageURL", "avatarURL", "src", "href", "validator"}


#: Tests set this to see the traceback of a validator bug instead of an `internal_error` finding.
RAISE_INTERNAL = False


def validate_layout(layout: dict, catalog: dict, target_app: Optional[str] = None) -> list[dict]:
    """Validate a full layout against the catalog. `catalog` should be built with
    include_theme=True so per-control theme fields are recognized. Never raises:
    an unexpected failure is itself reported as an `internal_error` finding.

    `target_app` is the oldest CAR-TER the author wants the layout to work on. The
    layout's own `requires.app` wins over it; with neither, DEFAULT_TARGET_APP. A
    control whose catalog `since` is newer than that target, with no usable
    `fallback`, is a `needs_newer_app` warning (see target_app_findings)."""
    try:
        if _absurdly_deep(layout):
            return [_f("error", "too_deep", "root", f"groups/containers nest deeper than {MAX_DEPTH} levels — too deep to validate; the app refuses this")]
        findings = _validate_layout(layout, catalog)
        if isinstance(layout, dict):
            try:
                extra = fallback_findings(layout, catalog)
                extra += target_app_findings(layout, catalog, target_app)
                extra += derive_ref_findings(layout, target_app)
                extra += stale_leaf_findings(layout, target_app)
                extra += requires_feature_findings(layout, catalog)
                extra += soft_tier_findings(layout)
                extra += io_findings(layout, catalog)
                extra += dynamic_list_findings(layout)
            except RecursionError:   # hostile nesting: already reported as too_deep above
                extra = []
            findings.extend(extra)
        return findings
    except RecursionError:
        return [_f("error", "too_deep", "root", f"groups/containers nest deeper than {MAX_DEPTH} levels — too deep to validate; the app refuses this")]
    except Exception as e:                        # pragma: no cover - last resort
        if RAISE_INTERNAL:
            raise
        return [_f("error", "internal_error", "root",
                   f"validator failed on this input ({type(e).__name__}: {e}); "
                   f"treat the layout as invalid")]


_PREFLIGHT_DEPTH = max(MAX_DEPTH * 8, 64)


def _absurdly_deep(layout) -> bool:
    """Iterative (no recursion) check: do containers nest far past MAX_DEPTH? Such input
    is refused up front, before the recursive validator can hit the recursion limit."""
    tabs = layout.get("tabs") if isinstance(layout, dict) else None
    if not isinstance(tabs, list):
        return False
    stack = [(c, 1) for t in tabs if isinstance(t, dict) and isinstance(t.get("children"), list)
             for c in t["children"]]
    while stack:
        node, depth = stack.pop()
        if not isinstance(node, dict):
            continue
        if depth > _PREFLIGHT_DEPTH:
            return True
        stack.extend(_hosted(node, depth))
    return False


def _grid_dims(g, where, findings) -> tuple[int, int]:
    """(columns, rows) for a grid block, defaulting 4x8; a non-integer or absurd
    value is a `bad_grid` finding and falls back to the default."""
    if g is None:
        g = {}
    if not isinstance(g, dict):
        findings.append(_f("error", "bad_grid", where, f"'grid' must be an object, got {g!r}"))
        return 4, 8
    out = []
    for key, default, hi in (("columns", 4, MAX_GRID_COLUMNS), ("rows", 8, MAX_GRID_ROWS)):
        raw = g.get(key, default)
        v = gridmod.as_int(raw)
        if v is None or v < 1 or v > hi:
            findings.append(_f("error", "bad_grid", where,
                               f"grid.{key} must be an integer 1..{hi}, got {raw!r}"))
            v = default
        out.append(v)
    return out[0], out[1]


def _grid_reflow(g, where, findings) -> None:
    """`grid.reflow` is "auto" (default) or "stretch"; the app treats anything else as
    auto, so another value is a warning."""
    if isinstance(g, dict) and "reflow" in g and g["reflow"] not in ("auto", "stretch"):
        findings.append(_f("warn", "bad_grid", where,
                           f"grid.reflow must be \"auto\" or \"stretch\", got {g['reflow']!r}"))


def _placement_variants(ch: dict, where: str, findings) -> None:
    """`landscape` / `regular` on a child: `{position, span}` or `{hidden: true}`. The app
    drops a malformed variant with a warning (the default placement renders), so these
    are warnings, never errors."""
    for key in ("landscape", "regular"):
        if key not in ch:
            continue
        v = ch[key]
        spot = f"{where}.{key}"
        if not isinstance(v, dict):
            findings.append(_f("warn", "bad_placement", spot,
                               f"'{key}' must be an object {{position, span}} or {{hidden: true}}"))
            continue
        for k in v:
            if k not in ("position", "span", "hidden"):
                findings.append(_f("warn", "unknown_field", spot, f"{key}: unknown field '{k}'"))
        for k in ("position", "span"):
            if k in v and not (isinstance(v[k], list) and len(v[k]) == 2
                               and all(gridmod.as_int(n) is not None for n in v[k])):
                findings.append(_f("warn", "bad_placement", spot,
                                   f"{key}.{k} must be [int, int], got {v[k]!r}"))
        if "hidden" in v and not isinstance(v["hidden"], bool):
            findings.append(_f("warn", "bad_placement", spot,
                               f"{key}.hidden must be true or false, got {v['hidden']!r}"))


def _validate_layout(layout: dict, catalog: dict) -> list[dict]:
    findings: list[dict] = []
    if not isinstance(layout, dict):
        return [_f("error", "structure", "root", "layout must be a JSON object")]
    for key in ("name", "version", "tabs"):
        if key not in layout:
            findings.append(_f("error", "missing_field", "root", f"missing top-level '{key}'"))

    # Whole-tree hygiene first: non-finite numbers, oversized strings, URL schemes,
    # embedded credentials. Iterative, so hostile nesting cannot blow the stack.
    _scan_tree(layout, findings)

    # Declared data sources (name -> kind), so control bindings can be checked against
    # them (an mqtt/http `source:` must name a declared source). See sources.md.
    sources = _validate_sources_defs(layout, findings)
    _validate_top_level(layout, findings)
    _audio_block_findings(layout, findings)
    _validate_contract(layout, findings)
    # Palette tokens (carter-m7s.16): raw colours that equal a token, unknown `$name`
    # refs, ignored palette entries. Warnings only; run on the document as written so
    # `styles` refs are reported where they live.
    for kind, where, detail in palettemod.palette_findings(layout):
        findings.append(_f("warn", kind, where, detail))

    # A sectioned document (schemaVersion 2) is checked as the app sees it: sections
    # folded onto their children. Entries the app would drop are errors here.
    for where, why in sectionsmod.section_issues(layout):
        findings.append(_f("error", "bad_section", where, why))
    if sectionsmod.is_sectioned(layout):     # to_inline deep-copies; skip it for inline docs
        layout = sectionsmod.to_inline(layout)
    lint_secrets(layout, findings)
    _validate_device_shape(layout, findings)

    tabs = layout.get("tabs")
    if not isinstance(tabs, list):
        findings.append(_f("error", "structure", "root", "'tabs' must be an array"))
        return findings

    seen_ids: dict[str, str] = {}
    seen_tab_ids: dict[str, str] = {}
    counter = {"n": 0}
    for ti, tab in enumerate(tabs):
        where = f"tab[{ti}]"
        if not isinstance(tab, dict):
            findings.append(_f("error", "structure", where, "tab must be an object"))
            continue
        # Optional stable tab id (the app keys selection/deep links on it, else the
        # title). Same rule as the device: non-empty and unique among tabs.
        if "id" in tab:
            tid = tab.get("id")
            if not isinstance(tid, str) or not tid:
                findings.append(_f("error", "missing_field", where,
                                   "tab 'id' must be a non-empty string (or omit it)"))
            elif tid in seen_tab_ids:
                findings.append(_f("error", "duplicate_id", where,
                                   f"tab id '{tid}' already used at {seen_tab_ids[tid]}"))
            else:
                seen_tab_ids[tid] = where
        g = tab.get("grid")
        cols, rows = _grid_dims(g, where, findings)
        _grid_reflow(g, where, findings)
        children = tab.get("children") or []
        if not isinstance(children, list):
            findings.append(_f("error", "structure", where, "'children' must be an array"))
            continue
        _grid_findings(children, cols, rows, where, findings,
                       g.get("mode") if isinstance(g, dict) else None)
        for ch in children:
            _validate_child(ch, catalog, where, findings, seen_ids, sources, 1, counter)
    if counter["n"] > MAX_CONTROLS:
        findings.append(_f("warn", "too_many_controls", "root",
                           f"{counter['n']} controls — the app renders nothing usable past "
                           f"{MAX_CONTROLS}; this layout is broken or hostile"))

    # A declared source that nothing binds to is dead weight (and usually a typo in a
    # binding's `source`/`topic`) — flag it so authors notice the disconnect.
    referenced: set = set()
    for tab in tabs:
        if isinstance(tab, dict):
            _collect_source_refs(tab.get("children") or [], sources, referenced)
    for name in sources:
        if name not in referenced:
            findings.append(_f("warn", "unused_source", f"sources.{name}",
                               f"source '{name}' is declared but never referenced by any "
                               f"control binding"))

    _validate_derive(layout, findings)

    glance = layout.get("glance")
    if isinstance(glance, dict):
        _validate_glance(glance, seen_ids, findings)
    return findings


# ── glance: the layout projected onto iOS surfaces (see controldocs/glance.md) ──
#
# Everything here is a WARNING unless the surface cannot work at all. A tile whose
# control id is missing is simply omitted on-device — annoying, not fatal — while a
# `step` with nothing to step is a control the user can press forever with no
# effect, which is worth failing a push for.

def _glance_ref(cid, where, what, seen_ids, findings):
    """A glance field that names an EXISTING layout control. Unknown id ⇒ the
    surface silently renders without it, so say so at authoring time."""
    if isinstance(cid, str) and cid and cid not in seen_ids:
        findings.append(_f("warn", "bad_glance", where,
                           f"{what} references control id '{cid}' that isn't in the layout"))


def _validate_glance_tile(t, where, seen_ids, findings):
    from .glance import TILE_KINDS
    if not isinstance(t, dict):
        findings.append(_f("error", "bad_glance_tile", where,
                           "a tile must be an object — see glance.md"))
        return
    kind = t.get("tile")
    if kind is not None and kind not in TILE_KINDS:
        findings.append(_f("warn", "bad_glance_tile", where,
                           f"unknown tile kind '{kind}' — it renders as a plain value; "
                           f"expected one of {list(TILE_KINDS)}"))
    _glance_ref(t.get("control"), where, "tile", seen_ids, findings)
    if "delta" in t and (isinstance(t["delta"], bool) or not isinstance(t["delta"], (int, float))):
        findings.append(_f("error", "bad_glance_control", where,
                           f"delta must be a number, got {t['delta']!r}"))


def _validate_glance_scene(sc, where, seen_ids, findings):
    if not isinstance(sc, dict):
        findings.append(_f("error", "bad_glance_tile", where,
                           "a scene must be an object with 'rows'"))
        return
    rows = sc.get("rows")
    if not isinstance(rows, list):
        findings.append(_f("error", "bad_glance_tile", where,
                           "a scene needs a 'rows' array of tile rows"))
        return
    widths, lengths = [], []
    for ri, row in enumerate(rows):
        if not isinstance(row, list):
            findings.append(_f("error", "bad_glance_tile", f"{where}.rows[{ri}]",
                               "each row must be an array of tiles"))
            widths.append(0)
            lengths.append(0)
            continue
        widths.append(sum(_span(t) for t in row))
        lengths.append(len(row))
        for ti, t in enumerate(row):
            _validate_glance_tile(t, f"{where}.rows[{ri}][{ti}]", seen_ids, findings)
    # `columns` defaults on-device to the longest row — its tile COUNT, not its
    # summed spans, or an over-wide tile would silently define the grid it
    # overflows and nothing would ever be reported.
    declared = sc.get("columns")
    columns = declared if isinstance(declared, int) and declared > 0 else (max(lengths) if lengths else 0)
    if not columns:
        return
    for ri, row in enumerate(rows):
        if not isinstance(row, list):
            continue
        for ti, t in enumerate(row):
            span = _span(t)
            if span > columns:
                findings.append(_f("warn", "bad_glance_span", f"{where}.rows[{ri}][{ti}]",
                                   f"span {span} is wider than the scene's {columns} "
                                   f"column(s) — it is clamped when rendered"))
        if widths[ri] > columns:
            findings.append(_f("warn", "bad_glance_span", f"{where}.rows[{ri}]",
                               f"row spans {widths[ri]} column(s) but the scene has "
                               f"{columns} — the overflow is dropped"))


def _span(t) -> int:
    span = t.get("span") if isinstance(t, dict) else None
    return span if isinstance(span, int) and not isinstance(span, bool) and span > 0 else 1


def _validate_glance_controls(controls, seen_ids, findings):
    from .glance import CONTROL_KINDS
    for i, c in enumerate(controls):
        where = f"glance.controls[{i}]"
        if not isinstance(c, dict):
            findings.append(_f("error", "bad_glance_control", where,
                               "a glance control must be an object"))
            continue
        kind = c.get("kind", "button")
        if kind not in CONTROL_KINDS:
            findings.append(_f("warn", "bad_glance_control", where,
                               f"unknown control kind '{kind}'; expected one of "
                               f"{list(CONTROL_KINDS)}"))
        _glance_ref(c.get("control"), where, "control", seen_ids, findings)
        _glance_ref(c.get("valueControl"), where, "valueControl", seen_ids, findings)
        if kind in ("cycle", "step", "set") and not c.get("control"):
            findings.append(_f("error", "bad_glance_control", where,
                               f"a '{kind}' drives a layout control — it needs "
                               f"'control'; without one a press does nothing"))
        if kind == "cycle":
            states = c.get("states")
            if not isinstance(states, list) or len(states) < 2:
                findings.append(_f("error", "bad_glance_control", where,
                                   "a 'cycle' needs at least two states to cycle through"))
        if "delta" in c and (isinstance(c["delta"], bool) or not isinstance(c["delta"], (int, float))):
            findings.append(_f("error", "bad_glance_control", where,
                               f"delta must be a number, got {c['delta']!r}"))


def _validate_glance(glance: dict, seen_ids: dict, findings: list) -> None:
    from .glance import (ISLAND_REGIONS, ISLAND_TILE_REGIONS, LIVE_TIERS,
                         WIDGET_FAMILIES)
    # hero/slots surface an EXISTING control's value, so those ids must exist.
    # (`glance.controls[]` are standalone surface controls with their own ids — a
    # Control Center button, not a reference — so only their `control` is checked.)
    refs: list[str] = []
    if isinstance(glance.get("hero"), str):
        refs.append(glance["hero"])
    for gid in (glance.get("slots") or []):
        if isinstance(gid, str):
            refs.append(gid)
    for gid in refs:
        if gid not in seen_ids:
            findings.append(_f("warn", "bad_glance", "glance",
                               f"glance hero/slot references control id '{gid}' that isn't "
                               f"in the layout"))

    controls = glance.get("controls")
    if isinstance(controls, list):
        _validate_glance_controls(controls, seen_ids, findings)

    widgets = glance.get("widgets")
    if isinstance(widgets, list):
        for i, w in enumerate(widgets):
            where = f"glance.widgets[{i}]"
            if not isinstance(w, dict):
                findings.append(_f("error", "bad_glance_tile", where,
                                   "a widget must be an object"))
                continue
            families = w.get("families")
            if isinstance(families, list):
                for fam in families:
                    if fam not in WIDGET_FAMILIES:
                        findings.append(_f("warn", "bad_glance_family", where,
                                           f"unknown widget family '{fam}'; expected "
                                           f"one of {list(WIDGET_FAMILIES)}"))
            if w.get("scene") is not None:
                _validate_glance_scene(w["scene"], f"{where}.scene", seen_ids, findings)
            for fam in WIDGET_FAMILIES:
                if w.get(fam) is not None:
                    _validate_glance_scene(w[fam], f"{where}.{fam}", seen_ids, findings)

    isl = glance.get("island")
    if isinstance(isl, dict):
        for region in ISLAND_TILE_REGIONS:
            value = isl.get(region)
            if value is None:
                continue
            if isinstance(value, dict) and "rows" in value:
                findings.append(_f("warn", "bad_glance_island", f"glance.island.{region}",
                                   f"'{region}' shows exactly one tile — a scene here is "
                                   f"reduced to its first tile"))
                _validate_glance_scene(value, f"glance.island.{region}", seen_ids, findings)
            else:
                _validate_glance_tile(value, f"glance.island.{region}", seen_ids, findings)
        expanded = isl.get("expanded")
        if isinstance(expanded, dict):
            for region in ISLAND_REGIONS:
                value = expanded.get(region)
                if value is None:
                    continue
                where = f"glance.island.expanded.{region}"
                if region == "bottom" or (isinstance(value, dict) and "rows" in value):
                    _validate_glance_scene(value, where, seen_ids, findings)
                else:
                    _validate_glance_tile(value, where, seen_ids, findings)

    if glance.get("lockScreen") is not None:
        _validate_glance_scene(glance["lockScreen"], "glance.lockScreen", seen_ids, findings)

    live = glance.get("live")
    if isinstance(live, dict) and live.get("tier") is not None:
        if live["tier"] not in LIVE_TIERS:
            findings.append(_f("warn", "bad_glance_live", "glance.live",
                               f"unknown tier '{live['tier']}'; expected one of "
                               f"{list(LIVE_TIERS)} — the app falls back to 'fresh'"))


def _is_placeholder(v) -> bool:
    """A template slot like "<your-token>" is not a credential (samples ship with it)."""
    return isinstance(v, str) and len(v) > 2 and v.startswith("<") and v.endswith(">")


_ROOM_SLOTS = {"e2eeKey": "{{secret:room}}", "token": "{{secret:token}}"}


def _scan_tree(layout: dict, findings: list) -> None:
    """One iterative pass over the whole document for value-level hazards."""
    secret_paths = set()
    conn = layout.get("connection")
    if isinstance(conn, dict):
        for k in ("token", "e2eeKey", "k", "refresh"):
            if (conn.get(k) and not _is_placeholder(conn.get(k))
                    and conn.get(k) != _ROOM_SLOTS.get(k)):
                secret_paths.add(f"connection.{k}")
    srcs = layout.get("sources")
    if isinstance(srcs, dict):
        for name, src in srcs.items():
            if not isinstance(src, dict):
                continue
            for k in ("password", "token", "apiKey"):
                if src.get(k) and not (_is_placeholder(src.get(k)) or is_placeholder_only(src.get(k))):
                    secret_paths.add(f"sources.{name}.{k}")
            headers = src.get("headers")
            if isinstance(headers, dict):
                for hk, hv in headers.items():
                    if (any(w in str(hk).lower() for w in ("authorization", "token", "key", "secret", "cookie"))
                            and not (_is_placeholder(hv) or is_placeholder_only(hv))):
                        secret_paths.add(f"sources.{name}.headers.{hk}")
    for path in sorted(secret_paths):
        fix = ("; write {{secret:name}} and declare it in 'secrets' (the phone keeps the "
               "value in its Keychain)" if path.startswith("sources.") else "")
        slot = _ROOM_SLOTS.get(path.rsplit(".", 1)[-1]) if path.startswith("connection.") else None
        if slot:
            fix = (f"; write {slot} instead: carterkit fills it from the hub credential on "
                   "every send, so the layout can be committed")
        findings.append(_f("warn", "embedded_secret", path,
                           "a credential is embedded in the layout — anyone who receives "
                           "this JSON (share, export, MCP readback) receives the secret" + fix))

    stack: list[tuple[Any, str, int, Optional[str]]] = [(layout, "root", 0, None)]
    seen_urls = 0
    blobs = 0
    while stack:
        node, path, depth, key = stack.pop()
        if depth > 64:
            findings.append(_f("error", "too_deep", path, "document nests deeper than 64 levels"))
            continue
        if isinstance(node, dict):
            _check_object_bounds(node, path, findings)
            for k, v in node.items():
                sub = f"{path}.{k}"
                if k == "extensions":
                    continue            # opaque tool data; bounded by _validate_extensions
                if path == "root.connection" and k in ("url", "baseURL") and isinstance(v, str):
                    _check_socket_url(v, sub, findings)
                elif isinstance(v, str) and k in _URL_KEYS and depth > 0 and path != "root.connection":
                    seen_urls += 1
                    if seen_urls <= 500:
                        _check_url(v, sub, findings)
                stack.append((v, sub, depth + 1, k))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                stack.append((v, f"{path}[{i}]", depth + 1, key))
        elif isinstance(node, float):
            if math.isnan(node) or math.isinf(node):
                findings.append(_f("error", "non_finite", path,
                                   f"{node!r} is not valid JSON — the app's decoder rejects the whole layout"))
        elif isinstance(node, str):
            blob = _blob_finding(node, key, path) if blobs < 50 else None
            if blob:
                blobs += 1
                findings.append(blob)
            if (key in ("url", "baseURL") and node[:11].lower() == "data:image/") or (
                    key == "model" and node[:5] == "data:"):
                continue            # the app's own cap for these is MAX_DATA_IMAGE
            size = len(node.encode("utf-8"))
            if size > MAX_STRING:
                findings.append(_f("error", "long_string", path,
                                   f"string is {size} UTF-8 bytes (> {MAX_STRING}); a push is refused "
                                   f"and a disk load truncates it"))


def _is_num(v) -> TypeGuard[float]:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_object_bounds(node: dict, path: str, findings: list) -> None:
    """Per-object device bounds the renderer would trap or spin on (LayoutSanitizer)."""
    if ".theme" not in path and not path.endswith("theme"):
        for k in _TIMER_KEYS & set(node):
            v = node[k]
            if not (_is_num(v) and v == v):
                continue
            if k in _OFF_TIMER_KEYS and v == 0:
                continue  # documented 0 = off (carousel autoAdvance, web webRefreshInterval)
            floor = _timer_floor(k, path)
            if v < floor:
                findings.append(_f("error", "bad_timer", f"{path}.{k}",
                                   f"timer {v}s is below the {floor}s floor; a push is "
                                   f"refused and a disk load raises it"))
    lo, hi = node.get("minLines"), node.get("maxLines")
    if _is_num(lo) and _is_num(hi) and lo > hi:
        findings.append(_f("error", "bad_range", path,
                           f"minLines {lo} > maxLines {hi} (crashes the renderer); a push "
                           f"is refused and a disk load swaps them"))


def _bad_port(value: str, path: str, findings: list) -> bool:
    """A port outside 1...65535 (LayoutSanitizer.portRange): the app refuses the URL whatever its scheme."""
    try:
        port = urlsplit(value).port
    except ValueError:                           # out of 0...65535 or not a number
        port = -1
    if port is None or 1 <= port <= 65535:
        return False
    findings.append(_f("error", "bad_url", path, "URL port is outside 1...65535"))
    return True


def _check_socket_url(value: str, path: str, findings: list) -> None:
    """connection.url: the phone only dials ws:// or wss:// there."""
    if not value or "{{" in value:
        return
    scheme = urlsplit(value).scheme.lower()
    if scheme and scheme not in ("ws", "wss"):
        findings.append(_f("error", "bad_url", path,
                           f"connection URL scheme {scheme!r} is not allowed; use ws or wss"))
        return
    _bad_port(value, path, findings)


#: document-contract.md#Assets: reserved, never resolved today (carter-5q1y).
RESERVED_ASSET_SCHEME = "asset"
#: Soft budget for one inline data:image URL. The hard cap (maxDataImageBytes) refuses
#: a push; above this the layout still loads but every sync, share and readback carries
#: the blob. Read from the contract Limits table when it names one; 64 KB is provisional
#: until measured (ROADMAP pushback 10: soft tiers come from perf measurement).
SOFT_DATA_IMAGE = LIMITS["softDataImageBytes"]


def _check_url(value: str, path: str, findings: list) -> None:
    if not value or "{{" in value:              # templated at runtime; scheme unknown here
        return
    if value[:11].lower() == "data:image/":     # the one allowed inline blob (see _blob_finding)
        return
    if value.startswith("/") or "://" not in value and ":" not in value.split("/", 1)[0]:
        return                                  # a relative path against a source baseURL
    scheme = urlsplit(value).scheme.lower()
    if _bad_port(value, path, findings):
        return
    if ".sources." in path and path.endswith(".url"):    # a source's broker URL (LayoutSanitizer: brokerSchemes)
        if scheme not in _BROKER_SCHEMES:
            findings.append(_f("error", "bad_url", path,
                               f"broker URL scheme {scheme or '(none)'!r} is not allowed; use one of "
                               f"{sorted(_BROKER_SCHEMES)}"))
        return
    if scheme in SAFE_URL_SCHEMES:
        return
    if scheme == RESERVED_ASSET_SCHEME:
        findings.append(_f("warn", "reserved_scheme", path,
                           "asset:// is reserved for a future package asset store — no app "
                           "resolves it yet (it shows a placeholder); link an https URL"))
        return
    if scheme in _WARN_URL_SCHEMES:
        findings.append(_f("warn", "bad_url", path,
                           f"plain http URL — data and any credentials travel in the clear"))
        return
    findings.append(_f("error", "bad_url", path,
                       f"URL scheme {scheme or '(none)'!r} is not allowed here; use one of "
                       f"{sorted(SAFE_URL_SCHEMES | _WARN_URL_SCHEMES)}"))


def _collect_source_refs(children, sources, referenced):
    """Record every source a binding references — explicitly (`source:`) or implicitly
    (an mqtt/http binding with no `source` but exactly one declared source of that kind)."""
    for ch in children:
        if not isinstance(ch, dict):
            continue
        if ch.get("type") == "group":
            _collect_source_refs(ch.get("children") or [], sources, referenced)
            continue
        bindings = list(ch.get("sync") or [])
        for akey in ("action", "longPressAction") + SECONDARY_ACTION_KEYS:
            a = ch.get(akey)
            if isinstance(a, dict):
                bindings.append(a)
        for b in bindings:
            if not isinstance(b, dict):
                continue
            method = b.get("method")
            if method not in ("mqtt", "http", "local"):
                continue
            ref = b.get("source")
            if ref:
                referenced.add(ref)
            else:
                kind = [n for n, k in sources.items() if k == method]
                if len(kind) == 1:
                    referenced.add(kind[0])


def _grid_findings(children, cols, rows, where, findings, mode=None, scroll=None):
    # A `flow`-mode grid stacks its children vertically and ignores 2-D position/span
    # (controlHeight-driven) — the app never bounds-checks or overlap-checks it, so we
    # must not either (see the grid mode:flow gotcha). Only 2-D grids get placement lint.
    if mode == "flow":
        return
    for issue in gridmod.validate_placement(children, cols, rows, scroll):
        ids = issue.get("ids") or [issue.get("id")]
        findings.append(_f("error", issue["kind"], where,
                           f"{', '.join(str(i) for i in ids)}: {issue['detail']}"))


def _validate_form(form, spot, findings):
    def error(message):
        findings.append(_f("error", "bad_form", spot, message))
    if not isinstance(form, dict):
        error("form must be an object")
        return
    fields = form.get("fields")
    if fields is None:
        return
    if not isinstance(fields, dict):
        error("form.fields must be an object")
        return
    allowed = {"required", "min", "max", "minLength", "maxLength", "oneOf", "kind"}
    for field, rules in fields.items():
        if not isinstance(rules, dict):
            error(f"form field {field}: rules must be an object")
            continue
        for key, value in rules.items():
            if key not in allowed:
                error(f"form field {field}: unknown validator {key}")
            elif value is None:
                continue
            elif key == "kind" and value not in ("integer", "number", "date", "email", "url"):
                error(f"form field {field}: unknown kind {value!r}")
            elif key == "required" and not isinstance(value, bool):
                error(f"form field {field}: required must be true or false")
            elif key in ("min", "max") and (not isinstance(value, (int, float)) or isinstance(value, bool)):
                error(f"form field {field}: {key} must be a number")
            elif key in ("minLength", "maxLength") and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
                error(f"form field {field}: {key} must be a nonnegative integer")
            elif key == "oneOf" and not isinstance(value, list):
                error(f"form field {field}: oneOf must be an array")


def _validate_child(ch, catalog, where, findings, seen_ids, sources=None, depth=1, counter=None):
    if not isinstance(ch, dict):
        findings.append(_f("error", "structure", where, "child must be an object"))
        return
    if counter is not None:
        counter["n"] += 1
        if counter["n"] > MAX_CONTROLS:
            return                      # counted and reported once at the root
    # `depth` is 1 for a tab's own children, so the child's nesting is depth - 1.
    if depth - 1 > MAX_DEPTH:
        findings.append(_f("error", "too_deep", where,
                           f"groups nest deeper than {MAX_DEPTH} levels — the app refuses it on "
                           f"push and renders a stored copy as a 'Nested too deeply' placeholder"))
        return
    sources = sources or {}
    ctype = ch.get("type")
    cid = ch.get("id")
    spot = f"{where}/{cid or ctype or '?'}"

    if not ctype:
        findings.append(_f("error", "missing_field", spot, "control missing 'type'"))
    if not cid:
        findings.append(_f("error", "missing_field", spot, "control missing 'id'"))
    elif cid in seen_ids:
        findings.append(_f("error", "duplicate_id", spot,
                           f"id '{cid}' already used at {seen_ids[cid]}"))
    elif cid:
        seen_ids[cid] = spot
    if ctype != "group":
        _hosted_ids(ch, spot, findings, seen_ids)

    # `visible` / `enabled`: the conditions-v2 tree (conditions.py mirrors the device).
    for ckey in ("visible", "enabled"):
        if ckey in ch:
            check_condition(ch[ckey], f"{spot}.{ckey}", findings)

    if ctype == "group":
        for k in ch:
            if k not in GROUP_FIELDS:
                findings.append(_f("warn", "unknown_field", spot,
                                   f"group: unknown field '{k}'{_EXT_HINT}"))
        _validate_extensions(ch.get("extensions"), f"{spot}.extensions", findings)
        if ch.get("form") is not None:
            _validate_form(ch["form"], spot, findings)
        sub_children = ch.get("children") or []
        if not isinstance(sub_children, list):
            findings.append(_f("error", "structure", spot, "group 'children' must be an array"))
            return
        g = ch.get("grid")
        cols, rows = _grid_dims(g, spot, findings)
        _grid_reflow(g, spot, findings)
        _placement_variants(ch, spot, findings)
        _grid_findings(sub_children, cols, rows, spot, findings,
                       g.get("mode") if isinstance(g, dict) else None,
                       g.get("scroll") if isinstance(g, dict) else None)
        for sub in sub_children:
            _validate_child(sub, catalog, spot, findings, seen_ids, sources, depth + 1, counter)
        return

    # Containers (carousel/flipCard/accordion panels, longPressGroup, canvas items) nest
    # like groups on the device — one limit everywhere (carter-7np).
    if _hosted_too_deep(ch, depth):
        findings.append(_f("error", "too_deep", spot,
                           f"groups/containers nest deeper than {MAX_DEPTH} levels — the app refuses this"))

    if not ctype:
        return
    entry = catalog.get(ctype)
    if entry is None:
        findings.append(_f("error", "unknown_type", spot, f"unknown control type '{ctype}'"))
        return

    _validate_extensions(ch.get("extensions"), f"{spot}.extensions", findings)
    _placement_variants(ch, spot, findings)
    fields = {f["name"]: f for f in entry.get("fields", [])}
    theme_names = {f["name"] for f in entry.get("themeFields", [])}
    allowed = SHARED_FIELDS | set(fields) | theme_names

    # A field its doc files under a group object is read only inside that object: at the top level of the control
    # the app ignores it (a pin board with top-level `items` comes up empty). `build.*` nests it; hand-written JSON
    # is told here. A name that is also a top-level field, or a field of an array element, is left alone.
    top_level = {f["name"] for f in entry.get("fields", []) if not f.get("group")}
    grouped = {f["name"]: f["group"] for f in entry.get("fields", [])
               if f.get("group") and "." not in f["group"] and f["name"] not in top_level}

    for k, v in ch.items():
        if k not in allowed:
            findings.append(_f("warn", "unknown_field", spot,
                               f"{ctype}: unknown field '{k}'{_EXT_HINT}"))
            continue
        if k in grouped:
            findings.append(_f("warn", "misplaced_field", spot,
                               f"{ctype}: '{k}' belongs inside '{grouped[k]}' "
                               f"({grouped[k]}: {{\"{k}\": ...}}); at the top level the app ignores it"))
            continue
        if k == "unit":
            _unit_findings(ctype, v, spot, findings)
        if k == "colors":
            _colors_findings(ctype, v, entry, spot, findings)
        fd = fields.get(k)
        if k == "type" and v == ctype:
            continue                             # the control's own type; a series field of a chart has the same name
        if fd and fd.get("type") == "enum" and fd.get("values") and isinstance(v, str):
            # The app never rejects a layout for an unrecognized enum — it renders the
            # control with the field's default (e.g. CARGauge treats anything != "full"
            # as half). So this is a WARNING, not an error. Parameterized values like
            # `formatValue: "decimal:2"` (decimal with N places) match on their base token.
            base = v.split(":", 1)[0]
            if v not in fd["values"] and base not in fd["values"]:
                findings.append(_f("warn", "bad_enum", spot,
                                   f"{ctype}.{k} = '{v}' is not one of {fd['values']} — "
                                   f"the app will fall back to the default"))
    _validate_default_value(ch.get("defaultValue"), ctype, spot, findings)
    _validate_relative_format(ch, ctype, spot, findings)
    _validate_bindings(ch, ctype, spot, findings, sources)


def _hosted(node, depth):
    """(child, depth) pairs `node` (sitting in a children array at `depth`) hosts, counted
    like the app's LayoutSanitizer: each container is ONE level — a group's or a panel's
    `children` (the `panels` array itself is only a hop), a longPressGroup's `children`
    and `canvasConfig.items` — matching the renderer's one `depth + 1` per spawn."""
    out = []
    if node.get("type") == "group":
        subs = node.get("children")
        return [(c, depth + 1) for c in subs] if isinstance(subs, list) else []
    panels = node.get("panels")
    if isinstance(panels, list):
        for p in panels:
            if isinstance(p, dict) and isinstance(p.get("children"), list):
                out += [(c, depth + 1) for c in p["children"]]
    lpg = node.get("longPressGroup")
    if isinstance(lpg, dict) and isinstance(lpg.get("children"), list):
        out += [(c, depth + 1) for c in lpg["children"]]
    cc = node.get("canvasConfig")
    if isinstance(cc, dict) and isinstance(cc.get("items"), list):
        out += [(it["control"], depth + 1) for it in cc["items"]
                if isinstance(it, dict) and isinstance(it.get("control"), dict)]
    return out


def _hosted_too_deep(node, depth):
    """True when anything a container hosts has more than MAX_DEPTH enclosing levels
    (`depth - 1`, as in `_validate_child`). Stops at the limit, so a hostile chain costs
    at most MAX_DEPTH + 1 frames."""
    for sub, d in _hosted(node, depth):
        if not isinstance(sub, dict):
            continue
        if d - 1 > MAX_DEPTH or _hosted_too_deep(sub, d):
            return True
    return False


#: Controls whose value is a JSON document: a `defaultValue` object/array is their dataset
#: (the app stores it as the encoded string). Mirrors ControlType.jsonDocumentTypes (CAR-TER LayoutSanitizer.swift),
#: which gained keyValue (aif-2hguq.6) and model3d; tests/test_default_value.py checks control-def.md's seed table.
_JSON_DOCUMENT_TYPES = {"chart", "pieChart", "heatmap", "radar", "boxPlot", "gantt", "sankey",
                        "treemap", "chord", "sortboard", "pinboard", "canvas", "map", "graph",
                        "cardList", "model3d", "keyValue", "touchpad"}


def _validate_default_value(dv, ctype, spot, findings):
    """control-def.md#defaultValue per type: scalars everywhere; an array/object seed only on
    buffer (sparkline/list/logConsole) and dataset controls. The app drops any other seed on
    load with a repair note (carter-7vs), so this is a warning."""
    if not isinstance(dv, (list, dict)):
        return
    if ctype in ("sparkline", "statTile"):
        ok = isinstance(dv, list) and any(_is_number(v) for v in dv) \
            and all(v is None or _is_number(v) for v in dv)
        need = "an array of numbers"
    elif ctype == "list":
        ok = isinstance(dv, list) and all(isinstance(v, dict) for v in dv)
        need = "an array of row objects"
    elif ctype == "logConsole" or ctype in _JSON_DOCUMENT_TYPES:
        ok, need = True, ""
    else:
        ok, need = False, "a bool, number or string"
    if not ok:
        findings.append(_f("warn", "bad_default_value", spot,
                           f"{ctype}.defaultValue should be {need} — the app drops this seed on load"))
    elif len(json.dumps(dv, separators=(",", ":"))) > 4096:
        findings.append(_f("warn", "bad_default_value", spot,
                           f"{ctype}.defaultValue seed is over 4 KB encoded — the app drops it on load"))


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


#: `formatValue` tokens that read the value as a DATE ("4 days ago", "Today").
RELATIVE_FORMATS = {"relative", "relative:day"}
#: Controls whose readout renders a relative date (label; its glance/widget slot
#: follows the same control). Numeric controls treat the value as a number.
_RELATIVE_TYPES = {"label"}


def _validate_relative_format(ch, ctype, spot, findings):
    """Lint the time-since formats (`formatValue: "relative"` / `"relative:day"`):
    a misspelled variant silently falls back to the raw value, and a numeric control
    (gauge, slider, …) cannot draw a date. `placeholder` only matters with them."""
    fmt = ch.get("formatValue")
    if not isinstance(fmt, str) or not fmt.startswith("relative"):
        return
    if fmt not in RELATIVE_FORMATS:
        findings.append(_f("warn", "bad_relative_format", spot,
                           f"{ctype}.formatValue = '{fmt}' — use 'relative' or 'relative:day'; "
                           f"the app shows the raw value otherwise"))
        return
    if ctype not in _RELATIVE_TYPES:
        findings.append(_f("warn", "relative_format_type", spot,
                           f"{ctype}.formatValue = '{fmt}' — relative dates render on a label "
                           f"(and its widget slot); a {ctype} reads its value as a number"))


def _hosted_ids(ch, spot, findings, seen_ids):
    """A container's `panels[].children` and a `longPressGroup`'s `children` share the
    layout's id namespace (carter-1o0: they key values and sync like grid children;
    the app refuses a duplicate on the wire and renames it on disk). Identity only:
    the panel/popup objects' own ids stay local, like canvas item ids."""
    hosts = []
    panels = ch.get("panels")
    if isinstance(panels, list):
        hosts += [(p.get("children"), f"{spot}/panels[{i}]")
                  for i, p in enumerate(panels) if isinstance(p, dict)]
    popup = ch.get("longPressGroup")
    if isinstance(popup, dict):
        hosts.append((popup.get("children"), f"{spot}/longPressGroup"))
    cc = ch.get("canvasConfig")
    items = cc.get("items") if isinstance(cc, dict) else None
    for i, it in enumerate(items if isinstance(items, list) else []):
        if isinstance(it, dict) and isinstance(it.get("control"), dict):
            hosts.append(([it["control"]], f"{spot}/canvasConfig.items[{i}]"))
    for kids, where in hosts:
        if isinstance(kids, list):
            _claim_ids(kids, where, findings, seen_ids)


def _claim_ids(children, where, findings, seen_ids):
    """Document-order id claims for hosted children (groups and nested hosts included)."""
    for sub in children:
        if not isinstance(sub, dict):
            continue
        sid, stype = sub.get("id"), sub.get("type")
        sspot = f"{where}/{sid or stype or '?'}"
        if not sid:
            findings.append(_f("error", "missing_field", sspot, "control missing 'id'"))
        elif sid in seen_ids:
            findings.append(_f("error", "duplicate_id", sspot,
                               f"id '{sid}' already used at {seen_ids[sid]}"))
        else:
            seen_ids[sid] = sspot
        if stype == "group":
            if isinstance(sub.get("children"), list):
                _claim_ids(sub["children"], sspot, findings, seen_ids)
        else:
            _hosted_ids(sub, sspot, findings, seen_ids)


def identity_ids(layout: dict) -> dict[str, str]:
    """The layout's own ids (id -> where), the namespace a dynamic deck may not reuse:
    tab children through groups, container panels and long-press popups, minus the
    content of `dynamic` groups (a deck replaces it; the group's own id counts)."""
    out: dict[str, str] = {}

    def walk(children, where):
        for ch in children or []:
            if not isinstance(ch, dict):
                continue
            cid = ch.get("id")
            spot = f"{where}/{cid or ch.get('type') or '?'}"
            if cid and cid not in out:
                out[cid] = spot
            if ch.get("type") == "group":
                if not ch.get("dynamic") and isinstance(ch.get("children"), list):
                    walk(ch["children"], spot)
                continue
            for i, p in enumerate(ch.get("panels") or []):
                if isinstance(p, dict) and isinstance(p.get("children"), list):
                    walk(p["children"], f"{spot}/panels[{i}]")
            popup = ch.get("longPressGroup")
            if isinstance(popup, dict) and isinstance(popup.get("children"), list):
                walk(popup["children"], f"{spot}/longPressGroup")
            cc = ch.get("canvasConfig")
            for i, it in enumerate(cc.get("items") or [] if isinstance(cc, dict) else []):
                if isinstance(it, dict) and isinstance(it.get("control"), dict):
                    walk([it["control"]], f"{spot}/canvasConfig.items[{i}]")

    for ti, tab in enumerate((layout or {}).get("tabs") or []):
        if isinstance(tab, dict) and isinstance(tab.get("children"), list):
            walk(tab["children"], f"tab[{ti}]")
    return out


# Transports whose sync/action carry a transport address (topic/path) instead of a
# MeshSocket `event` — these are APP-side runtimes (see sources.md / sensors.md).
_ADDRESSED_METHODS = {"mqtt", "http", "sensor", "local", "derive"}


def _validate_bindings(ch, ctype, spot, findings, sources=None):
    """Shape-check the data bindings across every transport (`method`): MeshSocket
    syncs need a `valuePath` and actions need a relay `event`; MQTT/HTTP/sensor carry
    a transport address instead (topic / path|url / sensor name) and no `event`."""
    sources = sources or {}
    sync = ch.get("sync")
    if sync is not None:
        if not isinstance(sync, list):
            findings.append(_f("warn", "bad_sync", spot, f"{ctype}.sync should be a list"))
        else:
            for i, s in enumerate(sync):
                _validate_sync_entry(s, ctype, spot, i, findings, sources)
    for akey in ("action", "longPressAction"):
        a = ch.get(akey)
        if a is None:
            continue
        if not isinstance(a, dict):
            findings.append(_f("error", "bad_action", spot, f"{ctype}.{akey} must be an object"))
            continue
        _validate_action_entry(a, ctype, akey, spot, findings, sources)
    # A touch pad's per-gesture actions (touchpadConfig.events) are actions like any other.
    events = (ch.get("touchpadConfig") or {}).get("events") if isinstance(ch.get("touchpadConfig"), dict) else None
    for gesture, a in (events.items() if isinstance(events, dict) else ()):
        if not isinstance(a, dict):
            findings.append(_f("error", "bad_action", spot,
                               f"{ctype}.touchpadConfig.events.{gesture} must be an action object"))
        else:
            _validate_action_entry(a, ctype, f"touchpadConfig.events.{gesture}", spot, findings, sources)
    # Secondary action carriers ride the same rules (SECONDARY_ACTION_KEYS).
    for akey in SECONDARY_ACTION_KEYS:
        a = ch.get(akey)
        if isinstance(a, dict):
            _validate_action_entry(a, ctype, akey, spot, findings, sources)


def _source_ref_findings(binding, method, spot, ctype, what, findings, sources):
    """An mqtt/http binding's optional `source:` must name a declared source of that
    kind; with several sources of the kind, `source` is required (sources.md rule)."""
    declared = [n for n, k in sources.items() if k == method]
    ref = binding.get("source")
    if ref is not None:
        if ref not in sources:
            findings.append(_f("error", "unknown_source", spot,
                               f"{ctype}.{what}: source '{ref}' is not declared in top-level 'sources'"))
        elif sources[ref] != method:
            findings.append(_f("error", "bad_source", spot,
                               f"{ctype}.{what}: source '{ref}' is {sources[ref]}, not {method}"))
    elif method in ("mqtt", "local") and len(declared) != 1:
        # HTTP can use an absolute `url` with no source at all; MQTT always needs a broker
        # and a local binding always needs a declared store (there is nothing else to read).
        detail = (f"no {method} source declared" if not declared
                  else f"{len(declared)} {method} sources declared — name one with 'source'")
        findings.append(_f("error" if method == "local" else "warn", "bad_source", spot,
                           f"{ctype}.{what}: {detail}"))


def _local_schema_for(binding, sources):
    """The normalized local-source schema a binding resolves to (explicit `source`, else
    the single declared local source), or None when it cannot be resolved — the source
    reference findings already explain why."""
    schemas = getattr(sources, "local", {})
    ref = binding.get("source")
    if ref is not None:
        return schemas.get(ref)
    return next(iter(schemas.values())) if len(schemas) == 1 else None


def _local_problems(problems, kind, spot, prefix, findings):
    for sev, msg in problems:
        findings.append(_f(sev, kind, spot, f"{prefix}: {msg}"))


#: sync.md `staleAfter` max; the app clamps above it (SyncDefinition.maxStaleAfter).
MAX_STALE_AFTER = 86400


def _check_stale_after(v, where, label, findings):
    """`staleAfter` seconds (sync entry or layout `liveness`). The app never refuses a
    layout over it: a non-number or negative value is dropped (no staleness) and a
    value over MAX_STALE_AFTER is clamped, so both are warnings (carter-avv)."""
    if v is None:
        return
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v \
            or v in (float("inf"), float("-inf")) or v < 0:
        findings.append(_f("warn", "bad_stale_after", where,
                           f"{label} = {v!r} must be a number of seconds >= 0 "
                           f"(0 opts out) — the app ignores it"))
    elif v > MAX_STALE_AFTER:
        findings.append(_f("warn", "bad_stale_after", where,
                           f"{label} = {v} is over {MAX_STALE_AFTER} s (a day) — "
                           f"the app clamps it to {MAX_STALE_AFTER}"))


def _validate_liveness(lv, findings):
    """Layout-wide `liveness: {staleAfter}` default (layout-config.md#Liveness)."""
    if lv is None:
        return
    if not isinstance(lv, dict):
        findings.append(_f("warn", "bad_liveness", "root.liveness",
                           "'liveness' must be an object like {\"staleAfter\": 120} — "
                           "the app ignores it"))
        return
    for k in lv:
        if k != "staleAfter":
            findings.append(_f("warn", "unknown_field", "root.liveness",
                               f"unknown liveness key '{k}' (only 'staleAfter')"))
    _check_stale_after(lv.get("staleAfter"), "root.liveness", "liveness.staleAfter", findings)


def _validate_sync_entry(s, ctype, spot, i, findings, sources):
    if not isinstance(s, dict):
        findings.append(_f("warn", "bad_sync", spot, f"{ctype}.sync[{i}] must be an object"))
        return
    _check_stale_after(s.get("staleAfter"), spot, f"{ctype}.sync[{i}].staleAfter", findings)
    method = s.get("method", "meshsocket")
    if method == "player":            # the layout's audio player: `key` names a reading (audio.md)
        keys = _player_keys()
        if s.get("key") not in keys:
            findings.append(_f("warn", "bad_sync", spot,
                               f"{ctype}.sync[{i}] method 'player' needs a 'key' "
                               f"({', '.join(keys)}), got {s.get('key')!r}"))
        return
    if method == "sensor":
        if not s.get("sensor"):
            findings.append(_f("warn", "bad_sync", spot,
                               f"{ctype}.sync[{i}] method 'sensor' needs a 'sensor' name"))
        elif "{{" not in str(s["sensor"]):
            wrong = _sensors.problem(s["sensor"])
            if wrong:
                findings.append(_f("warn", "bad_sync", spot, f"{ctype}.sync[{i}]: {wrong}"))
        return
    if method == "mqtt":
        if not s.get("topic"):
            findings.append(_f("error", "bad_sync", spot,
                               f"{ctype}.sync[{i}] mqtt sync needs a 'topic'"))
        _source_ref_findings(s, "mqtt", spot, ctype, f"sync[{i}]", findings, sources)
        return          # valuePath optional (bare payloads bind directly)
    if method == "http":
        if not (s.get("path") or s.get("url")):
            findings.append(_f("error", "bad_sync", spot,
                               f"{ctype}.sync[{i}] http sync needs a 'path' or 'url'"))
        _source_ref_findings(s, "http", spot, ctype, f"sync[{i}]", findings, sources)
        return          # valuePath optional
    if method == "local":
        _validate_local_sync(s, ctype, spot, i, findings, sources)
        return
    if method == "derive":
        # Computed on the phone (derive.md): no frame, so no valuePath. Whether `from`
        # names a declared derive id is checked layout-wide in _validate_derive.
        frm = s.get("from")
        if not isinstance(frm, str) or not frm:
            findings.append(_f("error", "bad_sync", spot,
                               f"{ctype}.sync[{i}] method 'derive' needs 'from' (a derive id)"))
        return
    # MeshSocket (default): a listen needs a valuePath to extract from the frame.
    # logConsole reads the whole frame (text/line/message and level) when valuePath is absent.
    if not s.get("valuePath") and ctype not in _WHOLE_FRAME_SYNC_TYPES:
        findings.append(_f("warn", "bad_sync", spot,
                           f"{ctype}.sync[{i}] is missing a 'valuePath'"))


# Control types whose ControlDocs say a valuePath-less listen reads the whole frame.
_WHOLE_FRAME_SYNC_TYPES = frozenset({"logConsole"})


def _validate_local_sync(s, ctype, spot, i, findings, sources):
    """A `method: local` sync is a query stage over a declared collection or view (see
    local-store.md). The stage is linted against the declared fields so an undeclared
    field, a bad op or an out-of-range limit fails here, not as a `failed` pipe."""
    what = f"{ctype}.sync[{i}]"
    coll = s.get("collection")
    if not isinstance(coll, str) or not coll:
        findings.append(_f("error", "bad_sync", spot, f"{what} local sync needs a 'collection'"))
    for key in ("event", "topic", "url", "path", "sensor"):
        if key in s:
            findings.append(_f("warn", "bad_sync", spot,
                               f"{what}: '{key}' means nothing on a local sync (no wire)"))
    _source_ref_findings(s, "local", spot, ctype, f"sync[{i}]", findings, sources)
    schema = _local_schema_for(s, sources)
    if schema is None or not isinstance(coll, str):
        return
    fields = localmod.fields_for(schema, coll)
    if fields is None:
        findings.append(_f("error", "unknown_collection", spot,
                           f"{what}: '{coll}' is not a collection or view of the local source"))
        return
    stage = {k: s[k] for k in ("where", "groupBy", "aggregate", "orderBy", "limit") if k in s}
    _local_problems(localmod.lint_stage(stage, fields), "bad_stage", spot, what, findings)


_EXPAND_ACTIONS = ("expand", "collapse", "toggleExpand")


_AUDIO_FIELDS = ("hub", "mode", "quality", "commands", "nowPlaying", "normalize")
_AUDIO_NETWORKS = ("local", "wifi", "cellular")
_AUDIO_QUALITIES = ("best", "lossless", "lossy")
_AUDIO_SKIP_SLOTS = ("skipForward", "skipBackward")


@functools.lru_cache(maxsize=1)
def _command_slots() -> tuple:
    """The audio block's command slots, from audio.md's `commandSlots` frontmatter."""
    text = _resources.text("audio.md")
    head = text.split("commandSlots:", 1)[-1].split("\n---", 1)[0]
    return tuple(re.findall(r"^\s*- \{ slot: (\w+)", head, re.M))


def _audio_block_findings(layout: dict, findings: list) -> None:
    """The top-level `audio` block (audio.md). Warnings: the app ignores what it cannot read,
    and then plays nothing or shows no command, without saying why."""
    if "audio" not in layout:
        return
    block, spot = layout["audio"], "audio"

    def warn(detail: str) -> None:
        findings.append(_f("warn", "bad_audio", spot, detail))
    if not isinstance(block, dict):
        return warn("audio must be an object: { \"hub\": \"<hub name>\", ... }")
    if not isinstance(block.get("hub"), str) or not block.get("hub"):
        warn("audio.hub is required: the name of the hub that serves the audio")
    for key in block:
        if key not in _AUDIO_FIELDS:
            warn(f"audio.{key} is not a field of the audio block ({', '.join(_AUDIO_FIELDS)})")
    if "mode" in block and block["mode"] not in ("listen", "remote"):
        warn(f"audio.mode must be 'listen' or 'remote', got {block['mode']!r}")
    quality = block.get("quality")
    if quality is not None and not isinstance(quality, dict):
        warn("audio.quality must be an object: { local, wifi, cellular }")
    for net, rule in (quality.items() if isinstance(quality, dict) else ()):
        if net not in _AUDIO_NETWORKS:
            warn(f"audio.quality.{net} is not a network ({', '.join(_AUDIO_NETWORKS)})")
        elif isinstance(rule, list):
            if not rule or not all(isinstance(r, str) and r for r in rule):
                warn(f"audio.quality.{net} must list rendition ids (a non-empty list of strings)")
        elif rule not in _AUDIO_QUALITIES:
            warn(f"audio.quality.{net} must be {', '.join(_AUDIO_QUALITIES)} or a list of "
                 f"rendition ids, got {rule!r}")
    commands = block.get("commands")
    if commands is not None and commands != "hub" and not isinstance(commands, dict):
        warn("audio.commands must be \"hub\" or an object of command slots")
    slots = _command_slots()
    for slot, value in (commands.items() if isinstance(commands, dict) else ()):
        if slot not in slots:
            warn(f"audio.commands.{slot} is not a command slot ({', '.join(slots)})")
        elif value == "hub":
            continue
        elif not isinstance(value, dict):
            warn(f"audio.commands.{slot} must be \"hub\", an action or {{ \"seconds\": n }}, got {value!r}")
        elif "seconds" in value:
            sec = value["seconds"]
            if slot not in _AUDIO_SKIP_SLOTS:
                warn(f"audio.commands.{slot}: seconds is for skipForward and skipBackward only")
            elif isinstance(sec, bool) or not isinstance(sec, (int, float)) or sec <= 0:
                warn(f"audio.commands.{slot}.seconds must be a number above 0, got {sec!r}")
        elif not (value.get("method") or value.get("event")):
            warn(f"audio.commands.{slot}: an action needs a method or an event")
    now = block.get("nowPlaying")
    if now is not None and not isinstance(now, dict):
        warn("audio.nowPlaying must be an object: { title, subtitle }")
    for key, value in (now.items() if isinstance(now, dict) else ()):
        if key not in ("title", "subtitle"):
            warn(f"audio.nowPlaying.{key} is not read (title, subtitle)")
        elif not isinstance(value, str):
            warn(f"audio.nowPlaying.{key} must be a template string")
    if "normalize" in block and not isinstance(block["normalize"], bool):
        warn("audio.normalize must be true or false")


@functools.lru_cache(maxsize=1)
def _player_keys() -> tuple:
    """The audio player's reading keys, from audio.md's `playerKeys` frontmatter."""
    text = _resources.text("audio.md")
    return tuple(re.findall(r"^\s*- \{ key: ([\w.]+)", text.split("commandSlots:")[0], re.M))
# actions.md "Audio player": `{"method": "player", "verb": ...}` drives the layout's audio block.
_PLAYER_VERBS = ("play", "pause", "toggle", "stop", "next", "previous", "seek", "skip",
                 "like", "dislike", "shuffle", "repeat")


#: Mirrors OpenActionTarget.blockedSchemes in the app (CAR-TER/Glance/OpenActionTarget.swift).
_OPEN_BLOCKED_SCHEMES = {"javascript", "file", "data", "blob", "about"}


def _validate_action_entry(a, ctype, akey, spot, findings, sources):
    method = a.get("method", "meshsocket")
    if method == "local":
        _source_ref_findings(a, "local", spot, ctype, akey, findings, sources)
        _local_problems(localmod.lint_op(a, _local_schema_for(a, sources)), "bad_action", spot,
                        f"{ctype}.{akey}", findings)
        return
    if method == "mqtt":
        if not a.get("topic"):
            findings.append(_f("error", "bad_action", spot,
                               f"{ctype}.{akey} mqtt action needs a 'topic'"))
        _source_ref_findings(a, "mqtt", spot, ctype, akey, findings, sources)
        return
    if method == "http":
        if not (a.get("path") or a.get("url")):
            findings.append(_f("error", "bad_action", spot,
                               f"{ctype}.{akey} http action needs a 'path' or 'url'"))
        _source_ref_findings(a, "http", spot, ctype, akey, findings, sources)
        return
    if method == "player":            # app-local: the layout's audio player, no transport
        verb = a.get("verb")
        if verb not in _PLAYER_VERBS:
            findings.append(_f("error", "bad_action", spot,
                               f"{ctype}.{akey} player action needs a 'verb' "
                               f"({', '.join(_PLAYER_VERBS)}), got {verb!r}"))
        return
    if method == "open":              # app-local: open a URL (mirrors OpenActionTarget.blockedSchemes)
        url = a.get("url")
        if not (isinstance(url, str) and url.strip()):
            findings.append(_f("error", "bad_action", spot,
                               f"{ctype}.{akey} open action needs a 'url'"))
            return
        url = url.strip()
        scheme = urlsplit(url).scheme.lower() if "{{" not in url else ""
        if scheme in _OPEN_BLOCKED_SCHEMES:
            findings.append(_f("error", "bad_action", spot,
                               f"{ctype}.{akey} open url scheme {scheme!r} is not allowed"))
        elif scheme in ("http", "https") and not urlsplit(url).hostname:
            findings.append(_f("error", "bad_action", spot,
                               f"{ctype}.{akey} open url has no host"))
        return
    for ek in _EXPAND_ACTIONS:        # app-local: acts on the expanded view, no transport
        if ek in a:
            if not (isinstance(a[ek], str) and a[ek]):
                findings.append(_f("error", "bad_action", spot,
                                   f"{ctype}.{akey} '{ek}' needs a group id string"))
            return
    # MeshSocket (default): the `event` is the wire frame type — must be a relay verb.
    if not a.get("event"):
        findings.append(_f("error", "bad_action", spot,
                           f"{ctype}.{akey} is missing an 'event'"))
        return
    _validate_action_wire(a, ctype, akey, spot, findings)


#: Per-element action carriers. Each dispatches through the same app path as `action`
#: (charts' datumAction, camera's snapshotAction, graph's nodeAction, boxPlot's
#: boxAction, chord's arcAction, heatmap's cellAction, treemap's itemAction, gantt's
#: taskAction, pieChart's sliceAction), so each gets the same wire lint (carter-akc).
SECONDARY_ACTION_KEYS = ("datumAction", "snapshotAction", "nodeAction", "boxAction",
                         "arcAction", "cellAction", "itemAction", "taskAction",
                         "sliceAction")


def _validate_action_wire(a, ctype, akey, spot, findings):
    """The action's `event` goes on the wire as the frame type verbatim, and the
    relay forwards only its own verbs — any other name is silently dropped (the
    control does nothing). Catch that dead-button class before it ships."""
    ev = a.get("event")
    payload = a.get("payload")
    if ev not in WIRE_VERBS:
        if ev in RELAY_SERVICE_VERBS:
            return  # answered by the relay itself (ping etc.) — legal
        mt = payload.get("msg_type") if isinstance(payload, dict) else None
        if mt:
            # The payload already names the message; send='…' would overwrite msg_type.
            fix = (f"Set event to 'broadcast_request' — the payload's msg_type "
                   f"'{mt}' already names the message")
        else:
            fix = (f"Use send='{ev}' / bind.command('{ev}') to ride broadcast_request "
                   f"with msg_type='{ev}'")
        findings.append(_f("error", "dead_action", spot,
                           f"{ctype}.{akey} event '{ev}' is not a relay verb — the relay "
                           f"silently drops it and the control does nothing. {fix}"))
        return
    if ev == "broadcast_request":
        if a.get("mode") == "request":
            findings.append(_f("warn", "bad_action", spot,
                               f"{ctype}.{akey}: mode 'request' on a broadcast gets no "
                               f"reply (the tap silently waits out the timeout) — use "
                               f"mode 'broadcast'"))
        if not (isinstance(payload, dict) and payload.get("msg_type")):
            findings.append(_f("warn", "bad_action", spot,
                               f"{ctype}.{akey}: broadcast_request without a payload "
                               f"msg_type — servers demux broadcasts on msg_type, so "
                               f"this frame is very hard to handle"))
    elif ev == "route_msg" and not (isinstance(payload, dict) and payload.get("target_id")):
        findings.append(_f("error", "bad_action", spot,
                           f"{ctype}.{akey}: route_msg needs payload.target_id (a live "
                           f"relay-assigned id; target_name is NOT resolved) — for "
                           f"name-targeted sends use route_msg_noreply"))
    elif ev == "route_msg_noreply" and not (isinstance(payload, dict) and payload.get("target_name")):
        findings.append(_f("error", "bad_action", spot,
                           f"{ctype}.{akey}: route_msg_noreply needs payload.target_name"))


class _SourceMap(dict):
    """{name: kind} for every declared source, plus `.local` = {name: normalized schema}
    for the local stores (so binding lint can check collections and fields)."""
    local: dict


def _validate_sources_defs(layout, findings) -> dict:
    """Validate top-level `sources` (mqtt/http/local source definitions) and return a
    {name: kind} map for binding checks. See sources.md and local-store.md."""
    out = _SourceMap()
    out.local = {}
    raw = layout.get("sources")
    if raw is None:
        return out
    if not isinstance(raw, dict):
        findings.append(_f("error", "bad_sources", "root", "'sources' must be an object of {name: source}"))
        return out
    namespaces: dict[str, str] = {}
    for name, sdef in raw.items():
        where = f"sources.{name}"
        if not isinstance(sdef, dict):
            findings.append(_f("error", "bad_sources", where, "source must be an object"))
            continue
        kind = sdef.get("type")
        if kind not in ("mqtt", "http", "local"):
            findings.append(_f("error", "bad_sources", where,
                               f"source 'type' must be 'mqtt', 'http' or 'local', got {kind!r}"))
            continue
        out[name] = kind
        _lint_mirror_placement(sdef, kind, where, findings)
        if kind == "mqtt" and not sdef.get("url"):
            findings.append(_f("error", "bad_sources", where, "mqtt source needs a broker 'url'"))
        # http `baseURL` is optional — syncs may use absolute `url`s instead.
        if kind == "local":
            problems, schema = localmod.lint_source(sdef)
            for sev, msg in problems:
                findings.append(_f(sev, "bad_sources", where, msg))
            out.local[name] = schema
            ns = schema.get("namespace")
            if ns is not None:
                if ns in namespaces:
                    findings.append(_f("error", "bad_sources", where,
                                       f"namespace '{ns}' is already used by source '{namespaces[ns]}'"))
                namespaces[ns] = name
    # A layout with several local stores must name each namespace explicitly — only one
    # may fall back to the layout's own id/name (LocalSourceSchema.schemas rule).
    implicit = [n for n, sc in out.local.items() if sc.get("namespace") is None]
    if len(out.local) > 1 and implicit:
        for n in implicit:
            findings.append(_f("error", "bad_sources", f"sources.{n}",
                               "a second local source needs an explicit 'namespace'"))
    return out


def _lint_mirror_placement(sdef, kind, where, findings):
    """`mirror` (studio change-notice, readback spec §4) is a bool on a collection inside
    a `type: "local"` source — nowhere else. The bool check on local collections lives in
    `local.lint_source`; this catches every misplaced `mirror`."""
    if "mirror" in sdef:
        findings.append(_f("error", "bad_sources", where,
                           "'mirror' belongs on a collection (collections.<name>.mirror), "
                           "not on the source"))
    if kind == "local":
        return
    colls = sdef.get("collections")
    if isinstance(colls, dict):
        for cname, cdef in colls.items():
            if isinstance(cdef, dict) and "mirror" in cdef:
                findings.append(_f("error", "bad_sources", f"{where}.collections.{cname}",
                                   f"'mirror' is only valid on a collection of a "
                                   f"type:'local' source, not a {kind} source"))


#: AlertRule.validOperators: the relay's spellings, the raw Match ops and the aliases (`ne`, `is`, `isNot`)
_ALERT_OPERATORS = {"eq", "neq", "gt", "lt", "gte", "lte", "ne", "is", "isNot"}
_SENSOR_PIPELINES = frozenset(_sensors.NAMES)


# ── the document contract (controldocs/document-contract.md) ─────────────────

_EXT_HINT = (" — if this is your tool's own data, move it under "
             "'extensions': {\"<reverse.dns.name>\": {...}} (see document-contract)")

#: Top-level keys the app models or the contract defines. Anything else is a core-key
#: guess: tolerated by the app, but a later grammar may give that name a meaning.
TOP_LEVEL_KEYS = {
    "name", "headerTitle", "version", "accentColor", "appearance", "connection", "tabs",
    "pollGroups", "dynamicTabs", "theme", "alerts", "state", "id", "glance", "publishers",
    "batchPublishers", "sources", "sensorSetup", "keepAwake", "liveness",
    # on-device derive graph (D21) and declared secret names (F15)
    "derive", "secrets",
    # document contract
    "schemaVersion", "format", "extensions", "provenance", "requires", "fallback",
    "placements", "styles", "connectivity",
    # hub audio player and background registrations (layout-config.md)
    "audio", "background",
    # hub surface permissions (hub-surfaces.md) and an author's sample values (layout-config.md)
    "hubSurfaces", "sampleValues",
    # a wire frame's discriminator, when a pushed payload is linted as-is
    "msg_type",
}
#: Reserved for a later grammar — never author them (document-contract.md).
RESERVED_TOP_LEVEL = {"revision", "attestations"}
#: The newest grammar this kit understands (1 = inline, 2 = sectioned).
KNOWN_SCHEMA_VERSION = 2
_REVERSE_DNS = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$", re.IGNORECASE)
_FEATURE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)*(@[1-9][0-9]*)?$")
_PROVENANCE_RELATIONS = {"copy", "package", "remix", "import"}
_DATA_URL = re.compile(r"^data:[a-z]+/[a-z0-9.+-]+(;[^,]{0,200})?,", re.IGNORECASE)
_BASE64_RUN = re.compile(r"^[A-Za-z0-9+/_-]+={0,2}$")
#: A string this long made only of base64 characters is an inline blob, not text.
_BLOB_MIN = 1024


def _validate_extensions(ext, where: str, findings: list) -> None:
    """`extensions`: an object of reverse-DNS keys, at most MAX_EXTENSIONS bytes of
    compact JSON — the app refuses (strict) or drops (disk) anything else."""
    if ext is None:
        return
    if not isinstance(ext, dict):
        findings.append(_f("error", "bad_extensions", where,
                           "'extensions' must be an object keyed by reverse-DNS tool names"))
        return
    try:
        size = len(json.dumps(ext, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):
        size = None
    if size is None:
        findings.append(_f("error", "bad_extensions", where, "'extensions' is not valid JSON"))
    elif size > MAX_EXTENSIONS:
        findings.append(_f("error", "bad_extensions", where,
                           f"extensions block is {size} bytes (> {MAX_EXTENSIONS}); the app "
                           f"refuses it on push and drops it from a stored copy"))
    for k in ext:
        if k == "editor":
            continue                # the app's own editor state (outside the digest)
        if not isinstance(k, str) or not _REVERSE_DNS.match(k):
            findings.append(_f("warn", "bad_extensions", f"{where}.{k}",
                               f"extension key '{k}' should be a reverse-DNS tool name "
                               f"(e.g. 'com.example.tool')"))


def _blob_finding(value: str, key, path: str):
    """An inline binary payload other than a bounded data:image URL in a url field."""
    if _DATA_URL.match(value[:256]):
        if key == "model":
            # A model3d's `model` may carry a small model file inline, under the picture cap
            # (the app's LayoutSanitizer: `key == "model" && s.hasPrefix("data:")`).
            size = len(value.encode("utf-8"))
            if size > MAX_DATA_IMAGE:
                return _f("error", "inline_blob", path,
                          f"inline model is {size} bytes (> {MAX_DATA_IMAGE}); the app refuses or "
                          f"truncates it: host the file and link it by https URL")
            return None
        if value[:11].lower() == "data:image/" and key in ("url", "baseURL"):
            size = len(value.encode("utf-8"))
            if size > MAX_DATA_IMAGE:
                # The device refuses a push past its data:image cap (carter-c1n.11).
                return _f("error", "inline_blob", path,
                          f"data:image URL is {len(value)} bytes (> {MAX_DATA_IMAGE}); the app "
                          f"refuses or truncates it — host the image and link it by https URL")
            if size > SOFT_DATA_IMAGE:
                return _f("warn", "inline_blob", path,
                          f"data:image URL is {size} bytes (over the {SOFT_DATA_IMAGE}-byte soft "
                          f"budget) — it loads, but every sync, share and readback carries it; "
                          f"host the image and link it by https URL")
            return None
        return _f("warn", "inline_blob", path,
                  "inline data: URL — only a data:image URL in a 'url'/'baseURL' field is "
                  "allowed; host the file and link it by https URL (see document-contract)")
    if len(value) >= _BLOB_MIN and _BASE64_RUN.match(value):
        return _f("warn", "inline_blob", path,
                  f"{len(value)}-char base64 string — documents carry no blobs; host the "
                  f"file and link it by https URL (see document-contract)")
    return None


def _validate_contract(layout: dict, findings: list) -> None:
    """The envelope rules: schemaVersion, format, extensions, reserved keys,
    provenance, requires.features, and core-key guesses at the top level."""
    sv = layout.get("schemaVersion")
    if sv is not None:
        if isinstance(sv, bool) or not isinstance(sv, int) or sv < 1:
            findings.append(_f("error", "bad_schema_version", "root",
                               "'schemaVersion' must be a positive integer (omit it for 1)"))
        elif sv > KNOWN_SCHEMA_VERSION:
            findings.append(_f("warn", "bad_schema_version", "root",
                               f"schemaVersion {sv} is newer than this kit knows "
                               f"({KNOWN_SCHEMA_VERSION}); older apps open it read-only"))
    if sectionsmod.is_sectioned(layout) and sv != 2:
        findings.append(_f("warn", "bad_schema_version", "root",
                           "sections (placements / styles / connectivity) "
                           "need \"schemaVersion\": 2 so older apps open the file read-only"))
    fmt = layout.get("format")
    if fmt is not None and fmt != "carter":
        findings.append(_f("warn", "bad_top_level", "root", "'format' should be \"carter\""))
    _validate_extensions(layout.get("extensions"), "root.extensions", findings)
    _validate_liveness(layout.get("liveness"), findings)

    for k in layout:
        if k in RESERVED_TOP_LEVEL:
            findings.append(_f("warn", "reserved_key", f"root.{k}",
                               f"'{k}' is reserved for a later grammar — don't author it"))
        elif k not in TOP_LEVEL_KEYS:
            findings.append(_f("warn", "unknown_field", "root",
                               f"unknown top-level key '{k}'{_EXT_HINT}"))

    prov = layout.get("provenance")
    if prov is not None:
        parents = prov.get("parents") if isinstance(prov, dict) else None
        if not isinstance(prov, dict) or (parents is not None and not isinstance(parents, list)):
            findings.append(_f("warn", "bad_provenance", "root.provenance",
                               "'provenance' should be {\"parents\": [...], \"package\"?: {...}}"))
        else:
            for i, p in enumerate(parents or []):
                rel = p.get("relation") if isinstance(p, dict) else None
                if not isinstance(p, dict) or not p.get("id") or rel not in _PROVENANCE_RELATIONS:
                    findings.append(_f("warn", "bad_provenance", f"root.provenance.parents[{i}]",
                                       f"a parent needs an 'id' and a 'relation' in "
                                       f"{sorted(_PROVENANCE_RELATIONS)}"))

    req = layout.get("requires")
    if req is not None and not isinstance(req, dict):
        findings.append(_f("warn", "bad_requires", "root.requires",
                           "'requires' should be an object like "
                           "{\"app\": \"1.3\", \"features\": [...]}; the app ignores it"))
    if isinstance(req, dict):
        for k in req:
            if k not in ("app", "features"):
                findings.append(_f("warn", "bad_requires", f"root.requires.{k}",
                                   f"unknown key '{k}' (requires takes 'app' and 'features')"))
        if "app" in req and not _is_app_version(req["app"]):
            findings.append(_f("warn", "bad_requires", "root.requires.app",
                               f"'app' should be a dotted version string like \"1.3\", "
                               f"not {req['app']!r}; the app ignores it"))
        if "features" in req and not isinstance(req["features"], list):
            findings.append(_f("warn", "bad_requires", "root.requires.features",
                               "'features' should be an array of 'name' / 'name@N' strings"))
    feats = req.get("features") if isinstance(req, dict) else None
    if isinstance(feats, list):
        for i, feat in enumerate(feats):
            if not isinstance(feat, str) or not _FEATURE.match(feat):
                findings.append(_f("warn", "bad_requires", f"root.requires.features[{i}]",
                                   f"feature {feat!r} should be 'name' or 'name@N' "
                                   f"(e.g. 'control.gauge' or 'layout.fallback@2')"))


def _validate_derive(layout, findings):
    """The top-level ``derive`` block (derive.md) and every ``method: "derive"`` sync.

    Errors for what the app's decoder refuses (unknown refs, id collisions, cycles
    including through a binding, caps), for an op or shape this kit does not know
    (the app would load it and show nothing: fail closed), and for a sync whose
    ``from`` names no declared derive id."""
    block = layout.get("derive")
    if block is not None and not isinstance(block, dict):
        findings.append(_f("error", "bad_derive", "derive",
                           "'derive' must be an object of {id: node}"))
        block = None
    block = block or {}
    declared = set(block)
    # Parse/evaluate recurse; refuse hostile nesting first (an op level is at most
    # three JSON levels: {"op": {"of": [...]}}).
    too_deep = [k for k, v in block.items() if derivemod.json_depth(v) > 3 * derivemod.MAX_DEPTH + 2]
    for nid in too_deep:
        findings.append(_f("error", "derive_limits", f"derive.{nid}",
                           f"nests deeper than {derivemod.MAX_DEPTH} ops"))
    block = {k: v for k, v in block.items() if k not in too_deep}
    controls = derivemod.layout_controls(layout)
    control_ids = {c.get("id") for c in controls if isinstance(c.get("id"), str)}
    consumers = derivemod.consumers(layout)

    for nid, path, raw in derivemod.invalid_paths(block):
        where = f"derive.{nid}" + (f" (argument {path.lstrip('/').replace('/', '.')})" if path else "")
        if isinstance(raw, dict) and len(raw) == 1 and next(iter(raw)) not in derivemod.OPS + ("control", "derive", "clock"):
            findings.append(_f("error", "unknown_derive_op", where,
                               f"unknown derive op '{next(iter(raw))}' (the app evaluates it to "
                               f"nothing); ops: {', '.join(derivemod.OPS)}"))
        else:
            findings.append(_f("error", "bad_derive", where,
                               f"unreadable derive node {json.dumps(raw)[:120]} (one op key per "
                               f"object, or a number; see derive.md)"))
    for nid, reason in derivemod.problems(block, control_ids, consumers):
        kind = ("derive_cycle" if "cycle" in reason else
                "unknown_derive_ref" if "unknown ref" in reason else
                "duplicate_id" if "collides" in reason else "derive_limits")
        findings.append(_f("error", kind, f"derive.{nid}" if nid else "derive", reason))

    for ch in controls:
        sync = ch.get("sync")
        for i, s in enumerate(sync if isinstance(sync, list) else []):
            if not (isinstance(s, dict) and s.get("method") == "derive"):
                continue
            frm = s.get("from")
            if isinstance(frm, str) and frm and frm not in declared:
                findings.append(_f("error", "unknown_derive_ref", str(ch.get("id") or ch.get("type")),
                                   f"sync[{i}] 'from': '{frm}' is not a declared derive id"
                                   + (f" (declared: {', '.join(sorted(declared))})" if declared else
                                      " (the layout has no 'derive' block)")))


def _validate_top_level(layout, findings):
    """Light shape checks for the optional top-level blocks the app renders. Never
    rejects unknown top-level keys (the app tolerates them); only flags a block that
    is present but the wrong container type, plus schema checks for the authored blocks
    with a clear model (alerts, publishers)."""
    for key, typ, label in (("alerts", list, "an array"),
                            ("publishers", list, "an array"),
                            ("background", list, "an array"),
                            ("glance", dict, "an object"),
                            ("state", dict, "an object"),
                            ("appearance", dict, "an object"),
                            ("theme", dict, "an object"),
                            ("pollGroups", dict, "an object"),
                            ("dynamicTabs", list, "an array")):
        v = layout.get(key)
        if v is not None and not isinstance(v, typ):
            findings.append(_f("warn", "bad_top_level", "root", f"'{key}' should be {label}"))
    # batchPublishers — a bare bool, like keepAwake.
    batch = layout.get("batchPublishers")
    if batch is not None and not isinstance(batch, bool):
        findings.append(_f("warn", "bad_top_level", "root", "'batchPublishers' should be true or false"))
    if batch is True and not layout.get("publishers"):
        findings.append(_f("info", "bad_top_level", "root", "'batchPublishers' has no effect without a 'publishers' block"))

    # keepAwake — a bare bool (Swift decodes `Bool?`; "true"/1 would fail on the phone).
    keep_awake = layout.get("keepAwake")
    if keep_awake is not None and not isinstance(keep_awake, bool):
        findings.append(_f("warn", "bad_top_level", "root", "'keepAwake' should be true or false"))

    # alerts — relay-watcher push rules (AlertRule). Each needs the fields the watcher
    # matches on (event + valuePath + operator + value) and the push copy (title/body).
    alerts = layout.get("alerts")
    if isinstance(alerts, list):
        for i, rule in enumerate(alerts):
            where = f"alerts[{i}]"
            if not isinstance(rule, dict):
                findings.append(_f("error", "bad_alert", where, "alert rule must be an object"))
                continue
            for req in ("event", "valuePath", "operator", "value", "title", "body"):
                if req not in rule:
                    findings.append(_f("error", "bad_alert", where, f"alert rule missing '{req}'"))
            op = rule.get("operator")
            if op is not None and op not in _ALERT_OPERATORS:
                findings.append(_f("error", "bad_alert", where,
                                   f"operator '{op}' is not one of {sorted(_ALERT_OPERATORS)}"))

    # background — what the phone does while the app is closed or behind (background.py).
    if isinstance(layout.get("background"), list):
        from . import background as _background
        for severity, where, detail in _background.block_issues(layout["background"]):
            findings.append(_f(severity, "bad_background", where, detail))

    # publishers — device sensor streams (SensorPublisherDefinition).
    publishers = layout.get("publishers")
    if isinstance(publishers, list):
        for i, pub in enumerate(publishers):
            where = f"publishers[{i}]"
            if not isinstance(pub, dict) or not pub.get("sensor"):
                findings.append(_f("error", "bad_publisher", where, "publisher needs a 'sensor'"))
                continue
            base = str(pub["sensor"]).split(".", 1)[0]
            if base not in _SENSOR_PIPELINES:
                findings.append(_f("warn", "bad_publisher", where,
                                   _sensors.problem(base) or "publisher needs a 'sensor'"))


def _validate_device_shape(layout, findings):
    """What the app's Codable model requires and its LayoutSanitizer bounds, beyond the
    catalog lint: `version` is an integer; at most MAX_TABS tabs; every tab has title,
    icon, grid and children; every tab/group grid names integer columns and rows; span
    and position stay inside the device's ranges. A layout missing any of these fails
    to decode on the phone (or is refused by a strict source), so each is an error.
    Pinned by the shared conformance fixtures (carter-c1n.11)."""
    if "version" in layout:
        v = layout["version"]
        whole = (isinstance(v, int) and not isinstance(v, bool)) or (
            isinstance(v, float) and math.isfinite(v) and is_whole(v))
        non_finite = isinstance(v, float) and not math.isfinite(v)   # reported by _scan_tree
        if not whole and not non_finite:
            findings.append(_f("error", "bad_top_level", "root",
                                   f"'version' must be an integer, got {v!r}"))
    tabs = layout.get("tabs")
    if not isinstance(tabs, list):
        return
    if len(tabs) > MAX_TABS:
        findings.append(_f("error", "too_many_tabs", "root",
                           f"{len(tabs)} tabs; the app keeps at most {MAX_TABS}"))

    def need_grid(node, where):
        g = node.get("grid")
        if g is None:
            findings.append(_f("error", "missing_field", where, "missing 'grid' block"))
        elif isinstance(g, dict):
            for key in ("columns", "rows"):
                if key not in g:
                    findings.append(_f("error", "missing_field", where, f"grid missing '{key}'"))

    def check_range(ch, key, lo, hi, kind, where):
        val = ch.get(key)
        if not isinstance(val, list):
            return
        for i, x in enumerate(val):
            n = gridmod.as_int(x)
            if n is not None and not lo <= n <= hi:
                findings.append(_f("error", kind, where,
                                   f"{key}[{i}] = {n} is outside {lo}..{hi}"))

    stack = []
    for ti, tab in enumerate(tabs):
        if not isinstance(tab, dict):
            continue
        where = f"tab[{ti}]"
        for key in ("title", "icon", "children"):
            if key not in tab:
                findings.append(_f("error", "missing_field", where, f"tab missing '{key}'"))
        need_grid(tab, where)
        if isinstance(tab.get("children"), list):
            stack.append((tab["children"], where, 1))
    while stack:
        children, where, depth = stack.pop()
        if depth > MAX_DEPTH + 1:
            continue                      # too_deep is reported by _validate_child
        for ch in children:
            if not isinstance(ch, dict):
                continue
            spot = f"{where}/{ch.get('id') or ch.get('type') or '?'}"
            # The app's LayoutSanitizer refuses a child with no position (strict) and a
            # layout holding one fails to decode (carter-upj2), so a missing one is an error.
            if "position" not in ch:
                findings.append(_f("error", "missing_field", spot,
                                   "missing 'position' — the app refuses a control or group "
                                   "inside children without one"))
            check_range(ch, "span", *SPAN_RANGE, "bad_span", spot)
            check_range(ch, "position", *POSITION_RANGE, "bad_position", spot)
            if ch.get("type") == "group":
                need_grid(ch, spot)
                if isinstance(ch.get("children"), list):
                    stack.append((ch["children"], spot, depth + 1))


def format_findings(findings: list[dict]) -> str:
    """Render findings as a readable report."""
    if not findings:
        return "✓ No issues found."
    errors = [f for f in findings if f["severity"] == "error"]
    warns = [f for f in findings if f["severity"] == "warn"]
    lines = [f"{len(errors)} error(s), {len(warns)} warning(s):"]
    for f in errors:
        lines.append(f"  ✗ [{f['kind']}] {f['where']} — {f['detail']}")
    for f in warns:
        lines.append(f"  ⚠ [{f['kind']}] {f['where']} — {f['detail']}")
    return "\n".join(lines)


# ─── Device support (carter-5sn.1, decision carter-4fb) ──────────────────────
#
# An app that doesn't know a control type draws a quiet "Update CAR-TER" tile in
# its cell (or the control's `fallback`, when it has one) and lists it in the
# update banner. That is never an error: the layout still loads. It IS worth a
# warning, so the author knows the phone's app is older than the layout. The
# kit never auto-wraps a fallback; the author decides.

def parse_feature(feature: str) -> tuple:
    """`name@N` → (name, N), exactly like the app's DeviceCapabilities.parse: a missing,
    non-numeric or non-positive suffix leaves the whole string as the name at version 1."""
    t = feature.strip(" ")
    name, at, ver = t.rpartition("@")
    if at and ver.isdigit() and int(ver) > 0:
        return name, int(ver)
    return t, 1


#: Non-control features the app reports (DeviceCapabilities syncMethods / actionMethods /
#: layoutFeatures). capabilities.json lists fields, not these method names, so they live
#: here; control.* features come from the vendored manifest.
_METHOD_FEATURES = (
    "action.http", "action.meshsocket", "action.mqtt",
    "layout.derive", "layout.fallback", "layout.requires",
    "sync.derive", "sync.http", "sync.meshsocket", "sync.mqtt", "sync.sensor",
)

#: The ControlDocs capabilities manifest (generated in CAR-TER, vendored by
#: scripts/sync_controldocs.py; never hand-edited): capability id -> {"since": ...}.
_CAPABILITIES_FILE = "capabilities.json"


@functools.lru_cache(maxsize=1)
def capabilities_manifest() -> dict:
    """The vendored capabilities.json ({} when missing or unparseable)."""
    try:
        data = json.loads(_resources.text(_CAPABILITIES_FILE))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def capability_since(cap_id: str) -> Optional[str]:
    """The app version that introduced capability `cap_id` ("2.0"), or None when the
    manifest does not know it or the pin is still `next` (unreleased)."""
    caps = capabilities_manifest().get("capabilities")
    entry = caps.get(cap_id) if isinstance(caps, dict) else None
    since = entry.get("since") if isinstance(entry, dict) else None
    return since if _is_app_version(since) else None


def app_features() -> dict:
    """{"app": <release the manifest is for>, "source": ..., "features": [...]}: every
    `control.<type>` the manifest lists, plus the method features."""
    man = capabilities_manifest()
    caps = man.get("capabilities")
    if not isinstance(caps, dict):
        return {"app": None, "source": None, "features": []}
    controls = sorted(k for k in caps if k.startswith("control.") and k.count(".") == 1)
    return {"app": man.get("release"), "source": "controldocs/capabilities.json",
            "features": controls + list(_METHOD_FEATURES)}


def known_features(catalog: Optional[dict] = None) -> dict:
    """Feature name → highest version the vendored app speaks (DeviceCapabilities
    .featureVersions). `catalog` is accepted for API symmetry and ignored."""
    out = {}
    for f in app_features().get("features") or ():
        if isinstance(f, str):
            name, ver = parse_feature(f)
            out[name] = max(ver, out.get(name, 0))
    return out


def requires_feature_findings(layout: dict, catalog: dict) -> list[dict]:
    """`requires.features` entries no app meets yet (carter-5q1y): an unknown name, or a
    `name@N` above the version apps speak. The layout still loads, but every app shows
    its update banner — usually a typo or a feature that hasn't shipped."""
    req = layout.get("requires") if isinstance(layout, dict) else None
    feats = req.get("features") if isinstance(req, dict) else None
    if not isinstance(feats, list):
        return []
    have = known_features()
    if not have:
        return []                                      # no vendored list: can't judge
    out = []
    for i, feat in enumerate(feats):
        if not isinstance(feat, str) or not _FEATURE.match(feat):
            continue                                   # bad_requires already covers it
        name, ver = parse_feature(feat)
        if name not in have:
            why = f"no CAR-TER app speaks '{name}'"
        elif ver > have[name]:
            why = f"apps speak '{name}' at version {have[name]}, not {ver}"
        else:
            continue
        out.append(_f("warn", "unknown_feature", f"root.requires.features[{i}]",
                      f"{why} — every app shows the update banner for this layout"))
    return out


def _feature_names(features) -> set:
    """`name` / `name@N` strings (the app's get-device-info `features`) → names."""
    return {parse_feature(f)[0] for f in features or () if isinstance(f, str) and f.strip()}


def _walk_controls(children, where, out, groups=False):
    """(control dict, where) for every placed control: tab/group children, container
    `panels`, `longPressGroup`, and canvas items. Groups recurse, never yield
    (unless `groups`, for callers that read group fields)."""
    if not isinstance(children, list):
        return
    for i, ch in enumerate(children):
        if not isinstance(ch, dict):
            continue
        spot = f"{where}/{ch.get('id') or ch.get('type') or i}"
        if ch.get("type") == "group":
            if groups:
                out.append((ch, spot))
            _walk_controls(ch.get("children"), spot, out, groups)
            continue
        out.append((ch, spot))
        for p, panel in enumerate(ch.get("panels") or [] if isinstance(ch.get("panels"), list) else []):
            if isinstance(panel, dict):
                _walk_controls(panel.get("children"), f"{spot}/panels[{p}]", out, groups)
        lpg = ch.get("longPressGroup")
        if isinstance(lpg, dict):
            _walk_controls(lpg.get("children"), f"{spot}/longPressGroup", out, groups)
        canvas = ch.get("canvasConfig")
        items = canvas.get("items") if isinstance(canvas, dict) else None
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict) and isinstance(item.get("control"), dict):
                _walk_controls([item["control"]], f"{spot}/canvas", out, groups)


def _in_canvas(ch: dict, spot: str) -> bool:
    """True for a canvas item's hosted control (as `_walk_controls` names it)."""
    return spot.endswith("/canvas/" + str(ch.get("id") or ch.get("type")))


#: Fallback hops the app follows before a node counts as unsupported
#: (LayoutForwardCompat.maxFallbackDepth).
MAX_FALLBACK_DEPTH = 4


def _usable_fallback(node: dict, have: set, in_canvas: bool = False):
    """The type the app will draw from `node`'s `fallback` chain, or None."""
    current = node
    for _ in range(MAX_FALLBACK_DEPTH):
        nxt = current.get("fallback")
        if not isinstance(nxt, dict):
            return None
        t = nxt.get("type")
        if t == "group":
            return None if in_canvas else "group"   # a canvas card hosts one control
        if isinstance(t, str) and f"control.{t}" in have:
            return t
        current = nxt
    return None


def device_support_findings(layout: dict, features) -> list[dict]:
    """Warn about controls the paired phone's app doesn't know.

    `features` is the device's reported feature list (`control.<type>`, `sync.<m>`, …;
    `get-device-info` → `features`). None or empty means "unknown" and returns [] —
    an older app that doesn't report features can't be judged this way (the
    `since`/target-version lint covers that case). Each unknown type is a `warn`
    finding of kind `needs_newer_app`: the phone shows its `fallback` if the control
    has a usable one, else an "Update CAR-TER" placeholder tile in its cell."""
    have = _feature_names(features)
    if not have or not isinstance(layout, dict):
        return []
    found: list = []
    for t, tab in enumerate(layout.get("tabs") or [] if isinstance(layout.get("tabs"), list) else []):
        if isinstance(tab, dict):
            _walk_controls(tab.get("children"), f"tabs[{t}]", found)
    findings = []
    for ch, spot in found:
        ctype = ch.get("type")
        if not isinstance(ctype, str) or f"control.{ctype}" in have:
            continue
        fb_type = _usable_fallback(ch, have, in_canvas=_in_canvas(ch, spot))
        if fb_type:
            shows = f"shows its fallback ({fb_type}) instead"
        else:
            shows = "shows an 'Update CAR-TER' placeholder in its place"
        findings.append(_f("warn", "needs_newer_app", spot,
                           f"the phone's CAR-TER app is older than control '{ctype}': it {shows}"))
    return findings


# ─── Target app: `since` + `fallback` (carter-0gj.27, decision carter-4fb) ────
#
# Without a paired phone, the kit judges a layout against a target app version:
# the layout's `requires.app`, else the caller's `target_app`, else the oldest
# supported app. A control doc's frontmatter `since: "1.3"` says which app first
# knows it (absent = every supported app). Warn-only: the kit never auto-wraps a
# fallback (carter-4fb); the author adds one or raises requires.app.

#: The oldest app the kit targets when nothing else says (the 1.2.4 App Store build).
#: The ONE default target app: the newest version live on the App Store (not TestFlight).
#: Bump it, and note the bump in CHANGELOG, when a newer app goes live (1.2.5 next).
DEFAULT_TARGET_APP = "1.2.4"

_APP_VERSION = re.compile(r"^[0-9]+(\.[0-9]+)*$")


def _is_app_version(v) -> TypeGuard[str]:
    """A dotted numeric version string ("1.3", "1.2.4") — what `requires.app` takes."""
    return isinstance(v, str) and bool(_APP_VERSION.match(v.strip()))


def _version_newer(a: str, b: str) -> bool:
    """a > b, number by number, missing parts = 0 (the app's compareVersions)."""
    pa = [int(x) for x in a.strip().split(".")]
    pb = [int(x) for x in b.strip().split(".")]
    n = max(len(pa), len(pb))
    pa += [0] * (n - len(pa))
    pb += [0] * (n - len(pb))
    return pa > pb


def effective_target_app(layout, target_app: Optional[str] = None) -> tuple[str, str]:
    """(version, where it came from): `requires.app` if well formed, else
    `target_app` if well formed, else DEFAULT_TARGET_APP."""
    req = layout.get("requires") if isinstance(layout, dict) else None
    app = req.get("app") if isinstance(req, dict) else None
    if _is_app_version(app):
        return app.strip(), "requires.app"
    if _is_app_version(target_app):
        return target_app.strip(), "target_app"
    return DEFAULT_TARGET_APP, "the kit's default target"


def _since(catalog: dict, ctype) -> Optional[str]:
    spec = catalog.get(ctype) if isinstance(ctype, str) else None
    since = spec.get("since") if isinstance(spec, dict) else None
    if _is_app_version(since):
        return since
    if not isinstance(ctype, str):
        return None
    pin = capability_since(f"control.{ctype}")
    base = capabilities_manifest().get("baseline")
    # a pin at the baseline means "every supported app", not newer than the default target
    return pin if pin and not (_is_app_version(base) and not _version_newer(pin, base)) else None


def _placed_controls(layout: dict) -> list:
    found: list = []
    tabs = layout.get("tabs")
    for t, tab in enumerate(tabs if isinstance(tabs, list) else []):
        if isinstance(tab, dict):
            _walk_controls(tab.get("children"), f"tabs[{t}]", found)
    return found


_IO_DOCS: dict = {}


def _io_doc(ctype: str):
    """The bundled doc's parsed `io:` block for a control type (None without one)."""
    if ctype not in _IO_DOCS:
        doc = _resources.doc(ctype)
        _IO_DOCS[ctype] = (doc or {}).get("io")
    return _IO_DOCS[ctype]


def _sync_produces(s: dict):
    """The kind of value a sync entry delivers when that is knowable from the layout alone:
    a local aggregate is a number ("count" or sum/avg/min/max/distinct), a local stage
    with groupBy or no aggregate delivers rows (json), unless a valuePath picks one value out of
    them (any kind); anything else is unknown (None)."""
    if s.get("method") != "local":
        return None
    agg = s.get("aggregate")
    if s.get("groupBy") is None and s.get("valuePath"):
        return None
    if agg is None or s.get("groupBy") is not None:
        return "json"
    op = agg if isinstance(agg, str) else (agg.get("op") if isinstance(agg, dict) else None)
    return "number" if op in ("count", "sum", "avg", "min", "max", "distinct") else None


# `scalar` is a word or a number (control-def.md: "a bool, number or string"), so a number fits it.
_FITS = {"number": ("number", "string", "json", "scalar"), "json": ("json",)}


def io_findings(layout: dict, catalog: dict) -> list[dict]:
    """Advisory (warn only) wiring checks from a control doc's `io:` block, for controls
    whose doc has one: an action carried on a field the control never emits
    (`io_unemitted`), and a sync whose delivered shape cannot fit what the control
    receives (`io_unreceived`, `io_sync_shape`)."""
    findings: list = []
    if not isinstance(layout, dict):
        return findings
    for ch, spot in _placed_controls(layout):
        ctype = ch.get("type")
        io = _io_doc(ctype) if isinstance(ctype, str) and ctype in catalog else None
        if not io:
            continue
        sends = {e["field"] for e in io.get("emits", [])}
        if sends or io.get("sendsNothing"):
            for akey in ("action", "longPressAction") + SECONDARY_ACTION_KEYS:
                if isinstance(ch.get(akey), dict) and akey not in sends:
                    what = ("sends nothing" if not sends else
                            "sends from " + ", ".join(sorted(sends)))
                    findings.append(_f("warn", "io_unemitted", spot,
                                       f"{ctype}.{akey} is wired, but {ctype} {what} "
                                       f"(its doc's io: block), so the action never fires"))
        syncs = [s for s in ch.get("sync") or [] if isinstance(s, dict)] \
            if isinstance(ch.get("sync"), list) else []
        receives = io.get("receives", [])
        if syncs and io.get("showsNothing") and not receives:
            findings.append(_f("warn", "io_unreceived", spot,
                               f"{ctype}.sync is wired, but {ctype} shows nothing it is sent "
                               f"(its doc's io: block)"))
        elif syncs and receives:
            types = {r["type"] for r in receives}
            for i, s in enumerate(syncs):
                kind = _sync_produces(s)
                if kind and not types & set(_FITS[kind]):
                    findings.append(_f("warn", "io_sync_shape", spot,
                                       f"{ctype}.sync[{i}] delivers {kind}, but {ctype} receives "
                                       f"{', '.join(sorted(types))} (its doc's io: block)"))
    return findings


#: Advisory size tiers, as the app's LayoutSoftTiers (perf baseline). All `warn`.
SOFT_TAB_HEAVY = 150
SOFT_TAB_VERY_HEAVY = 400
SOFT_NESTING_DEPTH = 4
SOFT_DOCUMENT_BYTES = 2 * 1024 * 1024
_SOFT_WEIGHTS = merged({"group": 1, "map": 2}, {k: 3 for k in (
    "gauge", "chart", "sparkline", "pieChart", "heatmap", "treemap", "sankey", "radar",
    "boxPlot", "gantt", "graph", "chord", "progressRing", "compass", "pulse")})


def soft_tier_findings(layout: dict) -> list[dict]:
    """Advisory (never error) tiers below the hard caps: a tab whose weighted control
    count is over SOFT_TAB_HEAVY (`tab_heavy`) or SOFT_TAB_VERY_HEAVY (`tab_very_heavy`),
    groups nested deeper than SOFT_NESTING_DEPTH (`deep_nesting`), and a serialized
    document over 2 MB (`document_too_large`)."""
    findings: list = []
    if not isinstance(layout, dict):
        return findings
    try:
        size = len(json.dumps(layout, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):
        size = 0
    if size > SOFT_DOCUMENT_BYTES:
        findings.append(_f("warn", "document_too_large", "$",
                           f"document is {size} bytes (> {SOFT_DOCUMENT_BYTES}); heavy to push, "
                           f"parse and render — split it across layouts"))
    tabs = layout.get("tabs")
    if not isinstance(tabs, list):
        return findings
    for ti, tab in enumerate(tabs):
        if not isinstance(tab, dict) or not isinstance(tab.get("children"), list):
            continue
        where = f"$.tabs[{ti}]"
        weight = 0
        deepest = 0
        stack = [(c, 1) for c in tab["children"]]
        seen = 0
        while stack and seen <= MAX_CONTROLS * 2:
            node, depth = stack.pop()
            if not isinstance(node, dict):
                continue
            seen += 1
            _nt = node.get("type")
            weight += _SOFT_WEIGHTS.get(_nt, 1) if isinstance(_nt, str) else 1
            deepest = max(deepest, depth - 1)
            if depth <= MAX_DEPTH + 2:
                stack.extend(_hosted(node, depth))
        if weight > SOFT_TAB_VERY_HEAVY:
            findings.append(_f("warn", "tab_very_heavy", where,
                               f"tab weighs {weight} (> {SOFT_TAB_VERY_HEAVY}); expect slow "
                               f"rendering — split it across tabs"))
        elif weight > SOFT_TAB_HEAVY:
            findings.append(_f("warn", "tab_heavy", where,
                               f"tab weighs {weight} (> {SOFT_TAB_HEAVY}); consider splitting it"))
        if deepest > SOFT_NESTING_DEPTH:
            findings.append(_f("warn", "deep_nesting", where,
                               f"groups nest {deepest} levels (> {SOFT_NESTING_DEPTH}); flatten "
                               f"for readability and speed"))
    return findings


def fallback_findings(layout: dict, catalog: dict) -> list[dict]:
    """Shape checks for every control's `fallback` chain, as the app reads it
    (LayoutForwardCompat): each hop an object with a known `type` (a control or a
    `group`), at most MAX_FALLBACK_DEPTH hops, no `group` in a canvas item, and no
    `id`/`position`/`span` (the app replaces them with the original's). All `warn`:
    a bad fallback only costs the older app its substitute, never the load."""
    findings: list = []
    if not isinstance(layout, dict):
        return findings
    for ch, spot in _placed_controls(layout):
        if "fallback" not in ch:
            continue
        in_canvas = _in_canvas(ch, spot)
        current, where = ch, f"{spot}.fallback"
        for hop in range(MAX_FALLBACK_DEPTH + 1):
            if "fallback" not in current:
                break
            fb = current["fallback"]
            if hop == MAX_FALLBACK_DEPTH:
                findings.append(_f("warn", "bad_fallback", where,
                                   f"the app follows at most {MAX_FALLBACK_DEPTH} fallback "
                                   f"hops; this one is never used"))
                break
            if not isinstance(fb, dict):
                findings.append(_f("warn", "bad_fallback", where,
                                   "'fallback' must be a control object like "
                                   "{\"type\": \"slider\", ...}; the app ignores it"))
                break
            t = fb.get("type")
            if not isinstance(t, str) or not t:
                findings.append(_f("warn", "bad_fallback", where,
                                   "a fallback needs a 'type'; the app ignores it"))
                break
            if t == "group":
                if in_canvas:
                    findings.append(_f("warn", "bad_fallback", where,
                                       "a canvas item hosts one control, so a group "
                                       "fallback is never used there"))
            elif t not in catalog:
                findings.append(_f("warn", "bad_fallback", where,
                                   f"unknown control type '{t}' — no app draws it, so "
                                   f"the chain moves on to its own fallback (if any)"))
            placed = [k for k in ("id", "position", "span") if k in fb]
            if placed:
                findings.append(_f("warn", "bad_fallback", where,
                                   f"{', '.join(repr(k) for k in placed)} on a fallback "
                                   f"is ignored: it takes the original control's "
                                   f"id, position and span"))
            current, where = fb, f"{where}.fallback"
    return findings


def _target_fallback(node: dict, catalog: dict, target: str, in_canvas: bool):
    """The type the target app draws from `node`'s fallback chain, or None. Mirrors
    `_usable_fallback`, judging "known" by catalog `since` instead of device features."""
    current = node
    for _ in range(MAX_FALLBACK_DEPTH):
        nxt = current.get("fallback")
        if not isinstance(nxt, dict):
            return None
        t = nxt.get("type")
        if t == "group":
            return None if in_canvas else "group"
        if isinstance(t, str) and t in catalog:
            since = _since(catalog, t)
            if since is None or not _version_newer(since, target):
                return t
        current = nxt
    return None


def target_app_findings(layout: dict, catalog: dict, target_app: Optional[str] = None) -> list[dict]:
    """`needs_newer_app` warnings for controls newer than the target app (see
    effective_target_app) that have no fallback that app can draw. Silent when the
    catalog carries no `since`, when the target covers it, or with a usable fallback."""
    if not isinstance(layout, dict) or not isinstance(catalog, dict):
        return []
    target, source = effective_target_app(layout, target_app)
    findings = []
    for ch, spot in _placed_controls(layout):
        ctype = ch.get("type")
        since = _since(catalog, ctype)
        if since is None or not _version_newer(since, target):
            continue
        if _target_fallback(ch, catalog, target, _in_canvas(ch, spot)):
            continue
        why = ("its fallback chain has nothing that app can draw"
               if "fallback" in ch else "it has no 'fallback'")
        findings.append(_f("warn", "needs_newer_app", spot,
                           f"control '{ctype}' needs CAR-TER {since}, newer than the "
                           f"target {target} ({source}), and {why}: that app shows an "
                           f"'Update CAR-TER' placeholder. Add a fallback, or set "
                           f"requires.app to \"{since}\" if older apps don't matter"))
    return findings


#: First app version whose visible/enabled conditions resolve {"ref": {"derive": id}}
#: (carter-46y; CAR-TER Config/Version.xcconfig MARKETING_VERSION when it landed).
DERIVE_REF_APP = "1.3.0"


def derive_ref_findings(layout: dict, target_app: Optional[str] = None) -> list[dict]:
    """Warnings for non-'form.*' `{"ref": {"derive": id}}` in visible/enabled conditions:
    an app older than DERIVE_REF_APP evaluates the whole condition false (`reserved_ref`),
    and an id that names no top-level `derive` entry (when the layout has a derive block)
    never resolves (`bad_condition`)."""
    if not isinstance(layout, dict):
        return []
    target, source = effective_target_app(layout, target_app)
    old = _version_newer(DERIVE_REF_APP, target)
    block = layout.get("derive")
    findings = []
    found: list = []
    _tabs = layout.get("tabs")
    for t, tab in enumerate(_tabs if isinstance(_tabs, list) else []):
        if isinstance(tab, dict):
            _walk_controls(tab.get("children"), f"tabs[{t}]", found, groups=True)
    for ch, spot in found:
        for ckey in ("visible", "enabled"):
            for kind, key in condition_refs(ch.get(ckey)):
                if kind != "derive" or key.startswith("form."):
                    continue
                where = f"{spot}.{ckey}"
                if old:
                    findings.append(_f("warn", "reserved_ref", where,
                                       f"derive ref '{key}' in a condition needs CAR-TER "
                                       f"{DERIVE_REF_APP}, newer than the target {target} "
                                       f"({source}): that app evaluates the condition false. "
                                       f"Set requires.app to \"{DERIVE_REF_APP}\" if older apps don't matter"))
                if isinstance(block, dict) and key not in block:
                    findings.append(_f("warn", "bad_condition", where,
                                       f"derive ref '{key}' names no entry in the layout's "
                                       f"'derive' block; it never resolves"))
    return findings


#: First app version that decodes the {"when", "stale"} visibility leaf (aif-2dy6q.10).
STALE_LEAF_APP = "1.3.0"


def stale_leaf_findings(layout: dict, target_app: Optional[str] = None) -> list[dict]:
    """Warnings for `{"when": id, "stale": bool}` leaves in visible/enabled conditions: an
    app older than STALE_LEAF_APP requires a 'value' on a when leaf, so it fails to decode
    the condition and the layout does not load."""
    if not isinstance(layout, dict):
        return []
    target, source = effective_target_app(layout, target_app)
    if not _version_newer(STALE_LEAF_APP, target):
        return []
    found: list = []
    _tabs = layout.get("tabs")
    for t, tab in enumerate(_tabs if isinstance(_tabs, list) else []):
        if isinstance(tab, dict):
            _walk_controls(tab.get("children"), f"tabs[{t}]", found, groups=True)
    findings = []
    for ch, spot in found:
        for ckey in ("visible", "enabled"):
            if has_stale_leaf(ch.get(ckey)):
                findings.append(_f("warn", "needs_newer_app", f"{spot}.{ckey}",
                                   f"a {{when, stale}} condition needs CAR-TER {STALE_LEAF_APP}, "
                                   f"newer than the target {target} ({source}): that app cannot "
                                   f"decode it and the layout will not load. Set requires.app to "
                                   f"\"{STALE_LEAF_APP}\" if older apps don't matter"))
    return findings


# ── dynamic lists, side strips, search and phone customization ──────────────
# Spec: CAR-TER docs/superpowers/specs/2026-11-14-dynamic-lists-design.md, section 10.

CUSTOMIZE_MODES = ("none", "look", "arrange")
SNAP_VALUES = ("none", "item", "page")
SCROLL_VALUES = ("horizontal", "vertical")
AXIS_VALUES = ("vertical", "horizontal")
COLUMN_ALIGNS = ("leading", "trailing", "numeric")
LIST_TYPES = ("list", "cardList")
MAX_VERTICAL_SLIDER_ASPECT = 3


def _customize_findings(value, spot: str, findings: list) -> None:
    """`customize`: "none" | "look" | "arrange", or {mode, save}."""
    if isinstance(value, str):
        mode = value
    elif isinstance(value, dict):
        mode = value.get("mode", "none")
        if "save" in value and not isinstance(value["save"], bool):
            findings.append(_f("error", "bad_customize", spot,
                               f"customize.save must be true or false, got {value['save']!r}"))
        for k in value:
            if k not in ("mode", "save", "rev"):
                findings.append(_f("warn", "unknown_field", spot,
                                   f"customize: unknown field '{k}'"))
    else:
        findings.append(_f("error", "bad_customize", spot,
                           f"customize must be one of {list(CUSTOMIZE_MODES)} or {{mode, save}}, got {value!r}"))
        return
    if mode not in CUSTOMIZE_MODES:
        findings.append(_f("error", "bad_customize", spot,
                           f"customize mode {mode!r} is not one of {list(CUSTOMIZE_MODES)}"))


def _grid_scroll_findings(g, spot: str, findings: list) -> None:
    if not isinstance(g, dict):
        return
    if "scroll" in g and g["scroll"] not in SCROLL_VALUES:
        findings.append(_f("error", "bad_scroll", spot,
                           f"grid.scroll {g['scroll']!r} is not one of {list(SCROLL_VALUES)}"))
    if "snap" in g and g["snap"] not in SNAP_VALUES:
        findings.append(_f("error", "bad_snap", spot,
                           f"grid.snap {g['snap']!r} is not one of {list(SNAP_VALUES)}"))
    peek = g.get("peek")
    if "peek" in g and (not _is_num(peek) or not 0 <= peek <= 0.3):
        findings.append(_f("error", "bad_peek", spot, f"grid.peek must be a number 0..0.3, got {peek!r}"))


def _is_search_box(ch: dict) -> bool:
    return ch.get("type") == "textInput" and (ch.get("role") == "search" or ch.get("style") == "search")


def _list_findings(ch: dict, spot: str, by_id: dict, findings: list) -> None:
    if "axis" in ch and ch["axis"] not in AXIS_VALUES:
        findings.append(_f("error", "bad_axis", spot,
                           f"{ch['type']}.axis {ch['axis']!r} is not one of {list(AXIS_VALUES)}"))
    if "snap" in ch and ch["snap"] not in SNAP_VALUES:
        findings.append(_f("error", "bad_snap", spot,
                           f"{ch['type']}.snap {ch['snap']!r} is not one of {list(SNAP_VALUES)}"))
    for key in ("columns", "listColumns"):
        cols = ch.get(key)
        for i, col in enumerate(cols if isinstance(cols, list) else []):
            if isinstance(col, dict) and "align" in col and col["align"] not in COLUMN_ALIGNS:
                findings.append(_f("warn", "bad_enum", spot,
                                   f"{key}[{i}].align {col['align']!r} is not one of {list(COLUMN_ALIGNS)}"))
    s = ch.get("search")
    if s is None or s in ("builtin", "none"):
        return
    if not isinstance(s, str):
        findings.append(_f("error", "bad_search", spot,
                           f"search must be 'builtin', 'none' or a search box id, got {s!r}"))
    elif s not in by_id:
        findings.append(_f("error", "bad_search", spot,
                           f"search names '{s}', but no control has that id"))
    elif not _is_search_box(by_id[s]):
        findings.append(_f("error", "bad_search", spot,
                           f"search names '{s}', which is not a textInput with role 'search'"))


#: The slider's wheel style (CAR-TER aif-av2xy.1, slider.md). Numbers the app clamps (CARTERKit WheelDialConfig).
_WHEEL_RANGES = {"wheelMagnet": (0, 1), "wheelWeight": (0, 1), "wheelTravel": (60, 4000),
                 "wheelWidth": (24, 120), "wheelSpacing": (4, 80)}
_WHEEL_FIELDS = ("wheelClick", "wheelMagnet", "wheelWeight", "wheelEnds", "wheelFace", "wheelTravel",
                 "wheelNumberStyle", "wheelFinish", "wheelIndex", "wheelWidth", "wheelSpacing", "wheelFine",
                 "wheelFineStep")


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def _wheel_findings(ch: dict, spot: str, findings: list) -> None:
    """The wheel style's own fields: they do nothing on another style, numbers stay in the app's ranges, and a
    fine step or an endless wheel needs a range of whole steps. Warnings: the app clamps or ignores, never rejects."""
    used = [k for k in _WHEEL_FIELDS if k in ch]
    if ch.get("style") != "wheel":
        if used:
            findings.append(_f("warn", "bad_wheel", spot,
                               f"slider: {', '.join(used)} is for style 'wheel' only (this slider's style is "
                               f"{ch.get('style', 'default')!r})"))
        return
    for key, (lo, hi) in _WHEEL_RANGES.items():
        if key not in ch:
            continue
        v = ch[key]
        if not _is_number(v):
            findings.append(_f("warn", "bad_wheel", spot, f"slider.{key} must be a number ({lo} to {hi})"))
        elif not lo <= v <= hi:
            findings.append(_f("warn", "bad_wheel", spot,
                               f"slider.{key} = {v} is outside {lo} to {hi}; the app clamps it"))
    if "wheelFine" in ch and not isinstance(ch["wheelFine"], bool):
        findings.append(_f("warn", "bad_wheel", spot, "slider.wheelFine must be true or false"))
    lo, hi, step = ch.get("min", 0), ch.get("max", 100), ch.get("step", 1)
    stepped = _is_number(lo) and _is_number(hi) and _is_number(step) and step > 0 and hi > lo
    steps = (hi - lo) / step if stepped else 0
    whole = stepped and abs(steps - round(steps)) < 1e-6
    if "wheelSpacing" in ch and "wheelTravel" in ch and stepped:
        findings.append(_f("warn", "bad_wheel", spot,
                           "slider: wheelSpacing and wheelTravel are both set; on a stepped wheel wheelSpacing wins "
                           "(spacing x steps is the travel), so wheelTravel does nothing"))
    fine = ch.get("wheelFineStep")
    if fine is not None:
        ratio = step / fine if stepped and _is_number(fine) and fine > 0 else 0
        if ch.get("wheelFine") is False:
            findings.append(_f("warn", "bad_wheel", spot, "slider.wheelFineStep does nothing with wheelFine false"))
        elif not (whole and abs(ratio - round(ratio)) < 1e-6 and 2 <= round(ratio) <= 100):
            findings.append(_f("warn", "bad_wheel", spot,
                               f"slider.wheelFineStep = {fine!r} is ignored: it must divide step ({step!r}) 2 to 100 "
                               f"times, and max - min must be a whole number of steps"))
    if ch.get("wheelEnds") == "wrap" and stepped and not whole:
        findings.append(_f("warn", "bad_wheel", spot,
                           "slider: an endless wheel (wheelEnds 'wrap') wants max - min to be a whole number of "
                           "steps; max is the same place as min"))


#: The touch pad (CAR-TER aif-av2xy.2, touchpad.md). The words and clamps are the app's (TouchpadConfig.swift:
#: TouchpadMode, TouchpadGesture.optional, TouchpadSettings' ranges, maxZones).
_TOUCHPAD_MODES = ("remote", "pointer", "scrub")
_TOUCHPAD_HAPTICS = ("off", "light", "full")
_TOUCHPAD_GESTURES = ("tap", "doubleTap", "longPress", "swipe", "flick", "edgeTap", "twoFingerTap", "scroll",
                      "ring", "pinch", "twist", "threeFingerTap", "pressRepeat")
_TOUCHPAD_RANGES = {"sensitivity": (0.25, 4), "stepDistance": (16, 200), "repeatDelay": (0.15, 3),
                    "repeatRate": (0.03, 2), "longPressTime": (0.2, 3), "doubleTapTime": (0.15, 0.6),
                    "edgeSize": (0.05, 0.4), "glowStrength": (0, 1)}
_TOUCHPAD_BOOLS = ("invertScroll", "showTrail", "showHints")
_TOUCHPAD_KEYS = (set(("mode", "gestures", "zones", "glowColor", "haptics", "events"))
                  | set(_TOUCHPAD_RANGES) | set(_TOUCHPAD_BOOLS))
MAX_TOUCHPAD_ZONES = 24
#: What may follow a gesture in an events key (`swipe.left`): the gesture's direction, edge, zone name or turn.
_TOUCHPAD_EVENT_PARTS = {"swipe": ("up", "down", "left", "right"), "flick": ("up", "down", "left", "right"),
                         "edgeTap": ("up", "down", "left", "right"), "ring": ("cw", "ccw"), "zoneTap": None}


def _touchpad_findings(ch: dict, spot: str, findings: list) -> None:
    """`touchpadConfig`: its words, number ranges, zones and events keys. Warnings: the app falls back or clamps."""
    cfg = ch.get("touchpadConfig")
    if cfg is None:
        return
    def warn(detail: str) -> None:
        findings.append(_f("warn", "bad_touchpad", spot, detail))
    if not isinstance(cfg, dict):
        warn("touchpad.touchpadConfig must be an object")
        return
    for key in sorted(set(cfg) - _TOUCHPAD_KEYS):
        warn(f"touchpadConfig: unknown key '{key}'")
    for key, words in (("mode", _TOUCHPAD_MODES), ("haptics", _TOUCHPAD_HAPTICS)):
        if key in cfg and cfg[key] not in words:
            warn(f"touchpadConfig.{key} = {cfg[key]!r} is not one of {list(words)}; the app falls back to the default")
    gestures = cfg.get("gestures")
    if gestures is not None:
        if not isinstance(gestures, list) or not all(isinstance(g, str) for g in gestures):
            warn("touchpadConfig.gestures must be a list of gesture names")
        else:
            for g in gestures:
                if g not in _TOUCHPAD_GESTURES:
                    warn(f"touchpadConfig.gestures: '{g}' is not a gesture that can be switched "
                         f"({', '.join(_TOUCHPAD_GESTURES)})")
    for key, (lo, hi) in _TOUCHPAD_RANGES.items():
        if key in cfg:
            v = cfg[key]
            if not _is_number(v):
                warn(f"touchpadConfig.{key} must be a number ({lo} to {hi})")
            elif not lo <= v <= hi:
                warn(f"touchpadConfig.{key} = {v} is outside {lo} to {hi}; the app clamps it")
    for key in _TOUCHPAD_BOOLS:
        if key in cfg and not isinstance(cfg[key], bool):
            warn(f"touchpadConfig.{key} must be true or false")
    if "glowColor" in cfg and not isinstance(cfg["glowColor"], str):
        warn("touchpadConfig.glowColor must be a color string")
    zone_names = _touchpad_zone_findings(cfg.get("zones"), warn)
    events = cfg.get("events")
    if events is not None and not isinstance(events, dict):
        warn("touchpadConfig.events must be an object: gesture name to action")
    for key in events if isinstance(events, dict) else ():
        gesture, _, part = str(key).partition(".")
        if gesture not in contractmod.TOUCHPAD_GESTURES:
            warn(f"touchpadConfig.events: '{key}' is not a touch pad gesture")
        elif part:
            allowed = _TOUCHPAD_EVENT_PARTS.get(gesture, ())
            if allowed is None:
                if part not in zone_names:
                    warn(f"touchpadConfig.events: '{key}' names zone '{part}', which touchpadConfig.zones lacks")
            elif part not in allowed:
                warn(f"touchpadConfig.events: '{key}': after '{gesture}.' comes "
                     f"{' or '.join(allowed) if allowed else 'nothing'}")


def _touchpad_zone_findings(zones, warn) -> set:
    """Zones are named rectangles in fractions of the pad; returns the names."""
    names: set = set()
    if zones is None:
        return names
    if not isinstance(zones, list):
        warn("touchpadConfig.zones must be a list")
        return names
    if len(zones) > MAX_TOUCHPAD_ZONES:
        warn(f"touchpadConfig.zones has {len(zones)} zones; the app keeps the first {MAX_TOUCHPAD_ZONES}")
    for i, z in enumerate(zones):
        if not isinstance(z, dict) or not isinstance(z.get("name"), str) or not z.get("name"):
            warn(f"touchpadConfig.zones[{i}] needs a name")
            continue
        if z["name"] in names:
            warn(f"touchpadConfig.zones[{i}]: a second zone named '{z['name']}'")
        names.add(z["name"])
        box = [z.get(k) for k in ("x", "y", "w", "h")]
        if not all(_is_number(v) for v in box):
            warn(f"touchpadConfig.zones[{i}] ('{z['name']}') needs numbers x, y, w and h (fractions of the pad)")
        elif not (0 <= box[0] <= 1 and 0 <= box[1] <= 1 and box[2] > 0 and box[3] > 0
                  and box[0] + box[2] <= 1 + 1e-9 and box[1] + box[3] <= 1 + 1e-9):
            warn(f"touchpadConfig.zones[{i}] ('{z['name']}') reaches outside the pad: x, y, w and h are fractions "
                 f"of its width and height, 0 to 1")
    return names


def _slider_findings(ch: dict, spot: str, findings: list) -> None:
    _wheel_findings(ch, spot, findings)
    if ch.get("orientation") != "vertical":
        return
    span = gridmod.child_span(ch)
    if span[1] > MAX_VERTICAL_SLIDER_ASPECT * span[0]:
        findings.append(_f("warn", "slider_shape", spot,
                           f"vertical slider spans {span[0]} row(s) x {span[1]} column(s): a cell much "
                           f"wider than tall squashes it; give it more rows or fewer columns"))


def dynamic_list_findings(layout: dict) -> list[dict]:
    """Lint the dynamic-lists fields: grid.scroll/snap/peek, list axis/snap/search,
    `customize`, and vertical sliders in wide cells. Never raises."""
    findings: list[dict] = []
    if not isinstance(layout, dict):
        return findings
    conn = layout.get("connection")
    if isinstance(conn, dict) and "customize" in conn:
        _customize_findings(conn["customize"], "root.connection.customize", findings)
    tabs = layout.get("tabs")
    if not isinstance(tabs, list):
        return findings
    placed: list = []
    for ti, tab in enumerate(tabs):
        if isinstance(tab, dict):
            _walk_controls(tab.get("children"), f"tab[{ti}]", placed, groups=True)
    by_id = {c["id"]: c for c, _ in placed if isinstance(c.get("id"), str)}
    for ch, spot in placed:
        ctype = ch.get("type")
        if ctype == "group":
            _grid_scroll_findings(ch.get("grid"), spot, findings)
            if "customize" in ch:
                _customize_findings(ch["customize"], f"{spot}.customize", findings)
        elif ctype in LIST_TYPES:
            _list_findings(ch, spot, by_id, findings)
        elif ctype == "slider":
            _slider_findings(ch, spot, findings)
        elif ctype == "touchpad":
            _touchpad_findings(ch, spot, findings)
        tpl = ch.get("itemTemplate")
        if isinstance(tpl, dict):
            if "customize" in tpl:
                _customize_findings(tpl["customize"], f"{spot}.itemTemplate.customize", findings)
            _grid_scroll_findings(tpl.get("grid"), f"{spot}.itemTemplate", findings)
            sub: list = []
            _walk_controls(tpl.get("children"), f"{spot}.itemTemplate", sub, groups=True)
            for sc, sspot in sub:
                if sc.get("type") == "slider":
                    _slider_findings(sc, sspot, findings)
                elif sc.get("type") == "touchpad":
                    _touchpad_findings(sc, sspot, findings)
    return findings
