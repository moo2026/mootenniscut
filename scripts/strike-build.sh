#!/bin/sh
set -eu
root=$(CDPATH='' cd -- "$(dirname "$0")" && pwd)
dir=${1:?Supply an existing empty build directory on the external project disk}
test -d "$dir"
export TMPDIR="$dir"
sdk=$(xcrun --sdk macosx --show-sdk-path)
for target in strike_turn strike_flash; do
 test ! -e "$dir/$target.dylib"
 clang++ -isystem "$sdk/usr/include/c++/v1" -O3 -std=c++20 -mcpu=native -ffp-contract=fast -fno-exceptions -fno-rtti -fvisibility=hidden -dynamiclib -Wl,-dead_strip -Wl,-x -fmodules-cache-path="$dir/clang" -o "$dir/$target.dylib" "$root/$target.cpp"
done
