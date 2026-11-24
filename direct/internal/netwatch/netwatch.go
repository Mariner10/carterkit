// Package netwatch keeps the sidecar's picture of the network it sits on: whether there is
// IPv6, what kind of NAT is in the way and how the fixed port looks from outside. It only ever
// listens and asks STUN servers: it never asks a router to open or forward anything. It feeds
// the public candidate to the peer manager and reports changes to the hub as `net` frames.
package netwatch

import (
	"context"
	"net"
	"net/netip"
	"sync"
	"time"

	"github.com/Mariner10/carterkit/direct/internal/peer"
)

var cgnat = netip.MustParsePrefix("100.64.0.0/10")

// IsPublic says whether an address is reachable from the internet at large: not private,
// loopback, link-local, unspecified, carrier-grade NAT space or an IPv6 unique local address.
func IsPublic(a netip.Addr) bool {
	if !a.IsValid() {
		return false
	}
	a = a.Unmap()
	return a.IsGlobalUnicast() && !a.IsPrivate() && !a.IsLoopback() && !a.IsLinkLocalUnicast() &&
		!cgnat.Contains(a)
}

// GlobalIPv6 says whether this machine has a public IPv6 address on any interface.
func GlobalIPv6() bool {
	addrs, err := net.InterfaceAddrs()
	if err != nil {
		return false
	}
	for _, a := range addrs {
		if n, ok := a.(*net.IPNet); ok {
			if ip, ok := netip.AddrFromSlice(n.IP); ok && ip.Is6() && !ip.Is4In6() && IsPublic(ip) {
				return true
			}
		}
	}
	return false
}

// LocalIPv4 is the address this machine uses to reach the internet (no packet is sent).
func LocalIPv4() netip.Addr {
	c, err := net.Dial("udp4", "192.0.2.1:9")
	if err != nil {
		return netip.Addr{}
	}
	defer c.Close()
	if u, ok := c.LocalAddr().(*net.UDPAddr); ok {
		if a, ok := netip.AddrFromSlice(u.IP); ok {
			return a.Unmap()
		}
	}
	return netip.Addr{}
}

// Report is what the sidecar knows about the network.
type Report struct {
	Port int
	TCP  bool
	IPv6 bool
	NAT  string         // "open", "easy", "hard" or "unknown", from STUN
	STUN netip.AddrPort // what STUN servers see for the fixed port, when they agree
	// Mapping is how the NAT picks public ports ("same", "sequential", "random", "unknown");
	// Filtering is who it lets in ("open", "restricted", "unknown").
	Mapping, Filtering string
}

// Equal compares two reports.
func (r Report) Equal(o Report) bool { return r == o }

// Frame is the `net` IPC frame for the hub.
func (r Report) Frame() map[string]any {
	f := map[string]any{"op": "net", "udp_port": r.Port, "tcp": r.TCP, "ipv6": r.IPv6,
		"nat": r.NAT, "external": nil, "mapping": orUnknown(r.Mapping), "filtering": orUnknown(r.Filtering)}
	if f["nat"] == "" {
		f["nat"] = "unknown"
	}
	if r.STUN.IsValid() && (r.NAT == "easy" || r.NAT == "open") {
		f["external"] = r.STUN.String()
	}
	return f
}

func orUnknown(s string) string {
	if s == "" {
		return "unknown"
	}
	return s
}

// Options for Watch.
type Options struct {
	STUN     []string      // stun: urls
	Interval time.Duration // STUN probe and keep-alive period (default 25 s)
}

// Watch keeps n's public candidate current and calls onChange with every new Report. It
// returns when ctx ends.
func Watch(ctx context.Context, n *peer.Net, opt Options, onChange func(Report)) {
	if opt.Interval <= 0 {
		opt.Interval = 25 * time.Second
	}
	var mu sync.Mutex
	cur := Report{Port: n.Port, TCP: n.HasTCP(), NAT: "unknown"}
	var last *Report
	publish := func(edit func(*Report)) {
		mu.Lock()
		edit(&cur)
		snap := cur
		changed := last == nil || !last.Equal(snap)
		if changed {
			last = &snap
		}
		mu.Unlock()
		if changed {
			onChange(snap)
		}
	}

	tick := time.NewTicker(opt.Interval)
	defer tick.Stop()
	filtering := n.ProbeFiltering(ctx, opt.STUN, 1500*time.Millisecond)
	for {
		mapped := n.ProbeSTUN(ctx, opt.STUN, 1500*time.Millisecond)
		local := LocalIPv4()
		nat := peer.ClassifyNAT(local, mapped)
		pattern := peer.MappingPattern(mapped)
		n.SetNAT(pattern, opt.STUN) // lets the peer manager guess the next port on a sequential NAT
		var seen netip.AddrPort
		if (nat == "easy" || nat == "open") && len(mapped) > 0 {
			seen = mapped[0]
			// On an easy NAT the mapping holds for every peer: offer it as a candidate.
			n.SetExtra("stun", &peer.Extra{Proto: "udp", Addr: seen,
				Base: netip.AddrPortFrom(local, uint16(n.Port))})
		} else {
			n.SetExtra("stun", nil)
		}
		v6 := n.HasIPv6() && GlobalIPv6()
		publish(func(r *Report) {
			r.NAT, r.STUN, r.IPv6, r.Mapping, r.Filtering = nat, seen, v6, pattern, filtering
		})
		select {
		case <-ctx.Done():
			return
		case <-tick.C:
		}
	}
}
