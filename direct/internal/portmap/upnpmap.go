package portmap

import (
	"context"
	"errors"
	"net/netip"
	"net/url"
	"strconv"
	"time"
)

// UPnP fault codes that have a known way around them.
const (
	upnpConflict      = 718 // ConflictInMappingEntry
	upnpPermanentOnly = 725 // OnlyPermanentLeasesSupported
)

// upnpLocalIP returns the address the router should forward to: the
// configured one, else the local address used to reach the control URL.
func upnpLocalIP(o Options, g igd) (netip.Addr, error) {
	if o.LocalIP.IsValid() {
		return o.LocalIP, nil
	}
	u, err := url.Parse(g.control)
	if err != nil {
		return netip.Addr{}, err
	}
	host, err := netip.ParseAddr(u.Hostname())
	if err != nil {
		return netip.Addr{}, err
	}
	return localIPToward(host.Unmap())
}

// upnpMap adds a port mapping. A router that only takes permanent leases
// gets one retry with lease 0; a port conflict gets one retry on the
// internal port plus one.
func upnpMap(ctx context.Context, o Options, proto Protocol, internal, external int) (Mapping, error) {
	g, err := upnpDiscover(ctx, o)
	if err != nil {
		return Mapping{}, err
	}
	local, err := upnpLocalIP(o, g)
	if err != nil {
		return Mapping{}, err
	}
	lease := int(o.Lifetime / time.Second)
	triedPermanent, triedNextPort := false, false
	for {
		_, err = soap(ctx, o, g, "AddPortMapping",
			"NewRemoteHost", "",
			"NewExternalPort", strconv.Itoa(external),
			"NewProtocol", upnpProto(proto),
			"NewInternalPort", strconv.Itoa(internal),
			"NewInternalClient", local.String(),
			"NewEnabled", "1",
			"NewPortMappingDescription", o.Description,
			"NewLeaseDuration", strconv.Itoa(lease))
		var fault *refusedError
		switch {
		case err == nil:
			m := Mapping{Method: "upnp", Protocol: proto, InternalPort: internal,
				ExternalPort: external, Lifetime: o.Lifetime}
			// The mapping stands even if the address lookup fails, so a
			// failure here leaves ExternalIP unset instead of failing Map.
			m.ExternalIP, _ = upnpExternalIP(ctx, o, g)
			return m, nil
		case !errors.As(err, &fault):
			return Mapping{}, err
		case fault.code == upnpPermanentOnly && !triedPermanent:
			triedPermanent, lease = true, 0
		case fault.code == upnpConflict && !triedNextPort && internal < 65535:
			triedNextPort, external = true, internal+1
		default:
			return Mapping{}, err
		}
	}
}

// upnpUnmap deletes the mapping m from the router.
func upnpUnmap(ctx context.Context, o Options, m Mapping) error {
	g, err := upnpDiscover(ctx, o)
	if err != nil {
		return err
	}
	_, err = soap(ctx, o, g, "DeletePortMapping",
		"NewRemoteHost", "",
		"NewExternalPort", strconv.Itoa(m.ExternalPort),
		"NewProtocol", upnpProto(m.Protocol))
	return err
}

// upnpProbe checks that a router answers discovery and a harmless query.
func upnpProbe(ctx context.Context, o Options) error {
	g, err := upnpDiscover(ctx, o)
	if err != nil {
		return err
	}
	_, err = upnpExternalIP(ctx, o, g)
	return err
}
