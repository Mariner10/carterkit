package peer

import (
	"context"
	"encoding/binary"
	"fmt"
	"net"
	"net/netip"
	"strings"
	"testing"
	"time"

	"github.com/pion/ice/v4"
	"github.com/pion/webrtc/v4"
)

func TestPhonePublicCandidates(t *testing.T) {
	sdp := "v=0\r\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\n" +
		"a=candidate:1 1 udp 2130706431 10.0.2.2 50000 typ host\r\n" +
		"a=candidate:2 1 udp 1694498815 203.0.113.7 49153 typ srflx raddr 10.0.2.2 rport 50000\r\n" +
		"a=candidate:3 1 udp 1694498815 203.0.113.7 49153 typ srflx raddr 10.0.2.2 rport 50000\r\n" +
		"a=candidate:4 1 tcp 1518280447 203.0.113.7 9 typ srflx raddr 10.0.2.2 rport 9 tcptype active\r\n" +
		"a=candidate:5 1 udp 1694498815 2001:db8::7 49153 typ srflx raddr fd00::2 rport 50000\r\n" +
		"a=candidate:6 1 udp 1694498815 192.168.9.9 4000 typ srflx raddr 10.0.2.2 rport 50000\r\n" +
		"a=candidate:garbage\r\n"
	got := phonePublicCandidates(sdp)
	if len(got) != 1 || got[0] != netip.MustParseAddrPort("203.0.113.7:49153") {
		t.Fatalf("got %v: want the one public IPv4 udp srflx, once", got)
	}
}

func TestPunchTargetsAreBoundedAndNearThePhonesPort(t *testing.T) {
	base := netip.MustParseAddrPort("203.0.113.7:49153")
	got := punchTargets([]netip.AddrPort{base}, 64, 8)
	if len(got) != 72 {
		t.Fatalf("got %d targets, want 64 ahead and 8 behind", len(got))
	}
	if got[0].Port() != 49154 || got[0].Addr() != base.Addr() {
		t.Fatalf("the next port comes first: %v", got[0])
	}
	seen := map[uint16]bool{}
	for _, a := range got {
		if a.Port() == 49153 || a.Port() < 1024 || seen[a.Port()] {
			t.Fatalf("bad target %v", a)
		}
		seen[a.Port()] = true
	}
	// never past the end of the port range, never below 1024, never more than the cap
	if n := len(punchTargets([]netip.AddrPort{netip.MustParseAddrPort("203.0.113.7:65530")}, 64, 8)); n != 5+8 {
		t.Fatalf("near the top: %d", n)
	}
	many := []netip.AddrPort{base, netip.MustParseAddrPort("198.51.100.1:2000"), netip.MustParseAddrPort("198.51.100.2:2000")}
	if n := len(punchTargets(many, 4096, 4096)); n > MaxPunchTargets {
		t.Fatalf("%d targets: the cap is %d", n, MaxPunchTargets)
	}
}

func TestMappingPattern(t *testing.T) {
	ap := netip.MustParseAddrPort
	for _, c := range []struct {
		mapped []netip.AddrPort
		want   string
	}{
		{nil, "unknown"},
		{[]netip.AddrPort{ap("203.0.113.9:6000")}, "unknown"},
		{[]netip.AddrPort{ap("203.0.113.9:6000"), ap("203.0.113.9:6000")}, "same"},
		{[]netip.AddrPort{ap("203.0.113.9:6000"), ap("203.0.113.9:6001")}, "sequential"},
		{[]netip.AddrPort{ap("203.0.113.9:6000"), ap("203.0.113.9:6004"), ap("203.0.113.9:6007")}, "sequential"},
		{[]netip.AddrPort{ap("203.0.113.9:6000"), ap("203.0.113.9:31007")}, "random"},
		{[]netip.AddrPort{ap("203.0.113.9:6001"), ap("203.0.113.9:6000")}, "random"},
		{[]netip.AddrPort{ap("203.0.113.9:6000"), ap("203.0.113.10:6001")}, "random"}, // a pool of addresses
	} {
		if got := MappingPattern(c.mapped); got != c.want {
			t.Errorf("%v: got %q, want %q", c.mapped, got, c.want)
		}
	}
}

func TestPredictedCandidates(t *testing.T) {
	last := netip.MustParseAddrPort("203.0.113.9:6007")
	local := netip.MustParseAddrPort("192.168.1.20:47816")
	got := predicted(last, local, 24)
	if len(got) != 24 || got[0].Addr.Port() != 6008 || got[23].Addr.Port() != 6031 || got[0].Base != local || got[0].Proto != "udp" {
		t.Fatalf("got %v", got)
	}
	if n := len(predicted(netip.MustParseAddrPort("203.0.113.9:65530"), local, 24)); n != 5 {
		t.Fatalf("past the end of the range: %d", n)
	}
	sdp := "v=0\r\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\na=candidate:1 1 udp 1 192.168.1.20 47816 typ host\r\na=end-of-candidates\r\n"
	out := injectCandidates(sdp, got)
	if strings.Count(out, "203.0.113.9") != 24 || !strings.Contains(out, "203.0.113.9 6008 typ srflx") {
		t.Fatalf("predicted candidates not in the answer:\n%s", out)
	}
}

// fake5780 is a STUN server that can also answer from another port when asked to (RFC 5780).
func fake5780(t *testing.T, supports, answersChange bool) string {
	t.Helper()
	main, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	other, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { main.Close(); other.Close() })
	go func() {
		buf := make([]byte, 1500)
		for {
			n, from, err := main.ReadFromUDPAddrPort(buf)
			if err != nil {
				return
			}
			if n < 20 || binary.BigEndian.Uint16(buf[0:2]) != 0x0001 {
				continue
			}
			change := n >= 28 && binary.BigEndian.Uint16(buf[20:22]) == 0x0003
			out := make([]byte, 20, 48)
			binary.BigEndian.PutUint16(out[0:2], 0x0101)
			copy(out[4:20], buf[4:20])
			xm := make([]byte, 12)
			binary.BigEndian.PutUint16(xm[0:2], 0x0020)
			binary.BigEndian.PutUint16(xm[2:4], 8)
			xm[5] = 1
			binary.BigEndian.PutUint16(xm[6:8], from.Port()^0x2112)
			ip := from.Addr().As4()
			for i := range ip {
				xm[8+i] = ip[i] ^ out[4+i]
			}
			out = append(out, xm...)
			if supports {
				oa := make([]byte, 12)
				binary.BigEndian.PutUint16(oa[0:2], 0x802c)
				binary.BigEndian.PutUint16(oa[2:4], 8)
				oa[5] = 1
				binary.BigEndian.PutUint16(oa[6:8], uint16(other.LocalAddr().(*net.UDPAddr).Port))
				copy(oa[8:12], []byte{127, 0, 0, 1})
				out = append(out, oa...)
			}
			binary.BigEndian.PutUint16(out[2:4], uint16(len(out)-20))
			switch {
			case !change:
				main.WriteToUDPAddrPort(out, from)
			case supports && answersChange:
				other.WriteToUDPAddrPort(out, from) // from another port, as asked
			}
		}
	}()
	return "stun:" + main.LocalAddr().String()
}

func TestFilteringDiscovery(t *testing.T) {
	n, err := OpenNet(freePort(t), false)
	if err != nil {
		t.Fatal(err)
	}
	defer n.Close()
	ctx := context.Background()
	wait := 300 * time.Millisecond
	// loopback has no filter: a reply from another port arrives
	if got := n.ProbeFiltering(ctx, []string{fake5780(t, true, true)}, wait); got != "open" {
		t.Fatalf("got %q, want open", got)
	}
	// the server can do the test and its other-port reply never arrives: something filters it
	if got := n.ProbeFiltering(ctx, []string{fake5780(t, true, false)}, wait); got != "restricted" {
		t.Fatalf("got %q, want restricted", got)
	}
	// a plain STUN server cannot run the test: say unknown, never guess
	if got := n.ProbeFiltering(ctx, []string{fake5780(t, false, false)}, wait); got != "unknown" {
		t.Fatalf("got %q, want unknown", got)
	}
	if got := n.ProbeFiltering(ctx, []string{"stun:127.0.0.1:1"}, wait); got != "unknown" {
		t.Fatalf("got %q, want unknown", got)
	}
}

// usableIPv6 returns an IPv6 address of this machine that ICE may offer (not loopback, not
// link-local), or false.
func usableIPv6() (netip.Addr, bool) {
	addrs, _ := net.InterfaceAddrs()
	for _, a := range addrs {
		if ipn, ok := a.(*net.IPNet); ok {
			if ip, ok := netip.AddrFromSlice(ipn.IP); ok && ip.Is6() && !ip.Is4In6() &&
				!ip.IsLoopback() && !ip.IsLinkLocalUnicast() {
				return ip, true
			}
		}
	}
	return netip.Addr{}, false
}

// The link forms over IPv6 alone: the hub's IPv6 socket carries the session. Needs a machine
// with a real IPv6 address (ICE never offers ::1), so it skips where there is none.
func TestConnectsOverIPv6Only(t *testing.T) {
	v6, ok := usableIPv6()
	if !ok {
		t.Skip("this machine has no IPv6 address ICE can offer (only loopback)")
	}
	n, err := OpenNet(freePort(t), false)
	if err != nil {
		t.Fatal(err)
	}
	defer n.Close()
	if !n.HasIPv6() {
		t.Skip("the fixed port has no IPv6 socket here")
	}
	v6only := func(se *webrtc.SettingEngine) {
		se.SetNetworkTypes([]webrtc.NetworkType{webrtc.NetworkTypeUDP6})
		se.SetICEMulticastDNSMode(ice.MulticastDNSModeDisabled)
		se.SetIPFilter(func(ip net.IP) bool { return ip.To4() == nil })
	}
	m := New(Config{})
	m.cfg.tune = v6only
	m.SetNet(n)
	defer m.CloseAll()
	states := make(chan State, 4)
	m.OnState(func(s State) { states <- s })

	se := webrtc.SettingEngine{}
	v6only(&se)
	pc, err := webrtc.NewAPI(webrtc.WithSettingEngine(se)).NewPeerConnection(webrtc.Configuration{})
	if err != nil {
		t.Fatal(err)
	}
	defer pc.Close()
	open := make(chan struct{})
	dc, _ := pc.CreateDataChannel("rpc", nil)
	dc.OnOpen(func() { close(open) })
	off, _ := pc.CreateOffer(nil)
	g := webrtc.GatheringCompletePromise(pc)
	if err := pc.SetLocalDescription(off); err != nil {
		t.Fatal(err)
	}
	<-g
	ans, err := m.Answer(context.Background(), "v6", "phone", pc.LocalDescription().SDP, Want{Data: true})
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(ans, " "+v6.String()+" "+fmt.Sprint(n.Port)+" typ host") {
		t.Fatalf("no IPv6 host candidate on the fixed port:\n%s", ans)
	}
	pc.SetRemoteDescription(webrtc.SessionDescription{Type: webrtc.SDPTypeAnswer, SDP: ans})
	select {
	case <-open:
	case <-time.After(10 * time.Second):
		t.Fatal("no link over IPv6")
	}
	select {
	case s := <-states:
		if !strings.HasPrefix(s.Pair, "udp6 ") {
			t.Fatalf("pair = %q, want udp6", s.Pair)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("no state")
	}
}

type fakeMux struct {
	name  string
	addrs []net.Addr
	got   []string
}

func (f *fakeMux) Close() error                   { return nil }
func (f *fakeMux) RemoveConnByUfrag(string)       {}
func (f *fakeMux) GetListenAddresses() []net.Addr { return f.addrs }
func (f *fakeMux) GetConn(ufrag string, a net.Addr) (net.PacketConn, error) {
	f.got = append(f.got, a.String())
	return nil, nil
}

// IPv4 addresses are served by the IPv4 socket and IPv6 addresses by the IPv6 one, whatever
// each socket claims to listen on.
func TestDualMuxRoutesByFamily(t *testing.T) {
	a4 := &net.UDPAddr{IP: net.ParseIP("192.168.1.20"), Port: 47816}
	a6 := &net.UDPAddr{IP: net.ParseIP("2001:db8::20"), Port: 47816}
	v4 := &fakeMux{name: "v4", addrs: []net.Addr{a4}}
	v6 := &fakeMux{name: "v6", addrs: []net.Addr{a4, a6}} // a wildcard IPv6 socket lists both
	d := &dualMux{v4: v4, v6: v6}
	got := d.GetListenAddresses()
	if len(got) != 2 || got[0].String() != a4.String() || got[1].String() != a6.String() {
		t.Fatalf("addresses = %v: each once, IPv4 from the IPv4 socket", got)
	}
	d.GetConn("u", a4)
	d.GetConn("u", a6)
	if len(v4.got) != 1 || v4.got[0] != a4.String() || len(v6.got) != 1 || v6.got[0] != a6.String() {
		t.Fatalf("v4 got %v, v6 got %v", v4.got, v6.got)
	}
	only4 := &dualMux{v4: v4}
	if len(only4.GetListenAddresses()) != 1 {
		t.Fatal("no IPv6 socket: IPv4 only")
	}
}
