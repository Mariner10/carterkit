---
id: start
title: CAR-TER layout guide
answers: ["where do I start", "how do I build a good layout", "which control should I use", "what control shows one number", "how do I make a layout look professional", "what are the most important layout rules"]
words: [layout, control, group, family, purpose, accent]
see: [words, readouts, inputs, charts, house-rules, checking]
---
# CAR-TER layout guide

How to put CAR-TER's controls together into a layout that looks finished: which control suits which job, how
groups and containers nest, how big things should be, and where each colour shows. The control docs one folder up
hold every field; this guide says how to use them together. Read this page, then the family page for the controls
you pick, then the purpose page for the kind of layout you are making.

## In short

1. Find what you want to show or do in the table below. It gives the control and the page that compares it with
   its neighbours.
2. Plan the tabs: two to five, each with one job (see [[tabs-and-header]]).
3. Lay each tab on a 4-column grid, at most 10 rows on iPhone, with one large control and smaller ones around it.
   Put two to six related controls in a group (see [[groups]]).
4. Start the look from a theme pack (see [[packs]]), keep one accent colour, and use other colours only when they
   mean something.
5. Check it (see [[checking]]) and fix what the checks say.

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

### To show or do: use

Each row is a need, worded the way the sample layouts word it. **Use** is the control (its `type`) that 170 sample
layouts chose most often for that need; **Read** is the family page that compares it with the alternatives.

| To show or do | Use | Read |
|---|---|---|
| one number that matters now | `statTile` (a number with its trend), or `gauge` (a number against its range) | [[readouts]] |
| how a number moved over time | `chart` (lines, bars, areas), or `sparkline` (a small trend inside a card) | [[charts]] |
| something to do once | `button` | [[buttons]] |
| a short list of things | `list` (rows of text), or `cardList` (a card per row) | [[readouts]] |
| a state you only read | `statusLight` (a coloured dot or badge with a word) | [[readouts]] |
| how far along something is | `progressRing` (a ring or a bar) | [[readouts]] |
| an amount to set | `stepper` (exact steps), or `slider` (a range to drag) | [[inputs]] |
| an icon that moves | `symbol` with a symbol effect | [[readouts]] |
| several readings about one thing | `keyValue` (a label and value per line) | [[readouts]] |
| one choice out of a few | `segmentedControl` (two to five options, always visible) | [[inputs]] |
| something that is on or off, and lets you change it | `toggle` | [[inputs]] |
| how a number changes with two things at once | `heatmap` | [[charts]] |
| tasks laid out over time | `gantt` | [[charts]] |
| messages as they arrive | `logConsole` | [[readouts]] |
| parts of a whole | `pieChart` (a donut with the total in the middle) | [[charts]] |
| how much happened on each day | `heatmap` as a calendar, or `chart` bars | [[charts]] |
| several scores at once, as one shape | `radar` | [[charts]] |
| how a set of numbers is spread out | `boxPlot` | [[charts]] |
| a number worked out from other readings | `statTile` fed by a layout `derive` | [[data]] |
| a card that pulses when something happens | `group` with `pulse` | [[groups]] |
| things to sort into groups by dragging | `sortboard` | [[inputs]] |
| something to type | `textInput` | [[inputs]] |
| places on a map | `map` | [[media]] |
| places on a picture you drag things to | `pinboard` | [[inputs]] |
| parts of a whole, and the parts inside them | `treemap` | [[charts]] |
| one choice out of many | `picker` | [[inputs]] |
| a code a phone camera can scan | `qrCode` | [[readouts]] |
| sections that open and close | `accordion` | [[containers]] |
| two sides of one thing | `flipCard` | [[containers]] |
| pages to swipe through | `carousel` | [[containers]] |
| a date and time to choose | `datePicker` | [[inputs]] |
| where amounts come from and where they go | `sankey` | [[charts]] |
| how things are connected | `graph` | [[charts]] |
| a line between sections | `divider` | [[layout]] |
| how much passes between each pair of things | `chord` | [[charts]] |
| a picture | `image` | [[media]] |
| where the sound plays | `airplay` | [[media]] |
| controls you arrange yourself | `canvas` | [[inputs]] |
| a colour to choose | `colorPicker` | [[inputs]] |
| two amounts set together with one thumb | `joystick` | [[inputs]] |
| a trackpad for a computer or a TV: taps, swipes and scrolls | `touchpad` | [[inputs]] |
| one pick at random | `pieChart` as a wheel to spin | [[charts]] |
| how one number follows another | `chart` as a scatter of points | [[charts]] |
| a grid you fill in by tapping | `heatmap` with tappable cells | [[charts]] |
| how a total was built up, step by step | `chart` as a waterfall | [[charts]] |
| a message that appears only when needed | `label` with `visible` | [[states]] |
| a live camera | `video` | [[media]] |
| a direction to point at | `compass` | [[inputs]] |
| points in space you can turn | `model3d` | [[media]] |
| a form to fill in | `group` with `form`, holding inputs and one button | [[groups]] |
| one choice out of a few, as a ring | `pieChart` you tap to choose | [[charts]] |
| where things stand in a room | `canvas` | [[inputs]] |
| room between things | `spacer` | [[layout]] |
| messages back and forth | `chat` | [[readouts]] |
| a rating out of a few | `segmentedControl` with one option per score | [[inputs]] |
| a web page inside the app | `webView` | [[media]] |
| a code to scan with the camera | `camera` as a scanner | [[media]] |

### The rules that change the look most

Each links to its house rule, which says why and how to fix it.

1. **One accent.** Every control takes the same accent colour; other colours appear only as information (a status,
   a source, a series). [[house-rules#one-accent]]
2. **Colour means something.** A colour that names a thing (the sun is yellow) names it on every tab. [[themes]]
3. **Labelled toggles, steppers, pickers, status lights and segmented controls are 2 rows tall,** because their
   label sits above them. [[house-rules#one-row-outgrow]]
4. **At most 10 rows per tab on iPhone.** Split a longer tab or put the rest in a container. [[house-rules#max-rows-iphone]]
5. **One large control per tab** (3 to 5 rows); everything else 3 rows or fewer. [[house-rules#one-hero-per-tab]]
6. **Every control shows something before data arrives** (`defaultValue` or sample values). [[data]]
7. **Things you compare get the same size,** side by side. [[grid-and-sizes]]
8. **Group two to six related controls; don't put a card inside a card.** [[house-rules#no-card-in-card]]
9. **Start from a theme pack** before choosing colours by hand. [[packs]]
10. **Light and dark both work:** pin the scheme or set both. [[house-rules#light-dark-parity]]
11. **Text is readable:** 4.5:1 contrast under 24 pt, one type voice per layout. [[house-rules#text-contrast]]
12. **Motion is rare:** a pulse or a symbol effect where something changes, never everywhere. [[motion]]

### How to check

Run `scripts/layout-check.sh <layout.json>` in the CAR-TER repo: it opens the layout with the app's own decoder and
applies the house rules, one problem per line. Through the connector, the warnings in each reply are the same
checks. [[checking]] says what each problem means and how to fix it.

## Field depth

Every page, with the question it answers:

<!-- generated:pages -->
- [[start]] (`README.md`): How to put CAR-TER's controls together into a layout that looks finished: which control suits which job, how groups and containers nest, how big things should be, and where each colour shows.
- [[words]] (`words.md`): One word per thing, used the same way on every guide page, in the patterns, the theme packs and the house rules.
- [[layout-tree]] (`compose/layout-tree.md`): What a layout is made of, from the top of the file down to a control inside a group, and the few keys at each level that decide how it looks.
- [[grid-and-sizes]] (`compose/grid-and-sizes.md`): How big things should be: the grid every tab and group lays out on, how tall a span really is, and the smallest size at which each control reads well.
- [[groups]] (`compose/groups.md`): A group is one card that holds two to six related controls on its own grid.
- [[containers]] (`compose/containers.md`): Everything that holds groups, compared.
- [[data]] (`compose/data.md`): A layout is only a picture until each control has a value.
- [[states]] (`compose/states.md`): A control is in one of a few states: it has no value yet (empty), it is waiting (loading), it has a value that is old (stale), it holds a fault (alarm), or it is not meant to be touched (disabled) or seen (hidden).
- [[motion]] (`compose/motion.md`): Motion tells a person that something changed.
- [[tabs-and-header]] (`compose/tabs-and-header.md`): The tabs and the header are the chrome around every control: the tab bar a person taps, the title they read first, and the colours of the app shell.
- [[beyond-the-app]] (`compose/beyond-the-app.md`): A layout can reach the places a person looks without opening the app: home-screen widgets, the lock screen, the Dynamic Island and Control Center.
- [[buttons]] (`controls/buttons.md`): A button does one thing when you tap it: it fires its `action`, usually a message to the hub.
- [[inputs]] (`controls/inputs.md`): Inputs are the controls a person changes: a switch, a slider, a choice, a date, a line of text, or cards they drag.
- [[readouts]] (`controls/readouts.md`): Readouts show what is true now and never change it: a number, a state, a list, a log, a code.
- [[charts]] (`controls/charts.md`): Charts draw a set of numbers as a picture: lines and bars over time, parts of a whole, flows, links, spread, a schedule.
- [[media]] (`controls/media.md`): Media controls bring something from outside the layout onto the grid: a picture, a place, a live camera, a web page, a 3D model, an output picker.
- [[layout]] (`controls/layout.md`): Layout controls draw no reading and take no input: they shape the page.
- [[colour-map]] (`look/colour-map.md`): If you set this colour, what changes on screen.
- [[themes]] (`look/themes.md`): How to give a layout a look that belongs to its subject: a ship's bridge, a greenhouse, a theatre's dark wing.
- [[type-and-numbers]] (`look/type-and-numbers.md`): How text and numbers should read: one type voice, sizes that come from the grid, numbers formatted for people and units in the place a phone won't convert them.
- [[house-rules]] (`look/house-rules.md`): Every rule the layout checks apply, with why it exists and how to fix it.
- [[packs]] (`look/packs.md`): The 19 ready themes.
- [[watch-a-machine]] (`purposes/watch-a-machine.md`): A layout to watch a machine is for something that runs on its own and that you only look in on: a solar system, a pool pump, a generator, a printer, a greenhouse.
- [[control-a-room]] (`purposes/control-a-room.md`): A layout to control a room is for the person standing in the house, or on the sofa, who wants to see what is on, what is open and what is locked, and to change it with one tap.
- [[track-a-habit]] (`purposes/track-a-habit.md`): A layout to track a habit is for someone doing a small thing every day (a language, a run, water, a practice) who wants the streak kept and proof that it is adding up.
- [[show-a-feed]] (`purposes/show-a-feed.md`): A feed layout shows numbers that arrive from a hub and change while you watch: a river level, a power draw, a queue, a sensor.
- [[run-a-show]] (`purposes/run-a-show.md`): A show layout is a call desk for something that runs once, in order, with people waiting on you: a theatre cue list, a live stream, a wedding schedule, a conference.
- [[play-media]] (`purposes/play-media.md`): A media layout is a remote for something that plays: music, a podcast, a film, speakers in several rooms.
- [[talk-to-people]] (`purposes/talk-to-people.md`): A talk layout is for messages and for knowing who is around: a family's group chat, a household's whereabouts, a reply to the person at the door.
- [[plan-and-keep-records]] (`purposes/plan-and-keep-records.md`): A planning layout is for something that happens over days and leaves a trail: stays at a guest house, appointments, a rota, a month's takings.
- [[play-a-game]] (`purposes/play-a-game.md`): A game layout is for a live contest and the season around it: a league night, a tournament, a family quiz.
- [[patterns]] (`patterns.md`): The worked layouts in `patterns/`, sorted by purpose.
- [[checking]] (`checking.md`): Two scripts and a set of warnings tell you whether a layout opens, follows the house rules and looks right: one checks, one draws pictures, and the connector warns while you build.
<!-- /generated:pages -->

Every control doc: [[index]].
