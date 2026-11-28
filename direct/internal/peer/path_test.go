package peer

import (
	"testing"

	"github.com/pion/webrtc/v4"
)

// A phone that reaches the hub over TCP (or from behind the hub's own filter) shows up as a
// peer-reflexive candidate: its address, seen by the hub itself, still says where it is.
func TestPathIsLanForAPrivateAddressHoweverItWasLearned(t *testing.T) {
	cases := []struct {
		typ  webrtc.ICECandidateType
		addr string
		want string
	}{
		{webrtc.ICECandidateTypeHost, "192.168.1.20", "lan"},
		{webrtc.ICECandidateTypePrflx, "10.10.10.185", "lan"},
		{webrtc.ICECandidateTypePrflx, "127.0.0.1", "lan"},
		{webrtc.ICECandidateTypePrflx, "fe80::1", "lan"},
		{webrtc.ICECandidateTypePrflx, "203.0.113.7", "internet"},
		{webrtc.ICECandidateTypeSrflx, "203.0.113.7", "internet"},
		{webrtc.ICECandidateTypeSrflx, "10.0.0.7", "internet"}, // told by the phone, not seen: no proof
		{webrtc.ICECandidateTypeRelay, "10.0.0.7", "internet"},
		{webrtc.ICECandidateTypeHost, "not-an-address.local", "internet"},
	}
	for _, c := range cases {
		if got := pathFor(c.typ, c.addr); got != c.want {
			t.Errorf("pathFor(%v, %s) = %s, want %s", c.typ, c.addr, got, c.want)
		}
	}
}
