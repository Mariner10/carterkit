"""hub.audio(sources=[...]): files, folders and public URLs the phone plays by itself."""
import pytest

import carterkit.audio as audio
from carterkit import Hub
from test_audio import _wav, as_relay, ask, music, run  # noqa: F401  (music is a fixture)

STRICT = {"id": str, "codec": str, "container": str, "lossless": bool, "sampleRate": (int, float),
          "channels": (int, float), "bitrate": (int, float)}
CODECS = {"flac", "alac", "aac", "mp3", "opus", "pcm"}


def strict(rendition):
    """What the 2.0.1 app needs in EVERY rendition, or the whole audio_state fails to decode."""
    for key, kind in STRICT.items():
        assert isinstance(rendition.get(key), kind) and not (kind is not bool and
                                                             isinstance(rendition[key], bool)), key
    assert rendition["codec"] in CODECS


def test_a_url_source_carries_the_url_and_no_bytes():
    lib = audio.Library.from_sources([
        {"url": "https://radio.example.com/live.mp3", "title": "Shed FM", "live": True},
        {"url": "https://cdn.example.com/talk.m4a", "title": "Talk", "artist": "Ann",
         "duration": 1800, "artwork": "https://cdn.example.com/talk.jpg"}])
    radio, talk = (t.item for t in lib.tracks)
    assert radio["id"] == "t-0" and radio["live"] is True and radio["duration"] == 0
    r = radio["renditions"][0]
    strict(r)
    assert r["url"] == "https://radio.example.com/live.mp3" and r["codec"] == "mp3"
    assert "bytes" not in r
    strict(talk["renditions"][0])
    assert talk["renditions"][0]["codec"] == "aac" and talk["renditions"][0]["container"] == "m4a"
    assert talk["artist"] == "Ann" and talk["duration"] == 1800 and talk["live"] is False
    assert talk["artwork"] == {"url": "https://cdn.example.com/talk.jpg"}


@pytest.mark.parametrize("bad", [
    {"url": "http://radio.example.com/live.mp3"},        # iOS refuses plain http
    {"url": "ftp://x/y.mp3"}, {"url": "file:///etc/passwd"}, {"url": ""}, {"title": "no url"},
    {"url": "https://x/y.mp3", "codec": "wma"},
    {"url": "https://x/y.mp3", "artwork": "http://x/y.jpg"},
    42,
])
def test_bad_sources_are_refused_with_a_reason(bad):
    with pytest.raises(ValueError):
        audio.Library.from_sources([bad])


def test_files_folders_and_urls_mix_in_order(music, tmp_path):
    single = _wav(tmp_path / "zz single.wav", 0.5)
    lib = audio.Library.from_sources([str(single), music,
                                      {"url": "https://x.example.com/a.flac", "title": "Far"}])
    assert [t.item["title"] for t in lib.tracks] == ["zz single", "01 First", "02 Second", "Far"]
    assert [t.item["id"] for t in lib.tracks] == ["t-0", "t-1", "t-2", "t-3"]
    for t in lib.tracks:
        strict(t.item["renditions"][0])
    assert lib.tracks[3].item["renditions"][0]["lossless"] is True
    with pytest.raises(ValueError, match="not a file or a folder"):
        audio.Library.from_sources([str(tmp_path / "missing.wav")])


def test_a_url_item_costs_the_hub_no_bytes_on_any_path(music):
    async def go():
        hub = as_relay(Hub())                      # Connect+ only: a URL source still plays
        srv = hub.audio(sources=[{"url": "https://radio.example.com/live.aac", "title": "R",
                                  "live": True}], output=None)
        st = await ask(hub, "audio_command", {"verb": "hello", "mode": "listen", "path": "relay"})
        assert st["item"]["renditions"][0]["url"] == "https://radio.example.com/live.aac"
        assert st["item"]["live"] is True
        # a 2.0.1 app does not know `url` and asks for bytes: there are none, on any path
        assert (await ask(hub, "audio_read", {"item": "t-0", "offset": 0},
                          via="direct"))["error"] == "not_found"
        del srv
    run(go())


def test_the_hub_player_opens_the_same_url(music):
    from test_audio_remote import FakePlayer

    async def go():
        hub = Hub()
        fake = FakePlayer()
        fake_calls = fake.calls

        async def play(source, position, volume):
            fake_calls.append(("play", str(source)))
        fake.play = play
        hub.audio(sources=[{"url": "https://radio.example.com/live.aac", "title": "R"}], output=fake)
        await ask(hub, "audio_command", {"verb": "mode", "value": "remote"})
        await ask(hub, "audio_command", {"verb": "play"})
        assert fake_calls == [("play", "https://radio.example.com/live.aac")]
    run(go())


def test_folder_or_sources_not_both_and_not_neither(music):
    hub = Hub()
    with pytest.raises(ValueError):
        hub.audio()
    with pytest.raises(ValueError):
        hub.audio(music, sources=[music])
    assert hub.audio(music, play=True).audio_state()["state"] == "playing"


def test_every_rendition_the_server_can_emit_is_strict(music):
    srv = Hub().audio(music, output=None)
    srv.add_live("radio", title="R", codec="aac", container="adts")
    for t in srv.library.tracks:
        strict(t.item["renditions"][0])
    with pytest.raises(ValueError, match="codec"):
        srv.add_live("bad", title="B", codec="vorbis", container="ogg")
