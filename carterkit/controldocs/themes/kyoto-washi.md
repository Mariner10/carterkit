---
type: theme-pack
label: Kyoto Washi
icon: moon.stars.fill
category: style
vibe: washi paper, sumi ink, vermilion, borderless, quiet
accent: #2B2622
colorScheme: light
lightDarkNotes: Pinned to light with scheme-neutral values in the base theme. Sibling variants: sumi-night.
whenToUse: Meditation timers, tea and sleep routines, calm home scenes
specimen: layout-library/playbook/themes/kyoto-washi.specimen.json
themeFile: layout-library/playbook/themes/kyoto-washi.theme.json
variants: layout-library/playbook/themes/sumi-night.theme.json
tokens: {"accentColor":"#B7282E","pageBackground":"#F3EEE3","surfacePrimary":"#FFFFFFB3","foregroundColor":"#2B2622","secondaryColor":"#2B262299","tertiaryColor":"#2B26224D","borderWidth":0,"borderColor":"#00000000","cornerRadius":12,"controlPadding":10,"cardPadding":14,"fontDesign":"serif","labelFontSize":12,"blurEnabled":false,"toggle":{"trackColor":"#D6CCB8","trackActiveColor":"#2B2622","knobColor":"#FFFFFF"},"slider":{"trackColor":"#D6CCB8","trackActiveColor":"#2B2622","thumbColor":"#FFFFFF"},"segmented":{"trackColor":"#E9E2D3","selectedColor":"#FFFFFF","textColor":"#2B262299","selectedTextColor":"#B7282E"},"stepper":{"buttonColor":"#2B26220F","iconColor":"#2B2622"}}
appearance: {"colorScheme":"light","statusBarStyle":"dark"}
---

# Kyoto Washi

Rice paper, sumi ink and one hanko stamp. Kyoto Washi is a light, borderless, serif theme where almost everything is ink on paper and a single vermilion, #B7282E, marks the one thing that matters on each screen. It is built for rooms you want to stay quiet: meditation timers, tea and sleep routines, calm home scenes. Themes are a Pro feature; a free user sees the default look.

**When to use:** Meditation timers, tea and sleep routines, calm home scenes.

**Light and dark:** Pinned to light with scheme-neutral values in the base theme. Sibling variants: sumi-night.

**Where its colours show:** the accent `#B7282E` on switches, sliders, steppers, buttons, gauge arcs and the first chart series; the page in `pageBackground` (`#F3EEE3`); every card's fill in `surfacePrimary` (`#FFFFFFB3`) with a `#00000000` edge; values and titles in `foregroundColor` (`#2B2622`), labels in `secondaryColor`; its own knobs and tracks for `toggle`, `slider`, `stepper`, `segmented`. See the layout guide's `colour-map` page for every key.

Apply it by copying the `tokens` object into the layout `theme` (see [[theming]]) and the `appearance` object into the layout `appearance`. Rules that still apply to it are in [[style-rules]]. Themes need Connect+ Pro on the phone; without it the default glass look is drawn.
