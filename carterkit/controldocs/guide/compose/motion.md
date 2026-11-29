---
id: motion
title: Motion
answers: ["how do I animate a control", "what animation profiles are there", "how do I make a button buzz", "how do I make a symbol breathe", "what is a pulse", "how much motion is too much", "should the whole card bounce", "how do I stop an animation"]
words: [control, group, card, value]
see: [states, data, groups, colour-map, house-rules, type-and-numbers]
---
# Motion

Motion tells a person that something changed. A layout that moves all the time says nothing; a layout that moves
only when a value changes reads as alive. This page is the few keys that add motion, and the rule to use them sparingly.

## In short

1. Move only where something changed: a value arrived, a state flipped, a button was pressed.
2. Prefer motion inside a control: a gauge arc gliding to a new value, a symbol breathing.
3. After that, prefer light (a soft glow) and a change of type over any motion of the whole control.
4. A whole control or card bouncing is a rare accent: two in a layout at most, and never a loop.
5. `pulse.spread` stays at 0.1 or less; `animation` is one of five names.

## How it works

### Animation profiles

`animation` on a control sets how it moves when its value changes. It is a name, or a name with a `duration`.

| Profile | Feels like |
|---|---|
| `smooth` | an even spring, 0.35 s; the safe choice |
| `snappy` | quick with a crisp stop, 0.25 s |
| `gentle` | a slow ease, 0.6 s; a calm gauge or a fade (show and hide use it) |
| `bouncy` | overshoots and settles, 0.5 s |
| `instant` | no travel; the value jumps |

```text
"animation": { "profile": "gentle", "duration": 0.8 }
```

Any other word is a typo and drops the control's animation entirely. `duration` (0 to 10 s) stretches or shortens the
profile; `instant` stays instant. Leave `animation` out unless you want a different feel: each control already moves
sensibly. See [[animations]].

### Which one

- A gauge, ring or chart gliding to a new value: `gentle` or `smooth`.
- A toggle or stepper: the default, or `snappy`.
- A control that should not travel (a number that updates every second): `instant`.
- `bouncy`: a single playful control, never several at once.

### Haptics

`haptic` on a control plays a tap on the phone when it is touched: `light`, `medium`, `heavy`, `success`, `warning`,
`error` or `selection`. Buttons default to `medium`, toggles and steppers to `light`, segmented controls to
`selection`. Change one only for a reason: `heavy` on a button that cannot be undone, `success` on a save,
`selection` for a counter that ticks. See [[haptics]].

### Symbols that move

A symbol draws one glyph and can animate it inside itself with `symbolConfig`: `effect` (`breathe`, `pulse`,
`variableColor`, `rotate`, `wiggle`, `bounce`, `scale`, and the particle looks `rain`, `snow` and `sparkle`),
`loop` (`continuous`, `periodic`, `once`), `speed`, and `activeWhen` (play always, only when the value is true, or
only for a state word). Slow it down (`speed` 0.3 to 0.5) and gate it with `activeWhen` so it moves only while
something is happening. `tapEffect` plays once per tap. See [[symbol]].

### Light

Light draws the eye without moving anything. `glowRadius` (0 to 30 pt) puts a soft halo behind a symbol in its own
colour, and a statusLight's `glow` (0 to 1) sets its halo. A statusLight's `pulse: true` makes the dot breathe: use it
on a fault only (see [[states]]).

### A group's pulse

A group's `pulse` flashes a ring around its card when a hub message arrives. It needs Pro, never takes touches, and
is invisible at rest. Set `event` (usually `broadcast`), a `filter` to the message you mean, a `color`, a `direction`
(`outward` for data leaving, `inward` for data arriving) and a short `duration`. Keep `spread` at 0.1 or less (about
22 pt): a wider ring spills into the neighbouring cards. Use it for one group that is the point of the tab. See
[[pulse]].

### Type

A change in how the number is set (a heavier weight, a larger size for the one reading that matters) costs no motion
and reads at once. See [[type-and-numbers]].

### Restraint

- **Whole-control bounce is rare.** If the whole card bounces on every update, nothing stands out.
- **Motion where something changes.** A value that does not change does not move.
- **One looping thing per tab.** A breathing symbol or a pulsing light: not both, not five.
- **Reduce Motion is respected.** Travel animations stop, so never rely on movement alone to carry meaning.

## Works with

- [[states]]: a pulsing light belongs to the fault twin; show and hide fade with `gentle`.
- [[data]]: motion plays when `sync` delivers a value, so a control with a `defaultValue` rests until then.
- [[groups]]: a pulse lives on a group.

## Examples

### A gauge that glides

A pressure dial whose arc eases to each new reading, with a quiet tick when it is tapped.

```json
{
  "type": "gauge",
  "id": "mo-pressure",
  "position": [0, 0],
  "span": [4, 4],
  "label": "Pressure",
  "unit": "kPa",
  "min": 0,
  "max": 400,
  "defaultValue": 210,
  "animation": { "profile": "gentle", "duration": 0.8 },
  "haptic": "selection",
  "sync": [
    {
      "method": "meshsocket",
      "type": "listen",
      "event": "broadcast",
      "filter": { "msg_type": "tank" },
      "valuePath": "pressure"
    }
  ]
}
```

Looks like: one large dial whose arc slides to each new value in under a second; nothing else on the tab moves.

### A symbol that breathes while running

A fan symbol that breathes slowly, but only while the hub says it is on.

```json
{
  "type": "symbol",
  "id": "mo-fan",
  "position": [0, 0],
  "span": [2, 2],
  "label": "Fan",
  "systemName": "fan.fill",
  "glowRadius": 8,
  "symbolConfig": {
    "renderingMode": "hierarchical",
    "effect": "breathe",
    "loop": "continuous",
    "speed": 0.4,
    "activeWhen": "truthy"
  },
  "defaultValue": true,
  "sync": [
    {
      "method": "meshsocket",
      "type": "listen",
      "event": "broadcast",
      "filter": { "msg_type": "fan" },
      "valuePath": "running"
    }
  ]
}
```

Looks like: a soft-glowing fan glyph that swells and settles every few seconds, and holds still when the fan is off.

### One group that pulses

A buffer card that flashes a thin ring when the hub reports a flush.

```json
{
  "type": "group",
  "id": "mo-buffer",
  "position": [0, 0],
  "span": [2, 4],
  "label": "Buffer",
  "grid": { "columns": 2, "rows": 2 },
  "pulse": {
    "event": "broadcast",
    "filter": { "msg_type": "flush" },
    "direction": "inward",
    "color": "#5CFFC1",
    "spread": 0.08,
    "duration": 1.2,
    "curve": "gentle"
  },
  "children": [
    {
      "type": "label",
      "id": "mo-waiting",
      "position": [0, 0],
      "span": [2, 2],
      "defaultValue": "12 readings waiting",
      "sync": [
        {
          "method": "meshsocket",
          "type": "listen",
          "event": "broadcast",
          "filter": { "msg_type": "flush" },
          "valuePath": "waiting"
        }
      ]
    }
  ]
}
```

Looks like: a card that shows "12 readings waiting" and, each time a flush arrives, a faint green ring closes in on it
over about a second.

## Mistakes models make

- **`animation: "bouncy"` on every control.** The whole tab wobbles on each update. Leave the default, or use
  `gentle` for gauges; keep `bouncy` to one playful control.
- **A looping effect that never stops.** A symbol with `effect` and no `activeWhen` moves all day. Slow it and gate
  it on the value.
- **A pulse ring wider than 0.1.** It spills into the next card. Keep `spread` at 0.1 or below.
- **A made-up profile name.** `fast`, `ease` or `spring` drop the animation. The five are `smooth`, `snappy`,
  `bouncy`, `gentle`, `instant`.
- **Haptics on every control.** Buzzing for each tap is noise. Change one only where the feel carries meaning.
- **Motion as the only signal.** With Reduce Motion on, travel stops. Also change the value, colour or word.

## Field depth

- [[animations]]: `profile`, `duration` and the five springs.
- [[haptics]]: the seven profiles and each control's default.
- [[pulse]]: every pulse key, `direction`, `curve`, `filter`.
- [[symbol]]: the full `symbolConfig`, `effectOptions`, `triggers`.
- [[group-def]]: the `pulse` key on a group.
- [[style-rules]]: `animation-profile-enum` and `pulse-spread`.

## Through the connector

A part's `options` can set `animation` on controls whose doc lists it, and `symbolConfig` on a symbol; a group's `pulse` is set after building with `{op:'set', id:'<group id>', field:'pulse', value:{...}}` (keep `spread` at 0.1 or less). `get_catalog('<control type>')` lists the fields a control takes, which are the ones `options` and `{op:'set', id:'<id>', field, value}` accept.
