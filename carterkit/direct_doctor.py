"""`carterkit direct doctor` and `carterkit direct stats`.

The doctor asks the `carter-direct` sidecar what this network allows (its fixed port, IPv6,
what STUN servers see) and says, per kind of network the phone may be on, whether the direct
link can form with no relay. It only listens and asks STUN servers; nothing is asked of the router. Stats reads the outcomes the
hub logs for real sessions and gives the hit rate.
"""
from __future__ import annotations

import json
import subprocess

from . import direct

#: verdict keys, in display order, with the line each one prints
PHONE_NETWORKS = (
    ("same_wifi", "Phone on the same Wi-Fi"),
    ("easy", "Phone on mobile data or another home Wi-Fi"),
    ("strict", "Phone behind a strict NAT (some carriers, hotel and office Wi-Fi)"),
    ("udp_blocked", "Phone on a network that blocks UDP"),
)
WORDS = {"yes": "yes", "no": "no", "ipv6": "only when the phone also has IPv6",
         "unknown": "probably (no STUN server answered, so the NAT is not known)",
         "guess": "yes: this network hands out ports in sequence, so the hub offers the next ones",
         "guess_phone": "when that network hands out ports in sequence; otherwise only with IPv6 on both sides"}
MAPPING_WORDS = {"same": "one public port for everyone", "sequential": "a new public port per destination, in sequence",
                 "random": "a new public port per destination, at random", "unknown": "not known"}
FILTERING_WORDS = {"open": "lets in anyone once the port is in use",
                   "restricted": "lets in only who the hub has sent to",
                   "unknown": "not known (no STUN server here can test it)"}


def run_doctor(port: int | None = None, stun: list | None = None, timeout: float = 30.0) -> dict:
    """Run `carter-direct --doctor` and return its report. Raises RuntimeError when the
    sidecar is missing or says nothing usable."""
    path = direct.find_sidecar()
    if path is None:
        raise RuntimeError("the carter-direct sidecar is not installed on this machine "
                           "(pip installs it on common platforms; or set CARTERKIT_DIRECT_BIN)")
    urls = stun if stun is not None else [u for s in direct.DEFAULT_ICE for u in s["urls"]]
    argv = [str(path), "--doctor", "--port", str(direct.DEFAULT_PORT if port is None else port),
            "--stun", ",".join(urls)]
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        report = json.loads(out.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        raise RuntimeError(f"carter-direct --doctor gave no report: {exc}") from exc
    if not isinstance(report, dict):
        raise RuntimeError("carter-direct --doctor gave no report")
    return report


def reach(report: dict) -> str:
    """How reachable the hub's port is from outside: `open` (a public address), `easy`,
    `hard`, `unknown`, or `none` (the port could not be opened at all)."""
    if not report.get("udp") and not report.get("tcp"):
        return "none"
    return report.get("nat") or "unknown"


def verdict(report: dict) -> dict:
    """Per phone network: `yes`, `no`, `ipv6` (only over IPv6), `guess` / `guess_phone` (a NAT
    that hands out ports in sequence lets the hub guess the next one) or `unknown`."""
    r = reach(report)
    if r == "none":
        return {key: "no" for key, _ in PHONE_NETWORKS}
    v6 = "ipv6" if report.get("ipv6") else "no"
    sequential = report.get("mapping") == "sequential"
    return {
        "same_wifi": "yes",
        "easy": {"open": "yes", "easy": "yes", "hard": "guess" if sequential else v6}.get(r, "unknown"),
        "strict": {"open": "yes", "easy": "guess_phone"}.get(r, v6),
        # ICE-TCP needs an address the phone can open a connection to: a public one.
        "udp_blocked": "yes" if r == "open" and report.get("tcp") else "no",
    }


def format_report(report: dict) -> str:
    port = report.get("port")
    lines = [f"Direct link on this network (carter-direct {report.get('version', '?')}, port {port})", ""]
    if reach(report) == "none":
        lines += [f"Port {port} is in use on this machine, so the sidecar cannot listen on it.",
                  "Stop what holds it, or pick another with hub.direct_options(port=...)."]
    elif report.get("busy"):
        lines += [f"Port {port} is in use (a running hub probably holds it), so this check used a "
                  f"temporary port. The NAT answer below still holds.", ""]
    lines.append(f"  UDP port {port}: {'open' if report.get('udp') else 'not available'}"
                 f"; TCP: {'open' if report.get('tcp') else 'not available'}"
                 f"; public IPv6: {'yes' if report.get('ipv6') else 'no'}")
    seen = report.get("stun") or []
    lines.append(f"  NAT: {report.get('nat') or 'unknown'}"
                 + (f" (STUN servers see {', '.join(seen)})" if seen else " (no STUN server answered)"))
    lines.append(f"  Ports: {MAPPING_WORDS.get(report.get('mapping') or 'unknown', 'not known')}"
                 f"; incoming: {FILTERING_WORDS.get(report.get('filtering') or 'unknown', 'not known')}")
    lines.append("")
    v = verdict(report)
    for key, label in PHONE_NETWORKS:
        lines.append(f"  {label}: {WORDS[v[key]]}")
    if any(v[k] != "yes" for k in ("easy", "strict", "udp_blocked")) and reach(report) != "none":
        lines += ["", "Where the link cannot form, the app still works as a remote and plays URL sources, "
                      "and everything works on the home network. Audio and video are never sent through "
                      "the relay, and carterkit never asks the router to open a port."]
    return "\n".join(lines)


def format_stats(s: dict) -> str:
    if not s["sessions"]:
        return ("No sessions recorded yet. The hub logs each direct-link attempt to "
                f"{direct.stats_path() or 'nowhere (CARTERKIT_DIRECT_STATS is off)'}.")
    lines = [f"Direct link formed for {s['connected']} of {s['sessions']} sessions "
             f"({round(100 * s['hit_rate'])}%)."]
    for title, key in (("Path", "paths"), ("Candidate pair", "pairs"), ("Failed because", "reasons")):
        for name, count in sorted(s[key].items(), key=lambda kv: -kv[1]):
            lines.append(f"  {title}: {name}: {count}")
    return "\n".join(lines)


def cmd(args) -> int:
    """`carterkit direct doctor|stats`."""
    if args.direct_cmd == "stats":
        s = direct.summarize_stats()
        print(json.dumps(s) if args.json else format_stats(s))
        return 0
    try:
        report = run_doctor(port=args.port)
    except RuntimeError as exc:
        print(f"carterkit direct doctor: {exc}")
        return 1
    print(json.dumps(report) if args.json else format_report(report))
    return 0
