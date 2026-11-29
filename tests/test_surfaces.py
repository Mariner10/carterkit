"""SDK-to-relay contracts, without contacting APNs or a live account."""
import asyncio
import json
import pytest
from carterkit.layout import Layout
from carterkit import Hub, HubError, CarterNotifyError, CarterAmbientError, apple_date, glance_update, notification_action, slot
from carterkit import ambient
from carterkit import client as client_module
from test_client import _client, _FakeSock


def make_hub():
    with Layout("Workshop", id="workshop", cols=4, rows=6) as ui:
        with ui.tab("Main"):
            temp = ui.gauge("temperature", label="Temperature", min=0, max=100,
                            formatValue="suffix:°C", listen="temperature")
            fan = ui.toggle("fan", label="Fan", send="set_fan", listen="fan")
            humidity = ui.gauge("humidity", label="Humidity", min=0, max=100, listen="humidity")
        ui.glance(hero=temp, slots=[fan], live_activity=True, controls=[{
            "id": "ventilation", "label": "Ventilation", "kind": "toggle",
            "control": "fan", "event": "set_fan"}])
    hub = ui.serve(connection={"url": "wss://relay.invalid/ws", "channel": "workshop",
                              "token": "device-token", "did": "device-1",
                              "refresh": "refresh-secret", "validator": "https://validator.invalid"})
    hub.client._sock = _FakeSock()
    hub.client._broadcast_registered = False
    hub.client._ensure_broadcast_listener()
    hub.client._sock.auth_token = "device-token"
    return hub, temp, fan, humidity


def capture_notify(monkeypatch):
    requests = []
    original = client_module.notify_http
    def send(url, headers, body):
        requests.append((url, headers, json.loads(body)))
        return {"sent": 1, "stale": 0}
    monkeypatch.setattr(client_module, "notify_http", lambda *a, **kw: original(*a, **kw, _send=send))
    return requests


def test_snapshot_uses_handles_metadata_and_catalog_without_mutating_hub():
    hub, temp, fan, humidity = make_hub()
    state = hub.surfaces.snapshot({temp: 21.5, fan: True, humidity: 42})
    assert state["layoutId"] == "workshop"
    assert state["hero"] == {"controlId": "temperature", "label": "Temperature", "kind": "gauge",
                              "value": 21.5, "min": 0, "max": 100, "formatValue": "suffix:°C", "tint": "#667eea"}
    assert [s["controlId"] for s in state["slots"]] == ["fan"]
    assert state["values"] == {"temperature": 21.5, "fan": True, "humidity": 42}
    assert state["controls"] == {"ventilation": True}
    assert hub.client._control_state == {}


def test_refresh_uses_pushed_state_and_renewed_device_authorization(monkeypatch):
    requests = capture_notify(monkeypatch)
    hub, temp, fan, _ = make_hub()
    monkeypatch.setattr(client_module, "device_refresh_http", lambda *a, **kw: {"deviceToken": "renewed", "expiresAt": 9})
    async def run():
        await hub.push(temp, 24)
        await hub.push(fan, False)
        await hub.client.refresh_device_token()
        return await hub.surfaces.refresh()
    assert asyncio.run(run())["sent"] == 1
    url, headers, body = requests[0]
    assert url == "https://validator.invalid/alerts/notify"
    assert headers["Authorization"] == "renewed" and headers["User-Agent"] == "carterkit/python"
    assert body["silent"] is True and "title" not in body and "sound" not in body
    assert body["glance"]["hero"]["value"] == 24
    assert body["glance"]["controls"] == {"ventilation": False}
    assert body["layoutId"] == "workshop" and body["channel"] == "workshop"


def test_activity_lifecycle_derives_identity_dates_state_and_priority(monkeypatch):
    hub, temp, _, _ = make_hub()
    requests = []
    original = ambient.live_activity_push
    def send(url, headers, body, method):
        requests.append((url, headers, json.loads(body)))
        return {"sent": 1}
    monkeypatch.setattr(ambient, "live_activity_push", lambda *a, **kw: original(*a, **kw, _send=send))
    monkeypatch.setattr("carterkit.surfaces.time.time", lambda: 1_800_000_000)
    async def run():
        await hub.surfaces.start_activity({temp: 10}, alert_title="Started")
        hub.client._sock.auth_token = "rotated"
        await hub.surfaces.update_activity({temp: 30}, hero_history=[10, 20, 30])
        await hub.surfaces.end_activity({temp: 40})
    asyncio.run(run())
    start, update, end = [r[2] for r in requests]
    assert requests[0][0].endswith("/alerts/live-activity/push")
    assert requests[1][1]["Authorization"] == "rotated"
    assert start["attributes"]["layoutId"] == start["layoutId"] == "workshop"
    assert start["attributes"]["startedAt"] == apple_date(1_800_000_000)
    assert start["contentState"]["updatedAt"] == apple_date(1_800_000_000)
    assert start["contentState"]["hero"]["value"] == 10
    assert update["priority"] == 5 and update["contentState"]["heroHistory"] == [10, 20, 30]
    assert end["event"] == "end" and end["contentState"]["isConnected"] is False


def test_inline_reply_options_and_callback_round_trip(monkeypatch):
    requests = capture_notify(monkeypatch)
    hub, temp, _, _ = make_hub()
    received, catchall = [], []
    @hub.surfaces.on_notification
    def on_response(frame):
        catchall.append(frame)
    assert callable(on_response)
    async def run():
        await hub.surfaces.notify("Workshop", "Set a target", values={temp: 21}, actions=[
            notification_action("target", "Set target", callback=received.append,
                                text_input=True, text_input_button_title="Set",
                                text_input_placeholder="Degrees", authentication_required=True),
            notification_action("open", "Open", foreground=True)])
        body = requests[0][2]
        await hub.client._sock.handlers["broadcast"]({"msg_type": "notif_action", "notifId": body["notifId"],
                 "actionId": "target", "userText": "23", "channel": "workshop"})
    asyncio.run(run())
    body = requests[0][2]
    assert body["layoutId"] == "workshop" and body["glance"]["hero"]["value"] == 21
    assert body["actions"][0] == {"id": "target", "title": "Set target", "textInput": True,
                                  "authenticationRequired": True, "textInputButtonTitle": "Set",
                                  "textInputPlaceholder": "Degrees"}
    assert body["actions"][1]["foreground"] is True
    assert received == catchall and received[0]["userText"] == "23"


def test_failed_send_restores_callback_registry(monkeypatch):
    c = _client(key=None, validator_url="https://v", session_jwt="owner")
    old = lambda frame: None
    c._notif_callbacks[("stable", "ack")] = old
    def fail(*args, **kwargs):
        raise CarterNotifyError(503, "try later")
    monkeypatch.setattr(client_module, "notify_http", fail)
    with pytest.raises(CarterNotifyError):
        asyncio.run(c.notify("T", "B", notif_id="stable", actions={"ack": ("Ack", lambda f: None)}))
    assert c._notif_callbacks == {("stable", "ack"): old}
    with pytest.raises(ValueError):
        asyncio.run(c.notify("", "", silent=True, glance={"layoutId": "x"}, actions={"ack": old}))
    assert c._notif_callbacks == {("stable", "ack"): old}


def test_local_relay_key_is_not_sent_to_validator(monkeypatch):
    requests = capture_notify(monkeypatch)
    c = _client(key=None, validator_url="https://v")
    with pytest.raises(CarterNotifyError, match="Add Hub"):
        asyncio.run(c.notify("T", "B"))
    assert requests == []


def test_layout_identity_filename_and_adoption(tmp_path):
    path = tmp_path / "printer.json"
    path.write_text('{"name":"Printer"}')
    hub = Hub(path)
    assert hub.surfaces.layout_id == "printer.json"
    hub.adopt_layout({"id": "new-printer"})
    assert hub.surfaces.layout_id == "new-printer"
    with pytest.raises(ValueError, match="filename"):
        Hub({"name": "No identity"}).surfaces.snapshot()


@pytest.mark.parametrize("value", [float("nan"), float("inf"), {}, [], None])
def test_glance_rejects_non_scalar_and_non_finite_readings(value):
    with pytest.raises(ValueError):
        glance_update(layout_id="x", values={"temp": value})


def test_payload_limits_and_bad_slot_metadata_fail_before_network():
    with pytest.raises(ValueError, match="2048-byte"):
        glance_update(layout_id="x", values={"text": "é" * 1024})
    with pytest.raises(ValueError, match="Boolean"):
        glance_update(layout_id="x", controls={"fan": 1})
    with pytest.raises(ValueError, match="finite"):
        slot("t", "Temp", "gauge", 1, max="100")
    with pytest.raises(ValueError, match="supported kind"):
        glance_update(layout_id="x", hero={"controlId": "t", "kind": "typo", "label": "T"})
    with pytest.raises(ValueError, match="24"):
        ambient.content_state(updated_at=1, hero_history=list(range(25)))
    with pytest.raises(ValueError, match="match"):
        ambient.live_activity_push("https://v", "t", layout_id="x", event="start",
                                   content_state={}, attributes={"layoutId": "y"})


@pytest.mark.parametrize("actions", [
    [{"id": "same", "title": "A"}, {"id": "same", "title": "B"}],
    [{"id": "com.apple.reserved", "title": "A"}], [{"id": "a", "title": "é" * 25}],
    [{"id": "a", "title": "A", "foreground": "false"}],
    [{"id": "a", "title": "A", "textInputPlaceholder": "Enter"}],
])
def test_actions_reject_invalid_ios_contract(actions):
    with pytest.raises(ValueError):
        client_module.notify_http("https://v", "t", "T", "B", actions=actions, _send=lambda *a: {})


def test_mesh_bridge_normalizes_socket_url_and_semantic_event():
    requests = []
    def send(url, headers, body, method):
        requests.append((url, json.loads(body)))
        return {"delivered": True, "status": 200}
    ambient.mesh_broadcast("wss://relay.invalid:8443/ws?unused=true", "token", channel="home",
                           event="broadcast_request", payload={"msg_type": "set_fan", "value": True},
                           action_id="press-1", _send=send)
    assert requests[0][0] == "https://relay.invalid:8443/mesh/broadcast"
    assert requests[0][1]["event"] == "set_fan" and requests[0][1]["actionId"] == "press-1"


def test_http_connectors_bound_wait_and_report_transport_errors(monkeypatch):
    timeouts = []
    def fail(request, *, timeout):
        timeouts.append(timeout)
        raise TimeoutError("deadline")
    monkeypatch.setattr("urllib.request.urlopen", fail)
    with pytest.raises(CarterNotifyError) as notify_error:
        client_module.notify_http("https://v", "t", "T", "B", timeout=2)
    with pytest.raises(CarterAmbientError) as ambient_error:
        ambient.mesh_broadcast("https://r", "t", channel="home", event="go", timeout=3)
    assert timeouts == [2, 3]
    assert notify_error.value.status == ambient_error.value.status == 0


def test_auto_hero_does_not_steal_explicit_secondary_and_humanizes_label():
    with Layout("Bench", id="bench") as ui:
        with ui.tab("Main"):
            pinned = ui.gauge("first", listen="first", min=0, max=100)
            ui.gauge("battery-ring", listen="battery", min=0, max=100)
        ui.glance(slots=[pinned])
    hub = ui.serve()
    snapshot = hub.surfaces.snapshot()
    assert snapshot["hero"]["controlId"] == "battery-ring"
    assert snapshot["hero"]["label"] == "Battery"
    assert snapshot["slots"][0]["controlId"] == "first"
    assert ambient.canonical_layout_id(ui) == "bench"


def test_nested_popup_readings_are_available_to_surfaces():
    hub = Hub({"id": "bench", "name": "Bench", "glance": {"hero": "popup-temp"},
               "tabs": [{"children": [{"type": "button", "id": "open", "longPressGroup": {
                   "children": [{"type": "gauge", "id": "popup-temp", "label": "Temperature",
                                 "min": 0, "max": 100}]
               }}]}]})
    assert hub.surfaces.snapshot({"popup-temp": 31})["hero"]["value"] == 31


@pytest.mark.parametrize("response", [b'[]', b'null', b'not json'])
def test_malformed_http_response_is_a_connector_error(monkeypatch, response):
    class Response:
        status = 200
        def read(self): return response
        def __enter__(self): return self
        def __exit__(self, *args): pass
    monkeypatch.setattr("urllib.request.urlopen", lambda *args, **kwargs: Response())
    with pytest.raises(CarterNotifyError):
        client_module.notify_http("https://v", "t", "T", "B")
    with pytest.raises(CarterAmbientError):
        ambient.mesh_broadcast("https://r", "t", channel="home", event="go")


# ── hub.surfaces: /surfaces publish, state and token registration ────────────

def capture_surfaces(monkeypatch, name, response=None, status=200):
    """Intercept one ambient surfaces builder at its HTTP seam, so the request the
    relay would receive is asserted rather than the arguments carterkit passed."""
    requests = []
    original = getattr(ambient, name)
    def send(url, headers, body, method="POST"):
        requests.append((url, headers, json.loads(body.decode()) if body else None, method))
        out = dict(response or {"ok": True})
        out["status"] = status
        return out
    monkeypatch.setattr(ambient, name, lambda *a, **kw: original(*a, **kw, _send=send))
    monkeypatch.setattr("carterkit.surfaces." + name, getattr(ambient, name))
    return requests


def test_publish_resolves_handles_to_ids_and_sends_one_request(monkeypatch):
    """One call is the whole point: widgets, Control Center and the Live Activity
    all come off a single POST, keyed by control ids rather than handles."""
    requests = capture_surfaces(monkeypatch, "surfaces_publish",
                               {"ok": True, "updatedAt": 17, "widgets": 2, "controls": 1,
                                "activity": 1, "pruned": 0,
                                "suppressed": {"widgets": False, "controls": True,
                                               "activity": False}})
    hub, temp, fan, humidity = make_hub()
    async def run():
        return await hub.surfaces.publish({temp: 21.5, humidity: 40},
                                          controls={"ventilation": True},
                                          activity=True)
    out = asyncio.run(run())
    assert len(requests) == 1
    url, headers, body, method = requests[0]
    assert url == "https://validator.invalid/surfaces/publish" and method == "POST"
    assert headers["Authorization"] == "device-token"
    assert body == {"layoutId": "workshop",
                    "values": {"temperature": 21.5, "humidity": 40},
                    "controls": {"ventilation": True},
                    "isConnected": True, "activity": {}}
    assert out["suppressed"]["controls"] is True


def test_publish_accepts_a_string_id_and_omits_the_activity_by_default(monkeypatch):
    requests = capture_surfaces(monkeypatch, "surfaces_publish")
    hub, _, _, _ = make_hub()
    asyncio.run(hub.surfaces.publish({"temperature": 19}))
    body = requests[0][2]
    assert body["values"] == {"temperature": 19} and "activity" not in body


def test_publish_end_closes_the_live_activity(monkeypatch):
    requests = capture_surfaces(monkeypatch, "surfaces_publish")
    hub, temp, _, _ = make_hub()
    asyncio.run(hub.surfaces.publish({temp: 0}, is_connected=False, activity="end"))
    body = requests[0][2]
    assert body["activity"] == {"event": "end"} and body["isConnected"] is False


def test_publish_rejects_an_unknown_control_before_the_network(monkeypatch):
    requests = capture_surfaces(monkeypatch, "surfaces_publish")
    hub, _, _, _ = make_hub()
    with pytest.raises(HubError, match="ghost"):
        asyncio.run(hub.surfaces.publish({"ghost": 1}))
    assert requests == []


def test_publish_uses_the_renewed_device_token(monkeypatch):
    requests = capture_surfaces(monkeypatch, "surfaces_publish")
    hub, temp, _, _ = make_hub()
    async def run():
        hub.client._sock.auth_token = "rotated"
        await hub.surfaces.publish({temp: 1})
    asyncio.run(run())
    assert requests[0][1]["Authorization"] == "rotated"


def test_state_reads_back_what_a_widget_would_pull(monkeypatch):
    requests = capture_surfaces(monkeypatch, "surfaces_get_state",
                               {"layoutId": "workshop", "values": {"temperature": 21},
                                "controls": {}, "isConnected": True, "updatedAt": 17})
    hub, _, _, _ = make_hub()
    out = asyncio.run(hub.surfaces.state())
    url, _, body, method = requests[0]
    assert url == "https://validator.invalid/surfaces/state/workshop"
    assert method == "GET" and body is None
    assert out["values"] == {"temperature": 21}


def test_state_is_none_before_anything_is_published(monkeypatch):
    capture_surfaces(monkeypatch, "surfaces_get_state", {}, status=404)
    hub, _, _, _ = make_hub()
    assert asyncio.run(hub.surfaces.state()) is None


def test_token_registration_round_trip(monkeypatch):
    reg = capture_surfaces(monkeypatch, "surfaces_register_token")
    dereg = capture_surfaces(monkeypatch, "surfaces_deregister_token")
    hub, _, _, _ = make_hub()
    async def run():
        await hub.surfaces.register_token(kind="widget", key="temps",
                                          bundle_id="Mariner.CAR-TER", token="a1b2")
        await hub.surfaces.deregister_token(kind="widget", key="temps",
                                            bundle_id="Mariner.CAR-TER", token="a1b2")
    asyncio.run(run())
    assert reg[0][0] == "https://validator.invalid/surfaces/tokens"
    assert reg[0][3] == "POST" and dereg[0][3] == "DELETE"
    assert reg[0][2] == dereg[0][2] == {"layoutId": "workshop", "kind": "widget",
                                        "key": "temps", "token": "a1b2",
                                        "bundleId": "Mariner.CAR-TER"}


def test_surfaces_need_a_validator_credential(monkeypatch):
    """A local relay key cannot authorize the validator host; fail before the
    request rather than sending a credential the endpoint will 403."""
    hub = Hub({"name": "Local", "id": "local", "tabs": []})
    with pytest.raises(CarterNotifyError, match="Add Hub"):
        asyncio.run(hub.surfaces.publish(is_connected=True))


def _publish_with(monkeypatch, replies):
    from carterkit import surfaces as surfaces_module
    surfaces_module._warned_no_tokens.clear()
    hub, temp, _, _ = make_hub()
    it = iter(replies)
    monkeypatch.setattr(surfaces_module, "surfaces_publish", lambda *a, **kw: dict(next(it)))
    return [asyncio.run(hub.surfaces.publish({temp: 1})) for _ in replies]


_ZERO = {"ok": True, "widgets": 0, "controls": 0, "activity": 0, "pruned": 0,
         "suppressed": {"widgets": False, "controls": False, "activity": False}}


def test_publish_no_tokens_true_and_warns_once(monkeypatch, caplog):
    with caplog.at_level("WARNING", logger="carterkit.surfaces"):
        results = _publish_with(monkeypatch, [_ZERO, _ZERO])
    assert [r["no_tokens"] for r in results] == [True, True]
    assert len([r for r in caplog.records if "no widget" in r.getMessage()]) == 1


def test_publish_warning_rearms_after_a_surface_is_reached(monkeypatch, caplog):
    with caplog.at_level("WARNING", logger="carterkit.surfaces"):
        _publish_with(monkeypatch, [_ZERO, {**_ZERO, "widgets": 1}, _ZERO])
    assert len([r for r in caplog.records if "no widget" in r.getMessage()]) == 2


@pytest.mark.parametrize("reply", [
    {**_ZERO, "widgets": 1},
    {**_ZERO, "suppressed": {"widgets": True, "controls": False, "activity": False}},
    {**_ZERO, "pruned": 2},
    {**_ZERO, "ok": False, "error": "boom"},
])
def test_publish_no_tokens_false(monkeypatch, reply):
    assert _publish_with(monkeypatch, [reply])[0]["no_tokens"] is False


# ── keep_live: opt-in debounced publishing (aif-2dy6q.3) ─────────────────────

def _fast_sleep(hub):
    async def sleep(_):
        await asyncio.sleep(0)
    hub.surfaces._sleep = sleep


def test_no_publish_without_keep_live(monkeypatch):
    requests = capture_surfaces(monkeypatch, "surfaces_publish")
    hub, temp, _, _ = make_hub()
    async def run():
        await hub.push(temp, 20)
        await asyncio.sleep(0.01)
        await hub.close()
    asyncio.run(run())
    assert requests == []


def test_keep_live_debounces_and_stamps_values_at(monkeypatch):
    requests = capture_surfaces(monkeypatch, "surfaces_publish")
    hub, temp, _, humidity = make_hub()
    _fast_sleep(hub)
    hub.surfaces.keep_live()
    async def run():
        await hub.push(temp, 20)
        await hub.push(temp, 21)
        await hub.push(humidity, 40)
        await asyncio.sleep(0.01)
        await hub.push(temp, 22)
        await asyncio.sleep(0.01)
    asyncio.run(run())
    assert len(requests) == 2
    first, second = requests[0][2], requests[1][2]
    assert first["values"] == {"temperature": 21, "humidity": 40}
    assert first["isConnected"] is True and "activity" not in first
    assert set(first["valuesAt"]) == {"temperature", "humidity"}
    assert second["valuesAt"]["temperature"] > first["valuesAt"]["temperature"]


def test_values_at_stays_monotonic_when_the_clock_repeats(monkeypatch):
    requests = capture_surfaces(monkeypatch, "surfaces_publish")
    hub, temp, _, _ = make_hub()
    _fast_sleep(hub)
    hub.surfaces.keep_live()
    monkeypatch.setattr("carterkit.surfaces.time.time", lambda: 1000.0)
    async def run():
        await hub.push(temp, 1)
        await asyncio.sleep(0.01)
        await hub.push(temp, 2)
        await asyncio.sleep(0.01)
    asyncio.run(run())
    assert requests[1][2]["valuesAt"]["temperature"] > requests[0][2]["valuesAt"]["temperature"]


def test_keep_live_every_defaults_to_layout_cadence_with_a_floor():
    hub, *_ = make_hub()
    assert hub.surfaces.keep_live()._live["every"] == 5
    assert hub.surfaces.keep_live(0.1)._live["every"] == 2.0
    hub.layout["glance"]["live"] = {"activity": {"remoteCadence": 30}}
    assert hub.surfaces.keep_live()._live["every"] == 30


def test_stop_live_publishes_disconnected_once(monkeypatch):
    requests = capture_surfaces(monkeypatch, "surfaces_publish")
    hub, temp, _, _ = make_hub()
    hub.surfaces.keep_live()
    async def run():
        await hub.surfaces.stop_live()
        await hub.surfaces.stop_live()
        await hub.close()
    asyncio.run(run())
    assert len(requests) == 1 and requests[0][2]["isConnected"] is False


def test_send_values_at_false_omits_it(monkeypatch):
    requests = capture_surfaces(monkeypatch, "surfaces_publish")
    hub, temp, _, _ = make_hub()
    _fast_sleep(hub)
    hub.surfaces.keep_live(send_values_at=False)
    async def run():
        await hub.push(temp, 5)
        await asyncio.sleep(0.01)
    asyncio.run(run())
    assert "valuesAt" not in requests[0][2]


def test_content_state_slots_carry_received_at_and_stale_after():
    hub, temp, fan, _ = make_hub()
    hub.layout["liveness"] = {"staleAfter": 90}
    hub.layout["tabs"][0]["children"][0]["sync"][0]["staleAfter"] = 30
    asyncio.run(hub.push(temp, 22))
    state = hub.surfaces.activity_state()
    assert state["hero"]["staleAfter"] == 30            # sync beats liveness
    assert state["hero"]["receivedAt"] < ambient.APPLE_REFERENCE_EPOCH
    assert state["slots"][0]["staleAfter"] == 90        # layout liveness
    assert "receivedAt" not in state["slots"][0]        # never pushed
    payload = hub.surfaces.activity_payload()
    assert payload["staleSeconds"] == 30                # the lead slot's


def test_stale_after_http_poll_is_three_intervals():
    hub, temp, *_ = make_hub()
    ctrl = hub.layout["tabs"][0]["children"][0]
    ctrl["sync"] = [{"method": "http", "interval": 20}]
    assert hub.surfaces.stale_after(temp) == 60
    ctrl["sync"][0]["staleAfter"] = 0
    assert hub.surfaces.stale_after(temp) is None
