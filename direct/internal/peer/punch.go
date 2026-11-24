package peer

import (
	"context"
	"crypto/rand"
	"encoding/binary"
	"net"
	"net/netip"
	"strings"
	"time"
)

// Getting through a hard NAT without a relay and without asking any router for anything.
//
// A hard NAT gives a new public port for every destination, so the port a STUN server saw is
// not the port the other side must reach. Many such NATs hand out ports in sequence, though,
// and then the next port can be guessed:
//
//   - The phone is behind one, the hub is not: the hub sends a small packet from its one port
//     to the ports just after the one the phone's STUN server saw. That opens the hub's own
//     NAT for them, so the phone's check, arriving from one of those ports, gets in.
//   - The hub is behind one: the hub asks a STUN server what its port looks like right now and
//     offers the next few ports as candidates. Its first packet to the phone takes one of them.
//
// Both are bounded (MaxPunchTargets packets a round, a few rounds, a few seconds) and send
// only to the phone's own public address. A NAT that picks ports at random is not helped.

// MaxPunchTargets caps the packets of one round, and so the entries added to the hub's own NAT.
const MaxPunchTargets = 256

const (
	punchAhead   = 64 // ports after the one the phone's STUN server saw
	punchBehind  = 8
	predictAhead = 24 // candidates offered after the hub's own latest port
)

var punchRounds = []time.Duration{0, 300 * time.Millisecond, time.Second, 2 * time.Second, 4 * time.Second}

func isPublic4(a netip.Addr) bool {
	a = a.Unmap()
	return a.Is4() && a.IsGlobalUnicast() && !a.IsPrivate() && !a.IsLoopback() && !a.IsLinkLocalUnicast() &&
		!netip.MustParsePrefix("100.64.0.0/10").Contains(a)
}

// phonePublicCandidates returns the public IPv4 addresses a STUN server saw for the phone,
// from the offer's UDP srflx candidates.
func phonePublicCandidates(offerSDP string) []netip.AddrPort {
	var out []netip.AddrPort
	seen := map[netip.AddrPort]bool{}
	for _, line := range strings.Split(offerSDP, "\n") {
		line = strings.TrimSpace(line)
		if !strings.HasPrefix(line, "a=candidate:") {
			continue
		}
		f := strings.Fields(line)
		if len(f) < 8 || !strings.EqualFold(f[2], "udp") || f[6] != "typ" || f[7] != "srflx" {
			continue
		}
		ap, err := netip.ParseAddrPort(net.JoinHostPort(f[4], f[5]))
		if err != nil || !isPublic4(ap.Addr()) || seen[ap] {
			continue
		}
		seen[ap] = true
		out = append(out, ap)
	}
	return out
}

// punchTargets lists the ports to send to: for each address the next `ahead` ports, nearest
// first, then the `behind` ports before it. At most MaxPunchTargets in all.
func punchTargets(bases []netip.AddrPort, ahead, behind int) []netip.AddrPort {
	var out []netip.AddrPort
	add := func(a netip.Addr, port int) bool {
		if port < 1024 || port > 65535 {
			return true
		}
		out = append(out, netip.AddrPortFrom(a, uint16(port)))
		return len(out) < MaxPunchTargets
	}
	for _, b := range bases {
		for i := 1; i <= ahead; i++ {
			if !add(b.Addr(), int(b.Port())+i) {
				return out
			}
		}
		for i := 1; i <= behind; i++ {
			if !add(b.Addr(), int(b.Port())-i) {
				return out
			}
		}
	}
	return out
}

// MappingPattern says how a NAT picked the public ports seen by different STUN servers, asked
// one after another from one socket: "same" (one port for everyone: an easy NAT), "sequential"
// (a new port each time, a few apart: the next one can be guessed), "random", or "unknown".
func MappingPattern(mapped []netip.AddrPort) string {
	if len(mapped) < 2 {
		return "unknown"
	}
	same, seq := true, true
	for i := 1; i < len(mapped); i++ {
		if mapped[i] != mapped[0] {
			same = false
		}
		d := int(mapped[i].Port()) - int(mapped[i-1].Port())
		if mapped[i].Addr() != mapped[i-1].Addr() || d < 1 || d > 16 {
			seq = false
		}
	}
	switch {
	case same:
		return "same"
	case seq:
		return "sequential"
	}
	return "random"
}

// predicted lists the next count ports after last as candidates for the hub's public address.
func predicted(last, local netip.AddrPort, count int) []Extra {
	var out []Extra
	for i := 1; i <= count; i++ {
		port := int(last.Port()) + i
		if port > 65535 {
			break
		}
		out = append(out, Extra{Proto: "udp", Addr: netip.AddrPortFrom(last.Addr(), uint16(port)), Base: local})
	}
	return out
}

// SetNAT records what the watcher learned about the hub's own NAT ("same", "sequential",
// "random" or "unknown") and which STUN servers to ask again when an answer is built. The
// pattern "off" turns prediction and probing off (tests measure the difference with it).
func (n *Net) SetNAT(pattern string, stun []string) {
	n.mu.Lock()
	n.pattern, n.stun = pattern, append([]string(nil), stun...)
	n.mu.Unlock()
}

func (n *Net) natPattern() (string, []string) {
	n.mu.Lock()
	defer n.mu.Unlock()
	return n.pattern, n.stun
}

// localBase is the fixed port on this machine's outbound address.
func (n *Net) localBase() netip.AddrPort {
	var ip netip.Addr
	if ifs, err := n.nw.Interfaces(); err == nil {
		for _, ifc := range ifs {
			addrs, _ := ifc.Addrs()
			for _, a := range addrs {
				if ipn, ok := a.(*net.IPNet); ok {
					if v, ok := netip.AddrFromSlice(ipn.IP.To4()); ok && !v.IsLoopback() && !ip.IsValid() {
						ip = v
					}
				}
			}
		}
	}
	if !ip.IsValid() {
		ip = netip.IPv4Unspecified()
	}
	return netip.AddrPortFrom(ip, uint16(n.Port))
}

// predict returns candidates for the ports a sequential NAT will give the hub next: it asks a
// STUN server what the port is right now and offers the ones that follow.
func (n *Net) predict(ctx context.Context) []Extra {
	pattern, stun := n.natPattern()
	if pattern != "sequential" || len(stun) == 0 {
		return nil
	}
	seen := n.ProbeSTUN(ctx, stun, 400*time.Millisecond)
	if len(seen) == 0 {
		return nil
	}
	last := seen[0]
	for _, s := range seen[1:] {
		if s.Addr() == last.Addr() && s.Port() > last.Port() {
			last = s
		}
	}
	return predicted(last, n.localBase(), predictAhead)
}

// punch sends a STUN binding indication (a packet every STUN and ICE stack ignores) from the
// fixed port to each target. All it does is open this side's NAT for them.
func (n *Net) punch(targets []netip.AddrPort) {
	pkt := make([]byte, 20)
	binary.BigEndian.PutUint16(pkt[0:2], 0x0011) // binding indication
	binary.BigEndian.PutUint32(pkt[4:8], 0x2112A442)
	for i, t := range targets {
		pkt[19] = byte(i)
		_, _ = n.udp4.PacketConn.WriteTo(pkt, net.UDPAddrFromAddrPort(t))
	}
}

// punchFor opens the hub's NAT for a phone behind a sequential hard NAT, in a few rounds,
// until done is closed. It does nothing when the hub's own NAT is hard: there every packet
// would use up one of the ports the hub is trying to predict.
func (n *Net) punchFor(offerSDP string, done <-chan struct{}) {
	if pattern, _ := n.natPattern(); pattern == "sequential" || pattern == "random" || pattern == "off" {
		return
	}
	targets := punchTargets(phonePublicCandidates(offerSDP), punchAhead, punchBehind)
	if len(targets) == 0 {
		return
	}
	start := time.Now()
	for _, at := range punchRounds {
		wait := time.NewTimer(time.Until(start.Add(at)))
		select {
		case <-done:
			wait.Stop()
			return
		case <-wait.C:
		}
		n.punch(targets)
	}
}

// ProbeFiltering asks whether this side's NAT lets in a packet from an address the fixed port
// has never sent to (RFC 5780: the STUN server is asked to answer from its other address).
// "open": such a packet arrived, so anyone can reach the port once it has a mapping.
// "restricted": the server can run the test and its answer did not arrive. "unknown": no
// server here can run the test (most public STUN servers cannot); nothing is guessed.
func (n *Net) ProbeFiltering(ctx context.Context, urls []string, timeout time.Duration) string {
	result := "unknown"
	for _, u := range urls {
		ua := stunAddr(u)
		if ua == nil {
			continue
		}
		plain := n.stunAsk(ctx, ua, nil, timeout)
		if plain == nil || !hasAttr(plain, 0x802c) && !hasAttr(plain, 0x0005) {
			continue // no answer, or a server without a second address
		}
		change := []byte{0x00, 0x03, 0x00, 0x04, 0x00, 0x00, 0x00, 0x06} // CHANGE-REQUEST: address and port
		if n.stunAsk(ctx, ua, change, timeout) != nil {
			return "open"
		}
		result = "restricted"
	}
	return result
}

func stunAddr(u string) *net.UDPAddr {
	host := strings.TrimPrefix(strings.TrimPrefix(u, "stun:"), "//")
	if i := strings.Index(host, "?"); i >= 0 {
		host = host[:i]
	}
	ua, err := net.ResolveUDPAddr("udp4", host)
	if err != nil {
		return nil
	}
	return ua
}

// hasAttr says whether a STUN message carries the attribute typ.
func hasAttr(b []byte, typ uint16) bool {
	end := 20 + int(binary.BigEndian.Uint16(b[2:4]))
	if end > len(b) {
		end = len(b)
	}
	for at := 20; at+4 <= end; {
		l := int(binary.BigEndian.Uint16(b[at+2 : at+4]))
		if binary.BigEndian.Uint16(b[at:at+2]) == typ {
			return true
		}
		at += 4 + (l+3)&^3
	}
	return false
}

// stunAsk sends one binding request (with extra attributes) from the fixed port and returns
// the raw answer, or nil.
func (n *Net) stunAsk(ctx context.Context, to *net.UDPAddr, attrs []byte, timeout time.Duration) []byte {
	req := make([]byte, 20, 20+len(attrs))
	binary.BigEndian.PutUint16(req[0:2], 0x0001)
	binary.BigEndian.PutUint16(req[2:4], uint16(len(attrs)))
	binary.BigEndian.PutUint32(req[4:8], 0x2112A442)
	_, _ = rand.Read(req[8:20])
	req = append(req, attrs...)
	var id [12]byte
	copy(id[:], req[8:20])
	ch := make(chan []byte, 1)
	n.udp4.mu.Lock()
	n.udp4.raw[id] = ch
	n.udp4.mu.Unlock()
	defer func() {
		n.udp4.mu.Lock()
		delete(n.udp4.raw, id)
		n.udp4.mu.Unlock()
	}()
	if _, err := n.udp4.PacketConn.WriteTo(req, to); err != nil {
		return nil
	}
	timer := time.NewTimer(timeout)
	defer timer.Stop()
	select {
	case b := <-ch:
		return b
	case <-timer.C:
	case <-ctx.Done():
	}
	return nil
}
