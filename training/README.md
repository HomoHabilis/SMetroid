# Movement network: training and tests

A small network moves Samus to an exit chosen by the planner. The search is its teacher. It sees the tiles around
Samus and the distance map to the goal, never the room number, and picks buttons every 4 frames.

Set `SM_ROM` to your ROM and `SM_DATA` to a working folder outside git that holds `checkpoints/` (with `ending.npz`).
Needs `pip install numpy torch`. No GPU was used.

| Script | What it does |
| --- | --- |
| `visits.py` | Replays the winning run and saves the state at every room entrance |
| `screen.py`, `split.py` | Keep the crossings that need movement only; set 29 rooms aside for testing |
| `demos.py OUT SECONDS [SEED]` | Clean solutions, recoveries from disturbed runs, reused search branches; some with moved blocks |
| `feats.py IN OUT` | Replays the examples and records what the network would have seen |
| `variants.py` | Trains and tests variants |
| `ev.py WEIGHTS TRIES NAME [test/train] [TEMPERATURES]` | Plays without rewinding. `macros` as WEIGHTS: the search's hand-written moves |
| `colab_test.ipynb`, `round.py`, `film.py` | Colab notebook: one timed training round and a video of the network playing. It asks for the ROM and a private data file |
| `altered.py` | The same on unseen rooms with moved blocks |
| `guide.py`, `guide2.py` | The network choosing moves inside the search |
| `dagger.py`, `simplify.py` | Corrections of the network's own failures; removal of needless buttons |

| `split2.py`, `stage2.py WEIGHTS` | Stage 2: validation rooms, unsolved crossings as extra practice, four rounds, final network. Set `SM_TASKS=tasks2.pkl` |
| `together.py` | Stage 2 examples: search that shoots where needed, with the network choosing part of the moves; `SM_HEAVY=1` for heavily altered rooms |
| `retry.py` | The network tries six times from the same moment; the best attempt becomes an example, the search helps where all fail |
| `altval.py`, `levels.py`, `effort.py` | Tests: heavily altered validation rooms; easy, medium and hard crossings; tries and play needed against the search |

Every emulated frame of these scripts, failures included, is added to `frames.bin` in the working folder (`common.frames()` reads the total).
Full-game runs write theirs to `frames.tsv` in the output folder.

## Stage 2 results

| 29 unseen rooms, 20 tries per crossing, no rewinding | Hand-written moves | Trial network | Stage 2 network |
| --- | --- | --- | --- |
| Reaches the exit | 60% | 84% | 89% |
| Easy / medium / hard crossings | 88 / 61 / 8% | 100 / 94 / 33% | 99 / 98 / 44% |
| Dies or takes a wrong door | 17% | 8% | 3% |
| Crossing time compared with the search's solution | 1.8 | 1.1 | 1.1 |

- Gain over the trial network: 4.5 points, 95% range 1.0 to 8.4 (resampling rooms). The version was chosen on the validation rooms, not on these.
- At temperature 0.7 it reaches 78%, so it still has to sample its actions.

| Success, 10 tries / 4 tries | 12 validation rooms | 104 heavily altered copies |
| --- | --- | --- |
| Hand-written moves | 58% | 50% |
| Round 1, from scratch | 79% | 74% |
| Round 2, continued from round 1 | 77% | 74% |
| Round 3, continued from round 2 | 80% | 79% |
| Fresh network, examples of rounds 1 to 3 | 89% | 85% |
| The same plus heavily altered rooms (chosen) | 88% | 87% |

- Continuing from the previous weights gained little; a fresh network on all examples gained most. The fresh networks also trained for longer (660 s against 480 s).
- Play needed to pass a validation crossing, median: search 1,169 frames and 32 saved positions; search with the network at 70% of the moves 306 frames and 11; network alone 1 try (mean 1.6).

## Full game with the network (2026-12-23)

`python3 -m smsolver.campaign --out OUT --seed 1 --net w_allheavy.npy --share 0.7` went from power-on to the ending in 10,291 s on
4 cores, without fixes or restarts: 1,016,598 frames, 5 h 39 min of PAL time. The replay on the stock core gives the same memory.
Search-only runs with other versions of the search got stuck (before Draygon after 11,760 s, before the Speed Booster after 5,980 s).
On the 116 crossings shared with the later one (commit 94c5aa1), the search kept 24% fewer positions on average (95% range 0 to 43%)
and took 1.7 s instead of 2.6 s. These are single runs, on different machines and versions, so they do not show the network's share exactly.

Paired test on one machine (`fullgame.py`, 342 room crossings of the earlier winning run, done the full solver's way, one worker each):
median time 1.02 s with the network and 1.45 s without, median saved positions 52 and 99, faster in 193 crossings and slower in 120,
passed 318 and 315. Total time fell by 10% (95% range -2 to 22%), as a few hard crossings take most of it. In the 29 rooms the
network never trained on, total time did not change clearly (6% more, range from 27% less to 50% more).

## Trial results (European ROM, 63 crossings in 29 unseen rooms)

| Without rewinding | Hand-written moves | Network |
| --- | --- | --- |
| Reaches the exit, 20 tries each | 60% | 84% |
| Same rooms with moved blocks, 10 tries, 59 solvable crossings | 60% | 85% |
| Crossing time compared with the search's solution | 1.8 | 1.1 |
| Hard crossings (hand-written moves under 30%) | 8% | 33% |

- Success by number of training rooms (10, 20, 40, 80): 73, 76, 80, 82%. Longer training: 85%. 6 tries each.
- Clean solutions only: 82%. With recoveries: 82%. With search branches too: 85%.
- No gain: two rounds of corrections (82, 79%), cleaned examples alone (76%) or as a last step (81%).
- Inside the search at 70% of the moves: median solve time 0.59 s instead of 1.08 s, mean 1.61 s instead of 1.93 s.
- On 88 crossings the search had failed, no gain: 14 solved with the network, 16 without.
- The network has to sample its actions: at temperature 0.5 success falls to about 20 to 30%.
- Variants were compared on the test rooms, so the best score may be a point or two too kind.

Not covered: the network has no weapon selection, so no missiles, super missiles, power bombs, grapple beam, bosses.
