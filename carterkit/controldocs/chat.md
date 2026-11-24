---
type: chat
label: Chat
icon: bubble.left.and.bubble.right.fill
category: controls
defaultSpan: [4, 4]
addIntent: show
pickerCategory: Readouts
friendlyName: Chat
oneLiner: Messages back and forth
aliases: [messages, conversation, assistant, ai, talk, inbox]
depth: complete
starterPreset: {"label": "Chat"}
io:
  - emits: message
    when: submit
    title: When you send a message
    field: config.target
    type: string
    says: the message text
    example: "Lights off"
    also: It goes to the MeshSocket peer named in Target, or to the whole channel when Target is empty
    since: "2.0.1"
  - receives: lines
    role: show
    type: json
    shape: {"event": "=chat_response", "text": "text", "name": "text?"}
    from: [hub]
    says: a reply broadcast with its text and an optional sender name
    reacts: the reply is added to the bottom of the conversation, shown under the sender name or the Target name
    example: {"event": "chat_response", "text": "Lights off"}
    since: "2.0.1"
  - emits: action
    when: tap
    title: When you answer Claude or stop it
    type: json
    says: "a chat_action: approve (requestId, decision allow|deny|allow_session), stop, session_new, session_switch, session_rename, set_mode or history"
    example: {"msg_type": "chat_action", "chatId": "claude", "action": "approve", "requestId": "r1", "decision": "allow"}
    also: Assistant style only; it rides the channel broadcast like every chat frame
    since: "2.0.1"
  - receives: transcript
    role: show
    type: json
    shape: {"msg_type": "=chat_update", "chatId": "text?", "id": "text", "append": "text?", "done": "true?"}
    from: [hub]
    says: "a hub's streamed reply text, step and approval updates (chat_update), session state (chat_state) and session list (chat_sessions)"
    reacts: the reply grows in place, cards change state, and the header, status strip and Stop button follow the session
    example: {"msg_type": "chat_update", "chatId": "claude", "id": "a1", "append": "Lights off"}
    since: "2.0.1"
  - sample: {"event": "chat_response", "name": "Hub", "text": "Door closed"}
    next: {"event": "chat_response", "name": "Hub", "text": "Build passed"}
card: {"draws": "card", "padding": "0", "says": "The messages run to the card's edge: the header and the composer carry their own padding, so the card adds none until you set one.", "since": "2.0.1"}
fields:
  - name: label
    edit: inline
    depth: surface
    title: Title
    type: string
    description: Header label
    summary: The name shown above the chat
    does: Shows this text in the chat's header bar.
  - name: config
    type: object
    description: "ChatConfig: target, style, showTypingIndicators, showReadReceipts, allowReactions, allowReplies, allowImages, historyCount, markdown, slashCommands, quickReplies, tint"
    summary: Chat settings grouped together
    does: Holds the chat's options (target, look, typing dots, receipts, reactions, replies, images, history, formatting, commands, quick replies, color) in one object.
  - name: allowClear
    type: bool
    description: "Show the local \"Clear Chat\" affordance in the header (default true). Server-driven clears are always honored regardless."
    group: config
    summary: Lets you wipe the chat from here
    does: Shows a Clear Chat menu in the header that empties this device's messages only; other people's windows are untouched.
  - name: allowImages
    type: bool
    description: "No effect yet: the app has no image attachments."
    group: config
    summary: Not wired up yet
    does: Does nothing yet; the chat has no image attachments whichever way this is set.
  - name: allowReactions
    edit: part
    depth: hold
    title: Reactions
    type: bool
    description: allowReactions
    group: config
    summary: Lets people react to messages
    does: Adds a React choice to the long-press menu and shows emoji reactions on messages when on.
  - name: allowReplies
    chip: Chat
    edit: part
    depth: hold
    title: Replies
    type: bool
    description: allowReplies
    group: config
    summary: Lets people reply to a message
    does: Adds a Reply choice to the long-press menu and shows replies in threads when on.
  - name: historyCount
    effect: behavior
    edit: scrub
    depth: hold
    under: label
    title: History
    min: 1
    max: 500
    step: 1
    type: number
    changes: [{in: "2.0.1", note: "Up to 500; the assistant style keeps 200 by default"}]
    description: historyCount
    group: config
    summary: How many messages are kept
    does: Keeps only this many of the latest messages (1 to 500; default 50, or 200 in the assistant style) in the window and in history sent to peers.
  - name: markdown
    type: bool
    default: true
    since: "2.0.1"
    description: "Render markdown (bold, italic, code, links, lists, quotes, code blocks) in messages sent with format markdown (default true)."
    group: config
    summary: Shows formatting in replies
    does: Draws bold, italic, inline code, links, lists and code blocks with a Copy button in messages that carry markdown; off shows the raw text.
  - name: quickReplies
    type: string[]
    since: "2.0.1"
    description: "One-tap replies shown as chips above the message box while it is empty."
    group: config
    summary: Ready-made replies to tap
    does: Shows these replies as chips above the message box; a tap sends one. A hub's chat_state can replace them.
  - name: showReadReceipts
    edit: part
    depth: hold
    title: Read receipts
    type: bool
    description: showReadReceipts
    group: config
    summary: Shows when messages are delivered
    does: Shows delivery and read marks under your messages when on.
  - name: showTypingIndicators
    edit: part
    depth: hold
    title: Typing dots
    type: bool
    description: showTypingIndicators
    group: config
    summary: Shows when someone is typing
    does: Shows animated typing dots while the other side is typing when on.
  - name: slashCommands
    type: object[]
    since: "2.0.1"
    description: "Commands the message box suggests when you type \"/\": [{command, hint}]. A hub's chat_state adds its own."
    group: config
    summary: Commands offered when you type /
    does: Suggests these commands as chips while the message starts with a slash; tap one to fill it in.
  - name: style
    type: enum
    values: [messages, assistant]
    default: messages
    since: "2.0.1"
    description: "messages (bubbles both ways, the default) or assistant (a transcript for talking to an agent: full-width replies, activity and approval cards, sessions, Stop)."
    group: config
    summary: Chat bubbles or an assistant transcript
    does: Switches between message bubbles and an assistant transcript with streamed replies, step cards, Allow/Deny cards, sessions and a Stop button.
    valueHelp: {"messages": "bubbles both ways, like a messaging app", "assistant": "replies run full width with steps, approvals and sessions, for talking to Claude"}
  - name: systemMessageEvents
    type: string[]
    description: "No effect yet: the app does not read it."
    group: config
    summary: Events that show as notices
    does: Does nothing yet; event names listed here are not shown as system notes.
  - name: target
    edit: inline
    depth: surface
    title: Target
    type: string
    description: target
    group: config
    summary: Who to chat with
    does: Sends your messages to the named MeshSocket peer as a private companion chat; leave it empty to chat with the whole channel.
  - name: tint
    type: color
    changes: [{in: "2.0.1", note: "Fills your bubbles and colors the highlights (the bubble color slot)"}]
    description: "Color of your bubbles and highlights; unset they follow the theme accent."
    group: config
    summary: The color of your messages
    does: Fills your message bubbles and colors names, reply marks and the send arrow; unset, the bubbles keep the theme's accent gradient.
themeFields:
  - use: controlPadding
    since: "2.0.1"
    does: Pads the chat inside its card (default 0, so messages run to the card edge).
  - use: cornerRadius
    summary: How round the card corners are
    does: Rounds the chat card's corners from 0 to 30 pt (default 12).
  - use: surfacePrimary
    does: Fills the card behind the chat with this color, default a faint white wash.
  - use: accentColor
    summary: The main highlight color
    does: Sets the accent color the chat uses for highlights, default a soft indigo.
  - use: secondaryColor
    summary: The softer text color
    does: Colors secondary text such as names and timestamps, default a dimmed white.
  - use: borderColor
    summary: The card's outline color
    does: Colors the outline drawn around the card.
  - use: borderWidth
    does: Sets the card outline from 0 to 5 pt (default 1); 0 hides it.
  - use: labelFontSize
    does: Sets the header label size from 8 to 24 pt (default 12).
  - use: foregroundColor
    does: Colors the main message and label text, default white.
  - use: tertiaryColor
    does: Colors the faintest text and ink, default a very dim white.
colorSlots:
  - slot: bubble
    default: primary
    alias: config.tint
    since: "2.0.1"
    summary: The color of your messages
    does: Fills your message bubbles and colors names, reply marks, read ticks and the send arrow; until the layout picks a color the bubbles keep the theme's accent gradient and the marks follow the primary role.
  - slot: text
    default: neutral
    since: "2.0.1"
    summary: The color of the message text
    does: Colors the words of incoming messages and the message box, the typing dots and the faint bar washes; until set it follows the neutral role, the text color.
---

# Chat

A real-time messaging interface that supports sending and receiving messages over MeshSocket. Ideal for device-to-device communication, command logs, or interactive chatbots.

## Type
`"chat"`

## Relevant Fields
Inherits all [[shared-properties]]. Key fields:

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `label` | string | falls back to `id` | Header label |
| `config.target` | string | — | MeshSocket peer **name** to route messages to. Set this for companion/bot chat; omit for channel chat |
| `config.showTypingIndicators` | bool | `true` | Show typing bubbles |
| `config.showReadReceipts` | bool | `true` | Show read receipts |
| `config.allowReactions` | bool | `true` | Allow emoji reactions on messages |
| `config.allowReplies` | bool | `true` | Allow threaded replies |
| `config.allowImages` | bool | `false` | Allow image attachments (no effect yet) |
| `config.allowClear` | bool | `true` | Show the local **Clear Chat** control in the header. Server-driven `chat_clear` frames are honored regardless of this flag |
| `config.historyCount` | number | `50` (`200` assistant) | Number of messages to keep in history (1–500) |
| `config.style` | enum | `messages` | `messages` (bubbles) or `assistant` (transcript with activity/approval cards, sessions, Stop) |
| `config.markdown` | bool | `true` | Render markdown in messages sent with `format: "markdown"` |
| `config.slashCommands` | object[] | — | `[{command, hint}]` suggested when the draft starts with `/` |
| `config.quickReplies` | string[] | — | One-tap reply chips shown while the message box is empty |
| `config.tint` | color | theme accent | Your bubbles and highlights (the `bubble` colour slot) |

## Message actions (long-press)

Long-press any message bubble for an iMessage-style menu: **Copy** (the message text),
**Reply** (when `allowReplies`), **React** (emoji, when `allowReactions`), and **Delete**
(removes it from *this* device's window only). The old tap-to-reveal reaction bar is gone —
reactions now live in this menu.

## Clearing the window

Two independent ways to wipe the log:

- **Local** — the header's **Clear Chat** menu (shown when `config.allowClear` is true, the
  default) empties this device's window only. It does **not** notify peers.
- **Server-driven** — the channel/companion **authority** clears every member's window by
  emitting a `chat_clear` frame. In channel mode it rides the shared `broadcast` multiplexer
  like every other chat frame; in companion (`config.target`) mode it arrives as a broadcast:

  ```json
  // channel mode
  "broadcast_request": { "msg_type": "chat_clear", "chatId": "team-chat" }
  // companion mode
  "broadcast": { "event": "chat_clear" }
  ```

  An **absent `chatId`** clears every chat control on the channel; a present one targets just
  that control's `id`. `chat_clear` is **wire API** — never rename it.

## Assistant style

`config.style: "assistant"` turns the chat into a transcript for talking to an agent through a hub
(the Claude bridge, `CAR-TER-workspace/claude-bridge`). It needs a connection and no `target`; with a
`target` set the chat keeps the messages look.

- **Your messages** are bubbles on the right with a status: a clock while sending, a tick once the hub
  has it, and a red mark with **Retry** if the hub hasn't answered within 10 seconds.
- **Replies** run full width with markdown (bold, italic, inline code, links, lists, quotes, headings
  and code blocks with **Copy** and keyword colour). A reply streams in place; a small caret shows it
  is still being written.
- **Steps** ("Read CARChat.swift", "Bash swift test") are collapsible cards with a spinner, tick or
  cross; tap one to see its output.
- **Approvals**: when the agent wants to run a tool, an orange card shows the tool and command with
  **Deny**, **Allow once** and **Always** (for this session). A tap is sent once; the card waits for the
  hub and then shrinks to a one-line chip. If the hub never confirms within 15 seconds the buttons come
  back. Nothing runs without a tap unless the session's mode says so.
- **Header**: a dot (green idle, accent while working), the session title, a **Sessions** button
  (switch, new, rename) and the ⋯ menu with **Stop**, **Permissions** (Ask, Auto-edit, Plan, and Bypass
  behind a confirmation) and **Clear Chat**. A strip below shows the folder, mode, model and cost.
- **Message box**: grows to six lines; Send becomes **Stop** while the agent works and the box is
  empty; chips offer slash commands as you type `/` (from `config.slashCommands` and the hub) and quick
  replies when the box is empty.
- **History** reloads after a relaunch (the store keeps the transcript), the hub sends the current
  session on every join, and scrolling to the top loads older pages.

Links open only for `http`, `https` and `mailto`; any other link stays plain text.

## Examples

### Device-to-device chat
Chat with a hub peer, with typing dots, receipts, reactions and replies on, and a long history.
```json
{
  "type": "chat",
  "id": "team-chat",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Team Chat",
  "config": {
    "target": "hub-server",
    "showTypingIndicators": true,
    "showReadReceipts": true,
    "allowReactions": true,
    "allowReplies": true,
    "historyCount": 100
  }
}
```

### Companion chat
Talk privately to one named peer, with no images and a short history.
```json
{
  "type": "chat",
  "id": "companion-chat",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Assistant",
  "config": {
    "target": "companion",
    "allowImages": false,
    "allowReplies": false,
    "historyCount": 20
  }
}
```

### Quiet read-only log
Show channel messages without typing dots, receipts, reactions or a Clear Chat control.
```json
{
  "type": "chat",
  "id": "channel-log",
  "position": [4, 0],
  "span": [4, 4],
  "label": "Channel Log",
  "config": {
    "showTypingIndicators": false,
    "showReadReceipts": false,
    "allowReactions": false,
    "allowReplies": false,
    "allowClear": false,
    "tint": "#34C759"
  }
}
```

### Claude chat
Talk to Claude Code through the Claude bridge: a full-page assistant transcript with session commands.
```json
{
  "type": "chat",
  "id": "claude",
  "position": [0, 0],
  "span": [4, 6],
  "label": "Claude",
  "config": {
    "style": "assistant",
    "historyCount": 300,
    "slashCommands": [{"command": "/new", "hint": "New session"}, {"command": "/compact"}],
    "quickReplies": ["Continue", "Run the tests"]
  }
}
```

## Wire Protocol

When `config.target` is set, the chat routes to that peer by name (companion mode):

**Outgoing** — every message you send:
```json
"route_msg_noreply": {
  "target_name": "companion",
  "type": "chat_message",
  "payload": { "text": "your message" }
}
```

**Incoming** — the companion replies with a broadcast the chat listens for:
```json
"broadcast": { "event": "chat_response", "text": "the reply" }
```
The optional `name` / `sender.name` / `from` field on the broadcast sets the reply's display name; otherwise it falls back to the target name.

> The companion (server side) must wait for the MeshSocket welcome before routing — connect, `wait_until_ready()`, then wait for the welcome event before sending.

Without `config.target` (channel mode) the chat sends a `chat_message` event and listens on `chat_message` for the whole channel.

### Assistant style frames

Everything rides the channel `broadcast` (`broadcast_request` with a `msg_type`), so in a room every
frame is end-to-end encrypted. Frames carry `chatId` (the chat control's `id`); a frame for another
chat is ignored, and one without `chatId` reaches every chat on the channel.

**`chat_message`** keeps its shape and gains optional fields. An older app shows the text and ignores
the rest.

| Field | Meaning |
|-------|---------|
| `role` | `user`, `assistant`, `system` or `tool` (default: `user` for your own, else `assistant`) |
| `kind` | `text` (default), `activity` (a step card), `approval` (a permission card) or `notice` |
| `format` | `"markdown"` to render markdown |
| `sessionId` | the hub session the line belongs to |
| `status` | `sent`, `delivered` or `read` (the hub's echo of your message sets `sent`) |
| `streaming` | `true` while more text will be appended |
| `activity` | `{tool, title, detail?, state: running\|done\|failed}` |
| `approval` | `{requestId, tool, summary, detail?, options: [deny, allow, allow_session], state?}` |

Your own message goes out with `chatId` and shows as sending until the hub echoes the same `id`.

**`chat_update`** (hub → phone) changes a message already on screen:
```json
{"msg_type": "chat_update", "chatId": "claude", "id": "a1", "append": "more text"}
{"msg_type": "chat_update", "chatId": "claude", "id": "a1", "done": true}
{"msg_type": "chat_update", "chatId": "claude", "id": "t3",
 "set": {"activity": {"state": "failed", "detail": "exit 1"}}}
{"msg_type": "chat_update", "chatId": "claude", "id": "p2", "set": {"approval": {"state": "allowed"}}}
```
`append` adds text in order; `done` ends streaming; `set` may change `text`, `status`,
`activity.state/detail` and `approval.state` (`allowed`, `allowed_session`, `denied`, `expired`).
An update that arrives before its message is held until the message arrives.

**`chat_state`** (hub → phone): `{chatId, sessionId, title, busy, mode, cwd, model, cost?, commands:
[{command, hint}], quickReplies: [..]}` drives the header, status strip, Stop and chips. `mode` is
Claude Code's permission mode (`default`, `acceptEdits`, `plan`, `bypassPermissions`).

**`chat_sessions`** (hub → phone): `{chatId, current, sessions: [{id, title, cwd?, updated?, busy?}]}`.

**`chat_action`** (phone → hub): `{chatId, action, ...}`:

| `action` | Fields |
|----------|--------|
| `approve` | `requestId`, `decision`: `allow`, `deny` or `allow_session` |
| `stop` | — |
| `session_new` | `cwd?` (a folder name the hub knows) |
| `session_switch` | `sessionId` |
| `session_rename` | `sessionId`, `title` |
| `set_mode` | `mode` |
| `history` | `before` (the oldest message id on screen), `limit` |
| `retry` | `id` |

**Joining**: on load and on every reconnect the chat broadcasts `chat_sync_request {from, chatId}`;
the hub answers with `chat_state`, `chat_sessions` and a `chat_snapshot {to, chatId, sessionId,
hasOlder, messages}` of the session's latest lines (only the member named in `to` applies it). A
snapshot for a different session replaces the transcript. `chat_clear` works as in the messages look.

## Related
- [[control-def]] — Base fields
- [[sync]] — Real-time data sync

