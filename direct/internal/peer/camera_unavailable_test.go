package peer

import (
	"context"
	"fmt"
	"testing"
	"time"

	"github.com/pion/rtp"
	"github.com/pion/webrtc/v4"
)

var testH264 = webrtc.RTPCodecCapability{MimeType: webrtc.MimeTypeH264, ClockRate: 90000,
	SDPFmtpLine: "level-asymmetry-allowed=1;packetization-mode=1;profile-level-id=42e01f"}

// oneGoodCamera has a camera that works ("ok") and one that cannot start ("broken": for
// example it needs ffmpeg and the machine has none).
type oneGoodCamera struct{ ok *webrtc.TrackLocalStaticRTP }

func (c *oneGoodCamera) Track(id string) (*webrtc.TrackLocalStaticRTP, func(), error) {
	switch id {
	case "ok":
		return c.ok, func() {}, nil
	case "broken":
		return nil, nil, fmt.Errorf("needs_ffmpeg: %w", ErrCameraUnavailable)
	}
	return nil, nil, ErrUnknownCamera
}

// The app asks for every camera the hub lists, in one offer. A camera that cannot start must
// not take the whole link down (the rpc channel carries hub audio, the other cameras play),
// and the working camera must still arrive on ITS video line: the app maps lines to cameras
// by their order.
func TestOneCameraThatCannotStartDoesNotFailTheLink(t *testing.T) {
	ok, err := webrtc.NewTrackLocalStaticRTP(testH264, "ok", "ok")
	if err != nil {
		t.Fatal(err)
	}
	m := New(Config{})
	m.SetCameras(&oneGoodCamera{ok: ok})
	defer m.CloseAll()

	pc, err := webrtc.NewPeerConnection(webrtc.Configuration{})
	if err != nil {
		t.Fatal(err)
	}
	defer pc.Close()
	dc, _ := pc.CreateDataChannel("rpc", nil)
	up := make(chan struct{})
	dc.OnOpen(func() { close(up) })
	var lines []*webrtc.RTPTransceiver
	for range 2 {
		tr, err := pc.AddTransceiverFromKind(webrtc.RTPCodecTypeVideo,
			webrtc.RTPTransceiverInit{Direction: webrtc.RTPTransceiverDirectionRecvonly})
		if err != nil {
			t.Fatal(err)
		}
		lines = append(lines, tr)
	}
	got := make(chan int, 4)
	pc.OnTrack(func(tr *webrtc.TrackRemote, r *webrtc.RTPReceiver) {
		if _, _, err := tr.ReadRTP(); err != nil {
			return
		}
		for i, l := range lines {
			if l.Receiver() == r {
				got <- i
			}
		}
	})
	off, _ := pc.CreateOffer(nil)
	g := webrtc.GatheringCompletePromise(pc)
	pc.SetLocalDescription(off)
	<-g

	ans, err := m.Answer(context.Background(), "s1", "p", pc.LocalDescription().SDP,
		Want{Video: []string{"broken", "ok"}, Data: true})
	if err != nil {
		t.Fatalf("the answer failed (code %q): %v", ErrorCode(err), err)
	}
	if err := pc.SetRemoteDescription(webrtc.SessionDescription{Type: webrtc.SDPTypeAnswer, SDP: ans}); err != nil {
		t.Fatal(err)
	}
	select {
	case <-up:
	case <-time.After(10 * time.Second):
		t.Fatal("data channel did not open")
	}
	stop := make(chan struct{})
	defer close(stop)
	go func() {
		for seq := uint16(0); ; seq++ {
			select {
			case <-stop:
				return
			case <-time.After(20 * time.Millisecond):
				ok.WriteRTP(&rtp.Packet{Header: rtp.Header{Version: 2, SequenceNumber: seq,
					Timestamp: uint32(seq) * 3000}, Payload: []byte{0x65, 1, 2, 3}})
			}
		}
	}()
	select {
	case i := <-got:
		if i != 1 {
			t.Fatalf("the working camera arrived on video line %d, want line 1 (its place in the request)", i)
		}
	case <-time.After(10 * time.Second):
		t.Fatal("no video from the working camera")
	}
}
