# __NAME__

A CAR-TER project folder: `carter.toml` describes the package, `layout.json` is the layout.
It builds into one `.carter` file you can share. See docs/project-folder.md for every section.

    carterkit check            # problems and warnings; exit 1 on errors
    carterkit build            # writes dist/local.__ID__-0.1.0.carter
    carterkit unpack FILE DIR  # a .carter file back into a project folder
    carterkit inspect FILE     # what is inside, with every checksum verified
