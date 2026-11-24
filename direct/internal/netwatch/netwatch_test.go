package netwatch

import (
	"net/netip"
	"testing"
)

func TestIsPublic(t *testing.T) {
	for addr, want := range map[string]bool{
		"203.0.113.9": true, "8.8.8.8": true, "2001:4860:4860::8888": true,
		"192.168.1.1": false, "10.0.0.1": false, "172.20.1.1": false, "127.0.0.1": false,
		"169.254.1.1": false, "100.64.0.1": false, "100.127.255.254": false, "100.128.0.1": true,
		"fd00::1": false, "fe80::1": false, "::1": false, "0.0.0.0": false,
	} {
		if got := IsPublic(netip.MustParseAddr(addr)); got != want {
			t.Errorf("IsPublic(%s) = %v, want %v", addr, got, want)
		}
	}
	if IsPublic(netip.Addr{}) {
		t.Error("the zero address is not public")
	}
}

func TestReportFrame(t *testing.T) {
	r := Report{Port: 47816, TCP: true, IPv6: true, NAT: "easy", STUN: netip.MustParseAddrPort("198.51.100.4:6000")}
	f := r.Frame()
	if f["op"] != "net" || f["external"] != "198.51.100.4:6000" || f["nat"] != "easy" ||
		f["ipv6"] != true || f["tcp"] != true || f["udp_port"] != 47816 {
		t.Fatalf("frame = %v", f)
	}
	if f["mapping"] != "unknown" || f["filtering"] != "unknown" {
		t.Fatalf("frame = %v", f)
	}
	r.Mapping, r.Filtering = "same", "restricted"
	if f = r.Frame(); f["mapping"] != "same" || f["filtering"] != "restricted" {
		t.Fatalf("frame = %v", f)
	}
	if _, has := f["mapped"]; has {
		t.Fatal("there is no router mapping to report: the sidecar never asks for one")
	}
	r.NAT = "hard" // a new public port per destination: what one server saw is no use to a phone
	if f = r.Frame(); f["external"] != nil {
		t.Fatalf("frame = %v", f)
	}
	if !r.Equal(r) || r.Equal(Report{Port: 1}) {
		t.Fatal("Equal")
	}
}
