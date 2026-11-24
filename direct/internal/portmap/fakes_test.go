package portmap

import (
	"encoding/binary"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"strings"
	"sync"
	"testing"
	"time"
)

var (
	loopback = netip.MustParseAddr("127.0.0.1")
	publicIP = netip.MustParseAddr("203.0.113.7")
)

// fakeUDP is a UDP server on loopback. handle returns the reply for a
// request, or nil to stay silent. Every request is recorded.
type fakeUDP struct {
	conn *net.UDPConn
	mu   sync.Mutex
	reqs [][]byte
}

func newFakeUDP(t *testing.T, handle func(req []byte) []byte) *fakeUDP {
	t.Helper()
	conn, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	f := &fakeUDP{conn: conn}
	t.Cleanup(func() { conn.Close() })
	go func() {
		buf := make([]byte, 2048)
		for {
			n, from, err := conn.ReadFromUDPAddrPort(buf)
			if err != nil {
				return
			}
			req := append([]byte(nil), buf[:n]...)
			f.mu.Lock()
			f.reqs = append(f.reqs, req)
			f.mu.Unlock()
			if reply := handle(req); reply != nil {
				conn.WriteToUDPAddrPort(reply, from)
			}
		}
	}()
	return f
}

func (f *fakeUDP) port() int { return f.conn.LocalAddr().(*net.UDPAddr).Port }

func (f *fakeUDP) requests() [][]byte {
	f.mu.Lock()
	defer f.mu.Unlock()
	return append([][]byte(nil), f.reqs...)
}

func silent([]byte) []byte { return nil }

// natpmpRouter answers NAT-PMP. extPort 0 grants the suggested port.
type natpmpRouter struct {
	mu      sync.Mutex
	result  uint16
	extPort int
	life    uint32
}

func (r *natpmpRouter) refuse(code uint16) {
	r.mu.Lock()
	r.result = code
	r.mu.Unlock()
}

func (r *natpmpRouter) handle(req []byte) []byte {
	r.mu.Lock()
	defer r.mu.Unlock()
	if len(req) == 2 {
		out := make([]byte, 12)
		out[1] = 128
		binary.BigEndian.PutUint16(out[2:], r.result)
		copy(out[8:], publicIP.AsSlice())
		return out
	}
	if len(req) != 12 {
		return nil
	}
	out := make([]byte, 16)
	out[1] = 128 + req[1]
	binary.BigEndian.PutUint16(out[2:], r.result)
	copy(out[8:10], req[4:6])
	copy(out[10:12], req[6:8])
	life := binary.BigEndian.Uint32(req[8:])
	if life != 0 {
		if r.extPort != 0 {
			binary.BigEndian.PutUint16(out[10:], uint16(r.extPort))
		}
		if r.life != 0 {
			life = r.life
		}
	}
	binary.BigEndian.PutUint32(out[12:], life)
	return out
}

// pcpRouter answers PCP ANNOUNCE and MAP.
type pcpRouter struct {
	result   byte
	extPort  int
	badNonce bool
}

func (r *pcpRouter) handle(req []byte) []byte {
	if len(req) < 24 || req[0] != 2 {
		return nil
	}
	out := make([]byte, len(req))
	copy(out, req)
	out[1] |= 0x80
	out[3] = r.result
	clear(out[8:24])
	if len(req) < 60 {
		return out
	}
	if r.badNonce {
		out[24] ^= 0xff
	}
	if r.extPort != 0 && r.result == 0 {
		binary.BigEndian.PutUint16(out[42:], uint16(r.extPort))
	}
	ip := publicIP.As16()
	copy(out[44:], ip[:])
	return out
}

const wanDescription = `<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><device>
<deviceType>urn:schemas-upnp-org:device:InternetGatewayDevice:1</deviceType>
<serviceList><service><serviceType>urn:schemas-upnp-org:service:Layer3Forwarding:1</serviceType><controlURL>/l3</controlURL></service></serviceList>
<deviceList><device><deviceList><device><serviceList><service>
<serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType><controlURL>/ctl</controlURL>
</service></serviceList></device></deviceList></device></deviceList></device></root>`

// upnpRouter is a fake IGD: an SSDP responder plus an HTTP server for the
// description and the control URL.
type upnpRouter struct {
	ssdp     *fakeUDP
	http     *httptest.Server
	desc     string // description document
	location string // LOCATION override for the SSDP reply

	mu     sync.Mutex
	hits   int      // HTTP requests seen
	faults []int    // fault codes for the next AddPortMapping calls
	calls  []string // "<action> <body>" of every SOAP call
}

func newUPnPRouter(t *testing.T) *upnpRouter {
	t.Helper()
	r := &upnpRouter{desc: wanDescription}
	r.http = httptest.NewServer(http.HandlerFunc(r.serve))
	t.Cleanup(r.http.Close)
	r.ssdp = newFakeUDP(t, func(req []byte) []byte {
		if !strings.HasPrefix(string(req), "M-SEARCH ") {
			return nil
		}
		loc := r.location
		if loc == "" {
			loc = r.http.URL + "/desc.xml"
		}
		return []byte("HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=120\r\nST: " + ssdpTarget +
			"\r\nLOCATION: " + loc + "\r\nEXT:\r\n\r\n")
	})
	return r
}

func (r *upnpRouter) serve(w http.ResponseWriter, req *http.Request) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.hits++
	if req.URL.Path == "/desc.xml" {
		io.WriteString(w, r.desc)
		return
	}
	body, _ := io.ReadAll(req.Body)
	action := strings.Trim(req.Header.Get("SOAPAction"), `"`)
	_, action, _ = strings.Cut(action, "#")
	r.calls = append(r.calls, action+" "+string(body))
	if action == "AddPortMapping" && len(r.faults) > 0 {
		code := r.faults[0]
		r.faults = r.faults[1:]
		w.WriteHeader(http.StatusInternalServerError)
		fmt.Fprintf(w, `<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><s:Fault><detail>
<UPnPError xmlns="urn:schemas-upnp-org:control-1-0"><errorCode>%d</errorCode><errorDescription>Fault%d</errorDescription></UPnPError>
</detail></s:Fault></s:Body></s:Envelope>`, code, code)
		return
	}
	fmt.Fprintf(w, `<s:Envelope><s:Body><u:%sResponse><NewExternalIPAddress>%s</NewExternalIPAddress></u:%sResponse></s:Body></s:Envelope>`,
		action, publicIP, action)
}

// soapCalls returns the recorded calls whose action is name.
func (r *upnpRouter) soapCalls(name string) []string {
	r.mu.Lock()
	defer r.mu.Unlock()
	var out []string
	for _, c := range r.calls {
		if strings.HasPrefix(c, name+" ") {
			out = append(out, c)
		}
	}
	return out
}

func (r *upnpRouter) httpHits() int {
	r.mu.Lock()
	defer r.mu.Unlock()
	return r.hits
}

// testOptions points every protocol at loopback fakes with a short timeout.
func testOptions(natpmp, pcp *fakeUDP, upnp *fakeUDP) Options {
	o := Options{Gateway: loopback, LocalIP: loopback, Timeout: 200 * time.Millisecond}
	o.NATPMPPort, o.PCPPort = natpmp.port(), pcp.port()
	o.SSDPAddr = upnp.conn.LocalAddr().String()
	return o
}
