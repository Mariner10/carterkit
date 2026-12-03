"""Command-line interface: ``carterkit <command>`` (also ``python -m carterkit``).

`carterkit` alone prints the short list (SHORT_HELP); `carterkit help all` lists every command.
"""
from __future__ import annotations

import argparse
import json
import sys


def _cmd_catalog(args) -> int:
    import carterkit
    cat = carterkit.controls(types=[args.type] if args.type else None, include_theme=args.theme)
    if args.json:
        print(json.dumps(cat, indent=2))
    else:
        for t in sorted(cat):
            spec = cat[t]
            print(f"{t:18} {spec.get('label', ''):16} ({spec.get('category', '')})")
    return 0


def field_help(control: str, field: str) -> str | None:
    """One field's full help (None when the control or field is unknown)."""
    from carterkit import catalog, controldocs_dir
    doc = catalog.resolve_doc(controldocs_dir(), control)
    f = next((f for f in (doc or {}).get("fields", []) if f.get("name") == field), None)
    if f is None:
        return None
    lines = [f"{doc['type']}.{field}  ({f.get('type', 'string')})"]
    if f.get("default") not in (None, ""):
        lines.append(f"default: {f['default']}")
    for label, key in (("", "description"), ("summary: ", "summary"), ("does: ", "does")):
        if f.get(key):
            lines.append(label + f[key])
    vh = f.get("valueHelp") or {}
    if f.get("values"):
        lines.append("values:")
        lines += [f"  {v}" + (f" = {vh[v]}" if v in vh else "") for v in f["values"]]
    return "\n".join(lines)


def io_help(control: str) -> str | None:
    """A readable Sends / Receives / Sample section from the doc's `io:` block (None when
    the control or its doc has none)."""
    import carterkit
    d = carterkit.doc(control)
    io = (d or {}).get("io")
    if not io:
        return None
    def ex(v):
        return json.dumps(v)
    lines = ["## Sends"]
    for e in io["emits"]:
        lines.append(f"- {e['emits']} ({e['type']}) {e['when']}: {e['says']}"
                     + (f"  e.g. {ex(e['example'])}" if "example" in e else ""))
        if e.get("also"):
            lines.append(f"    {e['also']}")
    if io["sendsNothing"] or not io["emits"]:
        lines.append("- nothing")
    lines.append("## Receives")
    for r in io["receives"]:
        lines.append(f"- {r['receives']} ({r['type']}, {r['role']}, from {', '.join(r['from'])}): {r['says']}"
                     + (f"  e.g. {ex(r['example'])}" if "example" in r else ""))
        lines.append(f"    {r['reacts']}")
    if io["showsNothing"] or not io["receives"]:
        lines.append("- nothing")
    if io["samples"]:
        lines.append("## Sample")
        for s in io["samples"]:
            lines.append(f"- {ex(s['sample'])}" + (f" then {ex(s['next'])}" if "next" in s else ""))
    return "\n".join(lines)


def _doc_examples(args) -> int:
    import carterkit
    if args.example:
        from carterkit import catalog, controldocs_dir
        ex = catalog.find_example(controldocs_dir(), args.control, args.example)
        if not ex:
            print(f"no example {args.example!r} for {args.control!r}", file=sys.stderr)
            return 1
        print(ex["json"])
        return 0
    exs = carterkit.examples(args.control)
    if not exs:
        print(f"no examples for {args.control!r}", file=sys.stderr)
        return 1
    for ex in exs:
        print("•", ex["name"])
    return 0


def _cmd_doc(args) -> int:
    import carterkit
    if args.examples or args.example:
        return _doc_examples(args)
    if getattr(args, "field", None):
        text = field_help(args.control, args.field)
        if text is None:
            print(f"no field {args.field!r} on {args.control!r}", file=sys.stderr)
            return 1
        print(text)
        return 0
    md = carterkit.doc_markdown(args.control)
    if md is None:
        print(f"no doc for {args.control!r}", file=sys.stderr)
        return 1
    print(md)
    io = io_help(args.control)
    if io:
        print("\n" + io)
    return 0


def _check_layout_file(path: str) -> int:
    """`carterkit check layout.json`: lint one layout file."""
    import carterkit
    with open(path) as f:
        layout = json.load(f)
    findings = carterkit.validate_layout(layout)
    print(carterkit.format_findings(findings))
    return 1 if any(f["severity"] == "error" for f in findings) else 0


def _cmd_tutorial(args) -> int:
    from . import tutorials
    try:
        if args.start:
            tid, dest = args.start
            written = tutorials.start(tid, dest)
            print(f"Started {tid} in {dest}/ ({', '.join(written[:3])}, ...)")
            print(f"Follow the steps: carterkit tutorial steps {tid}")
            print(f"Check your work: carterkit tutorial --check {tid} --step N --dir {dest}")
            return 0
        if args.check:
            if args.step is None:
                print("--check needs --step N (the step you just finished)", file=sys.stderr)
                return 2
            text, ok = tutorials.check_text(args.check, args.step, args.dir)
            print(text)
            return 0 if ok else 1
        words = args.words or ["list"]
        if words[0] == "list" and len(words) == 1:
            print("\n".join(tutorials.list_lines()))
            return 0
        tid = words[1] if words[0] == "steps" and len(words) == 2 else (words[0] if len(words) == 1 else None)
        if tid is None:
            print("usage: carterkit tutorial [list | steps ID | ID] | --start ID DIR | --check ID --step N",
                  file=sys.stderr)
            return 2
        print(tutorials.steps_text(tid))
        return 0
    except (tutorials.TutorialError, FileExistsError, ValueError) as e:
        print(f"carterkit tutorial: {e}", file=sys.stderr)
        return 1


def _cmd_gen(args) -> int:
    import os
    import carterkit
    with open(args.file) as f:
        layout = json.load(f)
    if args.stub:
        print(carterkit.codegen.generate_service_stub(layout, layout_path=args.file))
        return 0
    if not args.output:
        # Printed: the script expects to sit beside the layout (redirect it there).
        print(carterkit.codegen.generate_hub(layout, layout_ref=os.path.basename(args.file)), end="")
        return 0
    out = os.path.abspath(args.output)
    if os.path.exists(out) and not args.force:
        print(f"{args.output} exists; pass --force to replace it", file=sys.stderr)
        return 1
    ref = os.path.relpath(os.path.abspath(args.file), os.path.dirname(out)).replace(os.sep, "/")
    code = carterkit.codegen.generate_hub(layout, layout_ref=ref)
    with open(out, "w", encoding="utf-8") as f:
        f.write(code)
    spec = carterkit.codegen.analyze_hub(layout)
    print(f"wrote {args.output}: {len(spec['commands'])} handler(s), "
          f"{len(spec['pages'])} paged list(s), {len(spec['pushes'])} pushed control(s). "
          f"Run: python {args.output}")
    return 0


def _load_json_arg(text_or_path, what):
    """A JSON value from inline text or `@path` / an existing file path."""
    import os
    if text_or_path is None:
        return None
    path = text_or_path[1:] if text_or_path.startswith("@") else text_or_path
    if text_or_path.startswith("@") or os.path.isfile(path):
        with open(path) as f:
            return json.load(f)
    try:
        return json.loads(text_or_path)
    except ValueError as e:
        raise SystemExit(f"{what}: not JSON and not a file ({e})")


def _local_client(args):
    """A studio-channel CarterClient for `carterkit local` (routes + reads the roster)."""
    from .client import CarterClient
    from .connection import Connection
    overrides = {k: v for k, v in (("channel", args.channel), ("token", args.token))
                 if v is not None}
    try:
        conn = Connection.parse(args.connection or None, **overrides)
    except ValueError as e:
        raise SystemExit(f"carterkit local: {e}")
    if conn.kind == "local":
        raise SystemExit("carterkit local needs the studio relay: pass its ws:// URL "
                         "(plus --channel/--token) or a pairing JSON file")
    kw = conn.client_kwargs(name=args.name)
    kw.update(can_route=True, can_monitor=True)
    return CarterClient(**kw)


def _cmd_local(args) -> int:
    import asyncio
    from .localdata import LocalDataError

    if args.action == "seed":
        records = _load_json_arg("@" + args.file, "seed file")
        if not isinstance(records, list):
            print(f"{args.file}: expected a JSON array of records", file=sys.stderr)
            return 2
    stage = _load_json_arg(getattr(args, "stage", None), "--stage")

    async def run():
        async with _local_client(args) as client:
            common = {"device_id": args.device_id}
            if args.action == "describe":
                return await client.local_describe(**common)
            common.update(namespace=args.namespace, wait_consent=args.wait_consent)
            if args.action == "query":
                if args.all:
                    return await client.local_query_all(args.collection, stage, **common)
                return await client.local_query(args.collection, stage, **common)
            return await client.local_upsert(args.collection, records, mode=args.mode,
                                             **common)

    try:
        result = asyncio.run(run())
    except LocalDataError as e:
        print(f"local {args.action} failed: {e}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


def _cmd_relay(args) -> int:
    import asyncio
    from .relay import LocalRelay, lan_ip

    host = "0.0.0.0" if args.lan else args.host
    key = args.key
    if key is None and not args.insecure:
        import secrets
        key = secrets.token_urlsafe(24)
        print(f"relay key (pass as the pairing token): {key}", file=sys.stderr)
    if not key and not args.insecure:
        print("refusing to run an open relay: pass --key or --insecure", file=sys.stderr)
        return 2
    try:
        relay = LocalRelay(port=args.port, key=key or "", host=host, insecure=args.insecure)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    where = f"ws://{lan_ip()}:{args.port}" if host == "0.0.0.0" else f"ws://{host}:{args.port}"
    auth = "open — NO AUTH" if not key else "shared-key auth"
    print(f"MeshSocket relay on {where} ({auth})", file=sys.stderr)
    if host in ("127.0.0.1", "localhost", "::1"):
        print("bound to loopback: a phone on the LAN cannot reach it — add --lan "
              "(or Hub(host=\"0.0.0.0\") / CARTER_RELAY_HOST=0.0.0.0 in code)", file=sys.stderr)

    async def run():
        async with relay:
            await asyncio.Event().wait()

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
    return 0


def _cmd_new(args) -> int:
    from . import scaffold
    if args.list:
        print("\n".join(scaffold.list_lines()))
        print("carterkit new <name> --template <kit>")
        return 0
    if not args.name:
        print("carterkit new: give a directory name (or --list for the starter kits)", file=sys.stderr)
        return 2
    if not args.folder and not args.template:
        try:
            path = scaffold.new_file(args.name)
        except FileExistsError as e:
            print(f"carterkit new: {e}", file=sys.stderr)
            return 1
        print(f"created {path}  -> carterkit run {path}   (then scan the QR with the app); "
              f"carterkit check {path}; carterkit build {path}")
        return 0
    try:
        scaffold.scaffold(args.name, template=args.template)
    except (FileExistsError, ValueError) as e:
        print(f"carterkit new: {e}", file=sys.stderr)
        return 1
    target = "hub.py" if args.template else "."
    print(f"created {args.name}/  -> cd {args.name} && carterkit run {target}   (then scan the QR with the app)")
    return 0


def _cmd_run(args) -> int:
    import argparse
    import asyncio
    import os
    if args.demo:
        # one control's documented example, on the phone
        from . import start
        try:
            return asyncio.run(start.demo(args.demo, example=args.example, fresh=args.fresh))
        except KeyboardInterrupt:
            return 0
    path = args.path
    if path is None and os.path.isfile("carter.toml"):
        path = "."
    if not args.phone:
        # the same script, served from this computer to a real phone
        for flag, given in (("--use", args.use), ("--seconds", args.seconds),
                            ("--fetch-host", args.fetch_host), ("--allow-private", args.allow_private),
                            ("--keep-store", args.keep_store), ("--answer", args.answer)):
            if given:
                print(f"carterkit run: {flag} goes with --phone", file=sys.stderr)
                return 2
        if path is None:
            # nothing to run here: the Playground, with a live prompt
            if args.fresh:
                from . import start
                return start.main(argparse.Namespace(host=None, port=None, fresh=True, timeout=None,
                                                     no_repl=False, install=args.install))
            from . import repl
            return repl.main(None, install=args.install)
        if not os.path.exists(path):
            print(f"carterkit run: no such file or folder {path!r}", file=sys.stderr)
            return 2
        from . import livefile
        return livefile.main(path, repl=args.prompt, install=args.install)
    from . import phone
    args.path = path or "."
    try:
        return asyncio.run(phone.run_cli(args.path, seconds=args.seconds, use=args.use, heap=args.heap,
                                             fetch_hosts=args.fetch_host, allow_private=args.allow_private,
                                             keep_store=args.keep_store, answer=args.answer or "confirm"))
    except KeyboardInterrupt:
        return 0


def _say_fallback(project) -> None:
    """One line when the project's Python ran on this computer's Python only because no phone engine was found."""
    if project.fell_back():
        print("note: no phone engine was found, so the Python ran on this computer with your rights (only for "
              "files you trust); with a carter-engine (CARTERKIT_MICROPYTHON) it runs inside the engine instead",
              file=sys.stderr)


def _cmd_check(args) -> int:
    import os
    from . import project
    if os.path.isfile(args.dir) and args.dir.endswith(".json"):
        return _check_layout_file(args.dir)
    if not os.path.isfile(os.path.join(args.dir, "carter.toml")) and not (
            os.path.isfile(args.dir) and args.dir.endswith((".toml", ".py"))):
        print(f"carterkit check: no carter.toml in {args.dir} (or give a .py file)", file=sys.stderr)
        return 2
    project._FELL_BACK[0] = False
    findings, report = project.check_with_report(args.dir, hub=getattr(args, "hub", False))
    for f in findings:
        print(f"{f['severity']}  {f['where']}: {f['detail']}")
    _say_fallback(project)
    errors = sum(f["severity"] == "error" for f in findings)
    warns = sum(f["severity"] == "warn" for f in findings)
    if errors:
        print(f"{errors} error(s)")
        return 1
    if any(f["severity"] == "info" and f["detail"].endswith("can't be built into a package") for f in findings):
        print(f"ok: {args.dir} checks clean as a hub")
        return 0
    if any(f["severity"] == "info" and "carterkit check --hub" in f["detail"] for f in findings):
        return 0                                     # a hub file, not run: the note says how to run it
    print(f"ok: {args.dir} builds" + (f" ({warns} warnings)" if warns else ""))
    if report is not None:
        if not report["needs_logic"]:
            print("runs on every phone")
        else:
            whys = [v["why"] for v in report["controls"].values() if v["runs"] == "logic" and v["why"]]
            first = whys[0] if whys else f"handler {report['handlers'][0]}" if report["handlers"] else "layout logic"
            print(f"uses layout logic: {first}")
    return 0


def _cmd_build(args) -> int:
    import os
    from . import project
    project._FELL_BACK[0] = False
    try:
        warns: list = []
        out = project.build(args.dir, out=args.output, warnings=warns)
    except project.ProjectError as e:
        print(f"carterkit build: {e}", file=sys.stderr)
        _say_fallback(project)
        return 1
    _say_fallback(project)
    for f in warns:
        print(f"warn  {f['where']}: {f['detail']}")
    print(f"built {out} ({os.path.getsize(out)} bytes)")
    return 0


def _cmd_unpack(args) -> int:
    import os
    from . import project
    dest = args.dir
    if dest is None:
        base = os.path.basename(args.file)
        dest = base[:-len(".carter")] if base.endswith(".carter") else base + ".d"
    try:
        warns: list = []
        written, skipped = project.unpack(args.file, dest, warnings=warns, trust=args.trust)
    except (project.ProjectError, OSError) as e:
        print(f"carterkit unpack: {e}", file=sys.stderr)
        return 1
    for w in warns:
        print(f"warn  {w}")
    for name in skipped:
        print(f"skipped section {name}/ (carterkit does not build it)")
    print(f"unpacked {args.file} -> {dest}/ ({len(written)} files)")
    return 0


def _cmd_inspect(args) -> int:
    from . import bundle, project
    try:
        with open(args.file, "rb") as fh:
            data = fh.read()
        s = bundle.summary(data, known=project.SECTIONS)
        if s["seal"] == "sealed":
            info = bundle.seal_info(data, [])
            s["sealKeyId"], s["author"] = info["keyId"], info["author"]
    except (bundle.BundleError, OSError, ValueError, KeyError, TypeError, AttributeError, UnicodeError,
            RecursionError) as e:
        print(f"carterkit inspect: {args.file}: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(s, indent=2))
        return 0
    app = s.get("app") or {}
    print(f"id:         {s['id']}")
    print(f"title:      {s['title']}")
    print(f"version:    {s['version']} (revision {s['revision']})")
    print(f"layout:     {s['layoutId']} ({s['layoutName']})")
    print(f"entries:    {s['entries']}, {s['bytes']} bytes")
    print(f"minReader:  {s['minReader']}")
    if app.get("minimum") or app.get("designedFor"):
        print(f"app:        minimum {app.get('minimum') or '-'}, designed for {app.get('designedFor') or '-'}")
    else:
        print("app:        any (no minimum set)")
    if s["sections"]:
        print("sections:")
        for n, sec in s["sections"].items():
            print(f"  {n}  v{sec['version']}  {'required' if sec['required'] else 'optional'}  "
                  f"{sec['files']} files, {sec['bytes']} bytes")
    else:
        print("sections:   none")
    print(f"assets:     {s['assets']}")
    print(f"data:       {'yes' if s['data'] else 'no'}")
    print(f"key art:    {s['keyart']}")
    for k, v in sorted(s["provenance"].items()):
        print(f"{'provenance:' if k == min(s['provenance']) else '':<12}{k} = {v}")
    if s["seal"] == "sealed":
        key = f"key {s['sealKeyId']}; " if s.get("sealKeyId") else ""
        print(f"seal:       sealed ({key}not verified here: carterkit knows no trusted keys)")
        a = s.get("author")
        if a is not None:
            sig = "signature valid" if a["valid"] else "signature NOT valid"
            named = "named in provenance" if a["claimed"] else "not named in provenance"
            print(f"author:     key {a['keyId'] or '?'} ({sig}; {named})")
    else:
        print("seal:       unsealed")
    print("integrity: ok")
    return 0


def _cmd_share(args) -> int:
    from . import share
    return share.share(args.file, https_url=args.https_url)


def _hub_for(args, layout=None):
    """A Hub on the paired phone's channel: --connection, else secrets/hub.json."""
    import os
    from .hub import Hub
    conn = args.connection or (os.path.join("secrets", "hub.json")
                               if os.path.isfile(os.path.join("secrets", "hub.json")) else None)
    if conn is None and not (isinstance(layout, dict) and layout.get("connection")):
        raise SystemExit("carterkit: no connection: pass --connection FILE or create secrets/hub.json")
    return Hub(layout, conn) if conn else Hub(layout)


def _cmd_push(args) -> int:
    import asyncio
    from .hub import HubError, describe_push_reply
    try:
        with open(args.file) as f:
            layout = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"carterkit push: {e}", file=sys.stderr)
        return 1

    async def run():
        # the Studio Session is a different socket from the layout's own: push without
        # the layout's Connect+ block, then put it back on the in-memory layout
        block = layout.pop("connection", None) if args.via == "studio" else None
        hub = _hub_for(args, layout)
        async with hub:
            try:
                res = await hub.push_layout(install=args.install)
            finally:
                if block is not None:
                    hub.layout["connection"] = block
        print(describe_push_reply(res, args.file))
    try:
        asyncio.run(run())
    except HubError as e:
        print(f"carterkit push: {e}", file=sys.stderr)
        return 1
    return 0


def _cmd_add_hub(args) -> int:
    import asyncio
    from . import provision

    async def run():
        hub = _hub_for(args)
        async with hub:
            return await provision.provision(hub, args.channel, role=args.role,
                                             reuse_room_key=not args.fresh_key,
                                             timeout=args.timeout, out=print)
    try:
        reply = asyncio.run(run())
    except (provision.ProvisionError, RuntimeError) as e:
        print(f"carterkit add-hub: {e}", file=sys.stderr)
        return 1
    provision.write_device(args.out, reply["credential"])
    print(f"wrote {args.out} (mode 0600): {provision.summary(reply)}")
    return 0


def _cmd_drive(args) -> int:
    """A control driver script (CAR-TER aif-2hguq.1): check it, compile its stream, make one, or write scene feeds."""
    import json
    from carterkit import drive
    if args.action == "play":
        import asyncio
        from . import start
        if not args.script:
            print("carterkit drive play: needs the script", file=sys.stderr)
            return 2
        try:
            return asyncio.run(start.drive_play(args.script, args.layout, loops=args.loops, host=args.host,
                                                port=args.port, fresh=args.fresh, timeout=args.timeout))
        except KeyboardInterrupt:
            return 0
    if args.action == "default":
        script, warns = drive.default_script(args.layout, seconds=args.seconds or drive.DEFAULT_SECONDS)
        for w in warns:
            print(f"warning: {w}", file=sys.stderr)
        print(json.dumps(script, indent=2))
        return 0
    if not args.script:
        print(f"carterkit drive {args.action}: needs the script", file=sys.stderr)
        return 2
    problems, warns = drive.check(args.script, args.layout)
    for w in warns:
        print(f"warning: {w}", file=sys.stderr)
    for p in problems:
        print(f"problem: {p}", file=sys.stderr)
    if problems:
        return 1
    if args.action == "check":
        print(f"ok: {args.script} drives {args.layout}" + (f" ({len(warns)} warnings)" if warns else ""))
    elif args.action == "compile":
        print(json.dumps(drive.compile(args.script, args.layout), indent=1))
    else:
        print(json.dumps(drive.to_scene(args.script, args.layout, seconds=args.seconds), indent=1))
    return 0


def _cmd_direct(args) -> int:
    from . import direct_doctor
    return direct_doctor.cmd(args)


#: What `carterkit` and `carterkit --help` print. Four commands carry a project from an empty
#: folder to a .carter file; the rest are grouped by what you came to do. `carterkit help all`
#: lists every command with its one-line description.
SHORT_HELP = """\
carterkit: build and drive CAR-TER layouts.

Start here
  carterkit new NAME      a starter project (one Python file: the layout and what it does)
  carterkit run           run it live on your phone (scan the QR it prints; --prompt adds
                          a live prompt; outside a project it opens the Playground)
  carterkit run --phone   run it without a phone, in the engine the app uses
  carterkit check         say what is wrong, if anything (also takes one layout.json)
  carterkit build         write the .carter file

Look things up
  carterkit catalog       every control
  carterkit doc TYPE      one control's documentation (--examples lists its examples)

More, by what you came to do
  on the phone      push  share  add-hub  local  relay  direct
  layout files      validate  codegen  drive
  .carter files     inspect  unpack
  learning          tutorial

`carterkit COMMAND -h` explains one command; `carterkit --version` prints the version. `carterkit help all` lists them all.
"""

#: The commands SHORT_HELP names; a test keeps it equal to the parser's list.
SHORT_HELP_COMMANDS = ("new run check build catalog doc push share add-hub "
                       "local relay direct validate codegen drive inspect unpack tutorial").split()


class _Parser(argparse.ArgumentParser):
    full_help = False

    def format_help(self) -> str:
        return super().format_help() if self.full_help else SHORT_HELP


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(prog="carterkit", description="Build and drive CAR-TER layouts.")
    import carterkit
    p.add_argument("--version", action="version", version=f"carterkit {carterkit.__version__}")
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=argparse.ArgumentParser)

    c = sub.add_parser("catalog", help="list the control catalog")
    c.add_argument("--type", help="restrict to one control type")
    c.add_argument("--theme", action="store_true", help="include per-control theme fields")
    c.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    c.set_defaults(fn=_cmd_catalog)

    c = sub.add_parser("doc", help="print a control's documentation")
    c.add_argument("control")
    c.add_argument("--field", help="print one field's full help")
    c.add_argument("--examples", action="store_true", help="list the control's examples")
    c.add_argument("--example", metavar="NAME", help="print the JSON of the named example")
    c.set_defaults(fn=_cmd_doc)

    c = sub.add_parser("drive", help="a control driver script: check, compile, default (from the docs), scene, play (on the phone)")
    c.add_argument("action", choices=["check", "compile", "default", "scene", "play"])
    c.add_argument("script", nargs="?", help="the driver script JSON (not for default)")
    c.add_argument("--layout", required=True, help="the layout JSON it drives")
    c.add_argument("--seconds", type=float, help="scene: unroll a loop to this length; default: the script's length")
    c.add_argument("--loops", type=int, help="play: how many times a loop plays (default: until Ctrl-C)")
    c.add_argument("--host")
    c.add_argument("--port", type=int)
    c.add_argument("--fresh", action="store_true", help="play: pair anew")
    c.add_argument("--timeout", type=float, help="play: seconds to wait for the phone")
    c.set_defaults(fn=_cmd_drive)

    c = sub.add_parser("codegen",
                       help="write the hub script for a layout: handlers, pages, confirms, pushes")
    c.add_argument("file", help="layout JSON file")
    c.add_argument("-o", "--output", help="write the script here (default: print it)")
    c.add_argument("--force", action="store_true", help="replace an existing --output file")
    c.add_argument("--stub", action="store_true",
                   help="the older Hub(...) service stub instead of a live-file hub script")
    c.set_defaults(fn=_cmd_gen)

    c = sub.add_parser("local", help="read or seed the paired phone's local store "
                                     "(studio socket; the owner approves on the phone)")
    lsub = c.add_subparsers(dest="action", required=True)

    def _conn_flags(x):
        x.add_argument("connection", help="studio relay ws:// URL or a pairing JSON file")
        x.add_argument("--channel", help="studio mesh channel")
        x.add_argument("--token", help="relay auth token / shared key")
        x.add_argument("--name", default="carterkit-local", help="this client's mesh name")
        x.add_argument("--device-id", default=None,
                       help="route to this node id (default: the first other channel member)")

    def _coll_flags(x):
        x.add_argument("collection")
        x.add_argument("--namespace", default=None)
        x.add_argument("--wait-consent", type=float, default=70.0,
                       help="seconds to wait for the consent sheet (default 70)")

    x = lsub.add_parser("describe", help="collections, counts and consent state")
    _conn_flags(x)
    x = lsub.add_parser("query", help="read records (one page, or --all)")
    _conn_flags(x)
    _coll_flags(x)
    x.add_argument("--stage", default=None, help="stage JSON, or @file")
    x.add_argument("--all", action="store_true", help="follow the cursor to the end")
    x = lsub.add_parser("seed", help="upsert a JSON array file of records (100 per call)")
    _conn_flags(x)
    _coll_flags(x)
    x.add_argument("file", help="JSON array of records ({id?, fields} or flat)")
    x.add_argument("--mode", default="upsert", choices=["upsert", "insert", "patch"])
    c.set_defaults(fn=_cmd_local)

    c = sub.add_parser("relay", help="run the bundled MeshSocket relay (keyed, loopback by default)")
    c.add_argument("--host", default="127.0.0.1", help="bind address (default loopback)")
    c.add_argument("--lan", action="store_true", help="bind 0.0.0.0 so phones on the LAN can join")
    c.add_argument("--port", type=int, default=8765)
    c.add_argument("--key", default=None,
                   help="shared key clients must present (default: generated and printed once)")
    c.add_argument("--insecure", action="store_true",
                   help="run with NO key — anyone reaching the port joins every channel")
    c.set_defaults(fn=_cmd_relay)

    c = sub.add_parser("run", help="run a script or a project folder: live on your phone, or with "
                       "--phone in the app's engine on this computer")
    c.add_argument("path", nargs="?", default=None,
                   help="a script file or a project folder (default: this folder; with no project "
                        "here, the Playground layout and a live prompt)")
    c.add_argument("--prompt", action="store_true",
                   help="add a live prompt with the controls bound by id (`await gauge.push(7)`)")
    c.add_argument("--demo", metavar="TYPE", help="put one control's documented example on the phone")
    c.add_argument("--example", metavar="NAME", help="with --demo: which example (default: the first)")
    c.add_argument("--fresh", action="store_true", help="forget the saved pairing and pair anew")
    c.add_argument("--phone", action="store_true",
                   help="no phone needed: run in the engine the app uses, under the app's rules")
    c.add_argument("--install", action="store_true",
                   help="keep the layout in the phone's layouts (default: linked, updated in place)")
    c.add_argument("--seconds", type=float, default=None, help="stop after this long (default: until run() returns or Ctrl-C)")
    c.add_argument("--use", action="append", metavar="ID[=VALUE]",
                   help="use a control after start, as a tap or a change would (repeatable)")
    c.add_argument("--heap", default="16M", help="engine memory, e.g. 2M (default 16M)")
    c.add_argument("--fetch-host", action="append", metavar="HOST",
                   help="a host hub.fetch may reach, replacing the project's list (repeatable)")
    c.add_argument("--allow-private", action="store_true",
                   help="let hub.fetch reach this computer and the local network (the app never does)")
    c.add_argument("--keep-store", action="store_true",
                   help="keep hub.store between runs (default: every run starts with an empty store)")
    c.add_argument("--answer", choices=("confirm", "cancel", "none"),
                   help="how the person answers hub.confirm (default confirm; none: nobody answers)")
    c.set_defaults(fn=_cmd_run)

    c = sub.add_parser("new", help="write a starter: one NAME.py file (or, with --folder, "
                       "a project folder; with --template, a starter kit)")
    c.add_argument("name", nargs="?", help="the file to write (NAME.py), or with --folder/--template the directory to create")
    c.add_argument("--template", "-t", metavar="KIT", default=None,
                   help="a starter kit: layout.json + hub.py + README (see --list)")
    c.add_argument("--list", action="store_true", help="list the starter kits")
    c.add_argument("--folder", action="store_true",
                   help="the old folder project (hello.py, carter.toml, secrets/) instead of one NAME.py file")
    c.set_defaults(fn=_cmd_new)

    c = sub.add_parser("check", help="check a project folder, a .py file, or one layout JSON file; exit 1 on errors",
                       description="Check a project folder, a .py file, or one layout JSON file; exit 1 on errors. "
                       "Checking a .py file runs it: inside the phone engine when one is found (no files, no network; safe for "
                       "a file from anyone), else on this computer's Python with your rights (only files you trust; "
                       "CARTERKIT_SANDBOX=engine refuses that, CARTERKIT_SANDBOX=python asks for it). "
                       "A .py file that uses what a phone can't (os, sockets...) runs as a hub on a computer: "
                       "plain check does not run it and says so; --hub runs it here to check it.")
    c.add_argument("dir", nargs="?", default=".", help="the project folder (default .), a .py file or a layout .json")
    c.add_argument("--hub", action="store_true",
                   help="run a hub .py file on this computer to check the layout it builds; it can do anything "
                   "you can, so only for files you trust")
    c.set_defaults(fn=_cmd_check)

    c = sub.add_parser("validate", help="check one layout JSON file; exit 1 on errors (the same as `check FILE`)")
    c.add_argument("dir", metavar="file", help="a layout .json")
    c.set_defaults(fn=_cmd_check)

    c = sub.add_parser("build", help="build a project folder, or one .py file, into a .carter file",
                       description="Build a project folder, or one .py file, into a .carter file. Building a .py "
                       "file runs it: inside the phone engine when one is found (safe for a file from anyone), "
                       "else on this computer's Python with your rights (only files you trust). "
                       "CARTERKIT_SANDBOX=engine or =python picks one.")
    c.add_argument("dir", nargs="?", default=".", help="the project folder (default .) or a .py file")
    c.add_argument("-o", "--output", help="write the file here (default dist/<id>-<version>.carter; "
                   "NAME.carter beside a .py file)")
    c.set_defaults(fn=_cmd_build)

    c = sub.add_parser("unpack", help="unpack a .carter file into a project folder",
                       description="Unpack a .carter file into a project folder. Its Python comes back set aside "
                       "as .txt (counter.py -> counter.py.txt), because checking or building a .py file runs it on "
                       "this computer: read it, then drop the .txt. --trust writes it as .py, for a package you made.")
    c.add_argument("file", help="the .carter file")
    c.add_argument("dir", nargs="?", help="the folder (default: the file name without .carter)")
    c.add_argument("--trust", action="store_true",
                   help="you made this package: write its Python as .py files, ready to build")
    c.set_defaults(fn=_cmd_unpack)

    c = sub.add_parser("inspect", help="show what is in a .carter file, checking every checksum")
    c.add_argument("file", help="the .carter file")
    c.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    c.set_defaults(fn=_cmd_inspect)

    c = sub.add_parser("tutorial", help="step-by-step tutorials with checks (list, steps ID, "
                       "--start ID DIR, --check ID --step N)")
    c.add_argument("words", nargs="*", metavar="list|steps ID|ID",
                   help="`list` (default), `steps ID`, or just an ID, to read a tutorial")
    c.add_argument("--start", nargs=2, metavar=("ID", "DIR"),
                   help="scaffold the tutorial's starter kit as it stands before step 1")
    c.add_argument("--check", metavar="ID", help="run steps 1 to --step N's checks against the fake hub")
    c.add_argument("--step", type=int, metavar="N", help="with --check: the last step to check")
    c.add_argument("--dir", default=".", help="with --check: the project folder (default .)")
    c.set_defaults(fn=_cmd_tutorial)

    c = sub.add_parser("share", help="serve a layout for 10 minutes and show a QR to import it")
    c.add_argument("file", help="layout JSON file")
    c.add_argument("--https-url", help="use this hosted URL instead of serving locally")
    c.set_defaults(fn=_cmd_share)

    c = sub.add_parser("push", help="push any layout JSON to the paired phone's Studio Session")
    c.add_argument("file", help="layout JSON file")
    c.add_argument("--install", action="store_true", help="save it in the phone's layouts")
    c.add_argument("--via", choices=["studio", "room"], default="room",
                   help="studio: strip the layout's own Connect+ block for the push, then restore it")
    c.add_argument("--connection", help="pairing/device JSON (default secrets/hub.json)")
    c.set_defaults(fn=_cmd_push)

    c = sub.add_parser("add-hub", help="mint a hub credential through the phone (human tap) "
                       "and write device.json")
    c.add_argument("--channel", required=True, help="channel the new hub joins")
    c.add_argument("--role", default="hub", choices=["hub", "controller", "viewer"])
    c.add_argument("--out", default="device.json", help="credential file (default device.json, 0600)")
    c.add_argument("--fresh-key", action="store_true", help="force a new room key")
    c.add_argument("--timeout", type=float, default=70.0)
    c.add_argument("--connection", help="pairing JSON of the Studio Session (default secrets/hub.json)")
    c.set_defaults(fn=_cmd_add_hub)

    c = sub.add_parser("direct", help="the direct link: what this network allows (doctor) and "
                                      "how often the link forms (stats)")
    dsub = c.add_subparsers(dest="direct_cmd", required=True)
    x = dsub.add_parser("doctor", help="check the fixed port, IPv6, the NAT and router port "
                                       "forwarding; say which phone networks can reach this hub")
    x.add_argument("--port", type=int, default=None, help="the sidecar's port (default 47816)")
    x.add_argument("--json", action="store_true", help="print the raw report")
    x = dsub.add_parser("stats", help="the hit rate of real sessions this hub has logged")
    x.add_argument("--json", action="store_true", help="print the summary as JSON")
    c.set_defaults(fn=_cmd_direct)

    return p


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv[0] == "help":
        parser = build_parser()
        parser.full_help = argv[1:2] == ["all"]
        if len(argv) > 1 and not parser.full_help:
            return main([argv[1], "-h"])
        print(parser.format_help(), end="")
        return 0
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
