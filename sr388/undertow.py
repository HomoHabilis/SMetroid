"""The Undertow, the great serpent of the rain cavern: a head as long as three of Samus, on a neck that asm/undertow.s bends.
The head looks to the right; its place is the middle of the skull, the neck joins it 40 pixels behind that."""
import numpy as np

import decor
from decor import finish
from noise import rgb
from relief import OFF, Relief

HIDE, BELLY, BONE, FLESH, EYE = 1, 2, 3, 4, 5
# black-green hide with cold light on it, a pale throat, teeth, the red inside of the mouth and one lit eye
COLOURS = rgb("000000", "04080c", "0a171d", "11272f", "1a3b42", "285457", "3e706c", "609083", "8db39c", "c3d6b4", "f2f2d8", "360d18", "741d2a", "b83f42",
              "ee8a6c", "ffe66a")
decor.RAMPS["undertow"] = {HIDE: [1, 1, 2, 2, 3, 4, 5, 6, 7, 8], BELLY: [2, 4, 5, 6, 7, 8, 9, 9], BONE: [2, 5, 7, 8, 9, 10, 10],
                           FLESH: [11, 11, 12, 12, 13, 13, 14, 14], EYE: [12, 14, 15, 15, 10]}


def done(r, seed, gain=.84, rough=.7):
    return finish(r, "undertow", gain, seed, rough)


def plates(r, spots, z, tint=0.):
    """Scales that lie over each other like tiles on a roof."""
    for i, (x, y, rx, ry) in enumerate(spots):
        q = ((r.x - x) / rx) ** 2 + ((r.y - y) / ry) ** 2
        r.put(np.where(q < 1, z + i * .5 + 4 * np.sqrt(np.clip(1 - q, 0, 1)), OFF), HIDE, np.where(q > .72, np.where(r.y < y, .14, -.30), tint))


def skull():
    """96 x 64 with the neck at (8, 38). The upper jaw is part of it."""
    r = Relief(96, 64, 48, 32)
    # a crest of spines with skin between them, swept back
    tips = [(-46, -27), (-34, -31), (-20, -30), (-6, -27)]
    feet = [(-26, -8), (-16, -12), (-6, -14), (6, -14)]
    for i in range(3):
        a, b, c, d = map(np.array, (feet[i], feet[i + 1], tips[i + 1], tips[i]))
        for t in np.linspace(0, 1, 12):
            p, q = a + (b - a) * t, d + (c - d) * t
            q = p + (q - p) * (1 - .34 * np.sin(np.pi * t))
            r.limb(p, q, 2.4, 1.2, -4, -5, FLESH, -.10 + .10 * (t > .5))
    for f, t in zip(feet, tips):
        r.horn([f, ((f[0] + t[0]) / 2 + 3, (f[1] + t[1]) / 2 - 1), t], 3, -1, BONE, -.05)
    # neck and the back of the skull
    r.ball(-36, 5, -2, 14, 17, 11, HIDE, -.04)
    r.ball(-20, 0, 0, 19, 17, 13, HIDE)
    r.limb((-12, -3), (30, 1), 14, 8.5, 2, 3, HIDE, .02)
    r.ball(34, 1.5, 3, 11.5, 7.6, 8, HIDE, .04)
    plates(r, [(-40, -4, 8, 8), (-38, 9, 8, 8), (-30, -8, 8, 7), (-28, 5, 9, 9), (-19, -11, 9, 7), (-17, 3, 9, 8), (-6, -12, 9, 6)], 8)
    # cheek bone, brow, ridge of the snout
    r.horn([(-24, 6), (-8, 11), (8, 4)], 5, 9, HIDE, .06)
    r.horn([(-12, -9), (2, -15), (17, -6)], 4.6, 13, HIDE, .10)
    r.horn([(14, -7), (28, -9), (42, -3)], 3, 9, HIDE, .08)
    for x, y in ((20, -3), (26, -2.4), (32, -2)):
        r.groove(np.hypot(r.x - x, (r.y - y) * 1.4) < 1.3, 1.6, .3)
    r.groove(((r.x - 39) / 2.6) ** 2 + ((r.y + 3) / 1.3) ** 2 < 1, 2.4, .5)         # nostril
    # the eye lies deep under the brow
    q = ((r.x - 6) / 5.4) ** 2 + ((r.y + 4.6 - (r.x - 6) * .12) / 3.4) ** 2
    r.put(np.where(q < 1.7, 15, OFF), HIDE, -.62)
    r.put(np.where(q < .72, 16 + 2 * np.sqrt(np.clip(1 - q, 0, 1)), OFF), EYE, np.where(np.abs(r.x - 7.4) < .8, -.9, .15))
    # gums and teeth of the upper jaw
    r.limb((-6, 9.5), (41, 8), 2.2, 1.8, 8, 9, FLESH, -.02)
    for i, x in enumerate(np.arange(-3, 43, 5.1)):
        long_ = [6, 9, 7, 10, 7, 9, 6, 12, 8, 6][i % 10]
        r.horn([(x, 8.6), (x + 1.4, 8.6 + long_ * .6), (x - .6, 8.6 + long_)], 1.9, 12, BONE, .10)
    r.horn([(43, 7), (46, 11), (43.5, 17)], 2.4, 13, BONE, .12)
    return done(r, 601)


def jaw(gape):
    """64 x 48, its hinge at (6, 8): shut it lies under the skull, open it shows the throat."""
    r = Relief(64, 48, 6, 8)
    c, s = np.cos(gape), np.sin(gape)
    at = lambda x, y: (x * c - y * s, x * s + y * c)
    if gape > .2:                                       # the throat glows between the jaws
        r.limb((-2, 2), (13, 2), 9, 8, -10, -10, FLESH, -.05)
        r.limb((10, 0), at(21, -5), 7, 3.5, -8, -7, FLESH, .16)
        for i in range(3):                              # skin stretched at the corner of the mouth
            r.limb((6 + i * 5, -7), at(8 + i * 6, -1), 1.6, 1.6, -1, 0, HIDE if i == 0 else FLESH, -.12)
        r.limb(at(4, -3), at(36, -5), 4, 1.8, -2, -1, FLESH, .06, (.4, .7))      # tongue
    r.limb(at(0, 2), at(44, 1), 7.4, 4.2, 0, 1, HIDE, -.05)
    r.limb(at(2, 6.4), at(38, 4.6), 5, 2.6, 1, 1, BELLY, -.12, (.16, .32, .48, .64, .8))
    r.limb(at(4, -3.2), at(45, -2.4), 1.9, 1.5, 4, 4, FLESH, -.04)
    for i, x in enumerate(np.arange(9, 47, 5.1)):
        long_ = [6, 8, 5, 9, 6, 8, 10, 6][i % 8]
        r.horn([at(x, -2.6), at(x + 1.4, -2.6 - long_ * .6), at(x - .4, -2.6 - long_)], 1.7, 6, BONE, .06)
    for x, y in ((12, 8), (24, 7)):                     # barbels under the chin
        r.horn([at(x, y), at(x - 4, y + 6), at(x - 11, y + 9)], 1.4, 2, HIDE, -.05)
    return done(r, 611)


def ring_(size, seed, up=False):
    """One joint of the neck, seen from the side: round, scales on the back, pale rings below, spines on top.
    up: a joint of a neck that rises, its back to the left."""
    r = Relief(size, size, size / 2, size / 2)
    if up:
        r.x, r.y = -r.y, r.x
    k = size / 48
    r.horn([(-4 * k, -14 * k), (-9 * k, -19 * k), (-17 * k, -22.5 * k)], 4.4 * k, 0, BONE, -.04)
    r.horn([(5 * k, -14 * k), (2 * k, -18 * k), (-4 * k, -22 * k)], 3.4 * k, 0, BONE, -.10)
    r.ball(0, 1 * k, 0, 21 * k, 19 * k, 15 * k, HIDE, -.02)
    plates(r, [(x * k, y * k, 8.5 * k, 7.5 * k) for x, y in ((-13, -3), (-9, -10), (-4, 0), (1, -11), (4, -3), (11, -8), (13, 1))], 12 * k, .02)
    for i in range(3):
        y = (9 + i * 4.2) * k
        r.put(np.where((np.abs(r.y - y) < 2.1 * k) & (np.hypot(r.x, r.y - k) < (19.5 - i * .5) * k), 13 * k - i * 2 - (r.x / (6 * k)) ** 2 * .5, OFF), BELLY, -.10 - .07 * i)
    return done(r, seed)


def spit(n):
    """A clot of foul water, two pictures."""
    r = Relief(16, 16, 8, 8)
    r.ball(0, 0, 0, 6.4 - n * .5, 5.8 + n * .6, 6, BELLY, .10)
    r.ball(-2, -2 + n, 5, 2.2, 1.8, 3, BONE, .2)
    r.ball(4 - n * 8, 5, 1, 2, 2, 2, BELLY)
    return done(r, 641 + n, .95, .4)


PARTS = {"skull": skull(), "shut": jaw(.06), "wide": jaw(.62), "coil": ring_(48, 621), "neck": ring_(32, 631), "coil_up": ring_(48, 625, True), "neck_up": ring_(32, 635, True), "spit0": spit(0), "spit1": spit(1)}
for _p in PARTS.values():                               # squares with next to nothing in them are not worth a sprite
    for _y in range(0, _p.shape[0], 16):
        for _x in range(0, _p.shape[1], 16):
            if 0 < (_p[_y:_y + 16, _x:_x + 16] > 0).sum() < 14:
                _p[_y:_y + 16, _x:_x + 16] = 0
# front to back, with the upper left corner of each part
FRAMES = {"shut": [("skull", -48, -32), ("shut", -14, 1)], "half": [("skull", -48, -34), ("wide", -16, -2)], "wide": [("skull", -48, -37), ("wide", -16, 2)],
          "coil": [("coil", -24, -24)], "neck": [("neck", -16, -16)], "coil_up": [("coil_up", -24, -24)], "neck_up": [("neck_up", -16, -16)], "spit0": [("spit0", -8, -8)], "spit1": [("spit1", -8, -8)]}


FRAMES |= {"top": FRAMES["coil"], "top_up": FRAMES["coil_up"]}        # the uppermost of the thick joints is drawn whole
HIDDEN = {"coil": lambda x, y: x == 8, "coil_up": lambda x, y: y == -24}


def compose(name, w=112, h=96):
    out = np.zeros((h, w), int)
    for part, x, y in reversed(FRAMES[name]):
        p = PARTS[part]
        a = out[h // 2 + y:h // 2 + y + p.shape[0], w // 2 + x:w // 2 + x + p.shape[1]]
        a[:] = np.where(p[:a.shape[0], :a.shape[1]] > 0, p[:a.shape[0], :a.shape[1]], a)
    return out


def sheet():
    from art import slices
    return slices(list(PARTS.values()))[0]


def maps():
    """Assembly source of the pictures, looking right and left. The clots have the game's own kind of sprite map. The head and
    the joints are drawn by draw_neck in undertow.s, which reads its tables from bank EF: q_, all sprites in blocks of 9, 6 or 4
    and then a 0, and for the sides of the screen c_, the same by columns. Their sprite maps are empty and followed by where the two are."""
    from art import slices
    cells = dict(zip(PARTS, slices(list(PARTS.values()))[1]))
    words = lambda s: "".join(f", ${v:04X}" for pair in s for v in pair)
    near, far = [], []
    for name, parts in FRAMES.items():
        m = [(x + px + PARTS[part].shape[1] // 2, y + py, 0x2100 | t | f) for part, x, y in parts for px, py, t, f in cells[part]]
        if name in HIDDEN:                              # the next joint covers that side: the game can only draw so many sprites
            m = [c for c in m if not HIDDEN[name](*c[:2])]
        for side in "rl":
            if side == "l":
                m = [(-x - 16, y, t ^ 0x4000) for x, y, t in m]
            if name.startswith("spit"):
                near.append(f"m_{name}_{side}: .word {len(m)}")
                near += [f"        .word ${0x8000 | x & 0x1FF:04X}\n        .byte ${y & 255:02X}\n        .word ${t:04X}" for x, y, t in m]
                continue
            near.append(f"m_{name}_{side}: .word 0, .loword(q_{name}_{side}), .loword(c_{name}_{side})")
            c = [((y + 48) << 8 | x + 56, t) for x, y, t in m]
            columns = {}
            for a, b in c:
                columns.setdefault(a & 255, []).append((a, b))
            far.append(f"q_{name}_{side}:")
            while c:
                n = next(n for n in (9, 6, 4) if len(c) - n in (0, 4, 6, 8, 9, 10) or len(c) - n > 11)
                far.append(f"        .word {n}" + words(c[:n]))
                c = c[n:]
            far.append(f"        .word 0\nc_{name}_{side}:")
            far += [f"        .word {len(col)}, {x}" + words(col) for x, col in columns.items()] + ["        .word 0"]
    return "\n".join(near + ['.segment "BANKEF"'] + far + ['.segment "BANKAC"']) + "\n"
