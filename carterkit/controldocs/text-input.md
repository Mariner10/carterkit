---
type: textInput
label: Text Input
icon: character.cursor.ibeam
category: controls
defaultSpan: [1, 2]
addIntent: change
pickerCategory: Inputs
depth: complete
friendlyName: Text box
oneLiner: Type something in
aliases: [text field, input, textbox, entry, type, search box]
addRank: 5
starterPreset: {"label": "Text box","placeholder": "Type here"}
io:
  - emits: value
    when: submit
    title: When you press Return or Send
    type: string
    says: the text in the field
    example: "Water the ferns"
    also: With clear on submit the field empties right after sending
    since: "2.0.1"
  - receives: value
    role: follow
    type: string
    from: [hub, mqtt, http, store, default]
    says: the text to put in the field
    reacts: the field shows that text without sending it; your next Return or Send replaces it
    example: "Water the ferns"
    since: "2.0.1"
  - sample: Water the ferns
    next: Feed the cat
fields:
  - name: placeholder
    edit: inline
    depth: surface
    type: string
    description: Placeholder text when empty
    summary: The faint hint inside an empty box
    does: "Shows this text in grey inside the field until something is typed."
  - name: label
    edit: inline
    depth: surface
    type: string
    description: Display label
    summary: The name shown above the box
    does: "Writes this text in the header above the field."
  - name: icon
    edit: symbol
    depth: hold
    under: label
    type: string
    description: SF Symbol shown in the field
    summary: A small picture at the start of the box
    does: "Shows this SF Symbol at the left inside the field."
  - name: defaultValue
    type: string
    description: Initial text
    summary: What is already typed when it first appears
    does: "Pre-fills the field with this text when the layout first appears."
  - name: style
    edit: look
    depth: surface
    tab: style
    type: enum
    values: [default, search, multiline]
    default: default
    description: Display style variant
    summary: Which kind of box it is
    does: "Switches between a plain field, a search field, or a tall multi-line field."
    valueHelp: {"default": "a plain single-line field with a rounded background", "search": "a field with a magnifying glass and a clear button", "multiline": "a tall field that grows for several lines of text"}
  - name: role
    category: behaviour
    depth: hold
    tab: action
    type: enum
    values: [search]
    description: "role: search makes the box a search box: a magnifier, a clear button and (with cancel) a Cancel button; its text goes out live as you type, after a 250 ms pause, instead of only on Return, and the lists that name this box (their search field) filter as you type. Works inside a form too."
    summary: Make this a search box that filters lists as you type
    does: "Draws a magnifier and a clear button, sends the text while you type, and lets Table and Cards lists follow it."
    valueHelp: {"search": "a live search box that other lists can follow"}
    since: "2.0.1"
  - name: cancel
    depth: hold
    under: role
    tab: action
    type: bool
    default: false
    description: "With role: search, adds a Cancel button that clears the box and closes the keyboard."
    summary: Add a Cancel button to a search box
    does: "Shows Cancel beside the box while it is in use; tapping it empties the box and puts the keyboard away."
    since: "2.0.1"
  - name: sendButton
    edit: switch
    title: Send button
    depth: hold
    type: bool
    default: false
    description: Growing composer with a Send button (Return inserts a newline)
    summary: A chat-style box with a Send button
    does: "On, adds a Send button and makes Return start a new line; off, Return submits."
  - name: minLines
    min: 1
    max: 20
    step: 1
    type: number
    default: 1
    description: Composer starting line count
    summary: How tall the box starts
    does: "Sets how many text lines tall the composer is when empty, from 1 to 20."
  - name: maxLines
    min: 1
    max: 50
    step: 1
    type: number
    default: 6
    description: Composer max lines before it scrolls internally
    summary: How tall the box can grow
    does: "Lets the composer grow up to this many lines (1 to 50) before it scrolls inside."
  - name: autocorrect
    type: bool
    default: false
    description: Default autocorrect/caps (off = ASCII keyboard, terminal-friendly)
    summary: Whether the keyboard fixes your typing
    does: "On, the keyboard corrects and capitalizes words; off, it uses a plain ASCII keyboard."
  - name: autocorrectToggle
    type: bool
    default: false
    description: Inline Aa button that flips autocorrect on the live keyboard
    summary: A tiny button to switch typing help on the fly
    does: "Shows an Aa button that turns autocorrect on or off while the keyboard is open."
  - name: keyboard
    effect: behavior
    edit: look
    depth: hold
    under: style
    title: Keyboard
    type: enum
    values: [ascii, default, url, email, numbers]
    description: Keyboard type
    summary: Which keys appear when you tap the box
    does: "Chooses the on-screen keyboard layout, such as email or number keys."
    valueHelp: {"ascii": "plain letters and symbols with no suggestions", "default": "the standard iPhone keyboard", "url": "keys for web addresses with a slash and dot", "email": "keys for email with an at sign", "numbers": "a number pad"}
  - name: clearOnSubmit
    effect: behavior
    edit: switch
    title: Clear after sending
    depth: hold
    tab: action
    type: bool
    default: false
    description: Clear the field after the return-key submit
    summary: Whether the box empties after sending
    does: "Empties the field right after you press return to submit."
  - name: tint
    edit: color
    depth: surface
    tab: style
    type: color
    default: "#667eea"
    description: Accent color
    summary: The accent color of the box
    does: "Colors the cursor, search icon and Send button with this color."
  - name: hideBackground
    edit: part
    title: Background
    depth: hold
    tab: style
    type: bool
    default: false
    description: Remove glass background
    summary: Lets the box sit directly on the page
    does: "Removes the frosted card behind the field so it floats on the page."
  - name: hideLabel
    edit: part
    title: Label
    depth: hold
    type: bool
    default: false
    description: Hide the header label
    summary: Takes the name off the top
    does: "Removes the header row so only the field itself shows."
  - use: confirm
    does: "Shows a pill naming the change with an Undo button for 3 seconds after you submit."
themeFields:
  - name: cornerRadius
    unit: pt
    min: 0
    max: 30
    step: 1
    type: number
    default: 12
    description: Control corner radius
    summary: How round the card corners are
    does: "Rounds the card corners from 0 (square) to 30 points."
  - use: controlPadding
    summary: Breathing room inside the card
    does: "Adds 0 to 24 points of space between the card edge and the field."
  - use: surfacePrimary
    summary: The fill behind the box
    does: "Paints the card behind the field with this color."
  - use: foregroundColor
    summary: The color of typed text
    does: "Colors the typed text and label with this color."
  - use: secondaryColor
    summary: The color of the hint text
    does: "Colors the placeholder and secondary icons with this color."
  - use: borderColor
    summary: The outline color
    does: "Draws the card outline in this color."
  - use: borderWidth
    does: "Sets the outline thickness from 0 (none) to 5 points."
  - use: labelFontSize
    summary: How big the name above the box is
    does: "Sets the header label text size from 8 to 24 points."
colorSlots:
  - slot: text
    default: neutral
    alias: tint
    since: "2.0.1"
    summary: The color of the typing
    does: Colors the typed text, the caret and the icons; until set it follows the neutral role, the text color.
---

# Text Input

A free text entry field. Stores a `.string` value. Fires action on submit (return key).

## Type
`"textInput"`

## Relevant Fields
Inherits all [[shared-fields]]. Key fields:

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `placeholder` | string | — | Placeholder text when empty |
| `label` | string | — | Display label |
| `icon` | string | — | SF Symbol shown in the field |
| `defaultValue` | string | — | Initial text |
| `role` | string | — | `"search"`: a live search box (magnifier, clear button, sends as you type after 250 ms). Lists name it in their `search` field |
| `cancel` | bool | `false` | With `role: search`, show a Cancel button that clears the box |
| `style` | string | `"default"` | `"default"`, `"search"`, `"multiline"` |
| `tint` | string | `"#667eea"` | Accent color |
| `sendButton` | bool | `false` | Turn the field into a growing composer with a Send button (Return = newline) |
| `minLines` | int | `1` | Composer starting line count |
| `maxLines` | int | `6` | Composer max lines before it scrolls internally |
| `autocorrect` | bool | `false` | Default autocorrect/caps; off ⇒ ASCII keyboard (terminal-friendly) |
| `autocorrectToggle` | bool | `false` | Show the inline **Aa** toggle |
| `keyboard` | string | — | `"ascii"`, `"default"`, `"url"`, `"email"`, `"numbers"` |
| `clearOnSubmit` | bool | `false` | Clear the field after the return-key submit (for entry forms where the typed value shouldn't linger) |
| `hideBackground` | bool | `false` | Remove glass background |
| `hideLabel` | bool | `false` | Hide the header label |

## Styles

### `"default"`
Standard single-line text field with rounded background.

### `"search"`
Search-style field with magnifying glass icon and clear button.

### `"multiline"`
Expands vertically for multi-line text entry.

## Composer & keyboard

Set `sendButton: true` to turn the field into a **growing composer**: it grows from `minLines`
up to `maxLines` then scrolls inside, **Return inserts a newline**, and a **Send** button
submits. Ideal for chat or command entry.

Keyboard behaviour, tuned for command entry:

- **`autocorrect`** defaults to `false` — autocorrect/autocapitalization off with an ASCII
  keyboard, so typed commands aren't "corrected." Set `true` for prose. `keyboard` overrides
  the keyboard type explicitly.
- **`autocorrectToggle`** shows an inline **Aa** button that flips autocorrect at runtime and
  reconfigures the **live** keyboard immediately (no refocus needed). It also appears on the
  above-keyboard bar.
- An above-keyboard **Hide** button lets you dismiss the keyboard to reach the
  controls/tabs underneath it.

## Examples

### Device name field

Shows `defaultValue`, an icon and a placeholder: the field starts filled in, and pressing return sends the typed text. The action carries it as `{{value}}`.

```json
{
  "type": "textInput",
  "id": "device-name",
  "position": [1, 0],
  "span": [1, 2],
  "placeholder": "Device name",
  "defaultValue": "my-device",
  "icon": "tag",
  "action": { "method": "meshsocket", "mode": "broadcast", "event": "broadcast_request", "payload": { "msg_type": "device_name", "name": "{{value}}" } }
}
```

### Command composer

A growing chat-style box: Send submits, Return adds a newline, and the **Aa** button flips autocorrect on the live keyboard.

```json
{
  "type": "textInput",
  "id": "pane-input",
  "position": [7, 0],
  "span": [1, 4],
  "placeholder": "type a command…",
  "icon": "chevron.right",
  "sendButton": true,
  "autocorrectToggle": true,
  "autocorrect": false,
  "maxLines": 6,
  "action": { "method": "meshsocket", "mode": "broadcast", "event": "broadcast_request", "payload": { "msg_type": "command", "text": "{{value}}" } }
}
```

### Search box

The `search` look adds a magnifying glass. Pressing return sends the typed text through `action`; the search look does not honour `clearOnSubmit`, so the text stays in the box (the default look clears after a send).

```json
{
  "type": "textInput",
  "id": "search-box",
  "position": [2, 0],
  "span": [1, 2],
  "label": "Search",
  "placeholder": "Search…",
  "style": "search",
  "clearOnSubmit": true,
  "action": { "method": "meshsocket", "mode": "broadcast", "event": "broadcast_request", "payload": { "msg_type": "search", "q": "{{value}}" } }
}
```

### Search box that filters two lists
Shows a `role: search` box above two lists. Intended effect: typing "pi" narrows both the Devices table and the Rooms cards at once, 150 ms after you stop; the clear button and Cancel empty the box.
```json
{ "type": "textInput", "id": "find", "position": [0, 0], "span": [1, 4], "role": "search", "placeholder": "Search", "cancel": true }
```
Then give each list `"search": "find"` (see list.md, search). The box also works inside a `form`: the lists read the box's text, never the form's draft or its submit.

### Notes area

The `multiline` look gives a tall field for several lines of prose, with autocorrect on and the header label hidden.

```json
{
  "type": "textInput",
  "id": "notes",
  "position": [3, 0],
  "span": [2, 2],
  "placeholder": "Jot a note",
  "style": "multiline",
  "autocorrect": true,
  "hideLabel": true,
  "hideBackground": true
}
```

### Email field with confirmation

The `email` keyboard shows the @ key, and `confirm` pops an Undo pill for 3 seconds after submit; `tint` colors the accent.

```json
{
  "type": "textInput",
  "id": "email-entry",
  "position": [4, 0],
  "span": [1, 2],
  "label": "Email",
  "placeholder": "you@example.com",
  "keyboard": "email",
  "tint": "#34c759",
  "confirm": true,
  "action": { "method": "meshsocket", "mode": "broadcast", "event": "broadcast_request", "payload": { "msg_type": "email", "address": "{{value}}" } }
}
```

### Other keyboards

`keyboard` can also be `url` (web address keys) or `numbers` (number pad); `ascii` and `default` pick plain or standard keys. Use the email example above as the pattern and change only `keyboard`.

### Notes on hidden-looking fields

`minLines` and `maxLines` only matter when `sendButton` is on; `icon` shows in the default and search looks.

## Behavior
- Default field: the action fires when the user presses return/submit
- Composer (`sendButton: true`): **Send** submits and **Return inserts a newline**
- The `{{value}}` placeholder is replaced with the current text content

## Related
- [[shared-fields]] — Base fields
- [[actions]] — `{{value}}` substitution
