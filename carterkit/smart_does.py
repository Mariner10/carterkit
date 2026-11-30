"""The closed set behind `does=` and `source=`: what the app can do for a control by itself.

`button = layout.ui.button("+1", does=glasses.add(1))` says what pressing does in a form the app can
read, show in its editor and run without the layout's Python. Anything else is a handler.
`Layout.plan()` decides, control by control, whether the app runs it (fast path) or layout logic does.
Written to run on the phone engine too: no `ast`, no regex flags, no `{**a}`.
"""

KEEP_HINT = "add keep=True to run it on every phone"
NAMES = "add, sub, set, toggle"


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
    verb = "add"

    def __init__(self, control, n):
        Action.__init__(self, control)
        self.n = n

    def describe(self):
        return "add %s to %s" % (self.n, _name(self.control))

    def form(self):
        return {"do": "add", "control": self.control.id, "n": self.n}

    def run(self, control=None):
        c = self.control
        c.value = c.value + self.n


class Sub(Add):
    verb = "sub"

    def describe(self):
        return "subtract %s from %s" % (self.n, _name(self.control))

    def form(self):
        return {"do": "sub", "control": self.control.id, "n": self.n}

    def run(self, control=None):
        c = self.control
        c.value = c.value - self.n


class SetTo(Action):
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
        return Action._target_why(self)

    def run(self, control=None):
        self.control.value = self.v


class Toggle(Action):
    verb = "toggle"

    def describe(self):
        return "toggle %s" % _name(self.control)

    def form(self):
        return {"do": "toggle", "control": self.control.id}

    def _target_why(self):
        if self.control.daily:
            return "toggle on %s, which resets daily, needs layout logic" % _name(self.control)
        return Action._target_why(self)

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

    def blocker(self, control):
        if control.shared:
            return "%s is shared=True, which needs layout logic" % _name(control)
        return None        # the app fetches it on every opening: no keep needed

    def fast(self, control, plan):
        if self.blocker(control) is not None:
            return None
        return self.form() if plan[control.id]["runs"] == "app" else None

    def run(self, control):
        raise _err("a web source is read by the app; as layout logic, use @layout.feed(url, into=control)")


def web(url, path, every=900):
    """Check and build a WebSource."""
    if not isinstance(url, str) or not (url.startswith("https://") or url.startswith("http://")):
        raise _err("web: the address starts with https://, got %r" % (url,))
    if not isinstance(path, str) or path == "" or "" in path.split("."):
        raise _err("web: path= names the part of the answer to show, as names joined by dots, like path=\"main.temp\"; got %r" % (path,))
    if not _num(every) or every < 60:
        raise _err("web: at least 60 seconds between reads, not %r" % (every,))
    return WebSource(url, path, every)


# ---- the builders behind Control.add / sub / set / toggle ----
def make_add(control, n, sub=False):
    word = "sub" if sub else "add"
    if not is_number_valued(control):
        raise _err("%s: %s() works on a control that holds a number; %s holds %s"
                   % (_name(control), word, control.type, _kind(control)["says"] or "no value"))
    if not _num(n):
        raise _err("%s: %s() takes a number, got %r" % (_name(control), word, n))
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

    for c in controls:
        k = _kind(c)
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
        if c._source is not None:
            w = c._source.blocker(c)
            if w:
                add(c.id, w)
    for em in controls:
        for a in em._does:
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
    return out
