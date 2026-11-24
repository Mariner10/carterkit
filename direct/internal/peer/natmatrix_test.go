package peer

import (
	"context"
	"encoding/binary"
	"net"
	"net/netip"
	"testing"
	"time"

	"github.com/pion/ice/v4"
	"github.com/pion/logging"
	"github.com/pion/transport/v5/vnet"
	"github.com/pion/webrtc/v4"
)

// The hit rate, measured: a hub and a phone on a virtual internet, each behind its own NAT,
// with real ICE on both sides and a STUN server between them. No relay, no TURN.
//
//	easy      the same public port towards everyone, replies only from where it has sent
//	          (most home routers and many mobile networks)
//	hard      a new public port per destination (symmetric: some carriers, hotel, office)
//	forwarded the router forwards the hub's port (what NAT-PMP / PCP / UPnP or a manual
//	          forward gives): the hub offers that public address itself, and uses no STUN
var (
	natEasy = &vnet.NATType{MappingBehavior: vnet.EndpointIndependent,
		FilteringBehavior: vnet.EndpointAddrPortDependent, MappingLifeTime: 30 * time.Second}
	natHard = &vnet.NATType{MappingBehavior: vnet.EndpointAddrPortDependent,
		FilteringBehavior: vnet.EndpointAddrPortDependent, MappingLifeTime: 30 * time.Second}
	natForwarded = &vnet.NATType{Mode: vnet.NATModeNAT1To1}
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

	sc, err := stunNet.ListenPacket("udp4", stunIP+":3478")
	must(err)
	t.Cleanup(func() { sc.Close() })
	go serveSTUN(sc)
	return w
}

func quick(se *webrtc.SettingEngine) {
	se.SetICETimeouts(2*time.Second, 4*time.Second, 300*time.Millisecond)
	se.SetICEMulticastDNSMode(ice.MulticastDNSModeDisabled)
}

// tryLink runs one offer/answer between a phone and the manager and reports whether the
// phone's data channel opened.
func tryLink(t *testing.T, w *world, hubSTUN bool, forwarded bool) bool {
	t.Helper()
	cfg := Config{GatherTimeout: 1500 * time.Millisecond}
	if hubSTUN {
		cfg.ICEServers = []string{"stun:" + stunIP + ":3478"}
	}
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
	if forwarded {
		fixed.SetExtra("map-udp", &Extra{Proto: "udp",
			Addr: netip.MustParseAddrPort(hubWAN + ":47816"), Base: netip.MustParseAddrPort(hubLAN + ":47816")})
	}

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

func TestNATMatrix(t *testing.T) {
	if testing.Short() {
		t.Skip("the NAT matrix takes about 10 s")
	}
	cases := []struct {
		name          string
		hub, phone    *vnet.NATType
		hubSTUN, fwd  bool
		wantConnected bool
	}{
		{"hub easy, phone easy", natEasy, natEasy, true, false, true},
		{"hub easy, phone hard", natEasy, natHard, true, false, false},
		{"hub hard, phone easy", natHard, natEasy, true, false, false},
		{"hub hard, phone hard", natHard, natHard, true, false, false},
		{"hub port forwarded, phone easy", natForwarded, natEasy, false, true, true},
		{"hub port forwarded, phone hard", natForwarded, natHard, false, true, true},
		{"hub port forwarded but not offered, phone hard", natForwarded, natHard, false, false, false},
	}
	for _, c := range cases {
		c := c
		t.Run(c.name, func(t *testing.T) {
			t.Parallel()
			w := buildWorld(t, c.hub, c.phone)
			if got := tryLink(t, w, c.hubSTUN, c.fwd); got != c.wantConnected {
				t.Fatalf("connected = %v, want %v", got, c.wantConnected)
			}
		})
	}
}
