---
id: checking
title: Checking a layout
answers: ["how do I check a layout", "what does the layout check say", "what does does not decode mean", "what is one-row-outgrow", "why does it say nothing reads it", "how do I see what a layout looks like", "what are the connector's warnings", "how do I fix a warning"]
words: [layout, tab, control, accent, hub, value]
see: [house-rules, grid-and-sizes, data, colour-map, themes]
---
# Checking a layout

Two scripts and a set of warnings tell you whether a layout opens, follows the house rules and looks right: one
checks, one draws pictures, and the connector warns while you build. Run the check before you hand a layout over and
fix every line it prints.

## In short

1. Run `scripts/layout-check.sh <file or folder>`. No output and exit code 0 means clean.
2. A line `<path>: does not decode: ...` means the app cannot open the layout: fix that first, nothing else is checked.
3. Every other line is `<path>: <problem>`: one fix each. The rules behind them are on [[house-rules]].
4. `--decode-only` reports only layouts the app cannot open; use it when you only need to know the file loads.
5. `scripts/layout-preview.sh` makes PNG pictures for a person to look at. A model reads the check, not the pictures.

## How it works

### The check

```text
scripts/layout-check.sh [--decode-only] FILE.json|FILE.carter|DIR [...]
```

It builds the app's own layout decoder and runs the file through the steps the app takes in repair mode, then the house
rules. A folder checks every `.json` and `.carter` in it. A sample is `<id>.json` (the layout) with an `<id>.md` card
and an optional `<id>.samples.json`; a missing card prints `no card` and is for the sample library, not for a layout you
are writing. Linux or macOS. The first run may spend minutes building.

| Exit code | Meaning |
|---|---|
| 0 | clean: no problems |
| 1 | problems found: each printed as one line |
| 2 | the checks could not run (the file is missing, or the build or test output is printed) |

Each problem is one line, `<path>: <problem>`. A layout the app cannot open prints
`<path>: does not decode: <error>`; the error names the key or value. With `--decode-only` that is the only kind of
line, and no card or house rule is checked.

### The lines and their fixes

```text
a.json: the toggle "Lamp" is one row tall; its label sits above it, so it needs 2 rows (style rule one-row-outgrow)
a.json: uses 3 accent colours on its controls (#30D158, #FF453A, #5AC8FA); keep one
a.json: the gauge "Level" is empty until data arrives; give it a defaultValue or preview values
a.json: tab "Home" has 12 rows; a phone shows 10 (make it shorter or split it)
a.json: unknown key "showTitle" at tabs[0].children[2] (nothing reads it)
a.json: the button "b3" has no label
```

| The line says | It means | Fix |
|---|---|---|
| `is one row tall` (`one-row-outgrow`) | A labelled toggle, stepper, picker, status light, date picker, segmented control or flat slider stacks its label above itself, so one row is too short and it runs into its neighbour. | Span 2 rows or more; or set `hideLabel`; or give the grid `rowHeight` 76. |
| `uses N accent colours` (`one-accent`) | Controls carry different `tint` colours. Two accents split the eye. | Set one `theme.accentColor`, remove `tint` from controls whose colour means nothing. Status colours are the exception. |
| `is empty until data arrives` | A control that waits for the hub shows nothing before it. | Give it a `defaultValue` that looks like real data (see [[data]]). |
| `has N rows; a phone shows 10` (`max-rows-iphone`) | Row 11 sits under the fold. | Split the tab, move detail into a container, or draw a group smaller with `grid.scale`. |
| `unknown key "x" ... (nothing reads it)` | The key is spelled wrong or does not exist, so the app ignores it. | Fix the spelling from the control's doc; delete a key you made up. |
| `has no label` | A button, input or toggle with no name; a person cannot tell what it does. | Add `label`. |
| `sticks out past column N` or `sits below the last row` | A control's `position` plus `span` leaves the grid. | Make the span smaller, or move it (see [[grid-and-sizes]]). |
| text or icon contrast (`text-contrast`) | Text under 24 pt must reach 4.5:1 on the card over every gradient stop, in both schemes. | Lighten the text on a dark page (or darken it on a light one); darken the page's lightest stop; see [[colour-map]]. |
| light and dark parity (`light-dark-parity`) | Either pin `appearance.colorScheme`, or set `pageBackground`, `surfacePrimary`, `foregroundColor` and `borderColor` in both `theme.light` and `theme.dark`. | Pin the scheme. |

Fix one kind at a time, in this order: decoding, unknown keys, then the house rules. The rule behind each line is
described on [[house-rules]].

### The pictures

`scripts/layout-preview.sh [--tab N] [--schemes light,dark] [--devices 6.1,6.9,17pro] [--full-page] [--out DIR] FILE`
renders PNGs on the Mac, one per tab, scheme and device, with the layout's own values. It is for people: a person looks
at the pictures to judge the look, the way the layout fills the page, the weight of the type. The pictures draw the grid
on the page background: the header, tab bar and page image are app views a render does not draw. A control whose view is
UIKit-backed draws as a yellow no-entry sign in a render: that is a render artifact, not a layout problem. `results.tsv` in the output folder says, per file, whether it rendered or why not
(`undecodable`, `not-a-layout`, `refused` for credential-like values, `no-such-tab`).

### The connector's warnings

Building through the connector warns as it goes. Each warning says what is wrong and carries options: ready-made
`change_layout` ops that fix it. Apply one by sending its op as written. The warnings are:

- **Contrast, per scheme.** Text that is too faint on its card in dark or in light.
- **Light and dark parity.** One scheme has no page, card, text or border colour.
- **Sizes that hide content.** A control too small for what it holds (a labelled input one row tall, a group smaller than
  its children).

Fix a warning the way the house rules say, then run the check again. A warning is not an error, but a person will see
what it describes.

## Examples

### What the check prints

A clean file prints nothing and exits 0. A file with two problems prints two lines and exits 1:

```text
$ scripts/layout-check.sh lamp.json
lamp.json: the toggle "Lamp" is one row tall; its label sits above it, so it needs 2 rows (style rule one-row-outgrow)
lamp.json: the gauge "Level" is empty until data arrives; give it a defaultValue or preview values
$ echo $?
1
```

Looks like: two lines, each naming the control by its label and the fix.

### A labelled toggle one row tall

The check catches this one: the label stacks above the switch, and one row (56 pt) is too short for both.

```json wrong
{
 "type": "toggle", "id": "lamp-switch", "position": [0, 0], "span": [1, 2],
 "label": "Lamp", "defaultValue": true
}
```

Looks like: the label and the switch crowd into one row and run into the card below.

The fix is two rows.

```json
{
 "type": "toggle", "id": "lamp-switch", "position": [0, 0], "span": [2, 2],
 "label": "Lamp", "defaultValue": true
}
```

Looks like: a card two rows tall with the label Lamp above the switch, on.

## Mistakes models make

- **Handing over without running the check.** The check is the one place a mistyped key shows up as "nothing reads it".
  Run it, fix each line, run it again.
- **Fixing a house rule by hiding the problem.** Setting `hideLabel` to dodge `one-row-outgrow` leaves a switch with no
  name. Give it two rows instead.
- **Treating `no card` as a layout problem.** It is for the sample library. A layout you write needs no card.
- **Asking the pictures to prove a layout is correct.** They show the look, not the rules. The check proves the rules.
- **Ignoring a connector warning because the layout decodes.** A decoding layout can still have unreadable text in one
  scheme. Apply an option or fix it as [[house-rules]] says.

## Field depth

- [[style-rules]]: every rule with its id, threshold and severity.
- [[layout-config]]: the layout's top-level keys, so an "unknown key" can be checked against the doc.
- [[document-contract]]: `extensions` and which unknown keys the app keeps on purpose.

## Through the connector

The connector warns about contrast in each scheme, light and dark parity and sizes that hide a control's content, and each warning carries options. Apply one with `change_layout`: `set` for one field (`field:'span'` for a size), `set_layout` for `colorScheme`, `set_theme` for a colour; errors first. Then fix the cause the way [[house-rules]] says.
