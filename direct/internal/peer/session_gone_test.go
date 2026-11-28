package peer

import (
	"context"
	"errors"
	"testing"

	"github.com/pion/webrtc/v4"
)

// A phone whose hub helper was started again sends an ICE restart for a session the new process
// never had. It must hear "session_gone" at once (and dial fresh), not get a second connection
// under the old id that its own half can never match. Seen on an iPhone 11 Pro: 20 s without video.
func TestARestartOfASessionThisProcessNeverHadIsRefused(t *testing.T) {
	m := New(Config{})
	defer m.CloseAll()
	pc, err := webrtc.NewPeerConnection(webrtc.Configuration{})
	if err != nil {
		t.Fatal(err)
	}
	defer pc.Close()
	pc.CreateDataChannel("rpc", nil)
	off, _ := pc.CreateOffer(nil)
	g := webrtc.GatheringCompletePromise(pc)
	pc.SetLocalDescription(off)
	<-g
	sdp := pc.LocalDescription().SDP

	_, err = m.Answer(context.Background(), "old", "p", sdp, Want{Data: true, Restart: true})
	if !errors.Is(err, ErrSessionGone) || ErrorCode(err) != "session_gone" {
		t.Fatalf("restart of an unknown session: err = %v, code %q", err, ErrorCode(err))
	}
	// the same offer as a first dial is answered
	if _, err := m.Answer(context.Background(), "new", "p", sdp, Want{Data: true}); err != nil {
		t.Fatalf("a first offer must still be answered: %v", err)
	}
}
