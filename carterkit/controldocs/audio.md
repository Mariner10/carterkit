---
type: audio
depth: complete
since: "2.0.1"
label: Audio
icon: music.note
category: system
fields:
  - name: hub
    since: "2.0.1"
    type: string
    description: "Required. The hub's target_name: it serves the audio and receives commands"
    summary: Which hub plays music
    does: Names the hub that serves the files and gets the transport commands.
  - name: mode
    since: "2.0.1"
    type: enum
    values: [listen, remote]
    default: listen
    description: "listen: this phone plays the audio. remote: the hub plays on its own speakers and this phone only controls it"
    summary: Play here or control the hub
    does: In listen mode the phone plays and shows Now Playing. In remote mode the hub plays on its own speakers and the phone is a remote with no Now Playing. Play, pause, next, seek and volume go to the hub, nothing is streamed, and it works on every network.
    valueHelp: {"listen": "the phone plays the audio", "remote": "the hub plays; the phone only controls it"}
  - name: quality
    since: "2.0.1"
    type: object
    description: "Rule per network: { local, wifi, cellular }, each best | lossless | lossy or an ordered list of rendition ids. Low Data Mode counts as cellular"
    summary: Quality per network
    does: Picks which rendition of a track starts, by the network in use; it never changes mid-track.
  - name: commands
    since: "2.0.1"
    type: object
    description: "hub (every command the hub lists in capabilities) or an object of slots: play, pause, toggle, next, previous, seek, skipForward, skipBackward, like, dislike, shuffle, repeat"
    summary: Lock-screen and headset commands
    does: Chooses which lock-screen, AirPods, Watch and Siri commands are live and what each one does.
  - name: nowPlaying
    since: "2.0.1"
    type: object
    description: "{ title, subtitle } templates over the current item's fields, e.g. {{title}}, {{artist}}"
    summary: Now Playing text
    does: Sets the title and subtitle iOS shows on the lock screen and in Control Center.
  - name: normalize
    since: "2.0.1"
    type: bool
    default: false
    description: Apply each item's gain (dB) so tracks play at the same loudness. Accepted, not applied yet
    summary: Even out loudness (not applied yet)
    does: Reserved for the gain the hub lists for each track; this version reads the setting and plays every track at its own level.
playerKeys:
  - { key: state, since: "2.0.1" }
  - { key: title, since: "2.0.1" }
  - { key: artist, since: "2.0.1" }
  - { key: album, since: "2.0.1" }
  - { key: artwork, since: "2.0.1" }
  - { key: position, since: "2.0.1" }
  - { key: duration, since: "2.0.1" }
  - { key: progress, since: "2.0.1" }
  - { key: buffered, since: "2.0.1" }
  - { key: format, since: "2.0.1" }
  - { key: quality, since: "2.0.1" }
  - { key: route, since: "2.0.1" }
  - { key: airplay, since: "2.0.1" }
  - { key: shuffle, since: "2.0.1" }
  - { key: repeat, since: "2.0.1" }
  - { key: liked, since: "2.0.1" }
  - { key: live, since: "2.0.1" }
  - { key: next.title, since: "2.0.1" }
  - { key: next.artist, since: "2.0.1" }
  - { key: next.artwork, since: "2.0.1" }
  - { key: link, since: "2.0.1" }
  - { key: output, since: "2.0.1" }
  - { key: volume, since: "2.0.1" }
  - { key: note, since: "2.0.1" }
commandSlots:
  - { slot: play, since: "2.0.1" }
  - { slot: pause, since: "2.0.1" }
  - { slot: toggle, since: "2.0.1" }
  - { slot: next, since: "2.0.1" }
  - { slot: previous, since: "2.0.1" }
  - { slot: seek, since: "2.0.1" }
  - { slot: skipForward, since: "2.0.1" }
  - { slot: skipBackward, since: "2.0.1" }
  - { slot: like, since: "2.0.1" }
  - { slot: dislike, since: "2.0.1" }
  - { slot: shuffle, since: "2.0.1" }
  - { slot: repeat, since: "2.0.1" }
---

A layout turns into a music system with a top-level `audio` block: at most one per layout,
only `hub` required. The hub sends the audio and artwork straight to the phone: over the layout's
own connection when that is on your local network, else over the direct link (the peer-to-peer
connection [[video]] uses). Audio never travels through Connect+: where neither path exists the
queue and the buttons still work and the `note` reading says why nothing plays (see "Where it plays").
An item the hub lists with a public https URL (a radio stream, a file on the web) plays on the phone
straight from that URL, on any network. The phone buffers, decodes and plays it, and iOS shows it on the lock screen, in Control
Center, the Dynamic Island, on Apple Watch, on AirPods and over AirPlay. CAR-TER has no
player screen: controls in the layout (labels, an image, a slider, buttons) bind to the
player, and iOS surfaces carry the rest. Playing needs the Audio background mode and runs in
the background only while sound is playing.

```json
"audio": {
  "hub": "music",
  "mode": "listen",
  "quality": { "local": "best", "wifi": "lossless", "cellular": "lossy" },
  "commands": "hub",
  "nowPlaying": { "title": "{{title}}", "subtitle": "{{artist}} · {{album}}" },
  "normalize": false
}
```

`quality` rules: `best` is the highest the hub offers, hi-res included; `lossless` is lossless
at 48 kHz or less, else the best lossy; `lossy` is the best lossy. `local` means the layout's
connection URL points at a private-network address or a `.local` host.

## Command slots

A slot is `"hub"` (send to the hub), an action object (runs like a button's action),
`{ "seconds": 15 }` for the skip slots, or absent (off). AirPods, Apple Watch, headphone
buttons and Siri's "skip" all reach the same slots. With `"commands": "hub"`, a hub that lists
`play` and `pause` also gets the headset's play/pause, and the skip slots need `skip` (15 s).
A slot's action sees the command's value as `{{value}}`: the seek position in seconds, the
signed skip, or the new shuffle or repeat mode.

```json
"commands": { "play": "hub", "pause": "hub", "next": "hub", "previous": "hub",
              "skipForward": { "seconds": 30 },
              "like": { "method": "meshsocket", "event": "route_msg_noreply",
                        "payload": { "target_name": "music", "type": "fav", "payload": {} } } }
```

## The player

### Readings

Any control binds the player like a sensor:
`{ "type": "label", "id": "song", "sync": [{ "method": "player", "key": "title" }] }`

| Key | Type | Notes |
|---|---|---|
| `state` | string | `idle`, `loading`, `playing`, `paused`, `buffering`, `ended`, `error` |
| `title`, `artist`, `album` | string | From the current item |
| `artwork` | string | A URL an `image` control shows: the hub's https URL, or a `file:` URL of the cached art |
| `position`, `duration` | number (s) | Published at 2 Hz while playing, at once on seek or state change |
| `progress` | number 0-1 | |
| `buffered` | number (s) | Audio fetched ahead of the position |
| `format` | string | e.g. `FLAC 24/96`, `AAC 256` |
| `quality` | string | `hi-res`, `lossless` or `lossy` |
| `route` | string | Output name, e.g. `iPhone Speaker` or an AirPlay device |
| `airplay` | bool | Playing to an AirPlay device |
| `shuffle`, `repeat`, `liked` | | From the hub's state |
| `live` | bool | The item is a live stream |
| `next.title`, `next.artist`, `next.artwork` | | The hub's next item |
| `link` | string | How the phone reaches the hub: `direct`, `local`, `remote` (only small messages: nothing can stream) or `none` |
| `output` | string | `phone`, or `hub` while the hub plays on its own speakers |
| `volume` | number 0-1 | The hub's own output volume (1 when it has none) |
| `note` | string | A line to show when something cannot happen here, else empty: "Can't play here on this network. It works on home Wi-Fi and most mobile networks." or "Playing on music. This network can't stream to the phone." |

### Actions

```json
{ "type": "button", "id": "pp", "action": { "method": "player", "verb": "toggle" } }
{ "type": "slider", "id": "seek", "action": { "method": "player", "verb": "seek", "value": "{{value}}" },
  "sync": [{ "method": "player", "key": "position" }] }
```

A slider bound to `position` takes its upper bound from the track's `duration`, so it fills in
step with the song; its `max` applies only while `duration` is 0 or the item is `live`.

Verbs: `play`, `pause`, `toggle`, `stop`, `next`, `previous`, `seek` (seconds), `skip` (± seconds),
`like`, `dislike`, `shuffle`, `repeat`, `volume` (0 to 1, the hub's own speakers) and `output`
(`hub` or `phone`: where the sound comes out).

### Where it plays

| The phone reaches the hub… | Listen | Remote |
|---|---|---|
| on your local network | the phone plays | the phone controls the hub's speakers |
| away, direct link up | the phone plays | the phone controls the hub's speakers |
| away, no direct path | the queue and the buttons work; nothing plays on the phone | the phone controls the hub's speakers |

Away with no direct path the player's controls stay usable and `note` says why nothing plays. A hub
with speakers of its own (it lists `remote`) can take over: a button with
`{ "method": "player", "verb": "output", "value": "hub" }` starts it there, and `note` then reads
"Playing on …". The hub never switches to its own speakers by itself. While the hub plays, the
phone fetches nothing; `state`, `position` and the titles are the hub's.

An item with a `url` (an https stream or file the hub lists) plays on the phone from that URL on
every network, with no bytes from the hub. A live one (radio) plays through iOS's own streaming
player and starts again at the live edge after a pause.

A hub that does not answer (its audio server is not running) shows as `state` `error` after 10
seconds, the controls say "music isn't answering. Check that the hub is running.", and the phone
keeps asking every 10 seconds, so starting the hub is enough.

### In the editor

`...` › Audio player turns the block on or off and sets `hub`, `mode` (This phone or The hub's
speakers) and the Wi-Fi and mobile-data `quality` (Best, Lossless, Smaller). `commands`,
`nowPlaying` and a list of rendition ids are edited in the layout's JSON.

```json
{ "type": "label", "id": "why", "sync": [{ "method": "player", "key": "note" }] }
{ "type": "button", "id": "there", "label": "Play on the hub",
  "action": { "method": "player", "verb": "output", "value": "hub" } }
{ "type": "slider", "id": "vol", "min": 0, "max": 1,
  "action": { "method": "player", "verb": "volume", "value": "{{value}}" },
  "sync": [{ "method": "player", "key": "volume" }] }
```

## What the hub sends and answers

The messages (`audio_state`, `audio_read` and `audio_data`, `audio_live`, `audio_command`, the
`queue` broadcast) are specified in carterkit's wire page (`hub-audio-wire.md` in its docs folder). In short: state and
commands are small JSON and travel on any connection; audio bytes travel raw on the direct
link's data channel or base64 on a local connection, in chunks of at most 131072 bytes (128 KiB);
a hub refuses to send audio bytes through a relay, and the phone never asks it to.

```json
{ "msg_type": "audio_state", "rev": 12, "state": "playing", "position": 12.5, "at": 1731180000000,
  "item": { "id": "t-123", "title": "…", "artist": "…", "album": "…", "duration": 245.3, "live": false,
            "artwork": { "ref": "art-55", "bytes": 182044, "type": "image/jpeg",
                         "thumb": { "ref": "art-55-thumb", "bytes": 9120, "type": "image/jpeg" } },
            "renditions": [
              { "id": "flac", "codec": "flac", "container": "flac", "lossless": true,
                "sampleRate": 44100, "bitDepth": 16, "channels": 2, "bitrate": 910000, "bytes": 27917312 } ] },
  "next": null,
  "capabilities": ["play", "pause", "next", "previous", "seek", "like", "shuffle", "repeat", "listen", "remote", "volume"],
  "shuffle": false, "repeat": "off", "liked": null,
  "queue": { "index": 3, "count": 12 }, "budget": 6,
  "output": { "where": "phone", "available": true, "player": "mpv", "volume": 1.0 } }
```

- The app ignores a `rev` older than the last one it applied. `item` and `next` are an item or `null`.
- Every rendition must carry `id`, `codec` (`flac`, `alac`, `aac`, `mp3`, `opus` or `pcm`), `container`,
  `lossless`, `sampleRate`, `channels` and `bitrate`; a state with a rendition missing one is ignored whole.
- `artwork` is `{ "url": "https://…" }` (loads on any network) or `{ "ref", "bytes", "type" }` for art the
  hub serves itself. Over a relay the only art the phone asks the hub for is the thumbnail (`artwork.thumb`,
  at most 24 KiB); full-size art waits for a local connection or the direct link.
- `budget` is the `audio_read`s a second each phone may send (default 6). On `busy` the app backs off.
- Verbs in `audio_command` are the command slots plus `hello` (sent when the layout opens, with the
  layout's `mode` and the `path` the phone has: `direct`, `local` or `relay`; the reply is `audio_state`),
  `advanced` (the phone moved on to `next` by itself; it names the item it left) and `ended`.
- Several phones: the hub sees which phone sent each command and decides whether they share one queue.

## Files that stream well

Serve streamable files: m4a (AAC, ALAC) with the index at the front (fast-start), FLAC with a
SEEKTABLE, MP3 with a Xing or VBRI header, CAF, WAV and AIFF. Other files still play, but
starting and seeking are slower.

## The smallest hub that works

With carterkit: `hub.audio("~/Music/album")`, and an `audio` block naming that hub in the layout.
That is the whole hub: it serves the files, the queue and the art, and follows the rule that audio
never crosses a relay. A runnable example: carterkit `examples/music_folder.py`.

Writing your own hub: answer `hello` with `audio_state`. Answer `audio_read` with the file's bytes at
`offset`. On `next`, `previous` and `advanced`, update `item` and `next` and broadcast. About 40
lines in any language; the app does the buffering, retrying and pacing.

## Examples

### Everything the hub offers

Every command the hub lists goes to the hub; the lock screen shows the title, artist and album.

```json
{ "hub": "music", "commands": "hub",
  "nowPlaying": { "title": "{{title}}", "subtitle": "{{artist}} · {{album}}" } }
```

### Podcast skips

Play, pause and seek go to the hub; skips jump 30 s forward and 15 s back; nothing else shows.

```json
{ "hub": "podcasts",
  "commands": { "play": "hub", "pause": "hub", "toggle": "hub", "seek": "hub",
                "skipForward": { "seconds": 30 }, "skipBackward": { "seconds": 15 } },
  "nowPlaying": { "title": "{{title}}", "subtitle": "{{album}}" } }
```

### Like sends the hub a message

The lock screen's like runs a layout action instead of the hub's own `like`.

```json
{ "hub": "music",
  "commands": { "toggle": "hub", "next": "hub", "previous": "hub",
                "like": { "method": "meshsocket", "event": "route_msg_noreply",
                          "payload": { "target_name": "music", "type": "fav", "payload": {} } } } }
```

### Best at home, smaller away

Highest quality at home, ALAC then AAC on other Wi-Fi, lossy on cellular (`normalize` is accepted and not applied yet).

```json
{ "hub": "music", "quality": { "local": "best", "wifi": ["alac", "aac"], "cellular": "lossy" },
  "normalize": true }
```

### Control the hub's speakers

The hub plays on its own speakers; this phone is the remote and shows no Now Playing.

```json
{ "hub": "speakers", "mode": "remote" }
```

## A minimal music layout

An `image` bound to `artwork`, two `label`s (title, artist), a `slider` for position with
`seek`, three `button`s (previous, toggle, next), an [[airplay]] control, and a `list` fed by
the hub's own queue broadcast (queue data is ordinary hub data, not a player reading).

```json
{ "audio": { "hub": "music" },
  "tabs": [{ "title": "Music", "grid": { "columns": 4, "rows": 6 }, "children": [
    { "type": "image", "id": "art", "position": [0, 0], "span": [2, 4],
      "sync": [{ "method": "player", "key": "artwork" }] },
    { "type": "label", "id": "song", "position": [2, 0], "span": [1, 4],
      "sync": [{ "method": "player", "key": "title" }] },
    { "type": "label", "id": "who", "position": [3, 0], "span": [1, 4],
      "sync": [{ "method": "player", "key": "artist" }] },
    { "type": "slider", "id": "seek", "position": [4, 0], "span": [1, 4],
      "action": { "method": "player", "verb": "seek", "value": "{{value}}" },
      "sync": [{ "method": "player", "key": "position" }] },
    { "type": "button", "id": "prev", "label": "Back", "position": [5, 0],
      "action": { "method": "player", "verb": "previous" } },
    { "type": "button", "id": "pp", "label": "Play", "position": [5, 1],
      "action": { "method": "player", "verb": "toggle" } },
    { "type": "button", "id": "next", "label": "Next", "position": [5, 2],
      "action": { "method": "player", "verb": "next" } },
    { "type": "airplay", "id": "route", "position": [5, 3] }
  ] }] }
```

## Notes

- Playing audio keeps the app running in the background; nothing plays silence to stay alive.
  See [[background]] (`audio.playback`) for keeping it going after the layout closes.
- The first layout that starts playback owns Now Playing; one player runs app-wide.
- `nowPlaying` templates take `{{title}}`, `{{artist}}`, `{{album}}` and `{{id}}`; an empty
  field leaves no stray separator at either end. Now Playing changes only when the item, the
  play state, the art or a seek does; iOS moves the progress bar itself.
- `ref` art is read in chunks like audio and kept on the phone; Now Playing gets it at up to
  1024 px, and an `image` bound to `artwork` shows its `file:` URL.
- No lyrics, equalizer or in-app player screen: the layout is the interface.
