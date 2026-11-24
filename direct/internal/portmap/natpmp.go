package portmap

import (
	"context"
	"encoding/binary"
	"fmt"
	"net/netip"
	"time"
)

// natpmpOp is the NAT-PMP opcode for a transport: 1 for UDP, 2 for TCP.
func natpmpOp(p Protocol) byte {
	if p == TCP {
		return 2
	}
	return 1
}

// natpmpCall sends one NAT-PMP request and returns the reply that carries
// the matching response opcode.
func natpmpCall(ctx context.Context, o Options, req []byte) ([]byte, error) {
	gw, err := o.gateway(o.NATPMPPort)
	if err != nil {
		return nil, err
	}
	want := 128 + req[1]
	return exchange(ctx, gw, o.Timeout, req, false, func(b []byte) bool {
		return len(b) >= 2 && b[1] == want
	})
}

// natpmpHeader checks the first four bytes shared by every response.
func natpmpHeader(b []byte, op byte, size int) error {
	if len(b) < 4 {
		return fmt.Errorf("short reply (%d bytes)", len(b))
	}
	if b[0] != 0 || b[1] != 128+op {
		return fmt.Errorf("unexpected reply (version %d, opcode %d)", b[0], b[1])
	}
	if code := binary.BigEndian.Uint16(b[2:]); code != 0 {
		return &refusedError{code: int(code)}
	}
	if len(b) < size {
		return fmt.Errorf("short reply (%d bytes)", len(b))
	}
	return nil
}

// parseNATPMPAddr reads the answer to an external address request.
func parseNATPMPAddr(b []byte) (netip.Addr, error) {
	if err := natpmpHeader(b, 0, 12); err != nil {
		return netip.Addr{}, err
	}
	return netip.AddrFrom4([4]byte(b[8:12])), nil
}

// parseNATPMPMap reads the answer to a mapping request with opcode op.
func parseNATPMPMap(b []byte, op byte) (internal, external int, life time.Duration, err error) {
	if err := natpmpHeader(b, op, 16); err != nil {
		return 0, 0, 0, err
	}
	internal = int(binary.BigEndian.Uint16(b[8:]))
	external = int(binary.BigEndian.Uint16(b[10:]))
	life = time.Duration(binary.BigEndian.Uint32(b[12:])) * time.Second
	return internal, external, life, nil
}

// natpmpExternal asks the router for its public address.
func natpmpExternal(ctx context.Context, o Options) (netip.Addr, error) {
	b, err := natpmpCall(ctx, o, []byte{0, 0})
	if err != nil {
		return netip.Addr{}, err
	}
	return parseNATPMPAddr(b)
}

// natpmpMap requests a mapping. A life of zero removes the mapping; the
// suggested external port must then be zero as well.
func natpmpMap(ctx context.Context, o Options, proto Protocol, internal, external int, life time.Duration) (Mapping, error) {
	m := Mapping{Method: "natpmp", Protocol: proto, InternalPort: internal}
	if life > 0 {
		ip, err := natpmpExternal(ctx, o)
		if err != nil {
			return Mapping{}, err
		}
		m.ExternalIP = ip
	}
	op := natpmpOp(proto)
	req := make([]byte, 12)
	req[1] = op
	binary.BigEndian.PutUint16(req[4:], uint16(internal))
	binary.BigEndian.PutUint16(req[6:], uint16(external))
	binary.BigEndian.PutUint32(req[8:], uint32(life/time.Second))
	b, err := natpmpCall(ctx, o, req)
	if err != nil {
		return Mapping{}, err
	}
	gotInternal, gotExternal, gotLife, err := parseNATPMPMap(b, op)
	if err != nil {
		return Mapping{}, err
	}
	if gotInternal != internal {
		return Mapping{}, fmt.Errorf("reply is for port %d, not %d", gotInternal, internal)
	}
	m.ExternalPort, m.Lifetime = gotExternal, gotLife
	return m, nil
}
