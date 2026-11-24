# Hub audio: the wire

The one page for what a hub and the CAR-TER app say to each other about audio. carterkit's
`hub.audio()` implements the hub side; the app's ControlDocs `audio.md` describes the app side and
cites this page. Agreed between the hub and app owners on 2026-11-24 (CAR-TER 2.0.2).

## The rule

Audio and video bytes travel on the **direct link** or on a **LAN connection**. They never travel
through the Connect+ relay, or through any relay out on the internet. A relay carries only small
JSON (state, queue, commands, volume) and one small artwork thumbnail.

| The request came… | Path | Audio bytes |
|---|---|---|
| over the direct link's `rpc` data channel | `direct` | raw, as the message body |
| over MeshSocket, and the hub's connection is its embedded relay or a relay on a private, loopback, link-local or `.local` address | `local` | base64 in `data` |
| over MeshSocket on Connect+, or on a relay with a public address | `relay` | refused |

The hub decides the path from its own connection and from where the request arrived. Nothing a
phone puts in a request can claim a path.

## Messages

All are ordinary hub payloads with a `msg_type`.

### `audio_command` (app to hub)

`{ "msg_type": "audio_command", "verb": "next", "item": "t-3", "position": 12.5, "value": … }`

No reply, except `hello`.

| Verb | Value | What the hub does |
|---|---|---|
| `hello` | plus `mode` (`listen` or `remote`, from the layout) and `path` (`direct`, `local` or `relay`; missing means `local`, the 2.0.1 app) | replies with `audio_state`. `mode: remote` selects the hub's output; nothing sounds until `play` |
| `play`, `pause`, `toggle`, `stop` | | sets the state |
| `next`, `previous` | | moves in the queue; `next` at the end does nothing unless repeat is `all` |
| `advanced` | `item`: the id of the item the phone left | the phone moved on to `next` by itself. The hub moves on only while that item is still its current one, so two phones on one queue advance it once. At the end of the queue the state becomes `stopped` |
| `ended` | | the state becomes `stopped` |
| `seek` | `position` in seconds | |
| `skip` | `value`: signed seconds | |
| `shuffle` | optional bool | toggles, or sets |
| `repeat` | optional `off`, `all`, `one` | cycles off, all, one, or sets |
| `like`, `dislike` | | marks the current item; the same verb again clears it |
| `volume` | `value` 0 to 1 | the hub's own output volume (remote only) |
| `mode` or `output` | `remote` / `hub`, or `listen` / `phone` | where the sound comes out. Refused silently when the hub has no player: `output.available` already says so |

### `audio_state` (hub to app)

Broadcast on every change, and the reply to `hello`. The app ignores a `rev` older than the last
one it applied.

```json
{ "msg_type": "audio_state", "rev": 12, "state": "playing", "position": 12.5, "at": 1731180000000,
  "item": { "id": "t-3", "title": "…", "artist": "…", "album": "…", "duration": 245.3, "live": false,
            "artwork": { "ref": "art-3", "bytes": 182044, "type": "image/jpeg",
                         "thumb": { "ref": "art-3-thumb", "bytes": 9120, "type": "image/jpeg" } },
            "renditions": [ { "id": "main", "codec": "flac", "container": "flac", "lossless": true,
                              "sampleRate": 44100, "bitDepth": 16, "channels": 2, "bitrate": 910000,
                              "bytes": 27917312 } ] },
  "next": null,
  "capabilities": ["play", "pause", "next", "previous", "seek", "shuffle", "repeat", "like",
                   "listen", "remote", "volume"],
  "shuffle": false, "repeat": "off", "liked": null,
  "queue": { "index": 3, "count": 12 }, "budget": 6,
  "output": { "where": "phone", "available": true, "player": "mpv", "volume": 1.0 } }
```

- `item` and `next` are an item or `null`, never an empty object (the 2.0.1 app cannot decode
  `{}` and drops the whole state).
- `state`: `playing`, `paused` or `stopped`. `position` is in seconds at the time `at` (Unix ms).
  With the output on the phone they are advisory: the phone's own playback leads.
- **Every rendition must carry** `id`, `codec` (one of `flac`, `alac`, `aac`, `mp3`, `opus`,
  `pcm`), `container`, `lossless`, `sampleRate`, `channels` and `bitrate` (numbers; 0 is allowed).
  The 2.0.1 app refuses the whole `audio_state` when one is missing.
- `output` (2.0.2): `where` is `phone` or `hub`. `available` is false when the hub has no player
  program: then there is no `remote` or `volume` capability and `player` and `volume` are null.
- `capabilities` is open: the app drops words it does not know.
- Unknown top-level keys are ignored by the app, so `output` and `thumb` are safe for 2.0.1.

### A URL source

A rendition with a `url` and no `bytes`: the phone plays the URL itself and the hub sends no bytes
on any path, so it plays on every network. `https` only. `"live": true` on the item for radio.

```json
{ "id": "t-0", "title": "Shed FM", "artist": "", "album": "", "duration": 0, "live": true,
  "renditions": [ { "id": "main", "codec": "mp3", "container": "mp3", "lossless": false,
                    "sampleRate": 44100, "channels": 2, "bitrate": 0,
                    "url": "https://radio.example.com/live.mp3" } ] }
```

A 2.0.1 app does not know `url` and sends `audio_read` for the item: the hub answers `not_found`.

### `audio_read` (app to hub, request) and `audio_data`

```json
{ "msg_type": "audio_read", "item": "t-3", "rendition": "main", "offset": 0, "length": 65536 }
{ "msg_type": "audio_read", "art": "art-3", "offset": 0, "length": 131072 }
```

Reply: `{ "msg_type": "audio_data", "item": "t-3", "rendition": "main", "offset": 0, "data": …,
"total": 27917312, "eof": false }`. `length` is at most 131072; the hub may return fewer bytes.

- `direct`: the bytes are the raw body of the rpc reply (its header says `"body": "data"`).
- `local`: `data` is base64.
- `relay`: `{ "msg_type": "audio_data", …, "error": "no_media_path", "path": "relay" }` and no
  bytes. The one exception is an artwork **thumbnail**: an `art` ref ending `-thumb` of at most
  24576 bytes is served, base64. Full-size artwork is refused like audio.
- Other errors: `not_found`, `range`, `busy` (the app backs off). The 2.0.1 app treats any other
  word as a failed read.

### `audio_live` (app to hub, request)

For streams with no end that the hub itself produces. `{ "msg_type": "audio_live", "item": "radio",
"rendition": "main", "from": 1042, "max": 8 }`; `from: null` asks for the newest chunk. Reply:
`{ "msg_type": "audio_live_data", "item": "radio", "chunks": [{ "seq": 1042, "data": "<base64>" }],
"head": 1050, "chunkMs": 250 }`. Chunks are base64 on both media paths, one reply stays at or under
131072 characters of data, and the hub keeps at least 10 s of chunks. On `relay`: `error:
"no_media_path"` and no chunks.

### `queue` (hub to app)

Ordinary hub data for a `list` control bound to `queue`: `{ "msg_type": "queue", "items": [{ "id",
"title", "artist", "duration", "now": "Playing" | "" }] }`. Broadcast with every `audio_state`.

## The phone as a remote

With `output.where` = `hub` the hub plays on its own speakers and the phone sends only commands.
This works on every network, Connect+ included, because nothing but small JSON moves.

The hub never starts its own output by itself. It starts only after a phone asks: a `mode` /
`output` command, or `hello` from a layout whose audio block says `"mode": "remote"`. Back to
`listen` / `phone` stops the hub's player and leaves the state `paused`.

## What the app can say truthfully

| Situation | What the app knows |
|---|---|
| Direct link up, or a LAN connection | plays on the phone |
| Neither, item has a `url` | plays on the phone from the URL |
| Neither, `output.available` true | "Can't play here from this network"; it can offer the hub's speakers (remote) |
| Neither, `output.available` false | "Can't connect from this network"; titles, queue and thumbnail still show |

## Direct link additions (2.0.2)

- `direct_answer` gains `hubNet`: `{ "ipv6": bool, "tcp": bool, "nat": "open" | "easy" | "hard" |
  "unknown" }`. The hub never asks a router to open a port, so there is nothing else to report.
- The answer may carry up to 25 extra `a=candidate` lines of type `srflx`: the address STUN saw
  of the hub's port, and on a sequential NAT the next ports it will be given. After answering,
  the hub may send STUN binding indications from its port to ports next to the phone's public
  one; a STUN or ICE stack ignores them.
- `direct_answer.error` gains `no_route`: the hub knows no candidate pair can work.
- A `direct_offer` with `"restart": true` for a live session renegotiates that session (ICE
  restart); the data channel and the video tracks survive.

Details: [direct-link.md](direct-link.md).
