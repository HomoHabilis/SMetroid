# SMetroid

A solver that plays Super Metroid by itself, from power-on, in an accelerated emulator. It is meant as a
base for testing ROM hacks with new maps and changed mechanics, so it knows how the engine works, not how
the original game is laid out: rooms, doors, items, enemies and locks are read from the ROM it is given.

No ROM, savestate or other data from the game is in this repository. You need your own ROM.

## Parts

| Path | What it does |
| --- | --- |
| `engine/build.sh` | Fetches the snes9x core that ships with stable-retro, applies `core.patch` and builds `libsmcore.so`. |
| `engine/shim.cpp` | Runs the core in-process: single steps, raw savestates (about 10 µs), no video or sound unless asked. |
| `engine/search.cpp` | Parallel search over savestates. Tries random and purposeful button sequences from the most promising states until a goal is reached. |
| `smsolver/rooms.py`, `world.py` | Read the ROM's rooms and work out which doors, items and bosses can be reached with the present equipment. |
| `smsolver/game.py` | One running game: state, inputs so far, searches, runways for boosted jumps, weak spots of bosses. |
| `smsolver/campaign.py` | Decides where to go next: items, ammunition, bosses, detours after something failed. |
| `smsolver/verify.py` | Replays the buttons of a run from power-on on an unmodified core and compares the console's memory. |
| `player/` | A web page that plays a run in real time, with speed control and jumps between rooms. The viewer opens their own ROM. |

## Use

```sh
engine/build.sh                      # needs curl, g++ and make
pip install numpy pillow
export SM_ROM=/path/to/your/rom.sfc
python3 -m smsolver.campaign --out runs/first --time 7200
```

Every milestone is saved to the output folder as a `.npz` file with a savestate and every button pressed
since power-on. `--start runs/first/012_ice50.npz` goes on from there. `SM_VERBOSE=1` prints each search.
`python3 -m smsolver.verify FILE.npz` replays the buttons from power-on with accurate emulator settings and
compares the result.

## How a search works

A goal is a door, an item, a dead boss, a place or a refill. Each state gets a score: the tile distance left,
taking into account what Samus can break and how high she can jump, plus losses of health and ammunition.
Places where a lot of tries failed become more expensive, so the search looks for another way around.
Bosses are fought in stages, and a stage that cannot be won is undone together with the one before it.

## Watching a run

```sh
pip install ziglang && player/build.sh        # snes9x for the browser: player/build/core.wasm
python3 -c "import numpy as np; np.load('run.npz')['inputs'].astype('<u2').tofile('run.bin')"
mkdir recorded && node player/record.js rom.sfc run.bin recorded    # about 15 minutes for a whole game
node player/pack.js rom.sfc run.bin recorded www                    # www/ is the page: serve it from any web server
```

The jump points in `www/` are states of the console and contain parts of the game. They are encrypted with the ROM
as the key, but keep them out of the repository all the same.

## Altered rooms

`python3 -m alter.build ORIGINAL.sfc ALTERED.sfc --seed 1` makes a version of the game with changed terrain in about
120 rooms and about 50 items in other places. The seed decides what changes.
Then run the solver with `SM_ROM=ALTERED.sfc`. `python3 -m alter.compare RUN_DIR LOG ALTERED.sfc` measures the same crossings with
the same Samus in either game. The altered ROM contains the original: keep it out of git.

Result so far: with seed 1 the solver went from power-on to the ending without help on the fifth attempt (1 h 40 of computing
on 4 cores, a playthrough of 3 h 11, confirmed by a replay on the unmodified core). The four attempts before it got stuck, and the general faults they showed were corrected in
the solver, so seed 1 is no longer an unseen game. Another seed is the fairer test.

With seed 2, new to the solver, the first attempt got as far as Mother Brain's second form in 2 h 16 and hung there: the solver took
the pause in which the reserve tanks fill Samus up for a dead end. With that corrected it went on from its last save to the ending.

With seed 3, also new to the solver (118 rooms changed, 53 items moved), the first attempt went from power-on to the ending without
help and without any change to the solver: 1 h 32 of computing on 4 cores, a playthrough of 3 h 23, confirmed by a replay on the unmodified core. So of two unseen altered games,
one was beaten at the first attempt and one needed a correction near the end.

When a run has gained nothing for 25 minutes (`--patience`), the solver goes back to an earlier save, further each time, and leaves
what it took last for later.

## Ascent

The solver also plays Ascent, a hack by other people with 271 rooms of its own (patch in `hacks/`, to be applied to the Japanese and
American ROM). Its own mechanics, such as air that pushes, heals or burns, rows of blocks that break in turn and force fields, are read
from the ROM or measured in the emulator.

The sixth untouched run from power-on reached the ending without help: 4 h 50 of computing on 4 cores, a playthrough of 4 h 19,
126 million emulated frames (135 for each frame of the playthrough). The five runs before it did not get past the first half. What stopped
them was corrected in the solver, so this shows that the solver can beat the hack, not that it beats an unknown hack at the first attempt.

With these changes the solver still beats the original game untouched (3 h 18 of computing, a playthrough of 6 h 24 at 50 frames a second).
That took two attempts: in the first one a rule made for Ascent hid the way to Crocomire. It was also slower than the best earlier run
(1 h 54), mostly because of one hard climb on the way to the Speed Booster, so computing times vary a lot from run to run.
