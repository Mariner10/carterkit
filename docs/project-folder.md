# The project folder

## What a project folder is

A project folder is a normal folder you edit with any editor. It holds one layout plus its data,
assets and notes. `carterkit build` turns it into one `.carter` archive. `carterkit unpack`
turns an archive back into a folder. A complete example is `examples/projects/weather-desk/`.

## Folder layout

- `carter.toml`: the manifest. Required.
- `layout.json`: the layout. Or `layout.py`, which prints the layout (see below).
- `pages/`, or any extra JSON files named in `[layout].pages`: one tab object each.
- `main.py`, `script/`: the script (carried, not run by 2.0.x).
- `data/`: rows for local collections, as `<collection>.json`, `<collection>.csv`, or one `collections.json`.
  A CSV cell becomes a number only when it is a plain decimal (`12`, `-3`, `1.50`); `true`/`false` become
  booleans; everything else (`007`, `1_000`, `NaN`, `Inf`) stays text. JSON with NaN or Infinity is refused.
- `assets/`: images and other files the layout uses.
- `examples/`: sample values and images for each control.
- `demo/`: control driver scripts (`*.json`) and recordings. Played as a preview.
- `locales/`: translation files such as `en.json`, `fr.json`.
- `server/` (or `hub/`): notes or files for the computer-side part.
- `keyart/`: gallery art you made by hand. A `keyart/keyart.json` lists generated key art records.
- `README.md`: becomes the info page (`gallery/README.md` in the archive).
- `info.json`, `info.generated.json`, `preview.png`, `history/`: passed through when present.
- `tests/`: your own tests. Never packed.
- `dist/`: build output.

Names starting with `.`, `__pycache__` and `.DS_Store` are skipped.

## carter.toml

Unknown sections and unknown keys are errors. Keys are snake_case.

### [package] (required)

- `id`: the package id, reverse DNS recommended. Pattern `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`. Required.
- `name`: the title. Required.
- `version`: the display version. Required.
- `revision`: whole number from 1. Default 1.
- `kind`: `layout`, `pack`, `theme` or `backup`. Default `layout`.
- `subtitle`, `author`, `licence` (SPDX id or `LicenseRef-...`).
- `min_app`, `designed_for`: dotted app versions.
- `created`, `updated`: ISO 8601 text. Never filled from the clock, so builds repeat exactly.

```toml
[package]
id = "com.example.weather-desk"
name = "Weather Desk"
version = "1.0.0"
revision = 1
kind = "layout"
min_app = "2.0.1"
```

### [layout]

- `file`: the layout file. Default `layout.json`, else `layout.py`.
- `pages`: extra JSON files, each one tab, appended to the layout's `tabs` in order.

```toml
[layout]
file = "layout.json"
pages = ["pages/history.json"]
```

### [script]

The script is the layout's behaviour; `docs/scripts.md` is its guide. `carterkit run --phone .`
runs it on this computer in the engine the app will use.

- `entry`: the script. Default `main.py` if present.
- `files`: globs to pack. Default the entry plus `script/**`.
- `fetch_hosts`: the only hosts `hub.fetch` may reach. `*.example.com` covers every name under one.
- `wake`: when the app may run the script while its layout is closed. `["refresh"]`: now and then in the
  background, for a few seconds, when the phone decides; `["daily"]`: the same, at most once a day (see `hub.on_wake` in script-sharing.md).
- `store_kb`: store size in KB.
- `required`: true if the package cannot work without a script. Default false.

```toml
[script]
entry = "main.py"
fetch_hosts = ["api.weather.example.com"]
store_kb = 64
required = false
```

### [connections.NAME]

- `type`: `hub`, `http`, `mqtt` or `websocket`. Required.
- `address`, `label`, `help`: text.
- `keys`: names from `[keys]` this connection uses.

```toml
[connections.forecast]
type = "http"
address = "https://api.weather.example.com"
keys = ["weather_key"]
```

### [keys.NAME]

Only `label` (required), `help` and `connection`. Any other key is an error. A key never holds a value.

```toml
[keys.weather_key]
label = "Weather API key"
connection = "forecast"
```

### [[setup.questions]]

Questions the app asks at install.

- `id`, `label`: required text.
- `kind`: `text`, `number`, `choice`, `toggle` or `key`. Required.
- `fills`: what the answer sets: `connections.<n>.address`, `keys.<n>` or `layout:<control-id>.<field>`. The target must exist. Required.
- `options`: list of text, for `choice`.
- `default`: text, number or bool. Not allowed for `key`.

```toml
[[setup.questions]]
id = "scale"
label = "Gauge top value"
kind = "number"
fills = "layout:temp.max"
default = 45
```

### [assets], [examples], [data], [demo]

- `include`: globs relative to that folder. Default all files.
- `for`: table mapping a file name to a control id (assets, examples, demo) or a collection name (data).
- `[data].timestamp`: ISO 8601 time for rows without `createdAt`/`updatedAt`. Default `2000-01-01T00:00:00Z`.
- `[demo].default`: the script that plays first.

```toml
[data]
timestamp = "2026-01-01T00:00:00Z"

[data.for]
"stations.csv" = "stations"

[demo]
default = "tour.json"
```

### [gallery]

- `category`, `description`: text.
- `tags`: list of text.
- `cover`: a file in `keyart/`.

```toml
[gallery]
category = "Weather"
tags = ["weather", "gauge"]
cover = "cover.png"
```

### [privacy]

- `reads`: what the package reads.
- `sends`: every host it sends to. Every `fetch_hosts` host and every connection address host must be listed.
- `tracking`: bool. Default false.

```toml
[privacy]
reads = ["readings kept on the phone"]
sends = ["api.weather.example.com"]
tracking = false
```

### [[glance.presets]]

- `name`: required.
- `kind`: `widget` or `liveActivity`. Required.
- `controls`: control ids.
- `size`: text.

```toml
[[glance.presets]]
name = "Temperature"
kind = "widget"
controls = ["temp"]
```

### [locales]

- `default`: language code such as `en`.
- `include`: globs.

```toml
[locales]
default = "en"
```

### [update]

- `rows`: `keep`, `replace` or `merge`. Default `keep`.
- `layout_edits`: `keep` or `replace`. Default `keep`.
- `notes`: text shown when updating.

```toml
[update]
rows = "merge"
layout_edits = "keep"
```

## Commands

- `carterkit new <name>`: a starter in one file (`<name>.py`); `carterkit new <name> --folder` writes this folder layout.
- `carterkit run [dir]`: run it live on your phone; `--phone` runs it in the app's engine with no phone.
- `carterkit check [dir]`: list errors, warnings and info for the folder. Default the current folder.
  A single `.py` file that uses what a phone can't (`os`, sockets...) is a hub: plain `check` does not run it
  and says so. `carterkit check --hub <file>.py` runs it on your computer to check the layout it builds; it
  can do anything you can, so only use it on files you trust.
- `carterkit build [dir] [-o file]`: check, then write the archive. Default output is `dist/<id>-<version>.carter`.
- `carterkit unpack <file> [dir]`: write an archive back out as a folder. The folder must not exist or must be empty.
  It is built beside the target and renamed into place, so a refusal leaves nothing behind. Unpack never writes
  a hidden path, two files to one place, or a file and a folder of the same name. A section carterkit does not
  build is skipped, and the command prints `skipped section <name>/ (carterkit does not build it)`.
  Checking or building a `.py` file runs it (on your computer's Python when no phone engine is found; see
  "Where the layout comes from"), so unpack writes every Python file of the
  package set aside as `.txt` (`counter.py` → `counter.py.txt`), `.pyc` and the rest alike, and anything
  else in a one-file package's `script/` that a build does not pack as `<name>.txt`: read it, then drop the
  `.txt` to build or check it. `carterkit unpack --trust`
  writes the Python as `.py`, for a package you made; a one-file package then comes back as its `.py` file
  and the `carter.toml` beside it, exactly as built. Even with `--trust`, a file that breaks the script rules
  (a build never packs one) is kept as `<name>.py.txt`, with the layout as `layout.json`, and a recorded
  `carter.toml` a build could not have written is kept as `carter.toml.txt`.
- `carterkit inspect <file>`: print what an archive holds.
- For a server that builds what it is sent: `project.build_files(files)` builds a project folder given as
  `{path: text or bytes}` the way `carterkit build` builds one on disk (inside the phone engine, held to the
  folder rules) and answers like `project.build_source`; `project.folder_from_package(package)` gives a
  package's folder back as those files (what `unpack --trust` writes). A package built from one Layout file,
  or one with no layout logic, is refused.

Build refuses to run when `check` finds any error. The archive is written atomically and is
byte-for-byte the same when the folder has not changed.

## Where the layout comes from

The build takes the first of these that exists (or the file `[layout].file` names):

1. `layout.json`.
2. `layout.py`: a Python file that defines a `Layout`, or prints the layout JSON object.
3. The script (`main.py`), when it defines a `Layout`. A project can be that one file plus
   `carter.toml`; `examples/projects/counter` is one.

`check` and `build` run that Python. Where depends on what this computer has:

- With the phone engine (`carter-engine` on the PATH, or `CARTERKIT_MICROPYTHON=<path>`) the Python runs inside
  it: no files, no network, a memory limit and a step limit. That is safe for a file from anyone. The file must
  define a `Layout`; a `layout.py` that prints its JSON, or one that uses what the engine lacks (`os`...), runs
  on a computer only and is refused with a note saying so.
- Without the engine the Python runs on your computer with your rights, so only check or build a folder you
  trust; `carterkit check` and `build` say so in one line. It runs isolated from the folder: nothing in it
  can stand in for carterkit or a standard module, and the folder's own modules come after them.

`CARTERKIT_SANDBOX=engine` or `CARTERKIT_SANDBOX=python` picks one (in Python: `sandbox="engine"` on
`project.check`, `build`, `load`...): `engine` never falls back to your computer's Python, `python` is for the
old `layout.py` forms in a folder you trust. Either way a script is first held to the script rules (no `os`,
no sockets; see `docs/scripts.md`) and is not run if it breaks them.

On your computer's Python a file has 60 seconds and must exit 0. The script is loaded the way the app loads it,
so its `if __name__ == "__main__":` block does not run during a build.

`carterkit check` also reads every packed `.py` file and refuses an import the app's engine
cannot satisfy (see `docs/scripts.md`).

## Sample values (required)

A layout never opens empty. Every control that shows data needs something to show before data
arrives, or `check` reports an error and `build` refuses. A control shows data when its type is a
data type (`list`, `cardList`, `chart`, `sparkline`, `statTile`, `gauge`, `progressRing`,
`logConsole`, `map`, `keyValue`, `heatmap`, `pieChart`, `radar`, `boxPlot`, `gantt`, `treemap`,
`chord`, `statusLight`), or when it has a `sync` binding with `"type": "listen"` and is not an input
(a button, slider, toggle and so on).

Any one of these satisfies it:

- a `defaultValue` (or `value`) on the control: a seed;
- for a `label`, a non-empty `text`;
- an entry for the control's id in the layout's `sampleValues`. The app shows it on a control with
  nothing of its own until the first real value, and never sends or saves it.

A `logConsole` or a `sparkline` needs a `defaultValue`: no sample shows on those. A group with
`dynamic` set needs seed children; the first deck replaces them. A `sampleValues` id that is not a
control is a warning.

```json
"sampleValues": { "temp": 12.5, "stations": [{ "id": "north-pier", "name": "North Pier", "temp": 8.5 }] },
"tabs": [{ "children": [
  { "type": "gauge", "id": "temp", "min": -20, "max": 45 },
  { "type": "sparkline", "id": "trend", "defaultValue": [10.5, 11.0, 12.2, 11.4] },
  { "type": "list", "id": "stations", "listColumns": [{ "key": "name", "label": "Station" }] }
]}]
```

## Keys

The manifest holds key names only. The app asks for each key at install and keeps it in the
Keychain. In the layout, a key appears as `{{secret:name}}` and in the `secrets` array.
Build refuses a layout with a literal credential (`embedded_secret`). It also refuses any packed
text file that matches a secret pattern (AWS, GitHub, Slack, Google, Stripe and OpenAI style keys,
private key blocks, JWTs). The scan covers every text entry of the finished archive, including
`carter.json`, `info.json`, `history/` and key art records. A setup question that fills `keys.<name>` may
not have a `default`. Findings name the kind, never the value.
A symlink or other non-regular file in a packed folder is an error, never skipped.

## What a 2.0.x app does with each part

| Part | 2.0.x app |
|---|---|
| Layout | used |
| `data/` | used |
| `assets/` | used |
| Key art | used |
| `script/`, `examples/`, `locales/`, `server/`, `demo/`, `gallery/` | carried, ignored, opaque |
| Manifest `project` block | carried, ignored, opaque |
| `[script] required = true` | the app refuses: "needs a newer app" |
| `min_app` above the app's version | an update banner shows, the package still opens |

## How fields map to carter.json

- `[package].id` becomes `bundle.id`.
- `version` becomes `bundle.version`.
- `revision` becomes `bundle.revision`.
- `min_app` becomes `app.minimum`; `designed_for` becomes `app.designedFor`.
- `name`, `subtitle`, `author`, `licence`, `created`, `updated` go to the matching `bundle` fields.
- The build computes `requires` (control types and features), `size`, `provenance` and the `sha256` values. You never write them.
- The other sections go into the manifest `project` block, with keys in camelCase (`fetch_hosts` becomes `fetchHosts`, `layout_edits` becomes `layoutEdits`, `store_kb` becomes `storeKb`).

## Limits

- 4096 entries in an archive.
- 64 MB in total.
- Layout: 2 MB.
- Data: 16 MB, 32 collections, 64 fields per collection.
- Asset name: 128 bytes. The type is checked by extension and by the file's first bytes:
  - images (png, jpg, jpeg, heic, webp, gif): 8 MB each, at most 8192 px a side;
  - 3D models (usdz, glb): 32 MB each;
  - sounds (m4a, mp3, wav, caf): 16 MB each;
  - fonts (ttf, otf): 4 MB each (carried, not loaded by the app yet).
- The `demo/` folder: 1 MB.

## Signing

Signing is not part of this. There is no `sign` command yet.
