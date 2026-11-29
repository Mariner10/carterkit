"""A live hub for a layout file: pair once, then every save reaches the phone.

``carterkit run --prompt`` (prompt) and ``python hello.py`` (no prompt, via
``livefile.main(__file__)``) both do this: import the file, serve its Layout on a hub
(the file's own ``hub``, else ``secrets/hub.json``, else a LAN hub paired by QR),
push the layout, run the file's optional ``async def run(hub)``, and watch the
file. On every save the file is imported again, the new layout is pushed, the
handlers ``run()`` registered are re-armed and ``run()`` restarts; an import
error keeps the last good version running and prints one line.

The file's contract::

    with Layout("Demo", cols=4, rows=3) as ui:     # the layout (required)
        gauge = ui.gauge("level", ...)
        button = ui.button("reset", send="reset")

    async def run(hub):                           # optional: behaviour, restarted on save
        @button.on
        async def reset(frame): await gauge.push(0)
        while True: ...

    if __name__ == "__main__":
        from carterkit import live; raise SystemExit(livefile.main(__file__))
"""
from __future__ import annotations

import asyncio
import os
import sys

from .start import (SESSION, paired_line, default_host, default_port, default_timeout, load_session, pairing_lines,
                    quiet_logs, save_session, session_gitignore_warning, start_hub)

#: Keys the REPL namespace keeps for itself (not controls).
_NS_CONTROLS = "_controls"


def refresh_namespace(ns: dict, hub, ui) -> list[str]:
    """Rebind the REPL names after a reload: drop the old controls, add the new."""
    from .repl import build_namespace
    for name in ns.pop(_NS_CONTROLS, []):
        ns.pop(name, None)
    fresh, names = build_namespace(hub, ui)
    ns.update(fresh)
    ns[_NS_CONTROLS] = names
    return names


def _project_entry(root: str) -> str:
    """The script a project folder names (``[script] entry``, default ``main.py``)."""
    from . import project
    try:
        toml = project.load(root).toml
    except project.ProjectError as e:
        raise SystemExit(f"{root}: {e}")
    entry = (toml.get("script") or {}).get("entry") or "main.py"
    if not os.path.isfile(os.path.join(root, entry)):
        raise SystemExit(f"{root}: no script ({entry}); a project without one has nothing to run. "
                         "`carterkit build` packs it as it is.")
    return entry


def _project_layout(root: str):
    """The project's layout file as a Layout (watched for saves), or None."""
    from . import project
    from .layout import Layout
    toml = project.load(root).toml
    rel = (toml.get("layout") or {}).get("file") or "layout.json"
    path = os.path.join(root, rel)
    if rel.endswith(".json") and os.path.isfile(path):
        return Layout.load(path)
    try:
        layout, _ = project._resolve_layout(root, toml)
    except project.ProjectError as e:
        raise SystemExit(f"{root}: {e}")
    return Layout.load(layout)


class LiveFile:
    """One layout file served live. ``serve()`` below drives it."""

    def __init__(self, path: str, *, session_path: str = SESSION, out=None, install: bool = False):
        self.install = install
        #: a project folder (carter.toml): its script is the file served, its layout.json the layout
        self.project = os.path.abspath(path) if os.path.isdir(path) else None
        if self.project:
            path = os.path.join(self.project, _project_entry(self.project))
        self.path = os.path.abspath(path)
        self.name = os.path.basename(self.path)
        self.session_path = session_path
        self.out = out or (lambda s: print(s, flush=True))
        self.hub = None
        self.ui = None
        self.run_task: asyncio.Task | None = None
        self.ns: dict | None = None
        self.mtime: int | None = None

    # ─── the file ────────────────────────────────────────────────────────────
    def load(self):
        """Import the file fresh: ``(ui, module_hub, run)``; SystemExit with one line when it
        cannot be used."""
        from .repl import find_targets, load_module
        mod = load_module(self.path)
        ui, hub = find_targets(mod)
        if ui is None and self.project:
            ui = _project_layout(self.project)
        if ui is None:
            raise SystemExit(f"{self.name}: no Layout found; define one with "
                             "`with Layout(\"Name\", cols=4, rows=3) as ui:`")
        run = getattr(mod, "run", None)
        return ui, hub, (run if callable(run) else None)

    def stat(self) -> int | None:
        """The newest mtime of the file and the layout JSON it loaded (``Layout.load``)."""
        try:
            m = os.stat(self.path).st_mtime_ns
        except OSError:
            return None
        src = getattr(self.ui, "_source_path", None)
        if src:
            try:
                m = max(m, os.stat(src).st_mtime_ns)
            except OSError:
                pass
        return m

    # ─── the hub ─────────────────────────────────────────────────────────────
    def make_hub(self, ui, module_hub):
        """The file's own hub, else its credential, else a LAN hub on the saved pairing.
        Returns ``(hub, reused_pairing)``."""
        if module_hub is not None:
            return module_hub, False
        credential = os.path.join(os.path.dirname(self.path), "secrets", "hub.json")
        if os.path.isfile(credential):
            from .connection import Connection
            return ui.serve(Connection.parse(credential)), False
        session = load_session(self.session_path)
        overrides: dict = {}
        if session:
            overrides = {"channel": session["channel"], "key": session["key"]}
            if session.get("port"):
                overrides["port"] = int(session["port"])
        if "port" not in overrides and default_port() is not None:
            overrides["port"] = default_port()
        hub = ui.serve(host=default_host(), **overrides)
        save_session(hub.connection, self.session_path)
        return hub, bool(session)

    def attach(self, ui) -> None:
        """Make ``ui`` the layout this hub drives (push/on resolve against it)."""
        hub = self.hub
        hub._layout_obj = ui
        ui._active_hub = hub
        from .customize import needs_connection, with_connection
        if needs_connection(ui.layout):
            ui._buf.layout["connection"] = with_connection(
                ui.layout, hub.connection.layout_block(for_layout=ui.layout))["connection"]
        hub.adopt_layout(ui.layout)
        self.ui = ui
        if self.project:
            # the project's own rules, as the app applies them: declared hosts and keys
            from . import outside, phone
            t = phone.target(self.project)
            hub.fetch_hosts = t["fetch_hosts"]
            hub.secrets = outside.Secrets(t["root"], t["key_hosts"], None, t.get("keys"))
            hub.package_files = outside.PackageFiles(t.get("files"))

    # ─── run() ───────────────────────────────────────────────────────────────
    async def start_run(self, run) -> None:
        if run is None:
            return
        out, name = self.out, self.name

        async def guarded():
            try:
                await run(self.hub)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001 — one line; the hub stays up
                out(f"{name}: run() stopped: {type(e).__name__}: {e}")

        self.run_task = asyncio.create_task(guarded())

    async def stop_run(self) -> None:
        task, self.run_task = self.run_task, None
        if task is None or task.done():
            return
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass

    # ─── reload ──────────────────────────────────────────────────────────────
    async def reload(self) -> bool:
        """Import the file again and put it on the phone; False when it did not import."""
        try:
            ui, _, run = self.load()
        except SystemExit as e:
            self.out(f"{e} (keeping the last good version)")
            return False
        try:
            await self.stop_run()
            self.hub.reset_handlers()
            self.attach(ui)
            try:
                res = await self.hub.push_layout(install=self.install)
            except Exception as e:  # noqa: BLE001
                self.out(f"{self.name}: push failed: {type(e).__name__}: {e}")
                res = None
            await self.start_run(run)
            if self.ns is not None:
                refresh_namespace(self.ns, self.hub, ui)
        except Exception as e:  # noqa: BLE001 — the watcher must survive any save
            self.out(f"{self.name}: reload failed: {type(e).__name__}: {e} (still watching)")
            return False
        from .hub import describe_push_reply
        outcome = describe_push_reply(res, "it") if res is not None else "the push failed"
        self.out(f"{self.name}: reloaded, {len(self.hub._index)} control(s); {outcome}")
        return True

    async def watch(self, interval: float = 0.5) -> None:
        """Poll the file's mtime; reload on change (an editor's save lands in one tick)."""
        self.mtime = self.stat()
        while True:
            await asyncio.sleep(interval)
            m = self.stat()
            if m is None or m == self.mtime:
                continue
            self.mtime = m
            await asyncio.sleep(0.1)      # let the editor finish writing
            self.mtime = self.stat() or m
            try:
                await self.reload()
            except Exception as e:  # noqa: BLE001
                self.out(f"{self.name}: reload failed: {type(e).__name__}: {e} (still watching)")


async def serve(path: str, *, repl: bool = False, timeout: float | None = None,
                session_path: str = SESSION, out=None, install: bool = False) -> int:
    """Serve ``path`` live until Ctrl-C (or EOF at the prompt). ``install=True`` keeps the
    layout in the phone's layouts (otherwise it is linked: transient, updated in place).
    Returns an exit code."""
    from .hub import HubError, describe_push_reply
    live = LiveFile(path, session_path=session_path, out=out, install=install)
    out = live.out
    quiet_logs()
    ui, module_hub, run = live.load()
    hub, reused = live.make_hub(ui, module_hub)
    live.hub = hub
    live.attach(ui)
    if hub.connection.kind == "local":
        warning = session_gitignore_warning(session_path)
        if warning:
            out(warning)
    if not await start_hub(hub, out, name=live.name):
        return 1
    try:
        if not await hub._first_peer():
            timeout = default_timeout() if timeout is None else timeout
            if hub.connection.kind == "local":
                for line in pairing_lines(hub, reused=reused):
                    out(line)
            else:
                out(f"Open the layout in CAR-TER (hub {hub.connection.app_url()}, "
                    f"channel {hub.connection.channel}).")
            out(f"Waiting for the phone (up to {timeout:.0f} s; Ctrl-C stops)...")
            try:
                peer = await hub.wait_for_device(timeout=timeout)
            except HubError:
                out(f"No phone joined in {timeout:.0f} s. Keep the app on the scanner and run it again.")
                return 1
            out(await paired_line(hub, peer))
        try:
            res = await hub.push_layout(install=install)
            out(f"{describe_push_reply(res, live.name)} ({len(hub._index)} control(s)); "
                "watching it for saves.")
        except Exception as e:  # noqa: BLE001 — a bad first version still gets watched
            out(f"{live.name}: push failed: {type(e).__name__}: {e}; fix the file and save, "
                "it is being watched.")
        await live.start_run(run)
        watcher = asyncio.create_task(live.watch())
        try:
            if repl:
                from .repl import build_namespace, serve_console
                ns, names = build_namespace(hub, ui)
                ns[_NS_CONTROLS] = names
                live.ns = ns
                await serve_console(hub, ui, ns=ns, intro=[
                    f"editing {live.name}? every save is pushed to the phone",
                ])
            else:
                out("Ctrl-C stops.")
                await asyncio.Event().wait()
        finally:
            watcher.cancel()
            await live.stop_run()
        return 0
    finally:
        await hub.close()


def main(path: str, *, repl: bool = False, install: bool = False) -> int:
    """Entry point for a file's ``if __name__ == "__main__":`` block."""
    try:
        return asyncio.run(serve(path, repl=repl, install=install))
    except KeyboardInterrupt:
        print("", file=sys.stderr)
        return 0
