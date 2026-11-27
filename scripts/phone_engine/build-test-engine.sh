#!/bin/sh
# Build the MicroPython binary that tests/test_phone_engine.py runs carterkit's core on.
#
#   scripts/phone_engine/build-test-engine.sh [work-dir]     # prints the binary's path
#   CARTERKIT_MICROPYTHON=<that path> pytest tests/test_phone_engine.py
#
# Needs git, make and a C compiler (CC, default cc). This is the desktop test build of the
# engine; the build that ships inside the app is a separate target with the same patch.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${1:-${TMPDIR:-/tmp}/carterkit-phone-engine}
VERSION=v1.24.1
CC=${CC:-cc}
mkdir -p "$WORK"
if [ ! -d "$WORK/micropython" ]; then
    git clone --depth 1 --branch "$VERSION" https://github.com/micropython/micropython.git "$WORK/micropython"
    # Dicts keep insertion order, as Python 3.7+ guarantees and carterkit relies on.
    git -C "$WORK/micropython" apply "$HERE/ordered-dict.patch"
fi
cd "$WORK/micropython"
WARN="-Wno-error"
make -C mpy-cross CC="$CC" CWARN="$WARN" >/dev/null
make -C ports/unix CC="$CC" CWARN="$WARN" VARIANT=standard BUILD=build-carter \
    CFLAGS_EXTRA="-DCARTER_ORDERED_DICT=1" FROZEN_MANIFEST="$HERE/manifest.py" MPY_LIB_DIR="$HERE" \
    MICROPY_PY_FFI=0 MICROPY_PY_BTREE=0 MICROPY_PY_SSL=0 MICROPY_SSL_AXTLS=0 MICROPY_SSL_MBEDTLS=0 \
    MICROPY_PY_BLUETOOTH=0 MICROPY_USE_READLINE=0 MICROPY_PY_TERMIOS=0 >/dev/null
echo "$WORK/micropython/ports/unix/build-carter/micropython"
