package portmap

import (
	"context"
	"sync"
	"time"
)

// minRenew is the shortest wait between two requests made by a Keeper.
var minRenew = 30 * time.Second

// Keeper keeps a mapping alive. It asks again at half the granted
// lifetime and removes the mapping on Close.
type Keeper struct {
	cancel context.CancelFunc
	done   chan struct{}

	mu   sync.Mutex
	cur  Mapping
	have bool
}

// Keep starts a Keeper for internalPort. onChange is called from the
// Keeper's goroutine when the external address, port or method changes,
// and with Mapping{} when the mapping is lost. It may be nil.
func Keep(ctx context.Context, proto Protocol, internalPort int, opt Options, onChange func(Mapping)) *Keeper {
	ctx, cancel := context.WithCancel(ctx)
	k := &Keeper{cancel: cancel, done: make(chan struct{})}
	if onChange == nil {
		onChange = func(Mapping) {}
	}
	go k.run(ctx, proto, internalPort, opt, onChange)
	return k
}

func (k *Keeper) run(ctx context.Context, proto Protocol, port int, opt Options, onChange func(Mapping)) {
	defer close(k.done)
	var last Mapping // newest grant, kept after a loss as the hint for the next request
	have := false
	fails := 0
	for ctx.Err() == nil {
		// A network with no willing router is asked again less and less often: after 1, 2, 4,
		// 8 and then every 16 times minRenew.
		wait := minRenew << min(fails, 4)
		m, err := mapWith(ctx, proto, port, opt, last)
		if err == nil {
			fails = 0
		} else {
			fails++
		}
		switch {
		case err == nil:
			changed := !have || m.Method != last.Method || m.ExternalIP != last.ExternalIP || m.ExternalPort != last.ExternalPort
			last, have = m, true
			k.set(m, true)
			if changed {
				onChange(m)
			}
			life := m.Lifetime
			if life <= 0 { // a permanent lease (UPnP): still check on it now and then
				life = 2 * time.Hour
			}
			wait = max(life/2, minRenew)
		case ctx.Err() != nil:
			// Closed in the middle of a request: not a loss.
		case have:
			have = false
			k.set(Mapping{}, false)
			onChange(Mapping{})
		}
		t := time.NewTimer(wait)
		select {
		case <-ctx.Done():
		case <-t.C:
		}
		t.Stop()
	}
	if have {
		k.set(Mapping{}, false)
		Unmap(context.Background(), last, opt)
	}
}

func (k *Keeper) set(m Mapping, have bool) {
	k.mu.Lock()
	k.cur, k.have = m, have
	k.mu.Unlock()
}

// Current returns the mapping held right now, if any.
func (k *Keeper) Current() (Mapping, bool) {
	k.mu.Lock()
	defer k.mu.Unlock()
	return k.cur, k.have
}

// Close stops the Keeper, asks the router to remove the mapping and waits
// for that to finish (at most one protocol timeout).
func (k *Keeper) Close() {
	k.cancel()
	<-k.done
}
