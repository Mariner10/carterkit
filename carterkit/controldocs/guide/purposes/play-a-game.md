---
id: play-a-game
title: Play a game
answers: ["how do I make a scoreboard", "league or tournament layout", "show several games at once", "flash when something happens like a strike", "show a league table", "how do I show a streak or a run of scores", "which chart for scores", "what colour for a win"]
words: [layout, tab, control, group, card, static group, hub, accent, theme pack, pattern]
see: [start, tabs-and-header, groups, motion, readouts, charts, inputs, themes, colour-map, house-rules, patterns]
tour: bowling-league
---
# Play a game

A game layout is for a live contest and the season around it: a league night, a tournament, a family quiz. It is
for the person running the desk or keeping score, who is asked "what is the score?" all night and wants to answer
without walking the floor. It shows the game now, then the detail, then the standings.

## In short

- Three tabs: **Lanes** (every game now), **Frames** (one game in detail), **Standings** (the season).
- The large control is the score: one big number per game, the same size everywhere.
- The controls that fit: one group card per game, a stat tile, a status light for the last move, a segmented
  control to pick a game, a heatmap, a chart, a list as a table, a box plot and a chord.
- Look: night colours, one bright accent, and one loud colour kept for the big moment (gold for a strike). Bold type.
- A game's card flashes a ring when its event happens, so the desk sees it in the corner of an eye.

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

- **Lanes.** Every game running now, one card each, laid out like the room. The score is huge, with the frame and who is up.
- **Frames.** One game in detail. A segmented control picks the game; a heatmap and a line chart show how it went.
- **Standings.** The league: a table, how steady each team is, and who beats whom.
- Keep the live tab free of history. Detail and standings belong on their own tabs, a tap away.

### Controls that fit

| You need | Use |
|---|---|
| One card per game that reacts to its events | `group` with `pulse` on a broadcast, static (see [[groups]], [[motion]]) |
| The score, large, with its climb | `statTile`, `valueSize` 44, `showSparkline` (see [[readouts]]) |
| The last move as a word (strike, spare, open) | `statusLight` badge, one colour per word |
| Pick which game to look at | `segmentedControl`, no title (see [[inputs]]) |
| Two things changing together (player by round) | `heatmap` with the number in each cell (see [[charts]]) |
| How scores moved over rounds | `chart`, a line per player, scrubbing on |
| A league table | `list` with `listColumns`, numbers aligned right |
| Steady against streaky | `boxPlot` with the mean |
| Who beats whom | `chord` |

Wiring: the hub sends each game's score and last move on its own channel (`lane7`, `lane8`), and sends a `strike`
message with the game number when the event happens. The group's `pulse` filters on that number, so one card flashes.

### Key arrangements

One game as a card: team, score, last ball. The card flashes gold on a strike.

```json
{"type": "group", "id": "bl-lane7", "position": [0, 0], "span": [5, 2], "label": "Lane 7",
 "pulse": {"event": "broadcast", "filter": {"msg_type": "strike", "lane": 7}, "color": "#FFD166",
           "direction": "outward", "spread": 0.08, "duration": 0.7, "curve": "bouncy"},
 "grid": {"columns": 2, "rows": 4, "rowHeight": 56},
 "children": [
   {"type": "label", "id": "bl-team7", "position": [0, 0], "span": [1, 2], "text": "Pin Pals",
    "subtitle": "Frame 7 · Tash up", "style": "headline"},
   {"type": "statTile", "id": "bl-score7", "position": [1, 0], "span": [2, 2], "label": "Score",
    "formatValue": "decimal:0", "valueSize": 44, "tint": "#2EC4B6", "statTileConfig": {"showSparkline": true},
    "defaultValue": [9, 29, 48, 57, 77, 96, 112]},
   {"type": "statusLight", "id": "bl-mark7", "position": [3, 0], "span": [1, 2], "label": "Last ball",
    "style": "badge", "statusColors": {"strike": "#FFD166", "spare": "#2EC4B6", "open": "#F1FAF966"},
    "defaultValue": "strike"}]}
```

Looks like: a card titled Lane 7 with the team name, a very large 112 with a small climbing line, and a gold "strike" badge; a gold ring flashes outward from the card on each strike.

Pick a game with one tap.

```json
{"type": "segmentedControl", "id": "bl-lane-pick", "position": [0, 0], "span": [1, 4], "hideLabel": true,
 "label": "Lane", "options": ["7", "8", "9", "10"], "optionLabels": ["Lane 7", "Lane 8", "Lane 9", "Lane 10"],
 "defaultValue": "7"}
```

Looks like: one row of four segments with the chosen lane filled.

A league table.

```json
{"type": "list", "id": "bl-table", "position": [0, 0], "span": [4, 4], "label": "Standings, week 12",
 "rowStyle": "dense",
 "listColumns": [{"key": "team", "label": "Team"}, {"key": "w", "label": "W", "align": "numeric"},
                 {"key": "l", "label": "L", "align": "numeric"}],
 "defaultValue": [{"id": "t1", "team": "Pin Pals", "w": 18, "l": 6}, {"id": "t2", "team": "Ten Pin Tigers", "w": 16, "l": 8}]}
```

Looks like: a titled table with a header row and numbers lined up in two narrow columns.

### A tour of League Night

<!-- generated:tour:bowling-league:0 -->
Bare file: `docs/samples-draft/bowling-league.json`, tab 1 of 3 (Lanes); the tour leaves out wiring (`sync`, `action`) and iPad placements. The layout's own note: Lane neon: night blue, one turquoise accent, Rockwell type, and gold only for a strike. Tabs: the four lanes now, the frames on one lane, the league table and what lies behind it.

**Annotated, for reading.** The `//` notes aren't valid JSON; leave them out of a real layout.

```jsonc
{
  "title": "Lanes",
  "icon": "figure.bowling",
  "grid": {"columns": 4, "rows": 10},
  "children": [
    {
      // One card per lane, laid out like the lanes, so each team's game stays together. Static; it flashes a gold ring outward on that lane's strike.
      "type": "group",
      "id": "bl-lane7",
      "position": [0, 0],
      "span": [5, 2],
      "label": "Lane 7",
      "pulse": {
        "event": "broadcast",
        "filter": {"msg_type": "strike", "lane": 7},
        "color": "#FFD166",
        "direction": "outward",
        "spread": 0.08,
        "duration": 0.7,
        "curve": "bouncy"
      },
      "grid": {"columns": 2, "rows": 4, "rowHeight": 56},
      "children": [
        {
          // Team name as the headline, with the frame and who is up under it: what the desk is asked first.
          "type": "label",
          "id": "bl-team7",
          "position": [0, 0],
          "span": [1, 2],
          "text": "Pin Pals",
          "subtitle": "Frame 7 · Tash up",
          "style": "headline"
        },
        {
          // The score is what everyone asks the desk for, so one large number with its climb frame by frame. The same size on all four lanes so they compare at a glance.
          "type": "statTile",
          "id": "bl-score7",
          "position": [1, 0],
          "span": [2, 2],
          "label": "Score",
          "formatValue": "decimal:0",
          "valueSize": 44,
          "glowRadius": 4,
          "animation": "bouncy",
          "tint": "#2EC4B6",
          "statTileConfig": {"showSparkline": true},
          "defaultValue": [9, 29, 48] // first 3 of 7
        },
        {
          // The last ball is a word: strike, spare, open or split. A badge in its own colour, gold for a strike, so it reads from across the room.
          "type": "statusLight",
          "id": "bl-mark7",
          "position": [3, 0],
          "span": [1, 2],
          "label": "Last ball",
          "style": "badge",
          "glow": 0.5,
          "statusColors": {"strike": "#FFD166", "spare": "#2EC4B6", "open": "#F1FAF966", "split": "#FF6B6B"},
          "defaultValue": "strike"
        }
      ]
    },
    {
      // One card per lane, laid out like the lanes, so each team's game stays together. Static; it flashes a gold ring outward on that lane's strike.
      "type": "group",
      "id": "bl-lane8",
      "position": [0, 2],
      "span": [5, 2],
      "label": "Lane 8",
      "pulse": {
        "event": "broadcast",
        "filter": {"msg_type": "strike", "lane": 8},
        "color": "#FFD166",
        "direction": "outward",
        "spread": 0.08,
        "duration": 0.7,
        "curve": "bouncy"
      },
      "grid": {"columns": 2, "rows": 4, "rowHeight": 56},
      "children": [
        {
          // Team name as the headline, with the frame and who is up under it: what the desk is asked first.
          "type": "label",
          "id": "bl-team8",
          "position": [0, 0],
          "span": [1, 2],
          "text": "Gutter Kings",
          "subtitle": "Frame 7 · Ray up",
          "style": "headline"
        },
        {
          // The score is what everyone asks the desk for, so one large number with its climb frame by frame. The same size on all four lanes so they compare at a glance.
          "type": "statTile",
          "id": "bl-score8",
          "position": [1, 0],
          "span": [2, 2],
          "label": "Score",
          "formatValue": "decimal:0",
          "valueSize": 44,
          "glowRadius": 4,
          "animation": "bouncy",
          "tint": "#2EC4B6",
          "statTileConfig": {"showSparkline": true},
          "defaultValue": [8, 17, 35] // first 3 of 7
        },
        {
          // The last ball is a word: strike, spare, open or split. A badge in its own colour, gold for a strike, so it reads from across the room.
          "type": "statusLight",
          "id": "bl-mark8",
          "position": [3, 0],
          "span": [1, 2],
          "label": "Last ball",
          "style": "badge",
          "glow": 0.5,
          "statusColors": {"strike": "#FFD166", "spare": "#2EC4B6", "open": "#F1FAF966", "split": "#FF6B6B"},
          "defaultValue": "spare"
        }
      ]
    },
    {
      // One card per lane, laid out like the lanes, so each team's game stays together. Static; it flashes a gold ring outward on that lane's strike.
      "type": "group",
      "id": "bl-lane9",
      "position": [5, 0],
      "span": [5, 2],
      "label": "Lane 9",
      "pulse": {
        "event": "broadcast",
        "filter": {"msg_type": "strike", "lane": 9},
        "color": "#FFD166",
        "direction": "outward",
        "spread": 0.08,
        "duration": 0.7,
        "curve": "bouncy"
      },
      "grid": {"columns": 2, "rows": 4, "rowHeight": 56},
      "children": [
        {
          // Team name as the headline, with the frame and who is up under it: what the desk is asked first.
          "type": "label",
          "id": "bl-team9",
          "position": [0, 0],
          "span": [1, 2],
          "text": "Split Ends",
          "subtitle": "Frame 6 · Ines up",
          "style": "headline"
        },
        {
          // The score is what everyone asks the desk for, so one large number with its climb frame by frame. The same size on all four lanes so they compare at a glance.
          "type": "statTile",
          "id": "bl-score9",
          "position": [1, 0],
          "span": [2, 2],
          "label": "Score",
          "formatValue": "decimal:0",
          "valueSize": 44,
          "glowRadius": 4,
          "animation": "bouncy",
          "tint": "#2EC4B6",
          "statTileConfig": {"showSparkline": true},
          "defaultValue": [7, 16, 34] // first 3 of 6
        },
        {
          // The last ball is a word: strike, spare, open or split. A badge in its own colour, gold for a strike, so it reads from across the room.
          "type": "statusLight",
          "id": "bl-mark9",
          "position": [3, 0],
          "span": [1, 2],
          "label": "Last ball",
          "style": "badge",
          "glow": 0.5,
          "statusColors": {"strike": "#FFD166", "spare": "#2EC4B6", "open": "#F1FAF966", "split": "#FF6B6B"},
          "defaultValue": "open"
        }
      ]
    },
    {
      // One card per lane, laid out like the lanes, so each team's game stays together. Static; it flashes a gold ring outward on that lane's strike.
      "type": "group",
      "id": "bl-lane10",
      "position": [5, 2],
      "span": [5, 2],
      "label": "Lane 10",
      "pulse": {
        "event": "broadcast",
        "filter": {"msg_type": "strike", "lane": 10},
        "color": "#FFD166",
        "direction": "outward",
        "spread": 0.08,
        "duration": 0.7,
        "curve": "bouncy"
      },
      "grid": {"columns": 2, "rows": 4, "rowHeight": 56},
      "children": [
        {
          // Team name as the headline, with the frame and who is up under it: what the desk is asked first.
          "type": "label",
          "id": "bl-team10",
          "position": [0, 0],
          "span": [1, 2],
          "text": "Ten Pin Tigers",
          "subtitle": "Frame 6 · Gus up",
          "style": "headline"
        },
        {
          // The score is what everyone asks the desk for, so one large number with its climb frame by frame. The same size on all four lanes so they compare at a glance.
          "type": "statTile",
          "id": "bl-score10",
          "position": [1, 0],
          "span": [2, 2],
          "label": "Score",
          "formatValue": "decimal:0",
          "valueSize": 44,
          "glowRadius": 4,
          "animation": "bouncy",
          "tint": "#2EC4B6",
          "statTileConfig": {"showSparkline": true},
          "defaultValue": [10, 30, 50] // first 3 of 6
        },
        {
          // The last ball is a word: strike, spare, open or split. A badge in its own colour, gold for a strike, so it reads from across the room.
          "type": "statusLight",
          "id": "bl-mark10",
          "position": [3, 0],
          "span": [1, 2],
          "label": "Last ball",
          "style": "badge",
          "glow": 0.5,
          "statusColors": {"strike": "#FFD166", "spare": "#2EC4B6", "open": "#F1FAF966", "split": "#FF6B6B"},
          "defaultValue": "split"
        }
      ]
    }
  ]
}
```
<!-- /generated:tour:bowling-league:0 -->

### Patterns

- [[tally-counter]]: keeping a simple score by taps.
- [[group-cards]]: one card per game or team.
- [[tabs-by-task]]: live, detail and history on separate tabs.

## Mistakes models make

- Mixing live games and standings on one tab. The live tab shows only what is happening now.
- Making the score small or a different size on each game. One large number, the same size everywhere.
- Using the loud colour for everything. Keep gold for the big moment only, so it still means something.
- Flashing the whole tab on an event. Pulse the one card it belongs to.
- Using bars or a pie for a league table. A table of numbers aligned right is read fastest.
- Changing a game's state with a picker. A segmented control is one tap for four choices.

## Through the connector

A spec for `build_layout` is tabs → sections → parts. A part has a `kind` (header, text, readout, toggle, slider,
stepper, picker, button, entry, log, chart, map, ring, list, link) and may add `control` (any control type) and
`options` (its documented fields). A section is a header line, not a group card; add a group with `change_layout`
`{op:'add_part', tab:'<title>', part:{kind:'group', ...}}`. A game layout mostly uses `readout`, `ring`, `picker`,
`chart` and `list`, then groups added afterwards for the per-game cards.
