// carter-direct is the Pion sidecar: it speaks framed IPC on stdin/stdout.
// stdout carries frames only; all logging goes out as `log` frames.
package main

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"os/signal"
	"sync"
	"syscall"
	"time"

	"github.com/Mariner10/carterkit/direct/internal/camera"
	"github.com/Mariner10/carterkit/direct/internal/ipc"
	"github.com/Mariner10/carterkit/direct/internal/netwatch"
	"github.com/Mariner10/carterkit/direct/internal/peer"
)

const version = "1"

var (
	wmu sync.Mutex
	out io.Writer = os.Stdout
)

func send(h map[string]any, body []byte) {
	wmu.Lock()
	defer wmu.Unlock()
	_ = ipc.WriteFrame(out, h, body)
}

func logf(level, msg string) { send(map[string]any{"op": "log", "level": level, "msg": msg}, nil) }

func str(h map[string]any, k string) string { s, _ := h[k].(string); return s }

// openNet binds the fixed port once and starts watching the network. A port that cannot be
// bound is not fatal: sessions then use a port of their own each, as before.
func openNet(mgr *peer.Manager, port int, tcp, portMap bool, stun []string) (*peer.Net, context.CancelFunc) {
	n, err := peer.OpenNet(port, tcp)
	if err != nil {
		logf("warn", "fixed port not available ("+err.Error()+"): using a port per session; the router cannot forward those")
		return nil, nil
	}
	mgr.SetNet(n)
	ctx, cancel := context.WithCancel(context.Background())
	go netwatch.Watch(ctx, n, netwatch.Options{STUN: stun, PortMap: portMap}, func(r netwatch.Report) {
		send(r.Frame(), nil)
	})
	return n, cancel
}

func main() {
	if len(os.Args) > 1 && os.Args[1] == "--doctor" {
		doctor(os.Args[2:])
	}
	var (
		fixed     *peer.Net
		stopWatch context.CancelFunc
		netTried  bool
	)
	mgr := peer.New(peer.Config{})
	cams := camera.NewRegistry()
	mgr.SetCameras(cams)
	cams.OnStatus(func(id, st string) {
		send(map[string]any{"op": "camera_status", "id": id, "status": st}, nil)
	})
	mgr.OnRPC(func(s string, h map[string]any, b []byte) {
		send(map[string]any{"op": "rpc_request", "session": s, "header": h}, b)
	})
	mgr.OnState(func(st peer.State) {
		send(map[string]any{"op": "session", "session": st.Session, "state": st.State, "path": st.Path,
			"pair": st.Pair, "reason": st.Reason}, nil)
	})
	shutdown := func() { // sessions first, then encoders, so no ffmpeg outlives the sidecar
		mgr.CloseAll()
		cams.StopAll()
		if stopWatch != nil { // removes the router mappings
			stopWatch()
			time.Sleep(300 * time.Millisecond)
		}
		if fixed != nil {
			fixed.Close()
		}
	}
	sig := make(chan os.Signal, 1)
	signal.Notify(sig, syscall.SIGTERM, os.Interrupt)
	go func() {
		<-sig
		shutdown()
		os.Exit(0)
	}()
	send(map[string]any{"op": "ready", "version": version}, nil)

	for {
		h, body, err := ipc.ReadFrame(os.Stdin)
		if err != nil {
			shutdown()
			return
		}
		switch str(h, "op") {
		case "config":
			var cfg peer.Config
			if arr, ok := h["ice_servers"].([]any); ok {
				for _, e := range arr {
					if m, ok := e.(map[string]any); ok {
						switch u := m["urls"].(type) {
						case string:
							cfg.ICEServers = append(cfg.ICEServers, u)
						case []any:
							for _, x := range u {
								if s, ok := x.(string); ok {
									cfg.ICEServers = append(cfg.ICEServers, s)
								}
							}
						}
					}
				}
			}
			if v, ok := h["gather_timeout_ms"].(float64); ok {
				cfg.GatherTimeout = time.Duration(v) * time.Millisecond
			}
			if v, ok := h["max_inflight"].(float64); ok {
				cfg.MaxInflight = int(v)
			}
			mgr.SetConfig(cfg)
			if port, ok := h["udp_port"].(float64); ok && port > 0 && !netTried {
				netTried = true // once per process: the port does not change under live sessions
				tcp, _ := h["tcp"].(bool)
				portMap, _ := h["port_map"].(bool)
				fixed, stopWatch = openNet(mgr, int(port), tcp, portMap, cfg.ICEServers)
			}
			if arr, ok := h["cameras"].([]any); ok {
				for _, e := range arr {
					if m, ok := e.(map[string]any); ok {
						cams.Add(str(m, "id"), str(m, "url"), str(m, "name"))
					}
				}
			}
		case "offer":
			go func(h map[string]any) {
				sid := str(h, "session")
				var want peer.Want
				if raw, err := json.Marshal(h["want"]); err == nil {
					_ = json.Unmarshal(raw, &want)
				}
				ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
				defer cancel()
				sdp, err := mgr.Answer(ctx, sid, str(h, "peer"), str(h, "sdp"), want)
				if err != nil {
					logf("warn", "answer failed: "+err.Error())
					send(map[string]any{"op": "error", "session": sid, "code": peer.ErrorCode(err)}, nil)
					return
				}
				send(map[string]any{"op": "answer", "session": sid, "sdp": sdp}, nil)
			}(h)
		case "close":
			mgr.Close(str(h, "session"))
		case "rpc_reply":
			rh, _ := h["header"].(map[string]any)
			if err := mgr.Reply(str(h, "session"), rh, body); err != nil {
				logf("debug", "reply dropped: "+err.Error())
			}
		case "camera_add", "camera_remove":
			if str(h, "op") == "camera_add" {
				cams.Add(str(h, "id"), str(h, "url"), str(h, "name"))
			} else {
				cams.Remove(str(h, "id"))
			}
		}
	}
}
