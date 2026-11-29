"""The layout's `audio` block: `Layout.audio(...)` writes it, `validate` checks it (audio.md)."""
import pytest

import carterkit
from carterkit.layout import Layout


def _found(block):
    layout = {"name": "L", "version": 1, "tabs": [{"title": "T", "children": []}], "audio": block}
    return [f["detail"] for f in carterkit.validate_layout(layout) if f["kind"] == "bad_audio"]


def test_builder_writes_only_what_was_given():
    ui = Layout("Music")
    assert ui.audio("music") is ui
    assert ui.layout["audio"] == {"hub": "music"}
    ui.audio("music", mode="remote", quality={"local": "best", "cellular": ["aac"]},
             commands={"play": "hub", "skipForward": {"seconds": 30}},
             now_playing={"title": "{{title}}", "subtitle": "{{artist}}"}, normalize=False)
    assert ui.layout["audio"] == {
        "hub": "music", "mode": "remote", "quality": {"local": "best", "cellular": ["aac"]},
        "commands": {"play": "hub", "skipForward": {"seconds": 30}},
        "nowPlaying": {"title": "{{title}}", "subtitle": "{{artist}}"}, "normalize": False}
    assert [f for f in ui.validate() if f["kind"] == "bad_audio"] == []


def test_builder_refuses_what_the_app_would_misread():
    ui = Layout("Music")
    with pytest.raises(ValueError, match="hub"):
        ui.audio("")
    with pytest.raises(ValueError, match="mode"):
        ui.audio("music", mode="loud")


def test_good_blocks_are_clean():
    assert _found({"hub": "music"}) == []
    assert _found({"hub": "music", "commands": "hub", "mode": "listen",
                   "quality": {"local": "best", "wifi": "lossless", "cellular": "lossy"},
                   "nowPlaying": {"title": "{{title}}"}, "normalize": True}) == []
    assert _found({"hub": "m", "commands": {
        "like": {"method": "meshsocket", "event": "route_msg_noreply",
                 "payload": {"target_name": "m", "type": "fav", "payload": {}}},
        "skipBackward": {"seconds": 15}, "seek": "hub"}}) == []


@pytest.mark.parametrize("block,word", [
    ("music", "object"),
    ({}, "hub"),
    ({"hub": ""}, "hub"),
    ({"hub": "m", "mode": "speaker"}, "mode"),
    ({"hub": "m", "quality": "best"}, "quality"),
    ({"hub": "m", "quality": {"lan": "best"}}, "lan"),
    ({"hub": "m", "quality": {"wifi": "loseless"}}, "loseless"),
    ({"hub": "m", "quality": {"wifi": []}}, "wifi"),
    ({"hub": "m", "commands": "all"}, "commands"),
    ({"hub": "m", "commands": {"rewind": "hub"}}, "rewind"),
    ({"hub": "m", "commands": {"play": "phone"}}, "play"),
    ({"hub": "m", "commands": {"play": {"seconds": 15}}}, "seconds"),
    ({"hub": "m", "commands": {"skipForward": {"seconds": -1}}}, "seconds"),
    ({"hub": "m", "nowPlaying": {"title": 3}}, "title"),
    ({"hub": "m", "nowPlaying": {"artist": "x"}}, "artist"),
    ({"hub": "m", "normalize": "yes"}, "normalize"),
    ({"hub": "m", "volume": 3}, "volume"),
])
def test_bad_blocks_warn(block, word):
    found = _found(block)
    assert found and any(word in d for d in found), found
