---
type: actions
depth: complete
label: Actions
icon: bolt.fill
category: system
fields:
  - name: method
    edit: data
    tab: advanced
    type: string
    description: Transport method (meshsocket, mqtt, http, local, player, open)
    summary: "How the action travels"
    does: "Picks the wire the action goes out on: meshsocket, mqtt, http, local (the on-device store), player (the layout's audio player) or open (opens a link on the device)."
  - name: mode
    type: string
    description: Send mode (broadcast = fire and forget, request = await a reply; only route_msg replies) — meshsocket only
    summary: "Wait for a reply or not"
    does: "broadcast sends and moves on; request waits for the reply, which only a route_msg command ever gets (meshsocket only)."
  - name: event
    edit: data
    tab: advanced
    type: string
    description: MeshSocket frame type, sent verbatim — must be a relay verb (broadcast_request, route_msg, route_msg_noreply); the command name goes in payload.msg_type
    summary: "The message type sent"
    does: "Sent as-is as the MeshSocket frame type, so it must be a relay verb such as broadcast_request; the command name goes in the payload instead."
  - name: payload
    edit: data
    tab: advanced
    type: object
    description: Data to send (supports {{value}} substitution); for broadcast_request include msg_type so servers can demux
    summary: "The data to send"
    does: "The body sent with the action, with {{value}} replaced by the control's current value."
  - name: source
    type: string
    description: Named entry in the layout's sources (mqtt/http/local)
    summary: "Which connection to use"
    does: "Sends through the layout's named source (mqtt, http or local) instead of spelling out the address."
  - name: topic
    edit: data
    tab: advanced
    type: string
    description: MQTT topic to publish to
    summary: "Where to publish"
    does: "The MQTT topic the message is published to."
  - name: retain
    type: bool
    default: false
    description: Publish with the MQTT retained flag
    summary: "Keep the last message"
    does: "Publishes with the MQTT retained flag so new subscribers get the last value straight away."
  - name: url
    edit: data
    type: string
    description: Absolute request URL (http), or the link to open (method open, required)
    summary: "The full web address"
    does: "The absolute address an http action requests, or the link an open action opens."
  - name: path
    type: string
    description: Path against the source's baseURL (http)
    summary: "The part after the host"
    does: "The path added to the source's base address for an http action."
  - name: httpMethod
    tab: advanced
    type: string
    description: HTTP verb (default POST with a payload, GET without)
    summary: "GET, POST and so on"
    does: "The HTTP verb used; it is POST when there is a payload and GET when there is not."
  - name: headers
    type: object
    description: Extra HTTP headers for this action
    summary: "Extra request headers"
    does: "Adds these headers to this action's http request only."
  - name: op
    type: enum
    values: [insert, update, upsert, delete, select, set, increment, decrement, toggle, { value: form, since: "2.0.1" }]
    description: Local-store operation; set/increment/decrement/toggle write a singleton collection (local)
    summary: "What to do to the data"
    does: "Chooses the on-device store operation the action runs: write, change, remove or read rows, or adjust a single saved value."
    valueHelp: {"insert": "adds a new entry to the collection", "update": "changes the fields you name on the entry with this id", "upsert": "updates the entry if it exists, otherwise adds it", "delete": "removes the entry with this id", "select": "moves the collection's selection to the entry with this id", "set": "patches the named fields of a singleton collection's one row", "increment": "adds the step to a number field of a singleton collection", "decrement": "subtracts the step from a number field of a singleton collection", "toggle": "flips a true or false field of a singleton collection", "form": "opens the entry sheet for the collection instead of writing"}
  - name: collection
    edit: data
    type: string
    description: Collection the op targets (local)
    summary: "Which list to change"
    does: "The on-device collection the operation reads or writes."
  - name: id
    type: string
    description: Record id for update/upsert/delete/select; tokens such as {{selected}} allowed (local)
    summary: "Which entry"
    does: "The entry the operation acts on; {{selected}} uses the collection's current selection."
  - name: set
    type: object
    description: Declared field → value for insert/update/upsert and the singleton set op; supports {{value}} and the store tokens (local)
    summary: "The values to save"
    does: "The field values written by insert, update, upsert or a singleton set, with {{value}} and the store tokens filled in first."
  - name: field
    type: string
    description: Singleton field an increment/decrement (number or integer) or toggle (bool) changes (local)
    summary: "Which saved value"
    does: "The single field of a singleton collection that increment, decrement or toggle changes."
  - name: by
    bounds: none
    type: number
    default: 1
    description: Step for increment/decrement; any non-zero number or an exact token such as {{value}}; decrement subtracts it; integer fields take whole steps only (local)
    summary: "How much to add or take"
    does: "The step an increment or decrement applies, 1 when unset; a decrement subtracts it, and whole-number fields only take whole steps."
  - name: verb
    since: "2.0.1"
    type: string
    description: "Player command when method is player: play, pause, toggle, stop, next, previous, seek, skip, like, dislike, shuffle, repeat (see [[audio]])"
    summary: "Which player command"
    does: "The command sent to the layout's audio player, such as toggle, next or seek."
  - name: value
    since: "2.0.1"
    type: json
    description: "The player command's amount: seconds for seek, plus or minus seconds for skip; a number or a token such as {{value}} (player)"
    summary: "How far to seek or skip"
    does: "Gives seek its position and skip its jump, in seconds; {{value}} takes a slider's value."
  - name: confirm
    edit: ask
    summary: "Ask before sending"
    does: "Shows the app's own confirmation dialog first; the action goes out only when the user taps the confirm button. It applies to taps, form submits and drags in the app; a widget, Live Activity, Control Center or Siri press cannot draw the dialog, so those never fire it."
    title: Confirm first
    type: enum
    values: [dialog]
    valueHelp: {"dialog": "a dialog drawn by the app that names this layout and where the action goes; Cancel sends nothing; widgets, the Dynamic Island, Control Center and Siri never fire it, so a tile bound to it is not offered"}
    description: dialog = ask in the app's confirmation dialog before sending; Cancel, or 60 s without an answer, sends nothing (the control's own confirm true is the Undo pill)
  - name: confirmTitle
    summary: "The dialog's question"
    does: "The headline of the confirmation dialog; without it the control's label is used."
    title: Dialog title
    type: string
    description: Confirmation dialog headline (default the control's label; up to 80 characters)
  - name: confirmMessage
    summary: "More detail under the question"
    does: "A line or two under the headline that says what will happen."
    title: Dialog message
    type: string
    description: Confirmation dialog body text (up to 600 characters)
  - name: confirmLabel
    summary: "The word on the confirm button"
    does: "The text on the button that sends the action, such as Remove or Restart; Confirm when unset."
    title: Confirm button
    type: string
    description: Confirm button text (default Confirm; up to 24 characters)
  - name: destructive
    summary: "Mark it as hard to undo"
    does: "Draws the dialog's confirm button in red, for removals and other changes that cannot be taken back."
    title: Destructive
    type: bool
    default: false
    description: Red confirm button in the confirmation dialog
  - name: expand
    edit: pick-control
    axis: group
    summary: "Open a group's expanded view"
    does: "Expands the group (or, from a control inside a list row, that list's row) with this id, as if its card was tapped. No transport is used, so `method` can be left out."
    title: Expand group
    type: string
    description: Expand the group with this id (see group-def Expand). No method needed
  - name: collapse
    edit: pick-control
    axis: group
    summary: "Close a group's expanded view"
    does: "Closes the expanded view when it was opened from the group (or list row) with this id; nothing happens otherwise."
    title: Collapse group
    type: string
    description: Close the expanded view of the group with this id
  - name: toggleExpand
    edit: pick-control
    axis: group
    summary: "Open or close a group's expanded view"
    does: "Closes the group's expanded view when it is open, opens it when it is not."
    title: Toggle expand
    type: string
    description: Expand the group with this id, or collapse it when already expanded
---

How controls send commands — the outbound half of the **standardized connection
block**. The payload vocabulary (`{{value}}` and friends) is identical across
transports; `method` picks the wire.

**Edit hint — the Binding view.** The fields marked `edit: data` (`method`, the address for each method: `event`, `topic`, `url`, `collection`; `payload`, with `{{value}}`) are the ones the edit pose's binding view edits up front as what using the control sends. A payload must be a JSON object; the other keys (`mode`, `headers`) stay as written.

**Edit hint — Ask first.** `confirm` names `edit: ask`: the binding view's send card asks what a tap does (Send, or one of the `edit: pick-control` / `axis: group` fields here, `expand`, `collapse`, `toggleExpand`, with a group picked from the layout) and whether it asks first: Never, Undo after (the control's own `confirm: true` pill, offered when the control's doc has it) or Ask before (`confirm: "dialog"`), with the app's dialog drawn live so `confirmTitle`, `confirmMessage` and `confirmLabel` are typed on it and `destructive` turns its button red.

## Definition

```json
"action": {
  "method": "meshsocket",
  "mode": "broadcast",
  "event": "broadcast_request",
  "payload": { "msg_type": "set_power", "state": "{{value}}" }
}
```

## `event` vs `msg_type` (meshsocket)

The app sends `event` **verbatim as the MeshSocket frame type**, and the relay
only dispatches its own verbs — `broadcast_request` (fan-out to every other
member of the channel), `route_msg` (targeted request/reply) and
`route_msg_noreply` (targeted fire-and-forget). Any other name (`set_power`,
`broadcast`, `arm`, …) is silently dropped: nothing errors, no server handler
ever runs, the control does nothing.

So the *command name* never goes in `event`. Put it in **`payload.msg_type`** —
the relay re-emits a `broadcast_request` to the channel as a `broadcast` frame,
and servers demux on `msg_type` (carterkit's `Hub.on("set_power")` and
`bind.command("set_power")` are the two halves of exactly this shape).

Targeted send, when you hold a live relay-assigned `target_id` (a name is *not*
resolved here — use `route_msg_noreply` with `target_name` for that):

```json
"action": {
  "method": "meshsocket",
  "mode": "request",
  "event": "route_msg",
  "payload": { "target_id": "<relay id>", "type": "set_power",
               "payload": { "state": "{{value}}" } }
}
```

The same command over other transports (see [[sources]]):

```json
{ "method": "mqtt", "topic": "power/set", "payload": "{{value}}" }
{ "method": "http", "path": "/api/power", "httpMethod": "POST",
  "payload": { "state": "{{value}}" } }
{ "method": "local", "op": "insert", "collection": "events",
  "set": { "kind": "power", "state": "{{value}}", "at": "{{now}}" } }
```

## Modes (meshsocket)

| Mode | Behavior |
|------|----------|
| `broadcast` | Fire and forget — the mode for `broadcast_request` and `route_msg_noreply` |
| `request` | Send + await response — only meaningful with `route_msg` (the relay routes the target's reply back); on a `broadcast_request` nothing ever replies, so the tap just waits out the timeout |

Need an answer to a broadcast command? Use the round trip instead: fire the
command, and [[sync]] the control to the state broadcast the server sends back.

MQTT publishes and HTTP requests are fire-and-forget; failures surface in the
connection console. Ack'd commands (layout `state.acks`) are a MeshSocket
contract and don't apply to mqtt/http actions.

## Substitution

`{{value}}` in any string becomes the current control value:
- [[toggle]]: `true` / `false`
- [[slider]]: `75.0`
- [[picker]]: `"Ocean"`

A string that is *exactly* `"{{value}}"` keeps the value's native type (numbers
stay numbers, bools stay bools). Over MQTT, a string payload publishes as raw
bytes (`ON`, not `"ON"`); objects publish as JSON.

`{{secret:name}}` fills in a credential from the phone's Keychain when the
action is sent, never earlier ([[layout-config#Secrets]]). It works in an HTTP
action's `url` path/query, `headers` and `payload`, an MQTT action's `payload`,
and a MeshSocket action's `payload`. Only the text you wrote in the action is
filled in; a `{{secret:…}}` that arrives inside `{{value}}` is sent as plain
text. The secret must be allowed at the destination:

- an HTTP or MQTT action goes to its host, which must be a declared source's
  host or listed in the secret's `hosts`. An absolute `url` on any other host
  needs `"hosts": ["that.host"]` in the declaration;
- a MeshSocket action goes to every peer in the room, so the secret needs
  `"mesh": true`. Without it the action is not sent and the console logs
  `secret <name> not allowed for the mesh`.

## Local store

With `method: "local"` an action writes the layout's on-device [[local-store]]
instead of sending anything. `op` is one of `insert`, `update`, `upsert`,
`delete` or `select`; `collection` names the target; `id` picks the row for
update/upsert/delete/select (`"{{selected}}"` uses the collection's selection
cursor) and `set` maps declared fields to values for insert/update/upsert.
`payload` is not used. Tokens are substituted into `set` and `id` first —
`{{value}}` and the control's own tokens plus `{{now}}`, `{{today}}`,
`{{startOfWeek}}`, `{{startOfMonth}}`, `{{startOfYear}}` and `{{selected}}` —
and an exact-token string keeps its native type, so `"pages": "{{value}}"` from a
[[stepper]] stores a number. Values are validated against the declared types
(reject, never coerce); a failure is a console line and a red `Local` pipe, never
an alert. Delete is by `id` only.

A [[form]]'s `submit` action also gets `{{form}}` (the whole draft object) and
`{{form.<field>}}` (one draft field), on any transport: `"set": "{{form}}"` for a
local insert/update, `"payload": "{{form}}"` for http or meshsocket.

A collection declared `singleton: true` holds exactly one row, and four more ops
write it without an `id`: `set` patches the named fields, `increment` /
`decrement` add or subtract `by` (default 1) from a number or integer `field`,
and `toggle` flips a bool `field`. Each creates the row from the collection's
`defaults` on its first write.

These four are what the editor's Action tab writes: its verbs Record time, Add 1,
Subtract 1 and Set to… compile to `set` with `{"field": "{{now}}"}`, `increment`,
`decrement` (no `by`) and `set` with one literal field.

### Open the entry sheet (`op: "form"`)

`{ "method": "local", "op": "form", "collection": "walks" }` writes nothing: the
tap opens the store's entry sheet (the same one the entries menu opens), and the
entry is saved from there. The button keeps its type, size and place. Wire ›
Use it here offers it as Form beside Quick-add (SPEC 7.5).

### Confirmation and Undo

A control with `"confirm": true` (the editor's **Show confirmation**, on the Action
tab; off by default) shows a short pill after each of its local writes lands:
what changed and an **Undo** button, e.g. `Count · 84  [Undo]`. The pill stays for
3 seconds; the control's next write replaces it, and a write from a control without
`confirm` takes it down. Undo is one level:

- a singleton op (`set` / `increment` / `decrement` / `toggle`) puts the touched
  fields back to their prior values (a first write goes back to the default, else
  `null`) through an ordinary `set`;
- an `insert` removes the new entry, a `delete` brings the entry back from Recently
  deleted, and an `update` / `upsert` restores the row exactly.

A [[form]]'s submit follows the submitting button's `confirm`. Without `confirm` a
write is silent. The entry sheet and the data browser always offer Undo for their
own adds, edits and deletes.

```json
{ "method": "local", "op": "update", "collection": "books", "id": "{{selected}}",
  "set": { "rating": "{{value}}" } }
{ "method": "local", "op": "increment", "collection": "counter", "field": "count" }
{ "method": "local", "op": "toggle", "collection": "settings", "field": "muted" }
```

### Confirm dialog

`"confirm": "dialog"` on an action asks first: the app draws its own confirmation
dialog over the whole screen and sends the action only when the user taps the
confirm button. **Cancel**, or 60 seconds without an answer, sends nothing, and a
[[toggle]] the tap already flipped goes back. It works on any action and any
transport (a [[long-press]] action, a row or chart tap, a local write). The dialog is
app chrome, not layout styling: it names the layout and where the action goes
(`Workshop` over `Layout · Connect+ · lights`), with `confirmTitle` (default the
control's label), `confirmMessage`, `confirmLabel` (default `Confirm`) and
`destructive: true` for a red confirm button.

```json
"action": {
  "method": "meshsocket", "mode": "broadcast", "event": "broadcast_request",
  "payload": { "msg_type": "item.remove", "id": "{{value}}" },
  "confirm": "dialog", "confirmTitle": "Remove this item?",
  "confirmMessage": "It is removed from the hub.", "confirmLabel": "Remove",
  "destructive": true
}
```

This is a different option from the control's `"confirm": true` (the Undo pill
above): the pill reports a local write after it lands, the dialog stops an action
before it is sent. Shortcuts, widgets and Control Center do not offer an action that
asks first: it fires only in the app.

## Open a link (`method: "open"`)

`{"method": "open", "url": "https://example.com"}` opens a link on the device (no transport, nothing is sent to the hub). `url` is required and must be a non-empty string; `{{...}}` substitution is allowed in it. Allowed schemes: `http`, `https` and other app schemes such as `mailto:` or `tel:`. Blocked schemes: `javascript`, `file`, `data`, `blob` and `about`; the validator rejects them as `bad_action`. An `http` or `https` url must have a host.

## Expand and collapse

`{"expand": "<group id>"}`, `{"collapse": "<group id>"}` and `{"toggleExpand": "<group id>"}` act
on the app's expanded view instead of a transport (leave `method` out). Any control can carry
one: a "More" button with `"action": {"expand": "pkg"}` opens group `pkg` from anywhere in the
layout. A control inside a list row names the list's id (`{"expand": "packages"}`) and opens its
own row. They are the same path as the group's own tap, an `expand.trigger` control and the hub's
`sheet` frame ([[group-def#Expand]]). An id that matches nothing on screen does nothing.

## Audio player

`{"method": "player", "verb": "toggle"}` sends a command to the layout's [[audio]] player
instead of a transport. `verb` is `play`, `pause`, `toggle`, `stop`, `next`, `previous`, `seek`,
`skip`, `like`, `dislike`, `shuffle`, `repeat`, `volume` or `output`; `value` carries seek's position
and skip's jump in seconds, usually `"{{value}}"` from a slider, the hub's volume from 0 to 1, or
`hub` / `phone` for `output`. See [[audio]] "Actions".

## Hub prompts

A layout's hub can ask the user to confirm something (before it installs, removes or
deletes anything) with the routed `prompt` verb on the layout's socket. The app draws
the same frame, naming the hub and its connection (`Example hub` over
`Hub · Connect+ · lights`), one prompt at a time, and answers with a
`broadcast_request` the hub receives like any action:

```json
{ "id": "req-7", "title": "Remove the package?", "message": "You can install it again later.",
  "confirm": { "label": "Remove", "role": "destructive" }, "cancel": { "label": "Keep" },
  "timeoutS": 60, "hub": "Example hub" }

{ "msg_type": "prompt_reply", "id": "req-7", "choice": "confirm", "from": "<device>" }
```

`choice` is `confirm`, `cancel`, `timeout` or `busy`. Only the layout on screen's own
connection may ask (and, when the layout names a `state.authority`, only a frame whose
`from` is that authority); at most 3 wait behind the one shown and 5 are taken per 30
seconds, the rest answer `busy`. The full wire contract is in `docs/HUB-PROMPT.md`.

## Examples

### Remove with a confirmation dialog
Asks first, then tells the hub to remove an item only if the user confirms.
```json
{
  "method": "meshsocket", "mode": "broadcast", "event": "broadcast_request",
  "payload": { "msg_type": "item.remove", "id": "{{value}}" },
  "confirm": "dialog", "confirmTitle": "Remove this item?",
  "confirmMessage": "It is removed from the hub.", "confirmLabel": "Remove",
  "destructive": true
}
```

### Count a tap in the local store
Adds 1 to the saved count on the phone each time the control is tapped.
```json
{ "method": "local", "op": "increment", "collection": "counter", "field": "count" }
```

### Open a group from a button
Opens the expanded view of the group with this id, with no transport involved.
```json
{ "expand": "pkg" }
```

### Open a link
Opens an https link in the browser.
```json
{ "method": "open", "url": "https://example.com/docs" }
```

## Related

- [[control-def]] — every control can have an action
- [[sources]] — MQTT/HTTP source declaration
- [[layout-config#Secrets]] — `{{secret:name}}` and where a secret may be sent
- [[local-store]] — the on-device store `local` actions write
- [[long-press]] — alternate action on long press
