package portmap

import (
	"strings"
	"testing"
	"time"
)

// upnpOptions tries UPnP only, against the fake router r.
func upnpOptions(t *testing.T, r *upnpRouter) Options {
	quiet := newFakeUDP(t, silent)
	return only(testOptions(quiet, quiet, r.ssdp), "upnp")
}

func wantArgs(t *testing.T, call string, args ...string) {
	t.Helper()
	for _, a := range args {
		if !strings.Contains(call, a) {
			t.Errorf("call lacks %s:\n%s", a, call)
		}
	}
}

func TestUPnP(t *testing.T) {
	t.Run("success", func(t *testing.T) {
		r := newUPnPRouter(t)
		o := upnpOptions(t, r)
		o.Description = "a <test> & more"
		m, err := Map(ctx, UDP, 4000, o)
		if err != nil {
			t.Fatal(err)
		}
		want := Mapping{Method: "upnp", Protocol: UDP, InternalPort: 4000, ExternalIP: publicIP, ExternalPort: 4000, Lifetime: 2 * time.Hour}
		if m != want {
			t.Fatalf("got %+v, want %+v", m, want)
		}
		adds := r.soapCalls("AddPortMapping")
		if len(adds) != 1 {
			t.Fatalf("%d AddPortMapping calls", len(adds))
		}
		wantArgs(t, adds[0], `xmlns:u="urn:schemas-upnp-org:service:WANIPConnection:1"`,
			"<NewRemoteHost></NewRemoteHost>", "<NewExternalPort>4000</NewExternalPort>", "<NewProtocol>UDP</NewProtocol>",
			"<NewInternalPort>4000</NewInternalPort>", "<NewInternalClient>127.0.0.1</NewInternalClient>", "<NewEnabled>1</NewEnabled>",
			"<NewPortMappingDescription>a &lt;test&gt; &amp; more</NewPortMappingDescription>", "<NewLeaseDuration>7200</NewLeaseDuration>")

		if err := Unmap(ctx, m, o); err != nil {
			t.Fatal(err)
		}
		dels := r.soapCalls("DeletePortMapping")
		if len(dels) != 1 {
			t.Fatalf("%d DeletePortMapping calls", len(dels))
		}
		wantArgs(t, dels[0], "<NewRemoteHost></NewRemoteHost>", "<NewExternalPort>4000</NewExternalPort>", "<NewProtocol>UDP</NewProtocol>")
	})
	t.Run("permanent leases only", func(t *testing.T) {
		r := newUPnPRouter(t)
		r.faults = []int{725}
		if _, err := Map(ctx, TCP, 4000, upnpOptions(t, r)); err != nil {
			t.Fatal(err)
		}
		adds := r.soapCalls("AddPortMapping")
		if len(adds) != 2 {
			t.Fatalf("%d AddPortMapping calls", len(adds))
		}
		wantArgs(t, adds[0], "<NewLeaseDuration>7200</NewLeaseDuration>", "<NewProtocol>TCP</NewProtocol>")
		wantArgs(t, adds[1], "<NewLeaseDuration>0</NewLeaseDuration>", "<NewExternalPort>4000</NewExternalPort>")
	})
	t.Run("port conflict", func(t *testing.T) {
		r := newUPnPRouter(t)
		r.faults = []int{718}
		m, err := Map(ctx, UDP, 4000, upnpOptions(t, r))
		if err != nil {
			t.Fatal(err)
		}
		if m.ExternalPort != 4001 || m.InternalPort != 4000 {
			t.Fatalf("got %+v", m)
		}
		wantArgs(t, r.soapCalls("AddPortMapping")[1], "<NewExternalPort>4001</NewExternalPort>", "<NewInternalPort>4000</NewInternalPort>")
	})
	t.Run("same fault twice is an error", func(t *testing.T) {
		r := newUPnPRouter(t)
		r.faults = []int{718, 718}
		_, err := Map(ctx, UDP, 4000, upnpOptions(t, r))
		if err == nil || !strings.Contains(err.Error(), "upnp: refused: 718 Fault718") {
			t.Fatalf("err = %v", err)
		}
	})
	t.Run("no WAN service", func(t *testing.T) {
		r := newUPnPRouter(t)
		r.desc = strings.ReplaceAll(wanDescription, "WANIPConnection", "WANCommonInterfaceConfig")
		_, err := Map(ctx, UDP, 4000, upnpOptions(t, r))
		if err == nil || !strings.Contains(err.Error(), "no WAN connection service") {
			t.Fatalf("err = %v", err)
		}
	})
	t.Run("public location is refused", func(t *testing.T) {
		r := newUPnPRouter(t)
		r.location = "http://8.8.8.8/desc.xml"
		_, err := Map(ctx, UDP, 4000, upnpOptions(t, r))
		if err == nil || !strings.Contains(err.Error(), "not a local address") {
			t.Fatalf("err = %v", err)
		}
		if n := r.httpHits(); n != 0 {
			t.Fatalf("%d HTTP requests made", n)
		}
	})
}

func TestLocalURL(t *testing.T) {
	for raw, ok := range map[string]bool{
		"http://192.168.1.1:5000/rootDesc.xml": true,
		"http://10.0.0.1/x":                    true,
		"http://169.254.1.1:80/x":              true,
		"http://[fe80::1]:80/x":                true,
		"http://127.0.0.1:1/x":                 true,
		"http://8.8.8.8/x":                     false,
		"http://router.example/x":              false,
		"https://192.168.1.1/x":                false,
		"file:///etc/passwd":                   false,
		"http://[2001:db8::1]/x":               false,
		"://":                                  false,
		"":                                     false,
	} {
		if _, err := localURL(raw); (err == nil) != ok {
			t.Errorf("localURL(%q): err = %v, want ok = %v", raw, err, ok)
		}
	}
}

// TestUPnPParsersRejectGarbage feeds broken input to the text parsers.
func TestUPnPParsersRejectGarbage(t *testing.T) {
	const loc = "http://192.168.1.1:5000/desc.xml"
	for _, in := range []string{"", "not xml", "<root><device>", "<root></root>", wanDescription[:200],
		strings.ReplaceAll(wanDescription, "/ctl", ""), strings.ReplaceAll(wanDescription, "/ctl", "http://8.8.8.8/ctl")} {
		if g, err := parseDescription([]byte(in), loc); err == nil {
			t.Errorf("parseDescription(%q) = %+v, want an error", in, g)
		}
	}
	for _, in := range []string{"", "garbage", "HTTP/1.1 200 OK\r\n", "HTTP/1.1 200 OK\r\nST: upnp:rootdevice\r\nLOCATION: http://10.0.0.1/\r\n\r\n",
		"NOTIFY * HTTP/1.1\r\nLOCATION: http://10.0.0.1/\r\n\r\n"} {
		if got := parseSSDP([]byte(in)); got != "" {
			t.Errorf("parseSSDP(%q) = %q, want none", in, got)
		}
	}
	for _, in := range []string{"", "<a><errorCode>", "<errorCode><b/></errorCode", "\x00\xff"} {
		if got := xmlText([]byte(in), "errorCode"); got != "" {
			t.Errorf("xmlText(%q) = %q, want none", in, got)
		}
	}

	// URLBase wins over LOCATION; without it the control URL is relative to LOCATION.
	g, err := parseDescription([]byte(wanDescription), loc)
	if err != nil || g.control != "http://192.168.1.1:5000/ctl" || !strings.HasSuffix(g.serviceType, "WANIPConnection:1") {
		t.Errorf("parseDescription = %+v, %v", g, err)
	}
	based := strings.Replace(wanDescription, "<device>", "<URLBase>http://192.168.1.1:49152/</URLBase><device>", 1)
	if g, err := parseDescription([]byte(based), loc); err != nil || g.control != "http://192.168.1.1:49152/ctl" {
		t.Errorf("parseDescription with URLBase = %+v, %v", g, err)
	}
}
