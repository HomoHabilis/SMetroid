"""What stands in the rooms of the opening: trees, reeds, boulders and marker stones above, bells of fungus, stone teeth and
bones below. Everything is lit like the walls and wears the room's colours; what Samus can walk through lies in shade."""
import functools

import numpy as np

from noise import BAYER, dither, fractal, noise, tiled
from relief import OFF, Relief

BODY, GREEN, GLOW = 1, 2, 3
# for each look: colours from shade to light of the three materials
RAMPS = {"surface": {BODY: [1, 2, 3, 4, 5, 6, 7, 8, 9], GREEN: [1, 11, 11, 12, 12, 13, 13, 14, 15], GLOW: [11, 12, 13, 14, 15, 15, 15, 15, 15]},
         "ice": {BODY: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], GREEN: [1, 3, 5, 7], GLOW: [2, 14, 14, 15, 15, 12, 13]},
         "lava": {BODY: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], GREEN: [1, 3, 5, 7], GLOW: [2, 15, 14, 14, 13, 13, 12]},
         "ruins": {BODY: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], GREEN: [1, 12, 13, 14], GLOW: [2, 12, 13, 14, 15, 15, 11]},
         "rain": {BODY: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], GREEN: [1, 2, 13, 13, 14, 14, 8, 9], GLOW: [3, 14, 6, 15, 15, 11, 12, 12]}}


def finish(r, look, gain=.8, seed=0, rough=.8):
    k = r.k
    g = lambda size, s: noise(r.w * k, r.h * k, max(r.w // size, 1), max(r.h // size, 1), seed + s) - .5
    r.z = np.where(r.z > OFF, r.z + (g(5, 1) * 1.5 + g(3, 2) * 1.1) * rough - 1.3 * rough * (np.abs(g(9, 4) + .5 * g(4, 5)) < .015), r.z)
    v, kind, edge, cover = r.light(ambient=.18, diffuse=.72, shine=.2)
    d = tiled(BAYER, r.h, r.w)
    out = np.zeros(v.shape, int)
    for m, ramp in RAMPS[look].items():
        ramp = np.array(ramp)
        q = v * (gain if m != GLOW else 1.05) * (len(ramp) - 1) + d * .7
        out = np.where(kind == m, ramp[np.clip(np.rint(q), 0, len(ramp) - 1).astype(int)], out)
    out = np.where(edge > .45, 1, out)
    return np.where(cover > .5, out, 0)


def tree(look, tall=128, lean=1, seed=1):
    """An old tree that the wind has bent, with flat clouds of moss for leaves. 112 wide."""
    r = Relief(112, tall, 56, tall, k=3)
    rng = np.random.default_rng(seed)
    path = [np.array([-lean * 8., 0]), np.array([-lean * 5., -tall * .25]), np.array([lean * 4., -tall * .46]), np.array([lean * 3., -tall * .66]), np.array([lean * 12., -tall * .80])]
    thick = [7.5, 5.6, 4.6, 3.6, 2.4]
    for a, b, p, q in zip(path, path[1:], thick, thick[1:]):
        r.limb(a, b, p, q)
    for s in (-1, -.45, .5, 1):
        r.horn([path[0] + [0, -9], path[0] + [s * 9, -5], path[0] + [s * 19, 1]], 4.2, -1)
    clouds = [(path[4] + [lean * 4, -5], 25, 8)]
    for at, dx, dy, rx in ((2, -26, -14, 19), (3, 27, -8, 20), (3, -20, -16, 16)):
        end = path[at] + [lean * dx, dy]
        r.horn([path[at], path[at] + [lean * dx * .5, dy * .2], end], 3, 0)
        clouds.append((end + [lean * dx * .1, -4], rx, 7))
    for (cx, cy), rx, ry in clouds:
        for i in range(13):
            u = rng.uniform(-1, 1)
            r.ball(cx + u * rx * .8, cy + rng.uniform(-.5, .5) * ry + abs(u) * 2, 5 + rng.uniform(0, 3), rng.uniform(5, 8), rng.uniform(3, 4.6), 4, GREEN, rng.uniform(-.10, .08))
    out = finish(r, look, .78, seed)
    # threads hang from the leaves
    under = np.zeros(out.shape, bool)
    green = np.isin(out, [11, 12, 13, 14])
    under[1:] = green[:-1] & (out[1:] == 0)
    for y, x in zip(*np.nonzero(under)):
        if (x * 7 + y) % 11 == 0:
            for i in range(4 + (x * 5) % 9):
                if y + i < tall and out[y + i, x] == 0:
                    out[y + i, x] = 11 if i % 4 else 12
    return out


def reeds(look, w=48, h=48, seed=3):
    """Tall stalks with ringed heads."""
    r = Relief(w, h, w / 2, h, k=4)
    rng = np.random.default_rng(seed)
    for i in range(9):
        x = (i - 4) * w / 11 + rng.uniform(-1.5, 1.5)
        up, tip = rng.uniform(.45, .92) * h * (1.1 - abs(i - 4) * .09), (i - 4) * 1.6 + rng.uniform(-3, 3)
        z = rng.uniform(-4, 4)
        r.horn([(x, 1), (x + tip * .1, -up * .6), (x + tip, -up)], 1.5, z, GREEN, -.05 + z * .02)
        if i % 2 == 0:
            r.limb((x + tip * .8, -up * .86), (x + tip * 1.08, -up - 3), 2.2, 1.5, z, z, BODY, .08, (.3, .65))
    for i in range(7):
        x = (i - 3) * w / 9
        r.horn([(x, 1), (x + rng.uniform(-5, 5), -h * .22), (x + rng.uniform(-9, 9), -h * .30)], 1.6, 4, GREEN, 0)
    return finish(r, look, .95, seed, .2)


def boulder(look, w=64, h=32, seed=5):
    r = Relief(w, h, w / 2, h)
    for x, y, rx, ry, z in ((-10, -5, 18, 17, 0), (13, -3, 14, 12, 2), (-22, -1, 8, 8, 3), (2, -1, 9, 7, 6), (25, 0, 6, 6, 1)):
        r.ball(x * w / 64, y * h / 32, z, rx * w / 64, ry * h / 32, 9)
    for x, y, rx in ((-11, -20, 10), (13, -13, 8), (-3, -17, 7)):
        r.ball(x * w / 64, y * h / 32, 9, rx * w / 64, 2.8, 4, GREEN)
    return finish(r, look, .85, seed, 1.2)


def marker(look, h=80, seed=7, broken=False):
    """A standing stone with a spiral and three eyes cut into it, left by whoever built the temples."""
    r = Relief(48, h, 24, h)
    half = 11 + 2.5 * (-r.y / h)
    top = -h + 5 + np.abs(r.x) * .35 if not broken else -h * .72 + r.x * .8 + 2 * np.sin(r.x)
    r.put(np.where((np.abs(r.x) < half) & (r.y > top), 6 - np.clip(np.abs(r.x) - half + 3, 0, 3) - np.clip(top + 3 - r.y, 0, 3), OFF))
    r.limb((-17, -3), (17, -3), 3.6, 3.6, 5, 5)
    r.limb((-14, -9), (14, -9), 2, 2, 5, 5)
    q = np.hypot(r.x, r.y + h * .56)
    a = np.arctan2(r.y + h * .56, r.x)
    r.groove((np.abs((q - a * 1.1) % 6.9 - 3) < .7) & (q < 8.4), 1.6, .3)
    for i in range(3):
        r.groove(np.hypot(r.x, (r.y + h * .32 - i * 5.5) * 1.6) < 2.4, 1.6, .35)
    for x, y, rx in ((-9, -14, 5), (8, -h * .7, 5), (-6, -h + 8, 6)):
        r.ball(x, y, 6, rx, 2.2, 3, GREEN)
    return finish(r, look, .82, seed)


def bells(look, w=64, h=64, seed=11):
    """Fungus: ribbed stalks that carry bells, lit from inside at the rim."""
    r = Relief(w, h, w / 2, h)
    for x, up, size, bend, z in ((-17, 30, 9, -5, 0), (15, 40, 10, 5, 1), (-3, 52, 13, 3, 4), (24, 17, 6, 3, 5), (-26, 14, 5, -2, 5)):
        r.horn([(x * .5, 1), (x * .6, -up * .6), (x + bend, -up)], 3.2 + size * .08, z)
        cx, cy = x + bend, -up
        q = (r.x - cx) / size
        y = (r.y - cy) / size
        bell = (np.abs(q) < .55 + .45 * np.clip((y + .8) / 1.25, 0, 1) ** .7) & (y > -.85 + .3 * q * q) & (y < .48 + .10 * np.cos(q * 9))
        r.put(np.where(bell, z + 5 + size * .7 * np.sqrt(np.clip(1.05 - q * q, 0, 1)) + .7 * np.cos(q * 11), OFF), BODY, .10)
        r.put(np.where(bell & (y > .22), z + 7 + size * .7 * np.sqrt(np.clip(1.05 - q * q, 0, 1)), OFF), GLOW, .1)
        r.ball(cx, cy + size * .62, z + 3, size * .28, size * .26, 3, GLOW, .25)
    return finish(r, look, .78, seed, .3)


def teeth(look, w=64, h=64, seed=13):
    """Stone teeth that stand on the ground; turned over they hang from the ceiling."""
    r = Relief(w, h, w / 2, h)
    for x, up, half, tip, z in ((-19, .55, 6, -3, 1), (-6, .97, 9, 2, 3), (11, .72, 7.5, 4, 5), (22, .36, 5, 3, 6), (-27, .25, 4, -2, 6)):
        n = 7
        for i in range(n):
            a, b = i / n, (i + 1) / n
            p = lambda t: (x * w / 64 + tip * t ** 1.4, 1 - up * h * t)
            r.limb(p(a), p(b), half * (1 - a) ** .85 + .6, half * (1 - b) ** .85 + .5, z, z, BODY, .10 * (i % 2) - .03)
    return finish(r, look, .80, seed, .9)


def bones(look, w=112, h=64, seed=17):
    """What the hunter below has left: ribs and a long skull."""
    r = Relief(w, h, w / 2, h)
    for i in range(6):
        x, up = -38 + i * 12, 46 - abs(i - 2.2) * 6.5
        r.horn([(x, -3), (x - 9, -up * .7), (x + 8, -up)], 3, i * .5, BODY, .12)
        r.horn([(x + 5, -3), (x + 14, -up * .5), (x + 15, -up * .8)], 2.2, -5, BODY, -.10)
        r.ball(x + 2, -3, 2, 6, 4.4, 5, BODY, .02)
    r.ball(41, -9, 3, 11, 8, 7, BODY, .12)
    r.limb((45, -5), (56, -3), 4.4, 2.4, 4, 4, BODY, .12)
    r.groove(np.hypot(r.x - 38, (r.y + 10) * 1.2) < 3, 4, .5)
    r.groove(np.hypot(r.x - 47, (r.y + 8) * 1.4) < 1.8, 3, .5)
    return finish(r, look, .9, seed, .5)


PICTURES = {"tree": tree, "tree2": functools.partial(tree, tall=96, lean=-1, seed=2), "reeds": reeds, "boulder": boulder, "marker": marker, "stump": functools.partial(marker, broken=True),
            "bells": bells, "teeth": teeth, "fangs": lambda look: teeth(look)[::-1], "bones": bones,
            "small": functools.partial(boulder, w=32, h=16, seed=6)}


@functools.lru_cache(None)
def picture(kind, look):
    return PICTURES[kind](look)


def bars(out, x0, y0, x1, y1, look):
    """An old grate in the rock: one sees through it, but does not pass."""
    ramp = RAMPS[look][BODY]
    y, x = np.mgrid[y0 * 16:y1 * 16, x0 * 16:x1 * 16]
    q = x % 8
    v = np.select([q == 2, q == 3, q == 4, q == 5], [ramp[7], ramp[8], ramp[5], 1], 0)
    k = y % 32
    v = np.select([k == 13, k == 14, k == 15, k == 16, k == 17], [ramp[8], ramp[7], ramp[5], ramp[3], 1], v)
    v = np.where((k >= 13) & (k < 17) & (q == 3), ramp[-1], v)
    out[y0 * 16:y1 * 16, x0 * 16:x1 * 16] = v


def frozen(out, x0, y0, x1, y1):
    """A waterfall that froze: clear columns of ice, something pale behind them."""
    h, w = (y1 - y0) * 16, (x1 - x0) * 16
    y, x = np.mgrid[:h, :w] + .5
    v = np.zeros((h, w))
    rng = np.random.default_rng(405)
    for i in rng.permutation(w // 4 + 1):               # icicle beside icicle, grown together
        cx, half, end = i * 4 + rng.uniform(-1, 1), rng.uniform(2.4, 4.6), h * rng.uniform(.8, 1.4)
        q = (x - cx) / (half * np.clip(1.5 - y / end, .15, 1) + .1)
        ring = .10 * (((y + i * 5) % 11) < 2)
        v = np.where(np.abs(q) < 1, .72 - .30 * q - .34 * np.abs(q) ** 3 + .22 * (np.abs(q + .45) < .16) - ring, np.maximum(v, .12))
    a = out[y0 * 16:y1 * 16, x0 * 16:x1 * 16]
    a[:] = dither(np.clip(v, 0, 1), 3, 12, .4)
    a[(a == 8) | (a == 7) & (tiled(fractal(64, 64, 6, 4, 404, 2), h, w) > .5)] = 15


def loose(look):
    """A block of cracked rubble, 16 x 16: it gives way to a bomb."""
    r = Relief(16, 16, 8, 8)
    for x, y, rx, ry, z in ((-4, -4, 5, 4.4, 0), (4, -4.5, 4.4, 4, 1), (-4.5, 3.5, 4.2, 4.6, 1), (3.5, 3.6, 5, 4.6, 0), (0, 0, 3, 3, 3)):
        r.ball(x, y, z, rx, ry, 4)
    out = finish(r, look, 1.05, 19, .8)
    return np.where(out == 0, 1, out)


def gate(look, sign):
    """A sealed door of the builders, 32 x 64, with the sign of what opens it: a bolt (Flash Shift), a flame (Varia Suit)
    or a wheel (Spider Ball). It leads into the greater part of an area."""
    r = Relief(32, 64, 16, 32)
    e = np.maximum(np.abs(r.x) - 15.5, np.abs(r.y) - 31.5)
    r.put(np.where(e < 0, 3 + np.minimum(-e, 3), OFF))
    r.groove(np.abs(np.maximum(np.abs(r.x) - 10.5, np.abs(r.y) - 26.5)) < .8, 2, .35)
    for s in (-1, 1):
        for y in (-22, -14, 14, 22):                    # bars across the two leaves
            r.limb((s * 2, y), (s * 9, y), 1.7, 1.7, 6, 6, BODY, .06)
    r.groove(np.abs(r.x) < .6, 2.5, .4)
    q = np.hypot(r.x, r.y)
    r.put(np.where(q < 9.6, 8 + 1.5 * np.sqrt(np.clip(1 - (np.abs(q - 8) / 1.8) ** 2, 0, 1)) * (q > 6), OFF), BODY, np.where(q < 6.4, -.42, .08))
    if sign == "bolt":
        for a, b in (((2.4, -5.4), (-2.6, .8)), ((-2.6, .4), (2.8, -.4)), ((2.6, -.8), (-2.4, 5.4))):
            r.limb(a, b, 1.2, 1.2, 10, 10, GLOW, .25)
    elif sign == "flame":
        for x, up in ((-3, 2.5), (0, 5.6), (3, 3)):
            r.horn([(x, 4.6), (x * 1.5 + 1, 0), (x * .5, -up)], 2, 10, GLOW, .25)
    else:
        for i in range(6):
            a = i * np.pi / 3
            r.limb((2 * np.cos(a), 2 * np.sin(a)), (5.4 * np.cos(a), 5.4 * np.sin(a)), 1.1, .9, 10, 10, GLOW, .2)
        r.ball(0, 0, 10, 2.4, 2.4, 2, GLOW, .3)
    return finish(r, look, .95, 29, .7)


def ring(look):
    """A handhold: a worn ring of metal, 16 x 16."""
    r = Relief(16, 16, 8, 8, k=6)
    q = np.hypot(r.x, r.y - .8)
    r.put(np.where(np.abs(q - 4.6) < 1.9, 4 + np.sqrt(np.clip(1.9 ** 2 - (q - 4.6) ** 2, 0, None)) * 1.6, OFF), GLOW, -.05)
    r.limb((0, -8), (0, -5), 1.3, 1.3, 6, 6, BODY, .1)
    return finish(r, look, 1.1, 23, .2)


def chain(out, x, y0, y1, m, look):
    """Links down to a ring, from the rock above it."""
    ramp = RAMPS[look][BODY]
    rows = [".58.", "5..8", "5..7", "5..7", "3..6", ".36.", ".57.", ".57."]
    for y in range(y0, y1):
        for i, c in enumerate(rows[y % 8]):
            if c != "." and not m[y, x - 2 + i]:
                out[y, x - 2 + i] = ramp[int(c)]


def gates(out, room):
    out = np.asarray(out, int).copy()
    for x, y, sign in room.gates:
        out[y * 16:y * 16 + 64, x * 16:x * 16 + 32] = gate(room.look, sign)
        room.care.append((x * 16, y * 16, x * 16 + 32, y * 16 + 64))
    return out.astype(np.uint8)


def standing(out, m, room):
    """Everything of the room that is no wall."""
    look = room.look
    out = gates(out, room)
    h, w = out.shape
    out = np.asarray(out, int).copy()
    for kind, x, row, *turn in room.decor:
        pic = picture(kind, look)
        if turn:
            pic = pic[:, ::-1]
        ph, pw = pic.shape
        x0 = (int(x * 16) - pw // 2 + 8) // 16 * 16          # pictures that repeat share their blocks
        y0 = row * 16 if kind == "fangs" else row * 16 - ph
        for y in range(max(0, y0), min(h, y0 + ph)):
            a = max(0, x0), min(w, x0 + pw)
            line = pic[y - y0, a[0] - x0:a[1] - x0]
            free = ~m[y, a[0]:a[1]]
            out[y, a[0]:a[1]] = np.where((line > 0) & free, line, out[y, a[0]:a[1]])
        if kind != "reeds":
            room.care.append((max(0, x0), max(0, y0), min(w, x0 + pw), min(h, y0 + ph)))
    for x, y in room.holds:
        above = np.flatnonzero(m[:y * 16, x * 16 + 8])
        chain(out, x * 16 + 8, above[-1] + 1 if len(above) else 0, y * 16, m, look)
        out[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = ring(look)
        room.care.append((x * 16, y * 16, x * 16 + 16, y * 16 + 16))
    for a in room.bars:
        bars(out, *a, look)
    for a in room.frozen:
        frozen(out, *a)
    for x0, y0, x1, y1 in room.loose:
        out[y0 * 16:y1 * 16, x0 * 16:x1 * 16] = np.tile(loose(look), (y1 - y0, x1 - x0))
    for x, y, _ in room.items:                          # the item itself is drawn by the game
        out[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = 0
    return out.astype(np.uint8)
