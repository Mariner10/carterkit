"""The closed set behind `does=` and `source=`: what the app can do for a control by itself.

`button = layout.ui.button("+1", does=glasses.add(1))` says what pressing does in a form the app can
read, show in its editor and run without the layout's Python. Anything else is a handler.
`Layout.plan()` decides, control by control, whether the app runs it (fast path) or layout logic does.
Written to run on the phone engine too: no `ast`, no regex flags, no `{**a}`.
"""

KEEP_HINT = "add keep=True to run it on every phone"
NAMES = "add, sub, set, toggle"
CHECK = None            # set by smart_static (computer only): fn(layout, path) -> {control id: why} or None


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
        """Why the target control itself blocks the fast path (not counting keep), or None."""
        c = self.control
        if c.shared:
            return "%s is shared=True, which needs layout logic" % _name(c)
        return None

    def blocker(self, emitter):
        """Why this action cannot run on the fast path from `emitter`, or None when it can."""
        kind = _kind(emitter)
        if not kind["emits"] or kind["emits"]["what"] != "press":
            return "%s runs when a value changes, which needs layout logic" % self.describe()
        if emitter.shared:
            return "%s is shared=True, which needs layout logic" % _name(emitter)
        why = self._target_why()
        if why:
            return why
        if not self.control.keep:
            return KEEP_HINT
        return None

    def fast(self, emitter):
        """The app's form of this action when it runs on the fast path from `emitter`, else None."""
        return self.form() if self.blocker(emitter) is None else None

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
        if not control.keep:
            return KEEP_HINT
        return None

    def fast(self, control):
        return self.form() if self.blocker(control) is None else None

    def run(self, control):
        raise _err("a web source is read by the app; as layout logic, use @layout.feed(url, into=control)")


def web(url, path, every=900):
    """Check and build a WebSource."""
    if not isinstance(url, str) or not (url.startswith("https://") or url.startswith("http://")):
        raise _err("web: the address starts with https://, got %r" % (url,))
    if not isinstance(path, str) or path == "":
        raise _err("web: path= names the part of the answer to show, like path=\"main.temp\"; got %r" % (path,))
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
    saying which code reads or writes it (from the static check); None when the source is unknown."""
    controls = layout._controls
    any_handler = bool(layout._decorators)
    for c in controls:
        if c._handlers:
            any_handler = True
    unknown = used is None and any_handler
    # who touches whom
    touch = {}
    for c in controls:
        touch[c.id] = []
    for c in controls:
        for a in c._does:
            for who, role in ((c, "emit"), (a.control, "target")):
                touch[who.id].append((a, c, role))
        if c._source is not None:
            touch[c.id].append((c._source, c, "source"))
    out = {}
    for c in controls:
        k = _kind(c)
        reasons = []
        if c.shared:
            reasons.append("shared=True needs layout logic (peers)")
        for fn, together in c._handlers:
            reasons.append("handler %s uses it" % getattr(fn, "__name__", "?"))
        if used is not None and c.id in used:
            reasons.append(used[c.id])
        elif unknown and (k["receives"] or k["emits"]):
            reasons.append("the layout's source file is not known, so a handler might use it")
        hints = []
        for a, em, role in touch[c.id]:
            why = a.blocker(em) if role != "source" else a.blocker(c)
            if role != "source" and em._does_many:
                why = "a list of actions has no fast path, so layout logic runs it"
            if why:
                if why == KEEP_HINT and role == "emit":
                    continue            # the button needs no value to remember
                if why not in hints:
                    hints.append(why)
        reasons += [h for h in hints if h != KEEP_HINT]
        if not reasons and KEEP_HINT in hints:
            reasons.append(KEEP_HINT)
        elif KEEP_HINT in hints:
            reasons.append(KEEP_HINT)
        if reasons:
            out[c.id] = {"runs": "logic", "why": "; ".join(reasons)}
        else:
            out[c.id] = {"runs": "app", "why": ""}
    return out
