#!/usr/bin/env bash
# Build player/build/core.wasm. Needs the patched core that engine/build.sh leaves in engine/build/snes and
# the Zig compiler as a Python package (pip install ziglang).
set -euo pipefail
cd "$(dirname "$0")"
src=../engine/build/snes
out=build
mkdir -p $out/obj
cxx="${ZIG:-python3 -m ziglang} c++ -target wasm32-wasi"
flags="-O3 -w -fno-strict-aliasing -fno-exceptions -fno-sanitize=all -std=gnu++17 -DLAGFIX -D__LIBRETRO__ -DHAVE_STRINGS_H -DHAVE_STDINT_H
  -DRIGHTSHIFT_IS_SAR -DGIT_VERSION=\"sm\" -I$src/libretro -I$src -I$src/apu -I$src/apu/bapu"
names="$(make -s -C ../engine names)"
one() { [ "$2" -nt "$1" ] || $cxx $flags -c "$1" -o "$2"; }
for n in $names; do
  while [ "$(jobs -rp | wc -l)" -ge "$(nproc)" ]; do wait -n; done
  one "$src/$n.cpp" "$out/obj/${n//\//_}.o" &
done
wait
$cxx $flags -mexec-model=reactor -Wl,-z,stack-size=4194304 -s -o $out/core.wasm web.cpp $out/obj/*.o
ls -l $out/core.wasm
