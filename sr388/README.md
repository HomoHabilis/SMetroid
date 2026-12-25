# SR388 tribute

A Super Metroid hack inspired by *Metroid: SR388*, the cancelled PC fan game by Von Richter (ProjectLeaderGuy)
and team. The graphics are drawn by our Python code (Samus on the ice keeps the game's own upper body) and the code is written from scratch: nothing of theirs is used,
and no ROM is included. The opening of the full game is built: sixteen rooms on the green-sky surface and in the rain cavern,
with a mini boss, a great boss and sealed doors to the areas that follow. The five older test rooms (ice cave, lava cave,
pillar ruins, a miniboss chamber, an echo room) are joined to it. A new game starts beside the ship.

`sr388.ips` is for the unheadered Japan/USA ROM (SHA-1 `da957f0d63d14cb441d215462904c4fa8519c613`).

## New in the engine

- **Ledge Grip** (`asm/hang.s`): hanging is a power now, in place of the Space Jump. Besides ledges, Samus catches rings on
  chains (`Room.holds`), which cannot be stood on.
- **The Listener** (`asm/listener.s`, `listener.py`): the mini boss of the opening. It is blind and goes after what it hears.
- **The Undertow** (`asm/undertow.s`, `undertow.py`): the great boss, a serpent of ninety sprites. The game's own drawing would take
  a third of a frame for them, so `draw_all` in bank $EF does it with one addition for each place and picture.
- **Looks shared by many rooms** (`surface.py`, `rain.py`, `decor.py`, `opening.py`): rooms of one look share a tileset.
- **Sliding on ice** (`asm/slide.s`): in rooms marked `slippery`, Samus glides on when she stops running or lands at
  speed, knees bent. Holding back swings both feet across like a skier and brakes, holding on runs on at the same speed, uphill slows her sooner.
- **Ledge hanging** (`asm/hang.s`): Samus catches a ledge when she falls past its edge while holding towards it.
  Up, down and away, or the aim buttons aim, and she can fire. Jump climbs, away + Jump leaps of- **Grapple swing** (`asm/swing.s`): all the way round a lamp after three or four pushes (the original needs about ten
  seconds of perfect ones), with a trail behind Samus when she is fast. Let go on the way up to be thrown high.
  The Grapple Beam lies in the pillar ruins, which are drawn by `ruins.py`.
- **Creatures of the ruins** (`asm/creatures.s`, drawn by `creatures.py`): boulders that get up and leap at Samus, slate
  beetles, and moths around the lamps.
f, down lets go.
- **Spider Ball** (`asm/spider.s`): while an aim button is held, the morph ball clings to floors, walls, ceilings and
  slopes and rolls round corners. Its item, in the lava cave, takes the place of the Spring Ball. The pause screen
  still calls it that.
- **One-eyed flyer** (`asm/watcher.s`): a miniboss behind the ice cave's top right doorway. It throws balls of energy and
  carries Samus off in its claws until she struggles free. The room pulses red, the hatch stays shut until it is
  beaten, and then it stays away.
- **Fire plants** (`asm/plant.s`): sit on walls and spit fireballs.
- **Icicles** (`asm/icicle.s`): an enemy that shakes when Samus is below, falls, shatters and grows back.
- **Own tilesets** (`asm/start.s`): tileset numbers from 29 on are read from a table of our own.

- **Echo Recall** (`asm/echo.s`): in place of the X-Ray Scope. Dash leaves an echo of Samus, Dash again brings her back to
  it through anything. The echo holds plates down; the echo room (`room.trial`) teaches that. This code is in bank $EF
  of the extension, which has plenty of room: call it with JSL and leave the data bank alone. Routines that read what
  follows the call, such as $8483D7, have to be called from banks $80-$BF.

## Build

    apt install cc65 && pip install numpy pillow
    python3 sr388/build.py ROM.sfc OUTDIR          # sr388.sfc, sr388.ips, a picture of each room

`room.py` holds each room's collision map, doors, items and enemies. The pictures are drawn to fit whatever shape it
describes: `terrain.py` ice and rock, `metal.py` the chamber and its hatch, `flyer.py` the miniboss, `plant.py` the fire plants, `art.py` the rest.

`play/` is a web page with touch buttons that patches and runs the player's own ROM. After `engine/build.sh` and
`player/build.sh`, `play/pack.sh sr388/sr388.ips OUTDIR` collects its files.
A third argument chooses where it starts, a number of `STARTS` in `room.py`. The page keeps the player's progress on the device.

## Design of the full game

`design/world.py` holds the planned game as data: areas, places, locks, powers, bosses. `python3 sr388/design/check.py`
proves that it can always be finished, whatever the order, also when a player gets past any one lock by a trick;
`python3 sr388/design/worldmap.py OUT.svg` draws the map. No ROM is needed for either.
