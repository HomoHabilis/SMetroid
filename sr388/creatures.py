"""What lives in the pillar ruins: boulders that get up on legs, beetles under slabs of slate, moths around the lamps.
They wear the colours of the room (ruins.RUIN)."""
import numpy as np

from noise import BAYER, noise, tiled
from relief import OFF, Relief

SHELL, LEG, MOSS, GEM = range(1, 5)
GREEN = np.array([1, 2, 12, 12, 13, 13, 13, 14])
CYAN = np.array([1, 5, 6, 8, 10, 15, 15, 11])


def finish(r, seed, rough=1., gain=1.):
    """Grain, light from above, colours."""
    k, w, h = r.k, r.w, r.h
    g = lambda size, s: noise(w * k, h * k, max(w // size, 1), max(h // size, 1), seed + s) - .5
    grain = g(5, 1) * 1.5 + g(3, 2) * 1.1 + g(2, 3) * .8
    crack = np.abs(g(8, 7) + .5 * g(4, 8)) < .022
    hard = (r.kind == SHELL) | (r.kind == MOSS)
    r.z = np.where(hard & (r.z > OFF), r.z + grain * rough - 1.3 * (crack & (r.kind == SHELL)) * rough, r.z)
    v, kind, edge, cover = r.light(direction=(-.25, -.80, .48), ambient=.16, diffuse=.74, shine=.16, gloss=12, shadow=.5)
    y = np.arange(h)[:, None] / h
    v = np.clip(v * gain * (1.12 - .42 * y), 0, 1)
    d = tiled(BAYER, h, w)
    stone = np.clip(np.rint(v * 10.5 + d * .8), 1, 11).astype(int)
    leg = np.clip(np.rint(v * 10.5 + d * .7), 1, 9).astype(int)
    out = np.select([kind == LEG, kind == MOSS, kind == GEM],
                    [leg, GREEN[np.clip(np.rint(v * 7.2 - .6 + cut(grain, k) * 3.2 + d * 1.1), 0, 7).astype(int)], CYAN[np.clip(np.rint(v * 7 + 1 + d * .5), 0, 7).astype(int)]], stone)
    out = np.where(edge > .42, 1, out)
    return np.where(cover > .5, out, 0).astype(np.uint8)


def cut(a, k):
    return a.reshape(a.shape[0] // k, k, a.shape[1] // k, k).mean((1, 3))


# -- the boulder: 48 x 48, its middle at 24, the ground at 46
CRAB = (48, 48)
# how high the shell is carried, lean, and for each leg (far pair, near pair) knee and foot from the hip
CRAB_FRAMES = {
    "shut": (0, 0, None),
    "rise": (4, -.02, (((-9, -3), (-13, 6)), ((9, -3), (13, 6)), ((-10, 0), (-16, 8)), ((10, 0), (16, 8)))),
    "stand": (9, 0, (((-9, -7), (-12, 10)), ((9, -7), (12, 10)), ((-11, -5), (-18, 13)), ((11, -5), (18, 13)))),
    "sway": (8, .05, (((-9, -7), (-12, 9)), ((9, -7), (12, 9)), ((-11, -6), (-18, 12)), ((11, -6), (18, 12)))),
    "crouch": (3, .03, (((-11, -7), (-13, 5)), ((11, -7), (13, 5)), ((-13, -6), (-19, 7)), ((13, -6), (19, 7)))),
    "leap": (12, -.10, (((-8, 0), (-15, 9)), ((7, 2), (9, 13)), ((-11, 1), (-20, 8)), ((9, 4), (12, 16)))),
}


def crab(name):
    lift, lean, legs = CRAB_FRAMES[name]
    r = Relief(*CRAB, 24, 46)
    cy = -9.5 - lift
    if legs:
        for i, (knee, foot) in enumerate(legs):
            near = i > 1
            side = -1 if knee[0] < 0 else 1
            hip = np.array([side * (5 if near else 4), cy + 5])
            knee, foot = hip + knee, hip + foot
            z, t = (2, .12) if near else (-9, -.10)
            r.limb(hip, knee, 2.6, 2.2, z, z + 1, LEG, t, (.55,))
            r.limb(knee, knee + (foot - knee) * .62, 2.3, 1.6, z + 1, z, LEG, t, (.12,))
            r.horn([knee + (foot - knee) * .55, knee + (foot - knee) * .8 + [side * 1.5, 0], foot], 1.6, z, LEG, t - .03)
            r.ball(*knee, z + 1.5, 2.6, 2.4, 2, SHELL, t)
        r.ball(0, cy + 6, -4, 10, 4.5, 5, LEG, -.18)
        for s in (-1, 1):                               # short jaws under the rim
            r.horn([(s * 5 + 3, cy + 6), (s * 6 + 5, cy + 10), (s * 2 + 5, cy + 12)], 1.5, 3, LEG, -.02)
    # broken slabs of stone make the shell
    c, s = np.cos(lean), np.sin(lean)
    turn = lambda x, y: (x * c - y * s, cy + x * s + y * c)
    for x, y, rx, ry, z, t in ((0, 1, 15, 9.6, 0, 0), (-7, -2.5, 8.5, 7, 3, .02), (6, -3, 8.5, 7, 3.4, .04), (-.5, 2.5, 8, 6.5, 5.5, 0), (10.5, 3, 5.5, 6, 3, -.05),
                               (-11.5, 3.5, 5, 5.5, 2.6, -.04)):
        r.ball(*turn(x, y), z, rx, ry, 7, SHELL, t)
    for x, y, rx, ry in ((-8, -8, 6.5, 2.6), (3, -9, 7.5, 2.6), (10, -6, 4.5, 2.5), (-13, -4, 2.8, 2.4)):
        r.ball(*turn(x, y), 7.5, rx, ry, 3.6, MOSS, .06)
    for x, y, tip, k in ((9.5, -4, (14, -11), 1.9), (12, -1.5, (17.5, -5.5), 1.5), (7, -6, (8.5, -13), 1.4)):     # crystals like those in the lamps
        r.horn([turn(x, y), turn((x + tip[0]) / 2, (y + tip[1]) / 2), turn(*tip)], k, 9, GEM, -.12)
    r.z = np.where(r.y > .5, OFF, r.z)
    return finish(r, 21, gain=1.28)


# -- the beetle: 32 x 16, the ground at 15; it walks to the right
BEETLE = (32, 16)


def beetle(step):
    r = Relief(*BEETLE, 16, 15)
    for i, x in enumerate((-8, -2.5, 3, 8)):
        for near in (0, 1):
            a = (step / 4 + i * .27 + near / 2) % 1
            swing = np.cos(a * 2 * np.pi) * 2.4
            up = max(np.sin(a * 2 * np.pi), 0) * 1.6
            z, t = (6, .10) if near else (-7, -.12)
            foot, knee = (x + swing + (i - 1.5) * .8, -.4 - up), (x + swing * .5 + (i - 1.5) * .6, -3.4 - up * .4)
            r.limb((x, -5.5), knee, 1.2, 1.1, z, z, LEG, t)
            r.limb(knee, foot, 1.1, .7, z, z, LEG, t)
    r.ball(11, -5.6, 0, 3.4, 2.6, 3, LEG, .06)                                   # head, feelers
    for q in (0, 1):
        r.horn([(12.5, -6), (15, -8 + q), (15.4, -11 + 4 * q)], .8, 2 + q, LEG, .10)
    # plates of slate, each over the next one behind it
    for i, (x, rx, ry) in enumerate(((-11.4, 3, 3.6), (-8.6, 3.6, 5), (-5, 4.2, 6.2), (-1, 4.6, 6.9), (3.2, 4.6, 6.8), (7.4, 4.2, 5.8))):
        q = ((r.x - x) / rx) ** 2 + ((r.y + 5.2) / ry) ** 2
        z = i * 1.6 + 3.4 * np.sqrt(np.clip(1 - q * .9, 0, 1))
        r.put(np.where((q < 1) & (r.y < -3.4 + .25 * np.sin(r.x)), z, OFF), SHELL,
              .12 - .10 * (r.x < x + rx * .1) + np.where((r.x > x) & (q > .72), np.where(q > .86, -.6, .22), 0))
    r.ball(-4.5, -11, 9, 3.6, 1.3, 1.5, MOSS, -.05)
    r.ball(2.5, -11.6, 9, 2.4, 1., 1.2, MOSS, -.05)
    return finish(r, 33, .45, 1.3)


# -- the moth: 16 x 16
MOTH = (16, 16)


def moth(pose):
    r = Relief(*MOTH, 8, 8, k=6)
    span, up = ((6.6, -4.5), (7.2, -.5), (5.6, 3.6))[pose]
    for s in (-1, 1):
        for tip, w, z, t in (((span, up), 2.7, 0, .10 if s < 0 else -.02), ((span * .66, up * .5 + 4.4), 2., -2, -.06)):
            r.limb((s * 1., -.4), (s * tip[0] * .78, tip[1] * .82), 1.2, w, z, z + 1, SHELL, t)
        r.ball(s * span * .72, up * .74, 3, 1.1, 1.1, 1.2, GEM, .2)
        r.limb((s * .5, -3.6), (s * 2.4, -6.6), .5, .4, 3, 3, LEG, .1)
    r.limb((0, -3), (0, 4), 1.4, 1., 3, 2, MOSS, .05, (.4, .7))
    return finish(r, 45, .3, 1.15)


KINDS = {"crab": (list(map(crab, CRAB_FRAMES)), (24, 34)), "beetle": ([beetle(i) for i in range(4)], (16, 8)), "moth": ([moth(i) for i in range(3)], (8, 8))}
