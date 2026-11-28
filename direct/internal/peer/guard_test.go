package peer

import (
	"net"
	"os"
	"sync"
	"testing"
	"time"
)

// stuckConn is a socket whose sends never complete, as a UDP send on macOS can (seen on the
// IPv6 socket of the fixed port: the write parks waiting for the socket to become writable).
// Like a real socket it gives up at its write deadline; with none it waits for good.
type stuckConn struct {
	net.PacketConn
	mu       sync.Mutex
	deadline time.Time
}

func (s *stuckConn) SetWriteDeadline(t time.Time) error {
	s.mu.Lock()
	s.deadline = t
	s.mu.Unlock()
	return nil
}

func (s *stuckConn) WriteTo(p []byte, _ net.Addr) (int, error) {
	for {
		s.mu.Lock()
		d := s.deadline
		s.mu.Unlock()
		if !d.IsZero() && time.Now().After(d) {
			return 0, os.ErrDeadlineExceeded
		}
		time.Sleep(time.Millisecond)
	}
}

// Every ICE check of a session is sent from one loop. A send that never returns stops that
// loop, and with it the answer to the phone's offer (the hub then never answers at all: what
// a Mac hub did). A send from the fixed port is bounded, and a packet that cannot go out in
// time is dropped as a lossy network would drop it.
func TestASendThatCannotCompleteDoesNotHoldTheLoop(t *testing.T) {
	c := guard(&stuckConn{})
	done := make(chan error, 1)
	go func() {
		n, err := c.WriteTo([]byte("ping"), &net.UDPAddr{IP: net.IPv6loopback, Port: 9})
		if err == nil && n != 4 {
			err = os.ErrInvalid
		}
		done <- err
	}()
	select {
	case err := <-done:
		if err != nil {
			t.Fatalf("a dropped packet must look sent, got %v", err)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("the send never returned")
	}
}

// halfStuckConn parks sends to one address and delivers the rest at once, as a per-app network
// filter does when it holds some flows of a socket and not others.
type halfStuckConn struct {
	stuckConn
	held  string
	tries int
	sent  int
}

func (h *halfStuckConn) WriteTo(p []byte, a net.Addr) (int, error) {
	if a.String() == h.held {
		h.tries++
		return h.stuckConn.WriteTo(p, a)
	}
	h.sent++
	return len(p), nil
}

// Each parked send costs the loop its 50 ms. With many checks going to held addresses the loop
// crawled, and the pair that does work (TCP, or loopback) took up to 10 s to connect on a Mac hub:
// as long as the phone waits. An address whose send just parked is skipped for a moment, so the
// loop keeps its pace; the others are not touched.
func TestAHeldAddressDoesNotSlowTheOthers(t *testing.T) {
	held := &net.UDPAddr{IP: net.ParseIP("10.0.0.9"), Port: 5000}
	open := &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1), Port: 5001}
	inner := &halfStuckConn{held: held.String()}
	c := guard(inner)
	start := time.Now()
	for i := 0; i < 40; i++ {
		if _, err := c.WriteTo([]byte("check"), held); err != nil {
			t.Fatal(err)
		}
		if n, err := c.WriteTo([]byte("check"), open); err != nil || n != 5 {
			t.Fatalf("an open address must still be sent to: %d %v", n, err)
		}
	}
	if took := time.Since(start); took > 500*time.Millisecond {
		t.Fatalf("40 sends to a held address took %v: every one waited", took)
	}
	if inner.sent != 40 {
		t.Fatalf("%d of 40 packets reached the open address", inner.sent)
	}
	// it is tried again later: a filter may let go
	time.Sleep(heldPause + 20*time.Millisecond)
	before := inner.tries
	_, _ = c.WriteTo([]byte("check"), held)
	if inner.tries != before+1 {
		t.Fatal("a held address is never tried again")
	}
}
