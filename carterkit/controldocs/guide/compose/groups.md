---
id: groups
title: Groups
answers: ["how do I group controls", "static or dynamic group", "make a group smaller", "how do I theme one group", "what is a side strip", "how do I make a card open up", "how do I make a form", "card inside a card"]
words: [group, card, static group, dynamic group, scale, glass]
see: [containers, layout-tree, grid-and-sizes, colour-map]
---
# Groups

A group is one card that holds two to six related controls on its own grid. Groups are how a tab stops looking like
a pile of controls: they give related things one title, one card and one place.

## Use it for

- Two to six controls about one thing: a room, a device, a person, a reading and its setting.
- Controls that share a title, a colour, a visibility rule or a "tap to open" page.
- Several small readings drawn smaller than the tab's grid allows (a scaled group).
- Content the hub decides at runtime (a dynamic group).
- A form: inputs that are saved together by one button.

## Pick something else when

- **One control.** It already draws its own card; a group around it only adds a second edge.
- **Rows of the same shape** (devices, plants, tasks). Use a list or a card list with a row template: one template,
  any number of rows (see [[containers]]).
- **More than fits** (several screens of controls). Use a carousel, an accordion or a second tab (see [[containers]]).

## How it works

### Inner grid

A group has `grid` (`columns`, `rows`) like a tab, and its `children` are placed on it: positions count from the
group's own top left. Its `span` on the tab is separate: a group 4 rows tall on the tab can hold a 4 × 4 grid or a
2 × 8 one. Choose the inner grid by what the group holds, then the span by how much room that needs at the size you
want (see Scale).

### Static and dynamic groups

A **static** group's children are written in the layout. A **dynamic** group (`"dynamic": "<msg_type>"`) has its
children replaced while the layout runs: the hub sends a message with that `msg_type` and a `children` array, and the
group draws those instead. Give a dynamic group a child in the file anyway (a label that says "Nothing playing"),
so it shows something before the hub speaks. The editor calls a dynamic group a "Live group".

### Scale

`grid.scale` draws everything inside the group smaller or larger: 0.3 to 1.5, or `"auto"`, which takes the factor
from the group's shape (the smaller of span rows ÷ grid rows and span columns ÷ grid columns, at most 1). Text,
padding, corners and control parts scale together, so a scaled group looks like a miniature, not a shrunken picture;
touch targets stay 44 pt. Use it to fit four small readings into two rows, or a row of three controls into one page
row. Gauges, rings and charts already fit their cells, so scale matters most for labels, buttons and inputs.

### Its own look

A group draws a card from the theme, with the glass material when the theme sets `blurEnabled` (`surfacePrimary`, `borderColor`, `borderWidth`, `cornerRadius`,
`cardPadding`). `theme` on the group overrides those for this card only (see [[colour-map]] for every key).
`hideBackground: true` drops the card: the controls sit straight on the page (a side strip of buttons, a header line).

### Side strip

A group whose grid sets `"scroll": "horizontal"` holds more children than its `columns` and scrolls them sideways;
each child keeps its own span. `snap` (`none`, `item`, `page`) and `peek` (0 to 0.3, how much of the next item shows)
shape where it rests. With `hideBackground` it sits on the page with no card.

### Opening up: expand

`expand` lets a person open the group into a full-screen page or a sheet (`style`). Tapping the card (or holding it,
`trigger`) grows it into the `expand.grid`: each `children` entry either places one of the group's controls
(`{"ref": "<child id>", "position", "span"}`), live values and all, or adds a control only the open page has. Use it
for "the reading on the tab, the history when you tap it".

### Taps, forms, pulses and rules

- `action` on the group makes the whole card tappable (a tap no child takes).
- `form` turns the card into a form: its inputs write a draft, a `"role": "submit"` button sends it once
  (`submit`), and `afterSubmit` clears or keeps the entries. Give the form's grid `rowHeight` 76 so labelled inputs
  fit one row.
- `pulse` flashes a ring around the card when a hub message arrives (keep `spread` at 0.1 or less).
- `visible` and `enabled` take a condition, so a whole card appears or locks with one rule (see [[states]]).

### Nesting

A group can hold a group, one level deep in practice. Don't nest cards: the inner group sets `hideBackground`, or
becomes a plain row of controls inside the outer card.

## Where its colours show

The card is `surfacePrimary` with a `borderColor` edge `borderWidth` wide and `cornerRadius` corners; `cardPadding`
is the space inside it. Its `label` is drawn in `secondaryColor` above the children. A group `theme` changes these for
this card and everything inside it; a control's own `theme` or `tint` wins over the group's (see [[colour-map]]).

## Sizes that work

- A group's rows on the tab: enough for what it holds at the scale you set, plus its title (about one row of 64 pt
  for every row of content at scale 1).
- Labelled inputs inside a group still need 2 rows each, or a group grid with `rowHeight` 76.
- Four small readings: a 2-row group with an 8 × 4 grid at `scale: "auto"` (each reading drawn at half size).

## Examples

### A static group

A bedroom card: the lamp switch and the temperature side by side, the blinds below.

```json
{
 "type": "group",
 "id": "bed",
 "position": [
  0,
  0
 ],
 "span": [
  4,
  4
 ],
 "label": "Bedroom",
 "grid": {
  "columns": 4,
  "rows": 4
 },
 "children": [
  {
   "type": "toggle",
   "id": "bed-lamp",
   "position": [
    0,
    0
   ],
   "span": [
    2,
    2
   ],
   "label": "Lamp",
   "defaultValue": true,
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "lamp",
     "on": "{{value}}"
    }
   },
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "bedroom"
     },
     "valuePath": "lamp"
    }
   ]
  },
  {
   "type": "statTile",
   "id": "bed-temp",
   "position": [
    0,
    2
   ],
   "span": [
    2,
    2
   ],
   "label": "Temperature, °C",
   "formatValue": "decimal:1",
   "defaultValue": [
    19.8,
    20.1,
    20.4,
    20.6
   ],
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "bedroom"
     },
     "valuePath": "temp_c"
    }
   ]
  },
  {
   "type": "slider",
   "id": "bed-blinds",
   "position": [
    2,
    0
   ],
   "span": [
    2,
    4
   ],
   "label": "Blinds, %",
   "min": 0,
   "max": 100,
   "step": 10,
   "formatValue": "decimal",
   "defaultValue": 40,
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "blinds",
     "level": "{{value}}"
    }
   },
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "bedroom"
     },
     "valuePath": "blinds"
    }
   ]
  }
 ]
}
```

Looks like: one card titled Bedroom, four rows tall: a Lamp switch and a temperature reading in the top half, a
full-width Blinds slider in the bottom half.

### A dynamic group

What is playing, decided by the hub. The label shows until the first message arrives.

```json
{
 "type": "group",
 "id": "now",
 "position": [
  0,
  0
 ],
 "span": [
  3,
  4
 ],
 "label": "Now playing",
 "grid": {
  "columns": 4,
  "rows": 3
 },
 "dynamic": "now_playing",
 "children": [
  {
   "type": "label",
   "id": "now-title",
   "position": [
    0,
    0
   ],
   "span": [
    2,
    4
   ],
   "text": "Nothing playing",
   "subtitle": "Start something on any speaker"
  }
 ]
}
```

The hub then sends (a message, not a layout):

```text
{
 "msg_type": "now_playing",
 "children": [
  {
   "type": "label",
   "id": "np-title",
   "position": [
    0,
    0
   ],
   "span": [
    2,
    4
   ],
   "text": "Blue in Green",
   "subtitle": "Miles Davis · Kind of Blue"
  },
  {
   "type": "progressRing",
   "id": "np-pos",
   "position": [
    2,
    0
   ],
   "span": [
    1,
    4
   ],
   "progressStyle": "bar",
   "min": 0,
   "max": 337,
   "defaultValue": 128
  }
 ]
}
```

Looks like: a card titled Now playing showing "Nothing playing" until music starts, then the song and artist over a
thin progress bar.

### A smaller group

Four room temperatures in two rows, each drawn at half size.

```json
{
 "type": "group",
 "id": "rooms",
 "position": [
  0,
  0
 ],
 "span": [
  2,
  4
 ],
 "label": "Rooms, °C",
 "grid": {
  "columns": 8,
  "rows": 4,
  "scale": "auto"
 },
 "children": [
  {
   "type": "statTile",
   "id": "rm-hall",
   "position": [
    0,
    0
   ],
   "span": [
    4,
    2
   ],
   "label": "Hall",
   "formatValue": "decimal:1",
   "defaultValue": [
    20.0,
    20.3,
    20.6
   ],
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "rooms"
     },
     "valuePath": "hall"
    }
   ]
  },
  {
   "type": "statTile",
   "id": "rm-kitchen",
   "position": [
    0,
    2
   ],
   "span": [
    4,
    2
   ],
   "label": "Kitchen",
   "formatValue": "decimal:1",
   "defaultValue": [
    20.4,
    20.7,
    21.0
   ],
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "rooms"
     },
     "valuePath": "kitchen"
    }
   ]
  },
  {
   "type": "statTile",
   "id": "rm-office",
   "position": [
    0,
    4
   ],
   "span": [
    4,
    2
   ],
   "label": "Office",
   "formatValue": "decimal:1",
   "defaultValue": [
    20.8,
    21.1,
    21.400000000000002
   ],
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "rooms"
     },
     "valuePath": "office"
    }
   ]
  },
  {
   "type": "statTile",
   "id": "rm-bath",
   "position": [
    0,
    6
   ],
   "span": [
    4,
    2
   ],
   "label": "Bath",
   "formatValue": "decimal:1",
   "defaultValue": [
    21.2,
    21.5,
    21.8
   ],
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "rooms"
     },
     "valuePath": "bath"
    }
   ]
  }
 ]
}
```

Looks like: one card two rows tall with four small readings side by side, each with its trend line.

### One group in its own colours

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
 "type": "group",
 "id": "alarm",
 "position": [
  0,
  0
 ],
 "span": [
  2,
  4
 ],
 "label": "Smoke alarm",
 "grid": {
  "columns": 4,
  "rows": 2
 },
 // a group's own theme: only this card changes; the rest of the layout keeps the layout theme
 "theme": {
  // the card's fill: the alarm red at about 14% so text stays readable on it
  "surfacePrimary": "#FF453A24",
  // the card's edge in full red: the one place this colour is strong
  "borderColor": "#FF453A",
  "borderWidth": 1
 },
 "children": [
  {
   "type": "statusLight",
   "id": "alarm-state",
   "position": [
    0,
    0
   ],
   "span": [
    2,
    4
   ],
   "label": "Kitchen",
   "style": "badge",
   // the status colours are information (clear, smoke), not decoration
   "statusColors": {
    "clear": "#30D158",
    "smoke": "#FF453A"
   },
   "defaultValue": "clear",
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "alarm"
     },
     "valuePath": "kitchen"
    }
   ]
  }
 ]
}
```

Looks like: a faint red card with a red edge titled Smoke alarm, a green Clear badge inside; every other card on the
tab keeps the layout's look.

### A side strip

Scenes to scroll through, on the page with no card.

```json
{
 "type": "group",
 "id": "scenes",
 "position": [
  0,
  0
 ],
 "span": [
  1,
  4
 ],
 "hideBackground": true,
 "grid": {
  "columns": 4,
  "rows": 1,
  "scroll": "horizontal",
  "snap": "item",
  "peek": 0.15
 },
 "children": [
  {
   "type": "button",
   "id": "sc-morning",
   "position": [
    0,
    0
   ],
   "span": [
    1,
    2
   ],
   "label": "Morning",
   "icon": "sunrise",
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "scene",
     "name": "morning"
    }
   }
  },
  {
   "type": "button",
   "id": "sc-cook",
   "position": [
    0,
    2
   ],
   "span": [
    1,
    2
   ],
   "label": "Cook",
   "icon": "frying.pan",
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "scene",
     "name": "cook"
    }
   }
  },
  {
   "type": "button",
   "id": "sc-film",
   "position": [
    0,
    4
   ],
   "span": [
    1,
    2
   ],
   "label": "Film",
   "icon": "film",
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "scene",
     "name": "film"
    }
   }
  },
  {
   "type": "button",
   "id": "sc-read",
   "position": [
    0,
    6
   ],
   "span": [
    1,
    2
   ],
   "label": "Read",
   "icon": "book",
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "scene",
     "name": "read"
    }
   }
  },
  {
   "type": "button",
   "id": "sc-night",
   "position": [
    0,
    8
   ],
   "span": [
    1,
    2
   ],
   "label": "Night",
   "icon": "moon.stars",
   "action": {
    "method": "meshsocket",
    "mode": "broadcast",
    "event": "broadcast_request",
    "payload": {
     "msg_type": "scene",
     "name": "night"
    }
   }
  }
 ]
}
```

Looks like: one row of scene buttons with icons, two visible at a time and the next peeking in at the right edge.

### A form

```json
{
 "type": "group",
 "id": "log",
 "position": [
  0,
  0
 ],
 "span": [
  5,
  4
 ],
 "label": "Log a walk",
 "grid": {
  "columns": 2,
  "rows": 3,
  "rowHeight": 76
 },
 "form": {
  "fields": {
   "walk-km": {
    "required": true
   }
  },
  "afterSubmit": "clear",
  "submit": {
   "method": "meshsocket",
   "mode": "broadcast",
   "event": "broadcast_request",
   "payload": {
    "msg_type": "walk",
    "entry": "{{form}}"
   }
  }
 },
 "children": [
  {
   "type": "stepper",
   "id": "walk-km",
   "position": [
    0,
    0
   ],
   "span": [
    1,
    1
   ],
   "label": "Distance, km",
   "min": 0,
   "max": 30,
   "step": 0.5,
   "defaultValue": 3
  },
  {
   "type": "segmentedControl",
   "id": "walk-with",
   "position": [
    0,
    1
   ],
   "span": [
    1,
    1
   ],
   "label": "With",
   "options": [
    "alone",
    "dog",
    "family"
   ],
   "optionLabels": [
    "Alone",
    "Dog",
    "Family"
   ],
   "defaultValue": "dog"
  },
  {
   "type": "textInput",
   "id": "walk-note",
   "position": [
    1,
    0
   ],
   "span": [
    1,
    2
   ],
   "label": "Note",
   "placeholder": "Where did you go?"
  },
  {
   "type": "button",
   "id": "walk-save",
   "position": [
    2,
    0
   ],
   "span": [
    1,
    2
   ],
   "label": "Save walk",
   "role": "submit"
  }
 ]
}
```

Looks like: a card titled Log a walk with a distance stepper and a three-way With switch, a note field under them and
a full-width Save walk button.

### A card that opens up

```json
{
 "type": "group",
 "id": "tank",
 "position": [
  0,
  0
 ],
 "span": [
  2,
  4
 ],
 "label": "Water tank",
 "grid": {
  "columns": 4,
  "rows": 2
 },
 "expand": {
  "trigger": "tap",
  "style": "sheet",
  "title": "Water tank",
  "grid": {
   "columns": 4,
   "rows": 6
  },
  "children": [
   {
    "ref": "tank-level",
    "position": [
     0,
     0
    ],
    "span": [
     3,
     4
    ]
   },
   {
    "type": "chart",
    "id": "tank-week",
    "position": [
     3,
     0
    ],
    "span": [
     3,
     4
    ],
    "label": "Level this week, %",
    "defaultValue": {
     "categories": [
      "Mon",
      "Tue",
      "Wed",
      "Thu",
      "Fri",
      "Sat",
      "Sun"
     ],
     "series": [
      {
       "name": "Level",
       "type": "line",
       "values": [
        80,
        76,
        71,
        90,
        86,
        81,
        78
       ]
      }
     ]
    }
   }
  ]
 },
 "children": [
  {
   "type": "progressRing",
   "id": "tank-level",
   "position": [
    0,
    0
   ],
   "span": [
    2,
    4
   ],
   "label": "Level",
   "progressStyle": "bar",
   "min": 0,
   "max": 100,
   "unit": "%",
   "defaultValue": 78,
   "sync": [
    {
     "method": "meshsocket",
     "type": "listen",
     "event": "broadcast",
     "filter": {
      "msg_type": "tank"
     },
     "valuePath": "level"
    }
   ]
  }
 ]
}
```

Looks like: a one-row level bar in a card titled Water tank; tapping it raises a sheet with the level large at the
top and the week's chart under it.

## Mistakes models make

- **A group around a single control.** Two edges, no gain. Leave the control on the tab.
- **A group as wide as the tab for two small readings.** Span it by what it holds.
- **Cards inside cards.** The inner group sets `hideBackground` or goes away.
- **A dynamic group with no children in the file.** It is blank until the hub speaks; give it one placeholder label.
- **Labelled inputs one row tall inside a form.** Use `rowHeight` 76 on the form's grid or 2 rows each.
- **A different colour for every group.** Colour a group only when the colour means something (an alarm, a person).

## Field depth

- [[group-def]]: every group key, including `expand`, `dynamic` decks and `pulse`.
- [[grid-dimensions]]: `scale`, `scroll`, `snap`, `peek`, `rowHeight`.
- [[form]]: forms in full.
- [[visibility]]: `visible` and `enabled` conditions.

## Through the connector

`build_layout` does not make groups: a spec section becomes a header line and its parts. Add a group with
`change_layout` `{op:'add_part', tab:'<tab title>', part:{kind:'group', label:'Bedroom', span:[4, 4], grid:{columns:4, rows:4},
children:[...]}}`; a group part takes `label`, `span`, `grid` (with `scale`), `children`, `expand`, `action` and
`hideBackground`. Put more into it with `{op:'add_part', into:'<group id>', part:{...}}`, and change one of its keys
with `{op:'set', id:'<group id>', field:'grid', value:{...}}`. The `form` snippet turns inputs and a button into a
form in one step.
