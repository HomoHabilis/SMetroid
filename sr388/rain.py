"""The rain cavern: leaning slabs of pale wet rock, and behind them curtains of water in teal light."""
import numpy as np

from metal import depth_map
from noise import BAYER, dither, fractal, noise, rgb, run_length, tiled
from terrain import cells, lay, outline

# colour 0 is transparent                              wet slate from shade to light ...
SLATE = rgb("000000", "03090c", "081419", "0f2128", "183139", "24444c", "34595f", "487174", "628b89", "82a69f", "a7c2b6", "cfe0d2",
            "f4fbf0", "12403a", "2a6a56", "7ad0e0")
DEEP_ = rgb("000000", "02090c", "041116", "061a20", "08242b", "0b2f37", "0f3c44", "144a52", "1b5a61", "256c71", "338083", "489697",
            "03161d", "0a3440", "1c6670", "6bb3b0")
P, DEEP = 64, 48


def slab_strip(kind):
    """Slabs that lean one way, each in front of the next, like books on a shelf. Row 0 is the surface."""
    seed = {"floor": 303, "ceiling": 311, "wall": 322}[kind]
    rng = np.random.default_rng(seed)
    v, u = np.mgrid[:DEEP, :P] + .5
    fine = fractal(P, 64, 22, 22, seed, 2)[:DEEP] - .5
    long_ = fractal(P, 64, 16, 4, seed + 2, 2)[:DEEP] - .5
    val = np.full((DEEP, P), .10) + fine * .10
    # back to front: small deep ones, then the big ones that make the surface
    rows = ((14, 9, 24, .34), (7, 8, 20, .55), (0, 9, 17, .80))
    for start, n, tall, light in rows:
        at = np.sort((np.arange(n) + rng.uniform(-.25, .25, n)) * P / n)
        for i in rng.permutation(n):
            lean = rng.uniform(.50, .72) * (1 if kind != "ceiling" else -1)
            half = rng.uniform(3.4, 5.2)
            t0 = start - rng.uniform(1, 3) if start == 0 else start + rng.uniform(-3, 3)
            t1 = t0 + tall * rng.uniform(.75, 1.2)
            c = (u - at[i] - lean * (v - t0) + P / 2) % P - P / 2
            along = (v - t0) / (t1 - t0)
            width = half * np.clip(1.15 - .55 * np.clip(along, 0, 1) ** 2, .3, 1.1)
            on = (np.abs(c) < width) & (v > t0 + np.abs(c) * .25) & (v < t1 - np.abs(c) * .7)
            q = c / width
            face = light * (.98 - .42 * along) - .10 * q + fine * .16 + long_ * .22
            face = np.where(q < -.62, face + .20, np.where(q > .55, face * .50, face))        # a wet edge and a dark side
            face = np.where(np.abs(np.abs(c) - width) < .75, np.where(c < 0, face + .06, .05), face)
            val = np.where(on, face, np.where((np.abs(c) < width + 1) & (v > t0) & (v < t1), np.minimum(val, .06), val))
    if kind == "floor":
        wet = 1.6 + 1.8 * noise(P, 1, 8, 1, seed)[0][None]
        val = np.where(v < wet, np.maximum(val, .84 + fine * .5), val)
    elif kind == "ceiling":
        val = np.where(v < 2, np.maximum(val * .8, .42 + fine), val * .82)
    else:
        val = np.where(v < 1.6, np.maximum(val, .66 + fine), val)
    fall = np.interp(v, [0, 14, 30, 48], [1, .86, .42, .20])
    return np.clip(val * fall, .03, 1)


def slate(room):
    from decor import standing
    mask = room.mask()
    h, w = mask.shape
    m = outline(mask, .5, 331, 2.6)
    m |= mask & ~np.roll(mask, 3, 0) & np.roll(mask, 5, 1) & np.roll(mask, -5, 1)
    (val,), depth, k, _ = lay(m, {n: (slab_strip(n),) for n in ("floor", "ceiling", "wall")}, 0)
    d = depth_map(m, 50)
    far = tiled(fractal(P, P, 5, 9, 341, 3), h, w)
    val = np.where(d > 42, .03 + .16 * np.clip(far - .45, 0, 1), val)
    out = np.where(m, dither(val, 1, 12, .5), 0).astype(int)
    # slime where the water runs down
    slime = tiled(fractal(P, P, 5, 4, 347, 3), h, w)
    out = np.where(m & (slime > .66) & (depth > 2) & (depth < 26) & (out > 2) & (out < 9), np.where(out > 5, 14, 13), out)
    out = splash(out, m)
    return standing(out, m, room)


def splash(out, m):
    """Drops that burst on every floor, and water that beads under every ledge."""
    h, w = m.shape
    out = out.copy()
    crowns = {5: (0, 4), 8: (-2, 6), 11: (1, 3), 21: (2, 7), 24: (-1, 4), 34: (-2, 5), 37: (1, 8), 40: (2, 4), 51: (-1, 6), 54: (2, 5), 61: (0, 3)}
    beads = {3: 5, 10: 3, 17: 8, 26: 4, 31: 11, 42: 3, 47: 6, 55: 4, 59: 9}
    for y in range(1, h):
        for x in np.flatnonzero(m[y] & ~m[y - 1]):
            if x % P in crowns:
                lean, up = crowns[x % P]
                for i in range(1, up + 1):
                    a, b = y - i, x + int(round(lean * i / up))
                    if a >= 0 and 0 <= b < w and not m[a, b] and (i < up - 1 or i == up):
                        out[a, b] = 12 if i in (1, up) else 10
        for x in np.flatnonzero(~m[y] & m[y - 1]):
            for i in range(beads.get(x % P, 0)):
                if y + i < h and not m[y + i, x]:
                    out[y + i, x] = 12 if i == beads[x % P] - 1 else 9 if i % 3 else 7
    return out


def curtain():
    """512 x 256 and seamless: far rock pillars behind sheets of falling water."""
    w, h = 512, 256
    y, x = np.mgrid[:h, :w]
    big = tiled(fractal(256, 256, 3, 2, 353, 3), h, w)
    sheet = tiled(fractal(256, 256, 30, 2, 359, 3), h, w)                  # upright streaks
    thread = tiled(fractal(256, 256, 90, 4, 367, 2), h, w)
    v = .20 + .62 * (big - .30) + .34 * (sheet - .5) + .22 * (thread - .5)
    out = dither(np.clip(v, 0, 1), 1, 9, .7).astype(int)
    bright = (thread > .70) & (sheet > .50)
    out = np.where(bright, np.where((y + x * 7) % 23 < 15, 10, 11), out)
    # rock pillars in the distance, worn thin in the middle of the screen
    z = tiled(fractal(128, 256, 7, 18, 373, 4), h, w)
    lit = np.clip(.5 + (z - np.roll(z, (2, 2), (0, 1))) * 5, 0, 1)
    wobble = np.array([noise(1, 256, 1, 9, 380 + i)[:, 0] + .4 * noise(1, 256, 1, 31, 390 + i)[:, 0] - .7 for i in range(4)])
    for i, (cx, thin, thick) in enumerate(((60, 12, 36), (188, 7, 20), (300, 16, 46), (420, 8, 26))):
        far = i % 2
        half = thin + (thick - thin) * np.abs((y - 128) / 128) ** 2.4 + 9 * wobble[i][y]
        c = (x - cx + w // 2) % w - w // 2
        q = c / np.maximum(half, 1)
        shade = np.sqrt(np.clip(1 - q * q, 0, 1)) * .55 - .30 * q + .75 * (lit - .5) + .15 * (z - .5)
        px = np.array([1, 1, 12, 12, 13, 13, 14] if not far else [2, 3, 3, 4, 5, 6, 6])[np.clip(np.rint(shade * 7 + tiled(BAYER, h, w) * 1.1), 0, 6).astype(int)]
        px = np.where((q < -.55) & (q > -.9) & (thread > .55), 10 if not far else 7, px)
        out = np.where(np.abs(q) < 1, np.where((thread > .74), 9, px), out)
    return out.astype(np.uint8)
