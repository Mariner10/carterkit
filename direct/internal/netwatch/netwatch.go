// Package netwatch keeps the sidecar's picture of the network it sits on: whether the fixed
// port is reachable from outside (a router mapping, or an easy NAT), whether there is IPv6, and
// what kind of NAT is in the way. It feeds the public candidates to the peer manager and
// reports changes to the hub as `net` frames.
package netwatch

import (
	"context"
	"fmt"
	"net"
	"net/netip"
	"reflect"
	"sync"
	"time"

	"github.com/Mariner10/carterkit/direct/internal/peer"
	"github.com/Mariner10/carterkit/direct/internal/portmap"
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
	Port    int
	TCP     bool
	IPv6    bool
	NAT     string            // "open", "easy", "hard" or "unknown", from STUN
	STUN    netip.AddrPort    // what STUN servers see for the fixed port, when they agree
	Mapping portmap.Mapping   // the router's UDP mapping, when there is one
	Tried   map[string]string // per method: "" worked, else why not
}

// Equal compares two reports.
func (r Report) Equal(o Report) bool { return reflect.DeepEqual(r, o) }

// usable says whether the router mapping makes the hub reachable from the internet.
func (r Report) usable() bool {
	return r.Mapping.Method != "" && IsPublic(r.Mapping.ExternalIP)
}

// Frame is the `net` IPC frame for the hub.
func (r Report) Frame() map[string]any {
	tried := map[string]string{}
	for k, v := range r.Tried {
		tried[k] = v
	}
	f := map[string]any{"op": "net", "udp_port": r.Port, "tcp": r.TCP, "ipv6": r.IPv6,
		"nat": r.NAT, "mapped": nil, "external": nil, "tried": tried}
	if f["nat"] == "" {
		f["nat"] = "unknown"
	}
	switch {
	case r.usable():
		f["mapped"] = r.Mapping.Method
		f["external"] = netip.AddrPortFrom(r.Mapping.ExternalIP, uint16(r.Mapping.ExternalPort)).String()
		f["nat"] = "open" // a forwarded port is as good as no NAT
	case r.Mapping.Method != "":
		tried[r.Mapping.Method] = fmt.Sprintf("double NAT: the router's own address %s is not public",
			r.Mapping.ExternalIP)
	}
	if f["external"] == nil && r.STUN.IsValid() && (r.NAT == "easy" || r.NAT == "open") {
		f["external"] = r.STUN.String()
	}
	return f
}

// Options for Watch.
type Options struct {
	STUN     []string      // stun: urls
	PortMap  bool          // ask the router for a mapping
	Interval time.Duration // STUN probe and keep-alive period (default 25 s)
	Map      portmap.Options
}

// Watch keeps n's public candidates current and calls onChange with every new Report. It
// returns when ctx ends, after removing its router mappings.
func Watch(ctx context.Context, n *peer.Net, opt Options, onChange func(Report)) {
	if opt.Interval <= 0 {
		opt.Interval = 25 * time.Second
	}
	var mu sync.Mutex
	cur := Report{Port: n.Port, TCP: n.HasTCP(), NAT: "unknown", Tried: map[string]string{}}
	var last *Report
	publish := func(edit func(*Report)) {
		mu.Lock()
		edit(&cur)
		snap := cur
		snap.Tried = map[string]string{}
		for k, v := range cur.Tried {
			snap.Tried[k] = v
		}
		changed := last == nil || !last.Equal(snap)
		if changed {
			last = &snap
		}
		mu.Unlock()
		if changed {
			onChange(snap)
		}
	}

	if opt.PortMap {
		tried := portmap.Probe(ctx, opt.Map)
		publish(func(r *Report) { r.Tried = tried })
		base := func() netip.AddrPort { return netip.AddrPortFrom(LocalIPv4(), uint16(n.Port)) }
		udp := portmap.Keep(ctx, "udp", n.Port, opt.Map, func(m portmap.Mapping) {
			if m.Method != "" && IsPublic(m.ExternalIP) {
				n.SetExtra("map-udp", &peer.Extra{Proto: "udp", Base: base(),
					Addr: netip.AddrPortFrom(m.ExternalIP, uint16(m.ExternalPort))})
			} else {
				n.SetExtra("map-udp", nil)
			}
			publish(func(r *Report) { r.Mapping = m })
		})
		defer udp.Close()
		if n.HasTCP() {
			tcp := portmap.Keep(ctx, "tcp", n.Port, opt.Map, func(m portmap.Mapping) {
				if m.Method != "" && IsPublic(m.ExternalIP) {
					n.SetExtra("map-tcp", &peer.Extra{Proto: "tcp", Base: base(),
						Addr: netip.AddrPortFrom(m.ExternalIP, uint16(m.ExternalPort))})
				} else {
					n.SetExtra("map-tcp", nil)
				}
			})
			defer tcp.Close()
		}
	}

	tick := time.NewTicker(opt.Interval)
	defer tick.Stop()
	for {
		mapped := n.ProbeSTUN(ctx, opt.STUN, 1500*time.Millisecond)
		local := LocalIPv4()
		nat := peer.ClassifyNAT(local, mapped)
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
		publish(func(r *Report) { r.NAT, r.STUN, r.IPv6 = nat, seen, v6 })
		select {
		case <-ctx.Done():
			return
		case <-tick.C:
		}
	}
}
