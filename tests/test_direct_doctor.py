"""`carterkit direct doctor` / `stats`: what this network allows, and how often the link forms."""
import json
import sys

import pytest

import carterkit.direct_doctor as dd
from carterkit import cli

BASE = {"version": "1", "port": 47816, "udp": True, "tcp": True, "ipv6": False,
        "local": "192.168.1.20", "stun": [], "nat": "unknown",
        "portmap": {"natpmp": "no reply", "pcp": "no reply", "upnp": "no reply"}, "mapping": None}


def rep(**kw):
    return {**BASE, **kw}


MAPPED = {"method": "upnp", "external": "203.0.113.9:47816", "public": True}


@pytest.mark.parametrize("report,want", [
    # (same wifi, easy phone network, strict phone network, udp blocked)
    (rep(mapping=MAPPED, nat="hard"), ("yes", "yes", "yes", "yes")),
    (rep(mapping=MAPPED, nat="hard", tcp=False), ("yes", "yes", "yes", "no")),
    (rep(nat="open"), ("yes", "yes", "yes", "no")),               # public address, tcp not forwarded
    (rep(nat="easy"), ("yes", "yes", "no", "no")),
    (rep(nat="easy", ipv6=True), ("yes", "yes", "ipv6", "no")),
    (rep(nat="hard"), ("yes", "no", "no", "no")),
    (rep(nat="hard", ipv6=True), ("yes", "ipv6", "ipv6", "no")),
    (rep(nat="unknown"), ("yes", "unknown", "no", "no")),
    (rep(udp=False, tcp=False), ("no", "no", "no", "no")),
    (rep(nat="hard", mapping={"method": "upnp", "external": "100.64.1.2:47816", "public": False}),
     ("yes", "no", "no", "no")),
])
def test_verdict(report, want):
    v = dd.verdict(report)
    assert (v["same_wifi"], v["easy"], v["strict"], v["udp_blocked"]) == want


def test_advice_names_the_fix():
    text = dd.format_report(rep(nat="hard"))
    assert "47816" in text and "UPnP" in text and "forward" in text
    assert "strict" in text.lower()
    good = dd.format_report(rep(mapping=MAPPED, nat="hard"))
    assert "upnp" in good.lower() and "203.0.113.9:47816" in good
    assert "forward UDP" not in good                      # nothing to fix
    double = dd.format_report(rep(nat="hard", mapping={"method": "upnp", "external": "100.64.1.2:47816",
                                                       "public": False}))
    assert "second NAT" in double or "double NAT" in double
    busy = dd.format_report(rep(udp=False, tcp=False))
    assert "in use" in busy
    shared = dd.format_report(rep(busy=True, nat="easy"))
    assert "running hub" in shared and "temporary port" in shared


def test_doctor_runs_the_sidecar(tmp_path, monkeypatch, capsys):
    canned = tmp_path / "report.json"
    canned.write_text(json.dumps(rep(nat="easy")))
    shim = tmp_path / "carter-direct"
    shim.write_text(f"#!{sys.executable}\nimport json, sys\n"
                    f"r = json.load(open({str(canned)!r}))\nr['argv'] = sys.argv[1:]\n"
                    f"print(json.dumps(r))\n")
    shim.chmod(0o755)
    monkeypatch.setenv("CARTERKIT_DIRECT_BIN", str(shim))
    report = dd.run_doctor(port=50000, stun=["stun:a:1", "stun:b:2"])
    assert report["nat"] == "easy"
    assert report["argv"] == ["--doctor", "--port", "50000", "--stun", "stun:a:1,stun:b:2"]
    assert cli.main(["direct", "doctor", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["nat"] == "easy"
    assert cli.main(["direct", "doctor"]) == 0
    assert "Phone on the same Wi-Fi" in capsys.readouterr().out
    monkeypatch.setenv("CARTERKIT_DIRECT_BIN", str(tmp_path / "missing"))
    assert cli.main(["direct", "doctor"]) == 1
    assert "carter-direct" in capsys.readouterr().out


def test_stats_command(tmp_path, monkeypatch, capsys):
    stats = tmp_path / "s.jsonl"
    rows = [{"session": "a", "state": "connected", "path": "lan", "pair": "udp4 host-host"},
            {"session": "b", "state": "connected", "path": "internet", "pair": "udp4 srflx-prflx"},
            {"session": "c", "state": "failed", "reason": "checks_timed_out"},
            {"session": "d", "state": "failed", "reason": "checks_timed_out"}]
    stats.write_text("".join(json.dumps(r) + "\n" for r in rows))
    monkeypatch.setenv("CARTERKIT_DIRECT_STATS", str(stats))
    assert cli.main(["direct", "stats"]) == 0
    out = capsys.readouterr().out
    assert "2 of 4" in out and "50%" in out and "checks_timed_out" in out and "udp4 srflx-prflx" in out
    assert cli.main(["direct", "stats", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["hit_rate"] == 0.5
    stats.write_text("")
    assert cli.main(["direct", "stats"]) == 0
    assert "No sessions" in capsys.readouterr().out
