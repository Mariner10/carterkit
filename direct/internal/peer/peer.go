// Package peer is the Pion WebRTC side of the direct link: it answers a phone's
// non-trickle offer and bridges the `rpc` data channel to the host.
package peer

import (
	"context"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"net/netip"
	"strings"
	"sync"
	"time"

	"github.com/pion/webrtc/v4"
)

// MaxMessage is the largest rpc data channel message accepted.
const MaxMessage = 262144

// ErrUnknownCamera is returned when an offer wants a camera that is not registered.
var ErrUnknownCamera = errors.New("unknown_camera")

// ErrCameraUnavailable is returned by Cameras.Track for a camera that is registered but cannot
// start now (it needs ffmpeg and there is none). The link still forms: see Answer.
var ErrCameraUnavailable = errors.New("camera_unavailable")

// ErrNoRoute is returned when the hub has no address at all to offer (no network).
var ErrNoRoute = errors.New("no_route")

// ErrSessionGone is returned for an ICE restart of a session this process does not hold (it was
// started again since). A new connection under the old id could never match the phone's half, so
// the phone is told at once and dials fresh instead of waiting for its own ICE to give up.
var ErrSessionGone = errors.New("session_gone")

// Cameras supplies video tracks; release must be called when the viewer is gone.
type Cameras interface {
	Track(id string) (*webrtc.TrackLocalStaticRTP, func(), error)
}

// silentH264 is the codec of the placeholder track a camera that cannot start gets (the same
// constrained-baseline H.264 the cameras send).
var silentH264 = webrtc.RTPCodecCapability{MimeType: webrtc.MimeTypeH264, ClockRate: 90000,
	SDPFmtpLine: "level-asymmetry-allowed=1;packetization-mode=1;profile-level-id=42e01f"}

// ErrorCode maps an Answer error to the IPC error code.
func ErrorCode(err error) string {
	if errors.Is(err, ErrUnknownCamera) {
		return "unknown_camera"
	}
	if errors.Is(err, ErrNoRoute) {
		return "no_route"
	}
	if errors.Is(err, ErrSessionGone) {
		return "session_gone"
	}
	return "unsupported"
}

// Want says what the offerer asked for.
type Want struct {
	Video []string `json:"video"`
	Data  bool     `json:"data"`
	// Restart: the kit holds this session as live, so the offer is an ICE restart of it.
	Restart bool `json:"-"`
}

// Config tunes the Manager.
type Config struct {
	ICEServers    []string      // STUN urls
	GatherTimeout time.Duration // cap on ICE gathering (default 1.5 s)
	MaxInflight   int           // per-session requests in flight (default 32)
	FailedGrace   time.Duration // how long a failed session waits for an ICE restart before it is dropped (default 30 s)

	tune func(*webrtc.SettingEngine) // tests: a virtual network, short ICE timeouts
}

type session struct {
	id       string
	peerID   string
	pc       *webrtc.PeerConnection
	mu       sync.Mutex
	dc       *webrtc.DataChannel
	inflight map[string]bool
	closed   bool
	releases []func()
	settled  chan struct{} // closed once the session is connected or over
	once     sync.Once
}

func (s *session) settle() { s.once.Do(func() { close(s.settled) }) }

// Manager owns all peer sessions.
type Manager struct {
	mu       sync.Mutex
	cfg      Config
	sessions map[string]*session
	onRPC    func(session string, header map[string]any, body []byte)
	onState  func(State)
	cameras  Cameras
	net      *Net
}

// New returns a Manager with defaults applied.
func New(cfg Config) *Manager {
	if cfg.GatherTimeout <= 0 {
		cfg.GatherTimeout = 1500 * time.Millisecond
	}
	if cfg.MaxInflight <= 0 {
		cfg.MaxInflight = 32
	}
	if cfg.FailedGrace <= 0 {
		cfg.FailedGrace = 30 * time.Second
	}
	return &Manager{cfg: cfg, sessions: map[string]*session{}}
}

// SetConfig replaces the config for future sessions.
func (m *Manager) SetConfig(cfg Config) {
	n := New(cfg)
	m.mu.Lock()
	m.cfg = n.cfg
	m.mu.Unlock()
}

// SetNet makes every new session use the fixed sockets and carry their public candidates.
func (m *Manager) SetNet(n *Net) {
	m.mu.Lock()
	m.net = n
	m.mu.Unlock()
}

// public adds the fixed sockets' public candidates to an answer: what STUN saw, and on a
// sequential hard NAT the ports it will hand out next. It also starts opening this side's NAT
// for a phone whose own NAT is hard.
func (m *Manager) public(ctx context.Context, sdp, offerSDP string, s *session) string {
	m.mu.Lock()
	n := m.net
	m.mu.Unlock()
	if n == nil {
		return sdp
	}
	extras := append(n.Extras(), n.predict(ctx)...)
	if s != nil {
		go n.punchFor(offerSDP, s.settled)
	}
	return injectCandidates(sdp, extras)
}

// SetCameras sets the video source used for `want.video`.
func (m *Manager) SetCameras(c Cameras) {
	m.mu.Lock()
	m.cameras = c
	m.mu.Unlock()
}

// OnRPC registers the request handler.
func (m *Manager) OnRPC(f func(session string, header map[string]any, body []byte)) {
	m.mu.Lock()
	m.onRPC = f
	m.mu.Unlock()
}

// OnState registers the session state handler.
func (m *Manager) OnState(f func(State)) {
	m.mu.Lock()
	m.onState = f
	m.mu.Unlock()
}

// State is one change of a session, as the host hears it.
type State struct {
	Session string
	State   string // "connected", "failed" or "closed"
	Path    string // "lan" or "internet", when connected
	Pair    string // the candidate pair in use, e.g. "udp4 host-srflx", when connected
	Reason  string // why it failed: "no_remote_candidates" or "checks_timed_out"
}

func (m *Manager) emit(st State) {
	m.mu.Lock()
	f := m.onState
	m.mu.Unlock()
	if f != nil {
		f(st)
	}
}

// failureReason names why ICE gave up, from what the offer carried.
func failureReason(offerSDP string) string {
	if !strings.Contains(offerSDP, "a=candidate:") {
		return "no_remote_candidates"
	}
	return "checks_timed_out"
}

// pairOf describes the selected candidate pair: protocol and family, then local-remote types.
func pairOf(pc *webrtc.PeerConnection) string {
	sc := pc.SCTP()
	if sc == nil {
		return ""
	}
	pair, err := sc.Transport().ICETransport().GetSelectedCandidatePair()
	if err != nil || pair == nil || pair.Local == nil || pair.Remote == nil {
		return ""
	}
	fam := "4"
	if a, err := netip.ParseAddr(pair.Remote.Address); err == nil && a.Is6() && !a.Is4In6() {
		fam = "6"
	}
	return fmt.Sprintf("%s%s %s-%s", strings.ToLower(pair.Local.Protocol.String()), fam,
		pair.Local.Typ.String(), pair.Remote.Typ.String())
}

// Answer builds a peer for the offer and returns the answer SDP with ICE complete.
func (m *Manager) Answer(ctx context.Context, sid, peerID, offerSDP string, want Want) (string, error) {
	m.mu.Lock()
	cfg := m.cfg
	cams := m.cameras
	m.mu.Unlock()

	// A second offer for a live session from the same peer is an ICE restart (the phone moved
	// between Wi-Fi and cellular): renegotiate the same connection, so the data channel and the
	// video tracks survive. Anything else builds a new session.
	m.mu.Lock()
	live := m.sessions[sid]
	m.mu.Unlock()
	if live != nil && live.peerID == peerID && live.usable() {
		if sdp, err := m.renegotiate(ctx, live, offerSDP, cfg); err == nil {
			return sdp, nil
		}
	}
	if want.Restart && live == nil {
		return "", ErrSessionGone
	}

	se := webrtc.SettingEngine{}
	se.SetSTUNGatherTimeout(cfg.GatherTimeout)
	m.mu.Lock()
	fixed := m.net
	m.mu.Unlock()
	if fixed != nil {
		fixed.apply(&se)
	}
	if cfg.tune != nil {
		cfg.tune(&se)
	}
	api := webrtc.NewAPI(webrtc.WithSettingEngine(se))
	wcfg := webrtc.Configuration{}
	if len(cfg.ICEServers) > 0 {
		wcfg.ICEServers = []webrtc.ICEServer{{URLs: cfg.ICEServers}}
	}
	pc, err := api.NewPeerConnection(wcfg)
	if err != nil {
		return "", err
	}
	s := &session{id: sid, peerID: peerID, pc: pc, inflight: map[string]bool{}, settled: make(chan struct{})}

	m.mu.Lock()
	old := m.sessions[sid]
	m.sessions[sid] = s
	m.mu.Unlock()
	if old != nil {
		old.shutdown()
	}

	fail := func(err error) (string, error) {
		m.drop(s)
		return "", err
	}

	pc.OnDataChannel(func(dc *webrtc.DataChannel) {
		if dc.Label() != "rpc" {
			return
		}
		s.mu.Lock()
		s.dc = dc
		s.mu.Unlock()
		dc.OnMessage(func(msg webrtc.DataChannelMessage) { m.handle(s, msg.Data) })
	})
	pc.OnConnectionStateChange(func(st webrtc.PeerConnectionState) {
		// A session replaced under the same id (a new offer the old connection could not
		// renegotiate) says nothing more: the id now names the new session.
		m.mu.Lock()
		cur := m.sessions[sid]
		m.mu.Unlock()
		if cur != nil && cur != s {
			return
		}
		switch st {
		case webrtc.PeerConnectionStateConnected:
			s.settle()
			m.emit(State{Session: sid, State: "connected", Path: pathOf(pc), Pair: pairOf(pc)})
		case webrtc.PeerConnectionStateFailed:
			m.emit(State{Session: sid, State: "failed", Reason: failureReason(offerSDP)})
			// The phone may still restart ICE (it changed network). If it has not by the end
			// of the grace it is gone (app killed, out of reach) and will never send a close:
			// drop the session, so its cameras are given back and their encoders can stop.
			time.AfterFunc(cfg.FailedGrace, func() {
				if pc.ConnectionState() == webrtc.PeerConnectionStateFailed {
					m.drop(s)
				}
			})
		case webrtc.PeerConnectionStateClosed:
			m.emit(State{Session: sid, State: "closed"})
		}
	})

	// The phone may nominate a second pair a moment after the first (an iPhone on a LAN takes the TCP
	// pair first and moves to UDP about 150 ms later): say so, or the session keeps the first pair's label.
	if sc := pc.SCTP(); sc != nil {
		sc.Transport().ICETransport().OnSelectedCandidatePairChange(func(*webrtc.ICECandidatePair) {
			m.mu.Lock()
			cur := m.sessions[sid]
			m.mu.Unlock()
			if (cur == nil || cur == s) && pc.ConnectionState() == webrtc.PeerConnectionStateConnected {
				m.emit(State{Session: sid, State: "connected", Path: pathOf(pc), Pair: pairOf(pc)})
			}
		})
	}

	if err := pc.SetRemoteDescription(webrtc.SessionDescription{Type: webrtc.SDPTypeOffer, SDP: offerSDP}); err != nil {
		return fail(err)
	}
	for _, id := range want.Video {
		if cams == nil {
			return fail(ErrUnknownCamera)
		}
		track, release, err := cams.Track(id)
		if errors.Is(err, ErrCameraUnavailable) {
			// One camera that cannot start must not cost the phone the whole link (the rpc
			// channel and the other cameras). Its video line still gets a track, a silent
			// one: the phone maps video lines to cameras by their order in the request.
			track, err = webrtc.NewTrackLocalStaticRTP(silentH264, id, id)
			release = nil
		}
		if err != nil {
			return fail(err)
		}
		if release != nil {
			s.mu.Lock()
			s.releases = append(s.releases, release)
			s.mu.Unlock()
		}
		sender, err := pc.AddTrack(track)
		if err != nil {
			return fail(err)
		}
		go func() { // drain RTCP so interceptors keep running
			buf := make([]byte, 1500)
			for {
				if _, _, err := sender.Read(buf); err != nil {
					return
				}
			}
		}()
	}
	ans, err := pc.CreateAnswer(nil)
	if err != nil {
		return fail(err)
	}
	gather := webrtc.GatheringCompletePromise(pc)
	if err := pc.SetLocalDescription(ans); err != nil {
		return fail(err)
	}
	timer := time.NewTimer(cfg.GatherTimeout)
	defer timer.Stop()
	select {
	case <-gather:
	case <-timer.C:
	case <-ctx.Done():
		return fail(ctx.Err())
	}
	ld := pc.LocalDescription()
	if ld == nil {
		return fail(errors.New("no local description"))
	}
	final := m.public(ctx, ld.SDP, offerSDP, s)
	if !strings.Contains(final, "a=candidate:") {
		return fail(ErrNoRoute) // nothing a phone could reach: say so instead of a dead answer
	}
	return endOfCandidates(final), nil
}

// usable says whether the session's connection can still be renegotiated.
func (s *session) usable() bool {
	s.mu.Lock()
	closed := s.closed
	s.mu.Unlock()
	return !closed && s.pc.ConnectionState() != webrtc.PeerConnectionStateClosed &&
		s.pc.SignalingState() == webrtc.SignalingStateStable
}

// renegotiate answers a new offer on the session's existing connection (an ICE restart) and
// returns the answer with ICE complete.
func (m *Manager) renegotiate(ctx context.Context, s *session, offerSDP string, cfg Config) (string, error) {
	pc := s.pc
	gathered := make(chan struct{}, 1)
	pc.OnICEGatheringStateChange(func(st webrtc.ICEGatheringState) {
		if st == webrtc.ICEGatheringStateComplete {
			select {
			case gathered <- struct{}{}:
			default:
			}
		}
	})
	defer pc.OnICEGatheringStateChange(func(webrtc.ICEGatheringState) {})
	if err := pc.SetRemoteDescription(webrtc.SessionDescription{Type: webrtc.SDPTypeOffer, SDP: offerSDP}); err != nil {
		return "", err
	}
	ans, err := pc.CreateAnswer(nil)
	if err != nil {
		return "", err
	}
	if err := pc.SetLocalDescription(ans); err != nil {
		return "", err
	}
	timer := time.NewTimer(cfg.GatherTimeout)
	defer timer.Stop()
	select {
	case <-gathered:
	case <-timer.C:
	case <-ctx.Done():
		return "", ctx.Err()
	}
	ld := pc.LocalDescription()
	if ld == nil {
		return "", errors.New("no local description")
	}
	return endOfCandidates(m.public(ctx, ld.SDP, offerSDP, s)), nil
}

// endOfCandidates makes sure every media section closes its candidate list.
func endOfCandidates(sdp string) string {
	parts := strings.Split(sdp, "\r\nm=")
	for i, p := range parts {
		if strings.Contains(p, "a=candidate") && !strings.Contains(p, "a=end-of-candidates") {
			p = strings.TrimRight(p, "\r\n") + "\r\na=end-of-candidates"
			if i == len(parts)-1 {
				p += "\r\n"
			}
			parts[i] = p
		}
	}
	return strings.Join(parts, "\r\nm=")
}

func pathOf(pc *webrtc.PeerConnection) string {
	sc := pc.SCTP()
	if sc == nil {
		return "internet"
	}
	pair, err := sc.Transport().ICETransport().GetSelectedCandidatePair()
	if err != nil || pair == nil || pair.Remote == nil {
		return "internet"
	}
	return pathFor(pair.Remote.Typ, pair.Remote.Address)
}

// pathFor: "lan" when the phone's address is on a private network and the hub has it first hand: a
// host candidate, or one the hub saw itself (peer-reflexive, as over TCP). Anything else is "internet".
func pathFor(typ webrtc.ICECandidateType, address string) string {
	if typ == webrtc.ICECandidateTypeHost || typ == webrtc.ICECandidateTypePrflx {
		if a, err := netip.ParseAddr(address); err == nil && (a.IsPrivate() || a.IsLoopback() || a.IsLinkLocalUnicast()) {
			return "lan"
		}
	}
	return "internet"
}

func (s *session) shutdown() {
	s.settle()
	s.mu.Lock()
	s.closed = true
	rel := s.releases
	s.releases = nil
	s.mu.Unlock()
	for _, f := range rel {
		f()
	}
	_ = s.pc.Close()
}

func (m *Manager) drop(s *session) {
	m.mu.Lock()
	if m.sessions[s.id] == s {
		delete(m.sessions, s.id)
	}
	m.mu.Unlock()
	s.shutdown()
}

// Close ends a session.
func (m *Manager) Close(sid string) {
	m.mu.Lock()
	s := m.sessions[sid]
	delete(m.sessions, sid)
	m.mu.Unlock()
	if s != nil {
		s.shutdown()
	}
}

// CloseAll ends every session.
func (m *Manager) CloseAll() {
	m.mu.Lock()
	all := m.sessions
	m.sessions = map[string]*session{}
	m.mu.Unlock()
	for _, s := range all {
		s.shutdown()
	}
}

func decode(data []byte) (map[string]any, []byte, error) {
	if len(data) < 4 {
		return nil, nil, errors.New("short message")
	}
	h := binary.BigEndian.Uint32(data)
	if uint64(h) > uint64(len(data)-4) {
		return nil, nil, errors.New("bad header length")
	}
	hdr := map[string]any{}
	if err := json.Unmarshal(data[4:4+h], &hdr); err != nil {
		return nil, nil, err
	}
	return hdr, data[4+h:], nil
}

func encode(header map[string]any, body []byte) ([]byte, error) {
	hb, err := json.Marshal(header)
	if err != nil {
		return nil, err
	}
	out := make([]byte, 4, 4+len(hb)+len(body))
	binary.BigEndian.PutUint32(out, uint32(len(hb)))
	out = append(out, hb...)
	return append(out, body...), nil
}

func (m *Manager) handle(s *session, data []byte) {
	hdr, body, err := decode(data)
	if err != nil {
		return
	}
	id, _ := hdr["id"].(string)
	typ, _ := hdr["type"].(string)
	if id == "" {
		return
	}
	errReply := func(code string) {
		out, e := encode(map[string]any{"reply_to": id, "type": typ, "payload": map[string]any{"error": code}}, nil)
		if e == nil {
			s.mu.Lock()
			dc := s.dc
			s.mu.Unlock()
			if dc != nil {
				_ = dc.Send(out)
			}
		}
	}
	m.mu.Lock()
	h := m.onRPC
	max := m.cfg.MaxInflight
	m.mu.Unlock()
	s.mu.Lock()
	if s.inflight[id] || len(s.inflight) >= max {
		s.mu.Unlock()
		errReply("busy")
		return
	}
	s.inflight[id] = true
	s.mu.Unlock()
	if h == nil {
		s.mu.Lock()
		delete(s.inflight, id)
		s.mu.Unlock()
		errReply("unknown_type")
		return
	}
	// The sidecar binds the session to its peer; handlers never see a claimed identity.
	delete(hdr, "_from")
	delete(hdr, "_relayFrom")
	hdr["_peer"] = s.peerID
	go h(s.id, hdr, body)
}

// Reply sends a reply on the session's rpc channel.
func (m *Manager) Reply(sid string, header map[string]any, body []byte) error {
	m.mu.Lock()
	s := m.sessions[sid]
	m.mu.Unlock()
	if s == nil {
		return fmt.Errorf("unknown session %q", sid)
	}
	// The request is answered from here on, whatever happens to the reply: its slot is free.
	rt, _ := header["reply_to"].(string)
	s.mu.Lock()
	dc := s.dc
	delete(s.inflight, rt)
	closed := s.closed
	s.mu.Unlock()
	out, err := encode(header, body)
	if err == nil && len(out) > MaxMessage {
		err = errors.New("reply too large")
	}
	if err != nil {
		// Tell the phone, so it does not wait out its timeout for a reply that cannot come.
		if small, e := encode(map[string]any{"reply_to": rt, "type": header["type"],
			"payload": map[string]any{"error": "too_large"}}, nil); e == nil && dc != nil && !closed {
			_ = dc.Send(small)
		}
		return err
	}
	if dc == nil || closed {
		return errors.New("rpc channel not open")
	}
	return dc.Send(out)
}
