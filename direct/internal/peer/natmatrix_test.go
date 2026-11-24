package peer

import (
	"context"
	"encoding/binary"
	"net"
	"testing"
	"time"

	"github.com/pion/ice/v4"
	"github.com/pion/logging"
	"github.com/pion/transport/v5/vnet"
	"github.com/pion/webrtc/v4"
)

// The hit rate, measured: a hub and a phone on a virtual internet, each behind its own NAT,
// with real ICE on both sides and a STUN server between them. No relay, no TURN, and nothing
// asked of either router.
//
//	easy  the same public port towards everyone, replies only from where it has sent
//	      (most home routers and many mobile networks)
//	hard  a new public port per destination (symmetric: some carriers, hotel, office)
var (
	natEasy = &vnet.NATType{MappingBehavior: vnet.EndpointIndependent,
		FilteringBehavior: vnet.EndpointAddrPortDependent, MappingLifeTime: 30 * time.Second}
	natHard = &vnet.NATType{MappingBehavior: vnet.EndpointAddrPortDependent,
		FilteringBehavior: vnet.EndpointAddrPortDependent, MappingLifeTime: 30 * time.Second}
)

const (
	stunIP   = "1.2.3.4"
	hubWAN   = "1.2.3.10"
	phoneWAN = "1.2.3.20"
	hubLAN   = "10.0.1.2"
	phoneLAN = "10.0.2.2"
	hubPort  = 47816
)

// serveSTUN answers binding requests on c with the sender's address.
func serveSTUN(c net.PacketConn) {
	buf := make([]byte, 1500)
	for {
		n, from, err := c.ReadFrom(buf)
		if err != nil {
			return
		}
		ua, ok := from.(*net.UDPAddr)
		if !ok || n < 20 || binary.BigEndian.Uint16(buf[0:2]) != 0x0001 {
			continue
		}
		out := make([]byte, 32)
		binary.BigEndian.PutUint16(out[0:2], 0x0101)
		binary.BigEndian.PutUint16(out[2:4], 12)
		copy(out[4:20], buf[4:20])
		binary.BigEndian.PutUint16(out[20:22], 0x0020)
		binary.BigEndian.PutUint16(out[22:24], 8)
		out[25] = 1
		binary.BigEndian.PutUint16(out[26:28], uint16(ua.Port)^0x2112)
		ip := ua.IP.To4()
		for i := 0; i < 4; i++ {
			out[28+i] = ip[i] ^ out[4+i]
		}
		_, _ = c.WriteTo(out, from)
	}
}

type world struct {
	hub, phone *vnet.Net
	wan        *vnet.Router
}

func buildWorld(t *testing.T, hubNAT, phoneNAT *vnet.NATType) *world {
	t.Helper()
	lf := logging.NewDefaultLoggerFactory()
	lf.DefaultLogLevel = logging.LogLevelDisabled
	must := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	wan, err := vnet.NewRouter(&vnet.RouterConfig{CIDR: "1.2.3.0/24", LoggerFactory: lf})
	must(err)
	stunNet, err := vnet.NewNet(&vnet.NetConfig{StaticIPs: []string{stunIP}})
	must(err)
	must(wan.AddNet(stunNet))

	lan := func(cidr, wanIP, lanIP string, nat *vnet.NATType) *vnet.Net {
		static := wanIP
		if nat.Mode == vnet.NATModeNAT1To1 {
			static = wanIP + "/" + lanIP
		}
		r, err := vnet.NewRouter(&vnet.RouterConfig{CIDR: cidr, StaticIPs: []string{static},
			NATType: nat, LoggerFactory: lf})
		must(err)
		n, err := vnet.NewNet(&vnet.NetConfig{StaticIPs: []string{lanIP}})
		must(err)
		must(r.AddNet(n))
		must(wan.AddRouter(r))
		return n
	}
	w := &world{wan: wan}
	w.hub = lan("10.0.1.0/24", hubWAN, hubLAN, hubNAT)
	w.phone = lan("10.0.2.0/24", phoneWAN, phoneLAN, phoneNAT)
	must(wan.Start())
	t.Cleanup(func() { _ = wan.Stop() })

	for _, port := range []string{":3478", ":3479"} { // two ports: two destinations for a NAT
		sc, err := stunNet.ListenPacket("udp4", stunIP+port)
		must(err)
		t.Cleanup(func() { sc.Close() })
		go serveSTUN(sc)
	}
	return w
}

func quick(se *webrtc.SettingEngine) {
	se.SetICETimeouts(2*time.Second, 4*time.Second, 300*time.Millisecond)
	se.SetICEMulticastDNSMode(ice.MulticastDNSModeDisabled)
}

// tryLink runs one offer/answer between a phone and the manager and reports whether the
// phone's data channel opened.
func tryLink(t *testing.T, w *world, punching bool) bool {
	t.Helper()
	cfg := Config{GatherTimeout: 1500 * time.Millisecond, ICEServers: []string{"stun:" + stunIP + ":3478"}}
	cfg.tune = func(se *webrtc.SettingEngine) {
		se.SetNet(w.hub)
		quick(se)
	}
	m := New(cfg)
	m.cfg.tune = cfg.tune
	t.Cleanup(m.CloseAll)
	fixed, err := openNetOn(w.hub, hubPort, false)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(fixed.Close)
	m.SetNet(fixed)
	// what the network watcher does on a real hub: ask two STUN destinations, learn the pattern
	urls := []string{"stun:" + stunIP + ":3478", "stun:" + stunIP + ":3479"}
	seen := fixed.ProbeSTUN(context.Background(), urls, time.Second)
	pattern := MappingPattern(seen)
	if pattern == "same" && len(seen) > 0 {
		fixed.SetExtra("stun", &Extra{Proto: "udp", Addr: seen[0], Base: fixed.localBase()})
	}
	if !punching {
		pattern = "off"
	}
	fixed.SetNAT(pattern, urls)
	se := webrtc.SettingEngine{}
	se.SetNet(w.phone)
	quick(&se)
	pc, err := webrtc.NewAPI(webrtc.WithSettingEngine(se)).NewPeerConnection(webrtc.Configuration{
		ICEServers: []webrtc.ICEServer{{URLs: []string{"stun:" + stunIP + ":3478"}}}})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { pc.Close() })
	open := make(chan struct{})
	dc, _ := pc.CreateDataChannel("rpc", nil)
	dc.OnOpen(func() { close(open) })
	off, err := pc.CreateOffer(nil)
	if err != nil {
		t.Fatal(err)
	}
	g := webrtc.GatheringCompletePromise(pc)
	if err := pc.SetLocalDescription(off); err != nil {
		t.Fatal(err)
	}
	<-g
	ans, err := m.Answer(context.Background(), "s1", "phone", pc.LocalDescription().SDP, Want{Data: true})
	if err != nil {
		t.Fatal(err)
	}
	if err := pc.SetRemoteDescription(webrtc.SessionDescription{Type: webrtc.SDPTypeAnswer, SDP: ans}); err != nil {
		t.Fatal(err)
	}
	select {
	case <-open:
		return true
	case <-time.After(9 * time.Second):
		return false
	}
}

// The matrix: every pair of NAT kinds, before (plain ICE) and after (prediction and bounded
// probing for NATs that hand out ports in sequence, which is what the virtual NAT does).
func TestNATMatrix(t *testing.T) {
	if testing.Short() {
		t.Skip("the NAT matrix takes about 10 s")
	}
	cases := []struct {
		name          string
		hub, phone    *vnet.NATType
		before, after bool
	}{
		{"hub easy, phone easy", natEasy, natEasy, true, true},
		{"hub easy, phone hard", natEasy, natHard, false, true},
		{"hub hard, phone easy", natHard, natEasy, false, true},
		{"hub hard, phone hard", natHard, natHard, false, false},
	}
	for _, c := range cases {
		c := c
		for _, punching := range []bool{false, true} {
			punching := punching
			want, label := c.before, c.name+", before"
			if punching {
				want, label = c.after, c.name+", after"
			}
			t.Run(label, func(t *testing.T) {
				t.Parallel()
				w := buildWorld(t, c.hub, c.phone)
				if got := tryLink(t, w, punching); got != want {
					t.Fatalf("connected = %v, want %v", got, want)
				}
			})
		}
	}
}
