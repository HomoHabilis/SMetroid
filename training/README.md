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

## Results (European ROM, 63 crossings in 29 unseen rooms)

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

Not covered: missiles, super missiles, power bombs, grapple beam, bosses.
