---
id: words
title: Words
answers: ["what does this word mean", "what is a card", "what is a row template", "group or container", "family or purpose", "what is the connector"]
words: [layout, tab, grid, control, group, card, panel, row template, row, hub, value, accent, theme pack, pattern, note]
see: [start]
---
# Words

One word per thing, used the same way on every guide page, in the patterns, the theme packs and the house rules. The
JSON key wins, then the name the app shows, then plain English. The lint fails on any word in the **Not** column
(inside code, JSON keys and quoted app text it is fine); the **Means** column also says which ordinary words to use
with care.

## In short

- A **layout** has **tabs**; each tab has a **grid** of **cells**; **controls** sit on it at a **position** with a
  **span**. A **group** is a control that holds controls on its own grid.
- Controls are sorted two ways only: their **family** (what a control is: Buttons, Inputs, Readouts, Charts, Media,
  Layout) and a layout's **purpose** (what the whole layout is for: watch a machine, control a room, track a habit,
  show a feed, run a show, play media, talk to people, plan and keep records, play a game).
- The control docs also carry `category` (controls, display, input, layout, system, models...) and `addIntent`
  (show, change, organize). The app and the editor use those; this guide does not sort by them.

## How it works

| Use | Means | Key | Not |
|---|---|---|---|
| layout | the whole file: its name, look and tabs | top level | dashboard file, config file |
| tab | one page of a layout with its own grid. Say "page" only in "page background"; "screen" means the phone's screen (lock screen, home screen) | `tabs[]` | — |
| grid, cell, position, span | a tab's or a group's columns × rows; one column × one row; `[row, col]`; `[rows, cols]` | `grid`, `position`, `span` | slot [colour slot; colour slots] |
| control | anything with a `type` placed on a grid. "Widget" means a home-screen widget, never a control; "part" only for the connector's spec key | `children[]` | — |
| group | a control of type `group` that holds controls on its own grid. "Section" only for the connector's spec key or an accordion's section | `type: "group"` | — |
| container | anything that holds groups: a tab, a group, a carousel, an accordion, a flip card, a list or card list, an expanded group, a long-press group (see containers) | — | — |
| card | the rounded background a control or group draws | theme `surface*`, `border*`, `cornerRadius` | tile [stat tile; stat tiles], glass card, slab |
| glass | the card's blurred material; say it only when talking about the material | `backgroundMaterial`, `blurEnabled` | — |
| static group, dynamic group | children written in the file; children the hub sends while the layout runs. The editor shows a dynamic group as "Live group": mention that once, then say dynamic | `dynamic` | live group |
| panel | one group inside a carousel, accordion or flip card, shown as a page you swipe, a section that opens, or a face that turns | `panels[]` | — |
| row template | the group a list or card list draws once per row of data, filled with `{{item.<field>}}` | `itemTemplate` | item template, cell template |
| row | one entry of data in a list or card list. "Item" only inside `{{item.x}}`; "node" only for the `nodes` key | `rows` | — |
| hub | the server a layout talks to over the mesh. "Host" means a machine, never the hub | `connection` | backend |
| value | what a control shows or holds; `.value` in carterkit. "Reading" only for the hub's `readings` | `defaultValue`, `sync` | data point |
| seed | the value a control starts with, written in the file so it shows something before data arrives; `value=` in carterkit | `defaultValue` | — |
| sync | how a control gets its value in the JSON: a hub message, the layout's local store or a web address. carterkit writes it for you | `sync[]` | — |
| keep, daily | a value the device remembers between openings; one that also starts again from its seed at midnight | carterkit `keep=True`, `daily=True` | — |
| smart layout, layout logic | a layout with its own Python logic, and that logic: the words people see. It runs in the app or on a computer as a hub; never call it a "script" to someone using the app | `script/` in a `.carter` package | mini app, mini-app, mini apps |
| family | one of the six groups of controls in the app's picker: Buttons, Inputs, Readouts, Charts, Media, Layout | control doc `pickerCategory` | — |
| purpose | what a whole layout is for, one of the nine above | sample card `for:`, pattern `family` | — |
| accent | the one highlight colour of a layout | `accentColor`, `theme.accentColor` | brand colour, brand color |
| palette, role, colour slot | named colours (`$name`); primary, secondary, tertiary, neutral; the parts of a control that take a colour. "Tint" only for the `tint` key | `theme.palette`, `colors` | — |
| theme pack | one of the 19 ready themes in `themes/` | `themes/<id>.md` | skin, theme preset |
| pattern | a worked layout for one need in `patterns/`. A "template" is one of the app's starter layouts | `patterns/<id>.md` | recipe |
| note | a short "why" a sample carries on the layout, a group or a control. In an annotated example the same thing is a `//` comment | `extensions["net.carterbeaudoin.notes"]` | — |
| connector | carter-cloud's hosted MCP endpoint, the one ChatGPT and other chat apps add | carter-cloud | cloud MCP |
| builder | the connector's code that turns a spec into a placed, sized layout (never the person writing a layout) | `builder.py` | — |
| carter MCP | the older local MCP server Claude used to write layout JSON; frozen | carter-mcp | — |
| — | words the guide never uses | — | hero, band, strip [side strip; side strips], rail [swiss rail], dock, situation |

## Field depth

- [[control-def]]: the fields every control shares.
- [[group-def]]: groups, their grid, scale and dynamic children.
- [[theming]]: palette tokens, colour roles and the cascade.
- [[document-contract]]: `extensions` and the other document rules.
