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

**Verdicts** (`verdicts.py`): before a person is asked about something, the grader writes down its guess; the answer is kept
beside it. The answers move the limits of the graphics checks. For each subject (surfaces, sprites, moves, layout ...)
it may stop asking once 9 of its last 10 guesses were right, and still asks one time in five after that.

## What it does not know

- Whether something is beautiful. It only notices drawing that is plainer or flatter than the original's.
- Difficulty and fun are not measured yet, nor are the timing and strength of a boss.
- `route` uses a simple model of her jump (5 blocks up, 5 aside), and random play is short, so a clean result is no proof.
- The first limits were chosen while looking at versions a person had already judged. Only guesses made before asking count.
- Hacks that store their rooms in another way, such as Redesign, cannot be read.
