#!/usr/bin/env bash
# Optional: rebuild the hot parts of the emulator core with profile feedback (about 1.3x faster).
# Usage: SM_ROM=... engine/pgo.sh checkpoint.npz   (run engine/build.sh first)
set -euo pipefail
cd "$(dirname "$0")"
state="$(realpath "$1")"
hot="cpuexec cpuops dma ppu memmap gfx apu/apu apu/bapu/dsp/sdsp apu/bapu/smp/smp"
objs() { for f in $hot; do echo "build/obj/$f.o"; done; }
rm -f $(objs) && make -j"$(nproc)" PGO="-fprofile-generate -fprofile-update=single" LDX=-fprofile-generate
python3 - "$state" <<'P'
import random, sys
sys.path.insert(0, "..")
from smsolver.emu import *
from smsolver.game import Game
g = Game(arena_mb=1, max_nodes=10)
g.restore(sys.argv[1])
r = random.Random(3)
for _ in range(400):
    g.step(r.choice([0, LEFT, RIGHT, A | RIGHT, A, X, DOWN, LEFT | A, B | RIGHT]), 8)
P
rm -f $(objs) && make -j"$(nproc)" PGO="-fprofile-use -fprofile-correction -Wno-missing-profile"
find build/obj -name '*.gcda' -delete
