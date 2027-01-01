#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
TOOLCHAIN="${LLVM_MINGW_BIN:-/Users/maksim/.gemini/antigravity/brain/8fec2866-f540-48ff-bd34-c08c480f8747/scratch/toolchain/llvm-mingw-20261215-ucrt-macos-universal/bin}"
CXX="$TOOLCHAIN/x86_64-w64-mingw32-clang++"
WINDRES="$TOOLCHAIN/x86_64-w64-mingw32-windres"

mkdir -p "$ROOT/dist" "$ROOT/build"
python3 "$ROOT/assets/make_icon.py"
"$WINDRES" -i "$ROOT/assets/app.rc" -o "$ROOT/build/app_res.o" --include-dir="$ROOT/assets"
"$CXX" -std=c++20 -O2 -Wall -Wextra -Wno-unused-parameter \
  -mwindows -municode -static \
  -I"$ROOT/src" \
  "$ROOT/src/win32_main.cpp" "$ROOT/build/app_res.o" \
  -o "$ROOT/dist/NeboZaporizhzhia.exe" \
  -ld2d1 -ldwrite -ldwmapi -lwinmm -lole32 -lshell32 -luser32 -lgdi32

ls -lh "$ROOT/dist/NeboZaporizhzhia.exe"
file "$ROOT/dist/NeboZaporizhzhia.exe"
