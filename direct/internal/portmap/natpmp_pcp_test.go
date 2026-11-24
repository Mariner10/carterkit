package portmap

import (
	"bytes"
	"context"
	"encoding/binary"
	"errors"
	"strings"
	"testing"
	"time"
)

var ctx = context.Background()

// only returns options that try a single method.
func only(o Options, method string) Options {
	o.Methods = []string{method}
	return o
}

func TestNATPMP(t *testing.T) {
	quiet := newFakeUDP(t, silent)

	t.Run("grants suggested port", func(t *testing.T) {
		r := &natpmpRouter{}
		f := newFakeUDP(t, r.handle)
		m, err := Map(ctx, UDP, 4000, only(testOptions(f, quiet, quiet), "natpmp"))
		if err != nil {
			t.Fatal(err)
		}
		want := Mapping{Method: "natpmp", Protocol: UDP, InternalPort: 4000, ExternalIP: publicIP, ExternalPort: 4000, Lifetime: 2 * time.Hour}
		if m != want {
			t.Fatalf("got %+v, want %+v", m, want)
		}
		if op := f.requests()[1][1]; op != 1 {
			t.Fatalf("UDP opcode = %d, want 1", op)
		}
	})
	t.Run("grants another port", func(t *testing.T) {
		r := &natpmpRouter{extPort: 4777, life: 600}
		f := newFakeUDP(t, r.handle)
		m, err := Map(ctx, TCP, 4000, only(testOptions(f, quiet, quiet), "natpmp"))
		if err != nil {
			t.Fatal(err)
		}
		if m.ExternalPort != 4777 || m.Lifetime != 10*time.Minute || m.Protocol != TCP {
			t.Fatalf("got %+v", m)
		}
		if op := f.requests()[1][1]; op != 2 {
			t.Fatalf("TCP opcode = %d, want 2", op)
		}
	})
	t.Run("refused", func(t *testing.T) {
		r := &natpmpRouter{result: 2}
		f := newFakeUDP(t, r.handle)
		_, err := Map(ctx, UDP, 4000, only(testOptions(f, quiet, quiet), "natpmp"))
		if err == nil || !strings.Contains(err.Error(), "natpmp: refused: 2") {
			t.Fatalf("err = %v", err)
		}
	})
	t.Run("no reply", func(t *testing.T) {
		start := time.Now()
		_, err := Map(ctx, UDP, 4000, only(testOptions(quiet, quiet, quiet), "natpmp"))
		if !errors.Is(err, errNoReply) {
			t.Fatalf("err = %v", err)
		}
		if d := time.Since(start); d < 150*time.Millisecond || d > time.Second {
			t.Fatalf("took %v with a 200ms timeout", d)
		}
	})
	t.Run("unmap sends lifetime 0", func(t *testing.T) {
		r := &natpmpRouter{}
		f := newFakeUDP(t, r.handle)
		o := testOptions(f, quiet, quiet)
		if err := Unmap(ctx, Mapping{Method: "natpmp", Protocol: UDP, InternalPort: 4000, ExternalPort: 4000}, o); err != nil {
			t.Fatal(err)
		}
		reqs := f.requests()
		want := []byte{0, 1, 0, 0, 0x0f, 0xa0, 0, 0, 0, 0, 0, 0}
		if len(reqs) != 1 || !bytes.Equal(reqs[0], want) {
			t.Fatalf("requests = %x, want one %x", reqs, want)
		}
	})
}

func TestPCP(t *testing.T) {
	quiet := newFakeUDP(t, silent)

	t.Run("success", func(t *testing.T) {
		r := &pcpRouter{extPort: 5123}
		f := newFakeUDP(t, r.handle)
		m, err := Map(ctx, UDP, 4000, only(testOptions(quiet, f, quiet), "pcp"))
		if err != nil {
			t.Fatal(err)
		}
		if m.Method != "pcp" || m.ExternalPort != 5123 || m.ExternalIP != publicIP || m.Lifetime != 2*time.Hour {
			t.Fatalf("got %+v", m)
		}
		req := f.requests()[0]
		if len(req) != 60 || req[0] != 2 || req[1] != 1 || req[36] != 17 {
			t.Fatalf("bad request %x", req)
		}
		if binary.BigEndian.Uint32(req[4:]) != 7200 || binary.BigEndian.Uint16(req[40:]) != 4000 || binary.BigEndian.Uint16(req[42:]) != 4000 {
			t.Fatalf("bad lifetime or ports in %x", req)
		}
		mapped := []byte{0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0xff, 0xff}
		if !bytes.Equal(req[8:24], append(mapped, 127, 0, 0, 1)) || !bytes.Equal(req[44:60], append(mapped, 0, 0, 0, 0)) {
			t.Fatalf("bad addresses in %x", req)
		}
		if bytes.Equal(req[24:36], make([]byte, 12)) {
			t.Fatal("nonce is all zero")
		}

		// Unmap repeats the nonce with lifetime 0.
		if err := Unmap(ctx, m, testOptions(quiet, f, quiet)); err != nil {
			t.Fatal(err)
		}
		del := f.requests()[1]
		if binary.BigEndian.Uint32(del[4:]) != 0 || !bytes.Equal(del[24:36], req[24:36]) || binary.BigEndian.Uint16(del[42:]) != 0 {
			t.Fatalf("bad delete request %x", del)
		}
	})
	t.Run("tcp", func(t *testing.T) {
		f := newFakeUDP(t, (&pcpRouter{}).handle)
		if _, err := Map(ctx, TCP, 4000, only(testOptions(quiet, f, quiet), "pcp")); err != nil {
			t.Fatal(err)
		}
		if p := f.requests()[0][36]; p != 6 {
			t.Fatalf("protocol = %d, want 6", p)
		}
	})
	t.Run("wrong nonce is ignored", func(t *testing.T) {
		f := newFakeUDP(t, (&pcpRouter{badNonce: true}).handle)
		_, err := Map(ctx, UDP, 4000, only(testOptions(quiet, f, quiet), "pcp"))
		if !errors.Is(err, errNoReply) {
			t.Fatalf("err = %v", err)
		}
	})
	t.Run("refused", func(t *testing.T) {
		f := newFakeUDP(t, (&pcpRouter{result: 2}).handle)
		_, err := Map(ctx, UDP, 4000, only(testOptions(quiet, f, quiet), "pcp"))
		if err == nil || !strings.Contains(err.Error(), "pcp: refused: 2") {
			t.Fatalf("err = %v", err)
		}
	})
}

// TestParsersRejectGarbage feeds truncated and wrong replies to every
// packet parser. None may panic; all must return an error.
func TestParsersRejectGarbage(t *testing.T) {
	good := make([]byte, 60)
	good[0], good[1] = 2, 0x81
	inputs := map[string][]byte{
		"empty":         nil,
		"one byte":      {0},
		"header only":   {0, 129, 0, 0},
		"natpmp result": {0, 129, 0, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0},
		"wrong opcode":  {0, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0},
		"wrong version": {9, 129, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0},
		"pcp short map": good[:40],
		"pcp result":    {2, 0x81, 0, 8, 0, 0, 0, 0},
		"pcp no R bit":  append([]byte{2, 1}, good[2:]...),
		"text":          []byte("HTTP/1.1 200 OK\r\n\r\n"),
	}
	for name, in := range inputs {
		if _, err := parseNATPMPAddr(in); err == nil {
			t.Errorf("parseNATPMPAddr(%s): no error", name)
		}
		if _, _, _, err := parseNATPMPMap(in, 2); err == nil {
			t.Errorf("parseNATPMPMap(%s): no error", name)
		}
		if _, _, _, err := parsePCPMap(in, [12]byte{1}); err == nil {
			t.Errorf("parsePCPMap(%s): no error", name)
		}
		if _, err := parsePCPHeader(in, pcpAnnounceO); err == nil {
			t.Errorf("parsePCPHeader(%s): no error", name)
		}
	}
	if _, _, _, err := parsePCPMap(good, [12]byte{}); err != nil {
		t.Errorf("parsePCPMap(good): %v", err)
	}
}
