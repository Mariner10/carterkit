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
            actions[key] = [a.control.id for a in acts if a.control is not None]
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
        self.control = control         # the control it changes; None for a row added to records

    def layout(self):
        return self.control._layout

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

    def fits(self, owner):
        if owner.shared or owner.keep or owner.daily:
            raise _err("%s: source= fills it from the web by itself on every copy, so drop shared=, keep= and daily=" % _name(owner))

    def sync(self, owner, infos):
        return self.lower()

    def used_error(self, owner, uses):
        return ("'%s' gets its number from the web by itself, so layout logic can't use it in this version; "
                "to use the number in Python, read it with @layout.feed(url, every=..., into=...) instead. "
                "Used by: %s" % (_name(owner), "; ".join(uses)))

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
            raise _err("%s: does= takes actions from a control (%s), like does=count.add(1), or a row for records, "
                       "like does=drinks.add(ml=250); for anything else write a handler with @%s.on; got %r"
                       % (_name(owner), NAMES, owner.id, a))
        if a.layout() is not layout:
            raise _err("%s: does= names %s of another layout" % (_name(owner), "records" if a.control is None else "a control"))
    for a in many:
        if isinstance(a, RecordAdd):
            if isinstance(does, (list, tuple)):
                raise _err("%s: adding a row is something the app does by itself, so it can't sit in a list of actions; "
                           "give does=%s.add(...) a %s of its own" % (_name(owner), a.records.name,
                                                                      "control" if a.own() else "button"))
            if a.own() is not None:
                check_own_value(owner, a)
                continue
            if kind["emits"]["what"] != "press":
                hint = ""
                if owner.type in _OWN:
                    fits = [f for f in a.records.fields if a.records._type(f) in _OWN[owner.type]]
                    hint = ("; or, to add a row with the value this %s sends, give its field %s.value: does=%s.add(%s=%s.value)"
                            % (owner.type, a.records.name, a.records.name, fits[0] if fits else "field", a.records.name))
                raise _err("%s: a row is added by a button: put does=%s.add(...) on a layout.ui.button(...), with the "
                           "inputs it saves beside it in one group%s" % (_name(owner), a.records.name, hint))
            if owner.shared:
                raise _err("%s: a button that adds a row runs in the app by itself; drop shared=True" % _name(owner))
    return list(many)


def check_source(owner, source):
    if not _kind(owner)["receives"]:
        raise _err("%s has no value to fill; give source= to a control that shows one" % owner.type)
    if not isinstance(source, (WebSource, View, History)):
        raise _err("%s: source= takes what the app reads for you: layout.web(url, path=...), a view of records "
                   "(drinks.view(...)) or a daily number's past days (total.history()); for "
                   "anything else write a @layout.feed handler; got %r" % (_name(owner), source))
    source.fits(owner)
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
    parts = record_parts(layout)       # controls the app runs for records: used by code is an error too
    for c in controls:
        if c._source is not None or c.id in parts:
            uses = []
            if used is not None and c.id in used and c.id not in suspected:
                uses.append(used[c.id])
            if c._handlers and not [u for u in uses if "handler" in u]:
                uses.append("handler %s uses it" % getattr(c._handlers[0][0], "__name__", "?"))
            for em in controls:
                for a in em._does:
                    if a.control is c and ("%s changes it" % _name(em)) not in uses:
                        uses.append("%s changes it" % _name(em))
            if uses and c._source is not None:
                errors[c.id] = c._source.used_error(c, uses)
            elif uses:
                errors[c.id] = ("'%s' %s, which the app does by itself, so layout logic can't use it in this version. "
                                "Used by: %s" % (_name(c), parts[c.id], "; ".join(uses)))
    for c in controls:
        k = _kind(c)
        if c._source is not None or c.id in parts:
            continue                  # the app always does it itself: used by code is an error, never logic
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
            if a.control is None or a.control._source is not None:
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
                if t is None or t._source is not None:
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
    for c in controls:
        if isinstance(c._source, History) and "error" not in out[c.id]:
            t = c._source.control
            if out[t.id]["runs"] != "app":
                out[c.id]["error"] = ("'%s' shows the past days of %s from the log the app keeps while it counts that "
                                      "number by itself, but %s runs as layout logic: %s"
                                      % (_name(c), _name(t), _name(t), out[t.id]["why"]))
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
        if isinstance(c._source, WebSource):
            out[c.id] = {"field": None, "type": None, "default": None, "log": None, "web": c._source}
            continue
        if not c.keep or c._source is not None:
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
    """Without a plan (every other control wired for layout logic), what the app always does by itself is still
    written as the app's own: a web source is its http sync, and records are its local store (the table, the
    rows a button adds, the views that lists, charts and totals read), on every copy, a computer hub's too."""
    from .bind import command
    found = {}
    _find(out["tabs"], set(c.id for c in layout._controls) | set(g.id for g in layout._groups), found)
    for c in layout._controls:
        node = found.get(c.id)
        if not isinstance(c._source, WebSource) or node is None:
            continue
        node["sync"] = [c._source.lower()]
        k = _kind(c)
        if k["emits"]:
            _drop(node, k["emits"]["field"], command(c.id))
    collections = {}
    lower_records(layout, found, None, collections)
    if collections:
        out["sources"] = {KEPT: {"type": "local", "collections": collections}}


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
    found = {}
    app = set(c.id for c in layout._controls if plan.get(c.id, {}).get("runs") == "app")
    _find(out["tabs"], app | set(g.id for g in layout._groups), found)
    lower_records(layout, found, infos, collections)
    if collections:
        if len(collections) > MAX_COLLECTIONS:
            raise _err("the app keeps at most %d collections per layout (one for kept values, one per daily counter and "
                       "one per records table), but this layout needs %d; make fewer counters daily, or fewer tables"
                       % (MAX_COLLECTIONS, len(collections)))
        out["sources"] = {KEPT: {"type": "local", "collections": collections}}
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
        if node is not None and c._does[0].control is not None:
            _put(node, _kind(c)["emits"]["field"], c._does[0].lower(infos))


# ---- records: tables the app keeps (layout.records) ----
FIELD_TYPES = ("string", "number", "integer", "bool", "date", "json")
FIELD_OPTIONS = ("type", "label", "unit", "required", "default", "choices", "multiple", "range", "decimals", "labels",
                 "symbol", "display", "compute")
BUCKETS = ("day", "week", "month", "year")
TOTALS = ("sum", "avg", "min", "max")
ROW_FIELDS = ("id", "createdAt", "updatedAt")        # what every row has, kept by the app
VIEW_KEYWORDS = ("where", "since", "order", "limit", "group", "total", "fill")
_SINCE = {"today": "{{today}}", "week": "{{startOfWeek}}", "month": "{{startOfMonth}}", "year": "{{startOfYear}}"}
_TYPE_WORDS = {"string": "text", "number": "a number", "integer": "a whole number", "bool": "on or off",
               "date": "a date", "json": "a list or table (json)"}
#: The inputs that can fill in a field of each type, in a form.
_INPUTS = {"number": ("stepper", "slider", "textInput"), "integer": ("stepper", "slider", "textInput"),
           "string": ("textInput", "picker", "segmentedControl", "colorPicker"), "bool": ("toggle",),
           "date": ("datePicker", "textInput"), "json": ()}
_INPUTS_ANY = []                    # every control that can be a form's input, for any field
for _ts in _INPUTS.values():
    for _t in _ts:
        if _t not in _INPUTS_ANY:
            _INPUTS_ANY.append(_t)
_ROWS_IN = ("list", "logConsole")
_GROUPS_IN = ("chart", "pieChart", "heatmap", "sparkline", "list")
_HISTORY_IN = ("chart", "sparkline", "list")
#: The controls that can add a row with the value they send (`does=codes.add(code=codes.value)`), and the field
#: types that value fills. From the ControlDocs io: each emits its own value, once per deliberate use (a code read,
#: a Return, a pick, a step, a flip, a slider let go). Left out: a colorPicker (its color sheet sends while you drag,
#: so one visit would add several rows), a joystick, touchpad or radar (a stream of moves) and the controls that send
#: a position or a tap (accordion, carousel, flipCard, symbol).
OWN_VALUE = (("camera", ("string",)), ("textInput", ("string",)), ("picker", ("string",)),
             ("segmentedControl", ("string",)), ("slider", ("number", "integer")), ("stepper", ("number", "integer")),
             ("datePicker", ("date",)), ("toggle", ("bool",)))
_OWN = dict(OWN_VALUE)
_SENDS = {"string": "text", "number": "a number", "date": "a date", "bool": "on or off"}


def store_name_ok(name, most):
    """A collection or field name of the app's store: a lower-case letter, then letters, digits and _."""
    if not isinstance(name, str) or not ("a" <= name[:1] <= "z") or len(name) > most:
        return False
    for ch in name:
        if not (("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9") or ch == "_"):
            return False
    return True


def _words(name):
    """A field name as a column title: `last_seen` -> `Last seen`."""
    text = name.replace("_", " ")
    return text[:1].upper() + text[1:]


def _whole(v):
    return _num(v) and v == int(v)


def _looks_like_a_date(v):
    return (isinstance(v, str) and len(v) >= 10 and v[4] == "-" and v[7] == "-"
            and v[:4].isdigit() and v[5:7].isdigit() and v[8:10].isdigit())


def make_records(layout, name, fields):
    """Check and build what `layout.records(name, **fields)` returns."""
    if not store_name_ok(name, MAX_COLLECTION):
        raise _err("records: the name starts with a lower-case letter, then letters, digits and _ (at most %d), "
                   "like layout.records(\"drinks\", ml=\"number\"); got %r" % (MAX_COLLECTION, name))
    if name == KEPT:
        raise _err("records: '%s' is the name the app uses for kept values; pick another" % KEPT)
    for r in layout._records:
        if r.name == name:
            raise _err("records: '%s' is already declared; keep the one handle and use it again" % name)
    if not fields:
        raise _err("records: '%s' needs at least one field, like layout.records(\"%s\", ml=\"number\"); the types are %s"
                   % (name, name, ", ".join(FIELD_TYPES)))
    if len(fields) > MAX_FIELDS:
        raise _err("records: '%s' has %d fields; the app keeps at most %d in one table" % (name, len(fields), MAX_FIELDS))
    for key in fields:
        decl = fields[key]
        if key in RESERVED_FIELDS:
            raise _err("records: '%s' is a name the app uses itself (%s); call the field something else"
                       % (key, ", ".join(RESERVED_FIELDS)))
        if not store_name_ok(key, MAX_FIELD):
            raise _err("records: a field name starts with a lower-case letter, then letters, digits and _; got %r" % (key,))
        kind = decl.get("type") if isinstance(decl, dict) else decl
        if isinstance(decl, dict) and "type" not in decl:
            raise _err("records: field '%s' needs a type, like {\"type\": \"number\", \"unit\": \"ml\"}; the types are %s"
                       % (key, ", ".join(FIELD_TYPES)))
        if not isinstance(kind, str) or kind not in FIELD_TYPES:
            raise _err("records: field '%s' has no type %r; the types are %s" % (key, kind, ", ".join(FIELD_TYPES)))
        if isinstance(decl, dict):
            for opt in decl:
                if opt not in FIELD_OPTIONS:
                    raise _err("records: field '%s' has no option '%s'; documented: %s"
                               % (key, opt, ", ".join(o for o in FIELD_OPTIONS if o != "type")))
            if not _json_ok(decl):
                raise _err("records: the options of field '%s' must be plain values (text, numbers, lists)" % key)
    return Records(layout, name, fields)


def _json_ok(v):
    from .smart_ui import _json_ok as ok
    return ok(v)


class Records:
    """A table the app keeps on the phone: what `layout.records(name, **fields)` returns.

    `does=drinks.add(ml=250)` on a button adds a row; `does=codes.add(code=codes.value)` on a camera, text input,
    picker and the like adds one with the value it sends; `source=drinks.view(...)` on a list, a chart or a number
    shows the rows. The app does all of it by itself, so they run on every phone, with no layout logic.
    """

    def __init__(self, layout, name, fields):
        self._layout = layout
        self.name = name
        self.fields = fields

    def _type(self, field):
        if field in ROW_FIELDS:
            return "string" if field == "id" else "date"
        decl = self.fields[field]
        return decl["type"] if isinstance(decl, dict) else decl

    def _title(self, field):
        decl = self.fields.get(field)
        if isinstance(decl, dict) and isinstance(decl.get("label"), str):
            return decl["label"]
        return _words(field)

    def _known(self, field, what):
        if field not in self.fields and field not in ROW_FIELDS:
            raise _err("%s: '%s' has no field '%s'; its fields are: %s" % (what, self.name, field, ", ".join(self.fields)))

    def declaration(self):
        """The collection as the app's store declares it."""
        fields = {}
        for key in self.fields:
            decl = self.fields[key]
            fields[key] = _copy(decl) if isinstance(decl, dict) else decl
        return {"fields": fields, "order": list(self.fields)}

    def add(self, **values: object) -> "RecordAdd":
        """An action for `does=`: add one row when the button is pressed, like `does=drinks.add(ml=250)`.

        Give each field a fixed value, or an input control whose value the person fills in: then the inputs and the
        button sit in one group (`with layout.ui.group("New drink"):`), and the button saves them together.
        On a control that sends a value of its own, give its field `drinks.value`: each code a camera reads, each
        Return in a text input, each pick, step or flip is a row (`layout.ui.camera("Scan",
        does=codes.add(code=codes.value))`). A field you leave out stays empty. Every row also gets the moment it
        was added, by the app.

        Args:
            **values: A value for each field to fill: a number, text, True or False; `"now"` or `"today"` for a
                date field; an input control (a stepper, slider, text input, toggle, picker, date picker); or
                `drinks.value`, the value the control that does it sends.
        """
        if self._layout._runtime is not None:
            raise _err("%s.add(...) builds an action for does=: the app adds the row by itself when the button is "
                       "pressed. A handler can't add rows in this version" % self.name)
        if not values:
            raise _err("%s.add() needs at least one field, like %s.add(%s=...); its fields are: %s"
                       % (self.name, self.name, list(self.fields)[0], ", ".join(self.fields)))
        from .smart_ui import Control
        out = {}
        own = []
        for key in values:
            v = values[key]
            if key not in self.fields:
                raise _err("%s.add: '%s' has no field '%s'; its fields are: %s"
                           % (self.name, self.name, key, ", ".join(self.fields)))
            kind = self._type(key)
            decl = self.fields[key]
            if isinstance(decl, dict) and "compute" in decl:
                raise _err("%s.add: '%s' is worked out from other fields; leave it out" % (self.name, key))
            if isinstance(v, OwnValue):
                if v.records is not self:
                    raise _err("%s.add: %s.value is the value for %s.add(...); here write %s.value"
                               % (self.name, v.records.name, v.records.name, self.name))
                own.append(key)
                out[key] = v
                continue
            if isinstance(v, Control):
                if v._layout is not self._layout:
                    raise _err("%s.add: %s is a control of another layout" % (self.name, _name(v)))
                k = _kind(v)
                if not k["emits"] or k["emits"]["what"] != "value":
                    raise _err("%s.add: %s is a %s, which is not something a person fills in; a row is filled in from "
                               "inputs: %s for '%s'" % (self.name, _name(v), v.type,
                                                        " or ".join(_INPUTS[kind]) or "a fixed value", key))
                if v.type not in _INPUTS[kind]:
                    hint = ""
                    if v.type in _OWN and v.type not in _INPUTS_ANY:
                        hint = ("; a %s adds a row with what it sends by itself: give it does=%s.add(%s=%s.value), "
                                "with no Save button" % (v.type, self.name, key, self.name))
                    raise _err("%s.add: '%s' is %s, which %s can fill in; %s is a %s%s"
                               % (self.name, key, _TYPE_WORDS[kind], " or ".join(_INPUTS[kind]) or "only a fixed value",
                                  _name(v), v.type, hint))
                out[key] = v
                continue
            ok = True
            if kind == "number":
                ok = _num(v)
            elif kind == "integer":
                if _num(v) and not _whole(v):
                    raise _err("%s.add: '%s' is a whole number; got %r" % (self.name, key, v))
                ok = _num(v)
            elif kind == "bool":
                if not isinstance(v, bool):
                    raise _err("%s.add: '%s' is on or off (True or False); got %r" % (self.name, key, v))
            elif kind == "date":
                if v == "now" or v == "today":
                    v = "{{%s}}" % v
                elif not _looks_like_a_date(v):
                    raise _err("%s.add: '%s' is a date: give \"now\", \"today\" or a date like \"2026-01-31\"; got %r"
                               % (self.name, key, v))
            elif kind == "string":
                ok = isinstance(v, str)
                if ok and "{{" in v:
                    raise _err("%s.add: '%s' has {{ in its text, which the app would read as a token" % (self.name, key))
            else:
                ok = _json_ok(v)
            if not ok:
                raise _err("%s.add: '%s' is %s; got %r" % (self.name, key, _TYPE_WORDS[kind], v))
            out[key] = _copy(v)
        if len(own) > 1:
            raise _err("%s.add: %s.value fills one field, the one the control's value goes in; it is given for %s"
                       % (self.name, self.name, " and ".join("'%s'" % k for k in own)))
        if own:
            inputs = [v for v in out.values() if isinstance(v, Control)]
            if inputs:
                raise _err("%s.add: a row with %s.value is added by the control that sends it, by itself; inputs (%s) "
                           "are saved by a Save button in a group with them, so give them a row of their own"
                           % (self.name, self.name, ", ".join(_name(i) for i in inputs)))
        return RecordAdd(self, out)

    @property
    def value(self) -> "OwnValue":
        """For `does=` on the control that adds the row: the value it sends, in the field you give it.

        `layout.ui.camera("Scan", does=codes.add(code=codes.value))` adds a row with each code the camera reads; on a
        text input it is the text (on Return), on a picker or segmented control the choice, on a slider or stepper
        the number, on a date picker the date, on a toggle on or off. The app adds the row by itself.
        """
        if self._layout._runtime is not None:
            raise _err("%s.value stands for a control's value in does=%s.add(...), which the app adds by itself; a "
                       "handler can't add rows or read records in this version" % (self.name, self.name))
        return OwnValue(self)

    def view(self, *, where: dict | None = None, since: str | None = None, order: str | None = None,
             limit: int | None = None, group: str | None = None, total: str | None = None, fill: bool = False,
             **other: object) -> "View":
        """A source for `source=`: what a control shows of these records, read by the app itself.

        With nothing else it is the rows, for a list. `total=` makes it one number, for a statTile, gauge or
        label. `group=` makes it one value per group, for a chart, pieChart, sparkline or list.

        Args:
            where: Only rows whose fields match, like `where={"kind": "water"}` (the app's `where` form).
            since: Only rows added since the start of "today", "week", "month" or "year".
            order: "newest" or "oldest", or a field name ("-" in front for largest first). With `group=`:
                "key", "-key", "value" or "-value".
            limit: At most this many rows (or groups), 1 to 1000.
            group: One value per group: a field ("kind"), a date field by day, week, month or year
                ("when:day"), or just "day", "week", "month" or "year" for when each row was added.
            total: One number: "count", or a field and what to work out, like "ml:sum" (sum, avg, min, max).
                With `group=` it is worked out per group (default "count").
            fill: With a group by day, week, month or year: also show the empty ones in between.
        """
        return make_view(self, where, since, order, limit, group, total, fill, other)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        raise _err("%s.%s: records have add(...) for does= (with %s.value for the value of the control that adds the "
                   "row) and view(...) for source=, nothing else in this version" % (self.name, name, self.name))


class OwnValue:
    """`codes.value` in `does=codes.add(code=codes.value)`: the value the control that adds the row sends."""

    def __init__(self, records):
        self.records = records

    def __repr__(self):
        return "%s.value (only in does=%s.add(...))" % (self.records.name, self.records.name)


def check_own_value(owner, action):
    """`owner` adds a row with its own value (`does=codes.add(code=codes.value)`): it must be a control that sends
    one value per use, of a kind that fills that field, and keep nothing itself. A LayoutError otherwise."""
    r = action.records
    field = action.own()
    can = ", ".join(t for t, _ in OWN_VALUE)
    if owner.type not in _OWN:
        if _kind(owner)["emits"]["what"] == "press":
            raise _err("%s: a %s sends no value of its own, so %s.value has nothing to save; give the field a fixed "
                       "value, or an input beside the button in one group. %s.value is for a control that sends one: %s"
                       % (_name(owner), owner.type, r.name, r.name, can))
        form = ""
        if owner.type in _INPUTS_ANY:
            form = ("; to save a %s's choice, put it in a group with a Save button: does=%s.add(%s=<the %s>)"
                    % (owner.type, r.name, field, owner.type))
        raise _err("%s: a %s can't add a row with its own value in this version; the controls that can are %s%s"
                   % (_name(owner), owner.type, can, form))
    kind = r._type(field)
    if kind not in _OWN[owner.type]:
        senders = [t for t, kinds in OWN_VALUE if kind in kinds]
        sends = _SENDS[_kind(owner)["emits"]["type"]]
        raise _err("%s.add: '%s' is %s, which %s sends by itself; %s is a %s, which sends %s"
                   % (r.name, field, _TYPE_WORDS[kind], " or ".join(senders) or "no control", _name(owner),
                      owner.type, sends))
    if kind == "integer":
        d = owner._d
        for key, default in (("step", 1), ("min", None), ("defaultValue", None)):
            v = d.get(key, default)
            if v is not None and not _whole(v):
                raise _err("%s.add: '%s' is a whole number, but %s %s %r; give it a whole step=, min= and value=, "
                           "or make the field \"number\"" % (r.name, field, _name(owner),
                                                               {"step": "steps by", "min": "starts its range at",
                                                                "defaultValue": "starts at"}[key], v))
    if owner.keep or owner.daily or owner.shared:
        raise _err("%s adds a row to '%s' with its own value, which the app does by itself, so it keeps nothing of its "
                   "own: drop keep=, daily= and shared=" % (_name(owner), r.name))
    if owner.type == "slider" and owner._d.get("continuous") is True:
        raise _err("%s: a slider that adds a row adds one when you let go; drop continuous=True" % _name(owner))
    if owner.type == "camera" and owner._d.get("snapshot") is True and owner._d.get("snapshotAction") is None:
        raise _err("%s adds a row for each code it reads, and its photo button would fire the same action and add "
                   "a row too. Drop snapshot=True, or give the photo a snapshotAction of its own" % _name(owner))


def _copy(v):
    from .smart_ui import _copy as copy
    return copy(v)


class RecordAdd(Action):
    """`drinks.add(ml=250)` in `does=`: the button adds one row to the records."""
    verb = "add a row"

    def __init__(self, records, values):
        Action.__init__(self, None)
        self.records = records
        self.values = values

    def layout(self):
        return self.records._layout

    def inputs(self):
        """The input controls whose values the row takes, in order."""
        from .smart_ui import Control
        return [v for v in self.values.values() if isinstance(v, Control)]

    def own(self):
        """The field that takes the value of the control that adds the row (`codes.value`), or None."""
        for key in self.values:
            if isinstance(self.values[key], OwnValue):
                return key
        return None

    def describe(self):
        return "add a row to %s" % self.records.name

    def form(self):
        from .smart_ui import Control
        row = {}
        for key in self.values:
            v = self.values[key]
            row[key] = {"control": v.id} if isinstance(v, Control) else {"own": True} if isinstance(v, OwnValue) else v
        return {"do": "record", "records": self.records.name, "row": row}

    def blocker(self, emitter):
        return None

    def fast(self, emitter, plan):
        return None                     # written by lower_records, plan or no plan

    def lower(self, infos=None):
        """The app's insert: fixed values as they are, an input as the form's draft field of its id, the control's
        own value as the value it sends."""
        from .smart_ui import Control
        row = {}
        for key in self.values:
            v = self.values[key]
            row[key] = "{{form.%s}}" % v.id if isinstance(v, Control) else "{{value}}" if isinstance(v, OwnValue) else v
        return {"method": "local", "op": "insert", "collection": self.records.name, "set": row}

    def run(self, control=None):
        raise _err("%s adds a row to '%s', which the app does by itself; it does not run as layout logic"
                   % (_name(control) if control is not None else "a button", self.records.name))


def make_view(records, where, since, order, limit, group, total, fill, other):
    """Check and build what `records.view(...)` returns: the app's own query stage, and the shape it gives."""
    name = records.name
    for key in other:
        raise _err("%s.view has no keyword '%s'; its keywords are: %s" % (name, key, ", ".join(VIEW_KEYWORDS)))
    stage = {}
    numbers = [f for f in records.fields if records._type(f) in ("number", "integer")]

    def check_where(w):
        if not isinstance(w, dict):
            raise _err("%s.view: where= is fields and the values to match, like where={\"kind\": \"water\"}; got %r" % (name, w))
        for key in w:
            if key in ("and", "or"):
                if not isinstance(w[key], (list, tuple)):
                    raise _err("%s.view: where '%s' takes a list of conditions" % (name, key))
                for part in w[key]:
                    check_where(part)
            else:
                records._known(key, "%s.view where=" % name)
        if not _json_ok(w):
            raise _err("%s.view: where= holds plain values (text, numbers, lists); got %r" % (name, w))

    if where is not None:
        check_where(where)
        stage["where"] = _copy(where)
    if since is not None:
        if since not in _SINCE:
            raise _err("%s.view: since= is one of today, week, month, year (rows added since the start of it); got %r"
                       % (name, since))
        added = {"createdAt": {"gte": _SINCE[since]}}
        if "where" not in stage:
            stage["where"] = added
        elif "createdAt" in stage["where"]:
            stage["where"] = {"and": [stage["where"], added]}
        else:
            stage["where"]["createdAt"] = added["createdAt"]
    shape = "rows"
    info = {"field": None, "op": None, "title": None}
    if group is not None:
        shape = "groups"
        field, _, bucket = group.partition(":") if isinstance(group, str) else ("", "", "")
        if isinstance(group, str) and group in BUCKETS and group not in records.fields:
            field, bucket = "createdAt", group
            info["title"] = _words(group)
        elif not isinstance(group, str) or (field not in records.fields and field not in ROW_FIELDS):
            raise _err("%s.view: group= has no field %r; it is a field (%s), a date field by day, week, month, year like "
                       "\"when:day\", or just \"day\" for the day each row was added"
                       % (name, field if isinstance(group, str) else group, ", ".join(records.fields)))
        kind = records._type(field)
        if kind == "json":
            raise _err("%s.view: '%s' holds a list or table (json), which can't be grouped" % (name, field))
        if bucket:
            if bucket not in BUCKETS:
                raise _err("%s.view: group= buckets a date field by day, week, month, year; got %r" % (name, bucket))
            if kind != "date":
                raise _err("%s.view: '%s' is %s; only a date field is grouped by day, week, month, year"
                           % (name, field, _TYPE_WORDS[kind]))
            stage["groupBy"] = {"field": field, "bucket": bucket}
            if fill:
                stage["groupBy"]["fill"] = True
        else:
            stage["groupBy"] = field
        if info["title"] is None:
            info["title"] = records._title(field) if field in records.fields else _words(field)
        info["field"] = field
    if fill and not (group is not None and isinstance(stage.get("groupBy"), dict)):
        raise _err("%s.view: fill=True shows the empty days (or weeks, months, years) of a chart; it needs group= by "
                   "one of those, like group=\"day\"" % name)
    if total is not None:
        example = "%s:sum" % (numbers[0] if numbers else "amount")
        if total == "count":
            stage["aggregate"] = "count"
            info["op"] = "count"
        else:
            field, _, op = total.partition(":") if isinstance(total, str) else ("", "", "")
            if not op or field not in records.fields:
                raise _err("%s.view: total= is \"count\", or a field and what to work out, like \"%s\" (%s); got %r"
                           % (name, example, ", ".join(TOTALS), total))
            if op not in TOTALS:
                raise _err("%s.view: total= works out one of %s, like \"%s\"; got %r" % (name, ", ".join(TOTALS), example, op))
            kind = records._type(field)
            if kind in ("bool", "json") or (op in ("sum", "avg") and kind not in ("number", "integer")):
                raise _err("%s.view: '%s' is %s, so it has no %s; %s"
                           % (name, field, _TYPE_WORDS[kind], op,
                              "total a number field" + (" (%s)" % ", ".join(numbers) if numbers else "")))
            stage["aggregate"] = {"op": op, "field": field}
            info["op"] = op
            info["of"] = kind
        if shape == "rows":
            shape = "total"
    elif shape == "groups":
        stage["aggregate"] = "count"
        info["op"] = "count"
    if order is not None:
        if shape == "groups":
            if order not in ("key", "-key", "value", "-value"):
                raise _err("%s.view: with group=, order= is \"key\", \"-key\", \"value\" or \"-value\"; got %r" % (name, order))
            stage["orderBy"] = order
        elif order == "newest" or order == "oldest":
            stage["orderBy"] = "-createdAt" if order == "newest" else "createdAt"
        else:
            if not isinstance(order, str):
                raise _err("%s.view: order= is \"newest\", \"oldest\" or a field name (\"-\" in front for largest first)" % name)
            records._known(order[1:] if order.startswith("-") else order, "%s.view order=" % name)
            stage["orderBy"] = order
    if limit is not None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > 1000:
            raise _err("%s.view: limit= is 1 to 1000 rows, not %r" % (name, limit))
        stage["limit"] = limit
    return View(records, stage, shape, info)


class View:
    """`drinks.view(...)` in `source=`: rows of the records for a list, one number for a readout, or one value
    per group for a chart. The app reads it by itself and refreshes it when a row is added."""

    def __init__(self, records, stage, shape, info):
        self.records = records
        self.stage = stage
        self.shape = shape             # "rows" | "total" | "groups"
        self.info = info

    def describe(self):
        return "%s of %s" % (self.shape, self.records.name)

    def form(self):
        return dict({"source": "records", "records": self.records.name}, **self.stage)

    def host(self):
        return None

    def fits(self, owner):
        name = _name(owner)
        k = _kind(owner)
        if self.records._layout is not owner._layout:
            raise _err("%s: source= names records of another layout" % name)
        if owner.shared or owner.keep or owner.daily:
            raise _err("%s: source= fills it from the app's records by itself, so drop shared=, keep= and daily=" % name)
        if self.shape == "rows":
            if owner.type not in _ROWS_IN:
                raise _err("%s: this view gives rows, which a list shows (layout.ui.list); for a %s ask for one number "
                           "with total=\"count\" or total=\"field:sum\", or one value per group with group="
                           % (name, owner.type))
        elif self.shape == "total":
            text = self.info.get("of") in ("string", "date")
            fine = not k["emits"] and ("scalar" in k["receives"] or (not text and "number" in k["receives"]))
            if text and not fine:
                raise _err("%s: this total is %s, not a number; show it in a label" % (name, _TYPE_WORDS[self.info["of"]]))
            if not fine:
                raise _err("%s: this view gives one number, which a statTile, gauge, progressRing or label shows; "
                           "a %s does not" % (name, owner.type))
        elif owner.type not in _GROUPS_IN:
            raise _err("%s: a view with group= gives one value per group, which a chart, pieChart, heatmap, sparkline "
                       "or list shows; for one number in a %s, drop group=" % (name, owner.type))

    def sync(self, owner, infos):
        entry = {"method": "local", "collection": self.records.name}
        for key in ("where", "groupBy", "aggregate", "orderBy", "limit"):
            if key in self.stage:
                entry[key] = _copy(self.stage[key])
        if self.shape == "groups" and owner.type == "sparkline":
            entry["valuePath"] = "series.0.values"
        elif self.shape == "groups" and owner.type == "list":
            entry["valuePath"] = "rows"
        return entry

    def columns(self, owner):
        """The columns of a list that shows this view, when the author gave none."""
        if owner.type != "list" or "listColumns" in owner._d:
            return None
        if self.shape == "groups":
            op = self.info["op"]
            return [{"key": "key", "label": self.info["title"]},
                    {"key": "value", "label": op[:1].upper() + op[1:], "format": "number"}]
        cols = []
        dated = False
        r = self.records
        for key in r.fields:
            kind = r._type(key)
            if kind == "json":
                continue
            col = {"key": key, "label": r._title(key)}
            if kind in ("number", "integer"):
                col["format"] = "number"
            elif kind == "date":
                col["format"] = "date"
                dated = True
            cols.append(col)
        if not dated:
            cols.append({"key": "createdAt", "label": "Added", "format": "relative"})
        return cols

    def used_error(self, owner, uses):
        return ("'%s' is filled from the records '%s' by the app itself, so layout logic can't read or change it in "
                "this version. Used by: %s" % (_name(owner), self.records.name, "; ".join(uses)))

    def run(self, control):
        raise _err("a view of records is read by the app; it does not run as layout logic")


def make_history(control, by):
    name = _name(control)
    if not is_number_valued(control):
        raise _err("%s: history() is the past days of a number; a %s holds %s"
                   % (name, control.type, _kind(control)["says"] or "no value"))
    if not (control.keep and control.daily):
        raise _err("%s: history() reads the log the app keeps for a number with keep=True and daily=True (one row per "
                   "press, by day); to chart anything else, keep rows with layout.records(...)" % name)
    if by not in BUCKETS:
        raise _err("%s: history() totals by day, week, month, year; got %r" % (name, by))
    return History(control, by)


class History:
    """`total.history()` in `source=`: what a daily number came to on each past day, for a chart."""

    def __init__(self, control, by):
        self.control = control
        self.by = by

    def describe(self):
        return "past %ss of %s" % (self.by, _name(self.control))

    def form(self):
        return {"source": "history", "control": self.control.id, "by": self.by}

    def host(self):
        return None

    def fits(self, owner):
        if self.control._layout is not owner._layout:
            raise _err("%s: source= names a control of another layout" % _name(owner))
        if owner.shared or owner.keep or owner.daily:
            raise _err("%s: source= fills it from the app's log by itself, so drop shared=, keep= and daily=" % _name(owner))
        if owner.type not in _HISTORY_IN:
            raise _err("%s: the past days of %s are one value per day, which a chart, sparkline or list shows; "
                       "a %s does not" % (_name(owner), _name(self.control), owner.type))

    def sync(self, owner, infos):
        log = ((infos or {}).get(self.control.id) or {}).get("log")
        if not log:
            return None                 # nothing planned (a computer run): layout logic counts, and keeps no log
        entry = {"method": "local", "collection": log, "groupBy": {"field": "at", "bucket": self.by},
                 "aggregate": {"op": "sum", "field": "by"}}
        if owner.type == "sparkline":
            entry["valuePath"] = "series.0.values"
        elif owner.type == "list":
            entry["valuePath"] = "rows"
        return entry

    def columns(self, owner):
        if owner.type != "list" or "listColumns" in owner._d:
            return None
        return [{"key": "key", "label": _words(self.by)}, {"key": "value", "label": _name(self.control), "format": "number"}]

    def used_error(self, owner, uses):
        return ("'%s' is filled from the app's log of %s by the app itself, so layout logic can't read or change it in "
                "this version. Used by: %s" % (_name(owner), _name(self.control), "; ".join(uses)))

    def run(self, control):
        raise _err("a history is read by the app; it does not run as layout logic")


# ---- a form: inputs and the button that saves them, in one group ----
def claim_form(emitter, scope):
    """`emitter` (a button, just placed in `scope`) saves inputs into records: the group they share becomes the
    form. Raises, leaving the group as it was, when they do not share one or an input cannot be a form field."""
    action = emitter._does[0] if emitter._does and isinstance(emitter._does[0], RecordAdd) else None
    if action is None:
        return
    inputs = action.inputs()
    if not inputs:
        return
    name = _name(emitter)
    group = scope.owner
    told = ("%s: the inputs it saves (%s) and the button go in one group, so the app saves them together: "
            "with layout.ui.group(\"New entry\") as g: ... g.ui.button(\"%s\", does=%s.add(...))"
            % (name, ", ".join(_name(i) for i in inputs), emitter._label or "Save", action.records.name))
    if group is None:
        raise _err(told)
    for i in inputs:
        if i._scope is not scope:
            raise _err(told)
        if i.keep or i.daily or i.shared:
            raise _err("%s: %s is filled in and saved as a row, so drop keep=, daily= and shared= from it" % (name, _name(i)))
        if i._does or i._source is not None:
            raise _err("%s: %s is filled in and saved as a row, so it can't have does= or source= of its own" % (name, _name(i)))
    if getattr(group, "_form", None) is not None:
        raise _err("%s: this group already has one Save button (%s); a group saves one row, so give the second "
                   "button a group of its own" % (name, _name(group._form)))
    group._form = emitter


def record_parts(layout):
    """`{control id: what it does}` for the controls the app runs for records whatever else happens: a button
    that adds a row, and the inputs a form saves."""
    out = {}
    for c in layout._controls:
        if c._does and isinstance(c._does[0], RecordAdd):
            a = c._does[0]
            out[c.id] = "adds a row to '%s'" % a.records.name
            for i in a.inputs():
                out[i.id] = "is saved into '%s' by %s" % (a.records.name, _name(c))
    return out


def _strip(node, control):
    """Take the layout-logic wiring off a control the app runs by itself."""
    from .bind import command, listen
    from .smart import STATE
    if node.get("sync") == [listen(control.id, filter={"msg_type": STATE})]:
        del node["sync"]
    k = _kind(control)
    if k["emits"]:
        _drop(node, k["emits"]["field"], command(control.id))


def _inputs_in(children, out):
    for child in children:
        k = _all_kinds().get(child.get("type"))
        if k and k["emits"] and k["emits"]["what"] == "value":
            out.append(child.get("id"))
        _inputs_in(child.get("children") or [], out)


def lower_records(layout, found, infos, collections):
    """Write what the app does for records into the layout being built: the tables into `collections`, each
    view as its control's sync, each row a button adds as its action, and each form onto its group. `found`
    maps ids to the nodes of the output; `infos` is `fast_values` (None when nothing is planned)."""
    for r in layout._records:
        if r.name in collections:
            raise _err("records: '%s' is also the name of a daily number's log; give the records or that control "
                       "another name" % r.name)
        collections[r.name] = r.declaration()
    for c in layout._controls:
        node = found.get(c.id)
        if node is None:
            continue
        if isinstance(c._source, (View, History)):
            _strip(node, c)
            entry = c._source.sync(c, infos)
            if entry is None:
                node.pop("sync", None)
            else:
                node["sync"] = [entry]
            cols = c._source.columns(c)
            if cols is not None:
                node["listColumns"] = cols
        if c._does and isinstance(c._does[0], RecordAdd):
            a = c._does[0]
            _strip(node, c)
            if not a.inputs():
                _put(node, _kind(c)["emits"]["field"], a.lower())
            if a.own() is not None and c.type == "slider" and "continuous" not in node:
                node["continuous"] = False          # one row when it is let go, not one per step of a drag
    for group in layout._groups:
        emitter = getattr(group, "_form", None)
        node = found.get(group.id)
        if emitter is None or node is None:
            continue
        a = emitter._does[0]
        inputs = a.inputs()
        ids = [i.id for i in inputs]
        inside = []
        _inputs_in(node.get("children") or [], inside)
        for cid in inside:
            if cid not in ids:
                raise _err("%s sits in the group that %s saves, but is not in %s.add(...); name it there, or move it "
                           "out of the group" % (layout._ids.get(cid, cid), _name(emitter), a.records.name))
        checks = {}
        for key in a.values:
            v = a.values[key]
            if v not in inputs:
                continue
            rule = {}
            kind = a.records._type(key)
            if kind == "integer" or (kind in ("number", "date") and v.type == "textInput"):
                rule["kind"] = kind
            decl = a.records.fields[key]
            if isinstance(decl, dict) and decl.get("required") is True:
                rule["required"] = True
            if rule:
                checks[v.id] = rule
            if v.id in found:
                _strip(found[v.id], v)
        form = {"collection": a.records.name}
        if checks:
            form["fields"] = checks
        form["submit"] = a.lower()
        node["form"] = form
        if emitter.id in found:
            found[emitter.id]["role"] = "submit"
