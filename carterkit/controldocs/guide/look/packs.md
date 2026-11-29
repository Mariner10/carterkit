---
id: packs
title: Theme packs
answers: ["which theme packs are there", "which theme suits a dashboard", "what does each pack look like", "which pack for a dark room", "which pack is light"]
words: [theme pack, accent]
see: [themes, colour-map, house-rules]
---
# Theme packs

The 19 ready themes. Each is a whole theme (page, cards, text, accent, knobs and tracks) tuned together and checked
against the house rules. Start every layout from one (see [[themes]]).

## In short

Pick by the subject's feel, then by where the screen will be: a dark room wants a dark pack with a dim accent, a
kitchen in daylight a light one. Copy the pack's `tokens` into `theme` and its `appearance` into `appearance`.

## How it works

<!-- generated:packs -->
| Pack | Feel | Accent | Scheme | Use it for |
|---|---|---|---|---|
| [[arcade-vapor]] | synthwave, neon, arcade, playful | `#FF4ECD` | dark | Game scoreboards, streaming overlays and anything meant to feel like a cabinet at night |
| [[backstage-blue]] | blackout, stage, hooded blue light, OLED black | `#3D7BFF` | dark | Show calling, live-production prompt desks and any screen used in a dark room where light must not spill |
| [[bauhaus-primaries]] | Bauhaus, flat, primary colours, poster, square | `#D62828` | light | Print-like dashboards and design-led layouts that want flat cards, ink rules and exactly three colours |
| [[botanical-greenhouse]] | sage, milk glass, leaf green, daylight, calm | `#3E8E41` | light | Plants, irrigation, climate and garden layouts viewed in daylight |
| [[cellar-candlelight]] | candlelit, claret, brass, serif, smoke | `#C8A165` | dark | Wine cellars, humidor and pantry monitoring, slow evening dashboards |
| [[clinical-ward]] | clinical, hospital, high contrast, colour-blind safe | `#0077C8` | light | Health and care readouts read at arm length, where status must never rely on colour alone |
| [[darkroom-safelight]] | red only, safelight, monochrome, glyph status | `#FF2A1A` | dark | Photo workflows and night use where only red light is acceptable; status by glyph shape, not hue |
| [[foundry-ember]] | molten, ember, industrial, monospaced, heat ramp | `#FF8A1F` | dark | Kilns, furnaces, 3D printers and any temperature-led machine panel |
| [[glass-cockpit]] | avionics, flight display, monospaced, three hues | `#00D1FF` | dark | Telemetry and vehicle panels where cyan is now, magenta is commanded and amber is caution |
| [[grouped]] | Settings.app, iOS native, light, orange accent | `#FF6A00` | light | The house light pack: a layout that should feel shipped with iOS, counterpart to Midnight |
| [[kyoto-washi]] | washi paper, sumi ink, vermilion, borderless, quiet | `#2B2622` | light | Meditation timers, tea and sleep routines, calm home scenes |
| [[midnight]] | navy, glass, steel labels, iOS blue, house dark | `#0A84FF` | system | The house dark default and the reference every other pack is measured against |
| [[mission-control-69]] | Apollo era, amber console, backlit bezel, monospaced | `#F2A900` | dark | Release dashboards, ops consoles and status boards with a flight-director feel |
| [[nordic-aurora]] | polar night, aurora green, frosted glass, soft | `#5CFFC1` | dark | Ambient home scenes, weather and lighting, evening dashboards |
| [[paper-and-ink]] | paper, ink, serif, editorial, pinned light | `#1F3A93` | light | Reading-first layouts: notes, journals, finance summaries; has a rendered night sibling |
| [[racing-livery]] | Gulf livery, graphite, orange and powder blue, carbon | `#7EC8E3` | dark | Car, bike and sim telemetry; the large RPM readout in powder blue, action in orange; has a Paddock light variant |
| [[submarine-sonar]] | sonar, phosphor green, amber contact, instrument | `#00E5A0` | dark | Network scans, monitoring and sensor consoles; amber means a contact; has a daylight variant |
| [[swiss-rail-board]] | departure board, Helvetica, navy, square, one red | `#0B1E3F` | dark | Schedules, queues and delay boards where red is reserved for delay and the one action; has a daylight variant |
| [[terminal-phosphor]] | CRT, green phosphor, monospaced, true black, 2 pt corners | `#33FF66` | dark | Server closets, logs, shells and developer tools |
<!-- /generated:packs -->

### By purpose

- **Watch a machine:** a dark pack with one clear accent, so alarms in status colours stand out.
- **Control a room:** a calm pack in the room's light; light packs for daytime rooms.
- **Track a habit, plan and keep records:** light or paper-like packs; text first.
- **Run a show:** the darkest packs, so the screen doesn't light the room.
- **Play a game, play media:** the loud packs; the accent can be bold.

## Field depth

- Each pack's file (linked in the table) holds its tokens, its notes on light and dark, and when to use it.
- [[theming]]: what each token does.
