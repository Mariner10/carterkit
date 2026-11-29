#!/usr/bin/env python3
"""Test rig for the direct link round (aif-iaght.19): ONE LAN hub that serves a test camera
(hub.camera), a music folder (hub.audio) and listens for the phone's sensors (publishers).

    python3 scripts/rtc_rig.py MUSIC_FOLDER CLIP.mp4 [--port 8767] [--pairing pairing.json]

Writes the pairing JSON (0600) for AUTO_PAIR, waits for the phone, pushes the layout, then prints
one status line every 2 s: direct sessions, audio reads by path, sensor frames by sensor."""
import argparse
import asyncio
import collections
import json
import os
import sys
import logging
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from carterkit.layout import Layout  # noqa: E402
from carterkit import direct as _direct  # noqa: E402

HUB = "rtc-rig"

with Layout("RTC rig", id="rtc-rig", cols=4, rows=9) as ui:
    ui.audio(HUB, commands="hub", now_playing={"title": "{{title}}", "subtitle": "{{artist}}"})
    ui.video("cam", span=(3, 4), label="Test camera", source="cam", hub=HUB)
    ui.label("song", span=(1, 4), sync=[{"method": "player", "key": "title"}])
    ui.slider("seek", span=(1, 4), min=0, max=60,
              sync=[{"method": "player", "key": "position"}],
              action={"method": "player", "verb": "seek", "value": "{{value}}"})
    ui.button("prev", label="Back", action={"method": "player", "verb": "previous"})
    ui.button("pp", label="Play", span=(1, 2), action={"method": "player", "verb": "toggle"})
    ui.button("next", label="Next", action={"method": "player", "verb": "next"})
    heading = ui.gauge("heading", label="Heading", span=(2, 2), min=0, max=360, listen="heading")
    battery = ui.gauge("battery", label="Battery", span=(2, 2), min=0, max=100, listen="battery")
    # a control bound to location: a publisher alone never raises the iOS location prompt (the app
    # asks only when something on screen needs the sensor)
    ui.label("where", span=(1, 4), sync=[{"method": "sensor", "sensor": "location.latitude"}])
    ui.publisher("heading", interval=0.5)
    ui.publisher("device", interval=2)
    ui.publisher("motion", interval=0.5)
    ui.publisher("location", interval=1)      # a simulator has this one: simctl location
    ui.batch_publishers()
    if os.environ.get("RIG_AWAKE"):       # hold the phone's screen on while the layout is in front
        ui._buf.layout["keepAwake"] = True

counts = collections.Counter()
last = {}


async def run(args):
    hub = ui.serve(None, name=HUB, host=args.host, port=args.port)
    player = hub.audio(args.music, output=None, play=args.play)
    hub.camera("cam", "file://" + os.path.abspath(args.clip))

    @hub.on("sensor")
    async def reading(frame):
        s = frame.get("sensor")
        counts[f"sensor.{s}"] += 1
        last[s] = {k: v for k, v in frame.items() if k not in ("msg_type", "device", "_relayFrom")}
        if s == "heading":
            await heading.push(round(frame.get("value") or 0))
        elif s == "device":
            await battery.push(round(frame.get("battery", frame.get("value")) or 0))

    # everything the hub hears as a broadcast, by msg_type (a sensor frame that never reaches the
    # handler above still shows here)
    _bc = hub.client._dispatch_broadcast

    async def heard(data):
        if isinstance(data, dict):
            counts[f"heard.{data.get('msg_type')}"] += 1
        return await _bc(data)
    hub.client._dispatch_broadcast = heard

    from carterkit import audio as _audio
    for name in ("read", "live"):
        def wrap(data, _orig=getattr(player, name), name=name):
            out = _orig(data)
            counts[f"audio_{name}@{_audio.media_path(hub)}" + (".refused" if "error" in out else "")] += 1
            return out
        setattr(player, name, wrap)
    _cmd = player.command

    async def command(data):
        counts[f"audio_command.{data.get('verb')}"] += 1
        return await _cmd(data)
    player.command = command

    # what the phone asks of the direct link, and how long each answer takes
    for name in ("_dx_hello", "_dx_offer", "_dx_close"):
        async def timed(data, _orig=getattr(hub, name), name=name):
            t = time.time()
            out = await _orig(data)
            brief = {k: (len(v) if k == "sdp" else v) for k, v in (out or {}).items()
                     if k in ("error", "sdp", "video", "ok")} if isinstance(out, dict) else out
            print(f"{name[4:]} {data.get('session', '')} want={data.get('want')} -> {brief} "
                  f"in {time.time() - t:.2f} s", flush=True)
            if name == "_dx_offer" and args.offer_out:
                with open(args.offer_out, "w") as f:
                    f.write(str(data.get("sdp")))
            return out
        setattr(hub, name, timed)

    if args.layout_out:
        ui.save(args.layout_out)
    async with hub:
        fd = os.open(args.pairing, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(hub.qr_json())
        print(f"rig up: {len(player.library.tracks)} tracks, camera cam, pairing in {args.pairing}",
              flush=True)
        dev = await hub.wait_for_device(timeout=args.wait)
        print("device joined:", dev.get("name"), flush=True)
        if not args.layout_out:                     # else the app loaded the saved layout itself
            try:
                print("push_layout:", json.dumps(await hub.push_layout())[:300], flush=True)
            except Exception as e:  # keep serving: the run is still worth its counters
                print("push_layout FAILED:", repr(e)[:300], flush=True)
        t0 = time.time()
        while time.time() - t0 < args.seconds:
            await asyncio.sleep(2)
            st = player.audio_state()
            print(json.dumps({"t": round(time.time() - t0), "counts": dict(counts), "last": last,
                              "net": hub.direct_net,
                              "sessions": _sessions(hub),
                              "audio": {k: st.get(k) for k in ("state", "position", "rev")
                                        if isinstance(st, dict)}}, default=str), flush=True)


def _sessions(hub):
    return {k: {kk: v.get(kk) for kk in ("state", "path", "pair", "reason", "want")}
            for k, v in hub.direct_sessions.items()}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("music")
    ap.add_argument("clip")
    ap.add_argument("--port", type=int, default=8767)
    # 127.0.0.1 for a simulator on the same Mac: its firewall drops LAN-address connections to a new binary
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--pairing", default="pairing.json")
    ap.add_argument("--wait", type=float, default=600)
    ap.add_argument("--seconds", type=float, default=600)
    ap.add_argument("--play", action="store_true")
    ap.add_argument("--layout-out", help="save the layout (with its connection) here; the app loads it "
                    "itself (AUTO_LAYOUT=<path>), so nothing is pushed")
    ap.add_argument("--offer-out", help="save the last offer's SDP here")
    try:
        asyncio.run(run(ap.parse_args()))
    except KeyboardInterrupt:
        pass
