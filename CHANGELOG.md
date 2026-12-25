# Changelog

All notable changes to **carterkit** are documented here. This project follows
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.25.0] — 2026-12-25

### Added

- **Every phone sensor, from the app's own page** (CAR-TER aif-v20yf.15, for the app's 2.0.4). Six more sensors: `activity`, `steps`, `network`, `headphones`, `bluetooth` and `presence`, beside `heading`, `motion`, `barometer`, `device`, `audio` and `location`. New `carterkit.sensors` (`NAMES`, `readings`, `describe`, `problem`) reads a table generated from the vendored `sensors.md` (`sensor_table.py`, written by `scripts/gen-smart.py`), so the four lists kept by hand are gone; `bind.SENSOR_PIPELINES` and `drive.SENSOR_KINDS` are that list. ControlDocs re-vendored; `schema.json` regenerated.
- **One receive for a sensor, whichever way it left the phone.** `@hub.sensor(name)` and `@layout.sensor(name)` now also get the readings of the layout's `background` entries and of the app's device services, beside its publishers. A reading has `sensor`, `value`, `values`, `device_id` (the phone's own id), `device`, `observed_at_ms`, `ts_ms` and `route` on every route (`carterkit.sensors.receive(frame)` gives the same without a hub), and is handed over once. `@hub.on(event)`, `@hub.on("sensor")` and `on_broadcast` handlers get what they got before. Frames of CAR-TER 2.0.3 and older are read too; their background messages do not name the sensor and reach only `@hub.on(event)`. Guide: "One handler for a sensor" in [docs/background.md](docs/background.md); example `examples/one_sensor.py`.
- `carterkit.sensors.receipt(readings)`: the `telemetry_ack` that tells the phone its device-service readings are stored. The phone sends unanswered ones again; the kit never answers by itself. Recipe: "Device-service readings need a receipt" in [docs/background.md](docs/background.md).
- `drive.sensor_frame(name, route=...)`: a reading as the phone sends it, for tests and dry runs.

### Changed

- `bind.sensor()` (and `sensor=` on a control) raises `ValueError` for a sensor or reading the page does not list, and `validate` warns `bad_sync`; both name the valid ones.

### Fixed

- A live reload (`reset_handlers`) left the old file's `hub.sensor` handlers in place, so each reading ran both.

## [0.24.0] — 2026-12-24

### Added

- **Five more background types, documented with examples** (CAR-TER aif-v20yf, for the app's 2.0.4): `location.live`, a keeper that delivers the readings Smart tracking keeps and shows no location pill, and the passengers `sensors.activity`, `sensors.steps`, `sensors.network` and `sensors.headphones`. `ui.background` and `validate` accept them; the rules for `interval` and `keep_alive` are the ones the other `sensors.*` types have. New guide [docs/background.md](docs/background.md) (asking, receiving on a hub, what a reading carries, when readings arrive) and a runnable `examples/live_location.py`. ControlDocs re-vendored from the app's 2.0.4 line (the pin in `controldocs/SOURCE`): `background.md` gains examples for the new types and the fields of every type's reading, and the `open` action's text now comes from the app's own `actions.md`.
- **A hub does not hand a phone a background type its app cannot read.** CAR-TER 2.0.1 to 2.0.3 refuse the whole layout when it names a type they do not know (later versions leave the entry alone and keep it). `hub.push_layout()` leaves such entries out and logs a warning that names them; `hub.save_layout()` raises `HubError` and saves nothing. The check is `peer_caps.background_unsupported`, from the `since` of each `background.event.*` id in the capabilities manifest; as for fields, nothing is left out when the phone's version is unknown or its manifest hash is the kit's.
- **`Hub.save_layout` adopts the id the app saved under** (aif-otgid): the app's save reply always carries `id`, plus `renamed` and `name` when the save was kept beside the original as a copy (a save that adds a destination host). The hub's layout takes that `id` (and `name`) so the next save sends it. A reply without `id`, or a failed save, changes nothing; the return value is as before.
- **A project folder given as files, and back** (aif-b5nje): `project.build_files(files)` builds `{path: text or bytes}` like `carterkit build` (in the phone engine, folder rules held) with `build_source`'s answer, `project.folder_from_package(package)` gives a package's folder back as those files, and `bundle.with_author` sets or drops who made a package; every smart layout in `smart-layouts/_dist` builds back from its folder (`tests/test_package_round_trip.py`).
- **Direct link: a phone can ask whether its session is still held** (aif-iaght.19). `direct_hello` with a `session` is answered with `session_live`; an ICE restart of a session the sidecar never had gets `session_gone` instead of a second connection under the old id. With the app's matching change a phone no longer waits about 18 s for its own ICE to give up after a sidecar restart (20 s without video on an iPhone 11 Pro). A session also reports the candidate pair the phone moves to (an iPhone nominates TCP first, UDP 150 ms later).
- **The layout `background` block** (CAR-TER aif-6x6hp.8; app doc `background.md`). `ui.background(type, hub=, event=, store=, interval=, keep_alive=, places=)` writes one entry and refuses what the phone would refuse or ignore. `validate` checks the block (`bad_background`): the types the app runs, `send` as `{hub, event}`, `interval` 1-3600 s for `sensors.*`, `keepAlive` for music and sensors, places with coordinates and at most 20 of them; `hub.push` and `refresh` are flagged as not shipped. New runnable example `examples/phone_sensors.py`: the phone publishes its compass and battery (`publishers`, batched) and a hub shows them.
- **Hub audio** (CAR-TER 2.0.2, aif-ztou6; `docs/hub-audio.md`, wire in `docs/hub-audio-wire.md`). `hub.audio(folder)` or `hub.audio(sources=[folder, file, {"url": "https://…"}])` serves the app's player: `audio_state`, `audio_read`, `audio_live`, the transport commands (play, pause, toggle, stop, next, previous, seek, skip, shuffle, repeat, like, dislike), the queue and artwork. Audio bytes travel only on the direct link (raw, on the `rpc` data channel) or on a LAN connection (base64); a read that arrives through Connect+ or a relay with a public address is answered `error: "no_media_path"` and no bytes, and nothing a phone sends can claim another path. Over a relay the hub still serves state, queue, commands, volume and a cover thumbnail of at most 24 KiB. URL sources are handed to the phone, which plays them itself (https only; no hub bytes on any path). `add_live()` feeds an endless stream. `Layout.audio(hub, mode=, quality=, commands=, now_playing=, normalize=)` writes the layout's audio block and `validate` warns `bad_audio`. Example: `examples/music_folder.py`. Optional extra `carterkit[audio]` (mutagen for tags and art, Pillow for thumbnails).
- **The phone as a remote** for the hub's own output: `"mode": "remote"` in the audio block, or the `mode` / `output` command. The hub plays through `mpv` when installed, else `ffplay` (neither bundled; `CARTERKIT_AUDIO_PLAYER` chooses or turns it off), reports `output: {where, available, player, volume}` in `audio_state`, takes `volume`, and never starts its own output unasked. New `carterkit.audio_player`.
- **Direct link, still with no relay and nothing asked of any router** (`docs/direct-link.md`). The sidecar keeps one stable port (UDP over IPv4 and IPv6, plus ICE-TCP; default 47816, `hub.direct_options(port=, tcp=, ice_servers=)`), adds the address STUN servers saw of it to its answer, and treats a second offer for a live session as an ICE restart on the same connection (before, it rebuilt the session and dropped the data channel). carterkit never asks a router to open a port; a test fails if such code is added. Behind a NAT that hands out a new port per destination in sequence, the hub offers the next ports as candidates; for a phone behind one, the hub opens its own NAT for the phone's next ports with a bounded burst of small packets (at most 256 a round, five rounds). On a virtual-network NAT matrix that takes the connecting pairs from 1 of 4 to 3 of 4; two hard NATs still cannot connect. The doctor reports how the NAT picks ports and, with a STUN server that supports it, who it lets in. `direct_hello` gains `net` and `direct_answer` gains `hubNet` (`ipv6`, `tcp`, `nat`; never an address); a failed session carries a reason. `carterkit direct doctor` reports what this network allows per kind of phone network; the hub logs session outcomes (no peer, address or SDP) to `~/.carter/direct/stats.jsonl` and `carterkit direct stats` prints the hit rate (`CARTERKIT_DIRECT_STATS=off` or a path).
- Grouped fields land where the app reads them (CAR-TER aif-8jdd6.2). A field its doc files under a group object (`group: pinboardConfig`) is read by the app only inside that object, but `build.pinboard(items=[...])`, `ui.sortboard(columns=3)` and every other typed keyword wrote it at the top level, where the app ignores it: the control came up empty and `validate` reported nothing. `control()` now nests such keywords into their group (the group object given whole wins over a flat keyword), and `validate` warns `misplaced_field` when hand-written JSON has a grouped field at the top level of a control.
- Touch pad control and the slider's wheel style (CAR-TER aif-av2xy; ControlDocs re-vendored at 786ff8c4a, `typed.py` and `schema.json` regenerated). `ui.touchpad(...)` and the wheel fields on `ui.slider(style="wheel", ...)` are typed. The contract knows the pad's `{{value}}` (one JSON event per gesture, `contract.TOUCHPAD_GESTURES` / `TOUCHPAD_EVENT_KEYS`), the status object it takes, and the event tokens (`{{gesture}}`, `{{dir}}`, `{{edge}}`, `{{zone}}`, `{{step}}`, `{{repeat}}`, `{{dx}}`, `{{dy}}`, `{{vx}}`, `{{vy}}`, `{{speed}}`, `{{scale}}`, `{{degrees}}`, `{{delta}}`, `{{fine}}`, `{{duration}}`, `{{phase}}`). `validate` warns `bad_touchpad` (mode, haptics and gesture names, number ranges, zones, `events` keys; each `events` action is checked like any action) and `bad_wheel` (wheel fields on another style, numbers outside the app's ranges, `wheelSpacing` with `wheelTravel`, a `wheelFineStep` that does not divide `step`, an endless wheel whose range is not whole steps). Examples: `examples/touchpad_remote.py`, `examples/wheel_dial.py`.
- Control driver scripts (CAR-TER aif-2hguq.1), new `carterkit.drive` and `carterkit drive check | compile | default | scene --layout L`. A script (format `"drive": 1`, self-contained, optionally `"loop"`ing) says per control id what a server or the user does over time: `pushes`, `status` (the app's ValueStatus words), `acts` (an io emits `when`), `emptyFirst`, and a scene-level `connection`. `check` validates it against the controls' ControlDocs `io` (receive types, json shape descriptors, emits, the status and connection rules of CAR-TER's render host) and warns about a loop seam that goes stale; `compile` gives the time-ordered stream every player replays, each push with the hub frame its sync binding listens for; `default_script` makes a looping script for any layout from its docs alone (empty, sample, next, sample); `to_scene` writes the render host's scene feeds; `carterkit drive play SCRIPT --layout L [--loops N]` pairs like `demo`, sends the layout, then replays the pushes on their times as real hub frames (status, connection and acts are not wire events and are named as skipped). The same format is a `.carter` package's `demo/` loop (`demo/drive.json`); an optional `madeFor: {layoutId, digest}` names the layout version it was written for, and a script over 1 MB or a push over 256 KB is warned about.
- Notification targets (CAR-TER aif-aialq.2, aif-8j4xt.2): `notify(open=Target(...), link=..., buttons=[Button(id, title, open=Target(...))], expires_in=...)` says where a tap or a button opens in the app. Each target is one link (CAR-TER `docs/LINKS.md`): `Target(control=, tab=, layout=, big=, press=)` becomes `carter://glance?layout=…&tab=…&control=…&big=1&press=1`, its layout from `Target(layout=)` or `notify(layout_id=)`; `link=` passes any app link, https page or Shortcut link through. They ride in `data` as `target`, `buttonTargets` and `expiresAt`; in a room (`notify` with an `e2ee_key` room) they are sealed inside `enc` with the content, and the app routes a sealed push only by what is inside its seal. `notify_http` takes the same arguments; `buttons=` is `actions=` by its other name. `on_notif_action` frames replayed from the app's inbox carry `late` and `ageSeconds`.
- Hub-served history (CAR-TER aif-aialq.4): `hub.history(series, fn(from, to, limit, step))` registers a provider; `hub.record(series, value, t=None)` feeds a built-in bounded ring (optional sqlite `path=`) that auto-provides. The hub answers the routed `history_series` and `history_query` requests (`points` / `events`, `cursor`, `truncated`, `step`; errors `unknown-series`, `range-too-large`, `busy`) and downsamples numeric series by bucket mean. New `carterkit.history`.
- Room layouts can live in git: write `"e2eeKey": "{{secret:room}}"` and `"token": "{{secret:token}}"` in the connection block, and carterkit fills them from the hub's own credential on every send (`Hub.adopt_layout`, `push_layout`, `save_layout`, `install`, `Layout.serve`, `carterkit push`). The file on disk is never rewritten. A send that still holds a placeholder raises `HubError` and sends nothing. `validate` accepts the placeholder, and a literal key still warns `embedded_secret` (CAR-TER aif-opcon).

### Changed

- ControlDocs and tutorials re-pinned to CAR-TER integ/av2xy 8d97a6f07 (2.0.2; no doc changes after it on that branch): the video control's `hub` field (which hub's camera, by its target_name), video's `noAnswer` state and blocked text, the wheel's number and hide-value wording, background, privacy and surface doc updates; `typed.py` and `schema.json` regenerated.
- A project folder only builds when every control that shows data has something to show before data (Carter, aif-todpf). `carterkit check` reports an error, and `build` refuses, for a data control (or a display control with a `listen` sync) with no `defaultValue` / `value`, no label `text` and no entry in the layout's `sampleValues`; a `logConsole` or `sparkline` needs a `defaultValue`, and a `dynamic` group needs seed children. A `sampleValues` id that is not a control is a warning. Folder check/build only; the starter from `carterkit new` and both example projects carry seeds. See "Sample values (required)" in `docs/project-folder.md`.
- The io vocabulary (`IO_WHEN`, `IO_TYPES`, `IO_SOURCES`, `IO_ROLES`) is read from the vendored `controldocs.schema.json` instead of kept by hand, so a re-vendor carries a new word with it (CAR-TER aif-kh645.178). New tests: every vendored doc parses with the kit's vocabulary, and where a CAR-TER checkout is at hand (`CARTER_APP_CONTROLDOCS`) the vendored docs are the app's at the commit `controldocs/SOURCE` names.
- The link contract is re-vendored from CAR-TER 391f18eb: a glance link carries `big` and `press`.
- ControlDocs re-pinned to CAR-TER d5e4af10, the 2.0.1 release candidate: the new `model3d` control (since: next, Pro), hub history on `chart` and `sparkline`, the Cards `rows` input example, list and carousel doc fixes and `video` doc updates; `typed.py` and `schema.json` regenerated.

### Fixed

- Direct link, failure handling (CAR-TER aif-iaght.19). One camera that cannot start (it needs ffmpeg and there is none) no longer makes the hub refuse the whole link: hub audio and the other cameras work, as `docs/direct-link.md` said. A session whose phone vanished without closing is dropped 30 s after it failed, so its camera's encoder stops. Two offers in flight for one session each get their own answer. A reply too large for one message frees its request slot and the phone is told `too_large`. A session replaced under the same id no longer reports `closed`. `hub.direct_sessions` forgets sessions that are over. A send the system parks (seen on a Mac whose network filter held the sidecar's traffic) no longer stops the sidecar from answering offers: each send on the fixed port gets 50 ms, then the packet is dropped; `docs/direct-link.md` says what to allow. A phone that reached the hub over TCP on the home network is reported as path `lan`, not `internet`. `CARTERKIT_DIRECT_LOOPBACK=1` makes the sidecar also offer `127.0.0.1`, for a simulator on the hub's own machine.
- A saved layout that broadcasts may broadcast (CAR-TER aif-iaght.23). The layout's connection block now carries `identity.can_broadcast` when the layout has `publishers`, a chat control or a `broadcast_request` action. Without it the hub's own relay (and any self-hosted one) refused a controller's frames, so phone sensors and button commands from a layout installed as a file never arrived, and the app was not told.
- A camera's encoder cannot outlive the sidecar (CAR-TER aif-iaght.19). On a Mac hub ffmpeg stayed behind, encoding for nobody, whenever the sidecar was killed outright; Linux had the kernel's parent-death signal. Each encoder now runs in its own process group under a small watcher that kills it when the sidecar is gone, on macOS and Linux alike.
- A hub behind a network filter connects in a second or two, not ten (CAR-TER aif-iaght.19). Each send the system parked cost the sidecar 50 ms, and with many checks going to held addresses the pair that works took as long as the phone waits. An address whose send just parked is skipped for a second; other addresses are not touched.
- The local-store lint accepts what the app and local-store.md accept (CAR-TER aif-kh645.178): the `span` aggregate (one date field, or `field` to `to`; not a group aggregate), `distinct` over a date `bucket`, groupBy's `range`, `fill` and two-level `[primary, "series"]` forms, a form's whole draft as `"set": "{{form}}"`, and keyed tokens such as `{{item.id}}` and `{{form.title}}`; it refuses what the app refuses (`to` off span, `bucket` off distinct, a range without a bucket, fill without a date bucket, three levels). `{{label}}` and `{{id}}` are no longer taken as action tokens: no app path fills them.
- The kit agrees with the app where it had restated it by hand and drifted (CAR-TER aif-kh645.178): io `from` takes `player` (image, label, slider docs parse clean); `tile("image")` is a tile; `hubSurfaces` and `sampleValues` are layout keys; alert operators take `ne`, `is`, `isNot`; a task result and a toast take the `soft`, `rigid` and `none` haptics (the haptic verb keeps its seven); a URL's scheme is judged by where it sits (a source's broker `url` mqtt/mqtts/ssl, the connection ws/wss, everything else http/https) and a port outside 1...65535 is refused; an HTTP `interval` of 0 is below the 0.25 s timer floor, as in the app (there is no "fetch once").
- `carterkit drive play` pushes reach the layout it sent (CAR-TER aif-2hguq.1): the hub adopts the script's layout (its controls and its connection back to the hub) instead of keeping the playground's, where every push failed "no control with id ..." once the layout had landed.
- A relay left on the LAN address no longer takes the phone's connection (CAR-TER aif-2hguq.1.1). `port_in_use(port, "0.0.0.0")` probes this machine's LAN address as well as loopback, so a `LocalRelay` bound for the LAN refuses to start beside a relay bound to that address alone (on macOS the new bind succeeded, and the phone reached the old relay, which refused the new key). `carterkit start` and `drive play` name the held port and address instead of starting. New `relay.held_on(port, host)` returns the address that answers.

## [0.23.3] — 2026-11-15

### Fixed

- No ffmpeg outlives the sidecar. `carter-direct` stops every encoder when its stdin closes or it gets SIGTERM; on Linux ffmpeg also dies with it (`Pdeathsig`) if it crashes or is killed. A hub that stops closes the sidecar's stdin and waits 2 s before killing it. Before, stopping a hub while someone watched left the encoder running.

## [0.23.2] — 2026-11-15

### Fixed

- Cameras use the hardware H.264 encoder on a Raspberry Pi: `h264_v4l2m2m` refused the profile by name (`-profile:v main`), so the sidecar fell back to `libx264` at more than twice the CPU. Each encoder now gets a profile value it accepts, and constrained baseline comes first, matching the track's `profile-level-id` 42e01f.
- Hardware encoders run at 2 Mbit/s instead of ffmpeg's 200 kbit/s default; `libx264` is capped at 2 Mbit/s.
- `docs/direct-link.md` records the Pi 4 CPU figures.

## [0.23.1] — 2026-11-15

The 0.23.0 tag never reached PyPI (its CI test leg could not build the pure wheel without setuptools on Python 3.12+); 0.23.1 is that release with the wheel build fixed.

Direct link, dynamic lists and Studio agents. A hub can offer cameras and a peer-to-peer data channel to the phone (CAR-TER aif-iaght); layouts get the dynamic-list controls and phone customizations (CAR-TER aif-zgzko); Studio results report what the phone actually confirmed, and links use the https form from CAR-TER's `contract/links.json` (CAR-TER aif-y8nou).

### Added

- **Direct link** (`docs/direct-link.md`): a WebRTC connection between the CAR-TER app and the hub, set up over sealed routed requests (`direct_hello`, `direct_offer`, `direct_close`) and then peer to peer. Sessions are bound to the relay-stamped sender (`_relayFrom`); an offer without one is refused with `denied`.
- `Hub.camera(id, url, name=None)` offers an RTSP or HTTP (MJPEG) stream as H.264 video. One encoder per camera, started on the first viewer and stopped 10 s after the last; MJPEG and USB sources use the system `ffmpeg` (never bundled).
- The phone calls the hub's normal `on(...)` handlers over the link's `rpc` data channel (messages up to 262144 bytes, 32 in flight); a `bytes` `data` value travels as a raw body. `CarterClient.dispatch_request(msg_type, payload, ctx, sealed=)` is the shared entry.
- Platform wheels carry the `carter-direct` sidecar (MIT, Pion) for Linux aarch64/armv7l/x86_64, macOS arm64/x86_64 and Windows x86_64; other platforms get the pure wheel and reply `no_sidecar`. `CARTERKIT_DIRECT_BIN` points at a sidecar of your own.
- Dynamic lists: builders and `validate` for side strips, Table/Cards, the search box, the vertical slider, carousel pages and `customize`; the hub stores and re-applies the phone's customizations (look and arrange) over pushes. New `eq_strip.py` and `paged_cards.py` examples.
- `carterkit studio guide` prints the vendored Studio guide (CAR-TER `docs/STUDIO.md`): pairing, verbs, push vs save, failure table.
- `carterkit push layout.json [--install] [--via studio|room]` pushes any layout JSON to the paired phone; `--via studio` strips the layout's own Connect+ block for the push and restores it.
- `carterkit add-hub --channel <name>` mints a hub credential through the phone (one tap on the approval sheet) and writes `device.json` with mode 0600 (`carterkit.provision`).
- `Hub.route(verb, payload)` is public.
- `Hub.save_layout(base=, file=)` keeps the layout on the phone by the route its app version supports: routed `layout-save` on CAR-TER >= 2.1 (reply carries `version`; a moved `base` raises `StudioConflict`), else install. `Hub.phone_app_version()` reads the hello, then `get-device-info`.
- `carterkit.links.app_link(route, path, query, beta=, scheme=)`: the contract's link forms.

### Changed

- ControlDocs re-pinned to CAR-TER master 7ef3dc68 (`capabilities.json`, `typed.py` and `schema.json` regenerated): the `video` control (Pro, `since: next`) and the dynamic-list doc updates.
- Share and tutorial QR codes encode the https form (`https://links.carterbeaudoin.net/...`, Beta `go-beta.`), so the iPhone Camera opens them; share links carry `exp` so the app can say the link expired.
- Studio results are truthful: an error reply raises, and a save returns only once the phone confirms it.
- Studio peer selection probes for the Studio Session socket instead of reading roster fields.

## [0.22.0] — 2026-11-12

Hub audio: layouts with a player, AirPlay and an `audio` block validate, and a carterkit hub's routing layout dials a LAN or self-hosted relay with routing granted. ControlDocs at CAR-TER master 0dc00d99.

### Added

- Hub audio (CAR-TER aif-6e55l): `validate` accepts `{method: "player", verb}` actions (app-local; the verb comes from actions.md "Audio player") and player syncs (a `key` from audio.md `playerKeys`); `audio` and `background` are known top-level keys. The vendored docs gain `audio.md`, `airplay.md`, `background.md` and `navigation.md`.
- A layout that routes (an `audio` block, a `player` binding, or a `route_msg` / `route_msg_noreply` action) gets `identity.can_route` in the connection block a hub stamps into it (`Hub.adopt_layout`, `Layout.serve`, live files; `Connection.layout_block(for_layout=)`, `connection.layout_routes`). A self-hosted or LAN relay grants routing from that flag, not from the controller role, so the phone's player can reach its hub by name.
- The hub reads `appVersion` and `manifestHash` from the phone's hello (and from each peer's `control_sync_request` hello); `push_layout` drops fields newer than the phone's app, and a missing `appVersion` counts as baseline 2.0. `FakeHub.hello(appVersion=)` dispatches `control_sync_request`, and `frames()` keeps only the frames and fields that version has.
- `carterkit/schema.json`: the layout document as a JSON Schema (draft 2020-12) generated from the catalog (`python3 -m carterkit.layout_schema`, `--check` for CI).
- `ui.group` / `ui.tab` take `scale=` for `grid.scale`.
- The `{when, stale}` visibility leaf validates, gated to app 1.3.
- **Derive** (CAR-TER 1.3, ships with the app release): a layout's top-level
  `derive` block computes values on the phone from other values with a closed JSON
  op tree (`add` `sub` `mul` `div` `min` `max` `avg` `sum` `coalesce` `abs` `round`
  `clamp` `scale` `band` `since` `until`, `{"clock": true}`). New `controldocs/derive.md`;
  `sync.md` gains `method: "derive"` + `from`; `layout-config.md` lists `derive`.
- `carterkit.derive`: the reference evaluator, matching the app's `LayoutDerive.swift`
  rule for rule, proven by shared fixtures (`tests/fixtures/derive/`, byte-identical
  to the app's `CAR-TERTests/Fixtures/derive/`).
- Authoring: `Layout.derive(id, node)` returns a ref (`.sync` binds a control),
  `carterkit.derive.ops.*` builds nodes from handles, and `bind.derive(id)` is the
  sync entry.
- Validate: a `derive` sync no longer warns about a missing `valuePath`; it needs a
  `from` naming a declared derive id. The block is checked like the app's decoder
  (unknown refs, id collisions, cycles including through a binding, caps), and an
  unknown op or malformed node is an error.
- The contract and `gen` stubs treat derive syncs as app-direct: no server event.

### Changed

- Requires `meshsocket>=0.4.3,<0.5` (relays route `route_msg` by `target_name`).
- ControlDocs re-pinned to CAR-TER master 0dc00d99 (`capabilities.json`, `typed.py` and `schema.json` regenerated). Doc examples carry only control fields, so `carterkit demo` now supplies a local source for the collections an example's local bindings name (`start.example_sources`).

### Fixed

- `validate`: a `logConsole` whole-frame listen needs no `valuePath`.
- Contract: a `pieChart` tap value is the slice label (a string).
- `demo_layout` sizes the grid to fit the example's span (capped at 24).

## [0.21.0] — 2026-11-09

App tutorials in the kit, editor profiles, hub send times, and ControlDocs at CAR-TER master 79f76966: every editable field now says what it does in plain words (`does`, `summary`, value titles, symbols and help) and carries the editor's `edit:` / `depth:` hints and colour slots.

### Added

- Tutorials start over (CAR-TER aif-6jc0k.15): `carterkit/tutorials/` is vendored from CAR-TER's `CAR-TER/Tutorials` at a pinned commit by `scripts/sync_tutorials.py` (adds `first-dial`; the code tutorials still come from the workspace pin until CAR-TER hosts them), `carterkit tutorial steps <app tutorial>` prints its `carter://tutorial/<id>` link and a QR; the vendored ControlDocs gain `profiles.md`.
- Editor profiles (CAR-TER aif-qs8b0.11.1): `catalog.parse_profiles` / `load_profiles` read the app's
  `ControlDocs/profiles.md` (named filters over a control's editable fields by category, chip or field id),
  `catalog.profile_fields` resolves one against a control doc, `catalog.profile_errors` / `profile_lint` report an
  unknown category, chip, field id, Binding card, canvas verb or control type, and `catalog.profile_manifest` gives
  the `categories`, `chips` and `profiles` lists CAR-TER's `scripts/gen-capabilities.py` writes into
  `capabilities.json`. The vendored ControlDocs gain `profiles.md` with the next sync.
- `requires.features` and the target-app `since` lint now read the vendored `controldocs/capabilities.json` (`validate.capabilities_manifest`, `capability_since`); `app_features.json` and `scripts/sync-app-features.py` are gone (control.* names come from the manifest, method features live in `validate._METHOD_FEATURES`).
- ControlDocs re-pinned to CAR-TER master 79f76966 (with `capabilities.json` and `controldocs.schema.json`), tutorials to the same commit (adds `touch-to-learn`, `style-any-control`, `not-updating` and the `quick-controls` starter layout); `typed.py` and `app_features.json` are regenerated.
- Hub frames carry `_sentAt` (CAR-TER aif-xye17): every broadcast a hub sends (`push`, `broadcast`, `fill`, `push_tab`, command acks) is stamped with the send time in epoch ms, so the app's HubHealth can show each hub's delay; a caller-supplied `_sentAt` is kept.

### Fixed

- `validate`'s `io_sync_shape` no longer warns on a local sync with a `valuePath` (and no `groupBy`): it delivers one value out of the rows, not the rows, so a label showing a stored count is fine.

## [0.20.0] — 2026-11-06

Start from a working project and learn as you go: six starter kits, `carterkit tutorial`, `carterkit codegen` for the hub side of any layout, each control's `io:` (what it sends and receives) in `doc` and `validate`, colour roles, the settings taxonomy, and the hub surfaces API (progress, toast, haptic, log; drawn by the app from its next release).

### Added

- The relay-only sender key: with MeshSocket 0.4.1 relays, an opened sealed frame carries
  `_relayFrom` (the sender's relay name, set by the relay beside the ciphertext on routed
  frames and stripped from everything else); a `_relayFrom` sealed inside by the peer is
  dropped. `_from` keeps its 0.4.0 role (reply addressing). `carterkit.client.RELAY_SENDER_KEY`.
- `carterkit doc <control>` prints a Sends / Receives / Sample section from the doc's `io:` block, and `carterkit validate` warns (`io_unemitted`, `io_unreceived`, `io_sync_shape`) when an action sits on a field the control never sends or a sync's shape cannot fit what it receives; only for docs with `io:`, warnings only. Vendored ControlDocs re-synced to CAR-TER master 8f677bd (aif-8whty.26).
- Hub surfaces: a `progress_reply` whose `to` names another hub is ignored (two hubs with the same task id no longer both cancel; no `to` still acts, for older apps), and the phone coming back (the app's `control_sync_request`) resends every running task and open log title, as the hub's own reconnect does.
- **Hub surfaces** (the app draws them from its next release, CAR-TER aif-qs8b0.16-.22; an app
  without them ignores these frames): `hub.progress(...)` (a `Progress` handle: `update`, `pause`, `finish`, `fail`,
  `cancelled_ok`, `cancelled`, `on_cancel`), `hub.toast(...)`, `hub.haptic(...)` and `hub.log(...)`
  (a `LogStream` with a `logging` handler), from `carterkit/hub_surfaces.py`. Progress updates
  coalesce to 4 frames/s with a stale heartbeat, log lines are paced at 200/s, running tasks and
  open log titles are resent on reconnect, `progress_reply` / `toast_reply` are handled, and
  `toast_sync`, `haptic_sync` and `update_sync` serve other threads. `ambient.task(...)` and
  `content_state(tasks=)` feed the Dynamic Island. New `progress` starter kit; see
  docs/hub-surfaces.md.
- **Starter kits:** `carterkit new <dir> --template <kit>` scaffolds one of small, complete
  projects (`paged-cards`, `confirm-delete`, `live-dashboard`, `hub-form`, `scaled-grid`, `remote`),
  each a validated `layout.json`, a `hub.py` run with `python hub.py`, and a README;
  `carterkit new --list` names them.
- **`Layout.load(path_or_dict)`** wraps a saved layout JSON as a `Layout` to serve, validate and
  push; a live file (`python hub.py`, `carterkit repl hub.py`) also watches the loaded JSON.
- **`carterkit tutorial`**: `list`, `steps <id>`, `--start <id> <dir>` (the tutorial's starter kit as it
  stands before step 1) and `--check <id> --step N` (steps 1 to N's checks against your project, run on
  the fake hub). The tutorials (`first-layout`, `first-hub`, `live-dashboard`) are vendored from the
  CAR-TER docs into `carterkit/tutorials/`, pinned by its `SOURCE`; `sync_controldocs.py --dest
  carterkit/tutorials` refreshes them. The `remote` and `live-dashboard` kits mark each step's code with
  `# tutorial: name` / `# end: name`.
- **`carterkit.testing.FakeHub`**: the starter kits' test fake as a public helper (`dispatch`, `frames`,
  `routed`, `running(run)`, a phone that answers `hub.confirm`), plus `load_hub_module(path)`.
- **`hub.push(..., force=True)`** resends a frame equal to the last push, for a hub correcting a
  value the phone changed.
- **`carterkit codegen layout.json [-o hub.py]`** (also `carterkit gen`) writes the hub side of a
  layout as a starter-kit style `hub.py` (`Layout.load`, `async def run(hub)`, `livefile.main`):
  a typed `@hub.on` handler per command (actions, row-template buttons, form submits), `@hub.pages`
  with placeholder rows carrying exactly the `{{item.<field>}}` fields, `hub.confirm` before
  deletes, the form's rules re-checked, `open_sheet` helpers for expandable groups plus
  `sheet_closed`, and `hub.push` stubs (owned state echoed with `force=True`, rows, status, a
  periodic task for live readouts). `codegen.generate_hub()` / `codegen.analyze_hub()` in Python;
  tests generate a hub from each starter kit and check it against the kit's own `hub.py`.

- **`io:` facts in ControlDocs** (app bead aif-8whty.20): `catalog.parse_doc` returns a doc's
  `io:` block under `"io"` (`emits` / `receives` / `samples`, `sendsNothing`, `showsNothing`,
  `problems`), with payloads in their JSON types; `catalog.parse_io` reads raw facts. The schema
  check (`$defs/io`) runs once the vendored ControlDocs are re-synced from CAR-TER.
- **Colour roles** (app aif-5g98i.1, ControlDocs theming.md "Colour roles"): the catalog reads a
  doc's `colorSlots` (each slot's default role and the old key it aliases) and `build_catalog`
  exposes them; `validate_layout` accepts a control's `colors` and warns (`bad_colors`) on a value
  that is not a role, theme colour key, `$name` or colour, or on a slot the doc does not declare.
  The palette lint accepts `primary`/`secondary`/`tertiary`/`neutral` as `{light, dark}` pairs and
  explains `$primary` against a pair.

### Changed

- ControlDocs re-vendored from CAR-TER 008216e9 (io:, colour roles, settings taxonomy, card grid, hub surfaces); `typed.py` regenerated.
- `carterkit gen` now writes the live-file hub script; `--stub` keeps the older `Hub(...)` stub.

## [0.19.0] — 2026-11-06

Hubs can drive the app's new controls: confirmations, paged lists, expanding groups and sheets.

### Added

- **`hub.confirm(title, message=None, ...)`** shows the app's own confirmation dialog (it names the
  hub, so a layout cannot fake it) and returns `"confirm"`, `"cancel"`, `"timeout"` or `"busy"`;
  `hub.confirm_sync()` for callers on another thread. Refusals (`not-hub`, `invalid`) raise `HubError`.
- **`@hub.pages(list_id_or_reply_type)`** answers a paged list's page requests: the handler gets
  `(offset, limit, cursor, query)` and returns items or `(items, next_cursor, total)`; the reply echoes
  `req` and `query` and honours the list's `replyPath`.
- **`hub.open_sheet(group_id=None, group=None, title=None, style=None)`** / **`hub.close_sheet(id)`**
  open a group expanded in the foreground; close events arrive on `hub.on("sheet_closed")`.
- **Group expand builders**: `ui.group(expand=..., action=...)`, `bind.expand_block(trigger=, style=,
  grid=, children=)`, `bind.place(ref, position, span)` for re-placing a group's own children, and the
  action kinds `bind.expand`, `bind.collapse`, `bind.toggle_expand`.
- ControlDocs `- use: <name>` shared fields: `catalog.parse_doc` expands an entry from
  `controldocs/shared-fields.md` plus its `default`, `min`, `max`, `step`, `does`, `since` and `summary`
  overrides, exactly like the app; `catalog.load_shared` and `catalog.use_errors`.
- ControlDocs version pins (`baseline`, `since`, `changes`, `deprecated`, `removed`, `alias`) on docs,
  fields and enum values (plain strings or `{value, since}` objects), and a frontmatter JSON Schema
  (`controldocs/controldocs.schema.json`) the catalog checks.

### Changed

- ControlDocs re-vendored from CAR-TER e6a13cea; `typed.py` regenerated (list paging and item
  templates, card items, label `subtitle` / `lines`, grid `rowHeight: "auto"`, `scale` and `spacing`,
  group `expand`, the confirm dialog on actions, the Binding and Ask editor hints).
- `validate` accepts `{"expand": id}` actions and `expand` on groups (both were wrongly flagged).

## [0.18.1] — 2026-11-04

The rest of the pairing loop: what a push means on the phone.

### Added

- **Linked layouts**: `push_layout()` (the default for `carterkit start`, live files and the REPL)
  links the layout on the phone: on screen, updated in place by every push, actions routed back to
  the hub, not written into the phone's layouts. `await hub.install()` / `push_layout(install=True)` /
  `carterkit start --install` / `carterkit repl --install` keep it as a real layout (the app's
  Keep step); later pushes with the same id update that file. The reply says which happened
  (`linked`, `installed`, `updated`; `describe_push_reply()` turns it into one line) and the
  CLI prints it. Refusals carry a reason: `editing` (close the editor and push again), `not-member`
  (scan the pairing QR again).
- `Hub.adopt_layout()` stamps the hub's connection block on a layout that has none, so a pushed
  layout always dials back to the hub.

Needs CAR-TER with the linked loop (aif-qu39o); an older app shows the push in its Studio session
and the kit says so.

## [0.18.0] — 2026-11-04

The pairing release: `pip install carterkit && carterkit start` puts a layout on the phone
from a QR, no account and no credential.

### Added

- **`carterkit start`**: serves a hub on the LAN, prints a pairing QR, waits for the phone, pushes
  the bundled **Playground** layout (a label, a gauge, a slider and a button) and opens the live
  prompt with those controls bound. The pairing is kept in `.carterkit/session.json` so the next
  start reconnects without a scan (`--fresh` forgets it; `--no-repl` sweeps the gauge instead).
- **Live files**: `carterkit repl hello.py` and `python hello.py` (via `carterkit.livefile.main(__file__)`)
  pair by QR when needed, push the layout, run the file's `async def run(hub)` and watch the file:
  every save is imported again, the new layout is pushed, handlers are re-armed and `run()` restarts.
  An import error prints one line and keeps the last good version (`carterkit.livefile`, `Hub.reset_handlers()`).
- **Tab completion in `carterkit repl`** over `hub`, `ui` and every control (readline/editline), a
  `help(<control>)` docstring that says what push/on do, and a banner line that says so.
- `carterkit repl` with no file and no `secrets/hub.json` opens on the Playground instead of exiting.
- `carterkit.playground.build_playground()` and `carterkit.start.pairing_lines()` for scripts that
  want the same door; `$CARTERKIT_HOST` / `$CARTERKIT_PAIR_TIMEOUT` override the bind address and the
  wait.

### Changed

- **`carterkit new` / `hello.py` are LAN-first and live**: without `secrets/hub.json` the script serves
  on the LAN, prints the QR and pushes its layout after the scan; behaviour lives in `run(hub)` so a save
  reaches the phone; a credential file still switches it to the managed relay. The old "No hub
  credential yet" stop is gone.
- README quickstart: three lines to a live prompt; Connect+ is the alternative, not the first step.
- First-run failures are one line, never a traceback or a silent hang: a relay already on the port that
  does not accept the pairing (`--port`, `--fresh`), a first push that fails, a save that breaks the
  reload (the file keeps being watched). `.carterkit/session.json` is written owner-only and a note
  says so when the folder is a git checkout that does not ignore it.

## [0.17.0] — 2026-11-03

The new-developer release: everything a first `pip install carterkit` hits, fixed in one pass
(epic aif-e9vyd). ControlDocs re-vendored from CAR-TER `master` 7cdc5e1b (`controldocs/SOURCE`).

### Added

- **Typed control factories** (`carterkit.typed`): one function per control kind, generated from the
  ControlDocs by `scripts/gen-typed-controls.py`, with `Literal` enums for every documented option so
  editors autocomplete fields and pyright catches a wrong value before the push (aif-e9vyd.2).
- **`carterkit new <dir>`**: scaffolds a starter project (`hello.py`, README, a gitignored `secrets/` folder, VS Code
  settings) that runs as generated (aif-e9vyd.4).
- **`carterkit repl [hello.py]`**: an asyncio-aware prompt (top-level await) with the hub connected and `hub`, `ui` and every control bound by id; Ctrl-D disconnects cleanly (aif-e9vyd.5).
- **`async with hub.live_tab('lab') as t`**: a temporary tab (reuses an existing one with that id) with `.add(control)`, `.push(id, value)`, `.clear()`; removed on exit, normal or exception (aif-e9vyd.6).
- **`carterkit share <layout.json>`**: serves the layout on the LAN for 10 minutes and prints a
  `carter://import?url=` QR the app scans (aif-e9vyd.10).
- **`carterkit explore` Surfaces section**: previews widgets, the Island and the Lock Screen from the
  layout, no device needed (aif-e9vyd.9).
- **Examples** for `push_value`, `button_tap`, `live_tab`, `island`, `notification` and `pager`, each with a
  test, plus the Island demo kit (`examples/island_demo.py`, `docs/film-island.md`) (aif-e9vyd.8, .18).

### Changed

- **Actionable errors**: a missing or wrong hub credential names the file, the field and the fix;
  `push_layout` validates before sending; a push identical to the last one is skipped and reported
  (aif-e9vyd.3).
- **README**: the quickstart runs as pasted, the full CLI list is in one table, Add Hub wording matches
  the app, pager details moved to `docs/pager.md` (aif-e9vyd.7).
- `explore_assets` ships in the sdist (aif-e9vyd.9); tests find MeshSocket without a manual `PYTHONPATH` (aif-e9vyd.3).

## [0.16.0] — 2026-10-20

Includes the ControlDocs resync, pinned to CAR-TER `master` c7c37539 (`controldocs/SOURCE`;
`scripts/sync_controldocs.py --check` guards drift). Everything listed below under Added and Changed ships in this release.

### Added

- **`hub.surfaces.keep_live()` keeps glance surfaces live with the app closed (aif-2dy6q.3).**
  Opt-in: after it, each `hub.push` of a glance-watched control schedules one debounced
  publish per `every` seconds (default the layout's `glance.live` remote cadence, floor 2 s)
  with the changed values, per-key `valuesAt` (hub receipt time, unix ms, monotonic) and
  `isConnected=True`; `stop_live()` / `hub.close()` publishes `isConnected=False` once.
  `activity_state()` slots now carry `receivedAt` and the resolved `staleAfter` (sync >
  `liveness` > 3x http poll, the app's order); new `activity_payload()` sets `staleSeconds`
  from the lead slot. `surfaces_publish`/`publish` accept `values_at`; `send_values_at=False`
  suits a relay without `valuesAt`. Nothing publishes without `keep_live`.
- **`null_compare` warning (aif-m12kt).** A `ref` condition leaf comparing to `null` with any
  operator but `exists` never matches under the app's NULL rule; validate now warns and points at
  `exists` true/false.
- **`surfaces.publish` reports `no_tokens` (carter-2ib0).** The reply gains `no_tokens: True` when
  no widget / Control Center / Live Activity push was sent, pruned or suppressed and there is no
  error (no device registered a token); one warning is logged per layout per process.
- **Soft size tiers in `validate_layout` (aif-cr7ip; app carter-f0zz).** Advisory warnings
  `tab_heavy` (weighted count > 150), `tab_very_heavy` (> 400), `deep_nesting` (> 4 levels)
  and `document_too_large` (> 2 MB); hard caps unchanged.
- **Secrets lint knows `secrets[].allowInsecureHTTP` (aif-ail1; app carter-4vei, carter-zujb).**
  A secret sent over plain `http://` or a non-TLS `mqtt://` broker gets a `secret_insecure`
  warning unless its declaration sets `allowInsecureHTTP: true`; a non-bool value is
  `bad_secrets`. `Layout.secret(..., allow_insecure_http=)` sets it.
- **`secrets[]` builder and secrets lint (carter-7gve; app side carter-hlkg).**
  `Layout.secret(name, label=, kind=, hosts=, mesh=)` declares a `secrets[]` entry and
  returns its `{{secret:name}}` placeholder; `bind.secret(name)` builds the placeholder
  alone. `validate_layout` accepts a top-level `secrets` and checks it (`bad_secrets`)
  plus the app's destination policy: `secret_host`, `secret_mesh`, `secret_in_url`,
  `secret_not_filled`, and `secret_undeclared` / `secret_unused` infos. `embedded_secret`
  no longer fires on a `{{secret:…}}` placeholder, suggests one for a literal, and covers
  credential headers on actions and syncs. Landed onto main by aif-es07n.
- **Canonical digest parity with the app (carter-9vo, carter-m22z; aif-4hga).**
  `carterkit.canonical` refuses duplicate or canonically equivalent (NFC) member names
  (`DuplicateKeyError`), and `digest_scope` strips inline `http` action/sync headers and
  URL userinfo / secret query items like the app's wire scrub. `tests/fixtures/canonical-fixtures.json`
  is byte-identical to the app's copy (regenerate with `scripts/gen-canonical-fixtures.py`).
- **State-authority boot epoch + hello (carter-bz2.5, T4).** A `CarterClient` mints a
  per-process `epoch` (UUID hex) and stamps it on every `control_snapshot
  {to, v, epoch, controls}`. `enable_state_authority()` now also broadcasts a sealed
  `control_authority_hello {epoch, from}` on connect and after every reconnect (chained
  onto any existing `on_reconnect_callback`; sent once immediately if already connected).
  A 1.3 app (T3, carter-5sn.7) orders snapshot versions per epoch and re-requests state
  when it sees a new hello, so a restarted hub's state reaches phones within a second
  instead of being dropped until the layout reopens. Older apps ignore both keys. A
  peer's `control_authority_hello` is protocol plane and never reaches `on_broadcast`.
- **Catalog parses the m7s.18 front-matter keys (carter-yo5o).** `addIntent`, `friendlyName`,
  `oneLiner`, `addRank` and `starterPreset` (plus their variants) are read from ControlDocs
  front matter. Before this, the catalog silently dropped them, though main's vendored docs
  already carry them.
- **Text drops the "Last time" starter variant (carter-73q2.6 parity).** "Last time" is a Text
  Look format, not a separate Add choice, so `controldocs/label.md` no longer carries
  `starterVariants`. Matches the app's `CAR-TER/ControlDocs/label.md`.
- Validate that every control or group inside `children` has a `position`: a missing one is
  an error (`missing_field`), since the app refuses it and the layout fails to decode (aif-eyfa).
- Catalog fields now carry the ControlDocs `title:` (friendly Simple-mode name) and
  `simpleHidden: true` (`simple: hide`), so catalog.json and the MCP can show the
  app's friendly names. Vendored docs gain plain Simple-mode `summary:` help for
  min/max, value maps, and track/border fields (carter-aect).

### Changed

- **Re-vendored ControlDocs from CAR-TER master (carter-p8tk, carter-daaj.6; aif-dd6sj).**
  The camera, graph, heatmap, joystick, pie-chart and web-view examples raise their spans
  to cartergeo `TALL_MIN` (carter-p8tk). `theming.md` documents the content theme keys
  `readoutFontSize`, `captionFontSize`, `statusOK` / `statusWarn` / `statusError` /
  `statusInfo` and `scrimColor` (carter-daaj.6). The same sync brings master's Shape &
  Spacing Ladder rows in `theming.md`. Source: CAR-TER `origin/master` c7c37539.

## [0.15.0] — 2026-09-30

- Sync the app's control docs and feature catalog, including forms, stat tiles,
  local field options, shared stores, and computed fields.
- Validate bounded computed expressions and reject writes to computed fields.
- Match the app's form validator vocabulary and parameter types.
- Accept HTTP `interval: 0` for one fetch when a layout opens.

## [0.14.0] — 2026-09-28

The on-device **local store** (CAR-TER 1.3): layouts can declare typed collections that
live in the app and bind controls to them with plain JSON query stages — no server, no SQL.

### Added

- **`carterkit.patch` — layout patch ops (carter-n4x.10, K11).** A pure, stdlib port of
  the app's `LayoutOp` applier: `apply(layout, ops_or_batch, *, base=None)` →
  `PatchResult(document, minted, inverse)` — id-addressed (nested groups, pages,
  long-press groups, canvas items; first holder wins), atomic (`PatchError` with the op
  index), `value: null` removes, `base` checked against `content_digest`, sectioned
  documents keep facets in their sections, `c_`/`g_`/`t_` minting with `$placeholder`
  refs. `decode_op` accepts the K11/U4 aliases (`set`/`unset`, `child`, `tab`,
  `setLayout`, `renameTab`). `diff(old, new)` emits canonical ops (verified to apply
  back to `new`) or None when the change must be a full push. `layout_hash` =
  `canonical.content_digest`. Matches the app's committed applier (carter-c1n.8
  1f34a8be, carter-60fd): 26 of its 27 goldens in `tests/fixtures/layout-ops/` pass
  (`error-decode` needs the app's decoder). Known gap: `diff()` returns None for a
  renamed id in a sectioned document (it reads as remove + add), so that edit is a
  full push.
- **`carterkit.canonical` — the one canonical JSON (carter-m7s.9).** RFC 8785 (JCS) serialization
  (`canonical_json` / `canonical_bytes`) and the layout `content_digest(layout)` →
  `"sha256:<hex>"` over the credential-stripped document minus `provenance`,
  `attestations` and `extensions.editor`. Two installs of the same template with
  different tokens digest the same. Byte-identical to the app's `LayoutDigest`
  through the shared golden fixtures (`tests/fixtures/canonical-fixtures.json`,
  regenerated by `scripts/gen-canonical-fixtures.py`). K11 patch hashes and package
  `baseDigest` must call this — never `json.dumps(sort_keys=True)`.
- **Document contract lint (carter-m7s.6).** `controldocs/document-contract.md` is the
  one source for versions, `extensions{}`, reserved keys, identity, limits and assets.
  `validate.LIMITS` (and `MAX_DEPTH` / `MAX_CONTROLS` / `MAX_STRING`) are read from its
  Limits table. New findings: `bad_extensions` (not an object, over 64 KB, non
  reverse-DNS key), `inline_blob` (data: URLs other than a bounded data:image `url`,
  long base64 strings), `bad_schema_version`, `reserved_key` (`revision`,
  `attestations`), `bad_provenance`, `bad_requires` (`name@N` features). Unknown
  control/group/top-level keys now suggest moving tool data into `extensions`; the
  contents of `extensions` are never linted. A data:image URL in `url`/`baseURL` is
  no longer a `bad_url` error.
- **Singleton collections** (`"singleton": true` + optional `"defaults"`): one fixed row
  written by the ops `set`, `increment` / `decrement` (`field`, `by`) and `toggle` (bool
  `field`); `bind.local_op` takes `field=` / `by=`, and lint checks the op against the
  collection and field types.
- **`Layout.source_local(name, collections, *, namespace=None, views=None,
  week_starts_on=None)`** declares a `sources.<name>.type == "local"` store. `collections`
  takes the full `{"fields": {...}, "shared": bool, "mirror": bool}` form or the
  `{field: type}` shorthand (types `string number integer bool date json`).
- **`bind.local(collection, *, where, group_by, aggregate, order_by, limit, value_path,
  source)`** builds a `method: "local"` sync (a query stage over a collection or view);
  **`bind.local_op(op, collection, *, id, set, source)`** builds a `method: "local"` action
  (`insert` / `update` / `upsert` / `delete` / `select`; `select` with `id=None` clears the
  cursor).
- **`CarterClient.local_describe / local_query / local_query_all / local_upsert /
  local_delete`** read and seed the paired phone's local store over the studio socket's
  routed `local.*` verbs (needs `can_route=True, can_monitor=True`, or an explicit
  `device_id`). Errors raise **`LocalDataError(code, reason)`**; `consent-pending` polls
  `local.describe` every second until the owner taps, then re-sends once (70 s wait, then
  `LocalDataError('denied', 'timeout')`). Upserts page 100 records per call with `ids` in
  input order; `local_query_all` follows cursors; delete-by-`where` requires
  `confirm_total`. Pure helpers (request builders, paging, reply shapes, the
  `studio.event`/`local` change-notice parser `parse_local_event`) live in
  **`carterkit.localdata`**.
- **CLI:** `carterkit local describe|query|seed <file>` against a studio relay URL or
  pairing JSON.
- **Validator:** `mirror` is flagged anywhere but a collection of a `type: "local"` source.
- **`carterkit.local`** — the pure lint the validator runs (`lint_source`, `lint_stage`,
  `lint_op`, `fields_for`) plus the caps and enums, for other tools to reuse.
- **Validator:** `local` joins the source-type, addressed-method and binding-walker
  whitelists. A local source is checked for names, types, reserved fields (`id`,
  `createdAt`, `updatedAt`, `_hlc`), the reserved `shared` namespace, the namespace regex,
  32 collections / 64 fields, view `from` chains (unknown, cycles, depth 8), and a second
  local source without an explicit namespace. Every sync stage is linted against the
  declared fields: `where` operators, depth 8 / 32 leaves / 64 `in` members, json-only-
  `exists`, `contains` on strings, bool `eq`/`ne` only, token spelling; `aggregate` ops and
  field types; `groupBy` bucket/width forms; grouped `orderBy` on `key`/`value` only;
  `limit` 1…1000. Actions: op, id where required, no reserved or undeclared `set` fields,
  reject-never-coerce literal types, no delete-by-`where`, writes target collections only.
  New finding kinds `bad_stage` and `unknown_collection`.
- **codegen / contract** treat local bindings as app-direct: no stub handler, no feed,
  listed under `appDirect` with `collection` / `op collection` as the address.
- **Tests:** `tests/test_local.py` (builders, lint, codegen/contract) and a pure-Python
  stage evaluator (`tests/local_eval.py`) that runs the app's shared conformance fixtures
  (`CAR-TERTests/Fixtures/local-query`, override with `CARTER_LOCAL_FIXTURES`; skipped when
  absent) — every stage must lint and evaluate to the fixture's verdict.
- `device_support_findings(layout, features)` (carter-5sn.1): a `warn` finding
  (`needs_newer_app`) for every control type the paired phone's app doesn't report in its
  `features`, saying whether the phone shows the control's `fallback` or an "Update CAR-TER"
  placeholder tile. Never an error and never auto-wraps a fallback (decision carter-4fb).
- **`requires` / `fallback` authoring and lint** (carter-0gj.27), matching the app's decoder
  (carter-5sn.2). Control docs may carry `since: "1.3"` frontmatter; the catalog exposes it.
  `validate_layout(layout, catalog, target_app=None)` warns `needs_newer_app` for a control
  newer than the target app (the layout's `requires.app`, else `target_app`, else
  `DEFAULT_TARGET_APP = "1.2.4"`) that has no fallback that app can draw. Warn-only; the kit
  never auto-wraps (decision carter-4fb). New `bad_fallback` warnings (not an object, no or
  unknown `type`, `id`/`position`/`span` set, a `group` in a canvas item, a chain past 4
  hops) and `bad_requires` warnings (not an object, unknown keys, `app` not a dotted version,
  `features` not an array). `fallback` is now a shared control field.
- Builder: `fallback=` on every control (a type name, a dict or a `build.<type>(...)` spec;
  id/position/span dropped, the original's `label` copied), `Layout.requires(app=, features=)`,
  and `Layout(target_app=...)` / `Layout.validate(target_app=...)` (lint-only, never written).
- ControlDocs: `layout-config.md` "Requires and fallback" + `requires` field; `control-def.md`
  `fallback` field (hand-applied on the kit-ahead copy). No bundled control needs `since` yet.
- **Sectioned documents (carter-m7s.37).** `schemaVersion: 2` layouts keep facets in
  top-level `placements` / `styles` / `connectivity` sections keyed by control or group id.
  `carterkit.sections` mirrors the app's `LayoutSections` (sections win, unknown ids are
  dropped); `to_sectioned()` / `to_inline()` / `is_sectioned()` convert, and the validator,
  hub, codegen and contract fold sections before walking. New `bad_section` lint.
- **Palette tokens (carter-m7s.16).** `$name` colour refs resolve through the theme
  palette (`palette.resolve()`); `palette_literal`, `unknown_token` and `bad_palette` lint.
- **Landscape and regular-width placements (carter-m7s.24).** `landscape` / `regular`
  placement variants on controls and groups, plus `grid.reflow`, are linted like the base
  placement.
- **Conditions v2 (carter-c1n.18).** `visible` and the new shared `enabled` field take
  `all` / `any` / `not` trees over match leaves and `ref` leaves (`control`, `selected`),
  linted by `carterkit.conditions` exactly as the device decodes them (depth cap 16).
  Builder: `Condition & | ~` and `enabled=` on controls and groups.
- **Control `unit` field (carter-eqd).** A known unit name or symbol (values.md "Units")
  or a literal suffix is fine; a near-miss of a unit name warns `unit_typo`, a non-string
  `unit` is `bad_unit`.
- **Relative dates (carter-m7s.13).** `formatValue: "relative"` / `"relative:day"` on a
  label, with `placeholder`; a misspelled variant warns `bad_relative_format` and a relative
  format on a numeric control warns `relative_format_type`.
- **Per-type `defaultValue` (carter-7vs, carter-bfe).** An array/object seed is only
  valid on sparkline (numbers), list (row objects), logConsole and dataset controls; any
  other seed, or one over 4 KB encoded, warns `bad_default_value` (the app drops it on
  load). A saved array/object seed stays as written in the document.
- **Liveness (carter-avv).** Sync `staleAfter` and the layout-wide `liveness:
  {staleAfter}` default (app carter-bz2.2). `bad_stale_after` warns on a value that is not a
  number >= 0 (the app ignores it) or over 86400 s (the app clamps it); `bad_liveness` warns
  on a non-object block.
- **Agent pager (carter-n4x.2, carter-n4x.3).** `carterkit.pager`: an AgentPager daemon
  that pushes Approve/Deny notifications for Claude Code permission prompts to the phone and
  fails closed (timeout, restart or a missing daemon never allows). `carterkit pager
  install|uninstall|run` installs the stdlib hook (PermissionRequest, 90 s), merges
  `settings.json` idempotently (with a backup and `--dry-run`) and writes the Agents layout.
- **Shared golden corpora with the app.** `tests/fixtures/schema-corpus` (schema-v1/v2 +
  schema-gate, carter-m7s.8) validates and round-trips inline<->sectioned; the container
  namespace parity test covers panels, canvas, longPressGroup and dynamic tabs
  (carter-m7s.39).

- **Contract reservations (carter-5q1y).** `asset://` URLs are reserved: a `reserved_scheme`
  warning, no longer a `bad_url` error (no app resolves them yet; the image shows its
  placeholder). A `data:image` URL over the soft budget (`SOFT_DATA_IMAGE`, 64 KB unless the
  contract Limits table names `softDataImageBytes`) warns `inline_blob`; the 512 KB hard cap
  is still an error. `requires.features` entries parse like the app (`parse_feature`,
  `name@N`); `unknown_feature` warns on a name no app speaks or a version above it
  (`known_features()` reads `carterkit/app_features.json`, the app's reported feature set
  vendored as data by `scripts/sync-app-features.py`, never hand-edited). Shared accept
  fixtures: asset-scheme-url, data-image-soft-budget, requires-feature-version.
- **Default target app** is one constant, `validate.DEFAULT_TARGET_APP = "1.2.4"`: the
  newest App Store version. It moves to 1.2.5 once 1.2.5 is live, with a note here.

### Changed

- **Nesting limit matches the app (carter-m7s.7).** `validate.MAX_DEPTH` is now 8 — the
  app's single `LayoutLimits.maxNestingDepth`, shared by its sanitizer and renderer —
  and counts the groups/containers enclosing a control (tab children are 0). Layouts
  nested 9-16 deep used to lint clean yet rendered "Nested too deeply" on the phone.
- **Stable tab ids.** `LayoutBuffer.add_tab`, `LayoutBuffer.blank` and `Layout.tab`
  emit `id` (a slug of the title, unique among tabs) so renaming a tab keeps the app's
  selection and deep links. The validator reports an empty or duplicate tab `id`.
- **Every validator cap comes from the contract (carter-hsh).** The device caps from
  0.13.0 (tabs, grid columns/rows, position/span, timer floors, data:image size) are
  read from the `document-contract.md` Limits table, which gains `minSendRateSeconds`
  (0.02) and `minPublisherIntervalSeconds` (0.05). A string over 4096 bytes is a
  `long_string` error even when it also reads as a base64 blob, and an oversized
  data:image `url` is an `inline_blob` error.
- **`dead_action` covers every action carrier (carter-akc).** `boxAction`, `arcAction`,
  `cellAction`, `itemAction`, `taskAction` and `sliceAction` get the same wire lint as
  `action` / `datumAction` / `nodeAction` (`validate.SECONDARY_ACTION_KEYS`). When the
  payload already carries `msg_type`, the remedy is `event: "broadcast_request"`.
- **Nesting counts every container level (carter-7np).** Container panels, a
  longPressGroup and canvas items each count one level toward `MAX_DEPTH`, like the app's
  sanitizer.
- **ControlDocs re-vendored from app master (1.3).** Picks up the local store
  (`local-store.md`; `sources` / `sync` / `actions` / `index` carry the `local` method),
  wire-valid action examples (carter-2nl) and sync listeners (carter-79s: `event:
  "broadcast"` + `filter`, `route_msg_noreply` + `target_name`), list row taps (carter-qii,
  `list.action` with `{{value}}` = row id), sensors, buttons, `values.md` and the
  defaultValue / icon / controlHeight frontmatter backfill (carter-pku). Vendored
  byte-for-byte from app master 281fb51a (carter-io5).

- **One id namespace for hosted children (carter-1o0).** `validate_layout` claims the ids
  of container `panels[].children` and `longPressGroup.children` (document order, groups
  and nested hosts included; the panel/popup objects' own ids stay local), like the app's
  sanitizer, so a clash there is `duplicate_id`. `validate.identity_ids(layout)` is the
  layout's own id set; `lint_dynamic_traffic` checks decks against it. App 1.3 behaviour:
  the app now DROPS a dynamic deck or tab whose ids are empty, duplicated or collide with
  the layout's own ids, so the kit reports such a deck as a `duplicate_id` error
  and `Hub.fill` / the new `Hub.push_tab(event, tab)` log a warning (never raise: older
  apps still accept it) when a deck or dynamic tab has an empty, duplicate or
  layout-colliding id (`dynamic.fragment_id_findings`, carter-mmpe). `lint_dynamic_traffic`
  now checks observed dynamic-tab payloads the same way.

### Fixed

- `embedded_secret` no longer flags a `"<your-token>"`-style template placeholder; a real
  value still warns (carter-pby).
- `requires.features` accepts camelCase control types (`control.progressRing`); the
  feature grammar was lowercase-only (carter-5q1y).
- ControlDocs frontmatter is valid YAML again (carter-3825) and descriptions are never
  single-quoted (every loader strips only double quotes); `tests/test_controldocs_yaml.py`
  guards it.

## [0.13.1] — 2026-09-27

### Changed
- Allow **meshsocket 0.3.x** (`>=0.2.0,<0.4`): 0.3.0 drops over-deep inbound frames before parsing
  (carter-e4q), so hubs on the new kit get the crash fix; 0.13.0 still pinned `<0.3`.

## [0.13.0] — 2026-09-27

### Fixed
- **Timer floors match the app's sanitizer** (carter-ml2 / carter-n1u parity): carousel
  `autoAdvance: 0` and web `webRefreshInterval: 0` mean "off" and are no longer `bad_timer`
  errors; joystick `sendRate` floors at 0.02 s (documented 0.05/0.1 pass) and sensor
  `publishers[].interval` at 0.05 s. Other timers keep the 0.25 s floor.

### Changed
- **`validate_layout` now matches the device decoder** on the shared conformance fixtures
  (`CAR-TER/CAR-TERTests/Fixtures/layout-conformance`, run by `tests/test_conformance.py`).
  New errors for layouts the phone refuses or cannot decode: a tab missing
  `title`/`icon`/`grid`/`children`, a tab or group grid missing `columns`/`rows`, a
  non-integer `version`, more than 24 tabs (`too_many_tabs`), span outside 1..64 or
  position outside 0..256, a timer under 0.25 s (`bad_timer`), `minLines > maxLines`
  (`bad_range`), a non-ws/wss `connection.url`, and strings over 4096 UTF-8 bytes
  (`long_string`, was a warning counted in characters).
- `grid.rows` may go up to 512, as on the device (it was capped at 64).

### Added
- **`_cmd` dedupe that survives hub restarts.** `CarterClient` keeps a seen-set of
  command ids (`CommandDedupe`: LRU of 1024, 900 s TTL, above the app's 300 s outbox
  window). A duplicate `_cmd` (relay re-delivery, outbox drain, replay after a restart)
  never re-runs the `on_broadcast` handler; with acks on, the first run's
  `command_ack {cmd_id, to, ok}` is re-sent to `_from`. A duplicate that arrives while
  the first run is still awaiting is dropped without an ack. With acks on, only handled
  (`True`) or raised runs are recorded, so an unhandled command stays free for another
  hub; with acks off every dispatched `_cmd` is recorded.
- The seen-set persists as 0600 JSON (atomic replace) at
  `<dir>/.<credential>.cmd-seen.json` beside `credential_path`, or at the new
  `cmd_dedupe_path=` (also on `Hub`). Token-only hubs without either are memory-only;
  an unreadable or unwritable file logs once and falls back to memory-only.

## [0.12.0] — 2026-09-23

Security hardening from the 2026-09-22 audit, plus the Ambient Surfaces v2 work that
was staged as 0.11.0 and never published (folded in below).

### Security
- **E2EE `open()` is a validated parser.** Any malformed envelope — a negative, float,
  string or ≥2^64 counter, a salt that is not 16 bytes, a ciphertext shorter than the
  tag, loose base64, a missing field, a bad tag — raises one `ValueError`. Derived keys
  are cached per salt (bounded LRU of 256) so HKDF no longer runs per frame.
- **Replay and freshness inside the frozen v2 envelope.** `seal()` stamps `_ts` (unix
  ms), `_ch` (channel) and `_from` (sender) into the plaintext; `open()` rejects a
  duplicate `(salt, counter)` (high-water mark + 64-frame reorder window, LRU of 256
  salts), a `_ts` more than ±120 s from local time, and a `_ch` for another channel.
  The wire bytes are unchanged and old receivers ignore the extra keys. `_ts`/`_ch`
  are consumed on open; `_from` is kept for handlers, and `CarterClient` overwrites it
  with the relay-stamped sender when one is present. `seal(..., stamp=False)` seals a
  payload verbatim (test vectors; notification `enc` content uses it).
- **32-byte keys only.** `E2EESession`, `CarterClient(e2ee_key=)`, `Connection` (layout
  `e2eeKey`, QR/credential `k`) and `bind.connection()` reject keys that are not
  strict base64 of exactly 32 bytes.
- **Fail-closed receive path.** `CarterClient._open` never raises into a handler: an
  undecryptable envelope is dropped and counted (`client.dropped`). A plaintext frame
  in an E2EE session is dropped by default (`strict_e2ee=True`); `strict_e2ee=False`
  passes it through with one warning per `msg_type` as a debugging aid only. Relay
  control frames (`welcome`, `node_status`, `roster`, …) are always allowed. No
  compatibility path: peers that do not seal every frame must be upgraded together.
- **Inbound backpressure.** Dispatch runs under `asyncio.Semaphore(32)`
  (`max_inflight=`) and a per-`msg_type` token bucket (`rate_per_type=20`, burst 2x);
  excess frames are dropped with a counter and a rate-limited warning.
- **`LocalRelay` is keyed and loopback by default.** `key=None` generates
  `secrets.token_urlsafe(24)` (read it back from `relay.key`; `Connection.parse(None)`
  does the same); `host` defaults to `127.0.0.1`. A keyless relay, or a keyless bind on
  a non-loopback host, requires `insecure=True`. `Hub(..., host=, insecure=)` passes
  through. `carterkit relay` gained `--key` (generated and printed once when omitted),
  `--lan` and `--insecure`; it refuses to run open without `--insecure`.
- **Validator URL must be https.** `device_refresh_http`, `CarterClient(validator_url=)`
  and `Connection` reject an `http://` validator unless the host is loopback and
  `allow_insecure_validator=True`; the refresh POST has a 10 s timeout.
- **`carterkit explore`** refuses foreign `Host` (421) and cross-site writes (403),
  requires a per-run token (`X-Explorer-Token` header / `?token=` on `/events`) on every
  POST, and redacts `connection.token`/`e2eeKey`, `sources.*.password` and auth-like
  headers from `/api/layout` and the generated stub. `/api/status.qr` no longer carries
  the relay key or room key; the full pairing payload is at `/api/pairing` (token
  required) for the page's copy button. POST bodies are capped at 1 MB.
- **`validate_layout` never raises.** New findings: `bad_span`, `bad_grid`,
  `bad_position` (non-integer geometry), `non_finite` (NaN/Infinity), `too_deep`
  (groups past 16 levels), `too_many_controls` (over 2000), `bad_url` (schemes outside
  https/http/mqtt/mqtts/ws/wss; http warns), `embedded_secret` (connection token/key,
  source passwords/auth headers) and `long_string` (> 4 KB). Cell enumeration is capped
  so a `span: [1500, 1500]` is reported, not built.
- **Generated servers are secure by default.** `carterkit gen` emits a hub keyed from
  `CARTER_RELAY_KEY` (or a fresh key), bound to `CARTER_RELAY_HOST` (default loopback),
  with `logging.basicConfig`, an exception-safe telemetry loop, typed value guards
  derived from each control's spec, and the pairing payload rendered as an ASCII QR
  instead of printed JSON.
- **Rotated refresh secrets are adopted and persisted.** When `/devices/sessions/refresh`
  returns a new refresh secret (`refreshToken`, or `refresh_token`, until the relay pins
  one), `CarterClient` switches to it in memory and, when the credential was loaded from a
  `device.json` path (`Connection.parse(path)` / `Hub(..., "device.json")`), rewrites that
  file atomically with mode 0600, changing only `refresh`. An inline credential logs a
  warning that the new secret cannot be persisted. Needed before the relay's
  `REFRESH_ROTATE=true`.
- **`Layout.save` writes 0600.**
- **Packaging:** `meshsocket>=0.2.0,<0.3`, `cryptography>=42,<50`; `MANIFEST.in`
  excludes `tests/`; the publish workflow pins actions by SHA, runs the test suite
  first, checks the tag against `pyproject.toml`, and publishes from the protected
  `pypi` environment.

### Changed
- `E2EESession.seal()` output for a given plaintext differs from 0.11 because of the
  stamped fields; the construction itself (HKDF labels, nonce, cipher) is unchanged
  and the frozen test vectors still hold with `stamp=False`.
- `Connection.parse(None).key` is a fresh random key instead of `""`; `qr_json()` and
  `layout_block()` therefore carry a `token` for local relays.
- `Connection.app_url()` returns `ws://127.0.0.1:<port>` for a loopback-bound embedded
  relay instead of the LAN ip a phone could not reach anyway; `Hub`, `carterkit relay`
  and `carterkit explore` log/print a one-line hint that `host="0.0.0.0"` / `--lan` is
  needed for a phone on the LAN. `carterkit explore --lan` added.
- `Hub(strict_e2ee=, max_inflight=, rate_per_type=)` pass through to `CarterClient`.
- The explorer's `/api/status.qr` is the pairing JSON minus `token`/`k`.
- Docs (README, `relay.py`, `client.py`) now state what the code guarantees: room mode
  does not authenticate senders; plaintext in an E2EE session is dropped; the
  explorer's redaction covers layout and status, not the QR.
- **Requires `meshsocket>=0.2.0`** (identify-after-auth closes, identity validation,
  fail-closed server defaults).

### Ambient Surfaces v2 (staged as 0.11.0, unpublished)

The layout reaches iOS *outside* the app as widgets, a Dynamic Island, a lock-screen
banner and Control Center buttons — and one call keeps all of them live.

### Added
- **`hub.surfaces.publish(...)`** — ONE request (`POST /surfaces/publish`) that
  merges this layout's values into the relay's retained state and pokes every
  surface: widget push tokens, Control Center control tokens and the registered
  Live Activities. Values are keyed by control handle or id, `controls=` mirrors
  Control Center tile state, and `activity=True` lets the relay synthesize the
  content state from the merged values (`"end"` finishes the session, a dict says
  exactly what to send). Publishing at telemetry rate is safe: inside the relay's
  floors the state still merges and the surface is reported `suppressed`.
- **`hub.surfaces.state()`** — what a widget pulls when iOS wakes it
  (`GET /surfaces/state/<layoutId>`), or `None` before the first publish.
- **`hub.surfaces.register_token()` / `.deregister_token()`** — register a widget
  or Control Center push token for the layout, for provisioning and tests.
- **`carterkit.ambient.surfaces_*`** — the stdlib-only request builders behind
  those: `surfaces_register_token`, `surfaces_deregister_token`,
  `surfaces_get_state` (404 → `None`), `surfaces_put_state` (merge without
  spending a push) and `surfaces_publish`. They validate what the relay would
  otherwise reject in silence: scalars only, layout ids ≤ 128 bytes and free of
  the `#`/`|` the relay's storage keys are delimited by, an 8 KB body, and the
  five documented `activity` keys (`contentState`, `staleSeconds`, `priority`,
  `relevanceScore`, `event`).
- **`carterkit.glance`** — builders for the v2 `glance` block, exported at the top
  level: `tile`, `scene`, `widget`, `island`, `live`, `state`, and the Control
  Center set `cc_toggle` / `cc_button` / `cc_cycle` / `cc_step` / `cc_set`. Every
  `control=` takes a `Layout` control handle as well as an id, and the kind's
  required fields are checked at build time — a `cycle` with one state or a `step`
  with nothing to step raises here instead of rendering as a dead button.
- **`Layout.glance(...)` takes the v2 fields** — `controls` entries of kind
  `toggle`/`button`/`cycle`/`step`/`set` (with `on`/`off` styling, `valueControl`,
  `valueLabel`, `states`, `delta`, `value`), plus `live`, `widgets`, `island` and
  `lock_screen`. The v1 signature is unchanged and v1 layouts emit exactly what
  they did before. Control handles are resolved to ids anywhere in the block,
  including inside hand-written dicts.
- **`validate_layout` lints the v2 block** — `bad_glance` for a tile, control,
  `valueControl`, hero or slot naming a control that isn't in the layout;
  `bad_glance_tile` for an unknown tile kind; `bad_glance_control` (error) for a
  `step`/`cycle`/`set` with no `control`, a `cycle` with fewer than two states, or
  a non-numeric `delta`; `bad_glance_family`, `bad_glance_live`,
  `bad_glance_island` (a single-tile island region handed a scene) and
  `bad_glance_span` (a tile or row wider than its scene).
- **ControlDocs**: the new `glance.md` — the full surface reference, from what iOS
  allows per surface to the tile table and the liveness tiers — and the
  `layout-config.md` that points at it. `carterkit.doc("glance")` resolves it.

## [0.10.0]

### Added
- **`Layout.batch_publishers()`** — emits the top-level `batchPublishers: true`: the
  phone sends one `sensor_batch` frame per tick of its fastest publisher interval,
  each sensor riding the ticks where its own interval is due. `CarterClient`
  unbatches transparently (`on_broadcast` / Hub handlers see plain `sensor`
  frames); `validate_layout` checks the flag is a bare bool and notes when there is
  no `publishers` block. Docs re-vendored (publishers, layout-config, sources).
- **`Layout.keep_awake()`** — emits the new top-level `keepAwake: true`, asking the
  app to suppress the iOS auto screen lock while the layout is on screen (a
  request the user can veto in Permissions → Data Pipe). `validate_layout` warns
  when the field isn't a bare bool. Docs re-vendored (layout-config, publishers).

## [0.9.1]

### Added
- **`carterkit.ambient`** — the surfaces that reach a device when the app is not
  running: the Live Activity / Dynamic Island push pipeline
  (`live_activity_register` / `live_activity_deregister` / `live_activity_push`,
  with the `apple_date` / `content_state` / `activity_attributes` helpers and the
  wire constants they guard) and `mesh_broadcast`, the relay's HTTP bridge that
  carries a press with no socket held open. Stdlib-only, like `notify_http`.
  Includes the silent-push vs NSE-alert delivery-guarantee table — a silent
  refresh stops at force-quit; an alerting one always works.

### Fixed
- **`DEFAULT_VALIDATOR` pointed at the relay, not the validator.** The fallback
  used when a device credential carries no `validator` key was the WebSocket
  relay host (`connect.carterbeaudoin.net`), which serves no HTTP API — so a
  credential without an embedded validator could never refresh its token or send
  alerts. It is now the Connect+ validator base
  (`https://zzko0nn851.execute-api.us-east-1.amazonaws.com`), matching the app's
  Release config.
- **Ambient HTTP calls send an explicit User-Agent** — Cloudflare 403s urllib's
  default.
- **Re-vendored `map.md`**: object-array feeds, SF-symbol/puck markers, motion,
  recenter.

## [0.9.0]

Control docs for the live-data feature set: vendors the ControlDocs that let a
layout render real public-API data with no server (map markers/GeoJSON/globe,
label/image value→text/symbol/tint maps, list dot-path columns, bare-array
sparkline) and teaches `contract.py` about them. Also stops a single validator
HTTP 403 from being treated as permanent device revocation (3 consecutive 403s
now required), which silently killed a Connect+ hub's phone link.

## [0.8.0]

**Studio Mirror** — `carterkit explore` now mirrors the phone live, and can drive any
control on it, not just the wire-bound ones.

Previously a Studio Session pinned the phone to a blank layout and the explorer pulled
that blank layout, so both screens sat dead. The app now treats the studio connection as
authoritative (navigate anywhere; every layout registers on the studio socket) and
narrates what the user is doing; this release is the listening half.

### Added
- **Studio Mirror demux.** Broadcasts carrying `msg_type: "studio.event"` are demuxed
  out of the generic wire log into typed SSE events (`{kind: "studio", event, data}`)
  for the seven-event vocabulary: `hello`, `layout`, `layout-closed`, `tab`, `action`,
  `value`, `bye`. Full contract in the app repo's `carter-mcp/PROTOCOL.md`.
- **`Explorer.mirror`** — live device state (device, app version, layout, tabs, active
  tab, alive flag, last event), surfaced as `"mirror"` in `/api/status`.
- **Auto-follow.** A `layout` event re-pulls `get-current-layout`, so the rendered
  contract follows the phone wherever the user navigates.
- **`Explorer.prime_mirror`** — a late or restarted explorer derives the same facts from
  the routed pull (`get-current-layout` + `get-device-info` + the roster) instead of
  showing an empty panel. Inferred fields always yield to a real `studio.event`.
- **`Explorer.set_control_values`** and `POST /api/set` — the routed `set-control-state`
  verb (new in the app), which is the only wire path to a control with **no `sync`
  binding**. Returns the device's truthful `{ok, applied, skipped}`.
- **`carterkit.explore.extract_controls`** and `GET /api/controls` — the *device* view:
  every control in the layout, wired or not, with a typed input inferred per control
  kind. Triggers/Data-feeds remain the *wire contract* view.
- **Device Mirror + Controls panels** on the Layout Link page: device/layout/tab pills, a
  live `action`/`value` ticker whose control ids jump to the matching feed input, and a
  Controls column that drives any control by id.
- **`carterkit.contract.is_group`** — the group test, exported.

### Fixed
- **Nested controls vanished from a pulled layout.** The app's layout echo re-encodes its
  own model, and older builds emit group nodes with **no `type`** (the Swift
  `GroupDefinition` has no such field). Every walker keyed on `type == "group"`, so it
  stopped at the group: nested controls disappeared and the group itself leaked through
  as a `type: "?"` row (Feature Demo listed 24 controls instead of ~60). `is_group` now
  also accepts the implicit shape (children, no `type`), and it is used by
  `walk_with_location`, `extract_controls`, the dynamic-group detection in
  `extract_contract`, and `Hub`'s control index — that last one meant a nested control
  could appear in Data feeds while `hub.push()` couldn't find it.

No layout-JSON changes. The wire gains one broadcast vocabulary (`studio.event`) and one
routed verb (`set-control-state`), both additive.

## [0.7.1]

A real, scannable pairing QR — `carterkit explore`'s web page shows one now instead of
just the raw JSON.

### Added
- **`carterkit.qr`** — a compact, dependency-free QR Code encoder (ISO/IEC 18004, byte
  mode, ECC L/M, auto version, standard mask selection). Vendored so `explore` and the
  CLI never need a runtime dependency.
- **Layout Link's pairing card.** The "Scan with CAR-TER to pair" card renders an inline
  SVG QR (white-backed for a dark page) plus the payload text and a copy button, for
  local/self-hosted connections; hidden when there's nothing to pair (a production
  Connect+ device never shows one). Updates through the page's existing status flow.
- **`carterkit explore`'s terminal output** now prints a half-block ASCII QR above the
  pairing JSON, so the phone can scan straight from the terminal.

No layout-JSON or wire-format changes.

Full parity with the app — every layout it renders, the kit now authors and accepts.
Plus notifications that feel like they're from *your* layout (see below).

### Added — app parity
- **Re-vendored ControlDocs (62)** including the new `sources.md`; the catalog treats
  it as a system doc (informs validation, never a placeable control). 43 placeable
  controls, canvas + drag pack included.
- **Data sources (MQTT / HTTP).** Declare them with `Layout.source_mqtt(name, url, …)`
  / `source_http(name, base_url, …)`, and bind controls with `bind.mqtt(topic=…)` /
  `bind.mqtt_publish(topic=…)` / `bind.http(path=…, interval=…)` / `bind.http_request(…)`.
  The app speaks MQTT/HTTP directly — no server code — so these are surfaced as
  **app-direct** in the contract and never fake-served by a generated stub.
- **Device sensors.** `bind.sensor("heading")` / a `sensor="motion.roll"` kwarg on any
  control build a sensor sync; the validator knows the pipeline names.
- **Publishers** — `Layout.publisher(sensor, interval=…)` streams this device's sensors
  over the connection (`publishers` array; validated against known pipelines).
- **Alerts** — `Layout.alert(event=…, value_path=…, operator=…, value=…, title=…, body=…)`
  authors relay-watcher push rules (operator validated to eq/neq/gt/lt/gte/lte).
- **Glance / Live Activities** — `Layout.glance(hero=…, slots=[…], live_activity=True, …)`;
  hero/slot ids are validated against the layout's controls.
- **Poll groups, appearance, dynamic tabs** — `Layout.poll_group(...)`,
  `Layout.appearance(...)`, `Layout.dynamic_tab(event)`.

### Changed — validator now matches the app's real tolerance
- **Unknown enum values are warnings, not errors** — the app never rejects a layout for
  one (it renders the field's default); parameterized formats (`formatValue: "decimal:2"`)
  match on their base token.
- **Non-MeshSocket bindings.** `method: "mqtt"/"http"/"sensor"` sync/action are validated
  by their own shape (topic / path|url / sensor name) instead of demanding a relay `event`;
  a binding's `source:` must name a declared source, and a declared-but-unreferenced source
  warns.
- **`mode:"flow"` grids** skip 2-D bounds/overlap lint (the app stacks them).
- **Shared display fields** (`min`/`max`/`step`/`formatValue`/`controlHeight`/`hideValue`/
  `pulse`, and group `hideBackground`/`pulse`) are recognized, matching `ControlDefinition`.
- Light top-level validation for `sources`/`alerts`/`publishers`/`glance`/`state` shapes
  (never rejects the tolerant top-level keys the app ignores).
- **Parity acceptance test**: validates every bundled SampleLayout + published template with
  zero errors (skipped when the app repo isn't adjacent), plus a soft warning-inventory drift
  guard.

### Added
- **Layout Link (`carterkit explore`).** A layout is secretly an API — this
  serves it. `carterkit explore` starts a local web explorer that shows every
  **trigger** a layout's controls fire and every **data feed** they listen for,
  *type-defined*: token types (`{{value}}` resolves to the control's native
  type, refined by its config — a 0–255 slider shows `number 0–255`), typed
  push inputs per feed, a live wire log of every frame both directions, and a
  one-click typed `bridge.py` stub download. Zero-config flow: run it bare,
  scan the printed pairing JSON from the phone (Live Edit → scan), and the
  explorer pulls the phone's current layout over the mesh (`get-current-layout`
  / `get-layout`) the moment it joins — the layout you just built in the
  on-device editor becomes a browsable, pokeable API in one step. Works
  offline on a layout file too (`carterkit explore my-layout.json`). Stdlib
  only; the mesh connection retries in the background so a slow relay never
  blocks the page.
- **`carterkit.contract`** — `extract_contract(layout)`: the typed wire
  contract behind the explorer, importable on its own (agents: read this
  instead of reverse-engineering layout JSON). Redacts connection secrets, so
  a contract is safe to share.
- **`Hub.adopt_layout(layout)`** — adopt a layout after construction (e.g. one
  pulled off a paired device) and reindex controls.
- **Nested controls are first-class in `Hub`**: the control index now recurses
  through container pages (carousel/flipCard/accordion `panels`) and
  canvas-hosted items, so `hub.push`/`hub.on` resolve controls the on-device
  editor nested — matching the app's own sync collection.
- **Rich notifications (notify v2).** `notify_http` / `CarterClient.notify` /
  `Hub.notify` grew the personalization fields the relay + app now support:
  `subtitle`, `interruption` (`passive` / `active` / `time-sensitive`;
  `criticality=` accepted as an alias, `"critical"` rejected until Apple
  approval), `relevance` (0–1 stack ranking), `thread_id` (lock-screen
  grouping), `image=` (URL the device downloads and attaches), and
  `sender=` — a persona (`"Monroe"`, `("Monroe", avatar_url)`, or dict) that
  renders the push as a Communication Notification with the sender's name and
  circular avatar. `sound` stays a bundled-name/default/none (APNs cannot play
  remote sound URLs).
- **Action buttons with callbacks.** `notify(actions={"ack": ("Acknowledge",
  fn), …})` (≤4) puts buttons on the push; a tap comes back over the mesh as a
  flat `notif_action` broadcast and fires the per-send callback (dispatch keyed
  by an auto-minted `notifId`). `CarterClient.on_notif_action` /
  `Hub.on_notif_action` is the catch-all. Best-effort: taps arrive only while
  the app holds a live connection on the channel.
- **`Layout.notify(...)` — pushes scoped to the layout.** Sends through the
  layout's serving hub with `thread_id` defaulting to the layout name and
  `channel` to the layout's connection (so tapping the push opens that layout,
  and its notifications stack together).
- **E2EE notifications by default in rooms.** In a room (`e2ee_key` +
  `room=True`) `notify()` seals the content fields — title, body, subtitle,
  image URL, sender — into the `enc` envelope the app's push extension decrypts
  on-device; APNs/relay carry only a placeholder. Delivery hints
  (interruption/relevance/thread/sound/badge/channel/actions) ride in the
  clear. `encrypt=False` opts out; `encrypt=True` fails loudly without a room
  cipher. `CarterClient.notify` also now defaults `channel` to the client's
  mesh channel (tap-routing), and a persona defaults `thread_id` to the sender
  name so avatar and thread grouping agree.

## [0.6.0] — 2026-07-11

Author it, then drive it — the layout is now the whole contract.

### Fixed
- **`send=` sugar now produces actions that actually work.** It used to emit
  `{"event": "<your name>"}` — a frame type the relay silently drops (only the
  relay's own verbs are forwarded), so every sugar-authored button/slider did
  nothing over any relay. `send="cmd"` now compiles to `broadcast_request` with
  `payload.msg_type="cmd"` (default payload `{"value": "{{value}}"}`); wire verbs
  and relay service verbs (`ping`, `identify`) still pass through raw.
  `request=True` on a named command now raises with guidance — replies only ride
  `route_msg` (which needs a live `target_id`), so use the round-trip idiom
  (send= the command, listen= for the state broadcast the server answers with).
- `validate_layout` gained the **`dead_action`** lint (error) for any action-ish
  binding (`action`, `longPressAction`, `datumAction`, `snapshotAction`,
  `nodeAction`) whose `event` is not a verb the relay forwards or answers, plus
  shape checks (`route_msg` needs `target_id`; `route_msg_noreply` needs
  `target_name`; `mode:"request"` on a broadcast warns).
- `codegen` stubs no longer register handlers that can never fire, or emit
  telemetry that omits the sync `filter` keys — generated servers are built on
  `Hub` and derive every frame from the layout itself.
- `Layout(cols=…, rows=…)` now sets the **default grid for every tab**. Previously the
  layout-level `rows` was ignored and tabs fell back to a fixed 6-row grid, so a sized
  layout could fail auto-placement with a confusing "no free slot". Override per tab with
  `ui.tab("Name", rows=…)`. The declarative veneer inherits the same way: a `Tab` class
  without its own `cols=`/`rows=` uses the `Screen`'s grid.
- `LayoutBuffer.add_group(...)` now **normalizes nested children** — each child gets a
  unique `id` and an auto-placed `position` within the group's own grid (recursing into
  nested groups), instead of producing a group that immediately fails validation for
  missing `id`/`position`. Raises a clear error if the group grid has no room.

### Added
- **`Hub` / `Layout.serve()` — drive the layout you built, through its own
  bindings.** `ctrl.push(value)` derives the broadcast frame from the control's
  `sync` (filter + valuePath); `@ctrl.on` derives the demux from its `action`;
  `hub.fill(group, fragment)` replaces a dynamic group's children;
  `hub.wait_for_device()`, `hub.push_layout()` (routed apply-layout with a rendered
  echo), and `hub.qr_json()` complete the zero-config loop. Works cross-process off
  the saved JSON: `Hub("layout.json").push("temp", 21.5)`. The hub is control-state
  authority by default (late joiners receive the last pushed values).
- **`Connection.parse(...)` — one parser for every connection artifact**: `None`
  (embedded LocalRelay), a `ws://` URL + shared key, the app's *Add Device*
  credential (`{url,channel,token,role,refresh,did,k,validator}` — token
  self-refresh and room E2EE automatic), a layout `connection` block, or a whole
  layout. Emits `layout_block()` / `qr_json()` / `client_kwargs()`, and encodes the
  Connect+ policy: a device token is the hub's identity, never embedded in a layout.
- `bind.command(name, payload=)` — the compiled-command helper; `bind.WIRE_VERBS`;
  `bind.RELAY_SERVICE_VERBS`; `bind.connection(hub=)` names the serving hub inside
  the layout so both sides share one artifact.
- `CarterClient`: `can_route=` / `can_monitor=` capabilities and
  `broadcast_frame()` (verbatim payload, no forced msg_type).
- **`CarterClient.on_sync_request(cb)` / `Hub.on_sync_request(cb)`** — the app's
  `control_sync_request` (fired on layout load AND every reconnect) surfaced as a
  deterministic "a replica just joined / came back" callback, so dynamic-deck
  servers re-push exactly when needed instead of node-watching or blind periodic
  rebroadcasts. The frame's `dynamic` field lists the layout's dynamic slot
  events, so a server can re-fill only the requested decks. (Named to stay
  distinct from `LocalRelay.on_join`, which is relay-auth, not replica state.)
- **`CarterClient.enable_command_acks()`** — acknowledge `_cmd`-stamped command
  broadcasts (the app's opt-in ack'd commands, layout `state.acks: true`) with
  `command_ack {cmd_id, to, ok}`. Handled-gated: the broadcast handler must
  return `True` for a frame it actually handled — an unmatched command gets NO
  ack (the app times out + reverts, and another hub on the channel may be the
  one that answers); a raised exception acks `ok:false` and still propagates.
  `Hub` reports handled-ness from its demux automatically and auto-enables acks
  when the served layout's `state.acks` is true. `command_ack` joined the
  protocol-frame intercept, so hubs never see each other's acks as data.
- **`Layout.state(sync=, authority=, acks=, ack_timeout_ms=)`** — the layout
  `state` block as a first-class builder call (join/rehydrate signal + snapshot
  adoption + ack'd-command opt-in; `ackTimeoutMs` tunes the app's revert window,
  default 2000, for slow links).
- `bind.connection(mode=, e2ee_key=, can_broadcast=)` — author the Connect+ room
  connection shape (`mode: "room"` + `e2eeKey`, mirroring
  `Connection.layout_block`); `url=None` now omits the URL for room blocks where
  the app dials its own relay.
- Catalog now includes the `layout`-category placeables (`divider`, `spacer`) —
  they get typed builders and pass validation, closing the last "real control
  the local catalog rejects" gap (heatmap/carousel/accordion/radar landed with
  the ControlDocs re-sync). NOTE for release: ripples into the website
  `catalog.json` and the MCP drift fingerprint — rebuild via the docs-site flow.
- `Fragment` docs now state the stable-id contract: the app diffs dynamic
  children by id and preserves live values for ids it already has, so servers
  must keep injected ids stable across re-pushes.
- `CarterClient.connect()` now **pre-refreshes an expired device token**: a hub
  holding a refresh credential re-mints its short-lived relay token before
  dialing, so a service that sat stopped past the token's expiry self-heals on
  restart instead of retry-looping on "identify not admitted" forever (bit the
  deployed CarterLights hub on 2026-07-12). Transient validator errors fall
  through to the stored token; revocation raises `CarterDeviceRevoked`.

## [0.5.2] — 2026-06-30

Docs-only re-sync.

### Changed
- Re-vendored `index.md`: corrected the stale "28 control types" count to **27**
  (the catalog excludes the `divider`/`spacer` layout primitives). No API changes.

## [0.5.1] — 2026-06-30

Docs-only re-sync so the bundled catalog matches the published website catalog.

### Changed
- Re-vendored ControlDocs from the app repo (`label`, `log-console`, `text-input`),
  re-aligning carterkit's bundled control definitions with
  `carterbeaudoin.net/CAR-TER/catalog.json` (clears the `check_sources` drift
  warning). No API changes.

## [0.5.0] — 2026-06-24

Grid authoring now expresses the app's 2-D grid model. Backward compatible.

### Added
- `tab()`, `group()`, and `LayoutBuffer.add_tab()` accept **`mode`** (`"grid"` /
  `"flow"`) and **`row_height`**, emitted into the grid dict. The app renders a true
  2-D grid by default (controls span `row × col`); `mode="flow"` opts a tab/group
  into the legacy row-banded layout for forms and full-page content.

### Changed
- Re-vendored ControlDocs: new **grid-dimensions** doc (the grid model), `hideValue`
  on ring/gauge, and the `carterbeaudoin.net` domain fix.

## [0.4.0] — 2026-06-22

Reworked layout authoring around a flat builder with live handles, added a declarative
class veneer, and shipped a dynamic-group traffic lint. Fully backward compatible — the
old `.add(build.<control>(...), default_span=…)` fluent chain still works.

### Added
- **Flat builder with handles** (`Layout`). Controls are methods on the layout
  (`ui.gauge("cpu", …)`), ids are positional, and tabs/groups are context managers:

  ```python
  with Layout("Bench", cols=4, rows=4) as ui:
      ui.connect("ws://host:8765", channel="lab")
      with ui.tab("Main", icon="gauge"):
          cpu = ui.gauge("cpu", label="CPU", min=0, max=100, span=(2, 2),
                         listen="cpu", when={"msg_type": "metrics"})
          ui.status_light("warn", visible=cpu > 90)
          ui.button("refresh", label="Refresh", send="refresh", request=True)
  ui.save("bench.json")
  ```
- **Control handles** (`Control`). Every control method returns a handle usable as a
  binding target (`visible=cpu > 90` builds a real visibility condition) or to patch the
  control later (`cpu.update(max=200)`). Handle ops `<,<=,>,>=` and `.eq()`/`.neq()`
  build `Condition`s; `==`/`!=` keep normal Python semantics.
- **Binding sugar** folded into control kwargs: `listen=`/`when=`/`event=` build a `sync`;
  `send=`/`request=`/`payload=` build an `action`. Full `sync=[...]`/`action={...}` still
  accepted for advanced cases.
- **Dynamic groups, author-time**: `_GridScope` does sub-grid auto-placement, so controls
  can be generated *inside* a group in `for`/`if` loops (previously `LayoutBuffer` could
  not add children into a group at all).
- **`Fragment`** — a detached grid whose `.children` / `.payload(event)` is the broadcast
  body that fills a runtime `dynamic="event"` group.
- **Declarative-class veneer** (`carterkit.declare`): `Screen`, `Tab`, `Group`, `Connect`,
  `Ref`, and PascalCase control specs (`Gauge`, `Button`, `StatusLight`, …) generated from
  the catalog. id = attribute name; compiles to the same `Layout`/`LayoutBuffer`.
- **`lint_dynamic_traffic(layout, observed)`** (`carterkit.dynamic`): the dynamic-content
  counterpart to `live_data_lint` — flags `dynamic=` groups whose event never arrives,
  payloads missing a `children` array, off-grid/invalid injected children, and orphan
  children-bearing broadcasts. Also exposed as the `lint_dynamic_traffic` MCP tool.

### Changed
- `Layout` accepts `cols=` (alias of `columns=`) and is usable as a context manager.
- `Layout.group()` / `_GridScope.group()` accept an explicit `id=` (used by the
  declarative veneer to take the group id from its class/attribute name).
- New exports: `Layout`, `Fragment`, `Control`, `Condition`, `dynamic`,
  `lint_dynamic_traffic`.

## [0.3.1]

Previous release.
