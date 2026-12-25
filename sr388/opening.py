"""The opening of the game: the green-sky surface and the rain cavern. From the ship over the cliffs and down into the rain,
missiles, the blind Listener behind a red hatch, its bombs, and a chute of ice into the ice cave (room.py)."""
import room as R
from room import DOWN, FLIP, FULL, G1, G2, G3, G4, UP, Room

UPPER, WET = (0x0C, 5), (0x1B, 6)       # music: sample set and track
SKY = (0x41, 0x01)                      # the sky does not move up and down


def surface(name, w, h, at, doors, items=(), enemies=(), **more):
    return Room(name, "surface", w, h, UPPER, at, list(items), list(enemies), doors, scroll=SKY, **more)


def rain(name, w, h, at, doors, items=(), enemies=(), **more):
    return Room(name, "rain", w, h, WET, at, list(items), list(enemies), doors, scroll=(0x81, 0x81), **{"fx": "rain", **more})


def ship():
    r = surface("ship", 4, 2, (8, 2), [("chasm", "left", 1, 3, 0), ("cliffs", "right", 1, 0, 2)], enemies=[("ship", 33, 19.5)])
    r.air(3, 0, 61, 26)
    r.air(0, 22, 64, 26)
    r.solid(0, 0, 5, 22)                # cliffs on both sides, in steps
    r.solid(5, 0, 7, 17)
    r.solid(3, 18, 8, 22)
    r.solid(55, 0, 64, 22)
    r.solid(50, 16, 58, 19)
    r.solid(11, 20, 17, 22)             # a shelf of rock on the left, and one that hangs over it
    r.solid(16, 13, 23, 15)
    r.slope(21, 25, G1, G2)             # the ship lies on a low rise
    for x in range(23, 43):
        r.slope(x, 25, FULL)
    r.slope(43, 25, G3, G4)
    r.decor += [("tree", 10, 26), ("tree2", 52, 26), ("marker", 47.5, 26), ("reeds", 14.5, 26), ("reeds", 57, 26, 1), ("boulder", 18.5, 26), ("small", 60, 26),
                ("reeds", 19, 13), ("small", 14, 20), ("stump", 53, 16), ("small", 45.5, 26)]
    r.enemies += [("dusk", 14, 18, 0, 2), ("dusk", 51, 13, 90, 3), ("dusk", 48, 21, 40, 2), ("snail", 48, 26)]
    # the hull, as in the original: Samus stands on it, and gets in from there with down
    hull = ("12 13 55 00 40 15 53 52", ". 12 13 # # # # # # 53 52 .", "12 13 # # # # # # # # 53 52", "80 80 # # # # # # # # c0 c0", ". . 80 80 80 80 c0 c0 c0 c0 . .")
    for y, row in enumerate(hull):
        row = row.split()
        for x, k in enumerate(row):
            if k != ".":
                r.unseen[33 - len(row) // 2 + x, 17 + y] = (R.SOLID, 0) if k == "#" else (R.SLOPE, int(k, 16))
    r.open_doors()
    return r


def chasm():
    """Far too wide for a jump, and something shines on the other side. Whoever falls climbs back up on the right."""
    r = surface("chasm", 4, 2, (4, 3), [("ship", "right", 0, 0, 1)], items=[(6, 8, R.FLASH)])
    r.air(2, 0, 64, 28)
    r.solid(0, 0, 3, 32)
    r.solid(2, 10, 14, 32)
    r.solid(2, 9, 9, 10)
    r.solid(5, 9, 8, 10)
    r.solid(13, 10, 17, 13)             # the far edge juts out: no way up the wall below it
    r.solid(45, 10, 64, 32)
    r.solid(61, 0, 64, 6)
    r.solid(41, 22, 46, 32)
    r.solid(34, 18, 39, 20)             # the way back up
    r.solid(42, 14, 46, 16)
    r.solid(26, 24, 32, 28)
    r.slope(25, 27, UP)
    r.slope(32, 27, DOWN)
    r.slope(40, 27, UP)
    r.decor += [("marker", 4, 9), ("marker", 10.5, 10), ("tree2", 56, 10), ("reeds", 48.5, 10), ("boulder", 20, 28), ("bones", 35.5, 28), ("reeds", 15.5, 10), ("reeds", 28.5, 24), ("small", 52, 10),
                ("reeds", 60, 10, 1)]
    r.enemies += [("skimmer", 30, 6), ("skimmer", 24, 14), ("hopper", 21, 28), ("hopper", 35, 28), ("dusk", 7, 6, 20, 2), ("dusk", 58, 6, 120, 3), ("snail", 50, 10)]
    r.open_doors()
    return r


def cliffs():
    """Up from ledge to ledge."""
    r = surface("cliffs", 2, 3, (12, 1), [("ship", "left", 2, 3, 1), ("ridge", "right", 0, 0, 0)], items=[(4, 27, R.ENERGY)])
    r.air(3, 0, 29, 42)
    r.air(0, 38, 3, 42)
    r.solid(20, 37, 32, 48)
    r.solid(8, 32, 17, 34)
    r.solid(18, 27, 25, 29)
    r.solid(3, 22, 14, 24)
    r.solid(3, 18, 10, 22)
    r.solid(11, 14, 16, 16)
    r.solid(19, 10, 32, 12)
    r.solid(3, 24, 8, 27)               # a pocket in the wall, closed with loose rock
    r.solid(3, 28, 10, 31)
    r.bomb(7, 27, 8, 28)
    r.solid(3, 0, 6, 9)
    r.air(29, 6, 32, 10)
    r.slope(19, 41, UP)
    r.decor += [("tree", 11.5, 42), ("reeds", 5, 42), ("small", 16, 42), ("reeds", 28, 37), ("boulder", 23, 37), ("reeds", 12, 32), ("marker", 22, 27), ("tree2", 7, 18), ("reeds", 12.5, 22), ("reeds", 24, 10), ("small", 28, 10)]
    r.enemies += [("hopper", 25, 37), ("snail", 13, 32), ("snail", 22, 27), ("snail", 24, 10), ("dusk", 14, 26, 0, 2), ("dusk", 25, 17, 80, 3)]
    r.open_doors()
    return r


def ridge():
    """Down through the gorge. Above it, rings on chains lead to an energy tank: a promise, until Samus can hold on to them."""
    r = surface("ridge", 3, 2, (14, 1), [("cliffs", "left", 0, 1, 0), ("mouth", "right", 1, 0, 1)], items=[(44, 8, R.ENERGY)])
    r.air(2, 0, 46, 28)
    r.solid(0, 10, 9, 32)
    r.solid(0, 0, 2, 6)
    r.air(0, 6, 2, 10)
    r.solid(9, 16, 13, 32)
    r.solid(13, 22, 17, 32)
    r.solid(9, 13, 11, 16)
    r.solid(13, 19, 15, 22)
    r.solid(17, 25, 19, 32)
    r.solid(16, 11, 21, 14)
    r.solid(18, 14, 20, 18)
    r.solid(25, 0, 36, 1)               # an arch, and two rings on chains under it
    r.hold((27, 8), (33, 8))
    r.solid(38, 9, 48, 13)
    r.solid(44, 13, 48, 22)
    r.solid(38, 26, 48, 32)
    r.slope(36, 27, UP, FULL)
    r.slope(37, 26, UP)
    r.solid(24, 23, 30, 25)
    r.air(46, 22, 48, 26)
    r.decor += [("tree2", 5, 10), ("reeds", 12, 16), ("small", 16, 22), ("reeds", 18.5, 11), ("stump", 41.5, 9), ("boulder", 21, 28), ("tree", 32.5, 28), ("reeds", 27, 23), ("reeds", 41, 26),
                ("small", 45, 26)]
    r.enemies += [("skimmer", 24, 4), ("skimmer", 25, 17), ("hopper", 22, 28), ("hopper", 33, 28), ("snail", 42, 26), ("snail", 26, 23), ("dusk", 30, 5, 0, 2)]
    r.open_doors()
    return r


def mouth():
    """Where the surface ends: up to the lake, or down through the throat into the sound of rain."""
    r = surface("mouth", 2, 3, (17, 1), [("ridge", "left", 1, 2, 1), ("lake", "right", 0, 0, 0), ("shaft", "right", 2, 0, 0)])
    r.air(2, 0, 30, 42)
    r.air(0, 22, 2, 26)
    r.solid(0, 26, 12, 48)
    r.solid(15, 21, 21, 23)
    r.solid(7, 16, 15, 18)
    r.solid(16, 12, 18, 15)
    r.solid(18, 10, 32, 13)
    r.solid(25, 13, 32, 28)
    r.slope(24, 13, FLIP | UP)
    r.air(30, 6, 32, 10)
    r.solid(12, 31, 17, 48)
    r.solid(22, 36, 27, 38)
    r.solid(28, 28, 32, 38)
    r.air(28, 38, 32, 42)
    r.slope(17, 41, DOWN)
    r.decor += [("marker", 3.5, 26), ("reeds", 9.5, 26), ("reeds", 18, 21), ("tree2", 24.5, 10), ("reeds", 10, 16), ("small", 14, 31), ("reeds", 24.5, 36), ("boulder", 23, 42), ("small", 28, 42)]
    r.enemies += [("hopper", 19, 21), ("snail", 23, 10), ("hopper", 24, 42), ("skimmer", 18, 27), ("snail", 6, 26), ("snail", 14, 31)]
    r.open_doors()
    return r


def lake():
    """A temple roof under the water, and behind its grate something cold and bright."""
    r = surface("lake", 3, 2, (19, 1), [("mouth", "left", 0, 1, 0)], items=[(33, 26, R.ICE_BEAM), (43, 10, R.ENERGY)], lava=232, fx="water")
    r.air(2, 0, 45, 29)
    r.solid(0, 10, 12, 32)
    r.air(0, 6, 2, 10)
    r.solid(0, 0, 3, 6)
    # the bed rises in low steps: without the Gravity Suit Samus hardly jumps under water, and she must always get out again
    for x0, x1, y in ((12, 15, 13), (15, 17, 15), (17, 19, 17), (19, 21, 19), (21, 22, 21), (22, 23, 23), (23, 24, 25), (24, 25, 27)):
        r.solid(x0, y, x1, 32)
    r.solid(40, 24, 41, 32)
    r.solid(41, 11, 48, 32)             # the island on the far side
    r.solid(23, 12, 27, 14)
    r.solid(29, 0, 39, 1)
    r.hold((31, 9), (37, 9))
    r.solid(27, 24, 40, 25)             # the roof
    r.solid(29, 23, 38, 24)
    r.solid(31, 22, 36, 23)
    r.solid(28, 25, 29, 29)
    r.solid(38, 25, 40, 29)
    r.solid(29, 27, 38, 29)
    r.grate(29, 25, 31, 27)
    r.solid(36, 25, 38, 27)
    r.decor += [("tree", 6.5, 10), ("reeds", 10.5, 10), ("reeds", 13.5, 13, 1), ("marker", 42, 11), ("reeds", 25, 12), ("reeds", 26.5, 29), ("small", 18, 17)]
    r.enemies += [("skimmer", 20, 5), ("skimmer", 38, 6), ("dusk", 25, 9, 0, 2), ("dusk", 34, 7, 60, 3), ("dusk", 6, 6, 130, 2), ("snail", 8, 10), ("snail", 25, 12)]
    r.open_doors()
    return r


def shaft():
    r = rain("shaft", 2, 4, (19, 3), [("mouth", "left", 0, 1, 2), ("save", "left", 2, 0, 0), ("gallery", "right", 3, 0, 0)], items=[(29, 24, R.HIJUMP)])
    r.air(3, 3, 29, 58)
    r.air(0, 6, 3, 10)
    r.solid(0, 10, 10, 13)
    r.solid(13, 16, 22, 18)
    r.solid(3, 21, 10, 24)
    r.solid(12, 27, 20, 29)
    r.solid(23, 32, 32, 35)
    r.solid(12, 37, 20, 39)
    r.solid(0, 42, 10, 45)
    r.air(0, 38, 3, 42)
    r.solid(12, 48, 21, 50)
    r.solid(24, 53, 32, 54)
    r.air(29, 54, 32, 58)
    r.solid(26, 20, 32, 30)             # behind the grate
    r.air(27, 23, 31, 26)
    r.grate(26, 23, 27, 26)
    r.solid(29, 25, 30, 26)
    r.solid(10, 12, 12, 14)             # steps: nowhere more than five blocks up
    r.solid(10, 23, 12, 25)
    r.solid(10, 44, 12, 46)
    r.slope(22, 33, FLIP | UP)
    r.slope(3, 57, DOWN)
    r.decor += [("bells", 6.5, 10), ("fangs", 20, 3), ("fangs", 12, 3), ("teeth", 18, 16), ("bells", 5.5, 21), ("bells", 27.5, 32), ("teeth", 15, 37), ("bells", 7.5, 42), ("bells", 17.5, 48),
                ("teeth", 8.5, 58), ("bells", 13, 58), ("teeth", 20.5, 58), ("fangs", 6, 24), ("fangs", 26, 35), ("fangs", 5, 45), ("fangs", 16, 29)]
    r.enemies += [("louse", 17, 16), ("louse", 15, 27), ("toad", 26, 32), ("louse", 15, 37), ("toad", 12, 58), ("leech", 25, 3), ("leech", 15, 29), ("leech", 17, 18), ("leech", 26, 35)]
    r.open_doors()
    return r


def save():
    r = rain("save", 1, 1, (18, 5), [("shaft", "right", 0, 0, 2)], still=True, fx="", station=(7, 10))
    r.air(3, 4, 13, 10)
    r.air(13, 6, 16, 10)
    r.slope(3, 4, FLIP | DOWN)
    r.slope(12, 4, FLIP | UP)
    r.decor += [("bells", 4.5, 10), ("fangs", 11, 4), ("small", 12, 10)]
    r.enemies += [("glim", 11, 7, 0, 2)]
    r.open_doors()
    return r


def gallery():
    r = rain("gallery", 3, 1, (21, 6), [("shaft", "left", 0, 1, 3), ("hub", "right", 0, 0, 1)])
    r.air(0, 6, 48, 10)
    r.air(3, 3, 45, 10)
    r.air(9, 10, 16, 12)
    r.air(21, 10, 24, 13)
    r.air(27, 10, 30, 13)
    r.solid(24, 9, 27, 15)
    r.solid(33, 3, 40, 6)
    r.solid(35, 6, 38, 7)
    r.slope(32, 3, FLIP | UP)
    r.slope(40, 3, FLIP | DOWN)
    r.slope(9, 11, DOWN)
    r.slope(15, 11, UP)
    r.slope(3, 3, FLIP | DOWN)
    r.slope(44, 3, FLIP | UP)
    r.decor += [("bells", 6, 10), ("fangs", 8, 3), ("fangs", 19, 3), ("teeth", 12.5, 12), ("bells", 18.5, 10), ("bells", 31.5, 10), ("fangs", 29, 3), ("teeth", 37, 10), ("bells", 42, 10), ("fangs", 42.5, 3)]
    r.enemies += [("leech", 11, 3), ("leech", 14, 3), ("toad", 19, 10), ("leech", 22, 3), ("louse", 31, 10), ("leech", 43, 3), ("toad", 42, 10)]
    r.open_doors()
    return r


def hub():
    """The heart of the cavern. The red hatch below asks for missiles, the frozen fall for warmth, the loose rock for bombs."""
    r = rain("hub", 3, 3, (24, 5), [("gallery", "left", 1, 2, 0), ("alcove", "right", 0, 0, 1), ("listener", "right", 2, 0, 0), ("roots", "left", 2, 2, 0)], items=[(5, 9, R.VARIA)], locks=(("left", 46, 38),))
    r.air(3, 3, 45, 42)
    r.air(0, 22, 3, 26)
    r.solid(0, 26, 13, 30)
    r.solid(16, 21, 21, 23)
    r.solid(22, 16, 29, 18)
    r.solid(29, 13, 31, 15)
    r.solid(0, 10, 18, 13)
    r.solid(0, 0, 10, 6)                # the cave behind the ice
    r.solid(5, 10, 6, 11)
    r.frozen.append((8, 6, 10, 10))
    r.solid(8, 6, 10, 10)
    r.solid(31, 10, 48, 13)
    r.air(45, 6, 48, 10)
    r.solid(17, 32, 27, 34)
    r.solid(13, 29, 16, 31)
    r.solid(30, 37, 37, 39)
    r.solid(41, 24, 48, 38)
    r.air(45, 38, 48, 42)
    r.solid(0, 30, 7, 38)
    r.air(0, 38, 3, 42)
    r.solid(3, 38, 5, 42)
    r.bomb(3, 40, 5, 42)
    r.slope(40, 25, FLIP | UP)
    r.decor += [("bells", 6, 26), ("bells", 13, 10), ("fangs", 14, 3), ("fangs", 25, 3), ("fangs", 36, 3), ("teeth", 18.5, 21), ("bells", 25, 16), ("teeth", 38, 10), ("bells", 43, 10), ("bells", 21, 32),
                ("teeth", 33, 37), ("bones", 36, 42), ("bells", 9.5, 42), ("teeth", 16.5, 42), ("teeth", 24, 42), ("fangs", 15, 13), ("fangs", 34, 13), ("fangs", 4.5, 13)]
    r.enemies += [("toad", 14, 10), ("louse", 22, 32), ("louse", 33, 37), ("toad", 27, 42), ("toad", 14, 42), ("leech", 20, 3), ("leech", 30, 3), ("leech", 18, 23), ("leech", 36, 13)]
    r.open_doors()
    return r


def alcove():
    """The Ledge Grip, and at once something to hold on to: two rings lead back over the room to the missiles."""
    r = rain("alcove", 2, 2, (27, 4), [("hub", "left", 1, 2, 0)], items=[(28, 15, R.GRIP), (4, 8, R.MISSILE)])
    r.air(3, 3, 29, 28)
    r.air(0, 22, 3, 26)
    r.solid(0, 26, 9, 32)
    r.solid(13, 22, 20, 24)
    r.solid(23, 16, 32, 18)
    r.solid(21, 18, 23, 20)
    r.hold((18, 12), (12, 8))
    r.solid(0, 9, 10, 13)
    r.solid(23, 26, 32, 32)
    r.slope(22, 27, UP)
    r.slope(9, 27, DOWN)
    r.decor += [("bells", 5.5, 26), ("fangs", 20, 3), ("fangs", 8, 3), ("teeth", 16, 22), ("bells", 25, 16), ("teeth", 16, 28), ("bells", 26.5, 26), ("bells", 2.5, 9), ("fangs", 5, 13), ("fangs", 26, 18)]
    r.enemies += [("toad", 27, 16), ("toad", 18, 28), ("leech", 13, 3), ("leech", 24, 3), ("leech", 27, 18)]
    r.open_doors()
    return r


def listener():
    """The first boss, see asm/listener.s: its three stones hang from the ceiling."""
    r = rain("listener", 2, 1, (27, 7), [("hub", "left", 0, 2, 2)], fx="", still=True)
    r.air(3, 3, 29, 13)
    r.air(0, 6, 3, 10)
    r.solid(3, 3, 8, 6)                 # a passage and a drop, no ledge: once the rocks shut it, nothing here is out of its reach
    r.solid(0, 10, 8, 13)
    r.decor += [("bones", 27, 13), ("teeth", 14, 13), ("fangs", 20, 3), ("fangs", 10, 3), ("teeth", 21, 13)]
    r.enemies += [("listener", 21, 11.4375), ("stone", 12.5, 3.875), ("stone", 18.5, 3.875), ("stone", 24.5, 3.875)]
    r.open_doors()
    return r


def roots():
    r = rain("roots", 3, 1, (21, 7), [("hub", "right", 0, 0, 2), ("maze", "left", 0, 1, 0)], fx="")
    r.air(0, 6, 48, 10)
    r.air(3, 4, 45, 10)
    r.solid(36, 4, 40, 9)               # for a ball
    r.solid(27, 4, 32, 7)
    r.solid(29, 7, 31, 10)
    r.bomb(29, 8, 31, 10)
    r.solid(14, 4, 23, 9)
    r.air(17, 7, 20, 9)
    r.slope(3, 4, FLIP | DOWN)
    r.slope(44, 4, FLIP | UP)
    r.decor += [("bells", 42.5, 10), ("fangs", 34, 4), ("teeth", 34, 10), ("bells", 25.5, 10), ("teeth", 11.5, 10), ("bells", 6.5, 10), ("fangs", 9, 4)]
    r.enemies += [("leech", 34, 4), ("toad", 34, 10), ("louse", 26, 10), ("toad", 11, 10), ("louse", 7, 10), ("leech", 25, 4), ("leech", 7, 4)]
    r.open_doors()
    return r


def maze():
    """Undergrowth: roots of the trees above have split the rock. A missile for those who look behind the loose stones."""
    r = rain("maze", 2, 2, (19, 7), [("roots", "right", 0, 0, 0), ("cistern", "left", 1, 1, 0)], items=[(28, 27, R.MISSILE)], fx="")
    r.air(3, 3, 29, 28)
    r.air(29, 6, 32, 10)
    r.solid(20, 10, 32, 13)
    r.solid(3, 15, 15, 18)
    r.solid(11, 10, 14, 15)
    r.solid(19, 19, 32, 23)
    r.solid(23, 23, 26, 28)
    r.bomb(23, 27, 26, 28)
    r.air(0, 22, 3, 26)
    r.solid(0, 26, 9, 32)
    r.slope(9, 27, DOWN)
    r.solid(3, 3, 8, 6)
    r.solid(11, 8, 14, 10)
    r.decor += [("bells", 23.5, 10), ("fangs", 17, 3), ("teeth", 26.5, 10), ("bells", 5.5, 15), ("teeth", 21, 19), ("fangs", 26, 13), ("fangs", 7, 18), ("bells", 5, 26), ("teeth", 16, 28), ("bells", 19.5, 28), ("small", 25, 19)]
    r.enemies += [("louse", 26, 10), ("toad", 23, 19), ("louse", 8, 15), ("toad", 17, 28), ("leech", 16, 3), ("leech", 22, 23), ("leech", 10, 18)]
    r.open_doors()
    return r


def cistern():
    """The great boss, see asm/undertow.s: a deep pool between two shores, ledges over them, and rings over the water."""
    r = rain("cistern", 2, 2, (17, 8), [("maze", "right", 0, 0, 1), ("chute", "left", 1, 1, 0)], items=[(1, 25, R.CHARGE)], lava=424, fx="water", still_back=True, front=27)
    r.air(3, 3, 29, 30)
    r.air(29, 6, 32, 10)
    r.solid(28, 10, 32, 13)
    r.solid(0, 20, 5, 22)
    r.air(0, 22, 5, 26)                 # the way out, shut with rocks
    r.solid(26, 20, 32, 22)
    r.solid(0, 26, 12, 32)
    r.solid(20, 26, 32, 32)
    r.solid(12, 28, 13, 30)
    r.solid(19, 28, 20, 30)
    r.solid(3, 3, 6, 8)
    r.solid(3, 8, 5, 12)
    r.hold((7, 13), (13, 13), (19, 13), (25, 13))
    r.decor += [("fangs", 10, 3), ("fangs", 16, 3), ("bells", 30, 10), ("bells", 3, 20), ("teeth", 27.5, 20), ("teeth", 26.5, 26), ("bells", 8.5, 26), ("bones", 16, 30), ("fangs", 30, 13), ("small", 23, 26)]
    r.enemies += [("undertow", 16, 37)] + [("clot", 16, 20)] * 3
    r.open_doors()
    return r


def chute():
    """Ice under a film of water: down in one long slide and a fall, and no way back up."""
    r = rain("chute", 2, 3, (15, 9), [("cistern", "right", 0, 0, 1), ("ice", "right", 2, 0, 1)], slippery=True, fx="")
    r.air(3, 3, 29, 42)
    r.air(29, 6, 32, 10)
    r.solid(23, 10, 32, 38)
    r.solid(12, 21, 23, 26)
    for i in range(11):
        r.solid(22 - i, 11 + i, 23, 12 + i)
    r.hill(22, 10, -1, 11)
    r.slope(12, 21, FULL)
    r.solid(16, 24, 23, 28)
    r.air(29, 38, 32, 42)
    r.solid(3, 34, 4, 48)
    r.hill(4, 34, 1, 8)
    for i in range(7):
        r.solid(3, 36 + i, 5 + i, 37 + i)
    r.decor += [("bells", 26, 10), ("fangs", 14, 3), ("fangs", 19, 3), ("fangs", 6, 3), ("teeth", 18, 42), ("bells", 25.5, 42), ("fangs", 20, 28)]
    r.enemies += [("glim", 19, 8, 0, 3), ("glim", 9, 15, 80, 2), ("glim", 8, 28, 40, 3), ("glim", 20, 35, 160, 2)]
    r.open_doors()
    return r


OPENING = [chute, ship, chasm, cliffs, ridge, mouth, lake, shaft, save, gallery, hub, alcove, listener, roots, maze, cistern]        # the slippery one first, see ICE_ROOMS
