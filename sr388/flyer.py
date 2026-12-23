"""The one-eyed flyer, sculpted from rounded parts. Colours: 1 to 9 dark to bright, 10 and 14 blue, 11 to 13 red."""
import numpy as np

from noise import BAYER, noise, tiled
from relief import OFF, Relief

SIZE, EYE = 96, (48, 38)                                # the picture, and the middle of the eye in it
WINGS = {"up": -7., "mid": 0., "down": 8.}
SHELL, SKIN, JOINT, DARK = 1, 2, 3, 4


def canvas():
    r = Relief(SIZE, SIZE, *EYE)
    r.x = np.abs(r.x)                                   # both halves alike, so they share their pictures
    return r


def hide(r, deep=1.):
    """Roughen what has been sculpted: pores, dents and fine wrinkles, mirrored like the rest."""
    k, h, w = r.k, *r.z.shape
    grain = lambda size, seed: noise(w, h, w // (size * k), h // (size * k), seed) - .5
    left = grain(3, 1) * 1.1 + grain(2, 2) * .8 + grain(8, 3) * 1.6
    wrinkle = np.abs(np.sin((r.y + 7 * grain(12, 4) + 4 * grain(6, 5)) * 1.55))
    left += np.where(wrinkle < .30, -.55, 0) * (grain(9, 6) > -.05)
    rough = left.copy()
    rough[:, :w // 2] = rough[:, w // 2:][:, ::-1]
    soft = np.isin(r.kind, (SHELL, SKIN))
    r.z = np.where(soft & (r.z > OFF), r.z + rough * .55 * deep, r.z)
    r.tint = np.where(soft, r.tint + rough * .07 * deep, r.tint)


def masses(r, n=5):
    """Light on the large forms alone: the height map smoothed over n pixels, so that whole parts turn away into shadow."""
    k = r.k
    z, on = np.where(r.z > OFF, r.z, 0.), (r.z > OFF).astype(float)
    kernel = np.hanning(2 * n * k + 3)[1:-1]
    for axis in (0, 1):
        z, on = (np.apply_along_axis(np.convolve, axis, a, kernel, "same") for a in (z, on))
    z = z / np.maximum(on, 1e-6)
    gy, gx = np.gradient(z, 1 / k)
    lit = (.80 * gy + .60) / np.sqrt(gx * gx * .8 + gy * gy + 1)
    return lit.reshape(r.h, k, r.w, k).mean((1, 3))


def paint(r):
    hide(r)
    v, kind, edge, cover = r.light(direction=(0, -.86, .50), ambient=.13, diffuse=.80, shine=.34, gloss=26, shadow=.55)
    y, x = np.mgrid[:SIZE, :SIZE] + .5
    v = v * np.clip(.50 + .80 * masses(r), .36, 1.25)
    v = v * np.clip(1.08 - np.maximum(y - EYE[1], 0) / 95, .55, 1.08)              # the light hangs above
    v = v * np.clip(1.10 - np.maximum(np.abs(x - EYE[0]) - 14, 0) / 90, .7, 1)
    v = np.where(v > .52, .52 + (v - .52) * .62, v)                               # few places are really bright
    b = np.hstack([tiled(BAYER, SIZE, SIZE // 2), tiled(BAYER, SIZE, SIZE // 2)[:, ::-1]])
    t = v * 9.4 + b * .9
    shell = np.array([1, 1, 15, 3, 4, 5, 6, 7, 8, 9])[np.clip(np.rint(t), 1, 9).astype(int)]
    skin = np.array([1, 1, 15, 2, 3, 4, 5, 6, 7, 7])[np.clip(np.rint(t * .92 - .2), 1, 9).astype(int)]
    joint = np.select([v < .22, v < .48, v < .80], [15, 11, 12], 13)
    out = np.select([kind == SKIN, kind == JOINT, kind == DARK], [skin, joint, np.clip(np.rint(t * .5), 1, 4)], shell)
    out = np.where(edge > .42, 1, out)
    out = np.where(cover > .5, out, 0).astype(np.uint8)
    out[:, SIZE // 2:] = out[:, SIZE // 2 - 1::-1]
    return out


def body():
    r = canvas()
    x, y = r.x, r.y
    # crown: a plated dome with a crest
    r.ball(0, -10, 0, 16.5, 16.5, 11, tint=-.04)
    for a in (9.5, 13):
        r.groove((np.abs(np.hypot(x / 1.05, y + 4) - a - 6) < .5) & (y < -8), 1.2, .22)
    r.groove((np.abs(x - 5.5 - (y + 26) * .10) < .5) & (y < -14) & (y > -25), 1, .2)
    r.limb((0, -26), (0, -20), 2.2, 3.2, 7, 9)
    r.horn([(0, -26), (0, -30), (0, -36)], 1.6, 7)
    r.ball(9.5, -17, 7.5, 1.6, 1.6, 2, JOINT)
    # chest and belly: ribs over a dark core
    r.ball(0, 20, -3, 15, 12, 9, tint=-.10)
    r.limb((13, 10), (15, 17), 5.2, 4.2, 1, 0, bands=(.45,))
    r.ball(0, 19, 0, 9.5, 9.5, 8)
    for i in range(4):
        r.groove((np.abs(y - 14.2 - i * 3.7 + x * x * .022) < .6) & (x < 9) & (x > 1.6), 1.6, .30)
    r.groove((x < .5) & (y > 13) & (y < 28), 1, .25)
    r.limb((0, 28), (0, 33), 5.6, 3.6, 0, 0, tint=-.05, bands=(.3, .85))
    r.ball(0, 36, 0, 2.6, 2.6, 3.4, JOINT)
    r.ball(10.8, 22.5, 3.2, 1.7, 1.7, 2, JOINT)
    # cheeks
    r.horn([(12, -3), (19, -4), (25, -11)], 3.8, 3)
    r.horn([(12, 6), (18, 8), (23, 5)], 2.8, 2)
    # the socket: a thick ring with bolts
    q = np.hypot(x, y)
    ring = np.sqrt(np.clip(1 - ((q - 12.8) / 3.5) ** 2, 0, 1))
    r.put(np.where(np.abs(q - 12.8) < 3.5, 10 + 5 * ring, OFF), SHELL, .06)
    a = np.arctan2(y, x)
    for s in np.linspace(-np.pi / 2 + .39, np.pi / 2 - .39, 4):
        r.groove(np.hypot(x - 12.9 * np.cos(s), y - 12.9 * np.sin(s)) < .95, 1.6, .34)
    r.put(np.where(q < 9.6, 9., OFF), DARK)
    out = paint(r)
    # the eye: deep blue glass, a red iris with spokes, a slit, and reflections
    y, x = np.mgrid[:SIZE, :SIZE] + .5
    x, y = x - EYE[0], y - EYE[1]
    q, a = np.hypot(x, y), np.arctan2(y, x)
    glass = np.where(q > 8.4, 1, np.where((y > 3) & (q > 6.6), 14, 10))
    glass = np.where((q > 6.6) & (q <= 8.4) & (y < -2), 1, glass)
    i = np.hypot(x - .5, y - .8)
    iris = np.where(i < 5.6, np.where(i > 4.6, 15, np.where(i > 3.4, 11, 12)), 0)
    iris = np.where((i < 4.6) & (i > 1.8) & (np.sin(a * 9) > .55), 13, iris)
    glass = np.where(iris > 0, iris, glass)
    glass = np.where(i < 1.9, 1, glass)
    glass = np.where(np.hypot(x + 4, y + 4.4) < 2.1, 9, np.where((np.hypot(x + 4, y + 4.4) < 2.9) & (i > 4.6), 14, glass))
    glass = np.where(np.hypot(x - 4.5, y - 4.5) < 1.1, 13, glass)
    return np.where(q < 9.6, glass, out).astype(np.uint8)


def bow(a, b, deep, middle, n=12):
    """Points of the scalloped edge from a to b, drawn in towards the middle of the wing."""
    a, b, m = np.array(a, float), np.array(b, float), np.array(middle, float)
    c = (a + b) / 2 + (m - (a + b) / 2) * deep
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 2 * a + 2 * t * (1 - t) * c + t * t * b).tolist()


def inside(x, y, pts):
    on = np.zeros(x.shape, bool)
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        if ay != by:
            on ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
    return on


def wings(name):
    u = WINGS[name]
    r = canvas()
    root, foot = (10, -5), (13, 13)
    wrist = (25, -19 + u * .75)
    tips = [(45 - abs(u) * .1, -13 + u * 1.45), (42, 2 + u * 1.15), (33, 12 + u * .7), foot]
    middle = (20, 0)
    edge = [root, wrist]
    last = wrist
    for t in tips:
        edge += bow(last, t, .30 if last is wrist else .42, middle)
        last = t
    on = inside(r.x, r.y, [tuple(p) for p in edge])
    # the skin bulges between the fingers
    near = np.full(r.x.shape, 99.)
    for t in tips[:3]:
        (ax, ay), (bx, by) = wrist, t
        q = np.clip(((r.x - ax) * (bx - ax) + (r.y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
        near = np.minimum(near, np.hypot(r.x - ax - q * (bx - ax), r.y - ay - q * (by - ay)))
    r.put(np.where(on, -4 - 3.2 * np.exp(-near / 3.5) + .5 * np.sin(np.hypot(r.x - wrist[0], r.y - wrist[1]) * .9), OFF), SKIN, .02)
    fan = np.arctan2(r.y - wrist[1], r.x - wrist[0])
    away = np.hypot(r.x - wrist[0], r.y - wrist[1])
    vein = np.abs(np.sin(fan * 9 + .7 * np.sin(away * .45))) < .13 + .5 / np.maximum(away, 2)
    r.groove(on & vein & (away > 6) & (r.kind == SKIN), -.5, .16)
    r.tint = np.where(on, r.tint - .16 * np.clip((12 - r.x) / 10 + .4, 0, 1) - .10 * np.clip(1 - near / 3, 0, 1), r.tint)
    for t, w in zip(tips[:3], (1.5, 1.4, 1.3)):
        r.limb(wrist, t, w + .4, .7, -1, -3, SHELL, .05)
    r.limb(root, wrist, 3.2, 2.3, 0, 0, SHELL, 0, (.35, .7))
    r.ball(*wrist, 1, 3, 3, 3, JOINT)
    r.horn([wrist, (wrist[0] + 4, wrist[1] - 6), (wrist[0] + 11, wrist[1] - 8)], 2.2, 1)
    return paint(r)


def arms(closed):
    r = canvas()
    elbow, wrist = ((29, 17), (25, 32)) if closed else ((30, 16), (34, 31))
    tip, bend = ((8, 50), (20, 46)) if closed else ((26, 53), (37, 44))
    # the thin inner pair
    a, b = ((14, 34), (5, 42)) if closed else ((17, 34), (12, 45))
    r.limb((11, 24), a, 1.9, 1.5, -5, -5, SHELL, -.18, (.5,))
    r.horn([a, ((a[0] + b[0]) / 2 + 2.5, (a[1] + b[1]) / 2 + 1), b], 1.7, -5, SHELL, -.14)
    r.ball(*a, -4, 1.9, 1.9, 2, JOINT, -.1)
    # upper arm, forearm with a guard, claws
    r.limb((16, 10), elbow, 4.4, 3.4, -1, 1, SHELL, -.02, (.35, .6))
    r.limb(elbow, wrist, 2.6, 2.4, 0, 0, DARK)
    e, w = np.array(elbow), np.array(wrist)
    r.limb(e + (w - e) * .18, e + (w - e) * .86, 3.7, 3.1, 1.5, 1.5, SHELL, .04, (.5,))
    r.horn([e + [1, -1], e + [5, -3], e + [8, -8]], 2.0, 1, SHELL)
    r.ball(*elbow, 2, 3.4, 3.4, 3.6, JOINT)
    r.horn([wrist, (bend[0] - 6, bend[1] - 5), (tip[0] - 1 if closed else tip[0] - 2, tip[1] - 8)], 1.9, .5, SHELL, -.12)
    r.horn([wrist, bend, tip], 3.1, 2, SHELL, .14)
    r.ball(*wrist, 2, 2.7, 2.7, 3, JOINT)
    return paint(r)


def layers():
    """name -> picture. Drawn over each other: arms and body before the wings."""
    out = {"body": body(), "open": arms(False), "closed": arms(True)}
    out |= {n: wings(n) for n in WINGS}
    for a in out.values():                              # a sprite for a few pixels is not worth it
        cells = a.reshape(SIZE // 16, 16, SIZE // 16, 16)
        cells *= ((cells > 0).sum((1, 3), keepdims=True) > 7).astype(np.uint8)
    return out


FRAMES = [(w, a) for a in ("open", "closed") for w in WINGS]    # sprite maps m_watch0 to m_watch5
