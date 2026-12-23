"""The fire plant of the lava cave: a charred growth whose roots grip the rock. It opens over embers and spits them.
Looks right. The colours are those of the cave's rock (terrain.STONE), so that it belongs to it; 11 to 15 are embers."""
import numpy as np

from noise import BAYER, noise, tiled
from relief import OFF, Relief

W, H = 48, 48
WALL = 10                                               # the picture reaches this far into the rock
BARK, SCALE, ROOT, CORE = range(1, 5)
FRAMES = [(0, 0., 0.), (1, .06, .35), (2, .35, .7), (3, .8, .95), (0, 1., 1.35)]     # sway, how far it is open, glow


def bud(r, lift, back, gape):
    """A blunt bud of thick scales in rows, like an artichoke, that curl back from the embers."""
    r.ball(4 + back / 2, lift, -3, 9, 10, 8, BARK)
    r.ball(12 + back, lift, -1, 4 + 4 * gape, 5 + 5 * gape, 8, CORE)
    for ring, (x0, long, n) in enumerate(((12, 9, 3), (8.5, 9, 4), (5, 8.5, 5), (1.5, 8, 6))):
        wide = 10.5 - abs(ring - 1.6) * .9 + gape * (5.5 - 1.3 * ring)
        for i in range(n):
            a = ((i + .5) / n - .5) * np.pi * .94
            s, c = np.sin(a), np.cos(a)
            if ring < 2 and abs(s) < .72 and gape > .25:
                continue                                # these have folded away, the embers show
            open_ = gape * (1 - .22 * ring)
            y0, y1 = wide * .74 * s, wide * s
            tip = (x0 + back + long * (1 - .35 * open_), lift + s * (wide * (.62 + .1 * ring) + open_ * 9))
            r.horn([(x0 - 3 + back, lift + y0), (x0 + back + long * .5, lift + y1 * 1.12), tip],
                   4.6 - .25 * ring, 2.5 * c + ring * 2.4 - 2, SCALE, -.03 * ring)


def trumpet(r, lift, back, gape):
    """A ringed pitcher with a rim of thorns."""
    gape = .38 + .62 * gape                             # never quite shut
    pts = [(-2, -2, 9.5), (4, 1 + lift, 9), (10 + back, 1.5 + lift, 7.2 + gape), (15.5 + back, lift, 6.5 + 2.5 * gape)]
    for (ax, ay, ra), (bx, by, rb) in zip(pts, pts[1:]):
        r.limb((ax, ay), (bx, by), ra, rb, -2, 0, BARK, 0, (.25, .6, .95))
    x, y = pts[-1][:2]
    q = np.hypot((r.x - x - 2) / (2.6 + 3.4 * gape), (r.y - y) / (4 + 5.5 * gape))
    r.put(np.where(q < 1, 8., OFF), CORE)
    ring = np.sqrt(np.clip(1 - ((q - 1.12) / .34) ** 2, 0, 1))
    r.put(np.where(np.abs(q - 1.12) < .34, 7 + 3 * ring, OFF), SCALE, .02)
    for a in np.linspace(-np.pi * .93, np.pi * .93, 9):
        u, v = np.cos(a) * (2.6 + 3.4 * gape), np.sin(a) * (4 + 5.5 * gape)
        k = 1.9 - .55 * (1 - gape)
        r.horn([(x + 2 + u, y + v), (x + 4 + u * 1.3, y + v * 1.35), (x + 5 + u * k, y + v * k)], 1.5, 9, SCALE, .04)


def draw(shape, sway, gape, glow):
    r = Relief(W, H, WALL, H / 2)
    lift, back = (0, -.7, .3, .6)[sway], (0, .3, -2, 1)[sway]
    for a, b, c, t in (((4, 3), (3, 13), (-6, 20), 4.0), ((4, -3), (4, -13), (-5, -20), 3.8), ((6, 5), (9, 13), (2, 21), 2.6),
                       ((6, -5), (10, -12), (3, -21), 2.4), ((1, 1), (-4, 3), (-9, 11), 3.6), ((1, -1), (-4, -4), (-9, -10), 3.4),
                       ((2, 4), (-2, 10), (-2, 17), 2.4), ((2, -4), (-1, -10), (-3, -16), 2.2)):
        r.horn([a, b, c], t, -6, ROOT, .02)
    r.ball(0, 0, -7, 8, 10, 6, ROOT)
    shape(r, lift, back, gape)
    k = r.k
    g = lambda size, seed: noise(W * k, H * k, W // size, H // size, seed) - .5
    rough = g(3, 1) * 1.2 + g(2, 2) + g(6, 3) * 1.1
    crack = np.abs(g(6, 7) + .5 * g(3, 8))
    soft = r.kind != CORE
    r.z = np.where(soft & (r.z > OFF), r.z + rough * .6, r.z)
    r.tint = np.where(soft, r.tint + rough * .10, r.tint)
    v, kind, edge, cover = r.light(direction=(.20, -.80, .50), ambient=.20, diffuse=.68, shine=.20, gloss=16, shadow=.5)
    py, px = np.mgrid[:H, :W] + .5
    px, py = px - WALL, py - H / 2
    v = v * np.clip(1.05 - np.maximum(py + 4, 0) / 75, .7, 1.05) * np.clip(.65 + px / 40, .5, 1)
    d = tiled(BAYER, W, H)
    z = np.where(r.z > OFF, r.z, -6.)
    gy, gx = np.gradient(z, 1 / k)
    below = cut(np.clip((-gy * .85 + .15) / np.sqrt(gx * gx + gy * gy + 1), 0, 1), k)     # lava light on what faces down
    t = v * 9.5 + d * .9
    out = np.array([1, 1, 2, 3, 4, 5, 6, 7, 8, 9])[np.clip(np.rint(t), 0, 9).astype(int)]
    out = np.where(kind == SCALE, np.array([1, 1, 2, 3, 4, 5, 6, 8, 9, 10])[np.clip(np.rint(t), 0, 9).astype(int)], out)
    # embers: hottest in the middle, seen through the seams too
    cx = 12 + back + (5 if shape is trumpet else 2)
    heat = np.hypot((px - cx) * .8, py - lift)
    core = np.clip(np.rint(9.5 * (.35 + .55 * glow) - heat * .80 + d * 1.3 + 2.2 * (cut(g(4, 11), k))), 0, 8).astype(int)
    core = np.array([1, 2, 15, 15, 14, 14, 13, 11, 12])[core]
    out = np.where(kind == CORE, core, out)
    seam = cut(crack, k) < .035
    out = np.where(seam & (kind != CORE) & (heat < 9 + 7 * glow) & (v > .12), np.where(heat < 5 + 6 * glow, 14, 15), out)
    # scales near the embers, and what hangs over the lava, take their light from there
    warm = np.clip(1.25 * glow - heat / 9, 0, .8) * np.clip(below * 1.2 + .15, 0, 1) + .52 * below
    w = np.rint(warm * 5.2 + d * .9).astype(int)
    dim = (kind != CORE) & (v < .42)
    out = np.where(dim & (w >= 2), np.array([1, 1, 3, 4, 15, 14, 13, 13])[np.clip(w, 0, 7)], out)
    out = np.where((edge > .42) & (kind != CORE), 1, out)
    return np.where(cover > .5, out, 0).astype(np.uint8)


def cut(a, k):
    return a.reshape(H, k, W, k).mean((1, 3))


SHAPES = {"bud": bud, "trumpet": trumpet}


def frames(shape="bud"):
    return [draw(SHAPES[shape], *f) for f in FRAMES]
