"""Phone sensors over real sockets: the phone_sensors example's hub on its embedded relay, and a
second client as the phone that publishes the way the app does (`sensor` frames, and one
`sensor_batch` per tick). The hub's handlers see each reading and the gauges come back."""
import asyncio

from test_direct_e2e import _phone, _port
from test_examples import _load


def test_a_phone_publishes_sensors_and_the_hub_pushes_the_gauges_back():
    mod = _load("phone_sensors")
    mod.seen.update(heading=None, battery=None)

    async def go():
        hub = mod.ui.serve(name="hub", port=_port())
        vitals = []
        hub.on("phone_vitals")(lambda frame: vitals.append(frame))
        runner = asyncio.create_task(mod.run(hub))
        phone = None
        try:
            for _ in range(100):
                if hub.client._sock is not None and hub.qr_json():
                    break
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.3)
            phone = await _phone(hub)
            back = []
            # the phone hears its own frames too: keep only what the hub pushed
            phone.on_broadcast(lambda d: back.append(d) if "sensor" not in d and "thermal" not in d else None)

            # unbatched: one frame per sensor
            await phone.broadcast("sensor", {"sensor": "heading", "device": "phone", "value": 12.6})
            # batched: one frame per tick, every reading a whole sensor frame
            await phone.broadcast("sensor_batch", {"readings": [
                {"msg_type": "sensor", "sensor": "heading", "device": "phone", "value": 271.4},
                {"msg_type": "sensor", "sensor": "device", "device": "phone", "value": 80, "battery": 80}]})
            # the background entry's event
            await phone.broadcast("phone_vitals", {"battery": 79, "thermal": "nominal"})

            for _ in range(100):
                if mod.seen == {"heading": 271.4, "battery": 80} and vitals \
                        and any("battery" in d for d in back):
                    break
                await asyncio.sleep(0.05)
            assert mod.seen == {"heading": 271.4, "battery": 80}
            assert vitals and vitals[0]["battery"] == 79
            assert [d["heading"] for d in back if "heading" in d] == [13, 271]
            assert [d["battery"] for d in back if "battery" in d] == [80]
        finally:
            runner.cancel()
            try:
                await runner
            except (asyncio.CancelledError, Exception):
                pass
            if phone:
                await phone.close()
    asyncio.run(go())


def test_the_identity_in_a_saved_layout_may_broadcast_on_the_hubs_own_relay(tmp_path):
    """aif-iaght.23: the app joins with the identity the layout file carries. The relay refused
    its sensor frames ("broadcast not allowed") because a controller may not broadcast unless the
    identity says so, and the app counted them as sent."""
    import json
    from meshsocket import MeshSocket
    mod = _load("phone_sensors")

    async def go():
        hub = mod.ui.serve(name="hub", port=_port())
        runner = asyncio.create_task(mod.run(hub))
        sock = None
        try:
            for _ in range(100):
                if hub.client._sock is not None and hub.qr_json():
                    break
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.3)
            path = tmp_path / "layout.json"
            mod.ui.save(str(path))
            conn = json.loads(path.read_text())["connection"]
            ident = conn["identity"]
            sock = MeshSocket(url=conn["url"], name=ident["name"], auth_token=conn.get("token"),
                              channel=ident["channel"], role=ident["role"],
                              can_broadcast=ident.get("can_broadcast"), can_route=ident.get("can_route"))
            await sock.start()
            await sock.wait_until_ready()
            reply = await sock.request("broadcast_request",
                                       {"msg_type": "sensor", "sensor": "device", "device": "phone", "value": 80})
            assert reply == {"status": "sent"}, reply
        finally:
            runner.cancel()
            try:
                await runner
            except (asyncio.CancelledError, Exception):
                pass
            if sock:
                await sock.stop()
    asyncio.run(go())
