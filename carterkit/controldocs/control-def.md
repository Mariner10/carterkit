---
type: control-def
depth: complete
label: Control Definition
icon: square.dashed.inset.filled
category: models
fields:
  - name: type
    values: [button, toggle, slider, label, textInput, stepper, segmentedControl, colorPicker, image, gauge, sparkline, progressRing, map, picker, datePicker, graph, chat, list, statusLight, logConsole, divider, spacer, webView, joystick, qrCode, carousel, flipCard, accordion, cardList, camera, chart, pieChart, heatmap, radar, boxPlot, gantt, sankey, treemap, chord, sortboard, compass, pinboard, canvas, symbol, statTile, keyValue, { value: airplay, since: "2.0.1" }, { value: video, since: "2.0.1" }, { value: model3d, since: "2.0.1" }, { value: touchpad, since: "2.0.1" }, { value: arPosition, since: "2.0.2" }]
    type: enum
    description: Control type (required); decides which per-type fields apply
    summary: What kind of control this is
    does: Decides which control is drawn and which other fields apply to it.
    valueHelp: {"button": "a tap target that fires its action", "toggle": "an on/off switch", "slider": "drag to pick a number in a range", "label": "text, optionally live", "textInput": "a field to type text into", "stepper": "plus and minus buttons for a number", "segmentedControl": "a row of choices where one is selected", "colorPicker": "pick a color", "image": "a picture from a link or symbol", "gauge": "a number on a dial", "sparkline": "a small trend line", "progressRing": "progress as a ring or bar", "map": "a map with pins", "picker": "choose one option from a list", "datePicker": "pick a date or time", "graph": "nodes and links", "chat": "a message thread", "list": "rows of data", "statusLight": "a colored status dot", "logConsole": "a scrolling log of lines", "divider": "a thin separating line", "spacer": "empty space", "webView": "an embedded web page", "joystick": "a thumb-steered stick that sends direction", "qrCode": "a QR code showing text", "carousel": "swipeable pages of controls", "flipCard": "two sides that flip on tap", "accordion": "headings that open and close", "cardList": "a stack of cards", "camera": "scans barcodes and QR codes", "chart": "line, bar and area charts", "pieChart": "parts of a whole", "heatmap": "colored cells showing amounts", "radar": "several scores on one shape", "boxPlot": "spread of values per group", "gantt": "tasks laid out over time", "sankey": "amounts flowing between nodes", "treemap": "sizes compared as blocks", "chord": "how things connect to each other", "sortboard": "drag cards between columns", "compass": "a ring turned to pick an action", "pinboard": "pins placed on a picture", "canvas": "items placed anywhere on a surface", "symbol": "an icon that can animate", "statTile": "a big number with its change and trend", "keyValue": "labeled readings from one object", "airplay": "picks where the sound plays", "video": "a live camera from your hub", "model3d": "a 3D model turned by live data", "touchpad": "a touch surface that sends your gestures", "arPosition": "sends where this phone is in your home"}
  - name: id
    type: string
    description: Unique identifier among the layout's controls and groups (required); used for value storage, sync targeting and visibility references
    summary: The control's unique name
    does: Lets stored values, sync targets and show/hide rules point at this control; it never appears on screen.
  - name: position
    type: array
    description: Zero-indexed [row, col] grid cell (required)
    summary: Which cell it sits in
    does: Places the control's top-left corner at this row and column of the grid, counting from 0.
  - name: span
    type: array
    description: "[rowSpan, colSpan] grid cells occupied (default [1, 1])"
    summary: How many cells it covers
    does: Makes the control cover this many rows and columns, so a larger span draws it bigger.
  - name: landscape
    type: object
    description: "Placement when an iPhone is on its side: {position, span} or {hidden: true}"
    summary: Where it goes when the phone is on its side
    does: Moves or hides the control while an iPhone is in landscape; portrait is unchanged.
  - name: regular
    type: object
    description: "Placement on an iPad-width page: {position, span} or {hidden: true}"
    summary: Where it goes on an iPad
    does: Moves or hides the control on a wide iPad page.
  - name: name
    type: string
    description: Readable name the editor shows; never used for identity or on the wire
    summary: A friendly name for editing
    does: Gives the control a readable name in the editor; it is not shown on the page.
  - name: action
    edit: action
    type: object
    description: Command fired on interaction (an ActionDefinition, see actions)
    summary: What happens when you tap it
    does: Runs this command each time the control is used.
  - name: longPressAction
    edit: action
    type: object
    description: Action fired on long-press (an ActionDefinition)
    summary: What happens when you press and hold
    does: Runs this command when the control is held down.
  - name: longPressGroup
    type: object
    description: Sub-group popup shown on long-press (a GroupDefinition, see long-press)
    summary: A pop-up of extra controls on hold
    does: Opens a small panel of more controls when the control is held down.
  - name: snapshotAction
    type: object
    description: "Camera only: action fired on shutter with {{image}} substitution"
    summary: What happens when the camera takes a photo
    does: Runs this command on the camera's shutter and passes the picture along as the image.
  - name: sync
    edit: data
    type: object[]
    description: Live state listeners (SyncDefinition list, see sync)
    summary: Where live values come from
    does: Listens for outside updates and shows each new value on the control.
  - name: visible
    type: object
    description: Show/hide condition (a VisibilityCondition, see visibility)
    summary: When to show it
    does: Shows the control only while the condition is true and hides it otherwise.
  - name: enabled
    type: object
    description: Enable/disable condition (a VisibilityCondition); false dims the control and ignores touches
    summary: When it can be used
    does: Dims the control and ignores touches while the condition is false.
  - name: role
    values: [submit]
    type: enum
    description: "On a button inside a form group: submit makes pressing it submit the form"
    summary: Make a button submit a form
    does: Makes pressing a button inside a form submit that form.
    valueHelp: {"submit": "pressing the button submits the form it sits in"}
  - name: field
    type: string
    description: "Inside a form group: the draft field this input writes (default the id)"
    summary: Which form entry it fills
    does: Makes an input inside a form write to this draft field instead of one named after its id.
  - name: theme
    type: object
    description: Per-control theme overrides; same keys as the layout theme block plus per-type keys (see theming)
    summary: Look overrides for this one control
    does: Changes theme values such as colors and corner roundness for this control only.
  - name: colors
    type: object
    since: "2.0.1"
    description: Colour slots set to a role, a theme colour or a colour, or an ordered list for the series slot (see theming Colour roles)
    summary: Which colour goes where on this control
    does: Points each of the control's colour slots at a palette role such as primary, a theme colour or a literal colour, overriding the slot's default.
  - name: unsupportedType
    type: string
    description: Written by the app when it replaces a control type it does not know; never authored
    summary: Set by the app, not by you
    does: Marks a control the app did not recognise and replaced; you never write it yourself.
  - name: carouselStyle
    values: [glass, translucent, liquidGlass]
    type: enum
    description: Carousel panel chrome (default glass; translucent and liquidGlass use the material-glass look)
    summary: The look of a carousel's panel
    does: Chooses the chrome drawn around a carousel's pages.
    valueHelp: {"glass": "the standard glass panel", "translucent": "a see-through material glass look", "liquidGlass": "the same material glass look as translucent"}
  - name: carouselPeek
    min: 0
    max: 0.3
    step: 0.05
    type: number
    description: Carousel paged mode - neighbour peek as a fraction of the container width, clamped 0 to 0.3
    summary: How much of the next page shows
    does: Lets a slice of the neighbouring page show at the edge of a carousel, as a share of its width.
  - name: sortboardConfig
    type: object
    description: Config object for the matching control type; its keys are the sortboardConfig group fields in that control's doc
    summary: The extra settings for this control
    does: Holds this control type's own settings; it only affects a control of the matching type.
  - name: model3dConfig
    type: object
    since: "2.0.1"
    description: Config object for the matching control type; its keys are the model3dConfig group fields in that control's doc
    summary: The extra settings for this control
    does: Holds this control type's own settings; it only affects a control of the matching type.
  - name: touchpadConfig
    type: object
    since: "2.0.1"
    description: Config object for the matching control type; its keys are the touchpadConfig group fields in that control's doc
    summary: The extra settings for this control
    does: Holds this control type's own settings; it only affects a control of the matching type.
  - name: compassConfig
    type: object
    description: Config object for the matching control type; its keys are the compassConfig group fields in that control's doc
    summary: The extra settings for this control
    does: Holds this control type's own settings; it only affects a control of the matching type.
  - name: pinboardConfig
    type: object
    description: Config object for the matching control type; its keys are the pinboardConfig group fields in that control's doc
    summary: The extra settings for this control
    does: Holds this control type's own settings; it only affects a control of the matching type.
  - name: canvasConfig
    type: object
    description: Config object for the matching control type; its keys are the canvasConfig group fields in that control's doc
    summary: The extra settings for this control
    does: Holds this control type's own settings; it only affects a control of the matching type.
  - name: symbolConfig
    type: object
    description: Config object for the matching control type; its keys are the symbolConfig group fields in that control's doc
    summary: The extra settings for this control
    does: Holds this control type's own settings; it only affects a control of the matching type.
  - name: statTileConfig
    type: object
    description: Config object for the matching control type; its keys are the statTileConfig group fields in that control's doc
    summary: The extra settings for this control
    does: Holds this control type's own settings; it only affects a control of the matching type.
  - name: hideBackground
    title: Background on/off
    tab: style
    type: bool
    default: false
    description: Remove the glass card behind the control. The on/off switch in the Background chip (inverted)
    summary: Remove the card behind it
    does: Turned on, the glass card disappears and the control floats on the page.
  - name: backgroundColor
    edit: background
    title: Background
    tab: style
    type: color
    description: Card fill colour, #RRGGBB or #RRGGBBAA. Absent = the theme surface. Edit hint background = the pose's Background chip (on/off, colour, opacity, glass or solid)
    summary: The card's color
    does: Fills the card behind the control with this color instead of the theme's.
  - name: backgroundOpacity
    title: Background opacity
    tab: style
    type: number
    min: 0
    max: 1
    description: Card fill opacity, 0-1; multiplies any alpha in backgroundColor. Absent = 1
    summary: How see-through the card is
    does: Fades the card fill from clear (0) to solid (1).
  - name: backgroundMaterial
    title: Glass or solid
    tab: style
    type: enum
    values: [glass, solid]
    description: glass lays a translucent material under the fill; solid is a flat fill. Absent = the theme surface
    summary: Frosted glass or a flat color
    does: Chooses how the card fill is drawn.
    valueHelp: {"glass": "a translucent material under the fill", "solid": "a flat opaque fill"}
  - name: backgroundPadding
    title: Padding
    tab: style
    type: number
    min: 0
    max: 32
    step: 1
    default: 8
    edit: scrub
    depth: hold
    under: backgroundColor
    unit: pt
    description: Space between the card edge and the control, in points. Absent = the theme's controlPadding (8)
    summary: Space inside the card
    does: Sets the gap between the card edge and the control, in points.
  - name: backgroundCornerRadius
    title: Corner radius
    tab: style
    type: number
    min: 0
    max: 40
    step: 1
    default: 12
    edit: scrub
    depth: hold
    under: backgroundColor
    unit: pt
    description: Card corner radius in points. Absent = the theme's cornerRadius (12)
    summary: How rounded the card is
    does: Rounds the card's corners, from square to 40 points.
  - name: backgroundBorderWidth
    title: Border width
    tab: style
    type: number
    min: 0
    max: 8
    step: 0.5
    default: 1
    edit: scrub
    depth: hold
    under: backgroundColor
    unit: pt
    description: Card border width in points; 0 removes the border. Absent = the theme's borderWidth (1)
    summary: How thick the card outline is
    does: Sets the card outline thickness in points; 0 removes it.
  - name: backgroundBorderColor
    title: Border colour
    tab: style
    type: color
    edit: color
    depth: hold
    under: backgroundColor
    description: Card border colour, #RRGGBB or #RRGGBBAA. Absent = the theme border
    summary: The card outline color
    does: Colors the outline around the card.
  - name: backgroundShadow
    title: Shadow
    tab: style
    type: number
    min: 0
    max: 24
    step: 1
    default: 0
    edit: scrub
    depth: hold
    under: backgroundColor
    unit: pt
    description: Elevation, the blur radius of a soft drop shadow under the card, in points. 0 = none
    summary: A soft shadow under the card
    does: Lifts the card with a blurred drop shadow, 0 for none up to 24 points.
  - name: backgroundShadowOpacity
    title: Shadow opacity
    tab: style
    type: number
    min: 0
    max: 1
    step: 0.05
    default: 0.3
    edit: scrub
    depth: hold
    under: backgroundColor
    description: Opacity of the card drop shadow, 0-1. Needs backgroundShadow above 0; off when hideBackground is true
    summary: How dark the shadow is
    does: Sets the shadow's strength from 0 to 1; needs a shadow size above 0.
---

Every control — regardless of type — shares the same base fields. A control is one cell (or span of cells) in a tab or [[group-def|group]] grid.

## Required Fields

| Field | Type | Description |
|-------|------|-------------|
| `type` | string | Control type. One of: `button`, `toggle`, `slider`, `label`, `textInput`, `stepper`, `segmentedControl`, `colorPicker`, `image`, `gauge`, `sparkline`, `progressRing`, `map`, `picker`, `datePicker`, `graph`, `chat`, `list`, `statusLight`, `logConsole`, `divider`, `spacer`, `webView`, `joystick`, `qrCode`, `carousel`, `flipCard`, `accordion`, `cardList`, `camera`, `chart`, `pieChart`, `heatmap`, `radar`, `boxPlot`, `gantt`, `sankey`, `treemap`, `chord`, `sortboard`, `compass`, `pinboard`, `canvas`, `symbol`, `statTile`, `keyValue`, `airplay`, `video`, `model3d`, `touchpad`, `arPosition` |
| `id` | string | Unique identifier. Used for value storage, sync targeting, and visibility references. Any non-empty string unique among the layout's controls and groups; see [[layout-config#Identity]] |
| `position` | [row, col] | Zero-indexed grid cell placement |

## Optional Fields

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `span` | [rowSpan, colSpan] | `[1, 1]` | Grid cells occupied. `colSpan` sets width; in a 2-D grid `rowSpan` sets height (`rowSpan × rowHeight`). Make a control bigger by spanning more cells. See [[grid-dimensions]]. |
| `landscape` | `{position, span}` or `{hidden: true}` | — | Where this control sits when an iPhone is on its side; ignored in portrait. Also writable in the document's `placements` section. See [[grid-dimensions#Landscape and iPad]] |
| `regular` | `{position, span}` or `{hidden: true}` | — | Where this control sits on an iPad-width page. See [[grid-dimensions#Landscape and iPad]] |
| `min` | number | — | The bottom of a numeric control's range (see its own page). On **any** control `min` and `max` also set its [[glance]] range: a gauge, ring or bar tile's scale and the step of the Control Center buttons derived from it; with them even a text-ish control reads as a number there |
| `max` | number | — | The top of that range; see `min` |
| `step` | number | — | A numeric control's step (see its own page). On **any** control it also sets the decimals its [[glance]] tile shows (as many as the step has: 0.1 shows one) |
| `valueMap` | object | — | Value to the text shown for it. Controls that list it map their own display; on **any** control it also maps the text of its [[glance]] tile, and a picker's or segmented control's big sheet labels its options with it |
| `controlHeight` | number | — | **Override** the grid-derived height with an exact point value. Rarely needed: in a 2-D grid the cell (`rowSpan × rowHeight`) is the height, and in a `flow` grid shaped controls auto-size to their aspect. Use it to pin a height the grid wouldn't otherwise give. See [[grid-dimensions]]. |
| `name` | string | — | Readable name the editor shows for this control (e.g. `"Water level"`). Never used for identity or on the wire; omit it and the editor shows `label`, then the type |
| `label` | string | — | Display label for the control |
| `defaultValue` | bool/number/string, or a seed | — | Initial value before sync. Buffer and dataset controls also take a JSON seed; see [[#defaultValue per type]] |
| `action` | [[actions\|ActionDefinition]] | — | Command fired on interaction |
| `navigate` | string or `{"to": string}` | — | Where a tap goes after `action` fires: `"tab:<id\|title\|#index>"`. **Buttons only** for now; toggles, sliders and other types ignore it. Unknown targets are a no-op. See [[navigation]] |
| `sync` | [[sync\|SyncDefinition]][] | — | Live state listeners |
| `visible` | [[visibility\|VisibilityCondition]] | — | Show/hide condition |
| `enabled` | [[visibility\|VisibilityCondition]] | — | Enable/disable condition: false dims the control and ignores touches |
| `role` | `"submit"` | — | On a [[button]] inside a [[form]] group: pressing it submits the form |
| `field` | string | the `id` | Inside a [[form]] group: the draft field this input writes |
| `haptic` | string | varies by type | Haptic feedback profile. See [[haptics]] |
| `confirm` | bool | `false` | "Show confirmation": after each of this control's local writes, a 3-second pill naming the change, with Undo. See [[actions#Confirmation and Undo]] |
| `animation` | string or object | varies by type | Animation override. See [[animations]] |
| `longPressAction` | [[actions\|ActionDefinition]] | — | Action fired on long-press |
| `longPressGroup` | [[long-press\|GroupDefinition]] | — | Sub-group popup on long-press |
| `theme` | object | — | Per-control theme overrides (see below) |
| `extensions` | object | — | Tool data keyed by reverse-DNS name; preserved, never interpreted, 64 KB cap. See [[document-contract#Extensions]] |
| `fallback` | object | — | The control an older app shows instead when it doesn't know this `type` (a control object, or a `group`; may chain up to 4 hops). It takes this control's `id`, `position` and `span`; ignored by an app that knows the type. See [[layout-config#Requires and fallback]] |

## Style Fields (shared)

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `icon` | string | — | SF Symbol name |
| `tint` | string | `"#667eea"` | Hex color for accents |
| `style` | string | varies | Style variant (per control type) |
| `hideLabel` | bool | `false` | Suppress the label |
| `emptyText` | string | `"No <label> yet"` | list/table: line shown when there are no rows |
| `hideValue` | bool | `false` | Hide the numeric readout (e.g. a ring/gauge's center value) so the control becomes a pure compact visual that scales to fill its cell. Also hides slider and stepper readouts while preserving interaction and accessibility |
| `hideBackground` | bool | `false` | Remove the glass card behind the control — it floats on the page and fills its cell. Pairs with `hideValue` for a minimal glyph |
| `backgroundColor` | string | — | Card fill colour, `#RRGGBB` or `#RRGGBBAA`. Absent = the theme surface |
| `backgroundOpacity` | number | `1` | Card fill opacity, 0–1 (multiplies any alpha in `backgroundColor`) |
| `backgroundMaterial` | string | — | `glass` (translucent material under the fill) or `solid`. Absent = the theme surface |
| `backgroundPadding` | number | `8` | Card inner padding in points, 0–32. Absent = the theme `controlPadding` |
| `backgroundCornerRadius` | number | `12` | Card corner radius in points, 0–40. Absent = the theme `cornerRadius` |
| `backgroundBorderWidth` | number | `1` | Card border width in points, 0–8 (0 = none). Absent = the theme `borderWidth` |
| `backgroundBorderColor` | string | — | Card border colour, `#RRGGBB` or `#RRGGBBAA`. Absent = the theme border |
| `backgroundShadow` | number | `0` | Card drop-shadow blur radius (elevation) in points, 0–24 |
| `backgroundShadowOpacity` | number | `0.3` | Card drop-shadow opacity, 0–1 (shadow needs `backgroundShadow` > 0; off when `hideBackground`) |
| `formatValue` | string | — | Number formatter for displayed values (see below) |
| `lineCap` | string | `"round"` | Cross-control attribute (aif-wakfb.8): `"round"` or `"butt"` ends on a ring or dial arc (progressRing, gauge) |
| `lineWidth` | number | auto | Cross-control attribute (aif-wakfb.8): trend-line stroke in points, 0.5–12 (sparkline auto-scales, statTile 2; chart takes the same name in `chartConfig`) |
| `glow` | number | `0.3` | statusLight: halo strength behind the light, 0–1 |
| `valueSize` | number | `34` | statTile: point size of the big number, 14–80 |
| `barCornerRadius` | number | `4` | progressRing: corner rounding of the linear bar, 0–30 pt. A cross-control attribute: chart, gantt and boxPlot take the same name in their config (defaults 3, 5, 3), and treemap, heatmap and sankey take `cellCornerRadius` the same way. Catalogue row 4 in docs/superpowers/specs/2026-10-27-cross-control-attributes.md |
| `glowRadius` | number | `0` | Soft glow behind the control's data mark (arc, ring, line, bars, slices, glyph, text) in the mark's own colours, 0–30 pt. A cross-control attribute: the same name, range, unit and default wherever a control lists it (gauge, progressRing, sparkline, statTile, chart, radar, pieChart, symbol, label; graph's node glow is `graphConfig.glowRadius`, default 6). The catalogue is docs/superpowers/specs/2026-10-27-cross-control-attributes.md |
| `lineCap` | enum | `round` | End shape of the control's stroked marks: `round`, `butt` or `square`. A cross-control attribute: the same name, values and default wherever a control lists it (gauge track, arc and segments; progressRing ring and linear bar; sparkline; statTile curve; chart lines; radar outline corners). The catalogue is docs/superpowers/specs/2026-10-27-cross-control-attributes.md |

**Edit hint — the Background chip.** `backgroundColor` carries `edit: background`: every control's edit pose shows one Background chip whose pop-out holds the on/off switch (`hideBackground`), colour swatches and a custom colour, an opacity slider (0–100 %) and Glass | Solid. A control's own doc need not repeat it; the pose adds the chip to every control. Groups keep only `hideBackground`.

**Edit hint — the Binding button.** `sync` carries `edit: data`: every control's edit pose shows a quiet Binding button beside its title. It opens the binding view: where the value comes from (the first listener) with the last value received, and what using the control sends (its `action`, which keeps `edit: action` for the inspector). The fields it edits up front are the ones [[sync]] and [[actions]] mark `edit: data`; My Data sources, slices, the free-layout limit and the data flow sit behind its More.

**Hold petals under the Background chip.** Press and hold the chip: padding, corner radius, border width and shadow fan out as `scrub` petals (`depth: hold`, `under: backgroundColor`, `unit: pt`). Their dials snap to 0, the theme default (padding 8, corner 12, border 1) and 4, 8, 12, 16, 20, 24 pt. `backgroundBorderColor` stays at AI depth. The card chrome (`controlSurface`) draws all five once for every control; absent fields reproduce the theme look exactly.

**One card surface (aif-8whty.5).** Every control's card is drawn by the same chrome from the same geometry (`CardTokens`: the control's `background*` fields, then its doc's `card:` default, then the theme), so the Background chip's padding, corners, border and shadow work on all of them and show the same five petals everywhere. A control's theme `cornerRadius`, `borderWidth`, `borderColor`, `controlPadding`, `cardPadding` and `surfacePrimary` are other names for those homes (shared-fields.md's Background `aliases:`), never petals of their own. A control whose card differs says so in its doc, in one line of JSON:

```
card: {"draws": "each", "padding": 10, "says": "There is no outer card: the search box and every row are cards.", "since": "next"}
```

- `draws`: `card` (one card behind the control, the default), `face` (the control's face is its card; its fill stays the style's: button), `each` (every panel or item is a card and there is no outer one: accordion, carousel, flip-card, cardList) or `when-set` (flat until a Background field is set, then the standard card: label, divider, spacer).
- `padding`: the card's inner spacing, in points, when the control sets none (chat 0, cardList 10); absent, the theme's.
- `says`: one sentence on how this control's card differs (a toggle's button styles light the card while on). Required.

No other control may draw a card of its own: `ControlSurfaceTests` renders each one and fails when a Background field changes nothing.

## Value Types

Controls store their value as one of three types:

| Type | JSON | Used by |
|------|------|---------|
| Boolean | `true`/`false` | toggle |
| Number | `42`, `3.14` | slider, stepper, gauge, progressRing, sparkline |
| String | `"text"` | label, textInput, segmentedControl, picker, datePicker, colorPicker, image, map, camera (last scanned value) |

Write them as JSON (`true`, `42`, `"text"`). The app also reads a number or a bool written as
text (`"42"`, `"true"`), which is how many hubs send them, but a layout writes the JSON form.

### defaultValue per type

`defaultValue` is what a control shows before its first sync, in the shape that sync
would deliver:

| Control | `defaultValue` |
|---------|----------------|
| scalar controls (toggle, slider, stepper, gauge, progressRing, label, picker, …) | a bool, number or string |
| sparkline | a number (a flat line at that value until data arrives), or an **array of numbers** that seeds the series (`[41, 40, 39]`; trimmed to `sparklinePoints`; the readout shows the last point) |
| list | an **array of row objects**, the rows shown until the first sync |
| logConsole | an **array of lines** (strings or `{text, level}` objects) |
| chart, pieChart, heatmap, radar, boxPlot, gantt, sankey, treemap, chord, graph, cardList, sortboard, pinboard, canvas, map, model3d, touchpad | the control's dataset, as JSON (`{"series": […]}`) or as that JSON encoded in a string |
| keyValue | the table: an object (`{"cpu": 41, "temp": 52.5}`) or an array of `{key, value}` pairs, as its sync delivers |

**Which form to write.** A seed or dataset loads in two forms: a string holding the JSON
(`"defaultValue": "[41, 40, 39]"`), which every release of the app reads, or the plain JSON
(`"defaultValue": [41, 40, 39]`), which the app reads from 2.0; 1.2.5 and earlier refuse it and
the layout does not load there. Write the string form when a layout may meet an older app;
carterkit and carter-mcp accept both.

A seed may be at most 4 KB once encoded (the string cap). Saving keeps it exactly as
written: an array stays an array, a string stays a string. A seed on any other control, or
a seed of the wrong shape (a sparkline array with no numbers), is dropped with a
"Repaired on load" note: one control's `defaultValue` never stops a layout loading.

## Value Formatters

`formatValue` sets how a control writes its numbers. Every control whose doc lists a `formatValue` field reads it.

| Format | Example input | Output |
|--------|---------------|--------|
| `percent` | `50.8` | `50.8%` — printed as-is with one decimal and a `%`; **not** multiplied by 100, so a 0–1 fraction `0.5` reads `0.5%`: scale to 0–100 first (a [[derive]] `mul` by 100). A progressRing without `formatValue` is the exception: it multiplies its own 0–1 fill by 100 and then applies `percent` |
| `decimal` | `3.14159` | `3.1`: whole numbers stay whole (`72`), others get one decimal, or the `step`'s decimals; the same as no `formatValue` |
| `number` | `3.14159` | `3.1`: another name for `decimal`, the automatic format; the editor writes it on a list column it binds to a store |
| `decimal:N` | `3.14159` | `decimal:2` → `3.14`; N clamps to 0–12 |
| `suffix:X` | `63.5` | `suffix:°C` → `63.5°C` |
| `prefix:X` | `-160` | `prefix:$` → `-$160`: the sign comes before the unit |
| `bytes` | `1048576` | `1.00 MB` |
| `bytesKB` | `873740` | source is **KB** → `853.26 MB` |
| `bps` | `1500000` | `1.50 Mbps` |
| `duration` | `3725` | `1h 2m` |
| `time` | `125` | `2:05` |
| `relative` | `"2026-09-22T08:15:00Z"` / epoch | `4 days ago`, `In 2 hours` (label + widget slots; a date, not a number) |
| `relative:day` | `"2026-09-25"` | `Yesterday` — whole local calendar days; no date → `placeholder` (`Never`) |
| `date` | `"2026-09-25"` | `Sep 25, 2026` — the date itself (label); no date → `placeholder` |
| `date:time` | `"2026-09-25T14:03:00Z"` | `Sep 25, 2026 at 2:03 PM` (label) |
| `none` | `42` | nothing: the number is hidden, and the rest of the control still draws |

Numeric readouts preserve positive step precision (for example, `step: 0.01` shows `0.12`, and `step: 0.25` shows `0.25`). Precision is capped at 12 decimal places. Non-finite values display `—`; `none` still hides them. Negative time and duration values use one leading minus sign. Times outside the integer range display seconds in scientific notation instead of failing conversion.

## Per-Control Theme Overrides

The `theme` object overrides theme values for a single control. It accepts the same keys as the layout [[theming|theme]] block, plus per-type keys for the control's family:

```json
{
  "type": "toggle",
  "id": "wifi",
  "label": "Wi-Fi",
  "theme": {
    "accentColor": "#34C759",
    "cornerRadius": 20,
    "fontDesign": "rounded",
    "trackActiveColor": "#34C759",
    "knobColor": "#FFFFFF"
  }
}
```

Common override keys: `accentColor`, `foregroundColor`, `secondaryColor`, `surfacePrimary`, `borderColor`, `borderWidth`, `cornerRadius`, `controlPadding`, `fontFamily`, `fontDesign`, `labelFontSize`, `valueFontSize`. Toggle/slider/progress controls also accept `trackColor`, `trackActiveColor`, `thumbColor`, `knobColor`, etc. See each control's **Theme Overrides** table for its specific keys, and [[theming]] for the full system.

## Shared field definitions (doc frontmatter)

A field that many control docs describe the same way (the theme keys above, the Undo pill's `confirm`) is
defined once, in `ControlDocs/shared-fields.md`. A doc's `fields:` or `themeFields:` entry then reads
`- use: <name>`, with optional `default`, `min`, `max`, `step`, `summary`, `does` and version-pin (`since`, `changes`,
`deprecated`, `removed`, `alias`) overrides under it, and every
parser expands it to the full field when it loads. A `summary` override replaces the shared summary for that
control only; one equal to the shared value is a lint error. `scripts/migrate-shared-fields.py` lists the copies that
still differ from their shared entry.

## Number fields: the scrub feel (doc frontmatter)

Every `type: number` field the editor offers is a live haptic scrub (petal dial, scrub capsule, rows cell,
on-control ruler): a selection tick per step, a firmer bump at the span's hard ends, at the default and at 0, the
control updating while the finger drags. Typing stays available (tap the value). The doc sets the feel:

- `step: 0.5`: the coarseness, the value per tick.
- `min:` / `max:`: the real bounds. A hard end clamps.
- `soft: [low, high]`: for a field without hard bounds, the span the ruler starts out covering. It is not a clamp:
  the ruler extends as the finger pushes past a soft end. (`bounds: none` still says the field has no honest range;
  it now means "soft", not "typed box".)
- `editorNone: <reason>`: the only escape, for a number that genuinely cannot scrub.

A field that writes none of these gets sane ones derived in code (`FieldDef.scrubSpec`): `type: int` steps by 1; a
default `d` gives a span from 0 (or `-4|d|` for a negative default) to `max(10, 4d)` (`max(60, 4d)` for a `unit: s`
duration); the step is a hundredth of the span snapped to 1, 2, 5 x 10^n, or 1 for a whole default on a span of 20 or
more. `AttrEditorTests` fails any number field that resolves to no step and span.

## Colour slots (doc frontmatter)

A control doc lists the colours its renderer draws as `colorSlots` (aif-5g98i.1, [[theming]] "Colour roles"). Each
entry names the slot (the key a layout writes under the control's `colors`), its `default` and, when an existing key
already set that colour, `alias`: that key (`tint`, `theme.trackColor`). A list default makes a series slot.

```yaml
colorSlots:
  - slot: arc
    default: primary
    alias: tint
    since: next
    does: Colours the filled part of the arc.
  - slot: track
    default: neutral@0.12
    since: next
  - slot: series
    default: [primary, "#34C759", "#FF9500"]
    since: next
```

A default is a role, a role or theme colour key at an opacity (`neutral@0.12`), a `$name` or a colour. Pick the default
that draws exactly what the control drew before, so declaring slots changes nothing on screen. Each slot is a
capability id, `<type>.colors.<slot>`, pinned like a field.

## States (doc frontmatter)

A control doc lists the states its control can be in besides showing its value as `states` (aif-2hguq.3). Each entry
says what puts the control there (`by`), what it means (`says`) and, when the control draws a message, that text word
for word (`shows`). A check finds every `shows` in the app's code, so a renamed message fails until the doc follows.

```yaml
states:
  - state: denied
    by: {"phase": "denied"}
    says: The app may not use the camera, so the control says so with an Open Settings button; where Screen Time or a profile forbids the camera it says Camera access is restricted on this device, with no button.
    shows: Camera access is off. Enable it in Settings to scan.
  - state: noModel
    by: {"set": {"model": ""}}
    says: No model file is set, so the control shows a cube and says so.
    shows: No model
```

`by` holds exactly one of these:

| `by` | Puts it there | Example |
|---|---|---|
| `value` | a value the control receives | `{"value": ""}` |
| `set` | the control's own settings | `{"set": {"model": ""}}` |
| `liveness` | how fresh the value is: `never`, `fresh`, `stale` | `{"liveness": "stale"}` |
| `status` | the value's status: `loading`, `permissionRequired`, `permissionDenied`, `error`, `unavailable`; `detail` names the sensor for a permission, else the message | `{"status": "unavailable", "detail": "This device has no compass."}` |
| `phase` | something only the control itself reaches (the camera running, a video connecting) | `{"phase": "live"}` |

Three states belong to every control and are never listed in a doc: **empty** (no value yet, the control draws its
placeholder), **stale** (the last value is old, the control dims it and says when it came) and **blocked** (the control
can't get values, it says why and offers Retry). They are written once, in `controldocs.schema.json`
(`x-universalStates`).

## Where a value comes from, and its shape (doc frontmatter: io)

A `receives:` fact's `from` lists where the control can get that value: `hub`, `mqtt`, `http`, `sensor`, `store` (My
Data), `derive` (computed from other controls), `player` (a reading of the layout's [[audio]] player, such as the song
title) and `default` (the control's starting value). Each one is a sync method (`hub` is `meshsocket`, `store` is
`local`); `controldocs.schema.json` lists them with the sync keys that pick one value (`$defs/ioSource`).

A `shape` is the value written with words for its parts: `{"label": "text", "value": "number?"}`. The words are `text`,
`number`, `hex` (a colour code), `color` (a colour code or a theme colour such as `accent`), `symbol`, `id`, `itemId`,
`node` (a node's name or its place in the list), `true`, `date` and `any value`. Also:

- `?` marks a part the value may leave out. It goes on the word (`"text?"`), or on the key when the part is a list or
  an object (`"paths?": [...]`).
- `a|b|c` is one of those words exactly; `date or number` is either; `number 0 to 1` is a number in that range;
  `=chat_response` is exactly that text; `[lat, lng]` is a map coordinate and `[[lat, lng]]` a list of them.
- A list that names one of the shape's own keys holds more of the same (`"children?": ["items"]`).
- The key `any key` stands for keys the value chooses (`{"any key": "any value"}`).

Each doc's `sample` and `example` hold every part their shape doesn't mark with `?`.

## Version pins (doc frontmatter)

Each pin sits at the smallest level that changed: a whole doc, one field (nested and theme fields too), or
one enum value. You pin additions only; everything a doc had before is covered by its `baseline`.

- `baseline:` the version the unpinned parts of the doc are at least as old as. A doc without one is
  `2.0`, the release pins start from, so no doc writes `baseline: "2.0"`.
- `since: next` on anything you add. The release step replaces `next` with the version it ships.
- `changes: [{in: next, note: "Holding now repeats"}]` when an existing key behaves differently.
- `deprecated: next` when a key or value is on its way out. Add `removed:` in the version it stops working,
  and `alias: <name>` for the live field or value it now maps to.

A version is `next` or a marketing version in quotes (`"2.1"`), so YAML tools do not read it as a number.

```yaml
fields:
  - name: pressEffect
    type: enum
    since: next
    values: [scale, glow]
  - name: style
    type: enum
    changes: [{in: next, note: "tinted follows the theme accent"}]
    values:
      - filled
      - { value: pill, since: next }
      - { value: outline, deprecated: next, alias: outlined }
      - outlined
```

`values` takes plain items, `{ value, since, changes, deprecated, removed, alias }` objects, or both, written
inline (`values: [filled, { value: pill, since: next }]`) or as the block list above. Both parsers give the
plain value list plus each pinned value's pins (`FieldDef.valuePins`, carterkit `valueMeta`), and nothing
filters on them yet. `ControlDocs/controldocs.schema.json` is the spec for every key a doc may write.
`ControlDocVersionTests` and carterkit's `test_controldocs_versions.py` check every doc against it, so a
mistyped key or a malformed version fails the build.

`ControlDocs/capabilities.json` is the last release's capability manifest: one id per doc (`control.button`,
`doc.sync`), field (`button.style`, `chart.chartConfig.xAxis`, `button.theme.accent`) and enum value
(`button.style.pill`), each with its `since` and pins. `scripts/gen-capabilities.py` writes it, and the
release step runs `scripts/gen-capabilities.py --stamp <version>` to turn every `next` into the version it
ships. Between releases `CapabilityManifestTests` (and `--check`) fail on an id the manifest does not hold
unless it says `since: next`, and on a released id that vanished or changed its `since`: keep a retired
field with `deprecated:` / `removed:` and `alias:`. The doc view's "Version history" is rendered from the
pins (`ControlDocCapabilities.versionHistory`, the script's `render_version_history`), never written by hand.

## Look card formats and presets (doc frontmatter)

A control doc may declare two optional one-line JSON lists that the editor's
**Look** card turns into chips. Neither is a layout field: they are named sets of
ordinary field writes.

- `lookFormats`: how the value shows (Text: Plain / Number / Last time / Date;
  Dial: Dial / Ring / Bar).
- `lookPresets`: 2 to 4 named looks ("Headline", "Big number", "Quiet").

Each item is `{"id", "name", "symbol", "set"}`: `symbol` is an SF Symbol name (never
an emoji), `set` maps field names to the values the chip writes, and `null` removes
the field (back to the doc default). A `set` may change `type` between
interchangeable controls (Dial's **Bar** turns a gauge into a `progressRing` bar).
A chip shows as chosen when the control already carries every value in its `set`.

## Examples

### A placed control with a name
Puts a toggle in the second column of the first row and gives it an editor name.
```json
{
  "type": "toggle",
  "id": "lamp",
  "name": "Desk lamp",
  "label": "Lamp",
  "position": [0, 1],
  "span": [1, 2]
}
```

### A floating control with no card
Removes the glass card so the control sits straight on the page, with its own spot when the phone is on its side.
```json
{
  "type": "symbol",
  "id": "status-icon",
  "position": [0, 0],
  "span": [2, 2],
  "hideBackground": true,
  "landscape": { "position": [0, 0], "span": [1, 1] }
}
```

### A custom card
Gives the card a solid navy fill, a larger corner radius, a thin border and a soft shadow.
```json
{
  "type": "gauge",
  "id": "cpu",
  "label": "CPU",
  "position": [0, 0],
  "span": [2, 2],
  "backgroundColor": "#14213D",
  "backgroundMaterial": "solid",
  "backgroundCornerRadius": 24,
  "backgroundBorderWidth": 1,
  "backgroundBorderColor": "#FFFFFF33",
  "backgroundShadow": 12,
  "backgroundShadowOpacity": 0.4
}
```

## Related
- [[grid-dimensions]] — how `position` / `span` map to size; grid modes
- [[group-def]] — containers for controls
- [[layout-config]] — the top-level structure
- [[layout-config#Requires and fallback]] — `fallback` and `requires` for older apps
- [[theming]] — Theme system & live theme builder
- [[appearance]] — App shell appearance (color scheme, header, background)
- [[actions]] — How `action` and `longPressAction` work
- [[navigation]] — How `navigate` switches tabs
- [[sync]] — How `sync` delivers live values
- [[visibility]] — How `visible` and `enabled` work
- [[haptics]] — Haptic profile names
- [[animations]] — Animation profile names and overrides
