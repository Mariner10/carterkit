package portmap

import (
	"encoding/hex"
	"errors"
	"net/netip"
	"os"
	"strings"
)

// DefaultGateway returns the address of the default IPv4 router. On Linux
// it reads /proc/net/route. Elsewhere, or when that fails, it guesses the
// .1 address of the /24 around this machine's outbound IPv4 address.
func DefaultGateway() (netip.Addr, error) {
	if text, err := os.ReadFile("/proc/net/route"); err == nil {
		if gw, ok := parseProcNetRoute(string(text)); ok {
			return gw, nil
		}
	}
	// 192.0.2.1 is a documentation address; no packet is sent.
	local, err := localIPToward(netip.AddrFrom4([4]byte{192, 0, 2, 1}))
	if err != nil {
		return netip.Addr{}, err
	}
	if !local.Is4() || local.IsUnspecified() {
		return netip.Addr{}, errors.New("portmap: no outbound IPv4 address")
	}
	return guessGateway(local), nil
}

// parseProcNetRoute finds the default route in the text of
// /proc/net/route. Columns are Iface, Destination, Gateway, ...; the
// gateway is eight hex digits in little-endian byte order.
func parseProcNetRoute(text string) (netip.Addr, bool) {
	for _, line := range strings.Split(text, "\n") {
		f := strings.Fields(line)
		if len(f) < 3 || f[1] != "00000000" || len(f[2]) != 8 {
			continue
		}
		b, err := hex.DecodeString(f[2])
		if err != nil {
			continue
		}
		gw := netip.AddrFrom4([4]byte{b[3], b[2], b[1], b[0]})
		if gw.IsUnspecified() {
			continue // an on-link default route has no gateway
		}
		return gw, true
	}
	return netip.Addr{}, false
}

// guessGateway returns the .1 address of the /24 that holds local.
func guessGateway(local netip.Addr) netip.Addr {
	b := local.Unmap().As4()
	b[3] = 1
	return netip.AddrFrom4(b)
}
