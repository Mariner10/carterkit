# Control docs to fix (working list, not a guide page)

One line per control doc that writing the guide found wrong: the doc, what is wrong, and the evidence. This list
becomes one small bead when the guide lands (control docs are bundled, so each fix needs the app's test run).

- `long-press.md`, "longPressGroup" example: the "All off" button sits at `position: [1, 0]` in a grid of 2 columns
  and 1 row, so it is off the grid (row 1 does not exist); it should be `[0, 1]`. Found writing guide/compose/containers.md.
- `graph.md`: an example says `nodeHighlightColor` "draws nothing" while the frontmatter's colour slots list
  `highlight`; which is right is unclear. Found writing guide/controls/charts.md.
- `accordion.md`, `carousel.md`, `flip-card.md`: examples put labelled inputs in panels whose grid rows are the
  default 56 pt; AUTHORING.md measured that those need 2 rows or `rowHeight` 76. Found writing guide/controls/layout.md.
- `toggle.md`: its "Button look" example teaches `"style": "button"`, which the samples' measurements say reads as
  broken (a small card with a tiny label and no visible on or off). Consider a warning beside it.
- `treemap.md`: its colour-slot summaries use the word "tiles" for the rectangles (the guide's vocabulary avoids it).
- `pulse.md` (and `group-def.md` §Pulse, ~line 532): examples use `spread` 0.12 and 0.3, above style rule
  `pulse-spread` (at most 0.1), and write `"color": "34C759"` without the `#` the field's default uses. Found writing
  guide/compose/motion.md.
- `docs/samples-draft/_studio/AUTHORING.md` (not a control doc): says keyValue takes its object only through
  `sampleValues` ("pending"); `control-def.md` says keyValue's `defaultValue` takes the object. One is stale.
- Examples that still teach labelled toggles, sliders and switches at one row (tests/test_controldocs_one_row.py
  ONE_ROW_TODAY): `control-def.md` (lamp), `group-def.md` (br-light, br-fan, br-dim, lamp-power, ms-on), `slider.md`
  (seek-slider), `sources.md` (fan, lamp). The eval's "with guide" layouts still put labelled toggles at one row (4
  of 16 findings); models read these docs for field depth and copy their spans.
