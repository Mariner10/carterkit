"""Carter, 2026-11-24: "absolutely no port opening requests". carterkit and its sidecar never ask
a router to open or forward a port: no NAT-PMP, no PCP, no UPnP. This fails if such code returns."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
#: what a port-mapping client cannot be written without
FORBIDDEN = [
    r"AddPortMapping", r"AddAnyPortMapping", r"DeletePortMapping", r"WANIPConnection",
    r"WANPPPConnection", r"InternetGatewayDevice", r"urn:schemas-upnp-org", r"M-SEARCH",
    r"239\.255\.255\.250", r"\b5351\b", r"\bnatpmp\b", r"NAT-?PMP", r"\bportmap\b", r"\bpcp\b",
    r"port_map", r"PortMap", r"go-nat-pmp", r"goupnp", r"miniupnp",
]
SHIPPED = [("carterkit", "*.py"), ("direct", "*.go"), ("direct", "go.mod"), ("examples", "*.py"),
           ("scripts", "*.py")]


def _files():
    for folder, pattern in SHIPPED:
        for path in sorted((ROOT / folder).rglob(pattern)):
            if "controldocs" not in path.parts and "__pycache__" not in path.parts:
                yield path


def test_no_port_mapping_code_ships():
    hits = []
    for path in _files():
        text = path.read_text(encoding="utf-8", errors="replace")
        for pattern in FORBIDDEN:
            for m in re.finditer(pattern, text, re.I):
                line = text.count("\n", 0, m.start()) + 1
                hits.append(f"{path.relative_to(ROOT)}:{line}: {m.group(0)}")
    assert not hits, "port-mapping code is not allowed:\n" + "\n".join(hits)


def test_the_guard_reads_the_sidecar_and_the_kit():
    names = {p.name for p in _files()}
    assert {"direct.py", "main.go", "peer.go", "netwatch.go", "go.mod"} <= names


DOC_FORBIDDEN = [r"UPnP", r"NAT-?PMP", r"\bPCP\b", r"port forward", r"forward(s|ed|ing)? (the|a|that|its) port",
                 r"forward UDP", r"forward TCP", r"port mapping"]


def test_the_docs_never_tell_anyone_to_set_up_a_router():
    """No word about forwarding or routers needing setup (Carter, 2026-11-24)."""
    hits = []
    for path in [ROOT / "README.md", ROOT / "CHANGELOG.md", *sorted((ROOT / "docs").glob("*.md"))]:
        text = path.read_text(encoding="utf-8")
        for pattern in DOC_FORBIDDEN:
            for m in re.finditer(pattern, text, re.I):
                hits.append(f"{path.name}:{text.count(chr(10), 0, m.start()) + 1}: {m.group(0)}")
    assert not hits, "\n".join(hits)
