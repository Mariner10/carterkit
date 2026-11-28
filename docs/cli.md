# Every command

`carterkit` alone prints the short list; this is all of them.

```bash
carterkit new demo                # a starter project (hello.py, carter.toml, secrets/, VS Code settings)
carterkit run [PATH]              # run a script or project live on your phone (default: this folder)
carterkit run --phone [PATH]      # the same in the app's engine, no phone (--use ID[=VALUE], --seconds N)
carterkit new demo -t remote      # scaffold a starter kit (layout.json + hub.py; --list names them)
carterkit repl hello.py           # live prompt with the hub connected, controls bound by id
carterkit new desk --project      # scaffold a project folder (carter.toml, layout.json, main.py)
carterkit check|build DIR         # check a project folder; build it into a .carter package
carterkit inspect|unpack FILE     # show what a .carter holds; turn it back into a folder
carterkit catalog                 # list every control type
carterkit doc gauge               # print a control's documentation
carterkit examples button         # list a control's examples (--name to print one)
carterkit tutorial [steps ID | --start ID DIR | --check ID --step N]   # tutorials with checks
carterkit validate layout.json    # lint a layout (exit 1 on errors)
carterkit codegen layout.json -o hub.py  # write the hub script for a layout (`gen` too)
carterkit explore layout.json     # live, typed endpoint explorer (--device, --lan, --port)
carterkit share layout.json       # serve a layout for 10 minutes + QR to import it
carterkit local describe ws://HOST:PORT   # read/seed the paired phone's local store (describe|query|seed)
carterkit relay --port 8765       # run the bundled MeshSocket relay (keyed, loopback)
carterkit relay --lan --key s3cret  # let phones on the LAN join with that shared key
carterkit pager install|uninstall|run   # approve Claude Code tool calls from the phone
carterkit version                 # print the installed version
carterkit --version               # same, as "carterkit <version>"
```

`carterkit relay` generates and prints a shared key when you don't pass `--key`, and
binds `127.0.0.1` unless you pass `--lan`. Running it open (no key) requires
`--insecure` and means anyone who can reach the port joins every channel.
