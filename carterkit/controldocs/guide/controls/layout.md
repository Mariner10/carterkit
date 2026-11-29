---
id: layout
title: Layout
answers: ["how do I group controls", "how do I add space between controls", "how do I draw a line between sections", "sections that open and close", "pages to swipe through", "two sides of one thing", "accordion or carousel", "group or spacer or divider"]
words: [group, container, panel, card, grid, span, row]
see: [start, words, groups, containers, grid-and-sizes, colour-map, layout-tree]
---
# Layout

Layout controls draw no reading and take no input: they shape the page. A divider and a spacer organise a tab; a group
holds controls together; an accordion, a carousel and a flip card hold several panels in one place. The full guides
are [[groups]] and [[containers]]; this page tells the six apart and shows each in use.

## Use it for

- Two to six controls about one thing, in one titled card: `group`.
- Sections that open and close: `accordion`.
- Pages to swipe through: `carousel`.
- Two sides of one thing (a reading and its settings, a question and its answer): `flipCard`.
- A line between sections: `divider`, with an optional title.
- Room between things, or pushing a control along a row: `spacer`.

## Pick something else when

- **A few controls with no shared title.** Place them on the tab's grid; a group around them only adds a second edge
  (see [[groups]]).
- **Many rows of the same shape.** A list or card list with a row template, not a carousel of near-identical panels
  (see [[containers]]).
- **More controls than one tab holds.** A second tab (see [[layout-tree]]).
- **A gap between two cards.** Leave a cell empty before reaching for a `spacer`: an empty cell already is one.
- **A heading.** A label with a large size; a `divider` with a `label` is a rule with a title, not a heading.

## How it works

<!-- generated:members:Layout -->
| Control | Type | What it is | Default span | Colours | Sends / shows |
|---|---|---|---|---|---|
| Accordion | `accordion` | Headings that open and close | 3 × 2 | title, chevron | sends value (number); shows value (number) |
| Carousel | `carousel` | Swipe between pages | 3 × 2 | title, current, indicator | sends value (number); shows value (number) |
| Divider | `divider` | A line between sections | 1 × 4 | line | sends nothing; shows nothing |
| Flip Card | `flipCard` | Two sides: tap to flip | 2 × 2 | title | sends value (number); shows value (number) |
| Group Definition | `group` | A card that holds controls together | 3 × 2 | — | sends tap (string); shows nothing |
| Spacer | `spacer` | An empty gap | 1 × 1 | — | sends nothing; shows nothing |
<!-- /generated:members:Layout -->

### Group, spacer or divider

| | `group` | `spacer` | `divider` |
|---|---|---|---|
| Draws | a card with a title and children | nothing | a line, dashed or solid, with an optional centred title |
| Holds controls | yes, on its own grid | no | no |
| Use it to | keep related controls together | keep a cell empty on purpose | mark a change of topic |
| Default size | `[3, 2]` | `[1, 1]` | `[1, 4]` |

A `spacer` takes only `type`, `id`, `position` and `span`. Prefer an empty cell; use a spacer when a later edit might
fill it, or when the layout should read as deliberate.

### The containers: accordion, carousel, flip card

All three take `panels`: an array of groups, each with an `id`, a `label`, `position` `[0, 0]`, its own `grid` and
`children`. What differs is how a person reaches a panel.

| | `accordion` | `carousel` | `flipCard` |
|---|---|---|---|
| A panel is | a section with a heading | a page | a face |
| Moving between | tap a heading; one open (`single`) or several (`multi`) | swipe; `paged`, `coverflow` or `deck` | tap or hold to turn it over |
| Panels | any number | any number, or one per row with `itemsFrom` | two |
| Shows | all headings, one body | one page and its marks | one face |
| Value | the open section's index (`-1` = none) | the page index | the face index |

Pick the accordion when people want to see every heading. Pick the carousel when pages are equals, such as scenes,
tips or cards. Pick the flip card for a front and back of one thing. A `group` with `expand` is a fourth way: a card
that opens into a page (see [[groups]]). The full comparison, with list and card list, is in [[containers]].

## Works with

- A `group` holding a toggle, a slider and a label: one room's lights (see [[inputs]]).
- A `divider` with a `label` above each group, on a tab of three or four groups.
- An `accordion` whose sections each hold two or three labelled inputs.
- A `carousel` of cards, each with a readout, as a daily summary.
- A `flipCard` with a gauge on the front and buttons on the back.
- A `spacer` to push a button to the right end of a row.
- A `group` with `hideBackground` to hold a row of buttons with no card around it.

## Where its colours show

- [[group-def]]: the card is `surfacePrimary` with a `borderColor` edge; its `label` is `secondaryColor`. A group
  `theme` recolours that card and everything inside it (see [[groups]] and [[colour-map]]). It has no colour slots of
  its own.
- [[accordion]]: `title` (the section headings) and `chevron` (the arrows). The panel cards come from the theme
  (`surfacePrimary`, `borderWidth`, `cornerRadius`).
- [[carousel]]: `title`, `current` (the mark for this page) and `indicator` (the others).
- [[flip-card]]: `title`, the colour of the face titles.
- [[divider]]: `line`; `tint` sets it. Keep it neutral, a rule is not information.
- [[spacer]]: none; it draws nothing.

## Sizes that work

- **`group`:** rows for what it holds, plus a title (see [[groups]]).
- **`accordion`:** `[3, 2]` shut with 2 or 3 sections; it grows when sections open, so give it the height of its
  biggest open section or leave empty cells below it.
- **`carousel`:** `[3, 3]` for cards; `[3, 4]` for coverflow. Make every panel's content the same shape.
- **`flipCard`:** `[2, 2]` as a half-width card; `[3, 4]` when it holds a chart or a gauge. Hugging cards float in a
  taller cell, so size to the content.
- **`divider`:** `[1, 4]`, one row across the full width.
- **`spacer`:** the size of the gap, in cells.
- Labelled inputs inside an accordion or form panel need 2 rows, or `rowHeight` 76 on the panel's grid.

## Examples

### Settings that open and close

Display and network settings, one section open at a time.

```json
{
  "type": "accordion",
  "id": "set-acc",
  "position": [0, 0],
  "span": [4, 4],
  "accordionMode": "single",
  "expandedIndex": 0,
  "panels": [
    {
      "id": "set-display",
      "label": "Display",
      "position": [0, 0],
      "grid": { "columns": 2, "rows": 1, "rowHeight": 76 },
      "children": [
        { "type": "slider", "id": "set-bright", "position": [0, 0], "span": [1, 2], "label": "Brightness", "min": 0, "max": 100, "defaultValue": 70 }
      ]
    },
    {
      "id": "set-net",
      "label": "Network",
      "position": [0, 0],
      "grid": { "columns": 2, "rows": 1, "rowHeight": 76 },
      "children": [
        { "type": "toggle", "id": "set-wifi", "position": [0, 0], "span": [1, 1], "label": "Wi-Fi", "defaultValue": true },
        { "type": "toggle", "id": "set-bt", "position": [0, 1], "span": [1, 1], "label": "Bluetooth", "defaultValue": false }
      ]
    }
  ]
}
```

Looks like: a card with two headings; Display is open with a brightness slider at 70, Network is shut.

### A front and a back

A reading on the front, its actions on the back.

```json
{
  "type": "flipCard",
  "id": "pump-flip",
  "position": [0, 0],
  "span": [2, 2],
  "flipAxis": "horizontal",
  "defaultValue": 0,
  "panels": [
    {
      "id": "pump-front",
      "label": "Pump",
      "position": [0, 0],
      "grid": { "columns": 1, "rows": 1 },
      "children": [
        { "type": "gauge", "id": "pump-psi", "position": [0, 0], "label": "Pressure", "min": 0, "max": 100, "defaultValue": 42 }
      ]
    },
    {
      "id": "pump-back",
      "label": "Actions",
      "position": [0, 0],
      "grid": { "columns": 2, "rows": 1 },
      "children": [
        { "type": "button", "id": "pump-start", "position": [0, 0], "label": "Start", "icon": "play.fill" },
        { "type": "button", "id": "pump-stop", "position": [0, 1], "label": "Stop", "icon": "stop.fill" }
      ]
    }
  ]
}
```

Looks like: a half-width card showing a pressure gauge at 42; a tap turns it over to a Start and a Stop button.

### Title the next section

A titled rule between two groups, and a gap beside a button.

```json
[
  {
    "type": "divider",
    "id": "sec-rule",
    "position": [0, 0],
    "span": [1, 4],
    "label": "Advanced",
    "style": "dashed"
  },
  {
    "type": "spacer",
    "id": "sec-gap",
    "position": [1, 0],
    "span": [1, 2]
  },
  {
    "type": "button",
    "id": "sec-reset",
    "position": [1, 2],
    "span": [1, 2],
    "label": "Reset"
  }
]
```

Looks like: a dashed line with "Advanced" at its centre, and under it a Reset button on the right half of the row.

## Mistakes models make

- **A `group` around one control.** The control already draws a card, so you get two edges. Place it on the grid.
- **A `carousel` of near-identical rows.** Use a list or card list with a row template, which fills from data.
- **An `accordion` or `carousel` with no panels.** It draws an empty card. Give it at least one panel.
- **A `flipCard` with three panels.** A flip card turns between two faces. Use a carousel for three.
- **Panels of different heights in a `carousel`.** The card jumps as you swipe. Give every panel the same grid.
- **A `divider` as a heading.** It is a rule with a small title. For a heading use a label.
- **Labelled inputs in a 1-row accordion panel.** They clip. Use 2 rows or `rowHeight` 76.
- **Many `spacer` controls to space a tab out.** Empty cells and groups space it already.

## Field depth

- [[accordion]]: `accordionMode`, `expandedIndex`, `showChevron`, `panels`, `containerAnimation`.
- [[carousel]]: `carouselMode`, `indicator`, `autoAdvance`, `loop`, `carouselPeek`, `itemsFrom`.
- [[divider]]: `style` (`line`, `dashed`), `lineThickness`, `label`.
- [[flip-card]]: `flipTrigger`, `flipAxis`, `panels`, `containerAnimation`.
- [[group-def]]: `grid` and `scale`, `children`, `dynamic`, `expand`, `form`, `theme`.
- [[spacer]]: nothing beyond position and span.

## Through the connector

On the connector a model writes a spec for `build_layout`. A `header` part makes a heading label, and each spec section starts with one. A spec section does not make a group card: add one with `change_layout` `{op:'add_part', tab:'<tab title>', part:{kind:'group', label:'...', span:[3, 4], grid:{columns:3, rows:2}, children:[...]}}` (see [[groups]]). Dividers, spacers, carousels, accordions and flip cards come from a part with `control`. Any control can come from a spec part: give the part a `kind` and add `control` (the control's `type`, or a description such as "radial dial") and `options` (its documented fields), for example `{kind:'readout', label:'Battery health', control:'keyValue', options:{...}}`; the builder checks the options against the control doc. Change a control later with `change_layout` `{op:'set', id:'<id>', field:'<field>', value:...}`. `{op:'add_part', ...}` adds only a kind's default control, so add other controls through the spec.
