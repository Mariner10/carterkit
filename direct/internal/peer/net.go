package peer

import (
	"context"
	"crypto/rand"
	"encoding/binary"
	"errors"
	"fmt"
	"net"
	"net/netip"
	"os"
	"strings"
	"sync"
	"time"

	"github.com/pion/ice/v4"
	"github.com/pion/transport/v5"
	"github.com/pion/transport/v5/stdnet"
	"github.com/pion/webrtc/v4"
)

// Net is the sidecar's fixed sockets: one UDP port (IPv4 and IPv6) and, when asked, one TCP
// port with the same number, shared by every session. One stable port keeps one NAT mapping
// alive for every phone, so what a STUN server saw of it stays true. It needs nothing from
// the router: the sidecar only listens and sends, and never asks for a port to be opened.
type Net struct {
	Port   int
	udp4   *tapConn
	udp6   net.PacketConn
	tcp    net.Listener
	udpMux ice.UDPMux
	tcpMux ice.TCPMux
	nw     transport.Net

	mu      sync.Mutex
	extras  map[string]Extra
	pattern string   // how this side's NAT picks ports, see MappingPattern
	stun    []string // servers to ask when predicting the next port
}

// Extra is a public address of the fixed port that Pion does not gather by itself: what STUN
// servers saw of the shared socket. It is added to every answer.
type Extra struct {
	Proto string         // "udp" or "tcp"
	Addr  netip.AddrPort // the public address and port
	Base  netip.AddrPort // the local address it maps to
}

// OpenNet binds the fixed port. UDP over IPv4 is required; IPv6 and TCP are used when they bind.
func OpenNet(port int, wantTCP bool) (*Net, error) {
	nw, err := stdnet.NewNet()
	if err != nil {
		return nil, err
	}
	return openNetOn(nw, port, wantTCP)
}

// openNetOn is OpenNet on a given network (the real one, or a virtual one in tests; a
// virtual network has no TCP).
func openNetOn(nw transport.Net, port int, wantTCP bool) (*Net, error) {
	c4, err := nw.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4zero, Port: port})
	if err != nil {
		return nil, fmt.Errorf("udp port %d: %w", port, err)
	}
	n := &Net{Port: c4.LocalAddr().(*net.UDPAddr).Port, extras: map[string]Extra{}, nw: nw}
	n.udp4 = &tapConn{PacketConn: guard(c4), waiting: map[[12]byte]chan netip.AddrPort{},
		raw: map[[12]byte]chan []byte{}}
	dual := &dualMux{v4: ice.NewUDPMuxDefault(ice.UDPMuxParams{UDPConn: n.udp4, Net: nw})}
	if c6, err := nw.ListenUDP("udp6", &net.UDPAddr{IP: net.IPv6unspecified, Port: n.Port}); err == nil {
		n.udp6 = guard(c6)
		dual.v6 = ice.NewUDPMuxDefault(ice.UDPMuxParams{UDPConn: n.udp6, Net: nw})
	}
	n.udpMux = dual
	if wantTCP {
		if l, err := net.Listen("tcp", fmt.Sprintf(":%d", n.Port)); err == nil {
			n.tcp = l
			n.tcpMux = webrtc.NewICETCPMux(nil, l, 8)
		}
	}
	return n, nil
}

// HasTCP says whether the TCP port is open; HasIPv6 whether the IPv6 UDP socket is.
func (n *Net) HasTCP() bool  { return n.tcpMux != nil }
func (n *Net) HasIPv6() bool { return n.udp6 != nil }

// Close releases the sockets.
func (n *Net) Close() {
	_ = n.udpMux.Close()
	if n.tcpMux != nil {
		_ = n.tcpMux.Close()
	}
	if n.tcp != nil {
		_ = n.tcp.Close()
	}
}

func (n *Net) apply(se *webrtc.SettingEngine) {
	se.SetICEUDPMux(n.udpMux)
	types := []webrtc.NetworkType{webrtc.NetworkTypeUDP4, webrtc.NetworkTypeUDP6}
	if n.tcpMux != nil {
		se.SetICETCPMux(n.tcpMux)
		types = append(types, webrtc.NetworkTypeTCP4, webrtc.NetworkTypeTCP6)
	}
	se.SetNetworkTypes(types)
	// A phone simulator on the hub's own machine: offer 127.0.0.1 too, the one address a firewall or
	// network filter on that machine leaves alone.
	if os.Getenv("CARTERKIT_DIRECT_LOOPBACK") == "1" {
		se.SetIncludeLoopbackCandidate(true)
	}
}

// SetExtra sets (or with nil removes) the public candidate known under key.
func (n *Net) SetExtra(key string, e *Extra) {
	n.mu.Lock()
	defer n.mu.Unlock()
	if e == nil || !e.Addr.IsValid() {
		delete(n.extras, key)
		return
	}
	n.extras[key] = *e
}

// Extras returns the public candidates, in a stable order.
func (n *Net) Extras() []Extra {
	n.mu.Lock()
	defer n.mu.Unlock()
	keys := make([]string, 0, len(n.extras))
	for k := range n.extras {
		keys = append(keys, k)
	}
	for i := 1; i < len(keys); i++ { // tiny insertion sort: no import for three keys
		for j := i; j > 0 && keys[j] < keys[j-1]; j-- {
			keys[j], keys[j-1] = keys[j-1], keys[j]
		}
	}
	out := make([]Extra, 0, len(keys))
	for _, k := range keys {
		out = append(out, n.extras[k])
	}
	return out
}

// candidateLine writes one extra as an ICE candidate attribute (without "a=").
func candidateLine(i int, e Extra) string {
	// priority = type preference << 24 | local preference << 8 | (256 - component)
	if e.Proto == "tcp" {
		prio := 90<<24 | (30000-i)<<8 | 255
		return fmt.Sprintf("candidate:%d 1 tcp %d %s %d typ srflx raddr %s rport %d tcptype passive",
			9100+i, prio, e.Addr.Addr(), e.Addr.Port(), e.Base.Addr(), e.Base.Port())
	}
	prio := 100<<24 | (65000-i)<<8 | 255
	return fmt.Sprintf("candidate:%d 1 udp %d %s %d typ srflx raddr %s rport %d",
		9000+i, prio, e.Addr.Addr(), e.Addr.Port(), e.Base.Addr(), e.Base.Port())
}

// injectCandidates adds the extras to every media section that already carries candidates,
// before its a=end-of-candidates. Lines already present are not added twice.
func injectCandidates(sdp string, extras []Extra) string {
	if len(extras) == 0 {
		return sdp
	}
	parts := strings.Split(sdp, "\r\nm=")
	for pi, p := range parts {
		if !strings.Contains(p, "a=candidate:") {
			continue
		}
		var add []string
		for i, e := range extras {
			needle := fmt.Sprintf(" %s %d typ srflx", e.Addr.Addr(), e.Addr.Port())
			if !strings.Contains(p, needle) {
				add = append(add, "a="+candidateLine(i, e))
			}
		}
		if len(add) == 0 {
			continue
		}
		block := strings.Join(add, "\r\n")
		if at := strings.Index(p, "a=end-of-candidates"); at >= 0 {
			p = p[:at] + block + "\r\n" + p[at:]
		} else {
			p = strings.TrimRight(p, "\r\n") + "\r\n" + block + "\r\n"
		}
		parts[pi] = p
	}
	return strings.Join(parts, "\r\nm=")
}

// ClassifyNAT names the hub's NAT from what STUN servers saw of the fixed port: "open" (the
// machine has the public address itself), "easy" (the same mapping towards every server, so a
// phone can reach it once the hub has sent to the phone), "hard" (a new mapping per
// destination: only a forwarded port or IPv6 helps) or "unknown".
func ClassifyNAT(local netip.Addr, mapped []netip.AddrPort) string {
	if len(mapped) == 0 {
		return "unknown"
	}
	if mapped[0].Addr() == local {
		return "open"
	}
	if len(mapped) < 2 {
		return "unknown"
	}
	for _, m := range mapped[1:] {
		if m != mapped[0] {
			return "hard"
		}
	}
	return "easy"
}

// tapConn lets the sidecar send its own STUN binding requests from the mux's socket: replies
// to those requests are taken out of the stream, everything else goes to the mux.
type tapConn struct {
	net.PacketConn
	mu      sync.Mutex
	waiting map[[12]byte]chan netip.AddrPort
	raw     map[[12]byte]chan []byte // requests whose whole answer is wanted
}

func (t *tapConn) ReadFrom(p []byte) (int, net.Addr, error) {
	for {
		n, addr, err := t.PacketConn.ReadFrom(p)
		if err != nil || !t.take(p[:n]) {
			return n, addr, err
		}
	}
}

// take consumes a binding success response to one of our own requests.
func (t *tapConn) take(b []byte) bool {
	if len(b) < 20 || binary.BigEndian.Uint16(b[0:2]) != 0x0101 {
		return false
	}
	var id [12]byte
	copy(id[:], b[8:20])
	t.mu.Lock()
	ch := t.waiting[id]
	delete(t.waiting, id)
	rawCh := t.raw[id]
	delete(t.raw, id)
	t.mu.Unlock()
	if rawCh != nil {
		rawCh <- append([]byte(nil), b...)
		return true
	}
	if ch == nil {
		return false
	}
	if ap, ok := xorMapped(b); ok {
		ch <- ap
	}
	close(ch)
	return true
}

// xorMapped reads the IPv4 XOR-MAPPED-ADDRESS of a STUN message.
func xorMapped(b []byte) (netip.AddrPort, bool) {
	end := 20 + int(binary.BigEndian.Uint16(b[2:4]))
	if end > len(b) {
		end = len(b)
	}
	for at := 20; at+4 <= end; {
		typ, l := binary.BigEndian.Uint16(b[at:at+2]), int(binary.BigEndian.Uint16(b[at+2:at+4]))
		v := at + 4
		if v+l > end {
			break
		}
		if typ == 0x0020 && l >= 8 && b[v+1] == 1 {
			port := binary.BigEndian.Uint16(b[v+2:v+4]) ^ 0x2112
			var ip [4]byte
			for i := range ip {
				ip[i] = b[v+4+i] ^ b[4+i]
			}
			return netip.AddrPortFrom(netip.AddrFrom4(ip), port), true
		}
		at = v + (l+3)&^3
	}
	return netip.AddrPort{}, false
}

// ProbeSTUN asks each server (urls like "stun:host:port") what address it sees for the fixed
// UDP port, and returns the answers that came back within the timeout, in server order. It
// also keeps the NAT's mapping for the port alive when called now and then.
func (n *Net) ProbeSTUN(ctx context.Context, urls []string, timeout time.Duration) []netip.AddrPort {
	type pending struct {
		ch chan netip.AddrPort
	}
	var asked []pending
	for _, u := range urls {
		host := strings.TrimPrefix(strings.TrimPrefix(u, "stun:"), "//")
		if i := strings.Index(host, "?"); i >= 0 {
			host = host[:i]
		}
		ua, err := net.ResolveUDPAddr("udp4", host)
		if err != nil {
			continue
		}
		req := make([]byte, 20)
		binary.BigEndian.PutUint16(req[0:2], 0x0001)
		binary.BigEndian.PutUint32(req[4:8], 0x2112A442)
		_, _ = rand.Read(req[8:20])
		var id [12]byte
		copy(id[:], req[8:20])
		ch := make(chan netip.AddrPort, 1)
		n.udp4.mu.Lock()
		n.udp4.waiting[id] = ch
		n.udp4.mu.Unlock()
		if _, err := n.udp4.PacketConn.WriteTo(req, ua); err != nil {
			n.udp4.mu.Lock()
			delete(n.udp4.waiting, id)
			n.udp4.mu.Unlock()
			continue
		}
		asked = append(asked, pending{ch})
		defer func() { // a request nobody answered must not stay in the table
			n.udp4.mu.Lock()
			delete(n.udp4.waiting, id)
			n.udp4.mu.Unlock()
		}()
	}
	timer := time.NewTimer(timeout)
	defer timer.Stop()
	var out []netip.AddrPort
	for _, p := range asked {
		select {
		case ap, ok := <-p.ch:
			if ok {
				out = append(out, ap)
			}
		case <-timer.C:
			return out
		case <-ctx.Done():
			return out
		}
	}
	return out
}

// dualMux serves IPv4 addresses from the IPv4 socket and IPv6 addresses from the IPv6 one.
// (Pion's own multi mux maps addresses to sockets once, at start, and lets a wildcard IPv6
// socket claim the IPv4 addresses too.) Addresses are listed fresh on every call, so the hub
// follows a change of network.
type dualMux struct {
	v4, v6 ice.UDPMux
}

func isV4(a net.Addr) bool {
	u, ok := a.(*net.UDPAddr)
	return ok && u.IP.To4() != nil
}

func (d *dualMux) GetConn(ufrag string, addr net.Addr) (net.PacketConn, error) {
	if isV4(addr) || d.v6 == nil {
		return d.v4.GetConn(ufrag, addr)
	}
	return d.v6.GetConn(ufrag, addr)
}

func (d *dualMux) RemoveConnByUfrag(ufrag string) {
	d.v4.RemoveConnByUfrag(ufrag)
	if d.v6 != nil {
		d.v6.RemoveConnByUfrag(ufrag)
	}
}

func (d *dualMux) GetListenAddresses() []net.Addr {
	var out []net.Addr
	for _, a := range d.v4.GetListenAddresses() {
		if isV4(a) {
			out = append(out, a)
		}
	}
	if d.v6 != nil {
		for _, a := range d.v6.GetListenAddresses() {
			if !isV4(a) {
				out = append(out, a)
			}
		}
	}
	return out
}

func (d *dualMux) Close() error {
	err := d.v4.Close()
	if d.v6 != nil {
		if e := d.v6.Close(); err == nil {
			err = e
		}
	}
	return err
}

// sendGuard is how long one send on a fixed socket may take. A UDP send returns at once on a
// healthy socket; it is only ever slow when the system parks it.
const sendGuard = 50 * time.Millisecond

// heldPause is how long an address whose send just parked is skipped before it is tried again.
const heldPause = time.Second

// guardConn bounds every send on a fixed socket. Pion sends all of a session's ICE checks
// from one loop, and that loop also serves the answer to an offer: a send that parks (macOS
// does this on the IPv6 socket for some destinations: the write waits for a socket that never
// turns writable) stopped the loop, and the hub never answered any phone. A packet that
// cannot go out in time is dropped, as any network may drop it; ICE sends the next one.
type guardConn struct {
	net.PacketConn
	mu   sync.Mutex
	held map[string]time.Time // address -> skip its sends until then
}

func guard(c net.PacketConn) net.PacketConn {
	return &guardConn{PacketConn: c, held: map[string]time.Time{}}
}

// WriteTo sends within sendGuard or drops the packet. An address whose send just parked is skipped
// for heldPause: each parked send costs the loop its 50 ms, and with many checks going to held
// addresses the pair that does work took up to 10 s to connect. Other addresses are not touched.
func (g *guardConn) WriteTo(p []byte, addr net.Addr) (int, error) {
	key := addr.String()
	now := time.Now()
	g.mu.Lock()
	until, skip := g.held[key]
	if skip && now.After(until) {
		delete(g.held, key)
		skip = false
	}
	g.mu.Unlock()
	if skip {
		return len(p), nil
	}
	_ = g.PacketConn.SetWriteDeadline(now.Add(sendGuard))
	n, err := g.PacketConn.WriteTo(p, addr)
	var ne net.Error
	if err != nil && errors.As(err, &ne) && ne.Timeout() {
		g.mu.Lock()
		if len(g.held) >= 256 { // bounded: forget rather than grow
			g.held = map[string]time.Time{}
		}
		g.held[key] = time.Now().Add(heldPause)
		g.mu.Unlock()
		return len(p), nil
	}
	return n, err
}
