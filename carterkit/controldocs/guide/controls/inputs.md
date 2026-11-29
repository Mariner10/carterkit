---
id: inputs
title: Inputs
answers: ["how do I let someone pick one option", "slider or stepper", "segmented control or picker", "how do I make a switch", "how do I let someone type", "how do I pick a date or colour", "how do I drag cards between columns", "how big is a labelled input", "what is a joystick for", "how do I place things on a picture"]
words: [control, position, span, accent, row, hub, value, colour slot]
see: [start, words, grid-and-sizes, groups, colour-map, buttons, readouts, layout]
---
# Inputs

Inputs are the controls a person changes: a switch, a slider, a choice, a date, a line of text, or cards they drag.
Each one holds a value, shows it, and sends it to the hub when it changes. Pick by the shape of the value: on or off,
a number, one of a few, one of many, a day, a colour, a position.

## Use it for

- One choice out of a few: `segmentedControl`. A rating out of a few is its `stars` look.
- One choice out of many (more than five): `picker`.
- Something that is on or off, and lets you change it: `toggle`.
- An amount to set: `slider` for a range, `stepper` for a small count.
- Two amounts set together with one thumb, or a direction: `joystick`.
- A direction to point at, with the phone's heading: `compass`.
- Something to type: `textInput`. A search box that filters lists is its `role: "search"`.
- A date and time to choose: `datePicker`.
- A colour to choose: `colorPicker`.
- Things to sort into groups by dragging: `sortboard`.
- Places on a picture you drag things to: `pinboard`.
- Controls you arrange yourself, or where things stand in a room: `canvas`.

## Pick something else when

- **One action, no value.** A button runs a command; an input holds a value (see [[buttons]]).
- **Only showing the value.** A gauge, a progress ring or a label reads better and cannot be changed by accident
  (see [[readouts]]).
- **Many rows of one shape, each with a switch.** Use a list or card list with a row template (see [[containers]]).
- **Sections or pages of inputs.** Put them in an accordion or carousel, or in a form group (see [[layout]] and
  [[groups]]).

## How it works

<!-- generated:members:Inputs -->
| Control | Type | What it is | Default span | Colours | Sends / shows |
|---|---|---|---|---|---|
| Canvas | `canvas` | Place things anywhere on a surface | 10 × 4 | selection, grid | sends place (json); shows arrangement (json) |
| Color Picker | `colorPicker` | Pick a color | 1 × 1 | icon | sends value (color); shows value (color) |
| Compass | `compass` | Turn a ring to pick an action | 7 × 3 | needle, cardinal, puck | sends pucks (id), place (json); shows value (number) |
| Date Picker | `datePicker` | Pick a day or a time | 2 × 2 | fill | sends value (date); shows value (date) |
| Joystick | `joystick` | Steer with your thumb | 3 × 3 | fill | sends value (json); shows nothing |
| Picker | `picker` | Pick one from a list | 2 × 2 | fill | sends value (string); shows value (string) |
| Pinboard | `pinboard` | Pin things onto a picture | 10 × 4 | pin, outline, text | sends pickup (id), place (id), layout (json), pin (id); shows arrangement (json) |
| Segmented Control | `segmentedControl` | Pick one of a few options | 2 × 2 | fill, track, selected, text, selectedText | sends value (string); shows value (string) |
| Slider | `slider` | Slide to pick a number | 2 × 2 | fill, track, thumb | sends value (number); shows value (number) |
| Sortboard | `sortboard` | Drag cards between columns | 10 × 4 | card, zone, text | sends pickup (id), place (id), layout (json); shows arrangement (json) |
| Stepper | `stepper` | Count up or down one step at a time | 2 × 2 | button, symbol, value | sends value (number); shows value (number) |
| Text Input | `textInput` | Type something in | 1 × 2 | text | sends value (string); shows value (string) |
| Toggle | `toggle` | Turns something on or off | 2 × 1 | lit, trackOn, track, knob, knobOn | sends value (bool); shows value (bool) |
| Touch Pad (since 2.0.1) | `touchpad` | A touch surface that sends your gestures | 4 × 4 | fill, glow | sends value (json), tap (json), doubleTap (json), longPress (json), longPressEnd (json), swipe (json), flick (json), edgeTap (json), zoneTap (json), twoFingerTap (json), threeFingerTap (json), ring (json), scrub (json), drag (json); shows status (json) |
<!-- /generated:members:Inputs -->

### One choice: segmented control, picker or toggle

| Choices | Use | Why |
|---|---|---|
| 2, on or off | `toggle` | A switch says "on or off" at a glance. |
| 2 to 5, short words | `segmentedControl` | All options show; one tap picks. |
| a rating | `segmentedControl` with `"style": "stars"` | Five stars, tap the fourth. |
| 6 or more, or long names | `picker` | A menu, a wheel or an inline list holds any number. |
| 2 words that are not on and off ("Open", "Closed") | `segmentedControl` | A switch would hide what each side means. |

All three keep the stored value apart from the words shown: `options` are what is sent, `optionLabels` what people
read.

### An amount: slider or stepper

| Need | Use | Why |
|---|---|---|
| A range where the exact number matters little (brightness, volume) | `slider` | Dragging is fast; the thumb shows the share. |
| A count or a small number you set exactly (guests, servings, degrees) | `stepper` | Plus and minus steps, no slip of the thumb. |
| Seek through a track | `slider` with `"style": "scrubber"` | A thin line with a time readout. |
| A dial you turn | `slider` with `"style": "radial"` | An arc you drag around. |
| A very wide range in steps of 1 | `slider` | A stepper would need many taps. |

Set `min`, `max` and `step` on both. A percent slider takes `formatValue: "percent"` or a "%" in the label.

### Dragging controls

| Control | A person drags | The value is | Fits when |
|---|---|---|---|
| `sortboard` | cards between columns | which column each card is in | sorting: a task board, seating, a ranking |
| `pinboard` | markers onto a picture | where each marker sits on the picture | devices on a floor plan, cameras on a map |
| `canvas` | whole working controls on a free surface | each card's position and size | a board people arrange; hosts real controls |
| `joystick` | one thumb | an x and y from the centre | driving, panning; a `dpad` look for menus |
| `compass` | nothing: the phone turns | its heading | pointing at a puck for a second to run it; needs a real device |

`pinboard` places markers; `canvas` places live controls. Both need a real height (`controlHeight` or rows).

## Works with

- A `toggle`, a `slider` and a `colorPicker` in one group: a lamp (see [[groups]]).
- A `segmentedControl` for the mode above a `stepper` for the target: a thermostat.
- A `slider` beside a progress ring or gauge that shows the same value read back from the device.
- A `textInput` with `role: "search"` above a list, so the list filters as you type.
- A form group: inputs saved together by one submit button (see [[groups]]).
- A `datePicker` above a gantt chart or a list of events (see [[charts]]).

## Where its colours show

The `tint` key sets the highlight; leave it off to take the layout's accent (see [[colour-map]]). One accent on every
input you touch; another colour only when the colour is the information (a colour picker's swatch, a card that stands
for a person or a scene).

- [[segmented]]: `fill` (pills and stars), `track` behind the segments, `selected` and `selectedText` for the chosen
  one, `text` for the rest.
- [[slider]]: `fill` (the filled part), `track` (the empty part), `thumb`.
- [[stepper]]: `button`, `symbol` (the plus and minus) and `value` (the number).
- [[toggle]]: `lit`, `trackOn`, `track`, `knob`, `knobOn`.
- [[picker]] and [[date-picker]]: `fill`, the highlight.
- [[joystick]]: `fill`, the stick.
- [[color-picker]]: `icon` only; the swatch is the chosen colour.
- [[text-input]]: `text`, the typing.
- [[compass]]: `needle`, `cardinal` (N, E, S, W), `puck`.
- [[pinboard]]: `pin`, `outline` (the drop outline), `text`.
- [[sortboard]]: `card`, `zone` (the columns), `text`.
- [[canvas]]: `selection` (the lifted card) and `grid`.

## Sizes that work

- **Labelled one-row inputs outgrow their row.** A toggle, segmented control, stepper, slider, picker, date picker,
  colour picker or text input with a label is **2 rows tall**; half width (`[2, 2]`) is fine. Hide the label
  (`hideLabel`) when the options say it all ("Week", "Month", "Year"), and one row is enough.
- A toggle is a switch: do not use the `button` look; it reads as broken.
- A `slider` for a bar: `[2, 4]` full width or `[2, 2]` half. A radial slider: `[3, 2]` or `[3, 4]` on a 12-column grid.
- A `joystick`: `[3, 3]` at least. A `compass`: `[7, 3]` or `[7, 4]`.
- A `datePicker` in `compact` look: `[2, 2]`. The `graphical` calendar needs `[7, 4]`; the `wheel` look `[5, 4]`.
- A `textInput`: one row if it has only a placeholder; a `multiline` notes area `[2, 2]` or more.
- A `sortboard`, `pinboard` or `canvas`: 6 rows or more by the full width; give a board only as much height as its
  cards need, or it floats in empty space.

## Examples

### A thermostat

Choose the mode and set the target temperature.

```json
[
  {
    "type": "segmentedControl",
    "id": "ther-mode",
    "position": [0, 0],
    "span": [2, 4],
    "label": "Mode",
    "options": ["Heat", "Cool", "Auto", "Off"],
    "defaultValue": "Auto",
    "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "ecobee", "type": "set_mode", "payload": { "mode": "{{value}}" } } }
  },
  {
    "type": "stepper",
    "id": "ther-target",
    "position": [2, 0],
    "span": [2, 2],
    "label": "Target °F",
    "min": 60,
    "max": 85,
    "step": 1,
    "defaultValue": 72,
    "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "ecobee", "type": "set_temp", "payload": { "target": "{{value}}" } } }
  },
  {
    "type": "toggle",
    "id": "ther-hold",
    "position": [2, 2],
    "span": [2, 2],
    "label": "Hold",
    "defaultValue": false,
    "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "ecobee", "type": "hold", "payload": { "on": "{{value}}" } } }
  }
]
```

Looks like: a full-width row of four modes with Auto picked, then a plus-and-minus counter at 72 beside a switch.

### A lamp: brightness and colour

Dim a lamp and pick its colour.

```json
[
  {
    "type": "slider",
    "id": "lamp-level",
    "position": [0, 0],
    "span": [2, 4],
    "label": "Brightness",
    "min": 0,
    "max": 100,
    "step": 1,
    "defaultValue": 80,
    "formatValue": "percent",
    "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "hue-bridge", "type": "brightness", "payload": { "room": "living", "level": "{{value}}" } } }
  },
  {
    "type": "colorPicker",
    "id": "lamp-colour",
    "position": [2, 0],
    "span": [2, 2],
    "label": "Colour",
    "defaultValue": "#F4B860",
    "action": { "method": "meshsocket", "mode": "send", "event": "route_msg_noreply", "payload": { "target_name": "hue-bridge", "type": "color", "payload": { "room": "living", "hex": "{{value}}" } } }
  }
]
```

Looks like: a wide brightness bar at 80 percent, and under it a round swatch in warm amber that opens a colour chooser.

### A task board

Drag tickets between To do, Doing and Done.

```json
{
  "type": "sortboard",
  "id": "task-board",
  "position": [0, 0],
  "span": [6, 4],
  "controlHeight": 360,
  "label": "This week",
  "sortboardConfig": {
    "columns": 3,
    "items": [
      { "id": "t-tax", "label": "File taxes", "icon": "doc.text.fill" },
      { "id": "t-bike", "label": "Fix the bike", "icon": "wrench.fill", "zone": "doing" },
      { "id": "t-call", "label": "Call the vet", "icon": "phone.fill", "zone": "done" }
    ],
    "zones": [
      { "id": "todo", "label": "To do" },
      { "id": "doing", "label": "Doing" },
      { "id": "done", "label": "Done" }
    ]
  }
}
```

Looks like: three columns, with one card in each of Doing and Done and the rest waiting in the To do pile.

## Mistakes models make

- **A `slider` for three choices.** Dragging to "Medium" is fiddly and the thumb has no named stops. Use a
  `segmentedControl` with the three words.
- **A `stepper` from 0 to 100 in steps of 1.** Fifty taps. Use a `slider`, or a stepper with `step` 5 or 10.
- **A labelled input in a one-row cell.** The label and control collide or clip. Give it 2 rows, or `hideLabel`.
- **A `toggle` with `"style": "button"`.** A block with a tiny label and no visible on or off. Use the switch at 2 rows.
- **A `textInput` for a fixed set of answers.** People mistype. Use a `picker` or a `segmentedControl`.
- **A different `tint` on every input.** The tab loses its one accent. Leave `tint` off.
- **A `sortboard`, `pinboard` or `canvas` with no height.** It draws a thin line. Give it rows or `controlHeight`.

## Field depth

- [[canvas]]: items with fractional frames, `editable`, `snap`, `maxZoom`, the `place` and `layout` events.
- [[color-picker]]: the swatch, `confirm` and the single `icon` colour slot.
- [[compass]]: pucks with `bearing`, `tolerance`, `dwell`, cardinal letters and the heading sync.
- [[date-picker]]: `datePickerMode`, `datePickerStyle`, `dateMin` and `dateMax`.
- [[joystick]]: `style` (`analog` or `dpad`), `deadzone`, `sticky`, `sendRate`.
- [[picker]]: `pickerStyle` (menu, wheel, inline), `optionLabels`, `optionIcons`, `placeholder`.
- [[pinboard]]: the backdrop, the tray of unplaced items, `searchable`, place and layout events.
- [[segmented]]: looks (`default`, `pills`, `stars`), `optionIcons`, `sync`, `confirm`.
- [[slider]]: looks (`default`, `scrubber`, `radial`), `formatValue`, `orientation`, `continuous`.
- [[sortboard]]: `zones` with `capacity`, `columns`, `searchable`, place events.
- [[stepper]]: `wraps`, `repeatOnHold`, `formatValue`, `hideValue`.
- [[text-input]]: looks (`default`, `search`, `multiline`), keyboards, `sendButton`, `role: "search"`.
- [[toggle]]: looks, `onIcon` and `offIcon`, `confirm`, the long-press detail group.

## Through the connector

On the connector a model writes a spec for `build_layout`. A `toggle` part makes a switch, `slider` a slider, `stepper` a stepper, `picker` a picker and `entry` a text input. A segmented control, date picker, colour picker, joystick, compass, sortboard, pinboard or canvas comes from a part with `control`. Any control can come from a spec part: give the part a `kind` and add `control` (the control's `type`, or a description such as "radial dial") and `options` (its documented fields), for example `{kind:'readout', label:'Battery health', control:'keyValue', options:{...}}`; the builder checks the options against the control doc. Change a control later with `change_layout` `{op:'set', id:'<id>', field:'<field>', value:...}`. `{op:'add_part', ...}` adds only a kind's default control, so add other controls through the spec.
