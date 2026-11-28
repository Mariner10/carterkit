# Connections and security

How a hub and a phone find each other (your LAN, Connect+, a direct link) and what is protected by default.

## One connection story

`Connection.parse(...)` accepts every connection artifact in the ecosystem, and
`ui.connect(...)` / `ui.serve(...)` / `Hub(...)` all take it:

| You have | Pass | Works |
|---|---|---|
| nothing (LAN dev) | `ui.serve()` | embedded `LocalRelay`, QR pairing |
| a self-hosted relay | `"ws://192.168.1.50:8765"` (+ `token=`) | symmetric: same config for app & hub |
| Connect+ | the **Add Hub** JSON from the app (Hubs -> Add Hub) | token self-refresh + room E2EE automatic |

The asymmetry to know: self-hosted is symmetric (one URL + shared key both sides);
on Connect+ the app joins with its own account while the hub holds the per-device
credential — which is the hub's identity, so it is never embedded into a layout.

`CarterClient` remains the lower-level client (`on`/`broadcast`/`request`).
End-to-end encryption (ChaCha20-Poly1305 + per-session salt) is applied to every frame
the client sends when an `e2ee_key` is present, and every sealed frame it receives is
opened, replay-checked and freshness-checked (±120 s) before a handler sees it. Keys
must be exactly 32 bytes (base64). A *plaintext* frame arriving in an E2EE session is
dropped and counted (`client.dropped["plaintext"]`); relay control frames are always
plaintext and always pass. `CarterClient(strict_e2ee=False)` passes plaintext through
with a one-time warning per `msg_type` — a debugging aid for a peer that is not sealing
yet, not a supported mode. What E2EE does **not** do: room mode is one symmetric key
per room, so it does not tell members apart — any member can send as any other.

Send a push to every device on a Connect+ account with `CarterClient.notify(...)` or
the stdlib-only `carterkit.notify_http(...)`.

A push can also say where it opens in the app, for a tap and for each button:

```python
from carterkit import Button, Target

await hub.notify("Scanner", "Ready for a scan", layout_id="scanner",
                 open=Target(control="scan", big=True),   # a tap opens the control on its own sheet
                 buttons=[Button("go", "Scan now", open=Target(control="scan", press=True)),
                          Button("later", "Later", callback=on_later)],
                 expires_in=3600)                         # the inbox stops offering the buttons after an hour
```

`Target` takes `control`, `tab` (a tab id or a 0-based index), `layout` (defaults to the push's
`layout_id`; one of them is needed), `big` and `press`. On the wire each target is one link
(docs/LINKS.md in the CAR-TER repo): `carter://glance?layout=…&tab=…&control=…&big=1&press=1`.
`link=` opens any link the app routes instead; a Shortcuts run link always asks on the
phone first. `press=True` runs the control's one tap in the push's own layout (a button presses,
a toggle flips; other kinds only focus). A mesh action runs at once only when the push is sealed for that layout's
room (`notify` in a room with `e2ee_key`, `encrypt` left on): the phone opens the seal with the
room key itself. Otherwise the phone asks first, as it does for http, mqtt and links; expand and
a form's entry sheet need no seal. In a room the targets, button targets and `expires_in` are sealed with the content, and the
app routes a sealed push only by what is inside its seal, so a replayed push can't be given a new
target; without a room they ride in `data`, unsealed, like `layout_id`. The
app's notification inbox keeps them; a callback button pressed there reaches
`on_notif_action` with `late: True` and `ageSeconds`.

### Security defaults

- The embedded `LocalRelay` (and `Hub()` / `ui.serve()` with no connection) gets a
  random shared key and binds `127.0.0.1`; the pairing QR then honestly says
  `ws://127.0.0.1:…`, which only this machine can reach. Pass `host="0.0.0.0"` (or
  `carterkit explore --lan` / `carterkit relay --lan`) for a phone on the LAN — the QR
  then carries the LAN address and the key. A keyless relay needs `insecure=True`.
- `Hub(strict_e2ee=, max_inflight=, rate_per_type=)` pass through to its `CarterClient`.
- A device credential's `validator` must be `https`. Plain `http` is accepted only for
  `127.0.0.1`/`localhost` with `allow_insecure_validator=True`.
- `carterkit explore` serves loopback only, refuses foreign `Host`/`Origin`, requires a
  per-run token on every write, and redacts `connection.token`, `e2eeKey` and source
  passwords/auth headers from `/api/layout` and `/api/status`. The QR on the page still
  encodes the full pairing payload — that is what the phone scans.
- `validate_layout` never raises on hostile input and flags `non_finite`, `too_deep`,
  `too_many_controls`, `bad_url`, `embedded_secret` and `long_string`.
- `Layout.save` writes `0600` (a layout may carry a relay or room key).
- A device credential loaded from a `device.json` path is rewritten (atomically, `0600`)
  when the validator rotates its refresh secret; load credentials by path, not inline,
  so a rotation survives a restart.
- Inbound frames are dispatched under a semaphore (32) and a per-`msg_type` token
  bucket (20/s, burst 40); excess frames are dropped and counted in `client.dropped`.

## Direct link

A peer-to-peer WebRTC link between the phone and your hub: cameras (`hub.camera()`)
and request/reply data that bypass the relay. Setup, the ffmpeg note and networks that
block direct paths: [docs/direct-link.md](direct-link.md).
