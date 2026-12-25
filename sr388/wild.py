"""What lives in the opening. On the surface: hoppers with moss on their backs, and skimmers that glide under the clouds and
swoop. In the rain cavern: toads under a shell like a bell, and leeches that hang from the ceiling and let go. All wear their room's colours."""
import numpy as np

import creatures
from decor import BODY, GLOW, GREEN, RAMPS, finish
from relief import OFF, Relief

LEG = 4
for ramps in RAMPS.values():
    ramps[LEG] = ramps[BODY][:7]


def turned(cx, cy, a, x, y):
    c, s = np.cos(a), np.sin(a)
    return cx + x * c - y * s, cy + x * s + y * c


# -- the hopper: 48 x 32, its middle at 24, the ground at 31; it looks to the right
HOPPER = (48, 32)
# body height, lean; hind leg: knee and ankle, tip; front leg: knee and foot
HOPS = {"sit": (-11, -.10, ((-11, -9), (-3, -3), (5, 0)), ((10, -7), (11, 0))), "low": (-8.5, .02, ((-13, -8), (-4, -2.4), (4, 0)), ((12, -5), (13, 0))),
        "up": (-15, -.42, ((-10, -5), (-17, 0), (-21, 6)), ((13, -14), (18, -16))), "down": (-14, .22, ((-13, -10), (-10, -3), (-3, 0)), ((13, -6), (17, 0)))}


def hopper(name, look="surface"):
    cy, lean, hind, fore = HOPS[name]
    r = Relief(*HOPPER, 24, 31)
    at = lambda x, y: turned(0, cy, lean, x, y)
    for near in (0, 1):
        z, t, dx = (7, .05, 0) if near else (-8, -.14, 3)
        hip, shoulder = at(-7 + dx, 2), at(8 + dx, 2.5)
        knee, ankle, tip = [np.array(p, float) + [dx, 0] for p in hind]
        r.limb(hip, knee, 4.2, 2.6, z - 1, z, BODY if near else LEG, t, (.7,))
        r.limb(knee, ankle, 2.2, 1.5, z, z, LEG, t + .05, (.15,))
        r.horn([ankle, (ankle + tip) / 2 + [0, .6], tip], 1.7, z, LEG, t)
        k, f = [np.array(p, float) + [dx, 0] for p in fore]
        r.limb(shoulder, k, 2.2, 1.6, z - 2, z - 1, LEG, t)
        r.horn([k, (k + f) / 2 + [.5, 0], f], 1.5, z - 1, LEG, t)
    for i, (x, y, rx, ry) in enumerate(((-9, 0, 6.5, 6), (-4, -1.2, 7.5, 7.2), (2, -1, 7.5, 7), (7.5, 0, 6, 5.8))):          # rings of its back
        r.ball(*at(x, y), i * .8, rx, ry, 6, BODY, .04 - .06 * (i % 2))
    hx, hy = at(13.5, 1)
    r.ball(hx, hy, 3, 5.2, 4.2, 4.5, BODY, .06)
    r.horn([(hx + 1, hy + 1.5), (hx + 6, hy + 1.5), (hx + 7.5, hy + 5)], 2, 4, LEG, .05)                                       # a beak-like snout, no face
    r.groove(np.hypot(r.x - hx - 1.5, (r.y - hy + 1) * 1.4) < 1.5, 1.6, .5)
    for x, y, rx, ry in ((-9, -5.5, 5.5, 2.6), (-2, -7.4, 6.4, 2.8), (5, -6.4, 5, 2.6)):
        r.ball(*at(x, y), 9, rx, ry, 4, GREEN, .02)
    for x, tip in ((-8, (-12, -12)), (-3, (-5, -15)), (3, (2, -13))):                                                          # stalks grow on it
        r.horn([at(x, -7), at((x + tip[0]) / 2, -10), at(*tip)], 1.1, 10, GREEN, .08)
    return finish(r, look, 1.06, 31, .5)


# -- the skimmer: 48 x 32, middle at 24, 16
SKIMMER = (48, 32)


def skimmer(pose, look="surface"):
    """A flat glider with a keel of bone and two pairs of wings, seen from the front and a little below."""
    r = Relief(*SKIMMER, 24, 16)
    up, span = ((-9, 20), (-1, 22.5), (8, 18), (-12, 11))[pose]
    for s in (-1, 1):
        a, b = np.array([s * 3., -1]), np.array([s * span, up])
        for i in range(9):                              # the web between body and leading edge
            t = i / 8
            p = a + (b - a) * t
            q = np.array([s * (3 + t * span * .62), 5.5 - 2 * t + up * t * .55 + 2.2 * np.sin(t * 9)])
            r.limb(p, q, 1.9, 1.5, -2 - t, -3 - t, BODY, -.10 - .10 * (i % 2))
        r.limb(a, (a + b) / 2 + [0, -2.4], 2.3, 1.8, 2, 2, BODY, .10)
        r.horn([(a + b) / 2 + [0, -2.4], b + [0, -2.5], b + [s * 1.5, 1]], 1.9, 2, BODY, .10)
        r.horn([(s * 2, 4), (s * 5, 9), (s * 3.4, 13)], 1.2, 1, LEG, 0)
        r.ball(s * 3, -2, 7, 1.6, 1.3, 1.4, LEG, -.1)
    r.limb((0, -3), (0, 8), 4.4, 1.6, 3, 1, BODY, .04, (.45, .7))
    r.horn([(0, 7), (.5, 11), (0, 14.5)], 1.7, 1, LEG, 0)
    for x in (-1.4, 1.4):
        r.horn([(x, 1.5), (x * 1.4, 4), (x * .4, 6)], 1, 8, BODY, .2)
    r.ball(0, -5, 5, 4.2, 1.9, 2.4, GREEN, .05)
    return finish(r, look, .95, 37, .3)


# -- the bell toad: 32 x 32, middle at 16, the ground at 31
TOAD = (32, 32)
TOADS = {"sit": (13, 0, 12.5, 4), "low": (11, 0, 13.5, 6), "up": (18, -.2, 11.5, 11), "down": (15, .15, 12, 7)}


def toad(name, look="rain"):
    high, lean, wide, legs = TOADS[name]
    r = Relief(*TOAD, 16, 31)
    top = -high - 9
    for s in (-1, 1):
        for near in (0, 1):
            x, z = s * (7 if near else 4), 3 if near else -7
            foot = (s * (11 if near else 6) + (-4 if name == "up" else 0), 0 if name != "up" else 0 + 0)
            r.limb((x, -high + 5), (s * (12 if near else 8), -legs * .9), 2.6, 2., z, z, LEG, .06 if near else -.10)
            r.horn([(s * (12 if near else 8), -legs * .9), ((s * 12 + foot[0]) / 2, -1.5), (foot[0] + 3, 0)], 1.8, z, LEG, .05 if near else -.1)
    r.ball(2, -high + 4.5, 2, 9, 5, 6, LEG, .02)                                        # what looks out below the bell
    for x in (-3, 2, 7):
        r.ball(x + 1, -high + 6.4, 7, 1.2, 1.2, 1.2, GLOW, .1)
    q, y = (r.x + lean * r.y * .3) / wide, (r.y - top) / (high + 9 - legs - 2)
    bell = (np.abs(q) < .50 + .50 * np.clip(y, 0, 1) ** .8) & (y > .18 * q * q * 2) & (y < .86 + .06 * np.cos(q * 11))
    ribs = np.cos(np.arcsin(np.clip(q / (.52 + .5 * np.clip(y, 0, 1)), -1, 1)) * 9)
    r.put(np.where(bell, 5 + 8 * np.sqrt(np.clip(1.02 - q * q, 0, 1)) + .9 * ribs, OFF), BODY, np.where(y > .72, .16, .02))
    r.ball(-1, top + 1.4, 11, 4, 2.4, 3, BODY, .12)
    r.ball(-5, top + 6, 11, 3.4, 2, 2, GREEN, .02)
    return finish(r, look, 1.12, 41, .45)


# -- the leech: 16 x 32. Hanging it hangs down from row 0; crawling it lies on the ground, row 31
LEECH = (16, 32)


def leech(pose, look="rain"):
    r = Relief(*LEECH, 8, 0, k=6)
    if pose < 3:                                        # hangs, longer and longer, then falls
        long_, wide = ((13, 4.4), (19, 3.9), (15, 4.6))[pose]
        off = 6 if pose == 2 else 0
        n = 7
        for i in range(n):
            t = i / (n - 1)
            w = wide * (.45 + .75 * np.sin(np.pi * min(t * .62 + .12, 1))) if pose < 2 else wide * (.35 + .8 * np.sin(np.pi * (.12 + t * .76)))
            r.ball(.5 * np.sin(i * 1.3), off + 2 + t * (long_ - 3), i * .5, w, long_ / n * .95, 3.5, BODY if i % 3 else GREEN, .06 * (i % 2))
        r.ball(0, off + long_ - .5, 5, wide * .55, 2.2, 2.4, GLOW, 0)
        if pose < 2:
            for s in (-1, 1):
                r.horn([(s * 1.5, 2), (s * 4, 1.5), (s * 6, 0)], 1.4, 1, LEG, 0)
    else:                                               # crawls to the right: stretched, then humped
        long_, hump = ((7., 2.0), (5.4, 5.5))[pose - 3]
        n = 7
        for i in range(n):
            t = i / (n - 1) * 2 - 1
            r.ball(t * long_, 28.6 - hump * (1 - t * t), i * .5, 2.6, 2.7 - .5 * abs(t), 2.8, BODY if i % 3 else GREEN, .05 * (i % 2))
        r.ball(long_ + .4, 29, 6, 1.6, 1.6, 2, GLOW, 0)
    return finish(r, look, 1.1, 43, .2)


def dressed(kind, look):
    """Beetles and moths of the ruins (creatures.py) in the colours of another room."""
    ramp = RAMPS[look]
    pick = lambda m, i, n: ramp[m][round(i / (n - 1) * (len(ramp[m]) - 1))]
    table = np.array([0] + [pick(BODY, i, 11) for i in range(11)] + [pick(GREEN, i, 6) for i in (2, 3, 4)] + [ramp[GLOW][-3]])
    return [table[f] for f in creatures.KINDS[kind][0]]


# frames and the point that is the creature's position
KINDS = {"hopper": ([hopper(n) for n in HOPS], (24, 21)), "skimmer": ([skimmer(i) for i in range(4)], (24, 16)),
         "toad": ([toad(n) for n in TOADS], (16, 20)), "leech": ([leech(i) for i in range(5)], (8, 16))}
