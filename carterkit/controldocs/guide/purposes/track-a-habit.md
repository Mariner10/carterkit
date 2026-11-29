---
id: track-a-habit
title: Track a habit
answers: ["how do I show a streak", "how do I show progress toward a daily goal", "which control for a goal I can finish", "how do I make a flash card", "how do I show progress over weeks", "what goes on the first tab of a habit tracker", "how do I show several skills at once", "how do I show a list of lessons or sessions", "where do reminders go"]
words: [layout, tab, control, group, hub, value, accent, theme pack, note]
see: [readouts, charts, inputs, buttons, layout, tabs-and-header, colour-map, themes, house-rules]
tour: spanish
---
# Track a habit

A layout to track a habit is for someone doing a small thing every day (a language, a run, water, a practice) who
wants the streak kept and proof that it is adding up. It is for a person, not a machine: the first tab is the day's
job, the second is the evidence, and the third is what comes next.

## In short

- Three tabs: **Today** (the streak, the goal and the one button to start), **Progress** (the trend over weeks) and
  **Lessons** (what is ahead, in order).
- The large control on the first tab is the thing you do: a card you play with, or the start button, backed by a
  ring that fills as you go.
- The controls that fit are a stat tile for the streak, a progress ring for the goal, a stepper to set it, a
  toggle for the reminder, and charts for the weeks.
- A button in the one accent colour marks what you press, so the start button is the first thing you see.
- Look: bright and friendly, with the accent kept for what is pressed and a second colour for "before" or "goal".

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

- **Today** answers "what do I do now?". A headline with the date and the minutes left, the streak, the ring for
  the day's goal, the practice card, the goal and the reminder as settings, and a full-width start button last.
- **Progress** answers "is it working?". Two stat tiles with trends, bars for each week against the goal, and a
  radar when the habit has several skills.
- **Lessons** (or Sessions) answers "what is next?". A list in sections, then the week's other facts as chips,
  and a second button for review.

### Controls that fit

| You need | Use |
|---|---|
| How far along a goal you can finish | a progress ring ([[readouts]]) |
| The streak, as one figure | a stat tile with no trend line ([[readouts]]) |
| A growing total or a weekly figure | a stat tile with a trend ([[readouts]]) |
| Two sides of one thing (a flash card) | a flip card ([[layout]]) |
| An amount to set (daily minutes) | a stepper in small steps ([[inputs]]) |
| A reminder on or off | a toggle as a real switch ([[inputs]]) |
| Something to do once | a full-width filled button ([[buttons]]) |
| How a number moved over weeks | bars against a goal line ([[charts]]) |
| Several scores as one shape | a radar with two series ([[charts]]) |
| A short list of things, in order | a list in sections ([[layout]]) |

### Key arrangements

The streak beside a ring for today's goal, at one size:

```json
[
  {"type": "statTile", "id": "h-streak", "position": [1, 0], "span": [2, 2], "label": "Streak", "unit": "days",
   "formatValue": "decimal:0", "statTileConfig": {"showSparkline": false}, "defaultValue": 23},
  {"type": "progressRing", "id": "h-today", "position": [1, 2], "span": [2, 2], "label": "Today", "min": 0,
   "max": 20, "unit": "of 20 min", "arcThickness": 12, "lineCap": "round", "defaultValue": 8}
]
```

Looks like: a large "23 days" card next to a round ring that is a little under half full.

The goal and the reminder as settings:

```json
[
  {"type": "stepper", "id": "h-goal", "position": [7, 0], "span": [2, 2], "label": "Daily goal, min", "min": 5,
   "max": 60, "step": 5, "defaultValue": 20},
  {"type": "toggle", "id": "h-remind", "position": [7, 2], "span": [2, 2], "label": "Nudge at 8 pm",
   "defaultValue": true}
]
```

Looks like: two equal cards, one with a minus, "20" and a plus, one with a switch that is on.

The one thing to press:

```json
{"type": "button", "id": "h-start", "position": [9, 0], "span": [1, 4], "label": "Start lesson 4.3",
 "icon": "play.fill", "style": "filled"}
```

Looks like: a full-width filled button, in the accent, with a play symbol.

Give the streak and the ring one size and sit them side by side. They are the two answers the person came for, so
neither should look smaller than the other.

### A tour of Spanish

<!-- generated:tour:spanish:0 -->
Bare file: `docs/samples-draft/spanish.json`, tab 1 of 3 (Today); the tour leaves out wiring (`sync`, `action`) and iPad placements. The layout's own note: Its own azulejo look, pinned to light: white cards edged in cobalt, cobalt ink, square corners. Sunny yellow is the one accent and marks only what you press; pale blue means before or goal. Today, Progress, Lessons.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
  "title": "Today",
  "icon": "sun.max",
  "grid": {"columns": 4, "rows": 10},
  "children": [
    {
      // Today's date and the minutes still owed, in one headline, so the page opens by saying what the day asks of you.
      "type": "label",
      "id": "es-title",
      "position": [0, 0],
      "span": [1, 4],
      "text": "Lunes, 16 de noviembre",
      "subtitle": "Day 23 · 12 minutes to go",
      "style": "headline"
    },
    {
      // The streak is what a learner protects, so it is a large number with no trend line: a streak has no history worth drawing. Cobalt, the ink of the page.
      "type": "statTile",
      "id": "es-streak",
      "position": [1, 0],
      "span": [2, 2],
      "label": "Streak",
      "unit": "days",
      "formatValue": "decimal:0",
      "tint": "#1F4E9E",
      "statTileConfig": {"showSparkline": false},
      "defaultValue": 23
    },
    {
      // A progress ring, because the goal is a number you can finish and the ring fills as you study. Round ends, a thicker line, beside the streak at the same size.
      "type": "progressRing",
      "id": "es-today",
      "position": [1, 2],
      "span": [2, 2],
      "label": "Today",
      "icon": "text.bubble",
      "min": 0,
      "max": 20,
      "unit": "of 20 min",
      "arcThickness": 12,
      "lineCap": "round",
      "tint": "#1F4E9E",
      "defaultValue": 8
    },
    {
      // A flip card, because a word card is a flash card: guess on the front, turn to check. It takes the most room on the tab because it is the part you play with.
      "type": "flipCard",
      "id": "es-word",
      "position": [3, 0],
      "span": [4, 4],
      "flipAxis": "horizontal",
      "containerAnimation": {"profile": "snappy", "flipPerspective": 0.5},
      "panels": [
        {
          // The front shows only Spanish: word, sentence, related verb, so you have to guess. Three rows of a four-column grid keep the lines readable.
          "id": "es-front",
          "label": "Palabra del día · tap to turn",
          "position": [0, 0],
          "grid": {"columns": 4, "rows": 3},
          "children": [
            {
              // The word to guess, largest on the front, with its gender and how to say it so you can answer aloud.
              "type": "label",
              "id": "es-w-word",
              "position": [0, 0],
              "span": [1, 4],
              "text": "la madrugada",
              "subtitle": "noun, feminine · ma-dru-GA-da",
              "style": "title"
            },
            {
              // A sentence from the lessons, so the word is met in use. Default style, smaller than the word.
              "type": "label",
              "id": "es-w-use",
              "position": [1, 0],
              "span": [1, 4],
              "text": "Volví a casa de madrugada.",
              "subtitle": "from Unit 4, lesson 2",
              "style": "default"
            },
            {
              // A related verb, because words are learned in families. Default style, below the sentence.
              "type": "label",
              "id": "es-w-also",
              "position": [2, 0],
              "span": [1, 4],
              "text": "madrugar",
              "subtitle": "the verb: to get up very early",
              "style": "default"
            }
          ]
        },
        {
          // The back repeats the front's three lines in English, in the same places, so turning the card changes the language and nothing else.
          "id": "es-back",
          "label": "In English",
          "position": [0, 0],
          "grid": {"columns": 4, "rows": 3},
          "children": [
            {
              // The answer, in the same place and size as the Spanish word it turns over.
              "type": "label",
              "id": "es-e-word",
              "position": [0, 0],
              "span": [1, 4],
              "text": "the small hours",
              "subtitle": "between midnight and dawn",
              "style": "title"
            },
            {
              // The sentence in English, in the same place as the Spanish one, so you can check your guess line by line.
              "type": "label",
              "id": "es-e-use",
              "position": [1, 0],
              "span": [1, 4],
              "text": "I got home in the small hours.",
              "subtitle": "said of a late night out",
              "style": "default"
            },
            {
              // The verb's meaning, with a note on why English needs a phrase for it.
              "type": "label",
              "id": "es-e-also",
              "position": [2, 0],
              "span": [1, 4],
              "text": "to get up at the crack of dawn",
              "subtitle": "madrugar, a word English lacks",
              "style": "default"
            }
          ]
        }
      ],
      "defaultValue": 0
    },
    {
      // A stepper in steps of five, because the daily goal changes rarely and by small amounts. Holding repeats. Yellow, the accent, since you press it.
      "type": "stepper",
      "id": "es-goal",
      "position": [7, 0],
      "span": [2, 2],
      "label": "Daily goal, min",
      "icon": "target",
      "min": 5,
      "max": 60,
      "step": 5,
      "repeatOnHold": true,
      "defaultValue": 20
    },
    {
      // A real switch so you see at once whether the 8 pm nudge is set. Half width, two rows, beside the goal as the other setting. Yellow track, the accent.
      "type": "toggle",
      "id": "es-remind",
      "position": [7, 2],
      "span": [2, 2],
      "label": "Nudge at 8 pm",
      "icon": "bell",
      "defaultValue": true
    },
    {
      // One tap from the page to the lesson, so a full-width filled button in sunny yellow, the one accent: the first thing you see. Cobalt text so it reads.
      "type": "button",
      "id": "es-start",
      "position": [9, 0],
      "span": [1, 4],
      "label": "Start lesson 4.3",
      "icon": "play.fill",
      "style": "filled",
      "tint": "#F2B705",
      "theme": {"foregroundColor": "#14306B"}
    }
  ]
}
```
<!-- /generated:tour:spanish:0 -->

### Patterns

[[goal-ring-tracker]], [[tally-counter]], [[session-timer]], [[sleep-log-table]] and [[spending-log]] match.
[[goal-ring-tracker]] is the nearest for a single daily goal; Spanish adds the streak, the flash card and a list.

Pick the look to be friendly, not clinical. One accent and one second colour is enough ([[themes]], [[house-rules]]).

## Mistakes models make

- **No streak.** A habit app with only today's figure has lost the thing a person protects. Show the streak large,
  without a trend line.
- **Charting the streak.** A streak has no history worth drawing. Use a stat tile and show the weekly figures in a
  chart instead.
- **A ring with no end.** A ring needs a `max` the person can reach, such as the day's goal. A ring against a
  distant total never fills.
- **Settings above the start button.** The button is the first thing you see; settings are quieter and sit below it.
- **The accent everywhere.** Keep the accent for what is pressed, so the start button is found at once
  ([[colour-map]]).
- **A card with nothing to guess.** A flip card is for a flash card: put the question on the front and the answer
  on the back, in the same places.

## Through the connector

A spec for `build_layout` is tabs, then sections, then parts. A part has a `kind` and may add `control` (any control
type) and `options` (its documented fields). A section is a header line, not a group card; add a group with
`change_layout` `{op:'add_part', tab:'<title>', part:{kind:'group', ...}}`. A habit layout mostly uses the kinds
`ring`, `readout`, `stepper`, `toggle`, `button`, `chart`, `list` and `text`.
