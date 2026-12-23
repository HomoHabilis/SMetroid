"""The fire plant of the lava cave: a bud on a knotted stalk whose roots grip the rock, with jaws that open on embers.
Looks right. Colours: 1 outline, 2 to 7 olive dark to bright, 8 to 13 ember dark to bright, 14 and 15 bone."""
import numpy as np

from noise import BAYER, noise, tiled
from relief import OFF, Relief

W, H = 48, 48
WALL = 10                                               # the picture reaches this far into the rock
SKIN, LEAF, ROOT, BONE, EMBER, EYE, THROAT = range(1, 8)
FRAMES = [(0, 0., 0), (1, .08, 0), (2, .35, 1), (3, 1., 2), (0, .8, 3)]    # sway, how far the jaws are open, glow


def draw(sway, gape, glow):
    r = Relief(W, H, WALL, H / 2)
    lift = (0, -1, .5, 1)[sway]
    back = (0, 0, -2.5, 2)[sway]                        # draws back before it spits
    hx, hy = 16 + back, -1 + lift
    # roots over the rock
    for a, b, c, t in (((2, 3), (0, 11), (-6, 20), 3.0), ((3, -3), (1, -12), (-5, -20), 2.8),
                       ((2, 5), (4, 12), (1, 18), 2.2), ((2, -5), (5, -11), (2, -17), 2.0), ((1, 0), (-4, 2), (-9, 7), 3), ((1, 0), (-4, -3), (-9, -6), 2.6)):
        r.horn([a, b, c], t, -5, ROOT, -.06)
    # leaves behind the head: curled blades with a rib
    for s, tip in ((-1, (12 + lift, -21)), (1, (12 - lift, 21)), (-1, (22 + lift, -18)), (1, (22 - lift, 18))):
        far = tip[0] > 15
        r.horn([(4, 5 * s), (3 + 5 * far, 15 * s), tip], 3.8 if not far else 2.8, -4 - far, LEAF, -.02 - .10 * far)
    # stalk with rings
    r.limb((0, 0), (8 + back, lift), 5.4, 5.0, -2, -1, SKIN, -.06, (.25, .6, .95))
    # the mouth, seen between the jaws
    a = -.06 + .66 * gape
    if gape > .05:
        r.limb((hx - 3, hy + 1), (hx + 2 + 2 * gape, hy + 1), 3.2 + 2.4 * gape, 1.5 + 3.4 * gape, -3, -4, THROAT)
    # jaws: two bent plates that turn on a hinge
    for s, long, thick in ((-1, 15.5, 5.4), (1, 13.5, 4.3)):
        q = s * a
        turn = lambda u, v: (hx - 4 + u * np.cos(q) - s * v * np.sin(q), hy + 1 + u * np.sin(q) + s * v * np.cos(q))
        r.horn([turn(0, 3.4), turn(long * .55, 6.2), turn(long, .2)], thick, 1 + (s < 0), SKIN, .02 if s < 0 else -.08)
        for u in (5.5, 8.5, 11.2)[:3 if s < 0 else 2]:
            if gape > .3:
                p, t = turn(u + 1, 2.6), turn(u + 1.6, -.9)
                r.horn([p, tuple((np.array(p) + t) / 2), t], 1.15, 1.5, BONE, .1)
        r.horn([turn(long - 1.5, 1), turn(long, .2), turn(long + 2, -1.6)], 1.3, 3, BONE, .1)
    # brow, warts, eye
    r.ball(hx - 3, hy - 5.5, 2, 5.6, 5.2, 4.5, SKIN, .02)
    r.ball(hx - 1.2, hy - 5.2, 5, 2.9, 2.7, 2.4, EYE)
    r.horn([(hx - 6, hy - 8), (hx - 9, hy - 12), (hx - 13, hy - 12)], 1.9, 2, BONE, -.08)
    r.horn([(hx - 3, hy - 10), (hx - 4, hy - 14), (hx - 8, hy - 17)], 1.6, 2, BONE, -.05)
    for u, v in ((-7.5, 3.5), (-5, 7.5), (-9.5, -1.5)):
        r.ball(hx + u, hy + v, 2.6, 1.3, 1.3, 1.4, EMBER)
    # bark and pores
    k = r.k
    g = lambda size, seed: noise(W * k, H * k, W // size, H // size, seed) - .5
    rough = g(3, 1) * 1.1 + g(2, 2) * .9 + g(6, 3)
    soft = np.isin(r.kind, (SKIN, LEAF, ROOT))
    r.z = np.where(soft & (r.z > OFF), r.z + rough * .5, r.z)
    r.tint = np.where(soft, r.tint + rough * .09, r.tint)

    v, kind, edge, cover = r.light(direction=(.20, -.80, .50), ambient=.16, diffuse=.78, shine=.30, gloss=18, shadow=.5)
    py, px = np.mgrid[:H, :W] + .5
    px, py = px - WALL, py - H / 2
    v = v * np.clip(1.08 - np.maximum(py + 4, 0) / 42, .5, 1.08) * np.clip(.62 + px / 30, .45, 1)
    v = np.where(v > .6, .6 + (v - .6) * .7, v)
    t = v * 7.2 + tiled(BAYER, W, H) * .8 - .1
    skin = np.array([1, 2, 3, 4, 5, 6, 7])[np.clip(np.rint(t), 0, 6).astype(int)]
    root = np.array([1, 2, 2, 3, 3, 4, 5])[np.clip(np.rint(t), 0, 6).astype(int)]
    leaf = np.array([1, 2, 3, 3, 4, 5, 6])[np.clip(np.rint(t), 0, 6).astype(int)]
    bone = np.select([v < .22, v < .42, v < .62], [2, 6, 14], 15)
    ember = np.select([v < .20, v < .38, v < .58], [8, 9, 10], 11)
    heat = np.hypot(px - hx + 1, py - hy - 1)
    throat = np.clip(8 + glow * 2 - np.rint(heat * (.75 - .13 * glow) - 1.2 + tiled(BAYER, W, H) * .6), 1, 13)
    throat = np.where((throat > 1) & (throat < 8), np.where(throat > 4, 8, 1), throat)
    ex, ey = px - (hx - .7), py - (hy - 5.2)
    q = np.hypot(ex, ey)
    eye = np.where(q < 1.0, 1, np.where(q < 2.0, 12, np.where(q < 2.6, 10, 8)))
    eye = np.where((np.abs(ex + 1) < .6) & (np.abs(ey + 1.1) < .6), 15, eye)
    out = np.select([kind == ROOT, kind == LEAF, kind == BONE, kind == EMBER, kind == EYE, kind == THROAT],
                    [root, leaf, bone, ember, eye, throat], skin)
    if glow > 1:                                        # the embers light the lips
        lit = (heat < 13) & (kind == SKIN) & (px > hx) & (v < .55) & (np.abs(py - hy - 1) < 8)
        out = np.where(lit & (tiled(BAYER, W, H) > -.1), np.where(v < .3, 8, 9), out)
    out = np.where((edge > .42) & (kind != THROAT), 1, out)
    return np.where(cover > .5, out, 0).astype(np.uint8)


def frames():
    return [draw(*f) for f in FRAMES]
