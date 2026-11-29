---
id: containers
title: Containers
answers: ["what holds groups", "card list or carousel", "how does itemTemplate work", "how do I make a list of cards", "pages to swipe through", "sections that open and close", "what is a panel", "how do rows fill a template"]
words: [container, group, panel, row template, row, card]
see: [groups, layout-tree, readouts]
---
# Containers

Everything that holds groups, compared. A carousel's pages, an accordion's sections, a flip card's faces, a list's
row template, an expanded page and a long-press menu are all groups underneath: the same grid, children, scale and
theme as in [[groups]]. What differs is where the groups go, who fills them and how many there are.

## In short

| Container | Where its groups go | Static or dynamic | How rows fill it | Scale |
|---|---|---|---|---|
| tab | `children` | static; the hub can add whole tabs with the layout's `dynamicTabs` | — | the page grid: one row is 56 pt |
| group | `children` | static, or `dynamic` (the hub replaces the children) | — | `grid.scale` |
| carousel, accordion, flip card | `panels[]`, each a group (a page, a section, a face) | static panels; a carousel can also draw one page per row with `itemsFrom` and `itemTemplate` | carousel pages: `{{item.<field>}}` | each panel's own `grid` |
| list, card list | `itemTemplate`, one group drawn per row | rows from `defaultValue`, the hub (`sync`) or a store | `{{item.<field>}}` | the template's `grid.scale`; `"auto"` fits one row cell |
| expanded group | `expand.grid`, with `{"ref": ...}` placements and controls of its own | static | — | the expand grid's own `scale` |
| long-press group | `longPressGroup` on a control | static | — | its own `grid` |

Pick by what a person does: swipe between a few pages (carousel), open one section at a time (accordion), turn one
thing over (flip card), scroll many rows of the same shape (list or card list), tap a card to see more (expand),
hold a control for a few more choices (long-press group).

## How it works

### Panels: carousel, accordion, flip card

`panels` is an array of groups. Each has an `id`, a `label` (the page's, section's or face's name), `position`
`[0, 0]`, its own `grid` and `children`. A carousel shows one panel at a time and swipes between them; an accordion
stacks them and opens one at a time; a flip card has two and turns between them (`flipTrigger`). A container with no
panels draws an empty card, so always give it at least one, or for a carousel, `itemsFrom` and a template.

### Row templates: list, card list, carousel pages

`itemTemplate` is one group (`grid` and `children`) drawn once per row of data. Inside it, `{{item.<field>}}` is
replaced by that row's field: a label's `text`, a value, an icon. Rows come from the control's `defaultValue` (an
array of objects, so it shows something before data), from the hub through `sync`, or from a store. A card list
draws each row as a card (`cardColumns` across, `cardStyle` `"glass"`, `"tile"` or `"hero"`); a list draws rows; a
carousel with `itemsFrom` (the id of a list the hub fills) draws one page per row.

### Expanded groups and long-press groups

`expand` (on a group) opens the card into a page or a sheet with its own grid; see [[groups]]. `longPressGroup` (on
a button or other control) is a small group of choices that appears when the control is held.

### Dynamic tabs

`dynamicTabs` at the top of the layout lists tabs the hub may add while the layout is open, for content whose count
changes (one tab per printer, per player). See [[layout-config]].

## Where its colours show

Every panel and template card is a card like a group's: the theme's `surfacePrimary`, `borderColor`, `cornerRadius`,
and the panel's own `theme` if it sets one. A card list's `cardStyle` changes the card's chrome; its images take the
accent unless they name their own colour. Accordion headers and carousel page dots use the accent. See [[colour-map]].

## Sizes that work

- A carousel or flip card is as tall as its tallest panel needs; size the cell to that, not to the tab.
- An accordion is tall enough for its open section plus the closed headers (about one row each).
- A card list: about 3 rows for each row of cards at scale 1; with `scale: "auto"` a template of 3 inner rows fits
  one row cell.
- A list: about 36 pt a row plus its header.

## Examples

### A list with a row template

```json
{
 "type": "list",
 "id": "devices",
 "position": [
  0,
  0
 ],
 "span": [
  4,
  4
 ],
 "label": "Devices",
 "itemTemplate": {
  "grid": {
   "columns": 4,
   "rows": 1,
   "rowHeight": "auto"
  },
  "children": [
   {
    "type": "label",
    "position": [
     0,
     0
    ],
    "span": [
     1,
     3
    ],
    "text": "{{item.name}}",
    "subtitle": "{{item.room}}"
   },
   {
    "type": "statusLight",
    "position": [
     0,
     3
    ],
    "span": [
     1,
     1
    ],
    "style": "badge",
    "defaultValue": "{{item.state}}",
    "statusColors": {
     "on": "#30D158",
     "off": "#8E8E93"
    }
   }
  ]
 },
 "defaultValue": [
  {
   "name": "Desk lamp",
   "room": "Office",
   "state": "on"
  },
  {
   "name": "Heater",
   "room": "Bath",
   "state": "off"
  },
  {
   "name": "Fan",
   "room": "Bedroom",
   "state": "on"
  }
 ],
 "sync": [
  {
   "method": "meshsocket",
   "type": "listen",
   "event": "broadcast",
   "filter": {
    "msg_type": "devices"
   },
   "valuePath": "rows"
  }
 ]
}
```

Looks like: a card titled Devices with three rows, each a name over its room and a small on or off badge at the right.

### A card list

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
 "type": "cardList",
 "id": "plants",
 "position": [
  0,
  0
 ],
 "span": [
  6,
  4
 ],
 "label": "Plants",
 // two cards across
 "cardColumns": 2,
 "cardStyle": "glass",
 // the row template: one group drawn once per row of data
 "itemTemplate": {
  // the template's own grid; scale auto fits it to one card
  "grid": {
   "columns": 4,
   "rows": 3,
   "scale": "auto"
  },
  "children": [
   {
    "type": "label",
    "position": [
     0,
     0
    ],
    "span": [
     1,
     4
    ],
    // {{item.<field>}} is filled from each row
    "text": "{{item.name}}"
   },
   {
    "type": "progressRing",
    "position": [
     1,
     0
    ],
    "span": [
     2,
     4
    ],
    "progressStyle": "bar",
    "min": 0,
    "max": 100,
    "unit": "%",
    "defaultValue": "{{item.moisture}}"
   }
  ]
 },
 // rows to show before the hub sends its own
 "defaultValue": [
  {
   "name": "Fern",
   "moisture": 64
  },
  {
   "name": "Basil",
   "moisture": 31
  },
  {
   "name": "Fig",
   "moisture": 52
  },
  {
   "name": "Aloe",
   "moisture": 18
  }
 ],
 "sync": [
  {
   "method": "meshsocket",
   "type": "listen",
   "event": "broadcast",
   "filter": {
    "msg_type": "plants"
   },
   "valuePath": "rows"
  }
 ]
}
```

Looks like: two columns of cards in the glass look, each a plant's name over a moisture bar.

### A carousel of panels

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
 "type": "carousel",
 "id": "weather",
 "position": [
  0,
  0
 ],
 "span": [
  3,
  4
 ],
 // each panel is a group: a page you swipe to
 "panels": [
  {
   // first page: the reading and the sky
   "id": "wx-now",
   "label": "Now",
   "position": [
    0,
    0
   ],
   "grid": {
    "columns": 4,
    "rows": 3
   },
   "children": [
    {
     "type": "statTile",
     "id": "wx-temp",
     "position": [
      0,
      0
     ],
     "span": [
      3,
      2
     ],
     "label": "Outside, °C",
     "formatValue": "decimal:0",
     "defaultValue": [
      11,
      12,
      14,
      15
     ],
     "sync": [
      {
       "method": "meshsocket",
       "type": "listen",
       "event": "broadcast",
       "filter": {
        "msg_type": "weather"
       },
       "valuePath": "temp_c"
      }
     ]
    },
    {
     "type": "symbol",
     "id": "wx-sky",
     "position": [
      0,
      2
     ],
     "span": [
      3,
      2
     ],
     "label": "Sky",
     "hideLabel": true,
     "systemName": "cloud.sun.fill",
     "defaultValue": "cloud.sun.fill",
     "sync": [
      {
       "method": "meshsocket",
       "type": "listen",
       "event": "broadcast",
       "filter": {
        "msg_type": "weather"
       },
       "valuePath": "symbol"
      }
     ]
    }
   ]
  },
  {
   // second page: the rain chart
   "id": "wx-rain",
   "label": "Rain",
   "position": [
    0,
    0
   ],
   "grid": {
    "columns": 4,
    "rows": 3
   },
   "children": [
    {
     "type": "chart",
     "id": "wx-rain-chart",
     "position": [
      0,
      0
     ],
     "span": [
      3,
      4
     ],
     "label": "Rain next hours, mm",
     "defaultValue": {
      "categories": [
       "13",
       "14",
       "15",
       "16",
       "17"
      ],
      "series": [
       {
        "name": "Rain",
        "type": "bar",
        "values": [
         0,
         0.4,
         1.2,
         0.6,
         0
        ]
       }
      ]
     }
    }
   ]
  }
 ]
}
```

Looks like: a card three rows tall showing the temperature and a sky symbol; swiping shows the rain chart; dots
under it say which page is showing.

### An accordion

```json
{
 "type": "accordion",
 "id": "rooms-acc",
 "position": [
  0,
  0
 ],
 "span": [
  6,
  4
 ],
 "panels": [
  {
   "id": "acc-kitchen",
   "label": "Kitchen",
   "position": [
    0,
    0
   ],
   "grid": {
    "columns": 4,
    "rows": 2,
    "rowHeight": 76
   },
   "children": [
    {
     "type": "toggle",
     "id": "acc-k-light",
     "position": [
      0,
      0
     ],
     "span": [
      1,
      2
     ],
     "label": "Light",
     "defaultValue": false,
     "action": {
      "method": "meshsocket",
      "mode": "broadcast",
      "event": "broadcast_request",
      "payload": {
       "msg_type": "light",
       "room": "kitchen",
       "on": "{{value}}"
      }
     }
    },
    {
     "type": "slider",
     "id": "acc-k-dim",
     "position": [
      0,
      2
     ],
     "span": [
      1,
      2
     ],
     "label": "Brightness, %",
     "min": 0,
     "max": 100,
     "formatValue": "decimal",
     "defaultValue": 60,
     "action": {
      "method": "meshsocket",
      "mode": "broadcast",
      "event": "broadcast_request",
      "payload": {
       "msg_type": "dim",
       "room": "kitchen",
       "level": "{{value}}"
      }
     }
    }
   ]
  },
  {
   "id": "acc-hall",
   "label": "Hall",
   "position": [
    0,
    0
   ],
   "grid": {
    "columns": 4,
    "rows": 1,
    "rowHeight": 76
   },
   "children": [
    {
     "type": "toggle",
     "id": "acc-h-light",
     "position": [
      0,
      0
     ],
     "span": [
      1,
      2
     ],
     "label": "Light",
     "defaultValue": true,
     "action": {
      "method": "meshsocket",
      "mode": "broadcast",
      "event": "broadcast_request",
      "payload": {
       "msg_type": "light",
       "room": "hall",
       "on": "{{value}}"
      }
     }
    }
   ]
  }
 ]
}
```

Looks like: two headers, Kitchen and Hall; opening Kitchen shows its light switch and brightness slider side by side.

### A flip card

```json
{
 "type": "flipCard",
 "id": "word",
 "position": [
  0,
  0
 ],
 "span": [
  3,
  4
 ],
 "defaultValue": 0,
 "panels": [
  {
   "id": "word-front",
   "label": "Spanish",
   "position": [
    0,
    0
   ],
   "grid": {
    "columns": 1,
    "rows": 1
   },
   "children": [
    {
     "type": "label",
     "id": "word-es",
     "position": [
      0,
      0
     ],
     "text": "la ventana",
     "style": "title"
    }
   ]
  },
  {
   "id": "word-back",
   "label": "English",
   "position": [
    0,
    0
   ],
   "grid": {
    "columns": 1,
    "rows": 1
   },
   "children": [
    {
     "type": "label",
     "id": "word-en",
     "position": [
      0,
      0
     ],
     "text": "the window",
     "style": "title"
    }
   ]
  }
 ]
}
```

Looks like: a card with "la ventana" in large type; tapping turns it over to "the window".

### A long-press group

```json
{
 "type": "button",
 "id": "lights",
 "position": [
  0,
  0
 ],
 "span": [
  1,
  2
 ],
 "label": "Lights",
 "action": {
  "method": "meshsocket",
  "mode": "broadcast",
  "event": "broadcast_request",
  "payload": {
   "msg_type": "lights",
   "toggle": true
  }
 },
 "longPressGroup": {
  "id": "lights-menu",
  "label": "Lights",
  "position": [
   0,
   0
  ],
  "grid": {
   "columns": 2,
   "rows": 1
  },
  "children": [
   {
    "type": "button",
    "id": "lights-on",
    "position": [
     0,
     0
    ],
    "label": "All on",
    "action": {
     "method": "meshsocket",
     "mode": "broadcast",
     "event": "broadcast_request",
     "payload": {
      "msg_type": "lights",
      "on": true
     }
    }
   },
   {
    "type": "button",
    "id": "lights-off",
    "position": [
     0,
     1
    ],
    "label": "All off",
    "action": {
     "method": "meshsocket",
     "mode": "broadcast",
     "event": "broadcast_request",
     "payload": {
      "msg_type": "lights",
      "on": false
     }
    }
   }
  ]
 }
}
```

Looks like: a Lights button that toggles on tap; holding it raises a small frosted card with All on and All off.

### Dynamic tabs

The hub adds a whole tab while the layout is open: list one `event` per tab it may send in `dynamicTabs`, and the hub
broadcasts a tab (`title`, `icon`, `grid`, `children`) with that event as its `msg_type`. Here, one tab per printer.

```json
{
  "name": "Print room",
  "headerTitle": "PRINT ROOM · LIVE",
  "version": 1,
  "accentColor": "#5AC8FA",
  "appearance": {"colorScheme": "dark"},
  "theme": {
    "accentColor": "#5AC8FA",
    "dark": {
      "pageBackground": "#0B1220",
      "surfacePrimary": "#FFFFFF14",
      "borderColor": "#FFFFFF1F",
      "foregroundColor": "#EAF2FF",
      "secondaryColor": "#EAF2FFA6",
      "tertiaryColor": "#EAF2FFA6"
    }
  },
  "dynamicTabs": [{"event": "printer_mk4"}, {"event": "printer_mini"}],
  "tabs": [
    {
      "title": "Room",
      "icon": "printer.fill",
      "grid": {"columns": 4, "rows": 10},
      "children": [
        {
          "type": "statTile",
          "id": "pr-jobs",
          "position": [0, 0],
          "span": [2, 2],
          "label": "Jobs today",
          "formatValue": "decimal:0",
          "defaultValue": [1, 3, 4, 6],
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {"msg_type": "room"},
              "valuePath": "jobs"
            }
          ]
        },
        {
          "type": "statusLight",
          "id": "pr-door",
          "position": [0, 2],
          "span": [2, 2],
          "label": "Enclosure",
          "style": "badge",
          "statusColors": {"closed": "#30D158", "open": "#FF9F0A"},
          "defaultValue": "closed",
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {"msg_type": "room"},
              "valuePath": "door"
            }
          ]
        }
      ]
    }
  ]
}
```

The hub's message that adds the MK4's tab (a message, not a layout):

```text
{"msg_type": "printer_mk4", "title": "MK4", "icon": "cube.fill", "grid": {"columns": 4, "rows": 10}, "children": [{"type": "progressRing", "id": "mk4-progress", "position": [0, 0], "span": [3, 4], "label": "Benchy, PETG", "min": 0, "max": 100, "unit": "%", "defaultValue": 42}]}
```

Looks like: a Room tab with today's jobs and the enclosure badge; a MK4 tab appears with its print's progress ring
when the printer starts, and a Mini tab when that one does.

### Containers inside containers

A whole layout that nests three containers: a carousel of beds, each a panel (a group), one holding a card list whose
row template draws one card per crop.

```json
{
  "name": "Allotment",
  "headerTitle": "ALLOTMENT · PLOT 7",
  "version": 1,
  "accentColor": "#7BC86C",
  "appearance": {"colorScheme": "dark"},
  "theme": {
    "accentColor": "#7BC86C",
    "cornerRadius": 16,
    "fontDesign": "rounded",
    "dark": {
      "pageBackground": "#0F1A12",
      "surfacePrimary": "#FFFFFF14",
      "borderColor": "#FFFFFF1F",
      "foregroundColor": "#EEF6EA",
      "secondaryColor": "#EEF6EAA6",
      "tertiaryColor": "#EEF6EAA6"
    }
  },
  "tabs": [
    {
      "title": "Plot",
      "icon": "leaf.fill",
      "grid": {"columns": 4, "rows": 10},
      "children": [
        {
          "type": "statTile",
          "id": "al-soil",
          "position": [0, 0],
          "span": [2, 2],
          "label": "Soil moisture",
          "unit": "%",
          "formatValue": "decimal:0",
          "defaultValue": [48, 44, 41, 39],
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {"msg_type": "plot"},
              "valuePath": "soil"
            }
          ]
        },
        {
          "type": "statusLight",
          "id": "al-tap",
          "position": [0, 2],
          "span": [2, 2],
          "label": "Water butt",
          "style": "badge",
          "statusColors": {"full": "#7BC86C", "low": "#F2C14E", "empty": "#E5484D"},
          "defaultValue": "low",
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {"msg_type": "plot"},
              "valuePath": "butt"
            }
          ]
        },
        {
          "type": "carousel",
          "id": "al-beds",
          "position": [2, 0],
          "span": [6, 4],
          "panels": [
            {
              "id": "al-bed-a",
              "label": "Bed A",
              "position": [0, 0],
              "grid": {"columns": 4, "rows": 6},
              "children": [
                {
                  "type": "label",
                  "id": "al-a-title",
                  "position": [0, 0],
                  "span": [1, 4],
                  "text": "Bed A, roots",
                  "subtitle": "Sown 14 March"
                },
                {
                  "type": "cardList",
                  "id": "al-a-crops",
                  "position": [1, 0],
                  "span": [5, 4],
                  "label": "Crops",
                  "cardColumns": 2,
                  "cardStyle": "glass",
                  "itemTemplate": {
                    "grid": {"columns": 4, "rows": 3, "scale": "auto"},
                    "children": [
                      {"type": "label", "position": [0, 0], "span": [1, 4], "text": "{{item.name}}"},
                      {
                        "type": "progressRing",
                        "position": [1, 0],
                        "span": [2, 4],
                        "progressStyle": "bar",
                        "min": 0,
                        "max": 100,
                        "unit": "%",
                        "defaultValue": "{{item.grown}}"
                      }
                    ]
                  },
                  "defaultValue": [
                    {"name": "Carrots", "grown": 60},
                    {"name": "Beetroot", "grown": 45},
                    {"name": "Parsnips", "grown": 20},
                    {"name": "Onions", "grown": 75}
                  ],
                  "sync": [
                    {
                      "method": "meshsocket",
                      "type": "listen",
                      "event": "broadcast",
                      "filter": {"msg_type": "bed_a"},
                      "valuePath": "crops"
                    }
                  ]
                }
              ]
            },
            {
              "id": "al-bed-b",
              "label": "Bed B",
              "position": [0, 0],
              "grid": {"columns": 4, "rows": 6},
              "children": [
                {
                  "type": "label",
                  "id": "al-b-title",
                  "position": [0, 0],
                  "span": [1, 4],
                  "text": "Bed B, beans",
                  "subtitle": "Canes up 2 May"
                },
                {
                  "type": "chart",
                  "id": "al-b-height",
                  "position": [1, 0],
                  "span": [5, 4],
                  "label": "Height this week, cm",
                  "defaultValue": {
                    "categories": ["Mon", "Tue", "Wed", "Thu", "Fri"],
                    "series": [{"name": "Beans", "type": "line", "values": [42, 45, 49, 52, 56]}]
                  },
                  "sync": [
                    {
                      "method": "meshsocket",
                      "type": "listen",
                      "event": "broadcast",
                      "filter": {"msg_type": "bed_b"},
                      "valuePath": "height"
                    }
                  ]
                }
              ]
            }
          ]
        },
        {
          "type": "button",
          "id": "al-water",
          "position": [8, 0],
          "span": [1, 4],
          "label": "Water both beds",
          "action": {
            "method": "meshsocket",
            "mode": "broadcast",
            "event": "broadcast_request",
            "payload": {"msg_type": "water", "beds": "all"}
          }
        }
      ]
    }
  ]
}
```

Looks like: soil moisture and the water butt badge side by side at the top; below, a six-row card you swipe between
Bed A (two columns of crop cards, each a name over a growth bar) and Bed B (a line chart of bean height); a
full-width Water both beds button at the bottom.

## Mistakes models make

- **A carousel, accordion or flip card with no panels.** It draws an empty card.
- **A row template that uses fields the rows don't have** (`{{item.title}}` when the rows say `name`).
- **A card list with no `defaultValue`.** It is blank until data arrives.
- **Many separate groups for rows of the same shape.** One list or card list with a template does it, and grows with
  the data.
- **A carousel for things someone compares.** Pages hide each other; put compared things side by side.

## Field depth

- [[carousel]], [[accordion]], [[flip-card]]: panels and their options.
- [[list]], [[cardList]]: `itemTemplate`, rows, search and paging.
- [[group-def]]: `expand`.
- [[long-press]]: `longPressGroup` and `longPressAction`.
- [[layout-config]]: `dynamicTabs`.

## Through the connector

The `list` part kind makes a card list from a store or source; the builder fills it. A list, carousel, accordion or flip card comes from a spec part with `control` (its `type`) and `options` holding its `panels` or `itemTemplate`, checked against the control doc. Change one later with `change_layout` `{op:'set', id:'<id>', field:'itemTemplate', value:{...}}` (or `panels`). `{op:'add_part', ...}` adds only a kind's default control.
