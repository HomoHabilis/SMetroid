"""The pillar ruins: old masonry under moss, fluted columns, lamps on chains to grapple, and a green forest behind."""
import numpy as np

from noise import dither, fractal, noise, rgb, run_length, tiled
from relief import OFF, Relief
from metal import depth_map
from terrain import cells, outline

# colour 0 is transparent                              stone from shade to light ...
RUIN = rgb("000000", "040706", "0a110f", "131c1a", "1e2a27", "2c3835", "3c4947", "505c5b", "687273", "848c8f", "a4a9ac",
           "cbcdca", "14301c", "2a5230", "557f3e", "7fe4ea")
FOREST = rgb("000000", "020504", "040a08", "06110d", "081a14", "0a251c", "0d3226", "124131", "19533e", "246b50", "398866",
             "0d1417", "172124", "223034", "304145", "415458")
P = 64
MOSS = np.array([1, 12, 12, 13, 13, 14, 14])


def bricks(w, h, seed, course=16, small=.0):
    """Masonry that repeats: height of the stones, brightness of each, distance to the joint."""
    rng = np.random.default_rng(seed)
    z, tone = np.zeros((h, w)), np.zeros((h, w))
    y, x = np.mgrid[:h, :w] + .5
    grit = fractal(w, h, w // 5, h // 5, seed, 2) - .5
    pits = fractal(w, h, w // 9, h // 9, seed + 1, 2)
    crack = np.abs(fractal(w, h, 7, 5, seed + 2, 4) - .5)
    for r in range(h // course):
        cuts = [int(rng.integers(0, w))]
        while w - (cuts[-1] - cuts[0]) > 34:
            cuts.append(cuts[-1] + int(rng.integers(17, 31)))
        cuts.append(cuts[0] + w)
        for a, b in zip(cuts, cuts[1:]):
            rows = [(r * course, course)]
            if b - a > 20 and rng.random() < small:         # two thin stones in place of a thick one
                rows = [(r * course, course // 2), (r * course + course // 2, course // 2)]
            for y0, tall in rows:
                u = (x - a) % w
                on = (u < b - a) & (y > y0) & (y < y0 + tall)
                dx, dy = np.minimum(u, b - a - u), np.minimum(y - y0, y0 + tall - y)
                corner = np.hypot(np.maximum(3.2 - dx, 0), np.maximum(3.2 - dy, 0))
                edge = np.minimum(np.minimum(dx, dy), 3.2 - corner)
                lift = rng.uniform(-.4, .5) + (u - (b - a) / 2) * rng.uniform(-.03, .03) + (y - y0 - tall / 2) * rng.uniform(-.06, .06)
                z = np.where(on, np.where(edge < .6, 0, 2.2 + lift + np.minimum(edge, 2.6) * .6), z)
                tone = np.where(on, np.where(edge < .6, -.30, rng.uniform(-.15, .13)), tone)
    z = z + (z > 0) * (grit * 3.3 - np.clip(pits - .62, 0, 1) * 9 - 1.7 * (crack < .013))
    return z, tone + grit * .30 - .14 * ((crack < .013) & (z > 0))


def lit(z):
    """Brightness of a height map that repeats, light from above and a little from the left."""
    a, b = z - np.roll(z, 1, 0), z - np.roll(z, 1, 1)
    c, d = z - np.roll(z, -1, 0), z - np.roll(z, -1, 1)
    f = lambda q: np.clip(q, -2.4, 2.4)
    return f(a) * .11 + f(b) * .055 - f(c) * .085 - f(d) * .05


def shaft(h, seed):
    """A fluted column, 32 pixels wide with its shade, repeating every 64 rows. Brightness, 0 outside."""
    y, x = np.mgrid[:h, :32] + .5
    c = (x - 16) / 13.
    on = np.abs(c) < 1
    round_ = np.sqrt(np.clip(1 - c * c, 0, 1))
    angle = np.arcsin(np.clip(c, -1, 1))
    groove = np.cos(angle * 12)                             # flutes get narrower towards the edges
    v = .20 + .52 * np.clip(round_ * .75 - c * .42, 0, 1) + groove * .13 * round_
    grit = tiled(fractal(32, P, 9, 18, seed, 2), h, 32) - .5
    v += grit * .26
    drum = np.abs((y + 20) % P - 1)
    v = np.where(drum < 1, .07, np.where((drum < 2) & (y % P < 60), v + .12, v))
    chip = tiled(fractal(32, P, 5, 9, seed + 3, 2), h, 32)
    v = np.where((chip > .76), v * .62, np.where((chip > .73), v + .10, v))
    return np.where(on, np.clip(v, .05, 1), 0)


def stone(v, grain=.42):
    return dither(np.clip(v, 0, 1), 1, 11, grain)


def grass(out, m, seed, plants=True):
    """Moss on everything that can hold it, blades of grass above and creepers below."""
    h, w = m.shape
    top, bottom = run_length(m, 40), run_length(m[::-1], 40)[::-1]
    x = np.arange(w)
    thick = np.rint(2.2 + 5 * (tiled(noise(P, 1, 7, 1, seed), 1, w)[0] - .35) + 3 * (tiled(noise(P, 1, 23, 1, seed + 1), 1, w)[0] - .5))
    grit = tiled(noise(P, P, 24, 24, seed + 2), h, w)
    on = m & (top > 0) & (top <= thick[None])
    q = np.clip(1.15 - top / np.maximum(thick[None], 1) + (grit - .5) * .9, 0, 1)
    out = np.where(on, MOSS[np.clip(np.rint(q * 6), 0, 6).astype(int)], out)
    out = np.where(m & (top == thick[None] + 1) & (thick[None] > 0), 2, out)
    if not plants:
        return out
    out = out.copy()
    surface = np.zeros((h, w), bool)
    surface[:-1] = ~m[:-1] & m[1:]
    rng = np.random.default_rng(seed + 9)
    tall = np.where(rng.random(P) < .55, rng.integers(1, 5, P), 0)
    tall[[6, 7, 9, 38, 40, 41]] = [7, 5, 8, 6, 9, 5]
    lean = rng.integers(-1, 2, P)
    for y0, x0 in zip(*np.nonzero(surface)):
        n = tall[x0 % P]
        for i in range(n):
            xx = x0 + (lean[x0 % P] if i > n * .55 else 0)
            if 0 <= y0 - i and 0 <= xx < w and not m[y0 - i, xx]:
                out[y0 - i, xx] = 12 if i < n * .4 else 13 if i < n - 1 or n < 4 else 14
    under = np.zeros((h, w), bool)
    under[1:] = m[:-1] & ~m[1:]
    long_ = {3: 14, 5: 26, 6: 9, 11: 6, 17: 19, 19: 34, 20: 12, 26: 8, 31: 22, 33: 11, 41: 40, 43: 24, 44: 13, 50: 7, 55: 17, 57: 30, 61: 10}
    for y0, x0 in zip(*np.nonzero(under)):
        if x0 % P not in long_:
            continue
        n = long_[x0 % P]
        for i in range(n):
            sway = int(np.rint(np.sin(i * .28 + x0) * 1.2 * min(i / 8, 1)))
            yy, xx = y0 + i, x0 + sway
            if yy >= h or not 0 <= xx < w or m[yy, xx]:
                break
            out[yy, xx] = 12 if i % 7 < 4 else 13
            leaf = (i + x0) % 5
            for side in ((1,) if leaf == 1 else (-1,) if leaf == 3 else ()):
                if i > 2 and 0 <= xx + side < w and not m[yy, xx + side]:
                    out[yy, xx + side] = 13 if i < n - 4 else 14
    return out


def lamp():
    """What the grapple beam holds on to, 48 x 48 with the block itself in the middle: a stone lamp in an iron cage."""
    r = Relief(48, 48, 24, 24)
    x, y = np.abs(r.x), r.y
    r.put(np.where((x < 8) & (np.abs(y) < 8), 3 + np.minimum(8 - np.maximum(x, np.abs(y)), 2.2), OFF), 1, .10)
    r.groove((np.maximum(x, np.abs(y)) < 5.2), 3, .55)
    r.limb((-9.5, -9), (9.5, -9), 2.2, 2.2, 5, 5, 1, .04, (.2, .8))     # the eaves of a little roof
    r.horn([(-9, -10), (-6, -13), (0, -18)], 2.6, 4, 1, .0)
    r.horn([(9, -10), (6, -13), (0, -18)], 2.6, 4, 1, -.08)
    r.ball(0, -17, 5, 2.6, 2.6, 2.6, 1, .1)
    for s in (-1, 1):
        r.horn([(s * 8, 8), (s * 12, 4), (s * 11, -4)], 1.8, 4, 1, -.05)
    r.ball(0, 9.5, 5, 3.4, 2.2, 2, 1, 0)
    t, kind, edge, cover = r.light()
    out = np.where(cover > .45, np.where(edge > .45, 1, stone(t * .95, .3)), 0)
    yy, xx = np.mgrid[:48, :48] + .5 - 24
    q = np.abs(xx) + np.abs(yy)
    gem = np.where(q < 2.2, 11, np.where((yy < 0) & (xx < 1.5), 15, np.where((yy < 0) | (xx < -1.5), 10, 8)))
    gem = np.where((np.abs(np.abs(xx) - np.abs(yy)) < .6) & (q > 2.2), 15, gem)
    out = np.where(q < 5.2, gem, np.where(q < 6.2, 1, out))
    return out.astype(np.uint8)


def chain(out, x, y0, y1, free):
    """Iron links from y0 down to y1."""
    rows = [".48.", "4..8", "4..7", "4..7", "3..6", ".36.", ".57.", ".57."]
    for y in range(y0, y1):
        for i, c in enumerate(rows[(y1 - 1 - y) % 8]):
            if c != "." and free[y, x - 2 + i]:
                out[y, x - 2 + i] = int(c)


def ruins(room):
    mask = room.mask()
    for x, y in room.anchors:                               # those are drawn below
        mask[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = False
    h, w = mask.shape
    m = outline(mask, .34, 31, 1.6)
    m |= mask & ~np.roll(mask, 2, 0) & np.roll(mask, 4, 1) & np.roll(mask, -4, 1)
    y, x = np.mgrid[:h, :w]
    out = np.zeros((h, w), int)

    # columns stand behind Samus, so they lie in shade
    dim = np.zeros((h, w))
    for cx, y0, y1 in room.columns:
        cx = int(cx * 16)
        body = shaft(h, 41)[y0 * 16:y1 * 16] * .66
        shade = np.ones(len(body))
        shade[:26] = np.linspace(.42, 1, 26)                 # under what they carry
        body = body * shade[:, None]
        a = slice(y0 * 16, y1 * 16), slice(cx - 16, cx + 16)
        dim[a] = np.where(body > 0, body, dim[a])
        r = Relief(48, 16, 24, 16)                           # the foot
        r.limb((-19, -3), (19, -3), 3.2, 3.2, 0, 0)
        r.limb((-15.5, -8.6), (15.5, -8.6), 2.8, 2.8, 0, 0)
        r.limb((-14, -12.6), (14, -12.6), 1.7, 1.7, -1, -1)
        t, _, edge, cover = r.light()
        a = slice(y1 * 16 - 16, y1 * 16), slice(cx - 24, cx + 24)
        dim[a] = np.where(cover > .45, np.where(edge > .5, .05, np.clip(t * .70, .06, 1)), dim[a])
    out = np.where(dim > 0, stone(dim), out)

    z, tone = bricks(P * 2, P, 7, small=.22)
    v = tiled(.60 + lit(z) + tone, h, w)
    d = depth_map(m, 58).astype(float)
    top, under = run_length(m, 60), run_length(m[::-1], 60)[::-1]
    v = v * np.interp(d, [1, 10, 34, 58], [1.12, 1.04, .70, .40])
    v = np.where(top == 1, np.maximum(v, .72), np.where(top == 2, v + .10, v))
    v = np.where((under > 0) & (under < 7) & (top > 8), v * (.45 + under * .07), v)
    broken = tiled(fractal(P * 2, P, 7, 4, 77, 3), h, w)      # where the facing fell off, rubble shows
    k, f1, border, ex, ey, n = cells(P, P, 60, 12, .8)
    rubble = .34 + np.random.default_rng(3).uniform(-.12, .12, n)[k] - .16 * (ey > 1) + .12 * (ey < -1) - .3 * (border < .7)
    gone = (broken > .63) & (top > 14) & (d > 6)
    lip = (broken > .60) & ~gone & (top > 14) & (d > 5)
    v = np.where(gone, tiled(rubble, h, w) * np.interp(d, [6, 34, 58], [.85, .42, .22]), np.where(lip, v * .5, v))
    out = np.where(m, stone(np.maximum(v, .04)), out)

    # capitals: the blocks a column carries
    for cx, y0, y1 in room.capitals:
        cx = int(cx * 16)
        r = Relief(64, 32, 32, 0)
        r.put(np.where((np.abs(r.x) < 23.6) & (r.y > 0) & (r.y < 7.4), 6 + np.minimum(np.minimum(r.y, 7.4 - r.y), 1.6), OFF), 1, .12)
        r.groove(np.abs(np.abs(r.x) - 14.5) < .6, 1, .25)
        for i in range(-4, 5):                               # carved leaves
            r.limb((i * 4.1, 13), (i * 4.9, 7.5), 1.7, 2.7, 1.5 - abs(i) * .3, 3.4 - abs(i) * .3, 1, .02)
        r.limb((-16, 14.4), (16, 14.4), 1.7, 1.7, 1, 1)
        for s in (-1, 1):
            r.ball(s * 20, 11, 3, 3.6, 3.6, 3, 1, -.05)
            r.groove(np.hypot(r.x - s * 20, r.y - 11) < 1.2, 1.4, .4)
        t, _, edge, cover = r.light()
        px = np.where(edge > .5, 1, stone(t * 1.02, .3))
        a = slice(y0 * 16, y0 * 16 + 32), slice(cx - 32, cx + 32)
        out[a] = np.where(cover > .45, px, np.where(m[a], 0, out[a]))
        m[a] = False
        m[a] |= cover > .45

    free = ~m
    out = grass(out, m, 51)
    pic = lamp()
    for cx, y0 in room.hung:
        chain(out, cx, np.flatnonzero(m[:y0 * 16, cx])[-1] + 1, y0 * 16 + 2, free)
    for ax, ay in room.anchors:
        cx, cy = ax * 16 + 8, ay * 16 + 8
        up = np.flatnonzero(m[:cy - 18, cx])[-1] + 1
        chain(out, cx, up, cy - 18, free)
        a = slice(cy - 24, cy + 24), slice(cx - 24, cx + 24)
        out[a] = np.where(pic > 0, pic, out[a])
    for ix, iy, _ in room.items:
        out = altar(out, m, ix * 16 + 8, iy * 16 + 16)
    for ix, iy, _ in room.items:
        out[iy * 16:iy * 16 + 16, ix * 16:ix * 16 + 16] = 0
    return out.astype(np.uint8)


def altar(out, m, x, y):
    """Broken little pillars and ferns around an item. x, y: middle of the item's foot."""
    r = Relief(80, 32, 40, 32)
    for s, tall in ((-1, 21), (1, 15)):
        r.limb((s * 17, 1), (s * 17, -tall), 4.2, 3.6, 2, 2, 1, 0, (.3, .62))
        r.limb((s * 12.5, -1.4), (s * 21.5, -1.4), 2.4, 2.4, 4, 4)
        r.groove((np.abs(r.x - s * 17) < .5) & (r.y > -tall), 1, .2)
    r.put(np.where(r.y < -19 + (r.x + 17) * .9 + np.sin(r.x * 2) * 1.2, OFF, OFF))
    t, _, edge, cover = r.light()
    px = np.where(edge > .5, 1, stone(t * .92, .3))
    yy, xx = np.mgrid[:32, :80]
    for x0, tip, n in ((26, -7, 13), (28, -2, 16), (30, 4, 10), (53, 6, 14), (51, 1, 11), (56, 9, 8), (12, -5, 9), (68, 5, 9)):
        for i in range(n):
            t = i / n
            a, b = 31 - i, int(round(x0 + tip * t ** 1.8))
            for dx in range(-1 if t < .5 else 0, 1):
                if 0 <= b + dx < 80:
                    px[a, b + dx], cover[a, b + dx] = (12 if t < .35 else 13 if t < .8 else 14), 1
    a = slice(y - 32, y), slice(x - 40, x + 40)
    out[a] = np.where((cover > .45) & ~m[a], px, out[a])
    return out


def forest():
    """The background, 512 x 256 and seamless: light between the leaves of a deep green forest, old columns in it."""
    w, h = 512, 256
    y, x = np.mgrid[:h, :w]
    big = tiled(fractal(256, 256, 3, 3, 61, 3), h, w)
    glow = .27 + 1.35 * (big - .42)
    v = np.clip(glow, .02, 1) * (.72 + .5 * tiled(fractal(128, 128, 9, 7, 33, 3), h, w))
    v = np.tile(leaves(256, 256, v[:, :256], 1500, 5), (1, 2))
    out = dither(np.clip(v, 0, 1), 1, 10, .7)
    s = shaft(P, 47)
    for cx, width, tone in ((70, 24, 1.), (196, 14, .62), (330, 24, 1.), (430, 14, .62)):
        i = (np.arange(width) * 26 // width + 3).clip(3, 28)
        body = np.clip(np.tile(s[:, i], (h // P, 1)) * 1.75 - .28, 0, 1) * tone
        # shaded where leaves hang in front
        a = slice(None), slice(cx, cx + width)
        behind = tiled(fractal(128, 128, 4, 4, 91, 3), h, w)[a] > .57
        px = dither(np.clip(body, 0, 1), 11, 15, .5) if width > 20 else dither(np.clip(body, 0, 1), 11, 14, .5)
        out[a] = np.where(behind, np.minimum(out[a], 5), px)
    # dark boughs in front of it all
    clump = fractal(256, 256, 4, 5, 77, 5)
    near = np.tile(clump > .615, (1, 2))
    dark = np.tile(leaves(256, 256, np.full((256, 256), .13) + .5 * (clump - .615), 1300, 8), (1, 2))
    rim = near & ~np.roll(near, 1, 0)
    return np.where(near, np.where(rim, 4, dither(np.clip(dark, 0, 1), 1, 10, .5).clip(1, 4)), out).astype(np.uint8)


def leaves(w, h, light, n, seed):
    """Leaves laid over each other in clusters, hanging down; the light gives the brightness of each. Seamless."""
    rng = np.random.default_rng(seed)
    out = light * .55
    for i in range(n):
        x, y = int(rng.integers(w)), int(rng.integers(h))
        length, half, lean = rng.uniform(5, 9.5), rng.uniform(1.6, 2.8), rng.uniform(-.8, .8)
        b = light[y, x] * rng.uniform(.62, 1.30)
        yy, xx = np.mgrid[-1:11, -9:10]
        t = yy / length
        off = xx - lean * yy
        width = half * np.sin(np.pi * np.clip(t, 0, 1) ** .7)
        on = (np.abs(off) < width) & (t >= 0) & (t <= 1)
        shade = b * np.where(np.abs(off) < .5, 1.22, np.where(off < 0, 1.05, .78)) * (1.1 - .35 * t)
        a = (y + yy) % h, (x + xx) % w
        out[a] = np.where(on, shade, out[a])
    return out
