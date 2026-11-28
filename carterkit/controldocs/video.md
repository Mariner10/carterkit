---
type: video
label: Video
icon: video
category: controls
since: "2.0.1"
defaultSpan: [4, 3]
addIntent: show
pickerCategory: Media
friendlyName: Live video
oneLiner: A live camera from your hub
aliases: [camera feed, webcam, live view, stream]
depth: complete
starterPreset: {"label": "Camera"}
io:
  - emits: none
  - receives: none
states:
  - state: connecting
    by: {"phase": "connecting"}
    says: Reaching the hub's camera, with a spinner until the picture arrives.
    shows: Connecting…
  - state: playing
    by: {"phase": "playing"}
    says: The hub's camera picture, live, with no text over it.
  - state: unavailable
    by: {"phase": "unavailable"}
    says: The hub has no such camera, or offers no video link.
    shows: Camera unavailable
  - state: networkBlocked
    by: {"phase": "blocked"}
    says: No direct path exists between this network and the hub, so the picture can't come through; it works on home Wi-Fi and most mobile networks. A tap tries again.
    shows: Can't connect from this network
  - state: noAnswer
    by: {"phase": "noAnswer"}
    says: The hub did not set the video up (it never answered, or answered with an error); a tap tries again.
    shows: Couldn't reach the camera
  - state: hubOffline
    by: {"phase": "hubOffline"}
    says: The hub is offline, so the control names it and waits for it to come back.
  - state: noHub
    by: {"phase": "noHub"}
    says: No hub is on the layout's channel yet, so there is no camera to play from; it says so instead of spinning.
    shows: No hub yet
  - state: severalHubs
    by: {"phase": "severalHubs"}
    says: More than one hub is on the channel and none is named, so it asks which; name one with the control's hub field.
    shows: Which hub?
fields:
  - name: label
    since: "2.0.1"
    edit: inline
    depth: surface
    title: Title
    type: string
    description: Header label
    summary: The name shown above the picture
    does: Shows this text above the video in the label font size (8-24 pt, default 12); with no label no header row appears.
  - name: source
    since: "2.0.1"
    chip: Camera
    edit: inline
    depth: surface
    title: Camera
    type: string
    description: The hub's camera id to show (its direct_hello video id)
    summary: Which of the hub's cameras this shows
    does: Names the hub camera to play, by the id the hub advertises. Left empty it shows the hub's first camera. While the phone connects it says Connecting; a camera that is off or unknown shows Camera unavailable.
  - name: hub
    since: "2.0.1"
    edit: part
    depth: hold
    title: Hub
    type: string
    description: The hub whose camera this shows (its target_name). Left empty, the layout's audio hub, else the only hub on the channel
    summary: Which hub the camera is on
    does: Names the hub to call for the picture. Left empty it uses the layout's audio hub, else the one hub on the channel; with several hubs and none named it asks Which hub?
  - name: fit
    since: "2.0.1"
    edit: part
    depth: hold
    title: Fit
    type: enum
    values: [{ value: fill, since: "2.0.1" }, { value: fit, since: "2.0.1" }]
    default: fill
    valueTitles: {"fill": "Fill", "fit": "Fit"}
    valueHelp: {"fill": "the picture covers the whole cell, cropping the edges", "fit": "the whole picture shows, with bars where the shapes differ"}
    description: "How the picture fills its cell: fill or fit"
    summary: Crop to fill, or show the whole picture
    does: Fill scales the picture to cover the cell and crops what overflows; fit keeps the whole picture visible with empty bars.
  - name: hideLabel
    since: "2.0.1"
    edit: part
    depth: hold
    title: Hide title
    type: bool
    default: false
    description: Hide the header label
    summary: Show the video without its title row
    does: On hides the title row above the video even when a label is set; off shows it.
themeFields:
  - use: cornerRadius
    summary: How round the card corners are
    does: Rounds the control's card corners from 0 to 30 pt (default 12).
  - use: controlPadding
    summary: The gap between card edge and picture
    does: Sets the space inside the card around the picture from 0 to 24 pt (default 8).
  - use: surfacePrimary
    does: Fills the card behind the video with this color, default a faint white wash.
  - use: secondaryColor
    summary: The color of the title
    does: Colors the label above the video, default a soft white.
  - use: borderColor
    summary: The card's outline color
    does: Draws the card's outline in this color, default a faint white.
  - use: borderWidth
    does: Sets the outline thickness from 0 to 5 pt (default 1).
  - use: labelFontSize
    does: Sets the label text size from 8 to 24 pt (default 12).
colorSlots:
  - slot: label
    default: secondaryColor
    since: "2.0.1"
    summary: The color of the title
    does: Colors the label above the video; until set it keeps the theme's secondary text color.
---

# Video

A live camera on the hub **(Pro)**, played over the direct link: a peer-to-peer connection from the phone to the hub, set up through the hub's connection. Video flows only while the control is on screen: a layout that is open but not shown gives the link back, and the link closes 30 seconds after the last video control leaves. The picture has no sound.

The feed comes from a carterkit hub: `hub.camera("door", "rtsp://…")`. `pip install carterkit` brings the `carter-direct` program the direct link needs; cameras that are not already H.264 also need `ffmpeg` on the hub machine. Video never travels through Connect+: it goes straight between the phone and the hub, or not at all.

## Type
`"video"`

## Relevant Fields
Inherits all [[shared-fields]]. Key fields:

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `label` | string | — | Header label |
| `source` | string | first camera | The hub's camera id |
| `hub` | string | the layout's audio hub, else the only hub | The hub whose camera this shows |
| `fit` | string | `"fill"` | `fill` crops to cover, `fit` shows the whole picture |
| `hideLabel` | bool | `false` | Hide the header label |

## States
- **Connecting…** while the link is being made.
- **Can't connect from this network** with the line "No direct path exists between this network and your hub. It works on home Wi-Fi and most mobile networks. Tap to try again." when no direct connection can be made. Nothing needs changing on your router: the control tries again by itself when the phone changes network (home Wi-Fi, another network) or on a tap, and the rest of the layout keeps working meanwhile.
- **Couldn't reach the camera** with the line "The hub didn't answer. Tap to try again." when the hub never answers the call or answers with an error.
- **Camera unavailable** when the hub has no direct link, the camera is unknown, or its status is not ok, idle or starting.
- The hub-offline notice when the hub is offline.
- **No hub yet** with the line "Video plays from a hub's camera." when no hub is on the layout's channel.
- **Which hub?** with the line "More than one hub is on this channel. Set this control's Hub to the one with the camera." when several hubs are on the channel and none is named: set the control's `hub`.

## Examples

### Front door
The live picture from the door camera fills the card, with Front door written at the top.
```json
{
  "type": "video",
  "id": "door",
  "position": [0, 0],
  "span": [4, 3],
  "label": "Front door",
  "source": "door"
}
```

### Whole picture, no title
The printer camera's whole picture fits inside the card, with bars at the edges where its shape differs, and no title.
```json
{
  "type": "video",
  "id": "printer",
  "position": [0, 0],
  "span": [4, 3],
  "source": "printer",
  "fit": "fit",
  "hideLabel": true
}
```

### A camera on a named hub
The shed's yard camera, from the hub called shed-pi, when more than one hub is on the channel.
```json
{
  "type": "video",
  "id": "shed",
  "position": [0, 0],
  "span": [4, 3],
  "label": "Shed",
  "hub": "shed-pi",
  "source": "yard"
}
```

### Default camera, tinted card
The hub's own camera plays on a deep blue card with rounded corners, under the title Hub camera.
```json
{
  "type": "video",
  "id": "cam",
  "position": [0, 0],
  "span": [4, 3],
  "label": "Hub camera",
  "backgroundColor": "#1E3A8A",
  "backgroundCornerRadius": 20
}
```

## Related
- [[shared-fields]] — Base fields
- [[web-view]] — A web page inside the layout
