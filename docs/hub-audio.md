# Hub audio: your music on the phone

`hub.audio(folder)` turns a hub into a music source for the CAR-TER app. The layout's `audio`
block names the hub; the phone buffers, decodes and plays, and iOS shows it on the lock screen,
in Control Center, on AirPods and over AirPlay. The app side is described in the ControlDocs
(`carterkit doc audio`); the messages are in [hub-audio-wire.md](hub-audio-wire.md).

```python
import asyncio
from carterkit.layout import Layout

with Layout("Music", cols=4, rows=7) as ui:
    ui.audio("music", commands="hub",
             now_playing={"title": "{{title}}", "subtitle": "{{artist}} · {{album}}"})
    ui.image("art", span=(3, 4), sync=[{"method": "player", "key": "artwork"}])
    ui.label("song", span=(1, 4), sync=[{"method": "player", "key": "title"}])
    ui.button("pp", label="Play", action={"method": "player", "verb": "toggle"})

async def main():
    hub = ui.serve("secrets/hub.json", name="music")     # the name the audio block asks for
    hub.audio("~/Music/album")
    async with hub:                                      # connects and serves
        await hub.push_layout()
        await asyncio.Event().wait()                     # until Ctrl-C

asyncio.run(main())
```

A complete, runnable version: [`examples/music_folder.py`](../examples/music_folder.py)
(`python3 examples/music_folder.py ~/Music/album`, or add `--lan` to pair by QR with no account).

## Where the sound travels

Audio never goes through the Connect+ relay. The same is true for video.

| The phone reaches the hub… | What happens |
|---|---|
| on the same network (`--lan`, an embedded or self-hosted relay on a private address) | the hub sends the audio over that connection |
| from anywhere, and the direct link forms | the hub sends the audio peer to peer, on the direct link's data channel |
| from a network where the direct link cannot form | no audio bytes are sent. Titles, the queue, a small cover thumbnail and every button still work, and the phone can be a remote for the hub's own speakers. URL sources play |

The hub decides this from its own connection, not from anything the phone says. An `audio_read`
that arrives through Connect+ is answered with `error: "no_media_path"` and no bytes.

The direct link needs the `carter-direct` sidecar, which `pip install carterkit` brings on
common platforms. See [direct-link.md](direct-link.md), and run `carterkit direct doctor` to see
which phone networks can reach your hub.

## Sources

```python
hub.audio("~/Music/album")                       # every audio file in a folder, in name order
hub.audio(sources=[
    "~/Music/album",                             # a folder
    "~/Music/intro.flac",                        # one file
    {"url": "https://radio.example.com/live.mp3", "title": "Shed FM", "live": True},
    {"url": "https://cdn.example.com/talk.m4a", "title": "Talk", "artist": "Ann",
     "duration": 1800, "artwork": "https://cdn.example.com/talk.jpg"},
])
```

- **Files**: flac, m4a, mp3, wav, aiff, caf, opus. They stream best as m4a with the index at the
  front, FLAC with a SEEKTABLE, MP3 with a Xing header, CAF, WAV or AIFF.
- **URL sources**: the hub hands the phone the URL and the phone plays it itself. The hub sends
  no bytes on any path, so a URL source plays on every network. `https` only (iOS refuses plain
  http). `codec` and `container` are guessed from the URL's ending; pass them when it has none.
  Needs CAR-TER 2.0.2; an older app shows the item and cannot play it.
- **A stream the hub makes itself**: `feed = hub.audio(...).add_live("radio", title="Shed radio",
  codec="aac", container="adts")`, then `feed.push(chunk)` every 250 ms. The last 20 s stay
  available.

`pip install "carterkit[audio]"` adds mutagen (tags, durations, embedded cover art) and Pillow
(cover thumbnails). Without them the file name is the title, and only a cover that is already
small gets a thumbnail. Cover art is the embedded picture, else `cover.jpg`, `folder.jpg` or
`cover.png` in the folder.

## The phone as a remote

The hub can play on its own output, and the phone then only sends commands. That works on every
network, Connect+ included.

```json
"audio": { "hub": "music", "mode": "remote" }
```

- carterkit runs a player you already have: **mpv** when it is installed (pause, seek and volume
  happen in place), else **ffplay** from ffmpeg (a seek or volume change restarts it at the new
  position). Neither is bundled. Set `CARTERKIT_AUDIO_PLAYER` to a program path to choose, or to
  `none` to turn hub playback off; `hub.audio(folder, output=None)` does the same from code.
- With no player, `audio_state.output.available` is false and the app can say so.
- The hub never starts its own output by itself. It plays only after a phone selects it: a
  layout in `"mode": "remote"`, or a `mode` command. Switching back to the phone stops it.
- `volume` (0 to 1) sets the hub player's volume.

## What you get back

`hub.audio()` returns the server:

```python
player = hub.audio("~/Music/album", play=True)   # play=True: the queue starts in "playing"
player.audio_state()      # what the app is told
player.queue()            # rows for a list control bound to msg_type "queue"
player.library.tracks     # the items and where their bytes are
```

Every phone shares the one queue; a change from any phone is broadcast to all.

## Check a layout

`carterkit validate layout.json` warns `bad_audio` for an audio block the app would ignore:
no `hub`, an unknown `mode`, a `quality` rule that is not `best` / `lossless` / `lossy` or a list
of rendition ids, an unknown command slot, `seconds` on a slot that is not a skip.
