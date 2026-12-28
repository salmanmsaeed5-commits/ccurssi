#!/bin/sh
# Load sixm.dll and sixm_host.dll on a Wine that supplies the quoted imports.
# Default Wine is Florida Driving Sim's wine-cx (wine-11.0).
set -eu

ROOT="${SIXM_WINE_ROOT:-$HOME/wine-dirs/fastermp-macos/inject-wine}"
WINE="${WINE:-/Volumes/Florida Driving Sim/Florida Driving Sim.app/Contents/Resources/runtime/wine-cx/bin/wine}"
SRC_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
MODS_SRC="${SIXM_MODS:-$HOME/wine-dirs/fastermp-macos/mods}"

mkdir -p "$ROOT/mods" "$ROOT/prefix"
cp "$MODS_SRC/sixm.dll" "$MODS_SRC/sixm_host.dll" "$ROOT/mods/"
x86_64-w64-mingw32-gcc -O2 -o "$ROOT/mods/probe_sixm_imports.exe" "$SRC_DIR/probe_sixm_imports.c" -lkernel32

export WINEPREFIX="$ROOT/prefix"
export WINEDEBUG=-all
"$WINE" wineboot -u
cd "$ROOT/mods"
"$WINE" probe_sixm_imports.exe
