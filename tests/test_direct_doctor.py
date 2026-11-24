"""`carterkit direct doctor` / `stats`: what this network allows, and how often the link forms."""
import json
import sys

import pytest

import carterkit.direct_doctor as dd
from carterkit import cli

BASE = {"version": "1", "port": 47816, "udp": True, "tcp": True, "ipv6": False,
        "local": "192.168.1.20", "stun": [], "nat": "unknown"}


def rep(**kw):
    return {**BASE, **kw}


@pytest.mark.parametrize("report,want", [
    # (same wifi, easy phone network, strict phone network, udp blocked)
    (rep(nat="open"), ("yes", "yes", "yes", "yes")),              # the hub has a public address
    (rep(nat="open", tcp=False), ("yes", "yes", "yes", "no")),
    (rep(nat="easy", mapping="same"), ("yes", "yes", "guess_phone", "no")),
    (rep(nat="hard", mapping="sequential"), ("yes", "guess", "no", "no")),
    (rep(nat="hard", mapping="sequential", ipv6=True), ("yes", "guess", "ipv6", "no")),
    (rep(nat="hard", mapping="random"), ("yes", "no", "no", "no")),
    (rep(nat="hard", mapping="random", ipv6=True), ("yes", "ipv6", "ipv6", "no")),
    (rep(nat="unknown"), ("yes", "unknown", "no", "no")),
    (rep(udp=False, tcp=False), ("no", "no", "no", "no")),
])
def test_verdict(report, want):
    v = dd.verdict(report)
    assert (v["same_wifi"], v["easy"], v["strict"], v["udp_blocked"]) == want


def test_the_report_never_tells_anyone_to_touch_the_router():
    for report in (rep(nat="hard"), rep(nat="easy"), rep(nat="unknown"), rep(nat="hard", ipv6=True)):
        text = dd.format_report(report).lower()
        for word in ("upnp", "nat-pmp", "pcp", "forward"):
            assert word not in text.replace("never asks the router", ""), (word, text)
        assert "remote" in text and "home network" in text      # what still works
    told = dd.format_report(rep(nat="hard", mapping="sequential", filtering="restricted"))
    assert "in sequence" in told and "lets in only who the hub has sent to" in told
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
