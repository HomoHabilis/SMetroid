# Grader

Checks a version of the hack before a person has to look at it. It finds the hack's new rooms by itself.

    engine/build.sh
    python3 grader/grade.py HACK.sfc --original ORIGINAL.sfc [--moves hang] [--verdicts FILE] [--json OUT]

**Hard checks**, played in the emulator or worked out from the ROM:

- `route`: every item and room can be reached, without a wall jump or an item the player has not been given
- `stuck`, `slow`: random buttons in each room leave Samus unable to move, or make the game lose frames
- `garbled`: blocks and tiles in memory differ from the ROM, or the enemies' pictures take more room than there is
- `moves`: the same buttons mirrored take Samus equally far to the left and to the right
- `detached`: things that hang in place without touching a surface

**Graphics**, as a place among the original's 261 rooms and 114 enemies: how detailed the surfaces are, how many
shades an enemy uses, how much of a large enemy lies in shadow, how far
the colours of something on a wall are from the wall's, how far the colours of Samus's new pictures are from her own, how many pictures a move has.

**Difficulty** (`difficulty.py`): the movement network from `training/` crosses each room many times with the same equipment as at
the start of the hack, and so it does in the original's rooms. A crossing is placed among the original's by how often she arrives
with one energy tank, by the damage, and by how long the search needs where the network never arrives.

    python3 grader/difficulty.py HACK.sfc --original ORIGINAL.sfc --weights WEIGHTS.npy --reference FILE

On the original: 225 crossings in 80 rooms, of which 183 can be scored. Two halves of the tries put them in much the same order
(rank correlation 0.82 without those that only the search solved), and so do the network and the hand-written moves (0.83, 35 crossings).

**Bosses** (`boss.py`): a simple fighter with fixed habits and the reaction time of a person fights the hack's boss and those of the
original with the same equipment. The energy it loses in ten seconds puts the original's in the order they come in the game:
Bomb Torizo, Spore Spawn, Kraid, Botwoon, Ridley. It does not know weak spots, so it never beats most of them.

    python3 grader/boss.py HACK.sfc --original ORIGINAL.sfc --room EA11 --at 100 180 --floor 10000

**Verdicts** (`verdicts.py`): before a person is asked about something, the grader writes down its guess; the answer is kept
beside it. The answers move the limits of the graphics checks. For each subject (surfaces, sprites, moves, layout ...)
it may stop asking once 9 of its last 10 guesses were right, and still asks one time in five after that.

## What it does not know

- Whether something is beautiful. It only notices drawing that is plainer or flatter than the original's.
- Fun is not measured yet.
- The movement network does not know moves of the hack, such as hanging from a ledge, so ways that need them look harder than they are.
  Ways that need the Spider Ball are not played at all. It is not a person: only the comparison with the original's rooms means something.
- Crossings start and end beside doors in the side walls; doors in floors and ceilings are left out.
- `route` uses a simple model of her jump (5 blocks up, 5 aside), and random play is short, so a clean result is no proof.
- The first limits were chosen while looking at versions a person had already judged. Only guesses made before asking count.
- Hacks that store their rooms in another way, such as Redesign, cannot be read.

## Places without a way out

    python3 grader/trapped.py HACK.sfc labels.txt [ROOM ...]            # every floor of every room: is there a way to a door?
    python3 grader/trapped.py HACK.sfc labels.txt [ROOM ...] --ways     # every door to every other: does any room close behind her?
    python3 grader/trapped.py HACK.sfc labels.txt [ROOM ...] --climbs   # what only a wall jump reaches

Samus carries the least she can have in that room, and wall jumps do not count in the first two. Run it after every change to a room.
A miss with few `--seconds` is not proof: try the floor again with 30 or 40. The search does not roll with the Spider Ball,
so the way back up the chute is not found; it was tried by hand.

    python3 grader/walk.py HACK.sfc labels.txt [ROOM ...]                # does Samus walk over every slope, or does an unseen step stop her?

The chamber of the flyer (den) always reports one stop: its hatch is shut while the flyer lives.
