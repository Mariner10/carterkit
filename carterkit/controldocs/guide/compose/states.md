---
id: states
title: States
answers: ["what does a control show before data", "how do I show an offline message", "how do I mark old data", "how do I make something turn red when it is wrong", "how do I hide a control until it is needed", "how do I disable a button", "what colours mean ok, warning and error", "how do I show an empty list", "what is an alarm twin"]
words: [value, control, card, accent]
see: [data, motion, colour-map, house-rules, groups, readouts]
---
# States

A control is in one of a few states: it has no value yet (empty), it is waiting (loading), it has a value that is
old (stale), it holds a fault (alarm), or it is not meant to be touched (disabled) or seen (hidden). This page says
what each looks like, which key sets it, and how to keep red for the one thing that is actually wrong.

## In short

1. Every control shows something before data: give it a `defaultValue` (see [[data]]). Do not leave a blank to fill.
2. Old data is opt-in: set `liveness.staleAfter` on the layout, or `staleAfter` on one `sync` binding.
3. Red, amber and green are information. Use the theme's status colours or a statusLight's `statusColors`, only for a
   status.
4. `visible` hides a control until a condition holds; `enabled` dims it and stops touches.
5. For an alarm, put two controls at the same place with opposite `visible` conditions: the calm one and the red one.

## How it works

### Empty, loading, stale and blocked

Three states belong to every control and are never written in a layout: **empty** (no value yet, the control draws
its placeholder), **stale** (the last value is old: the control dims it and says when it came) and **blocked** (the
control cannot get values, says why and offers Retry). A control that has never had a value is not stale: it shows
"No data yet" until the first one. Loading a sensor or a permission shows a short message on the control itself.

What you decide is what it shows first.

- **A value or a seed.** `defaultValue` (or the layout's `sampleValues`) is the value shown until the first real one.
  Give a list its rows, a chart its dataset, a log its lines, so the page looks finished at once (see [[data]]).
- **A list with no rows.** A list or card list bound to the local store shows its empty line: `emptyText`, else "No
  <label> yet". Write `emptyText` in the words a person would say ("Nothing planted yet").
- **A dynamic group.** Give it one child in the file (a label such as "Nothing playing") for before the hub speaks.

### Stale: old data

Staleness is opt-in. Without it a value looks live forever, even if the hub went quiet hours ago.

- Layout-wide: `"liveness": {"staleAfter": 120}` (seconds) applies to every synced control.
- One control: `staleAfter` on its `sync` entry overrides the layout. `0` turns it off for a control that changes
  rarely (a picker, a toggle).
- A web poll goes stale by itself after about three poll intervals.
- Allow more than 120 s for a phone's sensor feed, or it flickers stale when the phone sits still.

To show a message only when a feed has died, give a label `"visible": {"when": "<control id>", "stale": true}`: it
appears when that control goes quiet and leaves when data returns. See [[visibility]] and [[sync]].

### Status colours

The theme carries four status colours: `statusOK` (green), `statusWarn` (amber), `statusError` (red) and
`statusInfo` (blue), with a value in each of `light` and `dark`. Status lights, good and bad deltas and log lines
(`success`, `warn`, `error`, `info`) use them, so a layout that sets them once stays consistent. See [[theming]] and
[[colour-map]].

A statusLight takes a state word (`online`, `degraded`, `offline`) and shows the colour listed for it in
`statusColors`; a word not listed keeps the light's `tint`, which starts as the theme's OK green. `style: "badge"`
spells the word out on a pill, so colour is not the only signal. `defaultValue` is the state it starts in. See
[[status-light]].

Colour is for status. The layout's single accent stays the colour of everything you touch (see [[house-rules]]).

### Showing and hiding: visible and enabled

Both take the same condition and work on any control or group.

| Key | When the condition is false |
|---|---|
| `visible` | the control is hidden (its place stays empty, nothing reflows) and ignores touches |
| `enabled` | the control stays on screen, dimmed, and ignores touches |

A condition is a comparison: `{"when": "<control id>", "operator": "lt", "value": -15}`, or several joined with
`all`, `any` and `not`. `eq` is the default operator; there is no coercion (`3` is not `"3"`). A control with no value
yet satisfies only `exists: false`, so a rule on it hides the control until data arrives. Fades use the `gentle`
profile (see [[motion]]). See [[visibility]] for refs, `exists` and a form cell.

### The alarm twin

An alarm is two controls, not one control that changes colour. Place two controls at the same `position` and
`span`, one with a condition that is true while all is well and one with the opposite. The calm one wears the
layout's normal look; only the fault one is red. The value decides which is on screen, so styling never carries state.

The two conditions must be complementary: `lt -15` and `gte -15`, never `lt -15` and `gt -10`, which leaves a gap
where neither shows.

## Works with

- [[data]]: `defaultValue`, `sampleValues` and `staleAfter` live beside `sync`.
- [[motion]]: a pulsing statusLight draws the eye to a fault; use it on the fault twin only.
- [[groups]]: a group's own `visible` and `theme` turn a whole card into the fault card.

## Where its colours show

`statusOK`, `statusWarn`, `statusError` and `statusInfo` colour a statusLight with no matching `statusColors` entry,
good and bad deltas on a statTile, and log lines. A `statusColors` hex wins over the theme for that light. A fault
card may carry its own `theme` (a faint red `surfacePrimary` and a red `borderColor`), see [[groups]].

## Examples

### A status light with state words

A link light that starts as "degraded" and follows the hub's `link` message.

```json
{
  "type": "statusLight",
  "id": "st-link",
  "position": [0, 0],
  "span": [1, 2],
  "label": "Uplink",
  "style": "badge",
  "statusColors": { "online": "#34C759", "degraded": "#FF9500", "offline": "#FF453A" },
  "defaultValue": "degraded",
  "sync": [
    {
      "method": "meshsocket",
      "type": "listen",
      "event": "broadcast",
      "filter": { "msg_type": "link" },
      "valuePath": "state",
      "staleAfter": 30
    }
  ]
}
```

Looks like: an amber pill reading "degraded" that turns green or red with the hub's word, and dims if the hub goes
quiet for 30 seconds.

### An alarm twin

A freezer dial with two controls over the same place: a green badge while it is cold enough, a red one when it is
not.

```json
[
  {
    "type": "gauge",
    "id": "st-freezer",
    "position": [0, 0],
    "span": [4, 2],
    "label": "Freezer, °C",
    "min": -30,
    "max": 10,
    "defaultValue": -18,
    "sync": [
      {
        "method": "meshsocket",
        "type": "listen",
        "event": "broadcast",
        "filter": { "msg_type": "freezer" },
        "valuePath": "temp"
      }
    ]
  },
  {
    "type": "statusLight",
    "id": "st-freezer-ok",
    "position": [4, 0],
    "span": [1, 2],
    "label": "Freezer",
    "style": "badge",
    "statusColors": { "cold": "#34C759" },
    "defaultValue": "cold",
    "visible": { "when": "st-freezer", "operator": "lt", "value": -15 }
  },
  {
    "type": "statusLight",
    "id": "st-freezer-warm",
    "position": [4, 0],
    "span": [1, 2],
    "label": "Freezer",
    "style": "badge",
    "pulse": true,
    "statusColors": { "warm": "#FF453A" },
    "defaultValue": "warm",
    "visible": { "when": "st-freezer", "operator": "gte", "value": -15 }
  }
]
```

Looks like: a dial reading -18 with a green "cold" badge under it; when the reading reaches -15 the badge is
replaced in the same place by a pulsing red "warm" one.

### Offline notice and a locked button

A message that appears only when the cpu feed goes quiet, and a restart button that waits for a switch.

```json
[
  {
    "type": "label",
    "id": "st-offline",
    "position": [0, 0],
    "span": [1, 4],
    "label": "Server offline",
    "defaultValue": "No update for 2 minutes",
    "visible": { "when": "st-cpu", "stale": true }
  },
  {
    "type": "gauge",
    "id": "st-cpu",
    "position": [1, 0],
    "span": [4, 2],
    "label": "CPU",
    "min": 0,
    "max": 100,
    "defaultValue": 35,
    "sync": [
      {
        "method": "meshsocket",
        "type": "listen",
        "event": "broadcast",
        "filter": { "msg_type": "telemetry" },
        "valuePath": "cpu",
        "staleAfter": 120
      }
    ]
  },
  {
    "type": "toggle",
    "id": "st-arm",
    "position": [1, 2],
    "span": [2, 2],
    "label": "Allow restart",
    "defaultValue": false
  },
  {
    "type": "button",
    "id": "st-restart",
    "position": [3, 2],
    "span": [2, 2],
    "label": "Restart",
    "enabled": { "when": "st-arm", "operator": "eq", "value": true },
    "action": {
      "method": "meshsocket",
      "mode": "broadcast",
      "event": "broadcast_request",
      "payload": { "msg_type": "restart" }
    }
  }
]
```

Looks like: a dial with the Restart button dimmed under an "Allow restart" switch; the "Server offline" line is
hidden until the cpu feed has been quiet for two minutes.

## Mistakes models make

- **A red control that is red all the time.** Red then means nothing. Use the alarm twin, so red appears only on a
  fault.
- **One control whose colour is changed to show a fault.** Styling never carries state. Two twins, one rule.
- **Twin conditions that leave a gap.** `lt -15` with `gt -10` shows neither between them. Use the exact opposite.
- **Waiting for staleness to appear on its own.** It is opt-in. Set `liveness.staleAfter` or a binding's
  `staleAfter`, and keep it above 120 for sensor feeds.
- **Hiding with `visible` when the control should show as locked.** `visible` removes it; `enabled` dims it and
  leaves it in place, so a person can see what they are waiting for.
- **Colour as the only signal.** Use `style: "badge"` or a word beside the dot so colour-blind readers get it too.

## Field depth

- [[visibility]]: conditions, refs, operators, `stale` and `exists`.
- [[status-light]]: `statusColors`, `style`, `size`, `glow`, `pulse`.
- [[theming]]: `statusOK`, `statusWarn`, `statusError`, `statusInfo` in `light` and `dark`.
- [[layout-config]]: `liveness` and `sampleValues`.
- [[sync]]: `staleAfter`, `timestampPath`, what counts as an arrival.
- [[list]]: `emptyText` and the empty line.
- [[style-rules]]: the `alarm-twin` rule.

## Through the connector

A `readout` part whose value is true or false becomes a status light; its `options` can set `statusColors`. The status colours of the theme change with `{op:'set_theme', field:'statusError', value:'#FF453A'}`. `get_catalog('<control type>')` lists the fields a control takes, which are the ones `options` and `{op:'set', id:'<id>', field, value}` accept.
