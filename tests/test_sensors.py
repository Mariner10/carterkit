"""carterkit.sensors: the names come from the vendored page, and one reading shape for the three routes a phone uses."""
import asyncio

import pytest

from carterkit import (background, bind, catalog, controldocs_dir, drive, sensors, smart, smart_run, validate,
                       validate_layout)
from carterkit.layout import Layout
from carterkit.script import LinkHub, RecordingLink
from test_hub import _FakeSock

T = 1_700_000_000_000
NEW = ("activity", "steps", "network", "headphones", "bluetooth", "presence")


def page_keys():
    text = (controldocs_dir() / "sensors.md").read_text(encoding="utf-8")
    page = catalog.resolved_frontmatter(text)
    assert page
    return page["keys"]


# ─── the names ───────────────────────────────────────────────────────────────

def test_the_table_is_the_vendored_page():
    keys = page_keys()
    assert [k["sensor"] for k in keys] == [row[0] for row in sensors.ROWS]
    assert sensors.NAMES == tuple(k["sensor"] for k in keys if "." not in k["sensor"]) and len(sensors.NAMES) == 12
    for k in keys:
        assert sensors.describe(k["sensor"]) == {"name": k["name"], "valueType": k["valueType"], "unit": k.get("unit")}
    # the names other modules had their own lists under
    assert bind.SENSOR_PIPELINES == drive.SENSOR_KINDS == smart._SENSORS == sensors.NAMES
    assert validate._SENSOR_PIPELINES == set(sensors.NAMES)


def test_bind_takes_what_the_page_lists_and_names_the_valid_ones_otherwise():
    for k in page_keys():
        assert bind.sensor(k["sensor"]) == {"method": "sensor", "sensor": k["sensor"]}
    assert bind.sensor("heading.value")["sensor"] == "heading.value"         # the page's longhand for "heading"
    with pytest.raises(ValueError, match="no phone sensor 'compas'; they are: heading, .*presence"):
        bind.sensor("compas")
    with pytest.raises(ValueError, match="'steps' has no reading 'miles'; it has: steps, distance_m"):
        bind.sensor("steps.miles")


def _bound(name, publisher="steps"):
    layout = {"name": "T", "version": 1, "publishers": [{"sensor": publisher}], "tabs": [
        {"title": "A", "icon": "star", "grid": {"columns": 1, "rows": 1}, "children": [
            {"type": "label", "id": "a", "position": [0, 0], "sync": [{"method": "sensor", "sensor": name}]}]}]}
    return [f["detail"] for f in validate_layout(layout) if f["kind"] in ("bad_sync", "bad_publisher")]


def test_validate_takes_what_the_page_lists_and_names_the_valid_ones_otherwise():
    for k in page_keys():
        assert _bound(k["sensor"], k["sensor"].split(".")[0]) == []
    assert _bound("{{sensor}}") == []
    (unknown,), (reading,) = _bound("compas"), _bound("steps.miles")
    assert "'compas'" in unknown and "presence" in unknown
    assert "'miles'" in reading and "distance_m" in reading
    (publisher,) = _bound("steps", "compas")
    assert "'compas'" in publisher and "presence" in publisher


def test_every_background_sensor_type_is_a_sensor_of_the_page():
    for kind in background.TYPES:
        expect = None if kind == "audio.playback" else "location" if kind.startswith("location.") else kind[8:]
        assert sensors.of_background(kind) == expect
        assert expect is None or expect in sensors.NAMES
    assert sensors.of_background("sensors.nosuch") is None and sensors.of_background(None) is None


# ─── the one shape ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", sensors.NAMES)
def test_a_reading_is_the_same_by_every_route(name):
    got = [sensors.receive(drive.sensor_frame(name, route=route, ts_ms=T))
           for route in ("publisher", "background", "service")]
    assert [r["route"] for r in got] == ["publisher", "background", "service"]
    for r in got:
        assert (r["sensor"], r["device_id"], r["ts_ms"], r["observed_at_ms"]) == (name, "phone-id", T, T)
        assert set(r["values"]) == set(sensors.readings(name))
        assert r["value"] == r["values"][sensors.readings(name)[0]] is not None
    assert [r["device"] for r in got] == ["phone", "phone-id", "phone-id"]
    assert got[0]["values"] == got[1]["values"] == got[2]["values"]


def test_the_new_sensors_read_like_a_phone():
    value = {name: drive.sensor_frame(name)["value"] for name in NEW}
    assert value == {"activity": "walking", "steps": 4120, "network": True, "headphones": True, "bluetooth": True,
                     "presence": "inside"}
    assert drive.sensor_frame("network")["interface"] == "wifi"
    assert "value" not in drive.sensor_frame("bluetooth", connected=None)
    with pytest.raises(ValueError, match="no reading 'miles'"):
        drive.sensor_frame("steps", miles=1)
    with pytest.raises(ValueError, match="'steps'"):
        drive.sensor_frame("steps.distance_m")


def test_an_older_phone_by_each_route():
    """CAR-TER 2.0.3 and older: no observed_at_ms on a publisher frame, no value or ts_ms on a service record, and
    a background record that does not say which sensor it is."""
    old = sensors.receive({"msg_type": "sensor", "sensor": "heading", "device": "phone", "ts_ms": T, "value": 10.0})
    assert old and (old["value"], old["observed_at_ms"], old["route"]) == (10.0, T, "publisher")
    assert old["device"] == "phone" and old["device_id"] is None         # its `device` is the layout's name
    fix = sensors.receive({"msg_type": "carter_telemetry", "sensor": "location", "device": "phone", "speed": 10.0,
                           "horizontal_accuracy_m": 6.0, "observed_at_ms": T + 0.6, "event_id": "a",
                           "service_id": "location"})
    assert fix and (fix["value"], fix["ts_ms"], fix["values"]["accuracy"]) == (36.0, T + 1, 6.0)
    assert fix["device_id"] == "phone" and "device_id" not in fix["values"]
    batch = sensors.receive({"msg_type": "carter_telemetry", "sensor": "activity", "observed_at_ms": T,
                             "activities": [{"activity": "walking"}, {"activity": "running", "confidence": "low"}]})
    assert batch and (batch["value"], batch["values"]["confidence"], batch["device"]) == ("running", "low", None)
    assert sensors.receive({"steps": 4, "event_id": "a", "service_id": "l#sensors.steps", "observed_at_ms": T}) is None


def test_what_is_not_a_reading_is_none():
    for frame in (None, "x", {}, {"msg_type": "sensor"}, {"sensor": "heading", "value": 1},
                  {"msg_type": "sensor_batch", "readings": []}, {"msg_type": "tap", "sensor": "heading"}):
        assert sensors.receive(frame) is None
    visit = sensors.receive({"sensor": "location", "event": "visit", "latitude": 0.0, "longitude": 0.0,
                             "event_id": "a", "service_id": "l#location.visits", "observed_at_ms": T})
    assert visit and visit["value"] is None and visit["values"]["event"] == "visit"


# ─── the hub ─────────────────────────────────────────────────────────────────

def _hub():
    with Layout("Steps", id="s", cols=1, rows=1) as ui:
        ui.label("count", listen="count")
        ui.publisher("steps")
        ui.background("sensors.steps", hub="hub", event="phone_steps")
        ui.background("location.live", hub="hub", event="fix")
    hub = ui.serve(name="hub")
    hub.client._sock = _FakeSock()
    return hub


async def _send(hub, frame, event="phone_steps"):
    """The frame the way its route delivers it."""
    if "msg_type" in frame:
        return await hub.client._dispatch_broadcast(frame)
    r = hub.client._handlers[event](frame)
    return await r if hasattr(r, "__await__") else r


def test_a_sensor_handler_gets_all_three_routes(caplog):
    hub, got = _hub(), []

    @hub.sensor("steps")
    async def _(reading):
        got.append((reading["route"], reading["value"]))

    async def go():
        for n, route in enumerate(("publisher", "background", "service")):
            await _send(hub, drive.sensor_frame("steps", route=route, ts_ms=T + n, steps=n))
        await _send(hub, {"msg_type": "sensor_batch", "readings": [drive.sensor_frame("steps", ts_ms=T + 9, steps=9)]})
        await _send(hub, drive.sensor_frame("network", route="service"))
    asyncio.run(go())
    assert got == [("publisher", 0), ("background", 1), ("service", 2), ("publisher", 9)]
    assert hub.readings["steps"]["value"] == 9 and hub.readings["network"]["value"] is True
    assert "does not publish it" not in caplog.text


def test_a_background_entry_alone_is_enough_to_ask_for_the_sensor(caplog):
    hub, got = _hub(), []
    hub.sensor("location", lambda r: got.append(r["value"]))
    assert "does not publish it" not in caplog.text
    asyncio.run(_send(hub, drive.sensor_frame("location", route="background"), "fix"))
    assert got == [5.4]


@pytest.mark.parametrize("sensor_first", [True, False])
def test_the_events_own_handler_keeps_its_message_and_its_reply(sensor_first):
    hub, order = _hub(), []

    def add_sensor():
        hub.sensor("steps", lambda r: order.append("sensor"))

    if sensor_first:
        add_sensor()

    @hub.on("phone_steps")
    async def _(frame):
        order.append(frame)
        return {"ok": True}
    if not sensor_first:
        add_sensor()
    frame = drive.sensor_frame("steps", route="background")
    old = {"steps": 4, "event_id": "b", "service_id": "s#sensors.steps", "observed_at_ms": T}

    async def go():
        assert await _send(hub, frame) == {"ok": True}
        assert await _send(hub, old) == {"ok": True}          # an older phone does not name the sensor
        assert await _send(hub, frame) == {"ok": True}        # sent again: its own handler sees that, as before
    asyncio.run(go())
    assert order == [frame, "sensor", old, frame] and order[0] is frame


def test_broadcast_handlers_still_see_a_device_service_record():
    hub, raw, named = _hub(), [], []
    hub.sensor("steps", lambda r: None)
    hub.on_broadcast(lambda f: raw.append(f["sensor"]))
    asyncio.run(_send(hub, drive.sensor_frame("steps", route="service")))
    hub.on("carter_telemetry", lambda f: named.append(f["sensor"]))
    asyncio.run(_send(hub, drive.sensor_frame("steps", route="service", ts_ms=T + 1)))
    assert raw == ["steps"] and named == ["steps"]


def test_a_reading_is_handed_over_once():
    hub, got = _hub(), []
    hub.sensor("steps", lambda r: got.append((r["route"], r["value"])))
    hub.sensor("location", lambda r: got.append((r["route"], r["value"])))
    published = drive.sensor_frame("steps")

    async def go():
        await _send(hub, published)
        await _send(hub, published)                                         # a publisher may repeat itself, as before
        await _send(hub, drive.sensor_frame("steps", route="background"))   # the same sample, by another route
        await _send(hub, drive.sensor_frame("steps", route="background", ts_ms=T + 5))
        await _send(hub, drive.sensor_frame("steps", route="background", ts_ms=T + 5))      # sent again
        # the same moment but another count: the background's steps are since its last reading
        await _send(hub, dict(drive.sensor_frame("steps", route="background", steps=7), event_id="other"))
        assert got == [("publisher", 4120)] * 2 + [("background", 4120), ("background", 7)]
        got.clear()
        # a fix has its own time; the frame's is when it was sent, and its coordinates are rounded
        await _send(hub, drive.sensor_frame("location", ts_ms=T + 400, timestamp_ms=T, latitude=0.1235))
        await _send(hub, drive.sensor_frame("location", route="background", latitude=0.123456), "fix")
        assert got == [("publisher", 5.4)]
    asyncio.run(go())


def _read(name="location", **kw):
    reading = sensors.receive(drive.sensor_frame(name, **kw))
    assert reading
    return reading


@pytest.mark.parametrize("other", ["background", "service"])
def test_two_phones_are_told_apart_by_id_on_any_pair_of_routes(other):
    mine = _read("network")
    assert sensors.same(mine, _read("network", route=other))
    assert not sensors.same(mine, _read("network", route=other, device_id="other-phone-id"))
    # an older app's publisher frame has no id: the reading itself has to tell
    assert sensors.same(_read("network", device_id=None), _read("network", route=other))
    assert not sensors.same(_read("network", route="background"),
                            _read("network", route="service", device_id="other-phone-id"))


def test_the_moment_of_a_fix_is_when_it_was_taken():
    frame = dict(drive.sensor_frame("location", ts_ms=T + 400, timestamp_ms=T), observed_at_ms=T)
    fix = sensors.receive(frame)
    assert fix and (sensors.moment(fix), fix["ts_ms"], fix["observed_at_ms"]) == (T, T + 400, T)
    del frame["timestamp_ms"]
    fix = sensors.receive(frame)
    assert fix and sensors.moment(fix) == T                                  # observed_at_ms, not the frame's time
    old = drive.sensor_frame("location", ts_ms=T + 400, timestamp_ms=T, device_id=None)
    del old["observed_at_ms"]
    fix = sensors.receive(old)
    assert fix and sensors.moment(fix) == T                                  # an older app: only timestamp_ms has it


def test_a_receipt_names_the_device_service_readings_only():
    service = drive.sensor_frame("steps", route="service")
    readings = [sensors.receive(f) for f in (service, service, drive.sensor_frame("steps", route="background"),
                                             drive.sensor_frame("steps"))]
    want = {"msg_type": "telemetry_ack", "status": "committed", "event_ids": [service["event_id"]]}
    assert sensors.receipt(readings) == sensors.receipt([service]) == want
    assert sensors.receipt([])["event_ids"] == []


def test_the_hub_acknowledges_only_when_told_and_can_answer_a_repeat():
    hub, got = _hub(), []
    frame = drive.sensor_frame("steps", route="service")
    acks = lambda: [p for t, p in hub.client._sock.sent if p.get("msg_type") == "telemetry_ack"]  # noqa: E731
    hub.sensor("steps", got.append)

    async def go():
        await _send(hub, frame)
        assert len(got) == 1 and acks() == []

        @hub.on("carter_telemetry")
        async def _(data):
            await hub.broadcast("telemetry_ack", sensors.receipt([sensors.receive(data)]))
        await _send(hub, frame)                              # the phone had no answer: it sends it again
        assert len(got) == 1 and [a["event_ids"] for a in acks()] == [[frame["event_id"]]]
        assert acks()[0]["status"] == "committed"
    asyncio.run(go())


def test_a_late_reading_does_not_replace_a_newer_one():
    hub, got = _hub(), []
    hub.sensor("steps", lambda r: got.append(r["value"]))

    async def go():
        await _send(hub, drive.sensor_frame("steps", ts_ms=T + 1000, steps=50))
        await _send(hub, drive.sensor_frame("steps", route="background", steps=20))
    asyncio.run(go())
    assert got == [50, 20] and hub.readings["steps"]["value"] == 50


def test_a_raising_sensor_handler_does_not_cost_the_phone_its_reply(caplog):
    hub = _hub()
    hub.on("phone_steps", lambda f: {"ok": True})
    hub.sensor("steps", lambda r: 1 / 0)
    assert asyncio.run(_send(hub, drive.sensor_frame("steps", route="background"))) == {"ok": True}
    assert "ZeroDivisionError" in caplog.text


def test_a_live_reload_does_not_leave_the_old_handler():
    hub, got = _hub(), []
    hub.sensor("steps", lambda r: got.append("old"))
    hub.reset_handlers()
    hub.sensor("steps", lambda r: got.append("new"))
    asyncio.run(_send(hub, drive.sensor_frame("steps")))
    assert got == ["new"]


def test_a_smart_layout_gets_all_three_routes():
    async def go():
        layout, got = smart.Layout("T"), []

        @layout.sensor("steps")
        def _(reading):
            got.append((reading["route"], reading["value"]))
        hub = LinkHub(layout.to_dict(), RecordingLink())
        await smart_run.attach(layout, hub)
        for n, route in enumerate(("publisher", "background", "service")):
            await hub.handle({"t": "event", "frame": drive.sensor_frame("steps", route=route, ts_ms=T + n, steps=n)})
        assert got == [("publisher", 0), ("background", 1), ("service", 2)]
        await smart_run.detach(layout)
        await hub.close()
    asyncio.run(go())
