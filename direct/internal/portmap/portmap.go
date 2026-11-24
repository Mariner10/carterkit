// Package portmap asks a home router to forward a port to this machine.
// It tries NAT-PMP (RFC 6886), then PCP (RFC 6887), then UPnP IGD, using
// only the standard library.
package portmap

import (
	"context"
	"errors"
	"fmt"
	"net"
	"net/netip"
	"time"
)

// Protocol is the transport of a mapping: "udp" or "tcp".
type Protocol string

// The two transports a router can forward.
const (
	UDP Protocol = "udp"
	TCP Protocol = "tcp"
)

// Mapping describes a port forward granted by the router.
type Mapping struct {
	Method       string        // "natpmp", "pcp" or "upnp"
	Protocol     Protocol      // transport of the forward
	InternalPort int           // port on this machine
	ExternalIP   netip.Addr    // the router's public address as it reports it
	ExternalPort int           // port on the router's public side
	Lifetime     time.Duration // granted lifetime (UPnP: the requested one)

	nonce [12]byte // PCP mapping nonce, needed to renew or delete the mapping
}

// Options tunes Map, Unmap, Probe and Keep. Zero values mean defaults.
type Options struct {
	Gateway     netip.Addr    // router address for NAT-PMP/PCP; zero = DefaultGateway()
	NATPMPPort  int           // default 5351
	PCPPort     int           // default 5351
	SSDPAddr    string        // default "239.255.255.250:1900"
	LocalIP     netip.Addr    // this machine's LAN address; zero = the local address used to reach the router
	Lifetime    time.Duration // requested lifetime, default 2h
	Timeout     time.Duration // per protocol attempt, default 1500ms
	Description string        // UPnP mapping description, default "carterkit direct"
	Methods     []string      // order to try, default natpmp, pcp, upnp
}

var errNoReply = errors.New("no reply")

// refusedError is a result code a router answered with.
type refusedError struct {
	code int
	text string
}

func (e *refusedError) Error() string {
	if e.text == "" {
		return fmt.Sprintf("refused: %d", e.code)
	}
	return fmt.Sprintf("refused: %d %s", e.code, e.text)
}

// defaults fills in every unset option. Gateway stays invalid when it
// cannot be found; NAT-PMP and PCP then report that.
func (o Options) defaults() Options {
	if !o.Gateway.IsValid() {
		o.Gateway, _ = DefaultGateway()
	}
	if o.NATPMPPort == 0 {
		o.NATPMPPort = 5351
	}
	if o.PCPPort == 0 {
		o.PCPPort = 5351
	}
	if o.SSDPAddr == "" {
		o.SSDPAddr = "239.255.255.250:1900"
	}
	if o.Lifetime <= 0 {
		o.Lifetime = 2 * time.Hour
	}
	if o.Timeout <= 0 {
		o.Timeout = 1500 * time.Millisecond
	}
	if o.Description == "" {
		o.Description = "carterkit direct"
	}
	if len(o.Methods) == 0 {
		o.Methods = []string{"natpmp", "pcp", "upnp"}
	}
	return o
}

// gateway returns the router's address and port for NAT-PMP or PCP.
func (o Options) gateway(port int) (netip.AddrPort, error) {
	if !o.Gateway.IsValid() {
		return netip.AddrPort{}, errors.New("no gateway address")
	}
	return netip.AddrPortFrom(o.Gateway.Unmap(), uint16(port)), nil
}

// localIPToward returns the local address the kernel would use to reach
// dst. It opens a UDP socket but sends nothing.
func localIPToward(dst netip.Addr) (netip.Addr, error) {
	c, err := net.DialUDP("udp4", nil, net.UDPAddrFromAddrPort(netip.AddrPortFrom(dst, 9)))
	if err != nil {
		return netip.Addr{}, err
	}
	defer c.Close()
	return c.LocalAddr().(*net.UDPAddr).AddrPort().Addr().Unmap(), nil
}

// exchange sends req to the router and returns the first reply that match
// accepts. It retransmits after 250ms, doubling, until timeout. Unless
// anySource is set, only replies from the address req was sent to count.
func exchange(ctx context.Context, to netip.AddrPort, timeout time.Duration, req []byte, anySource bool, match func([]byte) bool) ([]byte, error) {
	conn, err := net.ListenUDP("udp4", nil)
	if err != nil {
		return nil, err
	}
	defer conn.Close()
	stop := context.AfterFunc(ctx, func() { conn.SetReadDeadline(time.Now()) })
	defer stop()

	end := time.Now().Add(timeout)
	wait := 250 * time.Millisecond
	buf := make([]byte, 2048)
	for {
		if _, err := conn.WriteToUDPAddrPort(req, to); err != nil {
			return nil, err
		}
		next := time.Now().Add(wait)
		if next.After(end) {
			next = end
		}
		wait *= 2
		conn.SetReadDeadline(next)
		for {
			if err := ctx.Err(); err != nil {
				return nil, err
			}
			n, from, err := conn.ReadFromUDPAddrPort(buf)
			if err != nil {
				break
			}
			from = netip.AddrPortFrom(from.Addr().Unmap(), from.Port())
			if (anySource || from == to) && match(buf[:n]) {
				return append([]byte(nil), buf[:n]...), nil
			}
		}
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		if !time.Now().Before(end) {
			return nil, errNoReply
		}
	}
}

// Map asks for internalPort to be reachable from outside, preferring the
// same external port. It returns the first protocol that grants a mapping,
// or an error naming what each one said.
func Map(ctx context.Context, proto Protocol, internalPort int, opt Options) (Mapping, error) {
	return mapWith(ctx, proto, internalPort, opt, Mapping{})
}

// mapWith is Map with a previous mapping to renew: its external port is
// the suggestion and its PCP nonce is reused.
func mapWith(ctx context.Context, proto Protocol, internalPort int, opt Options, prev Mapping) (Mapping, error) {
	if proto != UDP && proto != TCP {
		return Mapping{}, fmt.Errorf("portmap: unknown protocol %q", proto)
	}
	if internalPort < 1 || internalPort > 65535 {
		return Mapping{}, fmt.Errorf("portmap: bad port %d", internalPort)
	}
	o := opt.defaults()
	ext := internalPort
	if prev.ExternalPort != 0 {
		ext = prev.ExternalPort
	}
	var errs []error
	for _, method := range o.Methods {
		var m Mapping
		var err error
		switch method {
		case "natpmp":
			m, err = natpmpMap(ctx, o, proto, internalPort, ext, o.Lifetime)
		case "pcp":
			m, err = pcpMap(ctx, o, proto, internalPort, ext, o.Lifetime, prev.nonce)
		case "upnp":
			m, err = upnpMap(ctx, o, proto, internalPort, ext)
		default:
			err = errors.New("unknown method")
		}
		if err == nil {
			return m, nil
		}
		errs = append(errs, fmt.Errorf("%s: %w", method, err))
	}
	return Mapping{}, errors.Join(errs...)
}

// Unmap removes a mapping made by Map. It is best effort: a router that
// does not answer leaves the mapping to expire on its own.
func Unmap(ctx context.Context, m Mapping, opt Options) error {
	o := opt.defaults()
	var err error
	switch m.Method {
	case "natpmp":
		_, err = natpmpMap(ctx, o, m.Protocol, m.InternalPort, 0, 0)
	case "pcp":
		_, err = pcpMap(ctx, o, m.Protocol, m.InternalPort, 0, 0, m.nonce)
	case "upnp":
		err = upnpUnmap(ctx, o, m)
	default:
		return fmt.Errorf("portmap: unknown method %q", m.Method)
	}
	if err != nil {
		return fmt.Errorf("%s: %w", m.Method, err)
	}
	return nil
}

// Probe reports which methods answer on this network without leaving a
// mapping. Keys are "natpmp", "pcp" and "upnp"; the value is "" when the
// method works, else a short reason such as "no reply" or "refused: 2".
func Probe(ctx context.Context, opt Options) map[string]string {
	o := opt.defaults()
	_, e1 := natpmpExternal(ctx, o)
	e2 := pcpAnnounce(ctx, o)
	e3 := upnpProbe(ctx, o)
	out := map[string]string{}
	for name, err := range map[string]error{"natpmp": e1, "pcp": e2, "upnp": e3} {
		out[name] = ""
		if err != nil {
			out[name] = err.Error()
		}
	}
	return out
}
