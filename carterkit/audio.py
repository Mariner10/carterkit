"""Hub audio, hub side (CAR-TER ControlDocs audio.md; wire: docs/hub-audio-wire.md).

`hub.audio(folder)` serves a folder of music (or a list of sources) to the app's player:
`audio_state`, `audio_read`, `audio_live`, the transport commands, the queue and artwork.

The rule: audio bytes travel only on the direct link (raw, on its `rpc` data channel) or on a
LAN connection (base64 in a MeshSocket message). They never go through the Connect+ relay, or
any relay out on the internet: there a read is refused with `no_media_path`, and only small JSON
(state, queue, commands, volume) and a small artwork thumbnail are sent.
"""
from __future__ import annotations

import base64
import ipaddress
import time
import wave
from pathlib import Path
from urllib.parse import urlsplit

from . import direct

MAX_CHUNK = 131072            # audio.md: the hard cap per audio_read chunk
THUMB_MAX = 24576             # the largest artwork a relay may carry (one small frame)
THUMB_PX = 160
BUDGET = 6                    # audio_reads a second each phone may send
#: suffix -> (codec, container, lossless)
CODECS = {".flac": ("flac", "flac", True), ".m4a": ("aac", "m4a", False),
          ".mp3": ("mp3", "mp3", False), ".wav": ("pcm", "wav", True),
          ".aif": ("pcm", "aiff", True), ".aiff": ("pcm", "aiff", True),
          ".caf": ("alac", "caf", True), ".opus": ("opus", "ogg", False)}
REFUSED = "no_media_path"
#: the codecs the app decodes (its AudioCodec enum); anything else kills the whole audio_state
APP_CODECS = frozenset({"flac", "alac", "aac", "mp3", "opus", "pcm"})
#: URL endings that are not local file types: (codec, container, lossless)
URL_CODECS = {".aac": ("aac", "adts", False), ".mp4": ("aac", "m4a", False),
              ".ogg": ("opus", "ogg", False), ".m3u8": ("aac", "hls", False)}


# ─── which path a request came on ────────────────────────────────────────────
def is_local_url(url) -> bool:
    """True when a relay URL points at this network: a private, loopback or link-local IPv4,
    an IPv6 ULA or link-local address, `localhost` or a `.local` name. The app's own rule."""
    if not isinstance(url, str) or not url:
        return False
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    if not host:
        return False
    if host == "localhost" or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False
    if ip.version == 4:
        return ip.is_private or ip.is_loopback or ip.is_link_local
    return ip.is_loopback or ip.is_link_local or ip in ipaddress.ip_network("fc00::/7")


def media_path(hub) -> str:
    """`direct` inside a direct-link rpc request; else `local` when the hub's own connection is
    the embedded relay or a relay on this network; else `relay` (Connect+, or any relay on the
    internet). Only the hub's own state decides: nothing in a request can claim a path."""
    if direct.VIA.get() == "direct":
        return "direct"
    conn = getattr(hub, "connection", None)
    kind = getattr(conn, "kind", None)
    if kind == "local":
        return "local"
    if kind == "selfhosted" and is_local_url(getattr(conn, "url", None)):
        return "local"
    return "relay"


# ─── the library ─────────────────────────────────────────────────────────────
class Track:
    """One queue entry: its `item` (as audio_state sends it) and where the bytes are."""

    def __init__(self, item: dict, path: Path | None = None, url: str | None = None):
        self.item, self.path, self.url = item, path, url

    def size(self) -> int:
        return self.path.stat().st_size if self.path is not None else 0

    def read(self, offset: int, length: int) -> bytes:
        if self.path is None:
            return b""
        with open(self.path, "rb") as f:
            f.seek(offset)
            return f.read(length)


def _probe(path: Path, item: dict, rendition: dict, art: dict, n: int) -> None:
    """Fill duration, format, tags and embedded art. `wave` for WAV; mutagen when installed."""
    if rendition["container"] == "wav":
        try:
            with wave.open(str(path)) as w:
                rate, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
                rendition.update(sampleRate=rate, channels=ch, bitDepth=8 * width,
                                 bitrate=rate * ch * 8 * width)
                item["duration"] = round(w.getnframes() / rate, 3) if rate else 0
        except (wave.Error, EOFError, OSError):
            pass
    try:
        import mutagen
    except ImportError:
        return
    try:
        tags = mutagen.File(path, easy=False)
        easy = mutagen.File(path, easy=True)
    except Exception:                       # a file mutagen cannot read still plays
        return
    if tags is None:
        return
    info = tags.info
    if getattr(info, "length", 0):
        item["duration"] = round(info.length, 3)
    for src, dst in (("sample_rate", "sampleRate"), ("channels", "channels"), ("bitrate", "bitrate")):
        if getattr(info, src, None):
            rendition[dst] = getattr(info, src)
    if getattr(info, "bits_per_sample", None):
        rendition["bitDepth"] = info.bits_per_sample
    if str(getattr(info, "codec", "")).startswith("alac"):
        rendition.update(codec="alac", lossless=True)
    for key in ("title", "artist", "album"):
        if easy is not None and easy.get(key):
            item[key] = easy[key][0]
    pic = _picture(tags)
    if pic:
        art[f"art-{n}"] = pic


def _picture(tags):
    """Embedded front cover as (bytes, mime): FLAC pictures, ID3 APIC, m4a covr."""
    for pic in getattr(tags, "pictures", None) or []:
        return bytes(pic.data), pic.mime
    inner = getattr(tags, "tags", None)
    if inner is None:
        return None
    for key in list(inner.keys()):
        if str(key).startswith("APIC"):
            return bytes(inner[key].data), inner[key].mime
    covr = inner.get("covr") if hasattr(inner, "get") else None
    if covr:
        raw = bytes(covr[0])
        return raw, "image/png" if raw[:4] == b"\x89PNG" else "image/jpeg"
    return None


def make_thumb(data: bytes, mime: str):
    """A thumbnail small enough for one relay frame, as (bytes, mime), or None. With Pillow:
    a THUMB_PX JPEG. Without it: the picture itself, only when it is already small enough."""
    try:
        import io

        from PIL import Image
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((THUMB_PX, THUMB_PX))
        for quality in (80, 60, 40):
            out = io.BytesIO()
            img.save(out, "JPEG", quality=quality)
            if out.tell() <= THUMB_MAX:
                return out.getvalue(), "image/jpeg"
        return None
    except ImportError:
        pass
    except Exception:                       # not a picture Pillow reads
        return None
    return (data, mime) if len(data) <= THUMB_MAX else None


class Library:
    """The tracks in queue order, plus artwork bytes by ref (`art-3`, `art-3-thumb`)."""

    def __init__(self, tracks=None, art=None):
        self.tracks: list[Track] = list(tracks or [])
        self.art: dict[str, tuple[bytes, str]] = dict(art or {})

    def track(self, item_id) -> Track | None:
        return next((t for t in self.tracks if t.item["id"] == item_id), None)

    def _attach_art(self, item: dict, ref: str | None) -> None:
        if not ref or ref not in self.art:
            return
        data, mime = self.art[ref]
        item["artwork"] = {"ref": ref, "bytes": len(data), "type": mime}
        tref = f"{ref}-thumb"
        if tref not in self.art:
            thumb = make_thumb(data, mime)
            if thumb is None:
                return
            self.art[tref] = thumb
        tdata, tmime = self.art[tref]
        item["artwork"]["thumb"] = {"ref": tref, "bytes": len(tdata), "type": tmime}

    @classmethod
    def from_folder(cls, folder) -> "Library":
        """Every audio file in `folder`, in name order. Art: embedded pictures (mutagen), else
        `cover.jpg` / `folder.jpg` / `cover.png` beside the files."""
        return cls().add_folder(folder)

    @classmethod
    def from_sources(cls, sources) -> "Library":
        """A queue from a list, in order: a file path, a folder path, or a public URL the phone
        plays by itself: `{"url": "https://…", "title": …, "artist": …, "live": True}`."""
        lib = cls()
        for src in sources:
            if isinstance(src, dict):
                lib.add_url(**src)
                continue
            if not isinstance(src, (str, Path)):
                raise ValueError(f"audio source {src!r}: give a file, a folder or {{'url': …}}")
            path = Path(src).expanduser()
            if path.is_dir():
                lib.add_folder(path)
            elif path.is_file() and path.suffix.lower() in CODECS:
                lib.add_file(path)
            else:
                raise ValueError(f"audio source {str(src)!r} is not a file or a folder of audio")
        return lib

    def add_folder(self, folder) -> "Library":
        folder = Path(folder).expanduser()
        cover = None
        for name, mime in (("cover.jpg", "image/jpeg"), ("folder.jpg", "image/jpeg"),
                           ("cover.png", "image/png")):
            if (folder / name).is_file():
                cover = "art-cover" if "art-cover" not in self.art else f"art-cover-{len(self.art)}"
                self.art[cover] = ((folder / name).read_bytes(), mime)
                break
        for path in sorted(folder.iterdir()):
            if path.is_file() and path.suffix.lower() in CODECS and not path.name.startswith("."):
                self.add_file(path, cover)
        return self

    def add_file(self, path, cover: str | None = None) -> Track:
        path = Path(path)
        n = len(self.tracks)
        codec, container, lossless = CODECS[path.suffix.lower()]
        item = {"id": f"t-{n}", "title": path.stem, "artist": "", "album": "",
                "duration": 0, "live": False}
        # The app needs sampleRate, channels and bitrate; these hold until the file says more.
        rendition = {"id": "main", "codec": codec, "container": container,
                     "lossless": lossless, "sampleRate": 44100, "channels": 2, "bitrate": 0,
                     "bytes": path.stat().st_size}
        _probe(path, item, rendition, self.art, n)
        item["renditions"] = [rendition]
        self._attach_art(item, f"art-{n}" if f"art-{n}" in self.art else cover)
        track = Track(item, path=path)
        self.tracks.append(track)
        return track

    def add_url(self, url=None, *, title: str | None = None, artist: str = "", album: str = "",
                duration: float = 0, live: bool = False, codec: str | None = None,
                container: str | None = None, bitrate: int = 0, sample_rate: int = 44100,
                channels: int = 2, artwork: str | None = None) -> Track:
        """A public https URL (radio, a stream, a file on the web). The hub hands the phone the
        URL and the phone plays it directly: no hub bytes on any path, so it works on every
        network. `codec`/`container` are guessed from the URL's ending when not given."""
        if not _is_https(url):
            raise ValueError(f"audio url {url!r}: only https:// URLs play on the phone")
        if artwork is not None and not _is_https(artwork):
            raise ValueError(f"audio artwork {artwork!r}: only https:// URLs")
        suffix = Path(urlsplit(url).path).suffix.lower()
        g_codec, g_container, _ = CODECS.get(suffix, URL_CODECS.get(suffix, ("mp3", "mp3", False)))
        codec, container = codec or g_codec, container or g_container
        if codec not in APP_CODECS:
            raise ValueError(f"audio codec {codec!r}: the app plays {', '.join(sorted(APP_CODECS))}")
        n = len(self.tracks)
        item = {"id": f"t-{n}", "title": title or Path(urlsplit(url).path).stem or url,
                "artist": artist, "album": album, "duration": 0 if live else duration,
                "live": bool(live),
                "renditions": [{"id": "main", "codec": codec, "container": container,
                                "lossless": codec in ("flac", "alac", "pcm"),
                                "sampleRate": sample_rate, "channels": channels,
                                "bitrate": bitrate, "url": url}]}
        if artwork:
            item["artwork"] = {"url": artwork}
        track = Track(item, url=url)
        self.tracks.append(track)
        return track


def _is_https(url) -> bool:
    try:
        parts = urlsplit(url) if isinstance(url, str) else None
    except ValueError:
        return False
    return bool(parts and parts.scheme == "https" and parts.hostname)



# ─── the server ──────────────────────────────────────────────────────────────
VERBS = ("play", "pause", "next", "previous", "seek", "shuffle", "repeat", "like", "listen")


class AudioServer:
    """The queue and its state, and the handlers for `audio_command`, `audio_read` and
    `audio_live`. One queue shared by every phone: state changes are broadcast."""

    def __init__(self, hub, library: Library, output="auto"):
        self.hub, self.library = hub, library
        # Hub-side playback (the phone as a remote): a system player, or None when there is none.
        if output == "auto":
            from .audio_player import find_player
            output = find_player()
        self.player = output or None
        self.output, self.volume = "phone", 1.0          # where sound comes out; hub volume 0-1
        self.clock, self._since, self._loaded = time.monotonic, 0.0, None
        if self.player is not None:
            self.player.on_end = self._hub_track_ended
        self.order = list(range(len(library.tracks)))    # queue order (shuffle reorders it)
        self.cursor, self.state, self.position, self.rev = 0, "paused", 0.0, 0
        self.shuffle, self.repeat, self.liked = False, "off", {}
        self.feeds: dict = {}

    # state ------------------------------------------------------------------
    def _track(self, cursor=None) -> Track | None:
        c = self.cursor if cursor is None else cursor
        return self.library.tracks[self.order[c]] if 0 <= c < len(self.order) else None

    def _next_cursor(self) -> int | None:
        if not self.order:
            return None
        if self.cursor + 1 < len(self.order):
            return self.cursor + 1
        return 0 if self.repeat == "all" else None

    def capabilities(self) -> list:
        return list(VERBS) + (["remote", "volume"] if self.player is not None else [])

    def _on_hub(self) -> bool:
        return self.output == "hub" and self.player is not None

    def current_position(self) -> float:
        """Seconds into the track. While the hub itself plays, the clock moves it on."""
        if self._on_hub() and self.state == "playing" and self._loaded is not None:
            return self.position + (self.clock() - self._since)
        return self.position

    def audio_state(self) -> dict:
        cur = self._track()
        nxt = self._next_cursor()
        item = cur.item if cur else None
        out = {"where": self.output if self.player is not None else "phone",
               "available": self.player is not None,
               "player": getattr(self.player, "name", None) if self.player is not None else None,
               "volume": self.volume if self.player is not None else None}
        return {"msg_type": "audio_state", "rev": self.rev,
                "state": self.state if item else "stopped",
                "position": self.current_position(), "at": int(time.time() * 1000),
                "output": out,
                "item": item, "next": self._track(nxt).item if nxt is not None else None,
                "capabilities": self.capabilities(), "shuffle": self.shuffle,
                "repeat": self.repeat, "liked": self.liked.get(item["id"]) if item else None,
                "queue": {"index": self.cursor, "count": len(self.order)}, "budget": BUDGET}

    def queue(self) -> dict:
        """The queue as ordinary hub data, for a `list` bound to msg_type `queue`."""
        rows = []
        for n, i in enumerate(self.order):
            it = self.library.tracks[i].item
            rows.append({"id": it["id"], "title": it["title"], "artist": it.get("artist", ""),
                         "duration": it.get("duration", 0),
                         "now": "Playing" if n == self.cursor else ""})
        return {"msg_type": "queue", "items": rows}

    async def _say(self, msg_type: str, data: dict) -> None:
        try:
            await self.hub.broadcast(msg_type, data)
        except ConnectionError:             # not connected yet: the next hello carries it
            pass

    async def changed(self) -> None:
        self.rev += 1
        await self._say("audio_state", self.audio_state())
        await self._say("queue", self.queue())

    def add_live(self, item_id: str, *, title: str, codec: str, container: str,
                 artist: str = "", bitrate: int = 0, sample_rate: int = 44100,
                 channels: int = 2, chunk_ms: int = 250) -> "LiveFeed":
        """Add an endless stream to the queue. Feed it with the returned feed's `push(bytes)`:
        one chunk of the encoded stream every `chunk_ms`."""
        if codec not in APP_CODECS:
            raise ValueError(f"audio codec {codec!r}: the app plays {', '.join(sorted(APP_CODECS))}")
        item = {"id": item_id, "title": title, "artist": artist, "album": "", "duration": 0,
                "live": True,
                "renditions": [{"id": "main", "codec": codec, "container": container,
                                "lossless": False, "sampleRate": sample_rate,
                                "channels": channels, "bitrate": bitrate}]}
        self.library.tracks.append(Track(item))
        self.order.append(len(self.library.tracks) - 1)
        feed = self.feeds[item_id] = LiveFeed(item_id, chunk_ms)
        return feed

    # commands ---------------------------------------------------------------
    async def command(self, data: dict):
        """`audio_command`. Only `hello` has a reply (the current `audio_state`)."""
        verb, value = data.get("verb"), data.get("value")
        if verb == "hello":
            if data.get("mode") == "remote" and self.player is not None and self.output != "hub":
                self.output = "hub"         # a layout in mode: remote; nothing sounds until play
                self.rev += 1
            await self._say("queue", self.queue())
            return self.audio_state()
        cur = self._track()
        self.position = self.current_position()         # freeze the clock, then apply the verb
        self._since = self.clock()
        before = (cur.item["id"] if cur else None, self.state)
        if verb in ("play", "pause"):
            self.state = "playing" if verb == "play" else "paused"
        elif verb == "toggle":
            self.state = "paused" if self.state == "playing" else "playing"
        elif verb == "stop":
            self.state, self.position = "stopped", 0.0
        elif verb in ("next", "advanced"):
            auto = verb == "advanced"
            # `advanced` names the item the phone left. When that is no longer the current one,
            # another phone already reported it: the queue moves once, not once per phone.
            left = data.get("item")
            if auto and isinstance(left, str) and cur is not None and left != cur.item["id"]:
                return None
            nxt = self.cursor if (auto and self.repeat == "one") else self._next_cursor()
            if nxt is None:
                if not auto:
                    return None
                self.state = "stopped"
            else:
                self.cursor = nxt
            self.position = 0.0
        elif verb == "previous":
            if self.cursor > 0:
                self.cursor -= 1
            self.position = 0.0
        elif verb == "ended":
            self.state = "stopped"
        elif verb == "seek":
            self.position = max(0.0, _num(data.get("position"), _num(value, 0.0)))
        elif verb == "skip":
            self.position = max(0.0, self.position + _num(value, 0.0))
        elif verb == "shuffle":
            self._set_shuffle((not self.shuffle) if not isinstance(value, bool) else value)
        elif verb == "repeat":
            self.repeat = value if value in ("off", "all", "one") else \
                {"off": "all", "all": "one"}.get(self.repeat, "off")
        elif verb in ("like", "dislike") and cur is not None:
            want = verb == "like"
            key = cur.item["id"]
            self.liked[key] = None if self.liked.get(key) is want else want
        elif verb == "volume":
            self.volume = min(1.0, max(0.0, _num(value, self.volume)))
        elif verb in ("mode", "output", "remote", "listen"):
            want_hub = verb == "remote" or value in ("remote", "hub")
            if want_hub and self.player is None:
                return None                 # no player on this hub: the state already says so
            if not want_hub and self.output == "hub" and self.state == "playing":
                self.state = "paused"       # the hub goes quiet; the phone decides when it plays
            self.output = "hub" if want_hub else "phone"
        else:
            return None
        await self._drive_player(verb, before)
        await self.changed()
        return None

    async def _drive_player(self, verb: str, before: tuple) -> None:
        """Make the hub's own player match the state. Only when the output is the hub: with the
        output on the phone the hub makes no sound, whatever the commands are."""
        p = self.player
        if p is None:
            return
        cur = self._track()
        cur_id = cur.item["id"] if cur else None
        if self.output != "hub" or cur is None or self.state == "stopped":
            if self._loaded is not None or (verb in ("mode", "output", "listen") and before[1] == "playing"):
                await p.stop()
            self._loaded = None
            return
        if self.state == "paused":
            if self._loaded == cur_id:
                if before[1] == "playing":
                    await p.pause()
                elif verb in ("seek", "skip"):
                    await p.seek(self.position)
            elif self._loaded is not None:  # paused on another track: load it on the next play
                await p.stop()
                self._loaded = None
            return
        if self._loaded != cur_id or verb in ("next", "previous", "advanced"):
            await p.play(cur.url or cur.path, self.position, self.volume)
            self._loaded = cur_id
        elif before[1] != "playing":
            await p.resume()
        elif verb in ("seek", "skip"):
            await p.seek(self.position)
        elif verb == "volume":
            await p.set_volume(self.volume)

    async def _hub_track_ended(self) -> None:
        """The hub's player reached the end of the track: move on, as a phone's `advanced` does."""
        if self._on_hub() and self.state == "playing":
            await self.command({"verb": "advanced"})

    def _set_shuffle(self, on: bool) -> None:
        import random
        here = self.order[self.cursor] if self.order else None
        self.shuffle = on
        if not self.order:
            return
        if on:
            rest = [i for i in range(len(self.library.tracks)) if i != here]
            random.shuffle(rest)
            self.order, self.cursor = [here] + rest, 0
        else:
            self.order = list(range(len(self.library.tracks)))
            self.cursor = here

    # bytes ------------------------------------------------------------------
    def read(self, data: dict) -> dict:
        """`audio_read`: a chunk of a track or of an artwork. Raw bytes on the direct link,
        base64 on a LAN connection, refused on a relay (a thumbnail excepted)."""
        path = media_path(self.hub)
        offset = _int(data.get("offset"), 0)
        length = max(1, min(_int(data.get("length"), MAX_CHUNK), MAX_CHUNK))
        reply = {"msg_type": "audio_data"}
        art = data.get("art")
        if art:
            reply.update(art=art, offset=offset)
            blob = self.library.art.get(art, (None, None))[0]
            if path == "relay" and not (str(art).endswith("-thumb") and blob is not None
                                        and len(blob) <= THUMB_MAX):
                return {**reply, "error": REFUSED, "path": path}
            if blob is None:
                return {**reply, "error": "not_found"}
            total = len(blob)
            if offset < 0 or offset > total:
                return {**reply, "error": "range"}
            chunk = blob[offset:offset + length]
        else:
            reply.update(item=data.get("item"), rendition=data.get("rendition"), offset=offset)
            if path == "relay":
                return {**reply, "error": REFUSED, "path": path}
            track = self.library.track(data.get("item"))
            if track is None or track.path is None:
                return {**reply, "error": "not_found"}
            total = track.size()
            if offset < 0 or offset > total:
                return {**reply, "error": "range"}
            chunk = track.read(offset, length)
        reply.update(total=total, eof=offset + len(chunk) >= total)
        reply["data"] = chunk if path == "direct" else base64.b64encode(chunk).decode()
        return reply

    def live(self, data: dict) -> dict:
        """`audio_live`: recent chunks of an endless stream. Refused on a relay."""
        path = media_path(self.hub)
        if path == "relay":
            return {"msg_type": "audio_live_data", "item": data.get("item"), "error": REFUSED,
                    "path": path}
        feed = self.feeds.get(data.get("item"))
        if feed is None:
            return {"msg_type": "audio_live_data", "item": data.get("item"), "error": "not_found"}
        return feed.reply(data.get("from"), _int(data.get("max"), 8))


def _num(v, default: float) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else default


def _int(v, default: int) -> int:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else default


# ─── hub mixin ───────────────────────────────────────────────────────────────
class HubAudio:
    """Mixin for Hub: `audio()`."""

    def audio(self, folder=None, *, sources=None, library: Library | None = None,
              output="auto", play: bool = False) -> AudioServer:
        """Serve a folder of audio files to the app's player (the layout's `audio` block names
        this hub). Sync; safe before the hub runs. Returns the server (queue, state).

        `output`: the hub's own sound output, for the phone as a remote. "auto" uses mpv or
        ffplay when the machine has one (see carterkit.audio_player); None turns it off. The hub
        plays nothing by itself: only after a phone selects it (`mode: remote`).

        `sources=[...]` instead of a folder: file paths, folder paths and public URLs
        (`{"url": "https://…", "title": …, "live": True}`) the phone plays by itself.
        `play=True` starts the queue in the playing state."""
        if sum(x is not None for x in (folder, sources, library)) != 1:
            raise ValueError("hub.audio(): give a folder, or sources=[...], not both and not neither")
        lib = library if library is not None else (
            Library.from_folder(folder) if folder is not None else Library.from_sources(sources))
        server = self.__dict__.get("_audio_server")
        if server is None:
            server = self._audio_server = AudioServer(self, lib, output)
            self.on("audio_command", lambda d: server.command(d))
            self.on("audio_read", lambda d: server.read(d))
            self.on("audio_live", lambda d: server.live(d))
        else:
            server.library, server.order, server.cursor = lib, list(range(len(lib.tracks))), 0
        if play:
            server.state = "playing"
        return server

    async def _audio_stop(self) -> None:
        """Hub.close(): the hub's own player stops with the hub (no sound left behind)."""
        server = self.__dict__.get("_audio_server")
        if server is not None and server.player is not None:
            server._loaded = None
            await server.player.stop()


# ─── live streams ────────────────────────────────────────────────────────────
class LiveFeed:
    """An endless stream: `push(bytes)` one chunk every `chunk_ms`; the last `keep` chunks
    (at least 10 s) stay for `audio_live`."""

    def __init__(self, item_id: str, chunk_ms: int = 250, keep_s: float = 20.0):
        self.item_id, self.chunk_ms = item_id, int(chunk_ms)
        self.keep = max(1, int(max(keep_s, 10.0) * 1000 / self.chunk_ms))
        self.chunks: list[bytes] = []
        self.first = 0                       # seq of chunks[0]

    @property
    def head(self) -> int:
        return self.first + len(self.chunks) - 1

    def push(self, chunk: bytes) -> None:
        self.chunks.append(bytes(chunk))
        if len(self.chunks) > self.keep:
            drop = len(self.chunks) - self.keep
            del self.chunks[:drop]
            self.first += drop

    def reply(self, start, limit: int) -> dict:
        out = {"msg_type": "audio_live_data", "item": self.item_id, "chunks": [],
               "head": self.head, "chunkMs": self.chunk_ms}
        if not self.chunks:
            return out
        seq = self.head if not isinstance(start, int) or isinstance(start, bool) \
            else min(max(start, self.first), self.head)
        size = 0
        while seq <= self.head and len(out["chunks"]) < max(1, limit):
            data = base64.b64encode(self.chunks[seq - self.first]).decode()
            if out["chunks"] and size + len(data) > MAX_CHUNK:
                break
            out["chunks"].append({"seq": seq, "data": data})
            size += len(data)
            seq += 1
        return out
