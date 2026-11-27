"""Run a package script beside its layout.

A script is the same file ``carterkit new`` writes: optionally a ``Layout`` block, and an
``async def run(hub)`` with handlers and loops::

    from carterkit import Layout

    with Layout("Counter", cols=4, rows=3) as ui:
        count = ui.label("count", listen="count")
        more = ui.button("more", label="+1", send="more")

    async def run(hub):
        n = await hub.store.get("n", 0)

        @more.on
        async def _(frame):
            nonlocal n
            n += 1
            await hub.store.set("n", n)
            await count.push(str(n))

        await count.push(str(n))

A package may instead carry the layout as ``layout.json``; then the script has only
``run(hub)`` and names controls by id (``await hub.push("count", "3")``).

:class:`Session` loads the source, makes a :class:`carterkit.link.LinkHub` over a link and
runs ``run(hub)``. The same class runs in the CAR-TER app, under ``carterkit run --phone``
and in tests.
"""
from __future__ import annotations

import asyncio

from ._compat import format_error
from .link import Link, LinkHub


class ScriptError(Exception):
    """The script could not be loaded: it does not compile, raises at import, or has no
    layout to drive."""


def _is_layout(value) -> bool:
    return type(value).__name__ == "Layout" and hasattr(value, "layout") and hasattr(value, "_buf")


def find_layout(namespace: dict):
    """The script's ``Layout``: the name ``ui`` if it is one, else the only one defined."""
    if _is_layout(namespace.get("ui")):
        return namespace["ui"]
    found = [v for k, v in namespace.items() if not k.startswith("_") and _is_layout(v)]
    if len(found) > 1:
        raise ScriptError("the script defines several layouts; name the one to show `ui`")
    return found[0] if found else None


class Script:
    """A loaded script: ``ui`` (its Layout, or None), ``run`` (or None) and ``namespace``."""

    def __init__(self, source: str, name: str = "main.py"):
        self.name = name
        self.namespace = {"__name__": "carter_script", "__file__": name}
        try:
            exec(compile(source, name, "exec"), self.namespace)
        except ScriptError:
            raise
        except Exception as e:
            raise ScriptError(f"{name}: {type(e).__name__}: {e}\n{format_error(e)}")
        self.ui = find_layout(self.namespace)
        run = self.namespace.get("run")
        self.run = run if callable(run) else None


class Session:
    """One script running against one link.

    ``layout`` is the package's layout document, used when the script defines none.
    Call :meth:`start` inside a running event loop, feed incoming messages to
    :meth:`handle`, and :meth:`stop` to end it."""

    def __init__(self, source: str, link: Link, *, layout: dict | None = None,
                 name: str = "main.py", fetch_hosts=None):
        self.link = link
        self.script = Script(source, name)
        target = self.script.ui if self.script.ui is not None else layout
        if target is None:
            raise ScriptError(f"{name}: no layout to drive: define one with "
                              "`with Layout(\"Name\") as ui:` or ship a layout.json")
        self.hub = LinkHub(target, link, name=name, fetch_hosts=fetch_hosts)
        self.finished = asyncio.Event()
        self.failed = None
        self._task = None

    @property
    def layout(self) -> dict:
        return self.hub.layout

    def start(self) -> "Session":
        """Announce the layout and start ``run(hub)``. Handlers are registered inside
        ``run`` (``@button.on`` needs the hub, which exists only from here on)."""
        self.link.post({"t": "layout", "layout": self.layout})
        if self.script.run is None:
            self.finished.set()
        else:
            self._task = asyncio.create_task(self._main())
        return self

    async def _main(self) -> None:
        try:
            await self.script.run(self.hub)
            self.link.post({"t": "done"})
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.failed = e
            self.link.post({"t": "error", "where": "run", "text": type(e).__name__ + ": " + str(e),
                            "trace": format_error(e)})
        finally:
            self.finished.set()

    async def handle(self, message: dict) -> None:
        """One message from the outside (see :mod:`carterkit.link`)."""
        await self.hub.handle(message)

    async def stop(self) -> None:
        """Cancel ``run`` and release the layout."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        await self.hub.close()
        self.finished.set()
