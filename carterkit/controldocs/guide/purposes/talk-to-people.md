---
id: talk-to-people
title: Talk to people
answers: ["how do I make a chat layout", "family or team group chat", "who is home or where is everyone", "show who is online", "one tap message like I'm on my way", "set my own status", "doorbell or intercom reply", "should the chat have its own tab"]
words: [layout, tab, control, group, hub, accent, theme pack, pattern]
see: [start, tabs-and-header, inputs, readouts, states, themes, house-rules, patterns]
tour: family-chat
---
# Talk to people

A talk layout is for messages and for knowing who is around: a family's group chat, a household's whereabouts, a
reply to the person at the door. It is for people who want the conversation on a screen of its own and the small
answers ("who is home?", "who is on the way?") one glance away, not buried in the thread.

## In short


- Two tabs: **Chat** (the conversation, full screen) and **Home** (the people: who is where, who is coming, your own state).
- The large control is the chat itself. It takes the whole tab, alone, in a one-column flow tab.
- The controls that fit: a chat, status lights, a list, a segmented control for your own state, a toggle, and one
  filled button for the message sent most often.
- Look: soft and dark, one accent (leaf green), rounded type, no borders. Each state keeps one colour everywhere.
- Messages go to a channel on the mesh; states and quick messages go to the hub.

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

- **Chat.** One chat control and nothing else. A chat needs the whole screen to be read and typed in; any neighbour
  squeezes it. Make the tab a one-column `flow` tab (see [[full-page-flow]]).
- **Home.** The people. A headline, one status light per person, a short list of who is on the way, your own state,
  a sharing toggle and the quick-message button at the foot.
- A third tab is rarely needed. Photos and files are already inside the chat; a history of old messages is the chat's
  own scroll. Add a tab only for a different job, such as a shared list.

### Controls that fit

| You need | Use |
|---|---|
| Messages back and forth, reactions, replies, photos | `chat` on its own tab, with a `target` channel (see [[media]]) |
| Where someone is, as one word | `statusLight` with `style: "badge"`, one per person (see [[readouts]]) |
| A short list of who is coming and when | `list` with a title, a subtitle and a trailing time (see [[layout]]) |
| Set your own state | `segmentedControl`, pills with icons, no title (see [[inputs]]) |
| Share or stop sharing | `toggle`, labelled |
| The message sent most, one tap | `button`, filled, at the foot (see [[buttons]]) |
| A reply to someone at a door | `textInput` or `button` beside the video (see [[doorbell-intercom]]) |

Give every state one colour and keep it on every tab: home green, out blue, driving yellow, busy clay.

Wiring: the chat's `target` names the channel, and the states listen on that channel while the buttons send to the
hub. Give every sender a name people know, and keep the hub's name in one place so you can change it once.

### Key arrangements

Four people as status lights, two to a row. A badge is one row tall and two columns wide.

```json
[
  {"type": "statusLight", "id": "fc-mum", "position": [1, 0], "span": [1, 2], "label": "Mum", "style": "badge",
   "statusColors": {"home": "#3E8E41", "out": "#81B1D5", "driving": "#E9C46A", "busy": "#E07A5F"},
   "defaultValue": "home", "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "family"},
             "valuePath": "where.mum"}]},
  {"type": "statusLight", "id": "fc-dad", "position": [1, 2], "span": [1, 2], "label": "Dad", "style": "badge",
   "statusColors": {"home": "#3E8E41", "out": "#81B1D5", "driving": "#E9C46A", "busy": "#E07A5F"},
   "defaultValue": "driving", "sync": [{"method": "meshsocket", "type": "listen", "event": "broadcast", "filter": {"msg_type": "family"},
             "valuePath": "where.dad"}]}
]
```

Looks like: two rounded badges side by side, each with a name and a coloured word, so "home" and "driving" read at a glance.

Your own state, as pills with icons.

```json
{"type": "segmentedControl", "id": "fc-me", "position": [6, 0], "span": [1, 4], "hideLabel": true, "label": "Me",
 "style": "pills", "options": ["home", "out", "driving", "busy"],
 "optionLabels": ["I'm home", "I'm out", "Driving", "Busy"], "defaultValue": "home"}
```

Looks like: one row of four pills, the chosen one filled in the accent.

The most common message, one tap, full width at the foot.

```json
{"type": "button", "id": "fc-otw", "position": [9, 0], "span": [1, 4], "label": "I'm on my way home",
 "icon": "figure.walk.arrival", "style": "filled", "tint": "#3E8E41"}
```

Looks like: a wide filled button in leaf green with a walking icon, within thumb reach.

### A tour of Family Chat

<!-- generated:tour:family-chat:1 -->
Bare file: `docs/samples-draft/family-chat.json`, tab 2 of 2 (Home); the tour leaves out wiring (`sync`, `action`) and iPad placements. The layout's own note: Botanical greenhouse night, pinned to dark so it reads in bed, with leaf green as the one accent. Chat gets a tab to itself; Home holds the household. State colours stay the same everywhere.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
  "title": "Home",
  "icon": "house.fill",
  "grid": {"columns": 4, "rows": 10},
  "children": [
    {
      // A plain headline over the four state lights. Its subtitle says the sharing is by choice, so nobody wonders who can see them.
      "type": "label",
      "id": "fc-title",
      "position": [0, 0],
      "span": [1, 4],
      "text": "Who's where",
      "subtitle": "Shared by choice, from each phone",
      "style": "headline"
    },
    {
      // One badge per person: where someone is is a word, not a map. Each state keeps one colour (home green, out blue, driving yellow, busy clay) so the four read from across the room.
      "type": "statusLight",
      "id": "fc-mum",
      "position": [1, 0],
      "span": [1, 2],
      "label": "Mum",
      "style": "badge",
      "statusColors": {"home": "#3E8E41", "out": "#81B1D5", "driving": "#E9C46A", "busy": "#E07A5F"},
      "defaultValue": "home"
    },
    {
      // One badge per person: where someone is is a word, not a map. Each state keeps one colour (home green, out blue, driving yellow, busy clay) so the four read from across the room.
      "type": "statusLight",
      "id": "fc-dad",
      "position": [1, 2],
      "span": [1, 2],
      "label": "Dad",
      "style": "badge",
      "statusColors": {"home": "#3E8E41", "out": "#81B1D5", "driving": "#E9C46A", "busy": "#E07A5F"},
      "defaultValue": "driving"
    },
    {
      // One badge per person: where someone is is a word, not a map. Each state keeps one colour (home green, out blue, driving yellow, busy clay) so the four read from across the room.
      "type": "statusLight",
      "id": "fc-lu",
      "position": [2, 0],
      "span": [1, 2],
      "label": "Lu",
      "style": "badge",
      "statusColors": {"home": "#3E8E41", "out": "#81B1D5", "driving": "#E9C46A", "busy": "#E07A5F"},
      "defaultValue": "out"
    },
    {
      // One badge per person: where someone is is a word, not a map. Each state keeps one colour (home green, out blue, driving yellow, busy clay) so the four read from across the room.
      "type": "statusLight",
      "id": "fc-sam",
      "position": [2, 2],
      "span": [1, 2],
      "label": "Sam",
      "style": "badge",
      "statusColors": {"home": "#3E8E41", "out": "#81B1D5", "driving": "#E9C46A", "busy": "#E07A5F"},
      "defaultValue": "home"
    },
    {
      // A short list of who is on the way home, from where and when: the question at six in the evening. A list, not four more lights, because each row needs three facts.
      "type": "list",
      "id": "fc-coming",
      "position": [3, 0],
      "span": [3, 4],
      "label": "On the way",
      "rowStyle": "inset",
      "leadingIcon": "icon",
      "titleField": "who",
      "subtitleField": "from",
      "trailingField": "eta",
      "showSubtitle": true,
      "defaultValue": [
        {"id": "e1", "icon": "car.fill", "who": "Dad", "from": "from the airport", "eta": "18:40"},
        {"id": "e2", "icon": "bicycle", "who": "Lu", "from": "from swim practice", "eta": "19:05"}
      ]
    },
    {
      // Your own state is one choice out of four, set with one tap. Pills with icons and no title, because the four words say what it is.
      "type": "segmentedControl",
      "id": "fc-me",
      "position": [6, 0],
      "span": [1, 4],
      "label": "Me",
      "hideLabel": true,
      "style": "pills",
      "options": ["home", "out", "driving", "busy"],
      "optionLabels": ["I'm home", "I'm out", "Driving", "Busy"],
      "optionIcons": ["house", "figure.walk", "car", "moon"],
      "defaultValue": "home"
    },
    {
      // Sharing is an on or off choice, kept apart from the state pills so turning it off never changes what you said. On by default, since the page is only useful when people share.
      "type": "toggle",
      "id": "fc-share",
      "position": [7, 0],
      "span": [2, 4],
      "label": "Share where I am with the family",
      "icon": "location",
      "defaultValue": true
    },
    {
      // The most common message of the day, one tap, at the foot where the thumb rests. Filled in the leaf accent because it is the one thing here to press.
      "type": "button",
      "id": "fc-otw",
      "position": [9, 0],
      "span": [1, 4],
      "label": "I'm on my way home",
      "icon": "figure.walk.arrival",
      "style": "filled",
      "tint": "#3E8E41"
    }
  ]
}
```
<!-- /generated:tour:family-chat:1 -->

### Patterns

- [[full-page-flow]]: a chat or other scrolling content takes a tab to itself.
- [[doorbell-intercom]]: replying to a visitor.
- [[tabs-by-task]]: what goes on which tab.
- [[group-cards]]: if you collect the people into one card.

## Mistakes models make

These are the slips seen most often when a model builds this kind of layout.

- Putting the chat in a grid beside other controls. It needs a tab of its own and the full screen.
- Drawing a map for "where is everyone". Four words (home, out, driving, busy) in status lights answer it.
- Giving each tab a different accent, or each state a different colour on each tab. Keep one accent and one colour per state.
- Burying the most common message in a menu. Put it at the foot as a full-width button.
- Sharing location by default without a toggle and a line that says it is shared by choice.
- Using a picker for your own state. Four choices fit a segmented control, one tap.

## Through the connector

A spec for `build_layout` is tabs → sections → parts. A part has a `kind` (header, text, readout, toggle, slider,
stepper, picker, button, entry, log, chart, map, ring, list, link) and may add `control` (any control type, such as
`chat`) and `options` (its documented fields). A section is a header line, not a group card; add a group with
`change_layout` `{op:'add_part', tab:'<title>', part:{kind:'group', ...}}`. A talk layout mostly uses `entry`, `log`,
`readout`, `list`, `toggle`, `picker` and `button`, with `control: "chat"` for the conversation.
