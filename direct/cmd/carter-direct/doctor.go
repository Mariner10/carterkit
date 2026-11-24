package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net/netip"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/Mariner10/carterkit/direct/internal/netwatch"
	"github.com/Mariner10/carterkit/direct/internal/peer"
	"github.com/Mariner10/carterkit/direct/internal/portmap"
)

// doctor prints one JSON object saying what this network allows, then exits. It opens the
// fixed port, asks the STUN servers what they see, asks the router whether it forwards ports
// (and proves it with a one-minute mapping that it removes again).
func doctor(args []string) {
	port, stun := 47816, []string{}
	for i := 0; i+1 < len(args); i += 2 {
		switch args[i] {
		case "--port":
			if v, err := strconv.Atoi(args[i+1]); err == nil {
				port = v
			}
		case "--stun":
			for _, u := range strings.Split(args[i+1], ",") {
				if u != "" {
					stun = append(stun, u)
				}
			}
		}
	}
	local := netwatch.LocalIPv4()
	rep := map[string]any{"version": version, "port": port, "udp": false, "tcp": false,
		"ipv6": false, "busy": false, "local": "", "stun": []string{}, "nat": "unknown",
		"portmap": map[string]string{}, "mapping": nil}
	if local.IsValid() {
		rep["local"] = local.String()
	}
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()

	n, err := peer.OpenNet(port, true)
	if err != nil { // a running hub holds the port: look at the network from a temporary one
		rep["busy"] = true
		n, err = peer.OpenNet(0, true)
	}
	if err == nil {
		defer n.Close()
		rep["udp"], rep["tcp"] = true, n.HasTCP()
		rep["ipv6"] = n.HasIPv6() && netwatch.GlobalIPv6()
		mapped := n.ProbeSTUN(ctx, stun, 2*time.Second)
		seen := make([]string, 0, len(mapped))
		for _, m := range mapped {
			seen = append(seen, m.String())
		}
		rep["stun"], rep["nat"] = seen, peer.ClassifyNAT(local, mapped)
	}

	opt := portmap.Options{Lifetime: time.Minute}
	rep["portmap"] = portmap.Probe(ctx, opt)
	if m, err := portmap.Map(ctx, "udp", port, opt); err == nil {
		rep["mapping"] = map[string]any{"method": m.Method,
			"external": netip.AddrPortFrom(m.ExternalIP, uint16(m.ExternalPort)).String(),
			"public":   netwatch.IsPublic(m.ExternalIP)}
		if rep["busy"] == false { // never remove a mapping a running hub is using
			_ = portmap.Unmap(ctx, m, opt)
		}
	}
	out, _ := json.Marshal(rep)
	fmt.Println(string(out))
	os.Exit(0)
}
