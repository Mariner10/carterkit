---
id: play-media
title: Play media
answers: ["how do I make a music player layout", "how do I show album covers to swipe", "how do I show a seek bar", "how do I choose where the sound plays", "how do I make play and pause one button", "how do I make a volume slider", "how do I list a library as cards", "how do I control several rooms"]
words: [layout, tab, control, group, card, panel, row template, hub, value, accent]
see: [media, buttons, inputs, layout, containers, data, states, themes, colour-map, beyond-the-app]
tour: listening-room
---
# Play media

A media layout is a remote for something that plays: music, a podcast, a film, speakers in several rooms. It is for
someone on a sofa who wants it to feel like handling records, not reading a database. The look is part of the job, so
the covers carry the colour and everything you touch shares one accent.

## In short

- Three tabs: what is playing (covers, position, transport, volume), the library as cards, and each room's own controls.
- One large control on the first tab: a carousel of covers in its coverflow look.
- A thin position slider, a row of four equal transport controls with one filled play button, and a wide volume slider.
- Cards for the library, a group per room inside an accordion.
- A warm dark look with one accent; the only other colour is the albums' own.

<!-- generated:checklist -->
**Before you answer, check these.** They are the mistakes models still make with this guide (paths are inside
the guide folder):

- **Opens:** the top of the layout has `name`, `"version": 1` and `tabs`; without them the app won't open it.
- **Row first:** `position` is `[row, col]` and `span` is `[rows, cols]`, the opposite of x, y. A control in the
  right half of the third row is `"position": [2, 2], "span": [1, 2]`.
- **Inside the grid:** col + span cols is at most the grid's columns: 4 on a tab, the group's own `grid.columns`
  inside a group. Nothing starts below the last row.
- **Rows:** on every tab, add up the spans down each column: 10 rows at most on iPhone.
- **Labelled inputs:** with a label, a `toggle` (switch look), `stepper`, `picker`, `statusLight`, compact
  `datePicker`, `segmentedControl` or flat `slider` spans 2 rows: the label sits above it.
- **Before data:** every list, chart, log, map and stat tile has a `defaultValue` (shapes that work: "Seeds that
  work" in `compose/data.md`).
- **Restyle:** keep every tab, `position` and `span` as they are; a restyle changes `theme` and `appearance`, not the
  grid.
- **Labels:** every control has a `label` (set `hideLabel` when the options already say it all).
- **One accent:** set `theme.accentColor` once and leave `tint` off. A control may take a status colour that
  means something (a red Stop, an amber Hold, a green Go), or its item's own colour noted in `extensions`
  (`look/house-rules.md`); never two ordinary accents.
<!-- /generated:checklist -->

## How it works

### Tab plan

- **Playing.** The record playing and what to do about it: swipe the shelf, scrub, skip, choose speakers, set volume.
  A line of chips at the foot says what the hub is sending.
- **Library.** Every record as a card, grouped by how recently it was played, with search. A tap plays it.
- **Rooms.** One section per room, each with a switch and a volume, one open at a time. Two controls at the bottom
  cover every room at once.

### Controls that fit

- Pages to swipe through: a carousel in its coverflow look ([[layout]]).
- A position that you drag: a slider in its scrubber look, sending only on release ([[inputs]]).
- Play, pause, previous, next: buttons, with an `iconMap` that follows the hub's state ([[buttons]]).
- Where the sound goes: the airplay control ([[media]]).
- Volume: a plain slider with speaker icons ([[inputs]]).
- A library of records: a card list with a row template, grouped, with search ([[layout]]).
- Rooms with the same two controls each: an accordion of panels ([[layout]]).
- What the hub is sending: key value chips ([[readouts]]).

### Key arrangements

The transport: four controls in a row, one per column, with play the only filled one:

```json
[
  {"type": "button", "id": "lr-prev", "position": [6, 0], "span": [1, 1], "label": "Previous",
   "icon": "backward.fill", "style": "icon-only"},
  {"type": "button", "id": "lr-play", "position": [6, 1], "span": [1, 1], "label": "Pause",
   "icon": "pause.fill", "style": "filled", "hideLabel": true,
   "iconMap": {"playing": "pause.fill", "paused": "play.fill"}},
  {"type": "button", "id": "lr-next", "position": [6, 2], "span": [1, 1], "label": "Next",
   "icon": "forward.fill", "style": "icon-only"},
  {"type": "airplay", "id": "lr-out", "position": [6, 3], "span": [1, 1], "label": "Play on"}
]
```

Looks like: a single row of four, with the accent-coloured play button between two quiet skip symbols and the speaker
picker at the end.

A thin position line above a wide volume slider:

```json
[
  {"type": "slider", "id": "lr-seek", "position": [5, 0], "span": [1, 4], "label": "Position", "hideLabel": true,
   "style": "scrubber", "min": 0, "max": 337, "step": 1, "formatValue": "time", "continuous": false,
   "defaultValue": 141},
  {"type": "slider", "id": "lr-vol", "position": [7, 0], "span": [1, 4], "label": "Volume", "hideLabel": true,
   "min": 0, "max": 1, "step": 0.01, "minIcon": "speaker.fill", "maxIcon": "speaker.wave.3.fill",
   "formatValue": "percent", "defaultValue": 0.42}
]
```

Looks like: a thin line with minutes and seconds that only sends when you let go, and a thicker volume slider with
a small speaker at each end.

### A tour of Listening Room

<!-- generated:tour:listening-room:0 -->
Bare file: `docs/samples-draft/listening-room.json`, tab 1 of 3 (Playing); the tour leaves out wiring (`sync`, `action`) and iPad placements. The layout's own note: Cellar-candlelight pack, pinned to dark: wine-black page, Didot type, candle gold as the one accent for everything you touch. The albums' own colours are the only other colour. Tabs: playing, library, rooms.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
  "title": "Playing",
  "icon": "music.note",
  "grid": {"columns": 4, "rows": 10},
  "children": [
    {
      // The record playing: its title and artist as a headline, filled from the hub, so it is read before anything is touched.
      "type": "label",
      "id": "lr-now",
      "position": [0, 0],
      "span": [1, 4],
      "text": "Harbour at Dusk",
      "subtitle": "Lena Okafor · Slow Harbour",
      "style": "headline"
    },
    {
      // A carousel in its coverflow look, because swiping covers is how people browse records; the side covers tilt away so the middle one is clearly the choice. A swipe sends the album to the hub.
      "type": "carousel",
      "id": "lr-shelf",
      "position": [1, 0],
      "span": [4, 4],
      "carouselMode": "coverflow",
      "indicator": "dots",
      "loop": true,
      "containerAnimation": {"profile": "smooth", "sideScale": 0.78, "sideRotation": 45},
      "panels": [
        {
          // One cover: a card in the album's own colour, because the covers are the content and the colour tells records apart. A record above its artist, the same layout for all five.
          "id": "lr-cover-kob",
          "label": "Slow Harbour",
          "position": [0, 0],
          "theme": {"surfacePrimary": "#1D3A5FE6", "borderColor": "#C8A16540"},
          "grid": {"columns": 1, "rows": 3},
          "children": [
            {
              // A record symbol standing in for the cover art. Cream so it reads on any album colour; only the playing record turns.
              "type": "symbol",
              "id": "lr-disc-kob",
              "position": [0, 0],
              "span": [2, 1],
              "label": "Slow Harbour",
              "hideLabel": true,
              "hideBackground": true,
              "systemName": "record.circle.fill",
              "tint": "#F3E7D3",
              "symbolConfig": {
                "renderingMode": "hierarchical",
                "size": 64,
                "effect": "rotate",
                "loop": "continuous",
                "speed": 0.4
              }
            },
            {
              // Artist and year in a small centred caption, so the title on the card stays the only large words.
              "type": "label",
              "id": "lr-who-kob",
              "position": [2, 0],
              "span": [1, 1],
              "text": "Lena Okafor · 1959",
              "style": "caption",
              "align": "center"
            }
          ]
        },
        {
          // One cover: a card in the album's own colour, because the covers are the content and the colour tells records apart. A record above its artist, the same layout for all five.
          "id": "lr-cover-als",
          "label": "Night Ferry",
          "position": [0, 0],
          "theme": {"surfacePrimary": "#3A2C12E6", "borderColor": "#C8A16540"},
          "grid": {"columns": 1, "rows": 3},
          "children": [
            {
              // A record symbol standing in for the cover art. Cream so it reads on any album colour; only the playing record turns.
              "type": "symbol",
              "id": "lr-disc-als",
              "position": [0, 0],
              "span": [2, 1],
              "label": "Night Ferry",
              "hideLabel": true,
              "hideBackground": true,
              "systemName": "record.circle.fill",
              "tint": "#F3E7D3",
              "symbolConfig": {"renderingMode": "hierarchical", "size": 64}
            },
            {
              // Artist and year in a small centred caption, so the title on the card stays the only large words.
              "type": "label",
              "id": "lr-who-als",
              "position": [2, 0],
              "span": [1, 1],
              "text": "Teo Marchetti · 1965",
              "style": "caption",
              "align": "center"
            }
          ]
        },
        {
          // One cover: a card in the album's own colour, because the covers are the content and the colour tells records apart. A record above its artist, the same layout for all five.
          "id": "lr-cover-to",
          "label": "Seven Bridges",
          "position": [0, 0],
          "theme": {"surfacePrimary": "#5E1B1BE6", "borderColor": "#C8A16540"},
          "grid": {"columns": 1, "rows": 3},
          "children": [
            {
              // A record symbol standing in for the cover art. Cream so it reads on any album colour; only the playing record turns.
              "type": "symbol",
              "id": "lr-disc-to",
              "position": [0, 0],
              "span": [2, 1],
              "label": "Seven Bridges",
              "hideLabel": true,
              "hideBackground": true,
              "systemName": "record.circle.fill",
              "tint": "#F3E7D3",
              "symbolConfig": {"renderingMode": "hierarchical", "size": 64}
            },
            {
              // Artist and year in a small centred caption, so the title on the card stays the only large words.
              "type": "label",
              "id": "lr-who-to",
              "position": [2, 0],
              "span": [1, 1],
              "text": "Ruth Ames · 1959",
              "style": "caption",
              "align": "center"
            }
          ]
        },
        {
          // One cover: a card in the album's own colour, because the covers are the content and the colour tells records apart. A record above its artist, the same layout for all five.
          "id": "lr-cover-mau",
          "label": "Low Tide Blues",
          "position": [0, 0],
          "theme": {"surfacePrimary": "#6B3A12E6", "borderColor": "#C8A16540"},
          "grid": {"columns": 1, "rows": 3},
          "children": [
            {
              // A record symbol standing in for the cover art. Cream so it reads on any album colour; only the playing record turns.
              "type": "symbol",
              "id": "lr-disc-mau",
              "position": [0, 0],
              "span": [2, 1],
              "label": "Low Tide Blues",
              "hideLabel": true,
              "hideBackground": true,
              "systemName": "record.circle.fill",
              "tint": "#F3E7D3",
              "symbolConfig": {"renderingMode": "hierarchical", "size": 64}
            },
            {
              // Artist and year in a small centred caption, so the title on the card stays the only large words.
              "type": "label",
              "id": "lr-who-mau",
              "position": [2, 0],
              "span": [1, 1],
              "text": "Abe Kessler · 1959",
              "style": "caption",
              "align": "center"
            }
          ]
        },
        {
          // One cover: a card in the album's own colour, because the covers are the content and the colour tells records apart. A record above its artist, the same layout for all five.
          "id": "lr-cover-bt",
          "label": "Copper Lines",
          "position": [0, 0],
          "theme": {"surfacePrimary": "#123F44E6", "borderColor": "#C8A16540"},
          "grid": {"columns": 1, "rows": 3},
          "children": [
            {
              // A record symbol standing in for the cover art. Cream so it reads on any album colour; only the playing record turns.
              "type": "symbol",
              "id": "lr-disc-bt",
              "position": [0, 0],
              "span": [2, 1],
              "label": "Copper Lines",
              "hideLabel": true,
              "hideBackground": true,
              "systemName": "record.circle.fill",
              "tint": "#F3E7D3",
              "symbolConfig": {"renderingMode": "hierarchical", "size": 64}
            },
            {
              // Artist and year in a small centred caption, so the title on the card stays the only large words.
              "type": "label",
              "id": "lr-who-bt",
              "position": [2, 0],
              "span": [1, 1],
              "text": "Teo Marchetti · 1957",
              "style": "caption",
              "align": "center"
            }
          ]
        }
      ],
      "defaultValue": 0
    },
    {
      // A slider in its scrubber look, thin so it never competes with the covers, with minutes and seconds. It sends only when you let go.
      "type": "slider",
      "id": "lr-seek",
      "position": [5, 0],
      "span": [1, 4],
      "label": "Position",
      "hideLabel": true,
      "style": "scrubber",
      "min": 0,
      "max": 337,
      "step": 1,
      "formatValue": "time",
      "continuous": false,
      "defaultValue": 141
    },
    {
      // An icon-only button because skip is a symbol everyone knows. The same size as play and next so the transport reads as one row.
      "type": "button",
      "id": "lr-prev",
      "position": [6, 0],
      "span": [1, 1],
      "label": "Previous",
      "icon": "backward.fill",
      "style": "icon-only"
    },
    {
      // Filled in gold, the one filled button, because play is the main action. The icon flips between pause and play with the hub's state.
      "type": "button",
      "id": "lr-play",
      "position": [6, 1],
      "span": [1, 1],
      "label": "Pause",
      "icon": "pause.fill",
      "style": "filled",
      "hideLabel": true,
      "tint": "#C8A165",
      "theme": {"foregroundColor": "#140A0A"},
      "iconMap": {"playing": "pause.fill", "paused": "play.fill"}
    },
    {
      // An icon-only button, matching previous, so the transport reads as one row.
      "type": "button",
      "id": "lr-next",
      "position": [6, 2],
      "span": [1, 1],
      "label": "Next",
      "icon": "forward.fill",
      "style": "icon-only"
    },
    {
      // The system AirPlay button, beside the transport because choosing speakers is part of playing. Gold, turning cream when active.
      "type": "airplay",
      "id": "lr-out",
      "position": [6, 3],
      "span": [1, 1],
      "label": "Play on",
      "tint": "#C8A165",
      "activeTint": "#F3E7D3"
    },
    {
      // A plain slider with speaker icons at each end rather than a scrubber, wide and easy to hit. The label is hidden because the icons say it.
      "type": "slider",
      "id": "lr-vol",
      "position": [7, 0],
      "span": [1, 4],
      "label": "Volume",
      "min": 0,
      "max": 1,
      "step": 0.01,
      "hideLabel": true,
      "minIcon": "speaker.fill",
      "maxIcon": "speaker.wave.3.fill",
      "formatValue": "percent",
      "defaultValue": 0.42
    },
    {
      // Key value chips for what the hub is sending, said quietly at the foot of the page. Three across: format, rate and place in the queue.
      "type": "keyValue",
      "id": "lr-format",
      "position": [8, 0],
      "span": [2, 4],
      "label": "From the hub",
      "keyValueStyle": "chips",
      "columns": 3,
      "rows": [
        {"key": "codec", "label": "Format", "icon": "waveform"},
        {"key": "rate", "label": "Rate", "icon": "metronome"},
        {"key": "queue", "label": "Queue", "icon": "list.number"}
      ]
    }
  ]
}
```
<!-- /generated:tour:listening-room:0 -->

### Patterns

None matches yet. [[tabs-by-task]] covers how many tabs and what goes on each, and [[group-cards]] covers a card
with a heading, which is the shape of one room.

## Mistakes models make

- **A slider for the position that sends while you drag.** Set `continuous` to false so the hub gets one seek when you
  let go, not a hundred.
- **Every transport button filled.** One filled play button; skip and the speaker picker stay quiet.
- **Hand-drawn art on each cover.** Give each cover panel the album's colour and a symbol. The colour is what makes
  records different; a second accent on top is noise.
- **A list of rows for the library.** A card list with a row template reads as a shelf. Give it `categoryField` and
  search so what you play most is on top.
- **A panel per room written out three times by hand.** Rooms are the same two controls; one function, or a card
  list, keeps them the same.
- **Forgetting the audio block.** Without the layout's `audio` setting the lock screen, Control Center and AirPods
  cannot drive it ([[beyond-the-app]]).

## Through the connector

A spec for `build_layout` is tabs, then sections, then parts. A part has a `kind` (header, text, readout, toggle,
slider, stepper, picker, button, entry, log, chart, map, ring, list, link) and may add `control` (any control type)
and `options` (its documented fields). A section is a header line, not a group card: add a group with
`change_layout` `{op:'add_part', tab:'<title>', part:{kind:'group', ...}}`. A player mostly uses `button`, `slider`,
`toggle`, `list` and `text`, with `control` set to `carousel`, `airplay` or `cardList` where the plain kind is not
enough.
