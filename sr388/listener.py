"""The Listener: blind and long, it hunts by sound. Drawn in parts (trunk, heads, legs) that its frames put together.
It looks to the right; its place is the middle of its trunk, 28 pixels over the ground."""
import numpy as np

from decor import finish
from noise import rgb
from relief import OFF, Relief

HIDE, LEG, SOFT, BONE = 1, 4, 3, 2
# pale hide in cold light, teal shade, and what is soft inside: the ears and the throat
COLOURS = rgb("000000", "05080b", "0f171c", "1c2a30", "2e4045", "46595b", "637672", "85958a", "a9b3a2", "cfd3be", "f0efda", "3a1420", "74283a", "b04a58",
              "e08a84", "8ad8d4")
RAMP = {HIDE: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], LEG: [1, 1, 2, 3, 4, 5, 6, 7], SOFT: [1, 11, 11, 12, 12, 13, 13, 14, 10], BONE: [2, 4, 6, 7, 8, 9, 10, 10]}


def done(r, seed, gain=.82, rough=.8):
    import decor
    decor.RAMPS["listener"] = RAMP
    return finish(r, "listener", gain, seed, rough)


def trunk():
    """64 x 48: humped back of overlapping plates, ribs under a thin skin."""
    r = Relief(64, 48, 32, 28)
    for i in range(9):                                  # ribs shine through
        x = -20 + i * 4.8
        r.horn([(x, -6), (x + 5, 4), (x + 1, 11 - abs(i - 4) * .8)], 2.6, 2, HIDE, -.10 - .05 * (i % 2))
    r.ball(-2, 1, -3, 27, 12, 9, LEG, -.05)
    for i, (x, y, rx, ry) in enumerate(((-27, 1, 6, 6), (-21, -2.5, 8, 8), (-13, -6, 9.5, 9.5), (-4, -8, 10, 10), (6, -7.5, 10, 9.6), (15, -5, 9.5, 9.2), (23, -2.5, 8.5, 8.4))):
        q = ((r.x - x) / rx) ** 2 + ((r.y - y) / ry) ** 2
        r.put(np.where((q < 1) & (r.y < y + ry * .55), 4 + i * 1.3 + 6 * np.sqrt(np.clip(1 - q, 0, 1)), OFF), HIDE, np.where((r.x > x) & (q > .74), np.where(q > .88, -.5, .16), .02))
    for i, (x, y) in enumerate(((-20, -10), (-12, -15), (-3, -17.6), (7, -16.6), (16, -13.4))):     # spines
        r.horn([(x, y + 3), (x - 3, y - 3), (x - 8, y - 6 - (i == 2) * 2)], 2.1, 13 + i, BONE, .05)
    r.horn([(-28, 2), (-32, 6), (-31.5, 12)], 4, 2, HIDE, -.05)
    return done(r, 501)


def head(kind):
    """48 x 48, the neck enters at (6, 28). shut: ears folded; open: they fan out; jaws: at a run; limp: stunned."""
    r = Relief(48, 48, 6, 28)
    tilt = {"shut": .10, "open": -.30, "jaws": .06, "limp": .52}[kind]
    c, s = np.cos(tilt), np.sin(tilt)
    at = lambda x, y: np.array([x * c - y * s, x * s + y * c])
    # ears first: fans of thin bones with soft skin between them
    fans = {"shut": (2.95, 3.35, 15), "open": (3.75, 5.75, 23), "jaws": (3.1, 3.7, 16), "limp": (1.7, 2.4, 14)}[kind]
    root = at(11, -5)
    for near in (0, 1):
        a0, a1, long_ = fans
        z = 9 if near else -9
        off = np.array([0, 0]) if near else np.array([5, -1])
        n = 6
        tips = [root + off + long_ * (1 - .10 * abs(i - 3)) * np.array([np.cos(a), np.sin(a)]) for i in range(n) for a in [a0 + (a1 - a0) * i / (n - 1)]]
        a = np.arctan2(r.y - root[1] - off[1], r.x - root[0] - off[0]) % (2 * np.pi)
        d = np.hypot(r.x - root[0] - off[0], r.y - root[1] - off[1])
        k = np.clip((a - a0) / (a1 - a0) * (n - 1), 0, n - 1)
        web = (a > a0) & (a < a1) & (d < long_ * (.84 + .10 * np.cos(k * 2 * np.pi)))
        r.put(np.where(web, z + 1.2 * np.cos(k * 2 * np.pi), OFF), SOFT, (.06 if near else -.16) + .10 * (d / long_ - .5))
        for tip in tips:
            r.limb(root + off, tip, 1.5, .8, z + 1.5, z + 1.5, HIDE, .04 if near else -.12)
    # neck, skull, snout
    for i in range(4):
        r.ball(*(at(9, 0) * i / 3), i * 1.2, 9 - i * .6, 8.6 - i * .6, 6, HIDE, .03 * (i % 2) - .04)
    r.ball(*at(12, -1), 4, 10, 7.6, 7, HIDE, .05)
    r.limb(at(14, -1.5), at(29, .5), 6.4, 3.4, 5, 6, HIDE, .06, (.35, .6))
    gape = {"shut": .10, "open": .18, "jaws": .62, "limp": .30}[kind]
    b = lambda x, y: at(12 + x * np.cos(gape) - y * np.sin(gape), 4 + x * np.sin(gape) + y * np.cos(gape))
    r.limb(b(0, 0), b(15, 0), 3.6, 2.0, 2, 3, HIDE, -.10)
    if gape > .15:
        r.limb(at(15, 4.5), at(24, 5), 2.2, 1.4, 1, 1, SOFT, -.05)
    for i in range(5):
        x = 17 + i * 2.8
        r.horn([at(x, 3.4), at(x + .3, 5.4), at(x - .4, 7.4 + (i % 2))], 1.05, 9, BONE, .10)
        r.horn([b(5 + i * 2.4, -.6), b(5.2 + i * 2.4, -2.4), b(4.8 + i * 2.4, -4 - (i % 2))], .95, 5, BONE, .05)
    for i in range(3):                                  # pits where eyes might have been, long closed
        r.groove(np.hypot(r.x - at(17 + i * 3.4, -3.6 + i * .5)[0], (r.y - at(17 + i * 3.4, -3.6 + i * .5)[1]) * 1.6) < 1.2, 1.3, .3)
    return done(r, 511 + len(kind), .86, .5)


def limb_pic(front, pose):
    """32 x 32 with the shoulder at (12, 4), the ground at 31: a digging claw in front, a bent leg behind. pose 0..2."""
    r = Relief(32, 32, 12, 4)
    knee, foot = {(1, 0): ((6, 11), (2, 25)), (1, 1): ((9, 8), (12, 24)), (1, 2): ((1, 12), (-6, 25)),
                  (0, 0): ((-6, 9), (-1, 25)), (0, 1): ((3, 10), (6, 24)), (0, 2): ((-8, 8), (-9, 25))}[front, pose]
    r.ball(0, 0, 2, 6, 6, 5, HIDE, .03)
    r.limb((0, 0), knee, 5, 3.6, 1, 2, HIDE, .02, (.8,))
    r.limb(knee, foot, 3.4, 2.4, 2, 2, HIDE, -.04, (.12, .6))
    for i in range(3 if front else 2):
        x = foot[0] + i * 3 - 1
        r.horn([(x, foot[1] - .5), (x + 3, foot[1] - 1.5), (x + (6 if front else 4), foot[1] + 2.2)], 1.8, 5 - i, BONE, .06)
    return done(r, 521 + pose, .80, .5)


def rock():
    """A great loose stone, 32 x 32."""
    r = Relief(32, 32, 16, 16)
    for x, y, rx, ry, z in ((-4, -5, 10, 9, 0), (6, -4, 8.5, 8.6, 2), (-1, 5, 9.5, 9, 3), (-9, 3, 5.5, 6.5, 2), (8, 6, 6, 5.5, 3)):
        r.ball(x, y, z, rx, ry, 7, HIDE, 0)
    return done(r, 531, .72, 1.6)


def bits():
    """Splinters of it: 16 x 16."""
    r = Relief(16, 16, 8, 8)
    r.ball(-2, 0, 0, 5, 4.4, 4, HIDE)
    r.ball(3, 2, 1, 3.6, 3, 3, HIDE)
    return done(r, 541, .75, 1.)


PARTS = {"trunk": trunk(), **{k: head(k) for k in ("shut", "open", "jaws", "limp")}, **{f"{'fore' if f else 'hind'}{p}": limb_pic(f, p) for f in (1, 0) for p in range(3)}}
for _p in PARTS.values():                               # squares with next to nothing in them are not worth a sprite
    for _y in range(0, _p.shape[0], 16):
        for _x in range(0, _p.shape[1], 16):
            if 0 < (_p[_y:_y + 16, _x:_x + 16] > 0).sum() < 13:
                _p[_y:_y + 16, _x:_x + 16] = 0
# where a part's upper left corner lies from the middle of the creature
AT = {"trunk": (-32, -28), "fore": (8, -3), "hind": (-32, -3)}
HEAD = (18, -34)


def frame(head, fore, hind, dy=0, far=(1, 1), hx=0, hy=0):
    """Front to back: near legs, head, trunk, far legs."""
    legs = [(f"fore{fore}", AT["fore"][0], AT["fore"][1]), (f"hind{hind}", AT["hind"][0], AT["hind"][1])]
    back = [(f"fore{far[0]}", AT["fore"][0] + 7, AT["fore"][1]), (f"hind{far[1]}", AT["hind"][0] + 9, AT["hind"][1])]
    return legs + [(head, HEAD[0] + hx, HEAD[1] + dy + hy), ("trunk", AT["trunk"][0], AT["trunk"][1] + dy)] + back


FRAMES = {"stand": frame("shut", 0, 0), "listen": frame("open", 0, 0, 0, hy=-1),
          "walk1": frame("shut", 1, 2, 0, (2, 1)), "walk2": frame("shut", 2, 1, 1, (1, 2)),
          "run1": frame("jaws", 1, 2, 2, (0, 0), 2), "run2": frame("jaws", 0, 0, 0, (2, 1), 3), "run3": frame("jaws", 2, 1, 1, (1, 2), 2),
          "rear": frame("jaws", 1, 2, -3, (1, 0), 0, -6), "down": frame("limp", 1, 2, 6, (1, 2), -1, 4)}


def compose(name):
    out = np.zeros((88, 128), int)
    for part, x, y in reversed(FRAMES[name]):
        p = PARTS[part]
        a = out[48 + y:48 + y + p.shape[0], 56 + x:56 + x + p.shape[1]]
        a[:] = np.where(p > 0, p, a)
    return out


STONES = [np.pad(rock(), ((0, 0), (0, 0))), np.pad(bits(), ((0, 16), (0, 16)))]


def sheet():
    from art import slices
    return slices(list(PARTS.values()))[0]


def maps():
    """Assembly source of the sprite maps, looking right and left."""
    from art import slices
    cells = dict(zip(PARTS, slices(list(PARTS.values()))[1]))
    out = []
    for name, parts in FRAMES.items():
        m = [(x + px + PARTS[part].shape[1] // 2, y + py, t, f) for part, x, y in parts for px, py, t, f in cells[part]]
        for side in "rl":
            out.append(f"m_{name}_{side}: .word {len(m)}")
            for x, y, t, f in m:
                if side == "l":
                    x, f = -x - 16, f ^ 0x4000
                out.append(f"        .word ${0x8000 | x & 0x1FF:04X}\n        .byte ${y & 255:02X}\n        .word ${0x2100 | t | f:04X}")
    for i, m in enumerate(slices(STONES)[1]):
        out.append(f"m_stone{i}: .word {len(m)}")
        out += [f"        .word ${0x8000 | (x + 8 * i) & 0x1FF:04X}\n        .byte ${(y - 16 + 8 * i) & 255:02X}\n        .word ${0x2100 | t | f:04X}" for x, y, t, f in m]
    return "\n".join(out) + "\n"


def stone_sheet():
    from art import slices
    return slices(STONES)[0]
