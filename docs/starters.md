# Starter kits, generated hubs and tutorials

Ready-made starting points beyond `carterkit new NAME`.

## Starter kits

Seven small, complete projects to start from: each is a `layout.json` (clean under
`carterkit check`), a `hub.py` that serves it, and a README saying what it shows and
what to change first. The data is placeholder (`Item 1`, `Thing 2`, `Option A`).

```bash
carterkit new --list                          # the kits, one line each
carterkit new cards --template paged-cards    # scaffold one
cd cards && python hub.py                     # QR once, then it is live on the phone
```

| Kit | What it shows |
|-----|---------------|
| `paged-cards` | A card list the hub pages 20 rows at a time (`@hub.pages`), searched on the hub; each card expands into a detail page (`itemTemplate.expand`) |
| `confirm-delete` | A Delete that asks first: the hub calls `hub.confirm(..., destructive=True)` and acts only on `'confirm'` |
| `live-dashboard` | A gauge and a sparkline fed by one broadcast (`hub.push`), plus a readout and a Reset command |
| `hub-form` | A form group whose Send submits the whole draft (`{{form}}`) to the hub, which checks it again and answers |
| `scaled-grid` | 1 x 5 cards with a 3 x 15 grid drawn at 1/3 (`grid.scale: "auto"`), that expand to full size on a hold, and a sheet the hub opens (`hub.open_sheet`) |
| `progress` | A task the app draws as a pill, a sheet and on the Island (`hub.progress`), with Cancel, a live log (`hub.log`) and a toast (`hub.toast`) |
| `remote` | Toggles and sliders that only ask; the hub applies its rules and sends its state back (`hub.push(..., force=True)`) |

`hub.py` loads its layout with `Layout.load("layout.json")` and keeps the behaviour in
`async def run(hub)`, the same contract as `hello.py`: pairing by QR (kept in
`.carterkit/session.json`), `secrets/hub.json` for Connect+, and every save of `hub.py`
or `layout.json` pushed to the phone. `carterkit run hub.py --prompt` adds a live prompt.

### Generate the hub side of any layout

`carterkit codegen layout.json -o hub.py` writes the same kind of `hub.py` for a layout of
your own (a phone export, one a connector built, a kit you changed), so `python hub.py`
pairs and serves it at once:

- one `@hub.on` handler per command the layout sends (control actions, row buttons in an
  `itemTemplate`, a form's submit), reading the payload fields and guarding `{{value}}` by
  the control's type and range;
- `@hub.pages` for every list with `paging`, serving placeholder rows (`Item 1`, `Example
  detail 1`) with exactly the fields its rows read as `{{item.<field>}}`, searched on the hub;
- `hub.confirm` before a command that deletes, removes or clears (a note instead where the
  action already has `confirm: "dialog"`: the app asked, asking twice is worse);
- the form's own rules (`form.fields`) checked again on the hub;
- an `open_<group>()` helper (`hub.open_sheet`) for each group with `expand`, and a
  `sheet_closed` handler;
- `hub.push` for what the hub feeds: the state of toggles and sliders it owns (sent back
  with `force=True`), list rows, a status label, and live readouts (gauges, sparklines,
  labels) from a periodic task.

Everything it cannot know is a commented `TODO`. Without `-o` it prints the script (for a
file beside the layout); `--force` replaces an existing file; `--stub` prints the older
`Hub(...)` service stub. In Python: `codegen.generate_hub(layout)` and, as plain data,
`codegen.analyze_hub(layout)`.

## Tutorials in the terminal

Step-by-step tutorials with a check per step, vendored from the CAR-TER docs
(`dev-guide/tutorials/`). A code tutorial ends exactly at a starter kit above.

```bash
carterkit tutorial                                  # the list: id, length, what you build
carterkit tutorial steps first-hub                  # read it: each step's code and what you should see
carterkit tutorial --start first-hub my-remote      # the kit as it stands before step 1
carterkit tutorial --check first-hub --step 3 --dir my-remote   # steps 1 to 3's checks
```

`--check` loads your `hub.py` and `layout.json`, validates the layout and runs each step's check against
`carterkit.testing.FakeHub`: the same hub on a recording socket, with no relay and no phone, that you can use
in your own tests (`FakeHub(ui).dispatch(frame)`, `.frames("msg_type")`, `async with fake.running(run)`).
`carterkit/scripts/sync_controldocs.py --dest carterkit/tutorials` refreshes the vendored files at the commit
pinned in `carterkit/tutorials/SOURCE`.
