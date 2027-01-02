#!/bin/sh
set -eu
src=$(CDPATH='' cd -- "$(dirname "$0")" && pwd)
dest="${1:?Pass an empty build directory on the project volume}"
test -d "$dest"
test ! -e "$dest/spot-v1.dylib"
test ! -e "$dest/serve-v1.dylib"
export TMPDIR="$dest"
for key in spot serve; do
 if test "$key" = spot; then sourcefile=b8_ball.cpp; contract=fast; else sourcefile=serve_core.cpp; contract=off; fi
 clang++ -O3 -std=c++20 -mcpu=native -ffp-contract="$contract" -fno-exceptions -fno-rtti -fvisibility=hidden -dynamiclib -Wl,-dead_strip -Wl,-x -fmodules-cache-path="$dest/clang" "$src/$sourcefile" -o "$dest/$key-v1.dylib"
done
