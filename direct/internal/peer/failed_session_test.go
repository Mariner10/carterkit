package peer

import (
	"context"
	"sync/atomic"
	"testing"
	"time"

	"github.com/pion/webrtc/v4"
)

type countingCamera struct {
	track    *webrtc.TrackLocalStaticRTP
	released atomic.Int32
}

func (c *countingCamera) Track(id string) (*webrtc.TrackLocalStaticRTP, func(), error) {
	return c.track, func() { c.released.Add(1) }, nil
}

// A phone that vanishes (the app is killed, the phone leaves the network) never sends a close.
// ICE fails; some time later the session must be gone and its camera given back, or the camera's
// encoder runs for a viewer that no longer exists until the sidecar restarts.
func TestAFailedSessionGivesItsCameraBack(t *testing.T) {
	track, err := webrtc.NewTrackLocalStaticRTP(testH264, "cam", "cam")
	if err != nil {
		t.Fatal(err)
	}
	cam := &countingCamera{track: track}
	m := New(Config{FailedGrace: 200 * time.Millisecond, tune: func(se *webrtc.SettingEngine) {
		se.SetICETimeouts(300*time.Millisecond, 600*time.Millisecond, 100*time.Millisecond)
	}})
	defer m.CloseAll()
	m.SetCameras(cam)
	states := make(chan State, 8)
	m.OnState(func(s State) { states <- s })

	pc, err := webrtc.NewPeerConnection(webrtc.Configuration{})
	if err != nil {
		t.Fatal(err)
	}
	pc.CreateDataChannel("rpc", nil)
	pc.AddTransceiverFromKind(webrtc.RTPCodecTypeVideo,
		webrtc.RTPTransceiverInit{Direction: webrtc.RTPTransceiverDirectionRecvonly})
	off, _ := pc.CreateOffer(nil)
	g := webrtc.GatheringCompletePromise(pc)
	pc.SetLocalDescription(off)
	<-g
	sdp := pc.LocalDescription().SDP
	pc.Close() // the phone is gone before the answer reaches it

	if _, err := m.Answer(context.Background(), "s1", "p", sdp, Want{Video: []string{"cam"}, Data: true}); err != nil {
		t.Fatal(err)
	}
	seen := map[string]bool{}
	deadline := time.After(15 * time.Second)
	for !seen["closed"] {
		select {
		case s := <-states:
			seen[s.State] = true
		case <-deadline:
			m.mu.Lock()
			_, still := m.sessions["s1"]
			m.mu.Unlock()
			t.Fatalf("states seen %v; session still held: %v; camera released %d times",
				seen, still, cam.released.Load())
		}
	}
	if !seen["failed"] {
		t.Fatal("the host never heard that the session failed")
	}
	m.mu.Lock()
	_, still := m.sessions["s1"]
	m.mu.Unlock()
	if still || cam.released.Load() != 1 {
		t.Fatalf("session still held: %v; camera released %d times, want 1", still, cam.released.Load())
	}
}
