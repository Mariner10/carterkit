---
id: first-dial
kind: quickstart
level: beginner
audience: app
title: Build your first layout
time: 5
builds: A dial you set and try, named and saved to your library.
prerequisites: []
since: "2.2"
uses:
  controls: [control.gauge]
  fields: [gauge.min, gauge.max, gauge.label]
  docs: []
  carterkit: []
  profiles: [first-look]
result: first-dial.layout.json
starterKit: null
next: [first-layout]
steps:
  - id: studio
    goal: Open Studio
    where: [canvas]
    getThere: none
    here: "Your layout's name at the top opens a pane of all your layouts. Pulled to full size, it shows Studio, where new layouts begin."
    do:
      app: Tap the **layout name** at the top, then **Expand**, then **Studio**.
      target: header.title
      points: {"layout name": header.title, Expand: pane.expand, Studio: pane.actions.studio}
    check: Studio opens with a few ways to start.
    expect: {signal: studio.open}
    profile: {canvas: []}
  - id: new
    goal: Start a new layout
    where: [studio]
    getThere: {canvas: {app: "Tap the **layout name** at the top, then **Expand**, then **Studio**.", points: {"layout name": header.title, Expand: pane.expand, Studio: pane.actions.studio}}, editor: {app: "Tap **Done** to leave the editor.", points: {Done: editor.save}}}
    here: "Studio is the workshop: Create makes a layout, Claude builds one with you, Connect links tools on your computer."
    do:
      app: Tap **Create**.
      target: studio.create
      points: {Create: studio.create}
    check: Studio shows the ways to make a layout, a blank one first.
    expect: {signal: studio.create}
    profile: {canvas: []}
  - id: name
    goal: Name the empty page
    where: [studio]
    getThere: {canvas: {app: "Tap the **layout name** at the top, then **Expand**, then **Studio**, and start a new layout there.", points: {"layout name": header.title, Expand: pane.expand, Studio: pane.actions.studio}}, editor: {app: "Tap **Done** to leave the editor.", points: {Done: editor.save}}}
    here: "This new layout is only for this tutorial: it is empty, so the dial is the one thing on it."
    do:
      app: Tap **New Layout** (it is under Create), type a name, then tap Create.
      target: studio.new
      points: {"New Layout": studio.new}
    check: The editor opens on an empty page.
    expect: {signal: editor.created}
    profile: {canvas: []}
  - id: place
    goal: Place a dial
    where: [editor, pose]
    getThere: {landing: {app: "Tap **Start blank**.", points: {"Start blank": landing.startBlank}}, canvas: {app: "Tap the **layout name** at the top, then **Expand**, then **Studio**, and make a new layout there.", here: "You are in a layout that already exists. The tutorial wants an empty one of its own.", points: {"layout name": header.title, Expand: pane.expand, Studio: pane.actions.studio}}, studio: {app: "Tap **Create**, then **New Layout**, and name it.", here: "This is Studio, where new layouts begin.", points: {Create: studio.create, "New Layout": studio.new}}}
    do:
      app: Tap **Add** and choose **Dial**.
      target: editor.add
      points: {Add: editor.add, Dial: editor.addChoice.gauge}
    already: {fact: controlCount, id: gauge, match: {gte: 1}}
    as: dial
    check: A dial titled Dial sits on the page, marked 0 to 100.
    expect: {signal: editor.add, target: gauge}
    profile: {add: [gauge], canvas: [place, resize]}
  - id: range
    goal: Set its range
    do:
      app: Tap **Range** and set Highest value to **10**.
      target: editor.chip.control
    check: The dial is marked 0 to 10.
    expect: {signal: editor.change, target: max, match: {is: 10}}
    profile: {chips: [control], petals: 0}
  - id: try
    goal: Try it
    where: [editor, pose]
    getThere: {canvas: {app: "Tap **Menu**, then **Edit Layout**.", points: {Menu: header.settings, "Edit Layout": menu.row.editLayout}}, studio: {app: "Tap **Done** to close Studio, then tap **Menu** and **Edit Layout**.", points: {Done: studio.done, Menu: header.settings, "Edit Layout": menu.row.editLayout}}}
    do:
      app: Tap **More** (⋯) beside the dial's chips and choose **Try it** to run the page with test data.
      target: editor.pose.more
      points: {More: editor.pose.more, "Try it": editor.pose.more.tryIt}
    check: A banner above the page reads Trying it out, and the dial is still marked 0 to 10.
    expect: {signal: editor.try}
    profile: {canvas: []}
  - id: keep
    goal: Name it and keep it
    do:
      app: Tap **Done** on the banner. Select the dial, tap **Text** and call it **My dial**, then tap **Done** at the top.
      target: editor.save
    check: Your layout is in your library, with a dial titled My dial.
    expect: {signal: editor.save}
    profile: first-look
---

# Build your first layout

Five minutes, one dial: place it, set its range, try it and keep it. Each step shows you only the part of the editor
it uses; tap **Full** at any time to see everything.

## Open Studio {#studio}

Your layout's name at the top opens a pane of all your layouts. **Expand** pulls it to full size, where Studio sits
under the list. Studio is where new layouts are made, by hand or with Claude's help.

## Start a new layout {#new}

**Create** holds the ways to make a layout: an empty page, a template, or one you saved. This tutorial uses an empty
page of its own so that the one thing it teaches is the only thing on screen.

## Name the empty page {#name}

**New Layout** asks for a name. Any name will do; you can rename it later. Its **Create** opens the editor on the empty
page.

## Place a dial {#place}

A [[control.gauge]] shows one number between a low and a high end. A new one starts at 0 to 100 with the title
Dial, so it looks right before you change anything.

## Set its range {#range}

The [[gauge.min]] and [[gauge.max]] are the dial's two ends. A value past an end pins the needle there, so pick
ends that fit what you show: 0 to 10 suits a level you set by hand.

## Try it {#try}

**Try it** runs your draft as if it were live without touching anything real. It uses test data only, and nothing
is saved or sent while you try. **Done** on its banner takes you back to editing.

## Name it and keep it {#keep}

> app: You can change a title, colour or background any time: select a control and its chips are right there.

The dial's title is its [[gauge.label]]. **Done** saves the layout to your library. To give the dial a value to
show and a slider that moves it, take [[tutorial:first-layout]] next.
