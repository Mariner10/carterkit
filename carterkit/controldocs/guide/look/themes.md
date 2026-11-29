---
id: themes
title: Making a layout thematic
answers: ["how do I give a layout a theme", "how do I start from a theme pack", "how do I make it look like a ship's bridge", "how many colours should I use", "how do I support light and dark", "can one group have its own colours", "what are palette tokens for"]
words: [theme pack, palette, accent, role, card]
see: [colour-map, packs, groups, house-rules]
---
# Making a layout thematic

How to give a layout a look that belongs to its subject: a ship's bridge, a greenhouse, a theatre's dark wing. Start
from a theme pack, name its colours, keep one accent, and let any other colour stand for something.

## In short

1. Pick a pack whose feel matches the subject (see [[packs]]) and copy its `tokens` into the layout's `theme` and its
   `appearance` into the layout's `appearance`.
2. Name the colours in `theme.palette` and refer to them as `$name`.
3. Keep one accent. Use other colours only to name things (a source, a status, a person) and use them the same way
   on every tab.
4. Pin the colour scheme, or design both light and dark.
5. Change a single card with a group `theme`. Give a control its own `tint` only for a status (a red Stop, an amber
   Hold) or for its item's own colour, noted (see [[house-rules]]); everything else keeps the one accent.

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

### Start from a pack

Each pack in `themes/` has a `tokens` object (a whole theme) and an `appearance` (its scheme). Copy both. The pack
already sets the page gradient, translucent cards, text colours, corner radius, type voice and the knobs and tracks of
switches, sliders and segmented controls, all tuned together and checked against the house rules. A layout that
starts from a pack and changes two colours looks finished; one that sets twenty keys by hand rarely does.

### Name the colours

Put every colour in `theme.palette` (`"sea": "#0E3B3A"`) and write `"$sea"` in the keys that use it. To recolour the
layout later, change the palette. The names `primary`, `secondary`, `tertiary` and `neutral` are roles: controls
colour their parts from them (see [[colour-map]]).

### One accent, and colour as information

The accent marks what is live or touchable: switches, sliders, buttons, the arc of a gauge. Everything else keeps the
page's colours. A second colour is welcome when it names something: in a solar layout the sun is yellow, the house
blue and the battery green on every tab, so a chart, a flow and a donut read as one story without a legend. Status
colours (ok, warn, error) are information too.

### Light and dark

Either pin `appearance.colorScheme` (most packs are dark-only), or set `theme.light` and `theme.dark` with at least
`pageBackground`, `surfacePrimary`, `foregroundColor` and `borderColor` each. Keep `accentColor` at the top of `theme`
so the tracks follow it in both schemes.

### One card or one control

A group's `theme` changes its card and everything in it (an alarm card in red); a control's `theme` or `tint` changes
that control. Use them for meaning, not variety: a page of differently coloured cards looks unplanned.

### Knobs and tracks

The sub-themes `toggle`, `slider`, `stepper`, `segmented` and `progressBar` colour the moving parts of inputs. Set
them once in the theme so inputs match the page; a pack does this for you.

### Pro

Theme colours need Connect+ Pro on the phone; without it the default glass look is drawn, so a layout must also read
well in that look. `tint` always applies.

## Examples

### A pack, made yours

Nordic Aurora's tokens with its colours named, ready to change one at a time.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
 // the pack is dark-only, so the scheme is pinned
 "appearance": {
  "colorScheme": "dark"
 },
 "theme": {
  // the pack's colours, named once; everything below refers to them
  "palette": {
   "primary": "#5CFFC1",
   "night": "#050B14",
   "fjord": "#0B2233",
   "sea": "#0E3B3A",
   "ink": "#E6FFF5"
  },
  // the one accent, from the palette
  "accentColor": "$primary",
  "cornerRadius": 16,
  "fontDesign": "rounded",
  "borderWidth": 1,
  "controlPadding": 10,
  "cardPadding": 12,
  "blurEnabled": true,
  "tabBarTint": "$primary",
  // night sky to fjord to sea: the page carries the hue
  "pageBackgroundGradient": [
   "$night",
   "$fjord",
   "$sea"
  ],
  // glass cards at 8% white
  "surfacePrimary": "#FFFFFF14",
  "surfaceSecondary": "#FFFFFF0A",
  "borderColor": "#FFFFFF1F",
  "foregroundColor": "$ink",
  "secondaryColor": "#E6FFF599",
  "tertiaryColor": "#E6FFF5A6",
  // switches use the accent and the ink, so they belong to the page
  "toggle": {
   "trackColor": "#FFFFFF2E",
   "trackActiveColor": "$primary",
   "knobColor": "$ink"
  }
 }
}
```

Looks like: a dark page shading from night blue to teal, translucent cards, rounded type, and mint on every switch,
slider and button.

### Both schemes

A paper-and-ink look that follows the phone's light or dark setting.

```json
{
 "theme": {
  "palette": {
   "primary": "#C2410C"
  },
  "accentColor": "$primary",
  "fontDesign": "serif",
  "cornerRadius": 14,
  "borderWidth": 1,
  "light": {
   "pageBackground": "#F7F3EA",
   "surfacePrimary": "#FFFFFFCC",
   "foregroundColor": "#1C1917",
   "secondaryColor": "#1C1917A6",
   "borderColor": "#1C19171F"
  },
  "dark": {
   "pageBackground": "#171412",
   "surfacePrimary": "#FFFFFF14",
   "foregroundColor": "#F5F0E6",
   "secondaryColor": "#F5F0E6A6",
   "borderColor": "#FFFFFF1F"
  }
 }
}
```

Looks like: by day, near-black serif text on warm paper with white cards; by night, warm white text on a dark brown
page; a rust accent in both.

### Colour that names things

The sun's yellow and the house's blue, used the same way in a chart and a donut.

```json
[
 {
  "type": "chart",
  "id": "en-day",
  "position": [
   0,
   0
  ],
  "span": [
   4,
   4
  ],
  "label": "Today, kW",
  "chartConfig": {
   "smooth": true,
   "showGrid": false
  },
  "defaultValue": {
   "categories": [
    "8",
    "10",
    "12",
    "14",
    "16",
    "18"
   ],
   "series": [
    {
     "name": "Made",
     "type": "area",
     "color": "#FFD93D",
     "values": [
      1.1,
      3.3,
      4.7,
      4.5,
      2.4,
      0.3
     ]
    },
    {
     "name": "Used",
     "type": "line",
     "color": "#8FB8FF",
     "values": [
      1.2,
      0.5,
      1.4,
      1.3,
      1.1,
      2.6
     ]
    }
   ]
  },
  "sync": [
   {
    "method": "meshsocket",
    "type": "listen",
    "event": "broadcast",
    "filter": {
     "msg_type": "power"
    },
    "valuePath": "day"
   }
  ]
 },
 {
  "type": "pieChart",
  "id": "en-split",
  "position": [
   4,
   0
  ],
  "span": [
   3,
   4
  ],
  "label": "Where today's power went",
  "defaultValue": [
   {
    "label": "House",
    "value": 9.4,
    "color": "#8FB8FF"
   },
   {
    "label": "Battery",
    "value": 7.1,
    "color": "#5CFFC1"
   }
  ],
  "sync": [
   {
    "method": "meshsocket",
    "type": "listen",
    "event": "broadcast",
    "filter": {
     "msg_type": "power"
    },
    "valuePath": "split"
   }
  ]
 }
]
```

Looks like: a day's curve with a yellow area for what the panels made and a blue line for what the house used, and
below it a donut split blue and green in the same colours.

## Mistakes models make

- **A colour per control.** Six tints on six controls read as noise. One accent; colour only for meaning.
- **A theme built from scratch.** Twenty hand-picked keys miss the knobs, tracks and text tints a pack sets. Start
  from a pack.
- **Dark colours on a layout left on the system scheme.** In light mode it draws dark text on a dark page. Pin the
  scheme or set both.
- **A source in two colours.** The sun yellow on one tab and orange on the next breaks the story.
- **Opaque cards on a gradient.** The page disappears; keep cards translucent.

## Field depth

- [[theming]]: every theme key, palette tokens, roles and the cascade.
- [[appearance]]: the colour scheme and the header.
- [[packs]]: the 19 packs.
- [[style-rules]]: the colour rules the checks apply.

## Through the connector

Set the spec's `theme.vibe` to a pack id (or describe a mood and pick from `get_catalog('themes:<mood>')`); the
builder applies the pack's tokens. Afterwards change one key with `change_layout` `{op:'set_theme', field:'accentColor',
value:'#5CFFC1'}`, or one scheme with `scheme:'dark'`. The `theme` snippet restyles in one step.
