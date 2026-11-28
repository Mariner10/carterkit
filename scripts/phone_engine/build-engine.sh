#!/bin/sh
# Build the CAR-TER script engine: MicroPython with carterkit's core built in.
#
#   scripts/phone_engine/build-engine.sh [work-dir]
#
# It writes, under the work dir:
#   CarterEngine/     the engine's C sources: what the app compiles (see engine/README.md)
#   carter-engine     the same sources built for this computer, with a stdin/stdout bridge
# and prints the path of carter-engine:
#   CARTERKIT_MICROPYTHON=<that path> pytest tests/test_phone_engine.py tests/test_phone_script.py
#
# Needs git, make, python3 and a C compiler (CC, default cc).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${1:-${TMPDIR:-/tmp}/carterkit-phone-engine}
VERSION=v1.24.1
CC=${CC:-cc}
mkdir -p "$WORK"
if [ ! -d "$WORK/micropython" ]; then
    git clone --depth 1 --branch "$VERSION" https://github.com/micropython/micropython.git "$WORK/micropython"
    # Dicts keep insertion order; the interpreter state can sit behind a per-thread pointer; asyncio and
    # random keep their state per thread too, so several engines can run in one process.
    git -C "$WORK/micropython" apply "$HERE/engine.patch"
elif ! git -C "$WORK/micropython" diff | cmp -s - "$HERE/engine.patch"; then
    # a work folder from an older carterkit: bring its MicroPython to today's patch
    git -C "$WORK/micropython" checkout -q -- .
    git -C "$WORK/micropython" apply "$HERE/engine.patch"
fi
make -C "$WORK/micropython/mpy-cross" CC="$CC" CPP="$CC -E" CWARN="-Wno-error" >/dev/null
PKG="$WORK/CarterEngine"
rm -f "$WORK/build-engine/frozen_content.c"          # always from today's carterkit
CARTERKIT_SRC="$HERE/../../carterkit" make -s -C "$HERE/engine" \
    MICROPYTHON_TOP="$WORK/micropython" BUILD="$WORK/build-engine" PACKAGE_DIR="$PKG" CC="$CC" CPP="$CC -E" >&2
# This computer's build: the package exactly as the app compiles it, plus the bridge.
SOURCES=$(ls "$PKG"/py/*.c "$PKG"/extmod/*.c "$PKG"/shared/runtime/*.c "$PKG"/frozen_content.c "$PKG"/carter_engine.c)
# shellcheck disable=SC2086
$CC -O2 -std=gnu99 -DNDEBUG -fno-strict-aliasing -w -I"$PKG" -I"$PKG/include" \
    -o "$WORK/carter-engine" $SOURCES "$HERE/engine/main.c" -lm -lpthread
echo "$WORK/carter-engine"
