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
