package netwatch

import (
	"net/netip"
	"testing"

	"github.com/Mariner10/carterkit/direct/internal/portmap"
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
	r := Report{Port: 47816, TCP: true, IPv6: true, NAT: "hard",
		Tried: map[string]string{"natpmp": "no reply", "pcp": "no reply", "upnp": ""}}
	r.Mapping = portmap.Mapping{Method: "upnp", Protocol: "udp", InternalPort: 47816,
		ExternalIP: netip.MustParseAddr("203.0.113.9"), ExternalPort: 47816}
	f := r.Frame()
	if f["op"] != "net" || f["mapped"] != "upnp" || f["external"] != "203.0.113.9:47816" ||
		f["nat"] != "open" || f["ipv6"] != true || f["tcp"] != true || f["udp_port"] != 47816 {
		t.Fatalf("frame = %v", f)
	}
	// a router that is itself behind another NAT cannot make the hub reachable
	r.Mapping.ExternalIP = netip.MustParseAddr("100.64.3.7")
	f = r.Frame()
	if f["mapped"] != nil || f["nat"] != "hard" || f["external"] != nil {
		t.Fatalf("double NAT must not count as mapped: %v", f)
	}
	if got := f["tried"].(map[string]string)["upnp"]; got != "double NAT: the router's own address 100.64.3.7 is not public" {
		t.Fatalf("tried = %q", got)
	}
	// no mapping, an easy NAT: the STUN address is the public one
	r = Report{Port: 47816, NAT: "easy", STUN: netip.MustParseAddrPort("198.51.100.4:6000")}
	f = r.Frame()
	if f["mapped"] != nil || f["external"] != "198.51.100.4:6000" || f["nat"] != "easy" {
		t.Fatalf("frame = %v", f)
	}
	if !r.Equal(r) || r.Equal(Report{Port: 1}) {
		t.Fatal("Equal")
	}
}
