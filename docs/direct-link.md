# Direct link: a peer-to-peer connection between the phone and your hub

The direct link is a WebRTC connection between the CAR-TER app and a carterkit hub.
The relay (MeshSocket) is used only to set it up: the phone's offer and the hub's
answer travel as sealed, routed requests. After that, video and a data channel go
straight between the two, so a camera stream or a 128 KiB audio read never crosses
the relay.

It is optional. A hub with no `carter-direct` sidecar replies `no_sidecar` to an
offer and everything else keeps working over the relay.

## Install and start

`pip install carterkit` installs the sidecar on Linux (x86_64, aarch64, armv7l), macOS (arm64,
x86_64) and Windows (amd64): the platform wheel carries the `carter-direct` program. A hub
starts it by itself the first time it runs and restarts it if it dies; there is nothing to
launch. On another platform, or from a source checkout, build it with Go and point carterkit at
it:

```bash
bash direct/scripts/check.sh                      # vet, test, build direct/build/carter-direct
export CARTERKIT_DIRECT_BIN=$PWD/direct/build/carter-direct
```

`carterkit direct doctor` fails with a clear line when no sidecar is found.

## What you get

- **Cameras.** `hub.camera(id, url)` offers an RTSP or HTTP stream as H.264 video.
- **Audio.** `hub.audio(folder)` serves music to the app's player; the bytes ride the data
  channel raw. See [hub-audio.md](hub-audio.md).
- **Request/reply data.** The phone calls your normal `hub.on(...)` handlers over a
  data channel named `rpc` (reliable, ordered, messages up to 262144 bytes, at most
  32 requests in flight per session). A handler that returns a `data` value of
  `bytes` sends it as a raw body, with no base64.

Sessions are bound to the offer's relay-stamped sender (`_relayFrom`). An offer
without one is refused with `denied`, and handlers only ever see that bound peer.

## Cameras: `hub.camera()`

```python
import asyncio
from carterkit import Hub

async def main():
    hub = Hub(layout)
    hub.camera("printer", "rtsp://192.168.1.40/stream1", name="Printer")
    async with hub:                       # connects, starts the sidecar
        await asyncio.Event().wait()      # serve until Ctrl-C

asyncio.run(main())
```

`camera(id, url, name=None)` is synchronous and safe to call before the hub runs or
while it is running. The hub tells the phone which cameras exist (`direct_hello`),
each with a status: `ok`, `idle`, `starting`, `needs_ffmpeg` or `unreachable`.

A `direct_hello` that carries a `session` is also answered with `session_live` (true or false): a
phone whose link went silent asks, and when the hub no longer holds the session (its sidecar was
started again) the phone dials fresh at once instead of waiting about 18 s for its own ICE to give
up. An ICE restart offer for a session the sidecar never had is refused with `session_gone`.

The encoder runs only while someone watches: one ffmpeg per camera however many
viewers there are, started on the first viewer and stopped 10 s after the last one
leaves. Keyframes come every second. A `video` control in a layout is a Pro control.

## ffmpeg

Cameras need the `ffmpeg` program on `PATH`. carterkit runs it as a separate process
(`nice 10`) and never bundles or links it. Without it the camera reports
`needs_ffmpeg` and the app shows "Camera unavailable"; the data channel still works.
Install it with your package manager (`apt install ffmpeg`, `brew install ffmpeg`).

The video is H.264 constrained baseline (main only if the encoder refuses baseline), no
B-frames. A camera that already sends H.264 is repackaged without re-encoding where
ffmpeg can; anything else is encoded, with a hardware encoder if the machine has one and
`libx264` otherwise. Hardware encoders run at 2 Mbit/s; `libx264` is capped at 2 Mbit/s.

## Reaching the hub from anywhere, with no relay

There is no TURN relay, no media ever goes through Connect+, and carterkit never asks a router
to open a port. Nothing has to be set up on any router. The link forms when the phone and the
hub can find a path to each other by themselves:

- **IPv6 first.** When both sides have a public IPv6 address they reach each other with no NAT
  in the way. Most mobile networks and many home providers give one.
- **One stable port.** The sidecar uses UDP port 47816 (IPv4 and IPv6) for every session, so
  what the STUN servers saw of it stays true for every phone. It also listens on TCP 47816
  (ICE-TCP) for a hub that has a public address. Change the port with
  `hub.direct_options(port=...)`; `port=0` uses a new port per session.
- **STUN.** `stun.cloudflare.com:3478` and `stun.l.google.com:19302` tell the sidecar how its
  port looks from outside and what kind of NAT it sits behind (override with
  `hub.direct_options(ice_servers=[...])`).
- **Guessing the next port.** Some NATs give a new public port for every destination, so the
  port a STUN server saw is not the one the other side must reach. Many of them hand ports out
  in sequence. When the hub sits behind one, it asks a STUN server what its port is right now
  and offers the next 24 as candidates. When the phone sits behind one, the hub sends a tiny
  packet from its own port to the 64 ports after the phone's (and 8 before), so the phone's
  first packet finds the hub's NAT already open for it. That is at most 256 small packets a
  round, five rounds in four seconds, only to the phone's own public address, and it stops as
  soon as the link is up.
- **ICE restart.** When the phone moves between Wi-Fi and cellular it sends a new offer for the
  same session, and the sidecar renegotiates the live connection: the data channel and the video
  keep going.

Everything on the port is DTLS between the paired phone and the hub, and it only answers ICE
checks that carry the credentials from the sealed offer and answer.

### What this network allows: `carterkit direct doctor`

```text
$ carterkit direct doctor
Direct link on this network (carter-direct 1, port 47816)

  UDP port 47816: open; TCP: open; public IPv6: yes
  NAT: easy (STUN servers see 203.0.113.9:47816, 203.0.113.9:47816)

  Phone on the same Wi-Fi: yes
  Phone on mobile data or another home Wi-Fi: yes
  Phone behind a strict NAT (some carriers, hotel and office Wi-Fi): only when the phone also has IPv6
  Phone on a network that blocks UDP: no
```

It opens the port and asks the STUN servers what they see; `--json` prints the raw report. NAT
words: `open` (the machine has a public address), `easy` (the same public port towards
everyone: reachable once both sides have sent), `hard` (a new public port per destination).
A `Ports:` line says how the NAT picks public ports (one for everyone, in sequence, or at
random) and who it lets in, when a STUN server that can test that is in the list (the two
default ones cannot, and then it says "not known" instead of guessing).

### How often it works: `carterkit direct stats`

The hub logs the outcome of every session (connected or failed, the candidate pair, the reason;
no peer, address or SDP) to `~/.carter/direct/stats.jsonl`. `carterkit direct stats` prints the
hit rate. Set `CARTERKIT_DIRECT_STATS=off` to log nothing, or to a path to log elsewhere.

### What the phone is told

`direct_hello` and every `direct_answer` carry what kind of network the hub is on, never its
address: `{ "ipv6": true, "tcp": true, "nat": "easy" }` (`net` in the hello, `hubNet` in the
answer). `hub.direct_net` holds the sidecar's full report. A session that fails carries a reason
in `hub.direct_sessions`: `checks_timed_out` (both sides had addresses and no pair worked) or
`no_remote_candidates`.

### What connects, measured

Hub and phone each behind their own NAT on a virtual internet, real ICE on both sides, no
relay (`go test ./internal/peer -run TestNATMatrix`):

| Hub's NAT | Phone's NAT | Plain ICE | With port guessing |
|---|---|---|---|
| easy | easy | connects | connects |
| easy | hard, ports in sequence | fails | connects |
| hard, ports in sequence | easy | fails | connects |
| hard | hard | fails | fails |

The virtual NAT hands out ports in sequence. A hard NAT that picks ports at random is not
helped by guessing, and no real router or carrier network was part of this measurement:
`carterkit direct stats` is where real networks show up.

### Networks that cannot connect

- Both sides behind NATs that give a new public port per destination, without IPv6 on both.
- One such NAT that picks its ports at random, without IPv6 on both sides.
- A network that drops UDP, unless the hub has a public address (then ICE-TCP works).
- A network that only lets traffic out to known sites.

There the app shows:

> **Can't connect from this network**

Everything that needs no media path keeps working over the relay: values, buttons, titles, the
queue, a small cover thumbnail. A music layout is still a remote for the hub's own speakers,
URL sources still play ([hub-audio.md](hub-audio.md)), and at home on the same network
everything works. Candidates are gathered before the offer is sent (no trickle ICE): up to
2.0 s on the phone and 1.5 s on the hub.

### A filter on the hub's own machine

A per-app network filter on the machine that runs the hub (Little Snitch, a company socket
filter) holds a new program's traffic until someone answers its prompt, and a hub started over
ssh or as a service has nobody at the screen. The signs: the phone pairs and small things work,
the hub answers the offer, and the link never connects (video says the hub could not be reached;
at home audio still plays over the local connection). Allow `carter-direct` (and the Python that
runs the hub) in that filter, incoming and outgoing, once. The sidecar keeps answering while a
filter holds one of its sends: it gives each send 50 ms and drops the packet.

To test with a phone simulator on the hub's own machine without touching the filter, start the hub
with `CARTERKIT_DIRECT_LOOPBACK=1`: the sidecar then also offers `127.0.0.1`, the one address such
a filter leaves alone. It is off by default; a real phone has no use for it.

## Lifecycle

- The link closes 30 s after the last lease.
- If the sidecar crashes, carterkit restarts it with backoff; open sessions end as
  `failed` and the phone offers again on its next lease. No ffmpeg is left behind.

## CPU on a small machine

The cost is the encoder, and it runs only while someone watches. Measured on a
Raspberry Pi 4 (Raspberry Pi OS, ffmpeg 7.1) re-encoding a 720p MJPEG camera
(ustreamer), printer idle, 2026-11-15:

| Encoder | CPU | Bitrate |
|---|---|---|
| `h264_v4l2m2m` (hardware, picked first) | about 0.4 of one core (~10% of the Pi) | about 1 Mbit/s |
| `libx264` (fallback) | about 0.95 of one core (~24% of the Pi) | about 2.6 Mbit/s uncapped |

Most of the hardware path's cost is decoding the MJPEG frames. An RTSP camera that
already sends H.264 is forwarded without ffmpeg.

## Testing

`tests/test_direct_e2e.py` runs a real hub on an embedded `LocalRelay`, the real
sidecar and a Pion test peer. It skips without Go (video also without ffmpeg), and
uses the relay-stamped `_relayFrom` (meshsocket>=0.4.3; on older relays the test stamps it on the hub side):

```bash
bash direct/scripts/check.sh
CARTERKIT_DIRECT_BIN=direct/build/carter-direct python3 -m pytest -q tests/test_direct_e2e.py
```
