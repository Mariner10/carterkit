package portmap

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/binary"
	"fmt"
	"net/netip"
	"time"
)

const (
	pcpVersion   = 2
	pcpAnnounceO = 0
	pcpMapOp     = 1
	pcpHeaderLen = 24
	pcpMapLen    = pcpHeaderLen + 36
)

// pcpHeader builds the 24-byte request header.
func pcpHeader(op byte, life time.Duration, client netip.Addr) []byte {
	b := make([]byte, pcpHeaderLen, pcpMapLen)
	b[0], b[1] = pcpVersion, op
	binary.BigEndian.PutUint32(b[4:], uint32(life/time.Second))
	ip := client.As16() // IPv4 becomes ::ffff:a.b.c.d
	copy(b[8:], ip[:])
	return b
}

// parsePCPHeader checks a response header for opcode op and returns the
// granted lifetime. A wrong version or a non-zero result is an error that
// reports the code.
func parsePCPHeader(b []byte, op byte) (time.Duration, error) {
	if len(b) < 4 {
		return 0, fmt.Errorf("short reply (%d bytes)", len(b))
	}
	if b[0] != pcpVersion {
		return 0, fmt.Errorf("version %d reply (result %d)", b[0], b[3])
	}
	if b[1] != op|0x80 {
		return 0, fmt.Errorf("unexpected reply opcode %#x", b[1])
	}
	if b[3] != 0 {
		return 0, &refusedError{code: int(b[3])}
	}
	if len(b) < pcpHeaderLen {
		return 0, fmt.Errorf("short reply (%d bytes)", len(b))
	}
	return time.Duration(binary.BigEndian.Uint32(b[4:])) * time.Second, nil
}

// parsePCPMap reads a MAP response and checks it carries nonce.
func parsePCPMap(b []byte, nonce [12]byte) (port int, ip netip.Addr, life time.Duration, err error) {
	life, err = parsePCPHeader(b, pcpMapOp)
	if err != nil {
		return 0, netip.Addr{}, 0, err
	}
	if len(b) < pcpMapLen {
		return 0, netip.Addr{}, 0, fmt.Errorf("short reply (%d bytes)", len(b))
	}
	if !bytes.Equal(b[24:36], nonce[:]) {
		return 0, netip.Addr{}, 0, fmt.Errorf("reply nonce does not match")
	}
	port = int(binary.BigEndian.Uint16(b[42:]))
	ip = netip.AddrFrom16([16]byte(b[44:60])).Unmap()
	return port, ip, life, nil
}

// pcpClient returns the router address and the client address to put in
// the request header.
func pcpClient(o Options) (netip.AddrPort, netip.Addr, error) {
	gw, err := o.gateway(o.PCPPort)
	if err != nil {
		return gw, netip.Addr{}, err
	}
	local := o.LocalIP
	if !local.IsValid() {
		if local, err = localIPToward(gw.Addr()); err != nil {
			return gw, local, err
		}
	}
	return gw, local, nil
}

// pcpMap requests a mapping. A zero nonce means a new mapping and gets a
// random nonce; renewals and deletes (life zero) pass the mapping's own.
func pcpMap(ctx context.Context, o Options, proto Protocol, internal, external int, life time.Duration, nonce [12]byte) (Mapping, error) {
	gw, local, err := pcpClient(o)
	if err != nil {
		return Mapping{}, err
	}
	if nonce == ([12]byte{}) {
		rand.Read(nonce[:])
	}
	req := pcpHeader(pcpMapOp, life, local)[:pcpMapLen]
	copy(req[24:], nonce[:])
	req[36] = 17
	if proto == TCP {
		req[36] = 6
	}
	binary.BigEndian.PutUint16(req[40:], uint16(internal))
	binary.BigEndian.PutUint16(req[42:], uint16(external))
	req[54], req[55] = 0xff, 0xff // suggested external address ::ffff:0.0.0.0

	// Take a MAP response with our nonce. A reply in another version has
	// no nonce to check; take it so the caller hears why PCP failed.
	b, err := exchange(ctx, gw, o.Timeout, req, false, func(b []byte) bool {
		if len(b) >= 4 && b[0] != pcpVersion {
			return true
		}
		return len(b) >= 36 && b[1] == pcpMapOp|0x80 && bytes.Equal(b[24:36], nonce[:])
	})
	if err != nil {
		return Mapping{}, err
	}
	port, ip, got, err := parsePCPMap(b, nonce)
	if err != nil {
		return Mapping{}, err
	}
	return Mapping{Method: "pcp", Protocol: proto, InternalPort: internal,
		ExternalIP: ip, ExternalPort: port, Lifetime: got, nonce: nonce}, nil
}

// pcpAnnounce sends an ANNOUNCE request, which a PCP server answers
// without changing any state.
func pcpAnnounce(ctx context.Context, o Options) error {
	gw, local, err := pcpClient(o)
	if err != nil {
		return err
	}
	b, err := exchange(ctx, gw, o.Timeout, pcpHeader(pcpAnnounceO, 0, local), false, func(b []byte) bool {
		return len(b) >= 4 && (b[0] != pcpVersion || b[1] == pcpAnnounceO|0x80)
	})
	if err != nil {
		return err
	}
	_, err = parsePCPHeader(b, pcpAnnounceO)
	return err
}
