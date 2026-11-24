package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/Mariner10/carterkit/direct/internal/netwatch"
	"github.com/Mariner10/carterkit/direct/internal/peer"
)

// doctor prints one JSON object saying what this network allows, then exits. It opens the
// fixed port and asks the STUN servers what they see. It asks nothing of the router.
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
		"mapping": "unknown", "filtering": "unknown"}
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
		rep["mapping"] = peer.MappingPattern(mapped)
		rep["filtering"] = n.ProbeFiltering(ctx, stun, 1500*time.Millisecond)
	}

	out, _ := json.Marshal(rep)
	fmt.Println(string(out))
	os.Exit(0)
}
