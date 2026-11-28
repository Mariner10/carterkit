"""``carterkit-pager install|uninstall|run``: approve Claude Code permission prompts from the phone."""
from __future__ import annotations

import argparse


def _cmd_pager(args) -> int:
    from . import pager_install
    if args.pager_cmd == "install":
        return pager_install.install(event=args.event, matcher=args.matcher,
                                     timeout=args.timeout, settings=args.settings,
                                     dry_run=args.dry_run, connection=args.connection)
    if args.pager_cmd == "uninstall":
        return pager_install.uninstall(settings=args.settings, dry_run=args.dry_run)
    return pager_install.run(connection=args.connection, timeout=args.timeout)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="carterkit-pager",
                                description="Approve Claude Code permission prompts from the phone.")
    psub = p.add_subparsers(dest="pager_cmd", required=True)
    pi = psub.add_parser("install", help="install the hook + Agents layout, merge settings.json")
    pi.add_argument("--event", choices=("PermissionRequest", "PreToolUse"),
                    default="PermissionRequest",
                    help="hook event (default PermissionRequest: only real prompts page)")
    pi.add_argument("--matcher", default="*", help="tool-name matcher (default '*')")
    pi.add_argument("--timeout", type=float, default=90.0,
                    help="seconds before the pager auto-denies (default 90)")
    pi.add_argument("--settings", default=None,
                    help="Claude Code settings file (default ~/.claude/settings.json)")
    pi.add_argument("--dry-run", action="store_true", help="show the diff, write nothing")
    pi.add_argument("--connection", default=None,
                    help="ws:// URL or credential/pairing JSON (non-room); omit for local")
    pi.set_defaults(fn=_cmd_pager)
    pu = psub.add_parser("uninstall", help="remove only the pager hook entry")
    pu.add_argument("--settings", default=None)
    pu.add_argument("--dry-run", action="store_true")
    pu.set_defaults(fn=_cmd_pager)
    pr = psub.add_parser("run", help="start the pager daemon")
    pr.add_argument("--connection", default=None,
                    help="default: the one given to install, else the local relay")
    pr.add_argument("--timeout", type=float, default=None,
                    help="auto-deny seconds (default: install's, else 90)")
    pr.set_defaults(fn=_cmd_pager)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
