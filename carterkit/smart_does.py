"""The closed set behind `does=` and `source=`: what the app can do for a control by itself.

`button = layout.ui.button("+1", does=glasses.add(1))` says what pressing does in a form the app can
read, show in its editor and run without the layout's Python. Anything else is a handler.
`Layout.plan()` decides, control by control, whether the app runs it (fast path) or layout logic does.
Written to run on the phone engine too: no `ast`, no regex flags, no `{**a}`.
"""

KEPT = "kept"       # the one singleton collection (and the one local source) the app keeps values in
KEEP_HINT = "add keep=True to run it on every phone"
NAMES = "add, sub, set, toggle"


class Used(dict):
    """What the static check found: `{control id: text}` for each control code seems to use.
    `suspected` holds the ids it could not prove (a code-wide trip-wire, a control with no name in the
    file); every other id is a definite use."""
    suspected = frozenset()


def static_names(layout, namespace):
    """What the static check needs to know of the live objects, as plain JSON-ready data: which module-level
    names of `namespace` (the file's globals) are bound to the layout, to controls, to `ui` objects and to
    actions. `carterkit.smart_static.used_from` reads the source text with it. Runs on the phone engine."""
    from .smart_ui import UI, Control
    names = {}
    layout_names = []
    control_names = []
    ui_names = []
    actions = {}
    for key, val in list(namespace.items()):
        if not isinstance(key, str):
            continue
        if val is layout:
            layout_names.append(key)
        for c in layout._controls:
            if val is c:
                names[key] = c.id
        if isinstance(val, Control):
            control_names.append(key)
        if isinstance(val, UI):
            ui_names.append(key)
        acts = val if isinstance(val, (list, tuple)) and val and all(isinstance(a, Action) for a in val) else [val]
        if all(isinstance(a, Action) for a in acts):
            actions[key] = [a.control.id for a in acts]
    internals = ("_controls", "_ids", "_tabs", "_runtime", "_decorators", "_groups", "_globals", "_open", "_implicit")
    handlers = bool(layout._decorators)
    for c in layout._controls:
        if c._handlers:
            handlers = True
    return {"names": names, "layout_names": layout_names, "control_names": control_names, "ui_names": ui_names,
            "actions": actions, "private": [a for a in internals if hasattr(layout, a)],
            "controls": [c.id for c in layout._controls], "handlers": handlers}


def package_of(layout, used):
    """What a build takes from a layout that has run: `{"layout": the dict the app reads, "meta": {id, name,
    version, hosts, wake, plan, plan_errors, handlers, kept}}`. `used` is the static check's result (a `Used`,
    or None when the code could not be read). The layout is told its plan. One definition for a build on a
    computer's Python and one inside the phone engine."""
    plan_ = layout.plan(used=used)
    layout.apply_plan(plan_)
    errs = plan_errors(plan_)
    wake = []
    for kind in [d[0] for d in layout._decorators] + ["daily" for c in layout._controls if c.daily and not c._on_app]:
        w = {"on_wake": "refresh", "daily": "daily"}.get(kind)
        if w and w not in wake:
            wake.append(w)
    handlers = []
    for name in [getattr(d[2], "__name__", "?") for d in layout._decorators] + [
            getattr(h[0], "__name__", "?") for c in layout._controls for h in c._handlers]:
        if name not in handlers:
            handlers.append(name)
    kept = {}
    for c in layout._controls:
        if c.keep:
            kept[c.id] = {"label": c._label or c.id, "runs": plan_[c.id]["runs"],
                          "type": _field_type(c._d.get("defaultValue")), "daily": bool(c.daily)}
    meta = {"id": layout.id, "name": layout.name, "version": layout.version, "hosts": list(layout.hosts),
            "wake": wake, "plan": plan_, "plan_errors": [list(e) for e in errs], "handlers": handlers, "kept": kept}
    return {"layout": layout.to_dict(None if errs else plan_), "meta": meta}


def _err(text):
    from .smart import LayoutError
    return LayoutError(text)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v not in (float("inf"), float("-inf"))


def _kind(control):
    from .smart_kinds import KINDS
    return KINDS[control._d["type"]]


def is_number_valued(control):
    return "number" in _kind(control)["receives"]


def is_bool_valued(control):
    return "bool" in _kind(control)["receives"]


def _name(control):
    return control._label or control.id


#: Controls whose own change (the person using them) the app can keep by itself: the new value goes
#: straight into the control's own field, with no action in between. A toggle (bool), a text input
#: (string) and the two number inputs whose action is a plain `set` of {{value}} into a number.
#: Every other control that emits a value (a picker, a segmented control, a date or colour picker,
#: an accordion, a carousel...) runs on layout logic in this version.
OWN_CHANGE_FAST = ("toggle", "textInput", "slider", "stepper")


def own_change_blocker(control):
    """Why a control whose own change is its value (a toggle, slider, text input...) cannot run on the
    app's fast path, or None. A daily one resets at midnight, which only layout logic does, kept or not;
    a kept one must be of a kind the app can keep by itself. Events that are not the control's own
    value (a tap on a chart, list or compass) are not a change of it."""
    k = _kind(control)
    if not k["emits"] or k["emits"]["what"] != "value" or not k["receives"]:
        return None
    if control.daily:
        return "%s resets daily, so changing it by hand needs layout logic in this version" % _name(control)
    if control.keep and control.type not in OWN_CHANGE_FAST:
        return "a %s's own change is not on the app's fast path in this version" % control.type
    return None


class Action:
    """What the app can do to one control. Made by the control's `add`, `sub`, `set` or `toggle`."""
    verb = ""

    def __init__(self, control):
        self.control = control

    def describe(self):
        raise NotImplementedError

    def form(self):
        """The data form the app stores: what to do and to which control."""
        raise NotImplementedError

    def _target_why(self):
        """Why the target itself blocks this action's fast form (not counting keep), or None."""
        c = self.control
        if c.shared:
            return "%s is shared=True, which needs layout logic" % _name(c)
        return None

    def blocker(self, emitter):
        """Why this action has no fast form when `emitter` runs it (not looking at what else touches the
        controls), or None. KEEP_HINT when the only thing missing is keep=True on the target."""
        kind = _kind(emitter)
        if emitter._does_many:
            return "a list of actions in does= runs as layout logic in this version"
        if not kind["emits"] or kind["emits"]["what"] != "press":
            return ("a %s's does= runs as layout logic in this version (only a button's press runs on the "
                    "app's fast path)" % emitter.type)
        if emitter.shared:
            return "%s is shared=True, which needs layout logic" % _name(emitter)
        why = self._target_why()
        if why:
            return why
        if not self.control.keep:
            return KEEP_HINT
        return None

    def fast(self, emitter, plan):
        """The app's form of this action when `emitter` runs it, else None. It has one only when the
        action itself has a form and the plan says both the emitter and the target run in the app."""
        if self.blocker(emitter) is not None:
            return None
        if plan[emitter.id]["runs"] != "app" or plan[self.control.id]["runs"] != "app":
            return None
        return self.form()

    def run(self, control=None):
        """Do it as layout logic: set the target control's value."""
        raise NotImplementedError


class Add(Action):
    """`count.add(n)` in `does=`: the button adds `n` to the control's number."""
    verb = "add"

    def __init__(self, control, n):
        Action.__init__(self, control)
        self.n = n

    def describe(self):
        return "add %s to %s" % (self.n, _name(self.control))

    def form(self):
        return {"do": "add", "control": self.control.id, "n": self.n}

    def lower(self, infos):
        """The app's JSON action for this (see `Layout.to_dict(plan)`); `infos` is `fast_values`."""
        t = infos[self.control.id]
        if t["log"]:
            return _insert(t["log"], self.n)
        return {"method": "local", "op": "increment", "collection": KEPT, "field": t["field"], "by": self.n}

    def run(self, control=None):
        c = self.control
        c.value = (c.value or 0) + self.n


class Sub(Add):
    """`count.sub(n)` in `does=`: the button subtracts `n` from the control's number."""
    verb = "sub"

    def describe(self):
        return "subtract %s from %s" % (self.n, _name(self.control))

    def form(self):
        return {"do": "sub", "control": self.control.id, "n": self.n}

    def lower(self, infos):
        t = infos[self.control.id]
        if t["log"]:
            return _insert(t["log"], -self.n)
        return {"method": "local", "op": "decrement", "collection": KEPT, "field": t["field"], "by": self.n}

    def run(self, control=None):
        c = self.control
        c.value = (c.value or 0) - self.n


class SetTo(Action):
    """`count.set(v)` in `does=`: the button puts `v` in the control."""
    verb = "set"

    def __init__(self, control, v):
        Action.__init__(self, control)
        self.v = v

    def describe(self):
        return "set %s to %r" % (_name(self.control), self.v)

    def form(self):
        return {"do": "set", "control": self.control.id, "value": self.v}

    def _target_why(self):
        if self.control.daily:
            return "set on %s, which resets daily, needs layout logic" % _name(self.control)
        seed = self.control._d.get("defaultValue")
        if self.control.keep and seed is not None and _field_type(seed) != _field_type(self.v):
            return ("set on %s puts %s in a control that starts as %s, which the app's store cannot keep; layout logic does it"
                    % (_name(self.control), _kind_name(self.v), _kind_name(seed)))
        if isinstance(self.v, str) and "{{" in self.v:
            return "set on %s writes text with {{ in it, which the app would read as a token; layout logic does it" % _name(self.control)
        return Action._target_why(self)

    def lower(self, infos):
        return {"method": "local", "op": "set", "collection": KEPT, "set": {infos[self.control.id]["field"]: self.v}}

    def run(self, control=None):
        self.control.value = self.v


class Toggle(Action):
    """`lamp.toggle()` in `does=`: the button flips the on/off control."""
    verb = "toggle"

    def describe(self):
        return "toggle %s" % _name(self.control)

    def form(self):
        return {"do": "toggle", "control": self.control.id}

    def _target_why(self):
        if self.control.daily:
            return "toggle on %s, which resets daily, needs layout logic" % _name(self.control)
        return Action._target_why(self)

    def lower(self, infos):
        return {"method": "local", "op": "toggle", "collection": KEPT, "field": infos[self.control.id]["field"]}

    def run(self, control=None):
        self.control.value = not self.control.value


class WebSource:
    """`layout.web(url, path=..., every=...)`: the app reads `path` of the JSON at `url` into a control."""

    def __init__(self, url, path, every):
        self.url = url
        self.path = path
        self.every = every

    def describe(self):
        return "read %s of %s every %s s" % (self.path, self.url, self.every)

    def form(self):
        return {"source": "web", "url": self.url, "path": self.path, "every": self.every}

    def fast(self, control, plan):
        return self.form() if plan[control.id]["runs"] == "app" else None

    def lower(self):
        """The control's sync entry for the app's own http polling."""
        return {"method": "http", "url": self.url, "interval": self.every, "valuePath": self.path,
                "staleAfter": 3 * self.every}

    def host(self):
        """The host of the address, in lower case (no user, port or path)."""
        return _host_of(self.url)

    def run(self, control):
        raise _err("a web source is read by the app; as layout logic, use @layout.feed(url, into=control)")


def host_name_ok(name):
    """A host name as the layout's hosts hold it: letters, digits, - and ., no empty part."""
    if not isinstance(name, str) or name == "" or name[0] == "." or name[-1] == "." or ".." in name:
        return False
    for ch in name:
        if not (("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9") or ch in "-."):
            return False
    return True


def _host_of(url):
    """The host of an http(s) address, in lower case: no user, port, path, query or fragment. An IPv6 address
    keeps its brackets ("[::1]"), without the port after them."""
    rest = url.split("://", 1)[1]
    for stop in ("/", "?", "#"):
        rest = rest.split(stop, 1)[0]
    rest = rest.rsplit("@", 1)[-1]
    if rest.startswith("["):
        return rest.split("]", 1)[0].lower() + "]"
    return rest.split(":", 1)[0].lower()


_EXAMPLE = "like https://api.example.com/t"


def web(url, path, every=900):
    """Check and build a WebSource."""
    if not isinstance(url, str) or not (url.startswith("https://") or url.startswith("http://")):
        raise _err("web: the address starts with https://, got %r" % (url,))
    for ch in url:
        if ch == "\\":
            raise _err("web: the address has a backslash; write it as the browser shows it, %s" % _EXAMPLE)
        if ch in " \t\r\n":
            raise _err("web: the address has a space in it; write it as the browser shows it, %s" % _EXAMPLE)
    host = _host_of(url)
    if host == "":
        raise _err("web: the address has no host; write it in full, %s; got %r" % (_EXAMPLE, url))
    if host.startswith("["):
        raise _err("web: %s is an IPv6 address; the app reads a web source from a host name, %s" % (host, _EXAMPLE))
    if not host_name_ok(host):
        raise _err("web: %r is not a host name (letters, digits, - and . only), %s" % (host, _EXAMPLE))
    if not isinstance(path, str) or path == "" or "" in path.split("."):
        raise _err("web: path= names the part of the answer to show, as names joined by dots, like path=\"main.temp\"; got %r" % (path,))
    if not _num(every) or every < 60 or every > 86400:
        raise _err("web: every= is 60 to 86400 seconds between reads, not %r" % (every,))
    return WebSource(url, path, every)


# ---- the builders behind Control.add / sub / set / toggle ----
def make_add(control, n, sub=False):
    word = "sub" if sub else "add"
    if not is_number_valued(control):
        raise _err("%s: %s() works on a control that holds a number; %s holds %s"
                   % (_name(control), word, control.type, _kind(control)["says"] or "no value"))
    if not _num(n):
        raise _err("%s: %s() takes a number, got %r" % (_name(control), word, n))
    seed = control._d.get("defaultValue")
    if seed is not None and not _num(seed):
        raise _err("%s: %s() needs a number to start from, but it starts as %s; give it value=0" % (_name(control), word, _kind_name(seed)))
    if n == 0:
        raise _err("%s: %s(0) changes nothing; the app's add and subtract need a step that is not 0" % (_name(control), word))
    return (Sub if sub else Add)(control, n)


def make_set(control, v):
    if not _kind(control)["receives"]:
        raise _err("%s: a %s has no value to set" % (_name(control), control.type))
    if isinstance(v, float) and not _num(v):
        raise _err("%s: set() cannot use %r; give a finite number" % (_name(control), v))
    return SetTo(control, control._convert(v))


def make_toggle(control):
    if not is_bool_valued(control):
        raise _err("%s: toggle() works on a control that holds on or off; %s holds %s"
                   % (_name(control), control.type, _kind(control)["says"] or "no value"))
    return Toggle(control)


def check_does(layout, owner, does):
    """`does=` as a list of actions (one or many), or a LayoutError that names the documented ones."""
    kind = _kind(owner)
    if not kind["emits"]:
        raise _err("%s only shows a value; give does= to the button that changes it" % owner.type)
    many = does if isinstance(does, (list, tuple)) else [does]
    if isinstance(does, (list, tuple)) and not does:
        raise _err("%s: does= is empty; give actions like %s.add(1)" % (_name(owner), "a_control"))
    for a in many:
        if not isinstance(a, Action):
            raise _err("%s: does= takes actions from a control (%s), like does=count.add(1); for anything else "
                       "write a handler with @%s.on; got %r" % (_name(owner), NAMES, owner.id, a))
        if a.control._layout is not layout:
            raise _err("%s: does= names a control of another layout" % _name(owner))
    return list(many)


def check_source(owner, source):
    if not _kind(owner)["receives"]:
        raise _err("%s has no value to fill; give source= to a control that shows one" % owner.type)
    if owner.shared or owner.keep or owner.daily:
        raise _err("%s: source= fills it from the web by itself on every copy, so drop shared=, keep= and daily=" % _name(owner))
    if not isinstance(source, WebSource):
        raise _err("%s: source= takes layout.web(url, path=...), the one source the app reads for you; for "
                   "anything else write a @layout.feed handler; got %r" % (_name(owner), source))
    return source


def plan(layout, used=None):
    """For each control id: {"runs": "app" | "logic", "why": text}. `used` maps control id to a text
    saying which code reads or writes it (from the static check); None when it is not known.

    One decision feeds everything: a control runs in the app only when nothing needs layout logic
    for it; a button runs in the app only when every action it does has a form and its targets run
    in the app; an action has a fast form only then (`Action.fast`)."""
    controls = layout._controls
    any_handler = bool(layout._decorators)
    for c in controls:
        if c._handlers:
            any_handler = True
    unknown = used is None and any_handler
    why = {}
    keep_needed = {}
    for c in controls:
        why[c.id] = []
        keep_needed[c.id] = False

    def add(cid, text):
        if text not in why[cid]:
            why[cid].append(text)

    errors = {}
    suspected = getattr(used, "suspected", frozenset()) if used is not None else frozenset()
    for c in controls:
        if c._source is not None:
            uses = []
            if used is not None and c.id in used and c.id not in suspected:
                uses.append(used[c.id])
            if c._handlers and not uses:
                uses.append("handler %s uses it" % getattr(c._handlers[0][0], "__name__", "?"))
            for em in controls:
                for a in em._does:
                    if a.control is c and ("%s changes it" % _name(em)) not in uses:
                        uses.append("%s changes it" % _name(em))
            if uses:
                errors[c.id] = ("'%s' gets its number from the web by itself, so layout logic can't use it in this version; "
                                "to use the number in Python, read it with @layout.feed(url, every=..., into=...) instead. "
                                "Used by: %s" % (_name(c), "; ".join(uses)))
    for c in controls:
        k = _kind(c)
        if c._source is not None:
            continue                  # the app always fetches it itself: used by code is an error, never logic
        if c.shared:
            add(c.id, "shared=True needs layout logic (peers)")
        if used is not None and c.id in used:
            add(c.id, used[c.id])
        if c._handlers and not (used is not None and c.id in used and "handler" in used[c.id]):
            add(c.id, "handler %s uses it" % getattr(c._handlers[0][0], "__name__", "?"))
        if unknown and (k["receives"] or k["emits"]):
            add(c.id, "the layout's source is not checked, so a handler might use it")
        w = own_change_blocker(c)
        if w:
            add(c.id, w)
        if c.keep and c.daily and not c.shared:
            if not is_number_valued(c) or not _num(c._d.get("defaultValue")):
                add(c.id, "a daily value in the app is a number that counts from 0; %s holds %s" % (_name(c), _kind(c)["says"] or "no number"))
            elif c._d.get("defaultValue") != 0:
                add(c.id, "%s resets daily to its starting value, which the app does only from 0; start it at value=0" % _name(c))
    for em in controls:
        for a in em._does:
            if a.control._source is not None:
                continue
            w = a.blocker(em)
            if w == KEEP_HINT:
                keep_needed[a.control.id] = True
            elif w:
                add(a.control.id, w)
                add(em.id, w)
    # What is settled so far is each control's own reasons. Now a button follows its targets ("pulled")
    # and a target follows its buttons ("pushed"), until nothing changes. A link adds one fixed
    # sentence, once. Only own and pushed reasons are pushed on: a button that is logic merely
    # because its target is does not make that target any more logic.
    own = dict((cid, list(parts)) for cid, parts in why.items())
    pushed = dict((cid, []) for cid in why)
    pulled = dict((cid, []) for cid in why)
    done = set()
    changed = True
    while changed:
        changed = False
        for em in controls:
            for a in em._does:
                t = a.control
                if t._source is not None:
                    continue
                key = (em.id, id(a))
                t_bad = own[t.id] or pushed[t.id] or pulled[t.id] or keep_needed[t.id]
                if t_bad and ("t", key) not in done:
                    done.add(("t", key))
                    if own[t.id] or pushed[t.id]:
                        text = "%s needs layout logic, because %s does" % (a.describe(), _name(t))
                    else:
                        text = "%s needs layout logic: %s" % (a.describe(), KEEP_HINT if keep_needed[t.id] else
                                                              "what it sets needs layout logic")
                    pulled[em.id].append(text)
                    changed = True
                if (own[em.id] or pushed[em.id] or keep_needed[em.id]) and ("e", key) not in done:
                    done.add(("e", key))
                    pushed[t.id].append("%s runs as layout logic, so what it does to %s does too" % (_name(em), _name(t)))
                    changed = True
    for cid in why:
        for part in pushed[cid] + pulled[cid]:
            add(cid, part)
    out = {}
    for c in controls:
        parts = why[c.id]
        if parts:
            out[c.id] = {"runs": "logic", "why": "; ".join(parts)}
        elif keep_needed[c.id]:
            out[c.id] = {"runs": "logic", "why": KEEP_HINT}
        else:
            out[c.id] = {"runs": "app", "why": ""}
        if c.id in errors:
            out[c.id]["error"] = errors[c.id]
    return out


def plan_errors(plan):
    """The build errors of a plan, as `[(control id, text)]`: what the author must change (not a fallback to logic)."""
    return [(cid, v["error"]) for cid, v in plan.items() if v.get("error")]


# ---- writing the fast path into the layout (Layout.to_dict(plan)) ----
RESERVED_FIELDS = ("id", "createdAt", "updatedAt", "_hlc", "count", "total", "rows", "first", "value")
MAX_FIELD = 64          # a field name: ^[a-z][A-Za-z0-9_]{0,63}$
MAX_COLLECTION = 48     # a collection name: ^[a-z][A-Za-z0-9_]{0,47}$
MAX_FIELDS = 64         # fields in one collection
MAX_COLLECTIONS = 32    # collections in one source
DAILY_LOG_ROWS = 50000  # rows in a daily counter's log: after that the app refuses new presses (no clean-up yet)


def _hash(text):
    """A short stable hash (FNV-1a, 8 hex digits): the same on every build and on the phone."""
    h = 2166136261
    for ch in text:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return "%08x" % h


def field_name(cid):
    """The control id as a field name of the app's store: hyphens become _, a first character that is
    not a lower-case letter gets f_ in front, a reserved name gets _kept, one over 64 characters is cut and
    ends in a hash of the id. The same id always gives the same name."""
    s = ""
    for ch in cid:
        ok = ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9") or ch == "_"
        s += ch if ok else "_"
    if not ("a" <= s[:1] <= "z"):
        s = "f_" + s
    if s in RESERVED_FIELDS:
        s += "_kept"
    if len(s) > MAX_FIELD:
        s = s[:MAX_FIELD - 9] + "_" + _hash(cid)
    return s


def log_name(field):
    """The collection name of a daily counter's log: `<field>_log`, cut with a hash of the field when
    that would pass 48 characters."""
    n = field + "_log"
    if len(n) > MAX_COLLECTION:
        n = field[:MAX_COLLECTION - 13] + "_" + _hash(field) + "_log"
    return n


def _insert(log, n):
    return {"method": "local", "op": "insert", "collection": log, "set": {"by": n, "at": "{{now}}"}}


def _kind_name(v):
    t = _field_type(v)
    return {"bool": "on or off", "string": "text", "json": "a list or table", "number": "a number"}[t]


def _field_type(v):
    if isinstance(v, bool):
        return "bool"
    if _num(v):
        return "number"
    if isinstance(v, str):
        return "string"
    return "json"


def fast_values(layout, plan):
    """What the app stores for each control the plan puts in the app and keeps: `{control id: info}` with
    `field`, `type`, `default`, `log` (the daily log's collection, else None) and `web` (a WebSource, else None)."""
    out = {}
    seen = {}               # field names, in the one `kept` collection
    seen_logs = {}          # collection names: a different namespace from fields
    for c in layout._controls:
        if plan.get(c.id, {}).get("runs") != "app" or c._d["type"] not in _all_kinds() or not _kind(c)["receives"]:
            continue
        if c._source is not None:
            out[c.id] = {"field": None, "type": None, "default": None, "log": None, "web": c._source}
            continue
        if not c.keep:
            continue
        field = field_name(c.id)
        if field in seen:
            raise _err("%s and %s would both be kept as '%s'; give one of them a different id=" % (seen[field], c.id, field))
        seen[field] = c.id
        default = c._d.get("defaultValue")
        log = log_name(field) if c.daily else None
        if log is not None and log in seen_logs:
            raise _err("%s and %s would both be logged as '%s'; give one of them a different id=" % (seen_logs[log], c.id, log))
        if log is not None:
            seen_logs[log] = c.id
        out[c.id] = {"field": field, "type": _field_type(default), "default": default, "log": log, "web": None}
    return out


def _all_kinds():
    from .smart_kinds import KINDS
    return KINDS


def _find(node, ids, found):
    if isinstance(node, dict):
        if node.get("id") in ids and "type" in node:
            found[node["id"]] = node
        for v in node.values():
            _find(v, ids, found)
    elif isinstance(node, list):
        for v in node:
            _find(v, ids, found)


def _put(node, path, value):
    parts = path.split(".")
    for key in parts[:-1]:
        if not isinstance(node.get(key), dict):
            node[key] = {}
        node = node[key]
    node[parts[-1]] = value


def _drop(node, path, value):
    """Remove the wiring `value` at `path` (dotted) when it is exactly that, and any parent it leaves empty."""
    parts = path.split(".")
    chain = [node]
    for key in parts[:-1]:
        node = node.get(key)
        if not isinstance(node, dict):
            return
        chain.append(node)
    if chain[-1].get(parts[-1]) != value:
        return
    del chain[-1][parts[-1]]
    for i in range(len(parts) - 1, 0, -1):
        if chain[i]:
            break
        del chain[i - 1][parts[i - 1]]


def lower_sources(layout, out):
    """Without a plan (every other control wired for layout logic), a web source is still the app's own http
    sync: the app reads it by itself on every copy, a computer hub's too."""
    from .bind import command
    ids = set(c.id for c in layout._controls if c._source is not None)
    if not ids:
        return
    found = {}
    _find(out["tabs"], ids, found)
    for c in layout._controls:
        node = found.get(c.id)
        if c._source is None or node is None:
            continue
        node["sync"] = [c._source.lower()]
        k = _kind(c)
        if k["emits"]:
            _drop(node, k["emits"]["field"], command(c.id))


def lower(layout, plan, out):
    """Write the fast path into `out` (the dict `Layout.to_dict` is building): the `kept` local source and,
    on the controls the plan puts in the app, the app's own sync and actions. Controls it leaves
    on layout logic are not touched."""
    errs = plan_errors(plan)
    if errs:
        raise _err(errs[0][1])
    infos = fast_values(layout, plan)
    emitters = []
    for c in layout._controls:
        if plan.get(c.id, {}).get("runs") == "app" and len(c._does) == 1 and not c._does_many:
            form = c._does[0].fast(c, plan)
            if form is not None:
                emitters.append(c)
    kept = {}
    defaults = {}
    collections = {}
    for info in infos.values():
        if info["web"] is not None:
            continue
        if info["log"]:
            collections[info["log"]] = {"fields": {"by": "number", "at": "date"}}
        else:
            kept[info["field"]] = info["type"]
            defaults[info["field"]] = info["default"]
    if kept:
        if len(kept) > MAX_FIELDS:
            raise _err("%d values are kept by the app, but it keeps at most %d per layout; keep fewer, or let layout logic keep the rest"
                       % (len(kept), MAX_FIELDS))
        collections[KEPT] = {"singleton": True, "fields": kept, "defaults": defaults}
    if collections:
        if len(collections) > MAX_COLLECTIONS:
            raise _err("the app keeps at most %d collections per layout (one for kept values plus one per daily counter), "
                       "but this layout needs %d; make fewer counters daily" % (MAX_COLLECTIONS, len(collections)))
        out["sources"] = {KEPT: {"type": "local", "collections": collections}}
    found = {}
    app = set(c.id for c in layout._controls if plan.get(c.id, {}).get("runs") == "app")
    _find(out["tabs"], app, found)
    from .bind import command, listen
    from .smart import STATE
    for cid in app:
        node = found.get(cid)
        if node is None:
            continue
        if node.get("sync") == [listen(cid, filter={"msg_type": STATE})]:
            del node["sync"]                    # the app runs it: nothing arrives from layout logic
        k = _kind([c for c in layout._controls if c.id == cid][0])
        if k["emits"]:
            _drop(node, k["emits"]["field"], command(cid))
    for cid, info in infos.items():
        node = found.get(cid)
        if node is None:
            continue
        c = [x for x in layout._controls if x.id == cid][0]
        if info["web"] is not None:
            node["sync"] = [info["web"].lower()]
        elif info["log"]:
            node["sync"] = [{"method": "local", "collection": info["log"], "where": {"at": {"gte": "{{today}}"}},
                             "aggregate": {"op": "sum", "field": "by"}}]
        else:
            node["sync"] = [{"method": "local", "collection": KEPT, "valuePath": "first." + info["field"]}]
            k = _kind(c)
            if c.type in OWN_CHANGE_FAST and k["emits"] and k["emits"]["what"] == "value":
                _put(node, k["emits"]["field"], {"method": "local", "op": "set", "collection": KEPT,
                                                 "set": {info["field"]: "{{value}}"}})
    for c in emitters:
        node = found.get(c.id)
        if node is not None:
            _put(node, _kind(c)["emits"]["field"], c._does[0].lower(infos))
