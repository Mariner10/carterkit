---
id: buttons
title: Buttons
answers: ["how do I make a button", "how do I do something once with a tap", "how do I make a hold menu", "how do I make a whole card tappable", "how do I make a button that shows state", "how big should a button be", "button or toggle", "how do I make a row of scene buttons"]
words: [control, card, group, value, accent, span, hub]
see: [start, words, grid-and-sizes, groups, containers, colour-map, states, inputs, readouts, layout]
---
# Buttons

A button does one thing when you tap it: it fires its `action`, usually a message to the hub. It keeps no value of its
own, so it is for "do this now", not "turn this on". A hold can open a menu of more buttons, and a whole group card can
be made tappable the same way.

## Use it for

- Something to do once: a scene, a command, "All off", "Start", "Refresh": `button`.
- A row of scenes or modes, where each one sends its own command: several `button`s with the same span.
- A transport key (play, pause, skip) that shows the player's state: a `button` with `iconMap` and `valueMap`.
- A key that repeats while held (an arrow, volume up): a `button` with `repeatOnHold`.
- One main action with a few related ones tucked behind a hold: `longPressGroup` on a `button`.
- A different action on a hold (a panic, a reset): `longPressAction` on a `button` or another control.
- A whole card that opens a page or sends a command when tapped: a group with an `action`.

## Pick something else when

- **The thing is on or off and the person needs to see which.** A button has no on and off; use a toggle (see [[inputs]]).
- **One choice out of a few that stays chosen.** Use a segmented control or a picker (see [[inputs]]).
- **An amount.** Use a slider or a stepper (see [[inputs]]).
- **Several rows that each need a button.** Use a `list` or `cardList` with a row template that holds a `button`
  (see [[containers]]), not a column of separate buttons.
- **The card only needs to open up and show more.** A group's `expand` does that without an action (see [[groups]]).

## How it works

<!-- generated:members:Buttons -->
| Control | Type | What it is | Default span | Colours | Sends / shows |
|---|---|---|---|---|---|
| Button | `button` | Tap it to make something happen | 1 × 1 | fill | sends press (string); shows value (string) |
<!-- /generated:members:Buttons -->

### One action, a row of actions, a hold menu

- **One action.** A single `button` with an `action`. Give it a verb for a label ("All off").
- **A row of actions.** Several buttons in one row, with the same span, one accent. Three in a row on a 4-column grid
  split badly: use two in a row and one below, or a 12-column group.
- **A hold menu.** Add `longPressGroup` to a `button`. A tap still fires its `action`; a hold opens a small frosted
  popup of controls (buttons, sliders, toggles) laid out on the popup's own `grid`. The popup holds the options you
  would otherwise spend three buttons on.
- **A different hold.** `longPressAction` runs a second action on a hold, with no popup. Both fields work on any
  control, not only buttons ([[long-press]]).

Hold fields win over `repeatOnHold`: a button with a `longPressAction` or `longPressGroup` does not repeat.

### A button or a tappable group card

| | `button` | group with `action` |
|---|---|---|
| Looks like | a filled, outlined, ghost, tinted or icon-only key | a card of readouts and text |
| Size | 1 row | whatever the group needs (2 rows or more) |
| Tap | fires its own `action` | fires the group's `action` when no child takes the tap |
| Best for | commands | "tap this card to do or open something" |

Children that have their own tap (buttons, toggles, sliders, inputs) keep it. Labels, symbols and readouts do not take
taps, so a tap on them goes to the group. If the group also has `expand` set to open on tap, expand wins and the
`action` is ignored.

### Looks and state

`style` picks the look: `filled` (the main action), `outlined` (a quieter one), `ghost` (text only), `tinted`
(a soft wash) or `icon-only` (the symbol alone). `size` is `compact`, `default` or `large`. Give a button a `sync`
with `valueMap`, `iconMap` and `colorMap` and it shows the hub's state, like a Stream Deck key: the play key turns
into a pause key. Use `haptic` to make a risky action feel firm.

## Works with

- A row of scene buttons in a side strip: a group with a horizontal scroll that holds more buttons than fit (see [[groups]]).
- A `statTile`, `gauge` or `label` in a group, with one button beside it that acts on that reading.
- A `longPressGroup` that holds a slider and two toggles: the settings behind the button's main action.
- A transport row: previous, play and next buttons, and an `airplay` picker at the end (see [[media]]).
- A group card with a `statusLight` badge and a `label`, tapped to send "ack" or open a page.
- A form: inputs plus one button with `role: "submit"` (see [[groups]]).
- A `list` row template with a `button` per row ("Install", "Water now").

## Where its colours show

- The `fill` colour slot is the button's fill (filled), its border and text (outlined), its text (ghost) or its wash
  (tinted). Until a layout sets it, it follows the primary role, which is the accent.
- Keep one accent on every button in a layout. Give a button its own `tint` or a `colorMap` only when the colour is the
  information: a red "Stop", a scene whose colour is its identity.
- A tappable group card draws the theme's card colours (`surfacePrimary`, `borderColor`); the group's `theme` changes
  them for that card. It dips slightly while pressed. See [[colour-map]].

## Sizes that work

- A `button` is **1 row**. A 2-row button only floats a 36 pt pill in a taller cell.
- Width: one column holds an icon or a one-word label; two columns hold "Lights on". A long label is cut: shorten it.
- An `icon-only` button is 1 × 1. A `large` transport key can be 1 × 1 or 1 × 2.
- A hold menu's `longPressGroup` gets its own `span` and `grid`: 2 × 2 for a slider and two toggles, with the slider
  2 rows tall.
- A tappable group card is as tall as what it holds: 2 rows for a title and a reading, 3 for a reading and a badge.

## Examples

### A row of scenes

Three scene buttons with the same size in one row, one accent, each sending its own command to the hub.

```json
[
 {"type": "button", "id": "bt-lights-on", "position": [0, 0], "span": [1, 2], "label": "Lights on", "icon": "lightbulb.fill",
  "action": {"method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": {"target_name": "hue-bridge", "type": "scene", "payload": {"name": "lights_on"}}}},
 {"type": "button", "id": "bt-dim", "position": [0, 2], "span": [1, 2], "label": "Dim", "icon": "moon.fill", "style": "outlined",
  "action": {"method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": {"target_name": "hue-bridge", "type": "scene", "payload": {"name": "dim"}}}},
 {"type": "button", "id": "bt-off", "position": [1, 0], "span": [1, 4], "label": "All off", "style": "ghost",
  "action": {"method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": {"target_name": "hue-bridge", "type": "scene", "payload": {"name": "all_off"}}}}
]
```

Looks like: a solid "Lights on" key and an outlined "Dim" key side by side, and a text-only "All off" across the full
width under them.

### A button with a hold menu

Tap fires the Movie scene; hold opens a popup with a brightness slider and two switches.

```json
{"type": "button", "id": "bt-movie", "position": [0, 0], "span": [1, 2], "label": "Movie", "icon": "film", "style": "tinted",
 "action": {"method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": {"target_name": "home-hub", "type": "macro", "payload": {"name": "movie_mode"}}},
 "longPressGroup": {"id": "bt-movie-menu", "label": "Movie mode", "position": [0, 0], "span": [3, 2], "grid": {"columns": 2, "rows": 3},
  "children": [
   {"type": "slider", "id": "bt-movie-bright", "position": [0, 0], "span": [2, 2], "label": "Brightness, %", "min": 0, "max": 100, "step": 5, "defaultValue": 20},
   {"type": "toggle", "id": "bt-movie-screen", "position": [2, 0], "span": [1, 1], "label": "Screen", "defaultValue": true},
   {"type": "toggle", "id": "bt-movie-sound", "position": [2, 1], "span": [1, 1], "label": "Sound", "defaultValue": true}]}}
```

Looks like: one tinted key with a film symbol and "Movie". Holding it opens a frosted card titled Movie mode with a
brightness slider and two switches.

### A tappable card

A garage card: a title, the door state as a badge, and one tap anywhere on it sends "toggle door".

```json
{"type": "group", "id": "bt-garage", "position": [0, 0], "span": [2, 2], "label": "Garage",
 "grid": {"columns": 2, "rows": 2},
 "action": {"method": "meshsocket", "mode": "broadcast", "event": "broadcast_request", "payload": {"msg_type": "garage", "command": "toggle"}},
 "children": [
  {"type": "label", "id": "bt-garage-text", "position": [0, 0], "span": [1, 2], "text": "Tap to open or close", "subtitle": "Last moved 07:42"},
  {"type": "statusLight", "id": "bt-garage-state", "position": [1, 0], "span": [1, 2], "label": "Door", "style": "badge",
   "statusColors": {"closed": "#34C759", "open": "#FF9500"}, "defaultValue": "closed"}]}
```

Looks like: a half-width card titled Garage with a line of text and a green "closed" pill; the whole card dips when
pressed.

## Mistakes models make

- **A 2-row button.** The pill floats in the middle of a tall cell. Make it 1 row.
- **A button used as a switch.** It shows no on or off, so the person cannot tell what happened. Use a toggle, or a
  stateful key with `iconMap` and `valueMap`.
- **A different colour on every button.** The row reads as a rainbow. One accent; colour only a red "Stop" or a scene
  that is its colour.
- **A column of buttons for rows of data.** Ten buttons are ten edits. Use a `list` row template with one button.
- **A long label in a one-column button.** It is cut. Shorten it, or give the button two columns.
- **`repeatOnHold` together with a hold menu.** The hold opens the menu and never repeats. Choose one.
- **A tappable group whose only child is a button.** The button takes the tap and the card's `action` never fires.
  Put a `label` or a readout in the card.

## Field depth

- [[button]]: styles, sizes, `haptic`, `repeatOnHold`, `confirm` and stateful keys with value maps.
- [[long-press]]: `longPressAction` and `longPressGroup` on any control.
- [[group-def]]: the group's `action` (a tap no child takes), `expand` and the rest of a group.

## Through the connector

On the connector a model writes a spec for `build_layout`. A `button` part makes a button with its action, and a `link` part a button that opens a link. Put a hold menu on a button with `change_layout` `{op:'set', id:'<button id>', field:'longPressGroup', value:{...}}`, and make a tappable card with `{op:'add_part', tab:'<tab title>', part:{kind:'group', label:'...', action:{...}, children:[...]}}`. Any control can come from a spec part: give the part a `kind` and add `control` (the control's `type`, or a description such as "radial dial") and `options` (its documented fields), for example `{kind:'readout', label:'Battery health', control:'keyValue', options:{...}}`; the builder checks the options against the control doc. Change a control later with `change_layout` `{op:'set', id:'<id>', field:'<field>', value:...}`. `{op:'add_part', ...}` adds only a kind's default control, so add other controls through the spec.
