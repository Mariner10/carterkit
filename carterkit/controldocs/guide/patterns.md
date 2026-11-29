---
id: patterns
title: Patterns
answers: ["is there a worked layout for this", "which pattern fits my request", "where are the patterns", "what does a pattern teach"]
words: [pattern, purpose]
see: [start, groups, containers, beyond-the-app]
---
# Patterns

The worked layouts in `patterns/`, sorted by purpose. Each pattern is one need solved end to end (its parts, its
rules, a theme to start from and an example), the closest thing to a finished layout you can copy. When a request
matches a pattern's asks, start from it; when it teaches a technique, the linked build page explains why it works.

## In short

Find the purpose, pick the pattern whose asks sound like the request, read its rules, then build from its example and
the family pages. On the connector, `get_catalog('patterns:<what you want to build>')` returns the three closest.

## How it works

<!-- generated:patterns -->
### Watch a machine

- [[climate-dials]]: Climate dials with setpoints. Asks like: "temperature humidity and co2", "greenhouse monitor".
- [[ev-charge-live-activity]]: Charging session with remote start. Asks like: "ev charging live activity", "car charging on lock screen". Teaches [[beyond-the-app]].
- [[full-page-flow]]: One big control on a tab, in flow mode. Asks like: "full screen map", "one big list on a tab". Teaches [[grid-and-sizes]].
- [[group-cards]]: Group related controls into cards. Asks like: "group related controls", "card with a heading". Teaches [[groups]].
- [[home-screen-widget-readout]]: Home Screen widget readout. Asks like: "widget for room temperature", "home screen widget with live numbers". Teaches [[beyond-the-app]].
- [[live-power-draw]]: Live draw with today’s trend. Asks like: "energy dashboard", "power usage now".
- [[nested-groups]]: Groups inside groups. Asks like: "nested sections", "a card within a card". Teaches [[containers]].
- [[printer-job-live-activity]]: Long job on the Dynamic Island. Asks like: "3d printer progress on lock screen", "dynamic island for a long job". Teaches [[beyond-the-app]].
- [[single-gauge-readout]]: One big gauge with colour ranges. Asks like: "show one sensor reading", "soil moisture gauge".
- [[tabs-by-task]]: Split tabs by job. Asks like: "how many tabs", "organize into tabs". Teaches [[tabs-and-header]].
- [[vehicle-live-gauges]]: Instrument cluster. Asks like: "car dashboard", "engine gauges".

### Control a room

- [[ceiling-fan-remote]]: Fan remote with speed steps. Asks like: "ceiling fan remote", "fan speed low medium high".
- [[control-center-switches]]: Control Center and Action button switches. Asks like: "garage door from control center", "action button opens the door". Teaches [[beyond-the-app]].
- [[garage-door-remote]]: Door remote with a state light. Asks like: "garage door opener", "open and close a door remotely".
- [[pet-feeder]]: Pet feeder with portion slider. Asks like: "pet feeder", "feed the cat".
- [[pool-and-spa-panel]]: Pool and spa panel. Asks like: "pool and spa control", "water temperature and chemistry".
- [[thermostat-stepper]]: Thermostat with stepper setpoint. Asks like: "home thermostat", "raise or lower the temperature".

### Track a habit

- [[goal-ring-tracker]]: Daily goal ring with quick-log buttons. Asks like: "track water intake", "daily goal progress".
- [[session-timer]]: Session progress timer. Asks like: "pomodoro timer", "focus session".
- [[tally-counter]]: Tally counter. Asks like: "count things", "tally counter".
- [[workout-cockpit]]: Training cockpit. Asks like: "workout dashboard", "power cadence heart rate".

### Show a feed

- [[eta-countdown-live-activity]]: Delivery or trip countdown. Asks like: "delivery tracking live activity", "rideshare eta on the island". Teaches [[beyond-the-app]].
- [[live-event-console]]: Live event console. Asks like: "show a log", "live console output".
- [[storm-alert-board]]: Alert level on the lock screen. Asks like: "storm warning on lock screen", "status light for an alert level". Teaches [[beyond-the-app]].
- [[weather-now]]: Current conditions readout. Asks like: "weather dashboard", "current temperature and wind".

### Run a show

- [[dense-four-column-deck]]: Four-column control deck. Asks like: "button grid", "control deck". Teaches [[grid-and-sizes]].

### Talk to people

- [[doorbell-intercom]]: Doorbell with reply and unlock. Asks like: "doorbell and intercom", "who is at the door".

### Plan and keep records

- [[sleep-log-table]]: Nightly log table. Asks like: "sleep log", "history of nights".
- [[spending-log]]: Spending log: add, review, trend. Asks like: "log expenses", "budget tracker".
- [[split-tab-per-job]]: Sprint board: three tabs, one job each. Asks like: "when to split a tab", "too many controls on one screen". Teaches [[tabs-and-header]].
<!-- /generated:patterns -->

## Field depth

- Each pattern's file holds its intents, parts, rules, theme suggestion and a whole example layout.
- [[start]]: the router from a need to a control, for anything no pattern covers.
