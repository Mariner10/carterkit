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

func freePort(t *testing.T) int {
	t.Helper()
	l, err := net.ListenUDP("udp4", &net.UDPAddr{})
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	return l.LocalAddr().(*net.UDPAddr).Port
}

// fakeSTUN answers every binding request with the mapped address `as` reports for the sender.
func fakeSTUN(t *testing.T, as func(from netip.AddrPort) netip.AddrPort) string {
	t.Helper()
	c, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { c.Close() })
	go func() {
		buf := make([]byte, 1500)
		for {
			n, from, err := c.ReadFromUDPAddrPort(buf)
			if err != nil {
				return
			}
			if n < 20 || binary.BigEndian.Uint16(buf[0:2]) != 0x0001 {
				continue
			}
			m := as(from)
			out := make([]byte, 32)
			binary.BigEndian.PutUint16(out[0:2], 0x0101)
			binary.BigEndian.PutUint16(out[2:4], 12)
			copy(out[4:20], buf[4:20])
			binary.BigEndian.PutUint16(out[20:22], 0x0020)
			binary.BigEndian.PutUint16(out[22:24], 8)
			out[25] = 1
			binary.BigEndian.PutUint16(out[26:28], m.Port()^0x2112)
			ip := m.Addr().As4()
			for i := range ip {
				out[28+i] = ip[i] ^ out[4+i]
			}
			c.WriteToUDPAddrPort(out, from)
		}
	}()
	return c.LocalAddr().String()
}

func TestClassifyNAT(t *testing.T) {
	ap := netip.MustParseAddrPort
	local := netip.MustParseAddr("192.168.1.20")
	cases := []struct {
		name   string
		mapped []netip.AddrPort
		want   string
	}{
		{"nothing answered", nil, "unknown"},
		{"public address on the machine", []netip.AddrPort{ap("192.168.1.20:47816")}, "open"},
		{"same mapping from both servers", []netip.AddrPort{ap("203.0.113.9:6000"), ap("203.0.113.9:6000")}, "easy"},
		{"one server only", []netip.AddrPort{ap("203.0.113.9:6000")}, "unknown"},
		{"a new port per destination", []netip.AddrPort{ap("203.0.113.9:6000"), ap("203.0.113.9:6001")}, "hard"},
	}
	for _, c := range cases {
		if got := ClassifyNAT(local, c.mapped); got != c.want {
			t.Errorf("%s: got %q, want %q", c.name, got, c.want)
		}
	}
}

func TestInjectCandidatesAddsParsableLinesBeforeTheEnd(t *testing.T) {
	sdp := "v=0\r\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\n" +
		"a=candidate:1 1 udp 2130706431 192.168.1.20 47816 typ host\r\na=end-of-candidates\r\n" +
		"m=video 9 UDP/TLS/RTP/SAVPF 96\r\na=mid:1\r\n"
	extras := []Extra{
		{Proto: "udp", Addr: netip.MustParseAddrPort("203.0.113.9:6000"), Base: netip.MustParseAddrPort("192.168.1.20:47816")},
		{Proto: "tcp", Addr: netip.MustParseAddrPort("203.0.113.9:6001"), Base: netip.MustParseAddrPort("192.168.1.20:47816")},
	}
	out := injectCandidates(sdp, extras)
	var lines []string
	for _, l := range strings.Split(out, "\r\n") {
		if strings.HasPrefix(l, "a=candidate:") && strings.Contains(l, "203.0.113.9") {
			lines = append(lines, l)
			c, err := ice.UnmarshalCandidate(strings.TrimPrefix(l, "a="))
			if err != nil {
				t.Fatalf("not a candidate Pion can read: %q: %v", l, err)
			}
			if c.Address() != "203.0.113.9" {
				t.Fatalf("wrong address in %q", l)
			}
		}
	}
	if len(lines) != 2 || !strings.Contains(lines[0], " udp ") || !strings.Contains(lines[0], "typ srflx raddr 192.168.1.20 rport 47816") {
		t.Fatalf("udp line wrong: %v", lines)
	}
	if !strings.Contains(lines[1], " tcp ") || !strings.Contains(lines[1], "tcptype passive") {
		t.Fatalf("tcp line wrong: %v", lines)
	}
	if strings.Index(out, lines[1]) > strings.Index(out, "a=end-of-candidates") {
		t.Fatal("candidates must come before a=end-of-candidates")
	}
	if strings.Count(out, "203.0.113.9") != 2 {
		t.Fatal("only the section that carries candidates gets the extra ones")
	}
	if injectCandidates(sdp, nil) != sdp {
		t.Fatal("nothing to add must leave the sdp alone")
	}
	if again := injectCandidates(out, extras); again != out {
		t.Fatal("adding the same candidates twice must not duplicate them")
	}
}

func TestSTUNProbeSharesTheMuxSocket(t *testing.T) {
	n, err := OpenNet(freePort(t), true)
	if err != nil {
		t.Fatal(err)
	}
	defer n.Close()
	same := func(netip.AddrPort) netip.AddrPort { return netip.MustParseAddrPort("203.0.113.9:6000") }
	a, b := fakeSTUN(t, same), fakeSTUN(t, same)
	mapped := n.ProbeSTUN(context.Background(), []string{"stun:" + a, "stun:" + b, "stun:127.0.0.1:1"}, 400*time.Millisecond)
	if len(mapped) != 2 || mapped[0] != mapped[1] || mapped[0].String() != "203.0.113.9:6000" {
		t.Fatalf("mapped = %v", mapped)
	}
	// each server saw the request come from the mux's own port: that is the mapping we learn
	seen := make(chan netip.AddrPort, 1)
	c := fakeSTUN(t, func(from netip.AddrPort) netip.AddrPort { seen <- from; return from })
	if got := n.ProbeSTUN(context.Background(), []string{"stun:" + c}, 400*time.Millisecond); len(got) != 1 || int(got[0].Port()) != n.Port {
		t.Fatalf("probe did not use the fixed port %d: %v", n.Port, got)
	}
	<-seen
}

// With the fixed sockets every host candidate uses the one port, a TCP passive candidate is
// offered, the extra public candidates ride in the answer, and the link still comes up.
func TestFixedPortAnswerAndConnect(t *testing.T) {
	port := freePort(t)
	n, err := OpenNet(port, true)
	if err != nil {
		t.Fatal(err)
	}
	defer n.Close()
	n.SetExtra("map-udp", &Extra{Proto: "udp", Addr: netip.MustParseAddrPort("203.0.113.9:6000"),
		Base: netip.AddrPortFrom(netip.MustParseAddr("192.168.1.20"), uint16(port))})
	m := New(Config{})
	m.SetNet(n)
	defer m.CloseAll()
	o := newOfferer(t)
	ans, err := m.Answer(context.Background(), "s1", "peer1", o.sdp, Want{Data: true})
	if err != nil {
		t.Fatal(err)
	}
	hostUDP, tcpPassive := 0, 0
	for _, l := range strings.Split(ans, "\r\n") {
		if !strings.HasPrefix(l, "a=candidate:") {
			continue
		}
		f := strings.Fields(l)
		if f[2] == "udp" && f[7] == "host" {
			hostUDP++
			if f[5] != fmt.Sprint(port) {
				t.Fatalf("host candidate off the fixed port: %s", l)
			}
		}
		if f[2] == "tcp" && strings.Contains(l, "tcptype passive") && f[5] == fmt.Sprint(port) {
			tcpPassive++
		}
	}
	if hostUDP == 0 || tcpPassive == 0 {
		t.Fatalf("want udp host and tcp passive candidates on port %d:\n%s", port, ans)
	}
	if !strings.Contains(ans, "203.0.113.9 6000 typ srflx") {
		t.Fatalf("the mapped candidate is missing:\n%s", ans)
	}
	o.accept(t, ans)
	if o.pc.ICEConnectionState() == webrtc.ICEConnectionStateFailed {
		t.Fatal("ice failed")
	}
	// a second phone shares the same port
	o2 := newOfferer(t)
	ans2, err := m.Answer(context.Background(), "s2", "peer2", o2.sdp, Want{Data: true})
	if err != nil {
		t.Fatal(err)
	}
	o2.accept(t, ans2)
}

func TestOpenNetFailsCleanlyWhenThePortIsTaken(t *testing.T) {
	port := freePort(t)
	hold, err := net.ListenUDP("udp4", &net.UDPAddr{Port: port})
	if err != nil {
		t.Fatal(err)
	}
	defer hold.Close()
	if n, err := OpenNet(port, true); err == nil {
		n.Close()
		t.Fatal("want an error when the port is in use")
	}
}

func TestFailureReasonAndPair(t *testing.T) {
	if got := failureReason("v=0\r\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\n"); got != "no_remote_candidates" {
		t.Fatalf("got %q", got)
	}
	if got := failureReason("a=candidate:1 1 udp 1 10.0.0.2 5 typ host\r\n"); got != "checks_timed_out" {
		t.Fatalf("got %q", got)
	}
	m := New(Config{})
	defer m.CloseAll()
	states := make(chan State, 4)
	m.OnState(func(s State) { states <- s })
	connect(t, m, "s1")
	select {
	case s := <-states:
		if s.State != "connected" || s.Session != "s1" || !strings.HasPrefix(s.Pair, "udp") || !strings.Contains(s.Pair, "-") {
			t.Fatalf("state = %+v", s)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("no connected state")
	}
}

func TestErrorCodes(t *testing.T) {
	if ErrorCode(ErrNoRoute) != "no_route" || ErrorCode(ErrUnknownCamera) != "unknown_camera" ||
		ErrorCode(fmt.Errorf("x: %w", ErrNoRoute)) != "no_route" || ErrorCode(fmt.Errorf("other")) != "unsupported" {
		t.Fatal("error codes")
	}
}
