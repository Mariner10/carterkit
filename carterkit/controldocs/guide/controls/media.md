---
id: media
title: Media
answers: ["how do I show a picture", "how do I show a map", "how do I show a live camera", "how do I scan a barcode or QR code", "how do I show a web page", "how do I choose where the sound plays", "how do I show a 3D model", "image or symbol", "camera or video"]
words: [control, card, value, accent, span, hub]
see: [start, words, grid-and-sizes, groups, colour-map, data, readouts, buttons, layout]
---
# Media

Media controls bring something from outside the layout onto the grid: a picture, a place, a live camera, a web page, a
3D model, an output picker. Most are big, so one or two per tab is enough, and most need a hub or a network to have
anything to show.

## Use it for

- A picture, an icon that follows a state, or album art: `image`.
- Places on a map, a route, something that moves: `map`.
- A live camera on the hub (a front door, a printer): `video`.
- Scanning a barcode or QR code, reading printed text, or taking a photo with the phone: `camera`.
- A web page inside the app (a status page, a kiosk dashboard): `webView`.
- Where the sound plays (a HomePod, an Apple TV, a speaker): `airplay`.
- A model or a scan that turns with live data (an IMU, a printer, a LiDAR sweep): `model3d`.

## Pick something else when

- **An icon that animates** (rain, a fan). That is a `symbol` (see [[readouts]]); an `image` only swaps a symbol for
  another.
- **A code that others scan from your screen.** That is a `qrCode` (see [[readouts]]); `camera` is the scanner.
- **A chart of places or a heatmap.** Use a chart (see [[charts]]); a `map` is for coordinates.
- **A button that starts playing.** Use a `button`; `airplay` only picks the output (see [[buttons]]).
- **Several pictures to swipe.** Put them on carousel pages (see [[layout]]).

## How it works

<!-- generated:members:Media -->
| Control | Type | What it is | Default span | Colours | Sends / shows |
|---|---|---|---|---|---|
| AirPlay (since 2.0.1) | `airplay` | Pick where the sound plays | 1 × 1 | icon, active | sends nothing; shows nothing |
| AR Position (since 2.0.2) | `arPosition` | Sends where this phone is in your home to your hub | 4 × 2 | label | sends nothing; shows nothing |
| Camera | `camera` | Scan a barcode or QR code | 3 × 4 | icon, text, label | sends value (string); shows nothing |
| Image | `image` | A photo or an icon | 2 × 2 | symbol | sends nothing; shows value (string) |
| Map | `map` | A place on a map | 4 × 4 | main, route | sends nothing; shows pins (json) |
| 3D Model (since 2.0.1) | `model3d` | A model or scan that turns with live data | 4 × 4 | model, arrow | sends nothing; shows pose (json) |
| Video (since 2.0.1) | `video` | A live camera from your hub | 4 × 3 | label | sends nothing; shows nothing |
| Web View | `webView` | A web page inside your app | 4 × 4 | label | sends nothing; shows value (string) |
<!-- /generated:members:Media -->

### Image, camera, video or web view

| Control | What it is | Needs | Size |
|---|---|---|---|
| `image` | a still picture, or a symbol picked by a value | nothing (a URL if it is a photo) | 2 × 2 |
| `camera` | the phone's own camera: a scanner and a still shutter, not a stream | a tap to start; Pro | 3 × 4 |
| `video` | a live picture from a camera on the hub | a hub with a direct link | 3 × 4 or 4 × 3 |
| `webView` | a page from a URL, with scroll and refresh | a network | 4 × 4 |

The `camera` never starts on its own: it shows "Tap to Start", then a viewfinder with a LIVE chip. It sends what it
scans (`{{value}}`, `{{kind}}`) through its `action`. The `video` plays what a camera on the hub sees, only while it is
on screen. If you want the hub's picture, use `video`; if you want to read a code with the phone, use `camera`.

### Image: a photo or a symbol

An `image` shows `systemName` (an SF Symbol) at rest, or a picture from `url`. A synced value can change it:
`iconMap` turns a code or state into a symbol, `valueMap` into a picture address, `colorMap` into a colour. Use it for
a device state ("printing" shows a filled printer), a weather code, album art from a feed.

### Map

A `map` shows `markers` and `paths` from its value (or GeoJSON, where positions are `[longitude, latitude]`). The camera
frames everything it is given. A marker can ripple to say "look here". Set `mapInteractive` to false for a map that is a
picture, and `mapStyle` to `satellite`, `hybrid` or `globe`.

### AirPlay and the 3D model

`airplay` is Apple's route picker in the layout's colours: tap it, the system sheet opens. It has no action and no
value; it sits beside the play controls. `model3d` holds a model file (`model`) and a pose in its value: send a
quaternion `q` or `euler` angles and it turns, add `vectors` for arrows or `points` for a scan. It is for live
objects, not decoration.

## Works with

- An `airplay` picker beside play, pause and skip buttons in a now-playing group (see [[buttons]]).
- An `image` of album art above a `label` with the title and a `subtitle` with the artist.
- A `map` with a `list` of the places it marks, or a `label` with the distance.
- A `video` over a row of buttons that act on what it shows (open the door, light on).
- A `camera` and a `list` or `logConsole` that shows each code it sent.
- An `image` with an `iconMap`, in a group with a `statusLight` that says the same state in colour.
- A `model3d` with a `label` or `gauge` for the angle it shows.
- A `webView` on its own tab: it takes the whole screen well and little else.

## Where its colours show

- `image`: the `symbol` colour slot tints a symbol; a photo is untouched. `colorMap` tints by state.
- `map`: `main` is the marker colour (a marker's own `color` wins), `route` is the path line. Marker colours can be
  information (a stalled vehicle in amber).
- `camera`: `icon`, `text` and `label` colour the viewfinder's controls and caption.
- `video` and `webView`: the `label` colour slot colours the title; the picture is not recoloured.
- `airplay`: `icon` while the sound plays on the phone, `active` while it plays to another device (the accent by default).
- `model3d`: `model` colours the model (a USDZ or a coloured PLY keeps its own colours), `arrow` the vectors.

See [[colour-map]] for the whole cascade.

## Sizes that work

- `image`: 2 × 2 for a symbol or a thumbnail; the symbol fills its cell, so the span alone sets how big it reads. Album
  art is 3 × 2 or larger.
- `map`: 4 rows by 4 columns; 3 rows is the least that shows a route.
- `video`: 3 rows by 4 columns for a wide picture, or the default 4 × 3.
- `camera`: 3 rows by 4 columns, so the viewfinder and shutter fit.
- `webView`: 4 × 4 or a whole tab.
- `airplay`: 1 × 1 (an icon), or 1 × 2 under a now-playing card.
- `model3d`: 4 × 4; a smaller cell makes the model tiny.

## Examples

### A ride map

A map that frames a route with a start, a rider and a destination, and a ripple on the rider.

```json
{"type": "map", "id": "md-ride", "position": [0, 0], "span": [4, 4], "label": "Today's ride", "mapStyle": "standard",
 "mapConfig": {"markerStyle": "dot", "recenter": "initial"},
 "defaultValue": {"markers": [
   {"coordinate": [45.5122, -122.6587], "label": "Home", "size": 12},
   {"coordinate": [45.5269, -122.6811], "label": "You", "size": 18, "ripple": {"period": 1.6, "radius": 36}},
   {"coordinate": [45.5418, -122.693], "label": "Studio", "size": 14}],
  "paths": [{"points": [[45.5122, -122.6587], [45.516, -122.6641], [45.5231, -122.6765], [45.5269, -122.6811], [45.5418, -122.693]]}]}}
```

Looks like: a street map framed on three labelled dots joined by a line, the middle dot pulsing with a ring.

### Now playing: art and an output picker

Album art from a feed with a symbol until the first picture arrives, and the AirPlay picker under it.

```json
[
 {"type": "image", "id": "md-art", "position": [0, 0], "span": [3, 2], "systemName": "music.note.list", "style": "rounded",
  "imageCornerRadius": 12, "hideBackground": true,
  "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "player_state"}, "valuePath": "artwork_url"}]},
 {"type": "label", "id": "md-title", "position": [0, 2], "span": [2, 2], "text": "Nothing playing", "subtitle": "Open a playlist to start", "style": "headline"},
 {"type": "airplay", "id": "md-route", "position": [3, 0], "span": [1, 1], "label": "Speakers"}
]
```

Looks like: a rounded music symbol on the left, a title with a quieter line beside it, and the speaker icon below.

### A code scanner

A camera that reads barcodes and QR codes and sends each one to the hub.

```json
{"type": "camera", "id": "md-scan", "position": [0, 0], "span": [3, 4], "label": "Scan a parcel", "scan": ["barcode"],
 "symbologies": ["qr", "ean13", "code128"], "debounce": 5,
 "action": {"method": "meshsocket", "mode": "broadcast", "event": "broadcast_request", "payload": {"msg_type": "parcel_scan", "code": "{{value}}", "kind": "{{kind}}"}}}
```

Looks like: a card titled Scan a parcel with a "Tap to Start" panel; after a tap, a live viewfinder with a LIVE chip and
a torch button.

## Mistakes models make

- **A `video` for the phone's own camera.** `video` plays a hub camera over a direct link; use `camera` to scan or take
  a photo.
- **A `camera` as a live feed.** It is a scanner and a still shutter. Nobody sees a stream.
- **A `map` with no `defaultValue`.** It is empty until data arrives. Seed a few markers.
- **A `[latitude, longitude]` pair in GeoJSON.** GeoJSON positions are `[longitude, latitude]`, the reverse of the
  native payload; the app flips them for you, so don't flip them first.
- **A photo `url` that needs a login.** It never loads. Use a public address or a feed from the hub.
- **A `webView` squeezed to 2 rows.** A page needs 4 rows to be usable; give it a tab.
- **An `airplay` given an action or a size like a button.** It has no action and no value: it is Apple's picker as an
  icon in the layout's colours. Give it 1 × 1 and put play and pause on buttons.

## Field depth

- [[airplay]]: `tint`, `activeTint` and what the system sheet does.
- [[camera]]: scanning, symbologies, snapshots, the privacy model and tokens.
- [[image]]: symbols, URLs, value maps and precedence.
- [[map]]: native and GeoJSON payloads, `mapConfig`, markers, motion and camera.
- [[model3d]]: files, the pose and vector data, point clouds and sensors.
- [[video]]: `source`, `fit` and the link states.
- [[web-view]]: `url`, interaction, scrolling and refresh.

## Through the connector

On the connector a model writes a spec for `build_layout`. A `map` part makes a map; an image, camera, video, web view, AirPlay picker or 3D model comes from a part with `control`. Any control can come from a spec part: give the part a `kind` and add `control` (the control's `type`, or a description such as "radial dial") and `options` (its documented fields), for example `{kind:'readout', label:'Battery health', control:'keyValue', options:{...}}`; the builder checks the options against the control doc. Change a control later with `change_layout` `{op:'set', id:'<id>', field:'<field>', value:...}`. `{op:'add_part', ...}` adds only a kind's default control, so add other controls through the spec.
