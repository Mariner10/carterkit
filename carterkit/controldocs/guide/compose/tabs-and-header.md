---
id: tabs-and-header
title: Tabs and header
answers: ["how many tabs should a layout have", "what goes on each tab", "which icon for a tab", "what should the header title say", "how long can headerTitle be", "dark or light for the whole app", "how do I tint the header", "does it work on iPad", "what happens in landscape", "how do I hide a control in landscape"]
words: [layout, tab, grid, control, accent, theme pack]
see: [layout-tree, grid-and-sizes, groups, themes, house-rules, checking]
---
# Tabs and header

The tabs and the header are the chrome around every control: the tab bar a person taps, the title they read first, and
the colours of the app shell. Get them right and a layout reads as one finished thing before anyone looks at a
control. This page covers how many tabs to make, what goes on each, how to name them and what to do on iPad and in
landscape.

## In short

1. Make 2 to 5 tabs, each with at least one control (`tab-count`; a one-page layout may use one tab).
2. Give each tab one job: see it now, change it, look back. Put the job used most on the first tab.
3. Every tab has a `title` (one noun, one or two words) and an `icon` that is an SF Symbol name.
4. Set `headerTitle` as `WORD · QUALIFIER` in capitals, 14 to 18 characters (`header-title-format`).
5. Pin `appearance.colorScheme` to `dark` or `light` unless the theme sets both schemes (`light-dark-parity`). Leave the
   header alone unless the theme asks for a tint.

## How it works

### How many tabs

Two to five. One tab is only for a small single-purpose layout; six or more means the layout does two things and
should be two layouts. The tab bar is the navigation, so a person should be able to guess what each tab holds from its
title and icon alone. If two sets of controls are never used together, they belong on separate tabs; if they are
always used together, they stay on one tab.

### One job per tab

| Job | What goes on it | Example title |
|---|---|---|
| See now | The readings and the few controls used every day. First tab. | Live, Today, Now |
| Change | Switches, sliders, schedules, settings, the form. | Control, Schedule |
| Look back | Charts, history, a log. | History, Trends |
| Detail | One thing in depth: a map, a camera, a list. | Map, Cameras |

Split a tab when it scrolls past about two screens or mixes reading and editing: someone should not scroll past charts
to reach a form. Keep the first tab to a summary and move detail to the second. Name a tab with a noun (Sprint,
Tickets, Standup), never a sentence. The patterns [[tabs-by-task]] and [[split-tab-per-job]] are whole layouts that
do this.

### Tab keys

| Key | What it takes |
|---|---|
| `title` | The tab bar text (required). Short: it sits under an icon. |
| `icon` | An SF Symbol name such as `gauge.medium` (required). A missing or wrong name shows `square.grid.2x2`. |
| `id` | A stable name for deep links and `navigate: "tab:<id>"`; without one the `title` is the id. |
| `grid` | The tab's `columns` and `rows` (see [[grid-and-sizes]]). |
| `palette` | Optional colour roles for this tab only, merged over the layout's `theme.palette`. |

Pick icons that differ in shape, not only in meaning: `thermometer.medium`, `slider.horizontal.3`,
`chart.line.uptrend.xyaxis`, `map`, `camera`, `house`, `bolt`, `list.bullet`, `gearshape`. Use one icon family (all
outline, or all `.fill`) across the tab bar.

### Header title

`headerTitle` is the text in the header bar. The house format is a capitalised word, a middle dot, a qualifier:
`GREENHOUSE · BAY 2`, `PRINTER · MK4`, `HOME · GROUND FLOOR`. Keep it to 14 to 18 characters including the dot and
the spaces: that is what fits in the roughly 222 pt left in the header once the keep-awake sun takes its share. The
`name` of the layout is separate: it is what the library and switcher show.

### Appearance

`appearance` is about the shell around the grid, not the controls (colours and fonts live in the theme: see [[themes]]).

| Key | Use |
|---|---|
| `colorScheme` | `dark` or `light` pins the whole app; `system` follows the phone. |
| `statusBarStyle` | `auto` (default), `light` for a dark page, `dark` for a light page. |
| `header` | Leave out for clear glass. `{"style": "color", "dark": [...], "light": "#..."}` tints the glass; a gradient takes two or more colours. |
| `showHeader` | `false` hides the header bar (a kiosk or a full-bleed page). |
| `backgroundImage`, `backgroundAnimation` | A picture or a moving colour behind every tab; keep text readable (see [[colour-map]]). |

A pinned scheme is the safe choice: the palette is written once and the contrast is known. If you leave
`colorScheme` on `system`, the theme must set `pageBackground`, `surfacePrimary`, `foregroundColor` and `borderColor`
in both `theme.light` and `theme.dark`, or one mode renders black on black. A header tint only needs to be dark in
dark mode and pale in light mode; do not make it a second accent.

### iPad and landscape

A tab's controls keep the cells you wrote in portrait. Two things change when the window is wider:

- **Landscape on a phone.** `grid.reflow` is `auto` by default: the columns double and the controls re-pack in reading
  order, spans kept, so a landscape tab shows more instead of stretching. `"reflow": "stretch"` keeps the portrait cells
  and makes them wider: right for a tab that is one big map or list.
- **A single control.** `landscape` and `regular` on a control take `{position, span}` or `{hidden: true}`. `landscape`
  applies on a phone on its side; `regular` applies on an iPad-width page (full screen or a wide window). Portrait
  never reads them.

Only the tab's own grid re-packs: a group keeps its inner cells. Write the portrait layout first, then add variants for
the one or two controls that need them (a map that should be wide, a hint that should go).

## Where its colours show

The header's tint is the only colour `appearance.header` sets; the tab bar icons take `theme.tabBarTint` (the accent),
the page takes the theme's page background, and the status bar follows `statusBarStyle`. A tab's `palette` changes the
colour roles for that tab and everything on it (see [[colour-map]]).

## Examples

### Three tabs, one job each

A greenhouse: see it, change it, look back. One accent, a pinned dark scheme, an 18-character header title.

```json
{
 "name": "Greenhouse", "version": 1, "headerTitle": "GREENHOUSE · BAY 2",
 "accentColor": "#7BD88F",
 "theme": { "accentColor": "#7BD88F", "tabBarTint": "#7BD88F" },
 "appearance": { "colorScheme": "dark", "statusBarStyle": "light" },
 "tabs": [
  { "title": "Now", "icon": "thermometer.medium", "grid": { "columns": 4, "rows": 4 },
    "children": [
     { "type": "gauge", "id": "gh-temp", "position": [0, 0], "span": [3, 4], "label": "Air, °C",
       "min": 5, "max": 40, "formatValue": "decimal:1", "defaultValue": 24.6 }
    ] },
  { "title": "Control", "icon": "slider.horizontal.3", "grid": { "columns": 4, "rows": 4 },
    "children": [
     { "type": "toggle", "id": "gh-vent", "position": [0, 0], "span": [2, 2], "label": "Roof vent", "defaultValue": true },
     { "type": "slider", "id": "gh-fan", "position": [2, 0], "span": [2, 4], "label": "Fan, %",
       "min": 0, "max": 100, "step": 10, "formatValue": "decimal", "defaultValue": 40 }
    ] },
  { "title": "History", "icon": "chart.line.uptrend.xyaxis", "grid": { "columns": 4, "rows": 4 },
    "children": [
     { "type": "sparkline", "id": "gh-week", "position": [0, 0], "span": [3, 4], "label": "Air this week, °C",
       "defaultValue": [22.1, 23.4, 24.9, 24.2, 23.0, 24.6, 25.1] }
    ] }
 ]
}
```

Looks like: a dark page with a green accent and the title GREENHOUSE · BAY 2; a tab bar of three icons, the first tab
a large temperature dial, the second a vent switch above a fan slider, the third a week-long trend line.

### A tinted header

A pinned dark app with a deep blue glass header. The tint stays in the navy family so it does not become a second
accent.

```json
{
 "headerTitle": "PRINTER · MK4",
 "appearance": {
  "colorScheme": "dark",
  "statusBarStyle": "light",
  "header": { "style": "color", "dark": ["#0A0F1E", "#0E1A33"], "light": "#EAF0FBF2" }
 }
}
```

Looks like: the header bar glass lies over a navy gradient and fades into the page as it scrolls; the status bar text
is light.

### A tab that re-packs in landscape

A two-reading tab where the chart goes wide in landscape and the hint is dropped there.

```json
{
 "title": "Today", "icon": "house", "grid": { "columns": 4, "rows": 6, "reflow": "auto" },
 "children": [
  { "type": "gauge", "id": "td-temp", "position": [0, 0], "span": [3, 2], "label": "Indoors, °C",
    "min": 10, "max": 30, "formatValue": "decimal:1", "defaultValue": 21.5 },
  { "type": "gauge", "id": "td-hum", "position": [0, 2], "span": [3, 2], "label": "Humidity, %",
    "min": 0, "max": 100, "formatValue": "decimal", "defaultValue": 48 },
  { "type": "sparkline", "id": "td-trend", "position": [3, 0], "span": [3, 4], "label": "Indoors today, °C",
    "defaultValue": [20.4, 20.9, 21.5, 22.0, 21.6, 21.5],
    "landscape": { "position": [0, 4], "span": [6, 4] } },
  { "type": "label", "id": "td-hint", "position": [5, 0], "span": [1, 4], "text": "Updated on the hour",
    "landscape": { "hidden": true } }
 ]
}
```

Looks like: in portrait, two dials side by side with the trend under them; turned sideways, the columns double, the dials
stay on the left and the trend fills the right half, full height, with the hint gone.

## Mistakes models make

- **Seven tabs.** The tab bar crowds and nothing reads as the main page. Fold two together or make a second layout.
- **A tab that is only a settings dump.** One job per tab: put the daily controls on the first tab and keep settings
  for the end.
- **`headerTitle` as a sentence, or in lower case.** It overflows the capsule. Use `WORD · QUALIFIER` in capitals, 14
  to 18 characters.
- **A made-up icon name.** A wrong SF Symbol name falls back to `square.grid.2x2`. Use common names and check them.
- **`colorScheme: "system"` with one theme.** One mode renders black on black. Pin the scheme, or set both
  `theme.light` and `theme.dark` (see [[house-rules]]).
- **A bright header fill.** A header colour that is not the accent's family is a second accent. Keep it dark and
  quiet, or leave it clear.

## Field depth

- [[layout-config]]: `tabs`, tab keys, `headerTitle`, `accentColor`, `glance`.
- [[appearance]]: `colorScheme`, `header`, `backgroundImage`, `backgroundAnimation`, soft edges.
- [[grid-dimensions]]: `reflow`, `landscape` and `regular` variants, `placements`.
- [[style-rules]]: `tab-count`, `header-title-format`, `light-dark-parity`.
- [[tabs-by-task]], [[split-tab-per-job]]: whole layouts that split tabs by job.

## Through the connector

`build_layout` takes the tabs in the spec (each a `title` with sections and parts); the builder places them. Change them later with `change_layout`: `{op:'rename_tab', ...}` and `{op:'set_tab', ...}` for a tab's name and icon, `{op:'set_layout', field:'headerTitle', value:'GREENHOUSE · BAY 2'}` for the title and `{op:'set_layout', field:'colorScheme', value:'dark'}` for the scheme, and `{op:'set_theme', field:'tabBarTint', value:'#5CFFC1'}` for the tab bar.
