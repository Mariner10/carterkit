package portmap

import (
	"encoding/binary"
	"net/netip"
	"strings"
	"testing"
	"time"
)

func TestMapFallsThrough(t *testing.T) {
	quiet := newFakeUDP(t, silent)
	pcp := newFakeUDP(t, (&pcpRouter{result: 2}).handle)

	t.Run("upnp grants", func(t *testing.T) {
		r := newUPnPRouter(t)
		m, err := Map(ctx, UDP, 4000, testOptions(quiet, pcp, r.ssdp))
		if err != nil {
			t.Fatal(err)
		}
		if m.Method != "upnp" || m.ExternalPort != 4000 {
			t.Fatalf("got %+v", m)
		}
		if len(quiet.requests()) == 0 || len(pcp.requests()) == 0 {
			t.Fatal("NAT-PMP and PCP were not tried first")
		}
	})
	t.Run("all fail", func(t *testing.T) {
		_, err := Map(ctx, UDP, 4000, testOptions(quiet, pcp, quiet))
		if err == nil {
			t.Fatal("no error")
		}
		for _, want := range []string{"natpmp: no reply", "pcp: refused: 2", "upnp: no reply"} {
			if !strings.Contains(err.Error(), want) {
				t.Errorf("error lacks %q: %v", want, err)
			}
		}
	})
	t.Run("bad arguments", func(t *testing.T) {
		if _, err := Map(ctx, "sctp", 4000, Options{}); err == nil {
			t.Error("unknown protocol accepted")
		}
		if _, err := Map(ctx, UDP, 70000, Options{}); err == nil {
			t.Error("port 70000 accepted")
		}
		o := only(testOptions(quiet, quiet, quiet), "magic")
		if _, err := Map(ctx, UDP, 4000, o); err == nil || !strings.Contains(err.Error(), "magic: unknown method") {
			t.Errorf("err = %v", err)
		}
	})
}

func TestKeeper(t *testing.T) {
	old := minRenew
	minRenew = 50 * time.Millisecond
	defer func() { minRenew = old }()

	router := &natpmpRouter{life: 1}
	fake := newFakeUDP(t, router.handle)
	quiet := newFakeUDP(t, silent)
	// mapRequests returns the lifetimes of the mapping requests seen so far.
	mapRequests := func() (lifetimes []uint32) {
		for _, req := range fake.requests() {
			if len(req) == 12 {
				lifetimes = append(lifetimes, binary.BigEndian.Uint32(req[8:]))
			}
		}
		return lifetimes
	}
	waitFor := func(what string, cond func() bool) {
		t.Helper()
		for end := time.Now().Add(1500 * time.Millisecond); !cond(); time.Sleep(10 * time.Millisecond) {
			if time.Now().After(end) {
				t.Fatalf("timed out waiting for %s", what)
			}
		}
	}

	changes := make(chan Mapping, 8)
	k := Keep(ctx, UDP, 4000, only(testOptions(fake, quiet, quiet), "natpmp"), func(m Mapping) { changes <- m })
	closed := false
	defer func() {
		if !closed {
			k.Close()
		}
	}()

	first := <-changes
	if first.Method != "natpmp" || first.ExternalPort != 4000 || first.Lifetime != time.Second {
		t.Fatalf("first mapping = %+v", first)
	}
	if cur, ok := k.Current(); !ok || cur != first {
		t.Fatalf("Current = %+v, %v", cur, ok)
	}

	// It renews at half the 1s lifetime, without another onChange.
	waitFor("a renewal", func() bool { return len(mapRequests()) >= 2 })
	router.refuse(3)
	if lost := <-changes; lost != (Mapping{}) {
		t.Fatalf("second change = %+v, want the zero Mapping", lost)
	}
	if _, ok := k.Current(); ok {
		t.Fatal("Current still reports a mapping after the loss")
	}

	// Once the router grants again, Close removes the mapping.
	router.refuse(0)
	if back := <-changes; back.ExternalPort != 4000 {
		t.Fatalf("third change = %+v", back)
	}
	k.Close()
	closed = true
	reqs := mapRequests()
	if last := reqs[len(reqs)-1]; last != 0 {
		t.Fatalf("last request has lifetime %d, want 0 (lifetimes: %v)", last, reqs)
	}
	if len(changes) != 0 {
		t.Fatalf("unexpected extra change %+v", <-changes)
	}
}

func TestProbe(t *testing.T) {
	quiet := newFakeUDP(t, silent)
	natpmp := newFakeUDP(t, (&natpmpRouter{}).handle)
	pcp := newFakeUDP(t, (&pcpRouter{}).handle)
	upnp := newUPnPRouter(t)

	got := Probe(ctx, testOptions(natpmp, pcp, upnp.ssdp))
	for _, method := range []string{"natpmp", "pcp", "upnp"} {
		if reason, ok := got[method]; !ok || reason != "" {
			t.Errorf("working %s = %q, %v", method, reason, ok)
		}
	}
	if n := len(upnp.soapCalls("AddPortMapping")) + len(natpmp.requests()) - 1; n != 0 {
		t.Errorf("probe left %d unexpected requests", n)
	}
	if req := pcp.requests()[0]; len(req) != 24 || req[1] != 0 {
		t.Errorf("PCP probe is not an ANNOUNCE: %x", req)
	}

	got = Probe(ctx, testOptions(quiet, quiet, quiet))
	for _, method := range []string{"natpmp", "pcp", "upnp"} {
		if got[method] != "no reply" {
			t.Errorf("silent %s = %q", method, got[method])
		}
	}

	refusing := newFakeUDP(t, (&natpmpRouter{result: 3}).handle)
	if got := Probe(ctx, testOptions(refusing, quiet, quiet)); got["natpmp"] != "refused: 3" {
		t.Errorf("refusing natpmp = %q", got["natpmp"])
	}
}

func TestGateway(t *testing.T) {
	const route = "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n" +
		"eth0\t0000FEA9\t00000000\t0001\t0\t0\t1000\t0000FFFF\t0\t0\t0\n" +
		"eth0\t00000000\t0101A8C0\t0003\t0\t0\t100\t00000000\t0\t0\t0\n" +
		"eth0\t0001A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0\n"
	if gw, ok := parseProcNetRoute(route); !ok || gw != netip.MustParseAddr("192.168.1.1") {
		t.Errorf("default route = %v, %v", gw, ok)
	}
	for name, text := range map[string]string{
		"no default route": strings.Replace(route, "eth0\t00000000\t0101A8C0", "eth0\t0000000A\t0101A8C0", 1),
		"on-link default":  "ppp0\t00000000\t00000000\t0001\t0\t0\t0\t00000000\t0\t0\t0\n",
		"bad hex":          "eth0\t00000000\tZZZZZZZZ\t0003\n",
		"short gateway":    "eth0\t00000000\t0101\t0003\n",
		"garbage":          "\x00\xff not a table\n\n00000000",
		"empty":            "",
	} {
		if gw, ok := parseProcNetRoute(text); ok {
			t.Errorf("%s: got %v", name, gw)
		}
	}
	if got := guessGateway(netip.MustParseAddr("10.0.5.23")); got != netip.MustParseAddr("10.0.5.1") {
		t.Errorf("guessGateway = %v", got)
	}
	if gw, err := DefaultGateway(); err == nil && !gw.Is4() {
		t.Errorf("DefaultGateway = %v, want an IPv4 address", gw)
	}
}
