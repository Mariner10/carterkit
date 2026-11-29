---
id: house-rules
title: House rules
answers: ["what are the house rules", "why does the check say one-row-outgrow", "how many accent colours", "how many rows on a tab", "what contrast do I need", "how do I fix a check failure", "what should I check before handing over a layout"]
words: [accent, card, row, tab, theme pack]
see: [checking, grid-and-sizes, colour-map, themes]
---
# House rules

Every rule the layout checks apply, with why it exists and how to fix it. The rules are kept in [[style-rules]]
(ids, thresholds, severities); this page quotes each one and adds the fix. An `error` makes the layout fail its
check; a `warn` is a problem a person will notice; an `info` is the house style.

## In short

The checks that fail most often, in order: labelled inputs one row tall (`one-row-outgrow`), more than one accent
(`one-accent`), controls empty until data arrives, more than 10 rows on a tab (`max-rows-iphone`), and text with too
little contrast (`text-contrast`). Run the checks (see [[checking]]) and fix every `error` and `warn`.

## How it works

<!-- generated:house-rules:one-accent -->
### one-accent

Severity: error. Every control resolves to one accent hue; status colours (ok, warn, error, info) are excepted

Why: Two accents split the eye. The page carries the colour; the accent marks only what is live or can be touched
<!-- /generated:house-rules:one-accent -->

Fix: set one `theme.accentColor` (or the palette's `primary`) and take `tint` off controls whose colour means nothing. A control whose colour stands for its item (a scene, a room, a player) says so in `extensions` (`"net.carterbeaudoin.style": {"accentNote": "colour = scene identity"}`).

<!-- generated:house-rules:accent-same-both-schemes -->
### accent-same-both-schemes

Severity: warn. The accent hue is identical in light and dark

Why: Sub-themes are fixed before the scheme block applies, so an accent set only per scheme leaves the tracks in the old colour
<!-- /generated:house-rules:accent-same-both-schemes -->

Fix: put `accentColor` at the top of `theme`, not only inside `theme.light` or `theme.dark`.

<!-- generated:house-rules:accent-not-foreground -->
### accent-not-foreground

Severity: error. accentColor differs from foregroundColor and reaches 3:1 on both pages

Why: An accent equal to the text colour makes stepper icons and filled-button labels vanish at 1:1 contrast
<!-- /generated:house-rules:accent-not-foreground -->

Fix: choose an accent that differs from the text colour and reaches 3:1 against the page in both schemes.

<!-- generated:house-rules:card-alpha-dark -->
### card-alpha-dark

Severity: warn. Dark surfacePrimary alpha byte, hex 0F to 24 (6% to 14%)

Why: Below 0F the card disappears; above 24 it turns solid and the page stops showing through. 28 to 3F already reads heavy, 40 and up looks unfinished
<!-- /generated:house-rules:card-alpha-dark -->

Fix: make the dark `surfacePrimary` white at 6% to 14%, `#FFFFFF0F` to `#FFFFFF24`.

<!-- generated:house-rules:card-border-width -->
### card-border-width

Severity: warn. borderWidth 1 or less

Why: Heavier edges read as decoration; a hairline at 10% (dark) or 12% (light) is the house edge
<!-- /generated:house-rules:card-border-width -->

Fix: `borderWidth` 1 or less, the edge at about 10% (dark) or 12% (light).

<!-- generated:house-rules:corner-radius -->
### corner-radius

Severity: info. cornerRadius from 14 to 16 (house packs)

Why: Matches the iOS glass around the grid; a pack with its own art direction may use 0 to 20 on purpose
<!-- /generated:house-rules:corner-radius -->

Fix: `cornerRadius` 14 to 16, unless the theme pack's look asks for square or rounder corners on purpose.

<!-- generated:house-rules:control-padding -->
### control-padding

Severity: warn. controlPadding 12 or less

Why: 16 and more shrinks the content of a 56 pt cell and makes the layout look cramped
<!-- /generated:house-rules:control-padding -->

Fix: `controlPadding` 8 to 12.

<!-- generated:house-rules:no-card-in-card -->
### no-card-in-card

Severity: warn. A group card holds controls with hideBackground, not nested cards

Why: Two surfaces on top of each other muddy the see-through cards and compete with the tab's one large control
<!-- /generated:house-rules:no-card-in-card -->

Fix: give the controls inside a group `hideBackground: true`, or don't put a group inside a group.

<!-- generated:house-rules:max-rows-iphone -->
### max-rows-iphone

Severity: error. At most 10 rows per tab on iPhone

Why: 10 rows is 648 pt in a 665 pt view, so row 11 sits below the fold. A layout made for iPad may use 15
<!-- /generated:house-rules:max-rows-iphone -->

Fix: split the tab, move detail into a container (see [[containers]]) or draw a group smaller with `grid.scale`.

<!-- generated:house-rules:cell-height-64n-8 -->
### cell-height-64n-8

Severity: info. A cell spanning n rows is n x rowHeight + (n - 1) x 8 pt tall, which is 64n - 8 at the default rowHeight 56

Why: The 8 pt gap is fixed and cannot be themed; knowing the height before rendering is what lets a layout be sized in points
<!-- /generated:house-rules:cell-height-64n-8 -->

Fix: size in rows, not points: n rows are 64n − 8 pt (see [[grid-and-sizes]]).

<!-- generated:house-rules:group-rows -->
### group-rows

Severity: warn. A group has ceil((contentHeight + 8) / 64) rows or more

Why: A group smaller than its content clips or squashes its controls
<!-- /generated:house-rules:group-rows -->

Fix: give the group more rows on its tab, or draw its content smaller with `grid.scale`.

<!-- generated:house-rules:one-row-outgrow -->
### one-row-outgrow

Severity: warn. A labelled toggle (switch look), stepper, picker, statusLight, compact datePicker, segmented control or flat slider on the 56 pt grid spans 2 rows or more, at any width

Why: These draw their label above the control, so the card is taller than 56 pt; at one row it grows into the gap and runs into its neighbour, full width or not. Their docs' defaultSpan is 2 rows to match
<!-- /generated:house-rules:one-row-outgrow -->

Fix: span the control 2 rows, or set `hideLabel` when its options already say what it is.

<!-- generated:house-rules:one-hero-per-tab -->
### one-hero-per-tab

Severity: warn. One control per tab spans 3 to 5 rows; every other control is 3 rows or fewer

Why: Two large controls compete for the eye; make one 2 rows tall or give it its own tab
<!-- /generated:house-rules:one-hero-per-tab -->

Fix: keep one large control (3 to 5 rows) per tab; make the others 2 or 3 rows, or give them their own tab.

<!-- generated:house-rules:tab-count -->
### tab-count

Severity: warn. 2 to 5 tabs, each with at least one control

Why: An empty tab, or a tab promised and not delivered, makes the layout look untrue. A single-page layout may use one tab
<!-- /generated:house-rules:tab-count -->

Fix: two to five tabs, each with at least one control; a one-page layout may have one tab.

<!-- generated:house-rules:header-title-format -->
### header-title-format

Severity: info. headerTitle is WORD · QUALIFIER in capitals, 14 to 18 characters

Why: Fits the roughly 222 pt left in the header once the keep-awake sun takes its share
<!-- /generated:house-rules:header-title-format -->

Fix: `WORD · QUALIFIER` in capitals, 14 to 18 characters, for example `GREENHOUSE · NOW`.

<!-- generated:house-rules:light-dark-parity -->
### light-dark-parity

Severity: error. Either appearance.colorScheme is pinned, or both theme.light and theme.dark set pageBackground, surfacePrimary, foregroundColor and borderColor

Why: A one-scheme page left on the system setting draws black on black in the other mode
<!-- /generated:house-rules:light-dark-parity -->

Fix: pin `appearance.colorScheme`, or set `pageBackground`, `surfacePrimary`, `foregroundColor` and `borderColor` in both `theme.light` and `theme.dark`.

<!-- generated:house-rules:text-contrast -->
### text-contrast

Severity: error. Text under 24 pt reaches 4.5:1 against the card-over-page composite on every gradient stop, in both schemes

Why: The weakest gradient stop sets the contrast; below 4.5:1 small text is hard to read
<!-- /generated:house-rules:text-contrast -->

Fix: brighten the text on a dark page (darken it on a light one), make cards less see-through, or darken the brightest page stop.

<!-- generated:house-rules:large-text-icon-contrast -->
### large-text-icon-contrast

Severity: warn. Readouts of 24 pt and up, icons, knobs and gauge arcs reach 3:1

Why: Tertiary colour draws chart axis text; at 40% opacity it was 2.3:1, so 65% to 70% is the floor
<!-- /generated:house-rules:large-text-icon-contrast -->

Fix: keep `tertiaryColor` at 65% to 70% opacity or more and draw icons and arcs bright enough for 3:1.

<!-- generated:house-rules:dark-page-luminance -->
### dark-page-luminance

Severity: warn. Dark-scheme page gradient stops have relative luminance under 15%

Why: A bright stop washes out white text; the page carries the colour, kept dark
<!-- /generated:house-rules:dark-page-luminance -->

Fix: darken the brightest stop of the dark page gradient; let the accent carry the colour.

<!-- generated:house-rules:caption-size -->
### caption-size

Severity: info. Caption text 11 to 12 pt

Why: The span, not valueFontSize, makes the big numbers big; captions stay small and quiet
<!-- /generated:house-rules:caption-size -->

Fix: `captionFontSize` 11 or 12; make a number big with its span, not the font size.

<!-- generated:house-rules:one-type-voice -->
### one-type-voice

Severity: info. One fontDesign or fontFamily per layout

Why: Mixing type voices reads as an accident
<!-- /generated:house-rules:one-type-voice -->

Fix: one `fontDesign` or `fontFamily` in the theme, and none on single controls.

<!-- generated:house-rules:animation-profile-enum -->
### animation-profile-enum

Severity: error. animation.profile is one of smooth, snappy, bouncy, gentle, instant

Why: A typo is fatal; the control drops its whole animation block
<!-- /generated:house-rules:animation-profile-enum -->

Fix: use `smooth`, `snappy`, `bouncy`, `gentle` or `instant`.

<!-- generated:house-rules:pulse-spread -->
### pulse-spread

Severity: warn. pulse.spread at most 0.1 (22 pt)

Why: A wider ring spills into the neighbouring cards
<!-- /generated:house-rules:pulse-spread -->

Fix: `pulse.spread` 0.1 or less.

<!-- generated:house-rules:alarm-twin -->
### alarm-twin

Severity: info. Nominal and alarm looks are two twins at the same position and span with complementary visibility conditions; red only on the twin that shows a fault

Why: Styling never drives state; the value does, so the alarm look comes from a second control that shows only on a fault
<!-- /generated:house-rules:alarm-twin -->

Fix: two controls at the same position and span, one visible while all is well and one while there is a fault (`visible` conditions); only the fault one is red.

<!-- generated:house-rules:ship-bar -->
### ship-bar

Severity: info. Every rubric axis (Legibility, Rhythm, Restraint, Parity, Truth) scores 4 or more; the layout scores its lowest axis

Why: One invisible button makes a poor layout, however good the gauges look
<!-- /generated:house-rules:ship-bar -->

Fix: fix the weakest of the five first: legibility (contrast, sizes), rhythm (sizes and spacing), restraint (one accent, little motion), parity (both schemes work), truth (every control does what it shows).

### Before you hand a layout over

1. One accent; any other colour names something.
2. Labelled toggles, steppers, pickers, sliders, segmented controls and status dots are 2 rows tall.
3. No tab is more than 10 rows on iPhone; one large control per tab.
4. Every control shows something before data arrives (`defaultValue` or sample values).
5. Things compared sit side by side at the same size.
6. Two to six related controls share a group; no card inside a card.
7. The look starts from a theme pack; cards are translucent; text reaches 4.5:1.
8. The colour scheme is pinned, or both light and dark are set.
9. One font voice; captions 11 to 12 pt.
10. Motion only where something changes; `pulse.spread` 0.1 or less.
11. The header title is `WORD · QUALIFIER`, 14 to 18 characters.
12. The checks pass: `scripts/layout-check.sh` prints no `error` or `warn` lines.

## Field depth

- [[style-rules]]: the rules as data (ids, targets, thresholds, severities).
- [[theming]]: the theme keys the colour rules read.
- [[grid-dimensions]]: rows, row height and scale.
