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
| `screen2.py`, `split3.py`, `stage3.py` | Stage 3: crossings of a second winning run, practice weighted by what each crossing costs the search. `SM_TASKS=tasks3.pkl` |
| `tools.py`, `stage4.py`, `courseval.py` | Stage 4: crossings that select a weapon, practice rooms with grapple gaps and weapon blocks. `SM_TASKS=tasks4.pkl` |
| `searchval.py`, `fullgame.py` | Search with and without a network: single crossings (`w.npy@0.4` sets the share), and the full solver's own crossings |
| `newrooms.py BUILD_LOG OUT` | Starting points in an altered game (`alter/build.py`); then `fullgame.py` with `SM_ROM=ALTERED.sfc SM_VISITS=OUT` |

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

## Stages 3 and 4: costly crossings, weapons (2026-12-24)

The network can now select a weapon (217 actions) and sees ammunition, hanging from the grapple, and which blocks and doors need what.
Older weights are widened when loaded. Costly crossings: the costliest tenth takes 37% of the search.

| | Stage 2 network | Stage 3 (costly crossings) | Stage 4 (plus weapons) |
| --- | --- | --- | --- |
| 65 validation crossings, 21 rooms, no rewinding | not run | 82% | 83% |
| Frames searched against the search alone, network at 70% of the moves (range) | 0.76 (0.58 to 0.95) | 0.97 (0.71 to 1.22) | 0.82 (0.61 to 1.01) |
| Unseen: 63 crossings, 29 rooms, no rewinding, 20 tries | 88% | not run | 90% |
| Unseen: 75 crossings of the second run, 32 rooms | 78% | not run | 80% |
| Unseen, frames searched at 40%: the 63 / the 75 | 0.89 / 0.84 | not run | 0.98 / 0.78 |
| Unseen, a weapon must be selected (20 crossings), frames searched | 1.22 (0.87 to 1.54) | not run | 1.01 (0.54 to 1.36) |

- More practice on costly crossings brought no measurable gain, and neither did the weapons: where one must be selected the search needs as many frames as without the network.
- The grapple was not learned. In practice gaps the stage 4 network gets across in 83% of tries (hand-written moves 24%, stage 2 network 61% on fewer gaps), but on the rope in only 1%. Only 97 examples used it.
- Shares of 40, 70 and 90% save about the same; 20% saves less with the stage 2 network.

Paired test again with the solver at 8d270ee and the stage 4 network at 40% (749 crossings of both winning runs, one worker each, same machine):
median time 1.22 s with the network and 1.45 s without, median saved positions 56 and 76, passed 724 and 718.
Total time 8% less (95% range 0 to 16%), saved positions 15% less (8 to 22%). Another test shared the machine for the last 56 crossings; without them 6% (-2 to 13%).
Most crossings lie in rooms the network trained on. In the validation rooms total time was 26% more (7 to 53% more), in the unseen ones 6% less (13% less to 6% more).

The search alone has meanwhile reached the ending unaided too, in 6,872 s (commit 7c4df69), against 10,291 s for the older search with the stage 2 network.
So the network is not needed to finish the game; its saving in total time is small.

## Altered rooms (2026-12-24)

Paired test in two altered games (`alter/build.py`, seeds 1 and 2; about 117 rooms with changed terrain each), 676 crossings in 99 changed
rooms, the solver at 3ad37d5, stage 4 network at 40%, no new training. Ranges come from resampling rooms.

| Search with the network against without | All | Rooms the network trained on, now changed (454) | Rooms it never trained on (222) |
| --- | --- | --- | --- |
| Passed, without / with | 638 / 639 | 426 / 424 | 212 / 215 |
| Total time | 0.97 (0.88 to 1.08) | 1.01 (0.89 to 1.15) | 0.86 (0.72 to 1.01) |
| Saved positions | 0.91 (0.81 to 1.01) | 0.95 (0.83 to 1.09) | 0.79 (0.65 to 0.94) |
| Median time | 1.95 s / 1.68 s | 2.10 / 1.72 s | 1.73 / 1.53 s |

The typical crossing is faster, but a few hard ones take most of the time and the network does not help there, so the total hardly changes.
The search alone already passes 94% of the crossings of changed rooms at the first go. The help does not depend on having seen the room.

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
