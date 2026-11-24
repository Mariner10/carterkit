package portmap

import (
	"bufio"
	"bytes"
	"context"
	"encoding/xml"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"strconv"
	"strings"
	"time"
)

const (
	ssdpTarget  = "urn:schemas-upnp-org:device:InternetGatewayDevice:1"
	maxHTTPBody = 256 << 10
)

// igd is the WAN connection service of a discovered router.
type igd struct {
	control     string // absolute control URL
	serviceType string
}

// localURL parses raw and accepts it only when it is plain http to a
// private, loopback or link-local IP address. Routers are on the LAN; a
// reply that points anywhere else is not followed.
func localURL(raw string) (*url.URL, error) {
	u, err := url.Parse(raw)
	if err != nil {
		return nil, fmt.Errorf("bad URL %q", raw)
	}
	ip, err := netip.ParseAddr(u.Hostname())
	if err != nil || u.Scheme != "http" {
		return nil, fmt.Errorf("refused URL %q: not http to an IP address", raw)
	}
	if ip = ip.Unmap(); !ip.IsPrivate() && !ip.IsLoopback() && !ip.IsLinkLocalUnicast() {
		return nil, fmt.Errorf("refused URL %q: not a local address", raw)
	}
	return u, nil
}

// parseSSDP returns the LOCATION of an SSDP response from a gateway
// device or one of its WAN services, or "" for anything else.
func parseSSDP(pkt []byte) string {
	resp, err := http.ReadResponse(bufio.NewReader(bytes.NewReader(pkt)), nil)
	if err != nil {
		return ""
	}
	resp.Body.Close()
	st := resp.Header.Get("ST")
	for _, want := range []string{"device:InternetGatewayDevice:1", "device:InternetGatewayDevice:2",
		"service:WANIPConnection:1", "service:WANIPConnection:2", "service:WANPPPConnection:1"} {
		if st == "urn:schemas-upnp-org:"+want {
			return resp.Header.Get("Location")
		}
	}
	return ""
}

// xmlDevice mirrors the nested device tree of a UPnP description.
type xmlDevice struct {
	Services []struct {
		Type    string `xml:"serviceType"`
		Control string `xml:"controlURL"`
	} `xml:"serviceList>service"`
	Devices []xmlDevice `xml:"deviceList>device"`
}

// wanService walks the tree for the first WAN connection service.
func (d xmlDevice) wanService() (igd, bool) {
	for _, s := range d.Services {
		switch strings.TrimSpace(s.Type) {
		case "urn:schemas-upnp-org:service:WANIPConnection:1",
			"urn:schemas-upnp-org:service:WANIPConnection:2",
			"urn:schemas-upnp-org:service:WANPPPConnection:1":
			return igd{control: strings.TrimSpace(s.Control), serviceType: strings.TrimSpace(s.Type)}, true
		}
	}
	for _, sub := range d.Devices {
		if g, ok := sub.wanService(); ok {
			return g, true
		}
	}
	return igd{}, false
}

// parseDescription finds the WAN connection service in a description
// document fetched from location and makes its control URL absolute.
func parseDescription(body []byte, location string) (igd, error) {
	var root struct {
		URLBase string    `xml:"URLBase"`
		Device  xmlDevice `xml:"device"`
	}
	if err := xml.Unmarshal(body, &root); err != nil {
		return igd{}, fmt.Errorf("bad description: %w", err)
	}
	g, ok := root.Device.wanService()
	if !ok || g.control == "" {
		return igd{}, errors.New("description has no WAN connection service")
	}
	base, err := url.Parse(location)
	if b := strings.TrimSpace(root.URLBase); b != "" {
		base, err = url.Parse(b)
	}
	if err != nil {
		return igd{}, fmt.Errorf("bad base URL: %w", err)
	}
	ref, err := url.Parse(g.control)
	if err != nil {
		return igd{}, fmt.Errorf("bad control URL %q", g.control)
	}
	u, err := localURL(base.ResolveReference(ref).String())
	if err != nil {
		return igd{}, err
	}
	g.control = u.String()
	return g, nil
}

// xmlText returns the text of the first element named name, at any depth.
func xmlText(body []byte, name string) string {
	dec := xml.NewDecoder(bytes.NewReader(body))
	for {
		tok, err := dec.Token()
		if err != nil {
			return ""
		}
		if start, ok := tok.(xml.StartElement); ok && start.Name.Local == name {
			var text string
			if dec.DecodeElement(&text, &start) != nil {
				return ""
			}
			return strings.TrimSpace(text)
		}
	}
}

// httpDo runs one HTTP call bounded by timeout and returns the status and
// at most maxHTTPBody bytes of the body. Redirects are not followed and
// no proxy is used: the peer is a device on the LAN.
func httpDo(ctx context.Context, timeout time.Duration, req *http.Request) (int, []byte, error) {
	ctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	client := &http.Client{
		Transport:     &http.Transport{DisableKeepAlives: true},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
	resp, err := client.Do(req.WithContext(ctx))
	if err != nil {
		return 0, nil, err
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(io.LimitReader(resp.Body, maxHTTPBody))
	return resp.StatusCode, body, err
}

// upnpDiscover finds the router with SSDP and reads its description.
func upnpDiscover(ctx context.Context, o Options) (igd, error) {
	to, err := net.ResolveUDPAddr("udp4", o.SSDPAddr)
	if err != nil {
		return igd{}, err
	}
	search := "M-SEARCH * HTTP/1.1\r\nHOST: " + o.SSDPAddr + "\r\nMAN: \"ssdp:discover\"\r\nMX: 1\r\nST: " + ssdpTarget + "\r\n\r\n"
	var loc *url.URL
	var refused error
	_, err = exchange(ctx, to.AddrPort(), o.Timeout, []byte(search), true, func(pkt []byte) bool {
		raw := parseSSDP(pkt)
		if raw == "" {
			return false
		}
		loc, refused = localURL(raw)
		return refused == nil
	})
	if err != nil {
		if refused != nil && errors.Is(err, errNoReply) {
			return igd{}, refused
		}
		return igd{}, err
	}
	req, err := http.NewRequest("GET", loc.String(), nil)
	if err != nil {
		return igd{}, err
	}
	status, body, err := httpDo(ctx, o.Timeout, req)
	if err != nil {
		return igd{}, err
	}
	if status != http.StatusOK {
		return igd{}, fmt.Errorf("description: HTTP %d", status)
	}
	return parseDescription(body, loc.String())
}

// soap calls one action on the WAN connection service and returns the
// response body. A SOAP fault comes back as a *refusedError.
func soap(ctx context.Context, o Options, g igd, action string, args ...string) ([]byte, error) {
	var b strings.Builder
	b.WriteString(`<?xml version="1.0"?>` + "\r\n" +
		`<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>`)
	fmt.Fprintf(&b, `<u:%s xmlns:u="%s">`, action, g.serviceType)
	for i := 0; i+1 < len(args); i += 2 {
		fmt.Fprintf(&b, "<%s>", args[i])
		xml.EscapeText(&b, []byte(args[i+1]))
		fmt.Fprintf(&b, "</%s>", args[i])
	}
	fmt.Fprintf(&b, `</u:%s></s:Body></s:Envelope>`, action)
	req, err := http.NewRequest("POST", g.control, strings.NewReader(b.String()))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", `text/xml; charset="utf-8"`)
	req.Header["SOAPAction"] = []string{`"` + g.serviceType + "#" + action + `"`}
	status, body, err := httpDo(ctx, o.Timeout, req)
	if err != nil {
		return nil, err
	}
	if status != http.StatusOK {
		code, err := strconv.Atoi(xmlText(body, "errorCode"))
		if err != nil {
			return nil, fmt.Errorf("%s: HTTP %d", action, status)
		}
		return nil, &refusedError{code: code, text: xmlText(body, "errorDescription")}
	}
	return body, nil
}

func upnpProto(p Protocol) string { return strings.ToUpper(string(p)) }

// upnpExternalIP asks the router for its public address.
func upnpExternalIP(ctx context.Context, o Options, g igd) (netip.Addr, error) {
	body, err := soap(ctx, o, g, "GetExternalIPAddress")
	if err != nil {
		return netip.Addr{}, err
	}
	ip, err := netip.ParseAddr(xmlText(body, "NewExternalIPAddress"))
	if err != nil {
		return netip.Addr{}, errors.New("no external address in reply")
	}
	return ip, nil
}
