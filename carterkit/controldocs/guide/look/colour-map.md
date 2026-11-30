---
id: colour-map
title: Where colours show
answers: ["where does each colour show", "what does surfacePrimary colour", "how do I make a layout one colour theme", "what is a palette token", "what are colour roles", "why is my colour not showing", "how does the theme cascade work", "how do I recolour a layout"]
words: [accent, palette, role, colour slot, card, theme pack]
see: [themes, packs, groups, house-rules]
---
# Where colours show

If you set this colour, what changes on screen. Use it to give a layout one theme: a page, cards and text that belong
together and one accent, with any other colour standing for something.

## In short

- **The page** is `pageBackground` or `pageBackgroundGradient`. **Cards** are `surfacePrimary` with a `borderColor`
  edge. **Text** is `foregroundColor` (values, titles), `secondaryColor` (labels) and `tertiaryColor` (hints).
- **The accent** (`theme.accentColor`, or the palette role `primary`) is every switch, slider, stepper, button,
  gauge arc and chart's first colour. Keep it to one.
- **Name colours once** in `theme.palette` and write `"$name"` everywhere else; recolouring is then one edit.
- The top-level `accentColor` (outside `theme`) only tints the layout's card in the app's library and switcher. Set
  both to the same colour.
- Theme colours need Connect+ Pro on the phone; without it the default glass look is drawn. `tint` always applies.

## How it works

### The page

| Key | Shows as |
|---|---|
| `pageBackground` | the solid colour behind everything |
| `pageBackgroundGradient` | the same, as a gradient from the top left to the bottom right (two or three stops) |
| `tabBarBackground`, `tabBarTint` | the tab bar's fill, and its selected icon |
| `headerBackground`, `headerBackgroundGradient` | a tint on the glass header, only when `appearance.header` sets none |

### The card

Every control and group draws a card: fill `surfacePrimary` (nested parts `surfaceSecondary`, the deepest
`surfaceTertiary`), edge `borderColor` at `borderWidth`, corners `cornerRadius`, inner space `controlPadding`
(controls) and `cardPadding` (groups). `blurEnabled` makes the card glass: keep `surfacePrimary` translucent
(6% to 14% white on a dark page) so the page shows through.

### Text

`foregroundColor` is values and titles, `secondaryColor` labels and captions, `tertiaryColor` the faintest text (axis
labels, hints). `onAccent` is text drawn on an accent fill (a filled button); leave it on auto unless the accent is
very light. Text under 24 pt needs 4.5:1 contrast against the card over the page, in both schemes.

### The accent and the four roles

`accentColor` inside `theme` is the colour every control's accent parts follow. The palette can name four **roles**:
`primary`, `secondary`, `tertiary`, `neutral`. Each control lists the parts it colours as **colour slots** (a gauge's
`arc` and `track`, a chart's `series`), each with a default role, in the table below. Unset roles keep the plain look:
`primary` is the accent, `secondary` and `tertiary` follow it, `neutral` is the text colour. A role can be one colour
or `{"light": ..., "dark": ...}`. Set a control's colour slots with `colors`: `{"arc": "secondary", "track": "neutral@0.2"}`.

### Status colours

`statusOK` (green), `statusWarn` (orange), `statusError` (red) and `statusInfo` (blue) are what status lights, good
and bad trend deltas and log levels draw. They are information, so they don't count against the one accent.

### Tracks and knobs

Switches, sliders, steppers, segmented controls and progress bars follow the accent unless their sub-theme sets its
own colours: `toggle` (`trackColor`, `trackActiveColor`, `knobColor`), `slider` (`trackColor`, `trackActiveColor`,
`thumbColor`), `stepper` (`buttonColor`, `iconColor`), `segmented` (`trackColor`, `selectedColor`, `textColor`,
`selectedTextColor`), `progressBar`. A theme pack sets these so the knobs match the page.

### The cascade

What a control finally draws with, lowest priority first:

1. Built-in defaults (dark glass, accent `#667eea`).
2. The light palette, when the layout renders light; it never overrides a key the theme sets.
3. The layout's `theme`.
4. `theme.light` or `theme.dark`, for the scheme showing.
5. A group's `theme`, for its card and everything inside.
6. A control's `theme`.
7. A control's `tint`.

A tab can also carry its own `palette`. `appearance` holds the colour scheme and the header fills; it is not part of
the cascade.

### Colour slots, control by control

<!-- generated:colour-slots -->
| Control | Colour slot | Key | Default role |
|---|---|---|---|
| `accordion` | chevron | `colors.chevron` | primary |
| `accordion` | title | `colors.title` | neutral |
| `airplay` | active | `activeTint` | primary |
| `airplay` | icon | `tint` | neutral |
| `arPosition` | label | `colors.label` | secondaryColor |
| `boxPlot` | main | `tint` | primary |
| `boxPlot` | series | `colors.series` | primary, secondary, tertiary, #34C759, #FF9500, #FF6B6B, #4D96FF, #BF5AF2, #FFD93D |
| `button` | fill | `tint` | primary |
| `camera` | icon | `colors.icon` | primary |
| `camera` | label | `colors.label` | secondaryColor |
| `camera` | text | `colors.text` | neutral |
| `canvas` | grid | `colors.grid` | neutral@0.12 |
| `canvas` | selection | `colors.selection` | primary |
| `cardList` | icon | `colors.icon` | primary |
| `cardList` | text | `colors.text` | neutral |
| `carousel` | current | `colors.current` | primary |
| `carousel` | indicator | `colors.indicator` | secondaryColor |
| `carousel` | title | `colors.title` | neutral |
| `chart` | main | `tint` | primary |
| `chart` | negative | `chartConfig.negativeColor` | #FF6B6B |
| `chart` | positive | `chartConfig.positiveColor` | #34C759 |
| `chart` | series | `colors.series` | primary, secondary, tertiary, #34C759, #FF9500, #FF6B6B, #4D96FF, #BF5AF2, #FFD93D |
| `chart` | total | `chartConfig.totalColor` | primary |
| `chat` | bubble | `config.tint` | primary |
| `chat` | text | `colors.text` | neutral |
| `chord` | main | `tint` | primary |
| `chord` | series | `colors.series` | primary, secondary, tertiary, #34C759, #FF9500, #FF6B6B, #4D96FF, #BF5AF2, #FFD93D |
| `colorPicker` | icon | `tint` | neutral |
| `compass` | cardinal | `compassConfig.cardinalColor` | tertiaryColor |
| `compass` | needle | `tint` | primary |
| `compass` | puck | `colors.puck` | primary |
| `datePicker` | fill | `tint` | primary |
| `divider` | line | `tint` | neutral@0.2 |
| `flipCard` | title | `colors.title` | neutral |
| `gantt` | main | `tint` | primary |
| `gantt` | series | `colors.series` | primary, secondary, tertiary, #34C759, #FF9500, #FF6B6B, #4D96FF, #BF5AF2, #FFD93D |
| `gantt` | today | `colors.today` | #FF6B6B |
| `gauge` | arc | `tint` | primary |
| `gauge` | track | `colors.track` | neutral@0.12 |
| `graph` | background | `graphConfig.backgroundColor` | neutral@0.06 |
| `graph` | border | `graphConfig.nodeBorderColor` | #FFFFFF |
| `graph` | edge | `graphConfig.edgeColor` | neutral |
| `graph` | glow | `graphConfig.glowColor` | primary |
| `graph` | highlight | `graphConfig.nodeHighlightColor` | primary |
| `graph` | label | `graphConfig.labelColor` | secondaryColor |
| `graph` | main | `tint` | primary |
| `graph` | node | `graphConfig.nodeColor` | primary |
| `graph` | particles | `graphConfig.particleColor` | neutral |
| `heatmap` | main | `tint` | primary |
| `image` | symbol | `tint` | neutral |
| `joystick` | fill | `tint` | primary |
| `keyValue` | key | `keyTint` | secondaryColor |
| `keyValue` | text | `tint` | neutral |
| `keyValue` | value | `valueTint` | neutral |
| `label` | text | `tint` | neutral |
| `list` | text | `colors.text` | neutral |
| `list` | title | `tint` | neutral |
| `logConsole` | text | `tint` | neutral |
| `map` | main | `tint` | primary |
| `map` | route | `colors.route` | #FF0000 |
| `model3d` | arrow | `colors.arrow` | primary |
| `model3d` | model | `tint` | neutral |
| `picker` | fill | `tint` | primary |
| `pieChart` | main | `tint` | primary |
| `pieChart` | series | `colors.series` | primary, secondary, tertiary, #FF6B6B, #34C759, #FF9500, #4D96FF, #BF5AF2, #FFD93D, #6BCB77 |
| `pinboard` | outline | `colors.outline` | primary |
| `pinboard` | pin | `colors.pin` | primary |
| `pinboard` | text | `colors.text` | neutral |
| `progressRing` | fill | `tint` | primary |
| `progressRing` | track | `theme.trackColor` | trackColor |
| `qrCode` | background | `qrBackground` | #00000000 |
| `qrCode` | code | `tint` | neutral |
| `radar` | main | `tint` | primary |
| `radar` | series | `colors.series` | primary, secondary, tertiary, #FF6B6B, #34C759, #FF9500, #4D96FF, #BF5AF2 |
| `sankey` | main | `tint` | primary |
| `sankey` | series | `colors.series` | primary, secondary, tertiary, #34C759, #FF9500, #FF6B6B, #4D96FF, #BF5AF2, #FFD93D |
| `segmentedControl` | fill | `tint` | primary |
| `segmentedControl` | selected | `theme.selectedColor` | #636366 |
| `segmentedControl` | selectedText | `theme.selectedTextColor` | #FFFFFF |
| `segmentedControl` | text | `theme.textColor` | #FFFFFF99 |
| `segmentedControl` | track | `theme.trackColor` | #48484A |
| `slider` | fill | `tint` | primary |
| `slider` | thumb | `theme.thumbColor` | #FFFFFF |
| `slider` | track | `theme.trackColor` | #48484A |
| `sortboard` | card | `colors.card` | primary |
| `sortboard` | text | `colors.text` | neutral |
| `sortboard` | zone | `colors.zone` | primary |
| `sparkline` | line | `tint` | primary |
| `statTile` | line | `tint` | primary |
| `statusLight` | light | `tint` | statusOK |
| `stepper` | button | `theme.buttonColor` | primary |
| `stepper` | symbol | `theme.iconColor` | #FFFFFF |
| `stepper` | value | `tint` | primary |
| `symbol` | glyph | `tint` | neutral |
| `symbol` | particles | `symbolConfig.particleColor` | neutral |
| `textInput` | text | `tint` | neutral |
| `toggle` | knob | `theme.knobColor` | #FFFFFF |
| `toggle` | knobOn | `theme.knobActiveColor` | #FFFFFF |
| `toggle` | lit | `tint` | primary |
| `toggle` | track | `theme.trackColor` | #48484A |
| `toggle` | trackOn | `theme.trackActiveColor` | primary |
| `touchpad` | fill | `tint` | primary |
| `touchpad` | glow | `touchpadConfig.glowColor` | primary |
| `treemap` | main | `tint` | primary |
| `treemap` | series | `colors.series` | primary, secondary, tertiary, #34C759, #FF9500, #FF6B6B, #4D96FF, #BF5AF2, #FFD93D |
| `video` | label | `colors.label` | secondaryColor |
| `webView` | label | `colors.label` | secondaryColor |
<!-- /generated:colour-slots -->

## Examples

### A theme, key by key

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
 "theme": {
  // named colours; write "$name" in any colour key. primary is a role: every control's accent parts follow it
  "palette": {
   // the one accent: switches, buttons, the gauge arc, chart bars
   "primary": "#D08C60",
   // the page's top-left colour (used below as $ink)
   "ink": "#1A1410",
   // the page's bottom-right colour
   "ink2": "#2E2018"
  },
  // the accent controls draw with; pointing it at the palette keeps one place to change
  "accentColor": "$primary",
  // the page behind every card, top-left to bottom-right
  "pageBackgroundGradient": [
   "$ink",
   "$ink2"
  ],
  // every card's fill: white at 8%, so the page shows through as glass
  "surfacePrimary": "#FFFFFF14",
  // every card's edge
  "borderColor": "#FFFFFF1F",
  // values and titles
  "foregroundColor": "#FFF8F0",
  // labels and captions
  "secondaryColor": "#FFF8F0A6",
  // the faintest text: axis labels, hints
  "tertiaryColor": "#FFF8F0A6",
  // every card's and control's corners
  "cornerRadius": 16,
  // one type voice for the whole layout
  "fontDesign": "rounded"
 }
}
```

### One layout, three colours

The whole layout (a coffee machine: the boiler as a large gauge, today's cups, the machine switch, the week's cups,
a cleaning button) in copper:

```json
{
 "name": "Coffee bar",
 "headerTitle": "COFFEE · BAR",
 "version": 1,
 "accentColor": "#D08C60",
 "appearance": {
  "colorScheme": "dark"
 },
 "theme": {
  "palette": {
   "primary": "#D08C60",
   "ink": "#1A1410",
   "ink2": "#2E2018"
  },
  "accentColor": "$primary",
  "pageBackgroundGradient": [
   "$ink",
   "$ink2"
  ],
  "surfacePrimary": "#FFFFFF14",
  "borderColor": "#FFFFFF1F",
  "foregroundColor": "#FFF8F0",
  "secondaryColor": "#FFF8F0A6",
  "tertiaryColor": "#FFF8F0A6",
  "cornerRadius": 16,
  "fontDesign": "rounded"
 },
 "tabs": [
  {
   "title": "Bar",
   "icon": "cup.and.saucer.fill",
   "grid": {
    "columns": 4,
    "rows": 10
   },
   "children": [
    {
     "type": "gauge",
     "id": "cf-temp",
     "position": [
      0,
      0
     ],
     "span": [
      4,
      4
     ],
     "label": "Boiler, °C",
     "min": 80,
     "max": 100,
     "defaultValue": 93,
     "sync": [
      {
       "method": "meshsocket",
       "type": "listen",
       "event": "broadcast",
       "filter": {
        "msg_type": "coffee"
       },
       "valuePath": "boiler_c"
      }
     ]
    },
    {
     "type": "statTile",
     "id": "cf-cups",
     "position": [
      4,
      0
     ],
     "span": [
      2,
      2
     ],
     "label": "Cups today",
     "formatValue": "decimal:0",
     "defaultValue": [
      3,
      9,
      14,
      21,
      26
     ],
     "sync": [
      {
       "method": "meshsocket",
       "type": "listen",
       "event": "broadcast",
       "filter": {
        "msg_type": "coffee"
       },
       "valuePath": "cups"
      }
     ]
    },
    {
     "type": "toggle",
     "id": "cf-on",
     "position": [
      4,
      2
     ],
     "span": [
      2,
      2
     ],
     "label": "Machine",
     "defaultValue": true,
     "action": {
      "method": "meshsocket",
      "mode": "broadcast",
      "event": "broadcast_request",
      "payload": {
       "msg_type": "machine",
       "on": "{{value}}"
      }
     },
     "sync": [
      {
       "method": "meshsocket",
       "type": "listen",
       "event": "broadcast",
       "filter": {
        "msg_type": "coffee"
       },
       "valuePath": "on"
      }
     ]
    },
    {
     "type": "chart",
     "id": "cf-week",
     "position": [
      6,
      0
     ],
     "span": [
      3,
      4
     ],
     "label": "Cups this week",
     "defaultValue": {
      "categories": [
       "M",
       "T",
       "W",
       "T",
       "F",
       "S",
       "S"
      ],
      "series": [
       {
        "name": "Cups",
        "type": "bar",
        "values": [
         31,
         28,
         30,
         35,
         40,
         22,
         18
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
        "msg_type": "coffee"
       },
       "valuePath": "week"
      }
     ]
    },
    {
     "type": "button",
     "id": "cf-clean",
     "position": [
      9,
      0
     ],
     "span": [
      1,
      4
     ],
     "label": "Start cleaning",
     "action": {
      "method": "meshsocket",
      "mode": "broadcast",
      "event": "broadcast_request",
      "payload": {
       "msg_type": "clean"
      }
     }
    }
   ]
  }
 ]
}
```

Looks like: a dark brown page, translucent cards, a copper gauge arc, copper switch and bars, one copper button.

The same layout as a harbour at night: change only the palette (and the top-level `accentColor` to match).

```json
{
 "palette": {
  "primary": "#5CC8D8",
  "ink": "#0B1A22",
  "ink2": "#123540"
 },
 "accentColor": "$primary"
}
```

Looks like: the same cards on a deep blue-green page; the arc, switch, bars and button turn teal.

And late evening:

```json
{
 "palette": {
  "primary": "#B48CFF",
  "ink": "#140F22",
  "ink2": "#271C40"
 },
 "accentColor": "$primary"
}
```

Looks like: a near-black violet page with a lilac accent everywhere the copper was.

### Two accents fighting

The copper layout with the switch tinted violet and the button tinted pink. Neither colour means anything, so the
page no longer reads as one design.

```json wrong
{
 "name": "Coffee bar",
 "headerTitle": "COFFEE · BAR",
 "version": 1,
 "accentColor": "#D08C60",
 "appearance": {
  "colorScheme": "dark"
 },
 "theme": {
  "palette": {
   "primary": "#D08C60",
   "ink": "#1A1410",
   "ink2": "#2E2018"
  },
  "accentColor": "$primary",
  "pageBackgroundGradient": [
   "$ink",
   "$ink2"
  ],
  "surfacePrimary": "#FFFFFF14",
  "borderColor": "#FFFFFF1F",
  "foregroundColor": "#FFF8F0",
  "secondaryColor": "#FFF8F0A6",
  "tertiaryColor": "#FFF8F0A6",
  "cornerRadius": 16,
  "fontDesign": "rounded"
 },
 "tabs": [
  {
   "title": "Bar",
   "icon": "cup.and.saucer.fill",
   "grid": {
    "columns": 4,
    "rows": 10
   },
   "children": [
    {
     "type": "gauge",
     "id": "cf-temp",
     "position": [
      0,
      0
     ],
     "span": [
      4,
      4
     ],
     "label": "Boiler, °C",
     "min": 80,
     "max": 100,
     "defaultValue": 93,
     "sync": [
      {
       "method": "meshsocket",
       "type": "listen",
       "event": "broadcast",
       "filter": {
        "msg_type": "coffee"
       },
       "valuePath": "boiler_c"
      }
     ]
    },
    {
     "type": "statTile",
     "id": "cf-cups",
     "position": [
      4,
      0
     ],
     "span": [
      2,
      2
     ],
     "label": "Cups today",
     "formatValue": "decimal:0",
     "defaultValue": [
      3,
      9,
      14,
      21,
      26
     ],
     "sync": [
      {
       "method": "meshsocket",
       "type": "listen",
       "event": "broadcast",
       "filter": {
        "msg_type": "coffee"
       },
       "valuePath": "cups"
      }
     ]
    },
    {
     "type": "toggle",
     "id": "cf-on",
     "position": [
      4,
      2
     ],
     "span": [
      2,
      2
     ],
     "label": "Machine",
     "defaultValue": true,
     "action": {
      "method": "meshsocket",
      "mode": "broadcast",
      "event": "broadcast_request",
      "payload": {
       "msg_type": "machine",
       "on": "{{value}}"
      }
     },
     "sync": [
      {
       "method": "meshsocket",
       "type": "listen",
       "event": "broadcast",
       "filter": {
        "msg_type": "coffee"
       },
       "valuePath": "on"
      }
     ],
     "tint": "#9B6BFF"
    },
    {
     "type": "chart",
     "id": "cf-week",
     "position": [
      6,
      0
     ],
     "span": [
      3,
      4
     ],
     "label": "Cups this week",
     "defaultValue": {
      "categories": [
       "M",
       "T",
       "W",
       "T",
       "F",
       "S",
       "S"
      ],
      "series": [
       {
        "name": "Cups",
        "type": "bar",
        "values": [
         31,
         28,
         30,
         35,
         40,
         22,
         18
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
        "msg_type": "coffee"
       },
       "valuePath": "week"
      }
     ]
    },
    {
     "type": "button",
     "id": "cf-clean",
     "position": [
      9,
      0
     ],
     "span": [
      1,
      4
     ],
     "label": "Start cleaning",
     "action": {
      "method": "meshsocket",
      "mode": "broadcast",
      "event": "broadcast_request",
      "payload": {
       "msg_type": "clean"
      }
     },
     "tint": "#FF2D55"
    }
   ]
  }
 ]
}
```

## Mistakes models make

- **A different colour on every control.** One accent; other colours only when they name something (a status, a
  source, a person). Tint a control only for that reason.
- **Colours that don't show.** Header fills and `accentGradient` hardly show on screen. To draw the eye, use a
  background animation, `glowRadius`, `pulse` or a bigger `valueSize` instead.
- **Opaque cards on a gradient page.** A solid `surfacePrimary` hides the page; keep cards translucent.
- **Dark colours with no light ones.** Either pin `appearance.colorScheme` or set both `theme.light` and `theme.dark`.
- **The top-level `accentColor` alone.** It doesn't colour controls; set `theme.accentColor` (or the `primary` role).
- **Hex codes repeated everywhere.** Name them in `palette` and write `$name`.

## Field depth

- [[theming]]: every theme key, palette tokens, roles and the cascade in full.
- [[appearance]]: the colour scheme and the header.
- [[control-def]]: `theme`, `tint`, `colors` on a control.
- [[style-rules]]: the colour rules (`one-accent`, `text-contrast`, `light-dark-parity`, `card-alpha-dark`).

## Through the connector

`change_layout` `{op:'set_theme', field:'accentColor', value:'#D08C60'}` changes one theme key, `{op:'set_theme',
scheme:'dark', field:'pageBackground', value:'#1A1410'}` one key for one scheme, and `{op:'set_theme',
value:{...}}` several at once. Start from a pack with `get_catalog('themes:<mood>')` and the `theme` snippet. The
connector's warnings report contrast and light/dark parity per scheme; apply the option they give.
