"""A folder of music becomes a player on the phone.
Run: python3 examples/music_folder.py ~/Music/album          (your saved hub credential)
     python3 examples/music_folder.py ~/Music/album --lan    (no account: pair by QR at home)

`hub.audio(folder)` serves the files; `ui.audio("music")` tells the layout which hub to ask. The
phone plays the audio and shows it on the lock screen. The bytes travel on the direct link (needs
the `carter-direct` sidecar, which pip installs on common platforms) or, with --lan, straight over
your own network. They never go through the Connect+ relay: away from home on a network that
blocks direct connections the player says "Can't connect from this network", and the queue,
titles and buttons still work. `pip install "carterkit[audio]"` adds tags, durations and cover
art (mutagen) and small thumbnails (Pillow); without them the file names are the titles."""
import asyncio
import os
import sys

from carterkit.layout import Layout
from _common import HINT, credential

HUB = "music"                      # the hub's name: the layout's audio block asks for it

with Layout("Music", id="music-folder", cols=4, rows=7) as ui:
    ui.audio(HUB, commands="hub",
             now_playing={"title": "{{title}}", "subtitle": "{{artist}} · {{album}}"})
    ui.image("art", span=(3, 4), sync=[{"method": "player", "key": "artwork"}])
    ui.label("song", span=(1, 4), sync=[{"method": "player", "key": "title"}])
    ui.label("who", span=(1, 4), sync=[{"method": "player", "key": "artist"}])
    ui.slider("seek", span=(1, 4), min=0, max=600,
              sync=[{"method": "player", "key": "position"}],
              action={"method": "player", "verb": "seek", "value": "{{value}}"})
    ui.button("prev", label="Back", action={"method": "player", "verb": "previous"})
    ui.button("pp", label="Play", span=(1, 2), action={"method": "player", "verb": "toggle"})
    ui.button("next", label="Next", action={"method": "player", "verb": "next"})


async def run(hub, folder, forever=True, pair=False):
    player = hub.audio(folder)
    async with hub:
        print(f"{len(player.library.tracks)} tracks from {folder}")
        if pair:
            print("Scan this in CAR-TER (layout list > Scan):", hub.qr_json())
            await hub.wait_for_device(timeout=600)
        await hub.push_layout()
        print("Tap Play on the phone. Ctrl-C stops.")
        while forever:
            await asyncio.sleep(1)
    return player


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    lan = "--lan" in argv
    if not lan and not credential():
        print(HINT + " Or add --lan to pair by QR on your own network, with no account.")
        return 1
    folder = os.path.expanduser(args[0] if args else os.environ.get("CARTER_MUSIC", "~/Music"))
    if not os.path.isdir(folder):
        print(f"{folder} is not a folder. Give the folder with your music as the first argument.")
        return 1
    hub = ui.serve(None, name=HUB, host="0.0.0.0") if lan else ui.serve(credential(), name=HUB)
    try:
        asyncio.run(run(hub, folder, pair=lan))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
