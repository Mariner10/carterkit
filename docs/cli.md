# Every command

`carterkit` alone prints this list in short. There are eighteen commands.

```bash
carterkit new NAME                # one NAME.py file (build, check, run it); --folder: the old project folder; -t KIT for a starter kit, --list names them
carterkit run [PATH]              # run a script or project live on your phone (default: this folder)
carterkit run --prompt [PATH]     # the same with a live prompt, controls bound by id
carterkit run                     # outside a project: the Playground layout and a prompt (--fresh pairs anew)
carterkit run --demo gauge        # put one control's documented example on the phone
carterkit run --phone [PATH]      # no phone: the app's engine on this computer (--use ID[=VALUE], --seconds N)
carterkit check [DIR|layout.json] # check a project folder, or lint one layout file (exit 1 on errors); Python runs in the phone engine when one is found, else on this computer (only files you trust)
carterkit check --hub FILE.py     # run a hub file on this computer to check it (only files you trust)
carterkit build [DIR]             # build the project into a .carter file
carterkit inspect|unpack FILE     # show what a .carter holds; turn it back into a folder (its Python as .txt)
carterkit unpack --trust FILE     # a package you made: its Python back as .py, ready to build
carterkit validate layout.json    # the same as `check layout.json` (the name the app's tutorials and docs use)
carterkit share layout.json       # serve a layout for 10 minutes and show a QR that imports it in the app
carterkit tutorial                # the app's tutorials in the terminal: list, steps ID, --start ID DIR, --check ID --step N
carterkit catalog                 # list every control type
carterkit doc gauge               # a control's documentation (--examples lists them, --example NAME prints one)
carterkit codegen layout.json -o hub.py  # write the hub script for a layout
carterkit drive ...               # check, compile and play a control demo script
carterkit push layout.json        # push any layout JSON to the paired phone
carterkit add-hub                 # mint a hub credential through the phone and write device.json
carterkit local describe ws://HOST:PORT   # read or seed the paired phone's local store (describe|query|seed)
carterkit relay --port 8765       # run the bundled MeshSocket relay (keyed, loopback; --lan for phones on the LAN)
carterkit direct doctor|stats     # the direct link: what this network allows, and how often the link forms
carterkit --version
```

`carterkit relay` generates and prints a shared key when you don't pass `--key`, and
binds `127.0.0.1` unless you pass `--lan`. Running it open (no key) requires
`--insecure` and means anyone who can reach the port joins every channel.
