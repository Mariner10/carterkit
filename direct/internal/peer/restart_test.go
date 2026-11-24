package peer

import (
	"context"
	"regexp"
	"testing"
	"time"

	"github.com/pion/webrtc/v4"
)

var ufragRe = regexp.MustCompile(`a=ice-ufrag:(\S+)`)

// restartOffer makes the offerer's next offer an ICE restart, gathered in full.
func restartOffer(t *testing.T, o *offerer) string {
	t.Helper()
	off, err := o.pc.CreateOffer(&webrtc.OfferOptions{ICERestart: true})
	if err != nil {
		t.Fatal(err)
	}
	done := make(chan struct{}, 1)
	o.pc.OnICEGatheringStateChange(func(s webrtc.ICEGatheringState) {
		if s == webrtc.ICEGatheringStateComplete {
			select {
			case done <- struct{}{}:
			default:
			}
		}
	})
	if err := o.pc.SetLocalDescription(off); err != nil {
		t.Fatal(err)
	}
	select {
	case <-done:
	case <-time.After(3 * time.Second):
	}
	return o.pc.LocalDescription().SDP
}

// A second offer for a live session from the same peer is an ICE restart: the same
// PeerConnection answers with fresh credentials and the data channel keeps working.
func TestRestartKeepsTheSessionAndItsDataChannel(t *testing.T) {
	m := New(Config{})
	defer m.CloseAll()
	got := make(chan string, 4)
	m.OnRPC(func(sid string, h map[string]any, _ []byte) {
		id, _ := h["id"].(string)
		got <- id
	})
	o := newOfferer(t)
	ans1, err := m.Answer(context.Background(), "s1", "peer1", o.sdp, Want{Data: true})
	if err != nil {
		t.Fatal(err)
	}
	o.accept(t, ans1)
	m.mu.Lock()
	before := m.sessions["s1"]
	m.mu.Unlock()

	ans2, err := m.Answer(context.Background(), "s1", "peer1", restartOffer(t, o), Want{Data: true})
	if err != nil {
		t.Fatal(err)
	}
	m.mu.Lock()
	after := m.sessions["s1"]
	m.mu.Unlock()
	if after != before || after.pc != before.pc {
		t.Fatal("a restart offer built a new session instead of renegotiating the live one")
	}
	u1, u2 := ufragRe.FindStringSubmatch(ans1), ufragRe.FindStringSubmatch(ans2)
	if u1 == nil || u2 == nil || u1[1] == u2[1] {
		t.Fatalf("the restart answer must carry new ICE credentials (%v, %v)", u1, u2)
	}
	if err := o.pc.SetRemoteDescription(webrtc.SessionDescription{Type: webrtc.SDPTypeAnswer, SDP: ans2}); err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(10 * time.Second)
	for o.pc.ICEConnectionState() != webrtc.ICEConnectionStateConnected &&
		o.pc.ICEConnectionState() != webrtc.ICEConnectionStateCompleted {
		if time.Now().After(deadline) {
			t.Fatalf("ice did not reconnect after the restart: %v", o.pc.ICEConnectionState())
		}
		time.Sleep(20 * time.Millisecond)
	}
	if o.dc.ReadyState() != webrtc.DataChannelStateOpen {
		t.Fatalf("the data channel did not survive the restart: %v", o.dc.ReadyState())
	}
	o.send(t, map[string]any{"id": "after-restart", "type": "echo", "payload": map[string]any{}}, nil)
	select {
	case id := <-got:
		if id != "after-restart" {
			t.Fatalf("got %q", id)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("no rpc after the restart")
	}
}

// An offer for the same session id from another peer never touches the live session's
// connection: it replaces the session (the hub has already refused it one layer up).
func TestAnotherPeerDoesNotRenegotiate(t *testing.T) {
	m := New(Config{})
	defer m.CloseAll()
	connect(t, m, "s1")
	m.mu.Lock()
	before := m.sessions["s1"]
	m.mu.Unlock()
	o2 := newOfferer(t)
	if _, err := m.Answer(context.Background(), "s1", "someone-else", o2.sdp, Want{Data: true}); err != nil {
		t.Fatal(err)
	}
	m.mu.Lock()
	after := m.sessions["s1"]
	m.mu.Unlock()
	if after == before {
		t.Fatal("another peer's offer reused the live session")
	}
}
