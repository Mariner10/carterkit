---
type: theme-pack
label: Nordic Aurora
icon: sparkles
category: style
vibe: polar night, aurora green, frosted glass, soft
accent: #5CFFC1
colorScheme: dark
lightDarkNotes: Pinned to dark; theme.dark carries the scheme-sensitive colours.
whenToUse: Ambient home scenes, weather and lighting, evening dashboards
specimen: layout-library/playbook/themes/nordic-aurora.specimen.json
themeFile: layout-library/playbook/themes/nordic-aurora.theme.json
tokens: {"accentColor":"#5CFFC1","cornerRadius":18,"fontDesign":"rounded","borderWidth":1,"controlPadding":10,"cardPadding":12,"blurEnabled":true,"tabBarTint":"#5CFFC1","dark":{"pageBackground":"#0B2233","pageBackgroundGradient":["#050B14","#0B2233","#0E3B3A"],"surfacePrimary":"#FFFFFF14","surfaceSecondary":"#FFFFFF0A","borderColor":"#FFFFFF1F","foregroundColor":"#E6FFF5","secondaryColor":"#E6FFF599","tertiaryColor":"#E6FFF54D"},"toggle":{"trackColor":"#FFFFFF2E","trackActiveColor":"#5CFFC1","knobColor":"#E6FFF5","knobActiveColor":"#E6FFF5"},"slider":{"trackColor":"#FFFFFF1F","trackActiveColor":"#5CFFC1","thumbColor":"#E6FFF5"},"segmented":{"trackColor":"#FFFFFF12","selectedColor":"#5CFFC1","textColor":"#E6FFF599","selectedTextColor":"#04121A"},"stepper":{"buttonColor":"#5CFFC126","iconColor":"#5CFFC1"}}
appearance: {"colorScheme":"dark"}
---

# Nordic Aurora

A polar night over a fjord cabin: three dark stops of sky, frosted cards of glass at 8%, and one aurora-green accent with violet and magenta as the second and third curtains of light.

**When to use:** Ambient home scenes, weather and lighting, evening dashboards.

**Light and dark:** Pinned to dark; theme.dark carries the scheme-sensitive colours.

**Where its colours show:** the accent `#5CFFC1` on switches, sliders, steppers, buttons, gauge arcs and the first chart series; the page in `pageBackgroundGradient` (`#050B14`, `#0B2233`, `#0E3B3A`); every card's fill in `surfacePrimary` (`#FFFFFF14`) with a `#FFFFFF1F` edge; values and titles in `foregroundColor` (`#E6FFF5`), labels in `secondaryColor`; its own knobs and tracks for `toggle`, `slider`, `stepper`, `segmented`; the selected tab icon in `tabBarTint` (`#5CFFC1`). See the layout guide's `colour-map` page for every key.

Apply it by copying the `tokens` object into the layout `theme` (see [[theming]]) and the `appearance` object into the layout `appearance`. Rules that still apply to it are in [[style-rules]]. Themes need Connect+ Pro on the phone; without it the default glass look is drawn.
