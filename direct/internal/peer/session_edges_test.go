package peer

import (
	"context"
	"strings"
	"testing"
	"time"
)

// When an offer replaces a session under the same id, the old connection closing is not news
// about the new session: the host must not hear "closed" for an id that is live again.
func TestAReplacedSessionDoesNotReportClosed(t *testing.T) {
	m := New(Config{})
	defer m.CloseAll()
	states := make(chan State, 16)
	m.OnState(func(s State) { states <- s })
	connect(t, m, "s1")
	o2 := newOfferer(t)
	ans, err := m.Answer(context.Background(), "s1", "someone-else", o2.sdp, Want{Data: true})
	if err != nil {
		t.Fatal(err)
	}
	o2.accept(t, ans)
	deadline := time.After(1500 * time.Millisecond)
	for {
		select {
		case s := <-states:
			if s.State == "closed" {
				t.Fatal(`the host heard "closed" for s1 while its new session is live`)
			}
		case <-deadline:
			return
		}
	}
}

// A reply that cannot be sent (too large for one message) must still free the request's slot
// and tell the phone, or 32 such replies make the session answer "busy" for good.
func TestAReplyThatCannotBeSentFreesItsSlot(t *testing.T) {
	m := New(Config{MaxInflight: 2})
	defer m.CloseAll()
	huge := map[string]any{"blob": strings.Repeat("x", MaxMessage)}
	m.OnRPC(func(sid string, h map[string]any, _ []byte) {
		if err := m.Reply(sid, map[string]any{"reply_to": h["id"], "type": "x", "payload": huge}, nil); err == nil {
			t.Error("a reply over the message limit was sent")
		}
	})
	o := connect(t, m, "s1")
	for _, id := range []string{"a", "b", "c", "d"} {
		o.send(t, map[string]any{"id": id, "type": "x", "payload": map[string]any{}}, nil)
		select {
		case d := <-o.msg:
			h, _, _ := decode(d)
			p, _ := h["payload"].(map[string]any)
			if h["reply_to"] != id || p["error"] != "too_large" {
				t.Fatalf("request %s: got %v, want error too_large", id, h)
			}
		case <-time.After(5 * time.Second):
			t.Fatalf("request %s: the phone was told nothing", id)
		}
	}
}
