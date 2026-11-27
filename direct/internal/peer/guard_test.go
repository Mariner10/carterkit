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
