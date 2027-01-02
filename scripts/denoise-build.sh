#!/bin/sh
# Build only in an explicit, trusted cache. Print the library path on success.
set -eu
src=$(cd "$(dirname "$0")" && pwd)
dest=$(cd "${1:?pass an existing build directory}" && pwd -P)
export TMPDIR="$dest"
set -- -std=c++17 -O3 -ffp-contract=off "$src/denoise.cpp"
case "$(uname -s)" in
    Darwin)
        sdk=$(xcrun --sdk macosx --show-sdk-path)
        set -- clang++ "$@" -isystem "$sdk/usr/include/c++/v1" -fmodules-cache-path="$dest/clang" \
            -dynamiclib -framework Accelerate -fblocks
        lib="$dest/denoise-v1.dylib" ;;
    Linux)
        set -- "${CXX:-c++}" "$@" -fPIC -shared
        lib="$dest/denoise-v1.so" ;;
    *) echo "Use the reference backend on this platform." >&2; exit 1 ;;
esac
if [ -e "$lib" ]; then echo "Choose a fresh cache directory." >&2; exit 1; fi
tmp=$(mktemp "$dest/.denoise.XXXXXXXX")
trap 'rm -f "$tmp"' EXIT
"$@" -o "$tmp"
mv "$tmp" "$lib"
printf '%s\n' "$lib"
