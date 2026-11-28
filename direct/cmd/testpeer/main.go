// testpeer is a Pion offerer for tests: it writes its complete offer, waits for
// the answer, opens `rpc`, sends one request and prints the reply header and body length.
package main

import (
	"encoding/binary"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"sync/atomic"
	"time"

	"github.com/pion/webrtc/v4"
)

var rtpSeen atomic.Int64

func main() {
	sdpOut := flag.String("sdp-out", "", "file to write the offer SDP to (default stdout)")
	answerIn := flag.String("answer-in", "", "file to read the answer SDP from (waits for it)")
	typ := flag.String("type", "echo", "request msg_type")
	payload := flag.String("payload", "{}", "request payload, as JSON")
	timeout := flag.Duration("timeout", 20*time.Second, "overall timeout")
	video := flag.Int("video", 0, "receive video instead of sending a request: exit after this many RTP packets")
	tcp := flag.Bool("tcp", false, "ICE over TCP only (a network that blocks UDP)")
	repeat := flag.Int("repeat", 0, "send the request this many times, one after the other (an \"offset\" in the payload advances by its \"length\"), and print bytes and seconds; with -video, video is counted meanwhile")
	afterRTP := flag.Int("after-rtp", 0, "with -repeat and -video: send the first request only after this many RTP packets, and keep the offset fixed, so big replies and video share the link")
	flag.Parse()

	se := webrtc.SettingEngine{}
	if os.Getenv("CARTERKIT_DIRECT_LOOPBACK") == "1" {
		se.SetIncludeLoopbackCandidate(true)
	}
	if *tcp {
		se.SetNetworkTypes([]webrtc.NetworkType{webrtc.NetworkTypeTCP4})
	}
	pc, err := webrtc.NewAPI(webrtc.WithSettingEngine(se)).NewPeerConnection(webrtc.Configuration{})
	must(err)
	dc, err := pc.CreateDataChannel("rpc", nil)
	must(err)
	done := make(chan struct{})
	var pl map[string]any
	var send func()
	sent, got, start := 0, 0, time.Now()
	if *video > 0 {
		_, err := pc.AddTransceiverFromKind(webrtc.RTPCodecTypeVideo,
			webrtc.RTPTransceiverInit{Direction: webrtc.RTPTransceiverDirectionRecvonly})
		must(err)
		pc.OnTrack(func(t *webrtc.TrackRemote, _ *webrtc.RTPReceiver) {
			n := 0
			for {
				if _, _, err := t.ReadRTP(); err != nil {
					return
				}
				n++
				rtpSeen.Store(int64(n))
				if *repeat > 0 && n == *afterRTP {
					start = time.Now()
					send()
				}
				if n == *video && *repeat == 0 {
					fmt.Printf("rtp=%d codec=%s\n", n, t.Codec().MimeType)
					close(done)
					return
				}
			}
		})
	}
	send = func() {
		if off, ok := pl["offset"].(float64); ok && sent > 0 && *afterRTP == 0 {
			l, _ := pl["length"].(float64)
			pl["offset"] = off + l
		}
		sent++
		h, _ := json.Marshal(map[string]any{"id": fmt.Sprintf("t%d", sent), "type": *typ, "payload": pl})
		msg := binary.BigEndian.AppendUint32(nil, uint32(len(h)))
		must(dc.Send(append(msg, h...)))
	}
	dc.OnOpen(func() {
		if *repeat > 0 {
			must(json.Unmarshal([]byte(*payload), &pl))
			if *afterRTP == 0 {
				start = time.Now()
				send()
			}
			return
		}
		if *video > 0 {
			return
		}
		var pl map[string]any
		if err := json.Unmarshal([]byte(*payload), &pl); err != nil {
			fmt.Fprintln(os.Stderr, "bad -payload:", err)
			os.Exit(2)
		}
		h, _ := json.Marshal(map[string]any{"id": "t1", "type": *typ, "payload": pl})
		msg := binary.BigEndian.AppendUint32(nil, uint32(len(h)))
		must(dc.Send(append(msg, h...)))
	})
	dc.OnMessage(func(m webrtc.DataChannelMessage) {
		n := binary.BigEndian.Uint32(m.Data)
		if *repeat > 0 {
			got += len(m.Data) - 4 - int(n)
			if sent < *repeat {
				send()
				return
			}
			fmt.Printf("replies=%d body=%d seconds=%.2f rtp=%d last=%.120s\n", sent, got, time.Since(start).Seconds(), rtpSeen.Load(), m.Data[4:4+n])
			close(done)
			return
		}
		fmt.Printf("%s\nbody=%d\n", m.Data[4:4+n], len(m.Data)-4-int(n))
		close(done)
	})
	off, err := pc.CreateOffer(nil)
	must(err)
	g := webrtc.GatheringCompletePromise(pc)
	must(pc.SetLocalDescription(off))
	<-g
	sdp := pc.LocalDescription().SDP
	if *sdpOut == "" {
		fmt.Println(sdp)
	} else {
		must(os.WriteFile(*sdpOut, []byte(sdp), 0o600))
	}
	deadline := time.Now().Add(*timeout)
	for *answerIn != "" {
		if b, err := os.ReadFile(*answerIn); err == nil && len(b) > 0 {
			must(pc.SetRemoteDescription(webrtc.SessionDescription{Type: webrtc.SDPTypeAnswer, SDP: string(b)}))
			break
		}
		if time.Now().After(deadline) {
			fail("timed out waiting for answer")
		}
		time.Sleep(100 * time.Millisecond)
	}
	select {
	case <-done:
	case <-time.After(time.Until(deadline)):
		fail("timed out waiting for reply")
	}
	pc.Close()
}

func must(err error) {
	if err != nil {
		fail(err.Error())
	}
}

func fail(s string) {
	fmt.Fprintln(os.Stderr, "testpeer:", s)
	os.Exit(1)
}
