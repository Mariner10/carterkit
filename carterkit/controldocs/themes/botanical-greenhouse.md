---
type: theme-pack
label: Botanical Greenhouse
icon: leaf.fill
category: style
vibe: sage, milk glass, leaf green, daylight, calm
accent: #3E8E41
colorScheme: light
lightDarkNotes: Pinned to light with scheme-neutral values in the base theme. Sibling variants: botanical-greenhouse-night.
whenToUse: Plants, irrigation, climate and garden layouts viewed in daylight
specimen: layout-library/playbook/themes/botanical-greenhouse.specimen.json
themeFile: layout-library/playbook/themes/botanical-greenhouse.theme.json
variants: layout-library/playbook/themes/botanical-greenhouse-night.theme.json
tokens: {"accentColor":"#3E8E41","pageBackground":"#EEF3E8","pageBackgroundGradient":["#F1F5EC","#E3ECD9"],"surfacePrimary":"#FFFFFFCC","surfaceSecondary":"#F6F9F2","foregroundColor":"#1F2D1A","secondaryColor":"#1F2D1A99","tertiaryColor":"#1F2D1A4D","borderWidth":0,"borderColor":"#00000000","cornerRadius":16,"controlPadding":10,"cardPadding":12,"fontDesign":"rounded","blurEnabled":false,"toggle":{"trackColor":"#DDE6D3","trackActiveColor":"#3E8E41","knobColor":"#FFFFFF","knobActiveColor":"#FFFFFF"},"slider":{"trackColor":"#DDE6D3","trackActiveColor":"#3E8E41","thumbColor":"#FFFFFF"},"segmented":{"trackColor":"#DDE6D3","selectedColor":"#FFFFFF","textColor":"#1F2D1A99","selectedTextColor":"#2E6B31"},"stepper":{"buttonColor":"#3E8E4124","iconColor":"#2E6B31"}}
appearance: {"colorScheme":"light","statusBarStyle":"dark"}
---

# Botanical Greenhouse

A daylight glasshouse: a pale sage page that deepens toward the soil line, milk-glass cards at 80%, one leaf-green accent, a clay-amber second colour for soil and heat, and calendar heatmaps that turn watering history into a sheet of leaves.

**When to use:** Plants, irrigation, climate and garden layouts viewed in daylight.

**Light and dark:** Pinned to light with scheme-neutral values in the base theme. Sibling variants: botanical-greenhouse-night.

**Where its colours show:** the accent `#3E8E41` on switches, sliders, steppers, buttons, gauge arcs and the first chart series; the page in `pageBackgroundGradient` (`#F1F5EC`, `#E3ECD9`); every card's fill in `surfacePrimary` (`#FFFFFFCC`) with a `#00000000` edge; values and titles in `foregroundColor` (`#1F2D1A`), labels in `secondaryColor`; its own knobs and tracks for `toggle`, `slider`, `stepper`, `segmented`. See the layout guide's `colour-map` page for every key.

Apply it by copying the `tokens` object into the layout `theme` (see [[theming]]) and the `appearance` object into the layout `appearance`. Rules that still apply to it are in [[style-rules]]. Themes need Connect+ Pro on the phone; without it the default glass look is drawn.
