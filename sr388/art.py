"""Draws everything the room shows. Nothing here is copied: the pictures come out of noise and shapes."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def rgb(*h):
    return np.array([[int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in h], np.uint8)


# colour 0 is transparent (shows black)
ICE = rgb("000000", "05080c", "0c1319", "142029", "1e303a", "2b4650", "3b5f69", "4f7c84", "68999f", "86b5b8",
          "a5cfcf", "c3e4e1", "ddf4f0", "f6fffc", "33404a", "56666c")
ROCK = rgb("000000", "080a10", "0e1118", "161a22", "1f252c", "2a3338", "364347", "435255", "506163", "5d7071",
           "6a7f7f", "788e8d", "879d9b", "97adaa", "a9bfbb", "121820")
STONE = rgb("000000", "030102", "0c0304", "180708", "260c0b", "38130e", "4c1b12", "632617", "7c331d", "964325",
            "b0572f", "c66d3d", "da8850", "eba66c", "1a0a10", "f6c890")
GLOW = rgb("000000", "020102", "160404", "2a0705", "400c06", "571307", "6f1c08", "88280a", "a0370d", "b84812",
           "cb5b18", "da7020", "02040f", "050920", "090f30", "0c0608")
PLANT = rgb("000000", "160c04", "2c2408", "5a5a10", "8c8418", "bcb028", "ece468", "701008", "c82018", "ffb0a0", "f08020",
            "f8d060", "304010", "482008", "a09830", "fffff0")
FIRE = rgb("000000", "601008", "902008", "c03808", "e05810", "f88020", "ffa838", "ffd060", "fff0a0", "ffffff", "401008",
           "200804", "b04818", "d87828", "ffc050", "ffe890")
WATCHER = rgb("000000", "120a14", "2e2030", "4a3848", "6a5264", "8a7080", "ab909c", "ccb2b8", "e8d4d4", "fff6f0", "203468",
              "6c1010", "c82418", "ff8858", "90a8d8", "3a1c2a")
ORB = rgb("000000", "3c0818", "701028", "a81c30", "e03830", "f86c40", "ffa060", "ffd090", "fff0d0", "ffffff", "401008",
          "200804", "b04818", "d87828", "ffc050", "ffe890")
METAL = rgb("000000", "08060a", "120e14", "1c1720", "28212c", "372e3a", "4a3f4c", "605360", "7a6a76", "96848e", "b09ea6",
            "c8b8bc", "e0d4d4", "fbf4f0", "141018", "2c2430")
DUCTS = rgb("000000", "030204", "070509", "0b080e", "100c13", "16111a", "1d1722", "261e2c", "302638", "8c6a50", "40344a",
            "504058", "605068", "706078", "807088", "100c10")
BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) + .5) / 16 - .5


def noise(w, h, cx, cy, seed):
    """Smooth noise in 0..1 that repeats every w x h pixels, cx x cy cells."""
    g = np.random.default_rng(seed).random((cy, cx))
    x, y = np.arange(w) * cx / w, np.arange(h) * cy / h
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = x - x0, y - y0
    fx, fy = fx * fx * (3 - 2 * fx), (fy * fy * (3 - 2 * fy))[:, None]
    a, b = g[y0][:, x0], g[y0][:, (x0 + 1) % cx]
    c, d = g[(y0 + 1) % cy][:, x0], g[(y0 + 1) % cy][:, (x0 + 1) % cx]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fractal(w, h, cx, cy, seed, octaves=3):
    s, n, a = 0, 0, 1.
    for o in range(octaves):
        s, n, a = s + a * noise(w, h, cx << o, cy << o, seed + o), n + a, a * .55
    return s / n


def tiled(a, h, w):
    return np.tile(a, (-(-h // a.shape[0]), -(-w // a.shape[1])))[:h, :w]


def dither(v, lo, hi, strength=.9):
    """Brightness 0..1 to colour numbers lo..hi, with an ordered pattern."""
    f = v * (hi - lo) + lo + tiled(BAYER, *v.shape) * strength
    return np.clip(np.rint(f), lo, hi).astype(np.uint8)


def run_length(m, limit):
    """For each solid pixel: solid pixels between it and the nearest open one above (including itself)."""
    d = np.zeros(m.shape, int)
    d[0] = np.where(m[0], limit, 0)
    for y in range(1, len(m)):
        d[y] = np.where(m[y], np.minimum(d[y - 1] + 1, limit), 0)
    return d


def soft(m, radius):
    """Blurred 0..1; what lies outside the map continues its edge."""
    p = 24
    big = np.pad(m, p, mode="edge").astype(np.uint8) * 255
    return np.asarray(Image.fromarray(big).filter(ImageFilter.GaussianBlur(radius)), float)[p:-p, p:-p] / 255


def natural(mask, rough, seed, radius=5):
    """The mask with rounded corners and an uneven outline that repeats every 64 pixels."""
    h, w = mask.shape
    bumps = tiled(fractal(64, 64, 5, 5, seed, 3), h, w) - .5
    return soft(mask, radius) + bumps * rough > .5


def depth(m, limit=48):
    """How far inside each pixel is, counted from the open space."""
    d, p = np.zeros(m.shape, int), np.pad(m, 1, mode="edge")
    for i in range(limit):
        d += p[1:-1, 1:-1]
        q = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
        if i % 2:
            q &= p[:-2, :-2] & p[:-2, 2:] & p[2:, :-2] & p[2:, 2:]
        p = np.pad(q, 1, mode="edge")
    return d


def spike(out, x0, y0, half, tall, free, sprite=False):
    """An icicle: clear glass, a light left edge, a bright tip. Used for the falling ones too."""
    for y in range(-4, tall):
        width = half * (1 - max(y, 0) / tall) ** .85 * (1.35 if y < 2 else 1) + (.7 if y % 7 < 2 and 2 < y < tall - 5 else 0)
        for x in range(int(-width - 1), int(width + 2)):
            if abs(x) > width or not (0 <= y0 + y < out.shape[0] and 0 <= x0 + x < out.shape[1]) or not free[y0 + y, x0 + x]:
                continue
            u = (x + width) / (2 * width + .01)
            c = 12 if u < .2 else 9 if u < .4 else 11 if u < .55 else 8 if u < .75 else 5
            if y > tall * .7:
                c += 1
            if y < 2:
                c = min(c + 1, 12)
            if (y * 5 + x0) % 11 == 0:
                c -= 2
            out[y0 + y, x0 + x] = c


def ice(room):
    """The foreground: thick clouded ice that fades into dark rock, with icicles below."""
    mask = room.mask()
    h, w = mask.shape
    m = natural(mask, .5, 5)
    # a little snow lies on the floors, and never less than the floor itself
    m |= mask & ~np.roll(mask, 2, 0) & np.roll(mask, 5, 1) & np.roll(mask, -5, 1)
    d = depth(m)
    top = run_length(m, 48)
    bottom = run_length(m[::-1], 48)[::-1]
    P = 64
    warp = (fractal(P, P, 3, 3, 33) * 26).astype(int)
    y, x = np.mgrid[:P, :P]
    veins = fractal(P, P, 4, 5, 11, 4)[(y + warp) % P, (x + warp // 2) % P]
    clouds = tiled(np.clip((veins - .5) * 2.6 + .5, 0, 1), h, w)
    grain = tiled(noise(P, P, 24, 24, 9), h, w)
    crack = tiled(np.abs(fractal(P, P, 2, 2, 27, 2)[(y + warp) % P, (x + y) % P] - .5), h, w)

    body = .42 + .36 * clouds + .08 * (grain - .5)
    body = np.where(crack < .014, body + .16, body)                 # bright fissures
    body = np.where((crack >= .014) & (crack < .035), body - .07, body)
    crest = tiled(3 + 5 * noise(P, 1, 7, 1, 3), h, w)
    snow_line = np.where(top <= crest, .93 + .1 * grain, 0) * (top <= bottom + 40)
    rim = np.where(d <= 1, .74, np.where(d <= 2, .62, 0))
    v = np.maximum(np.maximum(body, snow_line * (top < 12)), rim)
    v = np.where((bottom <= 2) & (top > 4), .34, v)                 # the shaded edge of ceilings
    # the ice ends in broken facets, dark rock behind
    facet = tiled(np.abs(fractal(P, P, 5, 3, 52, 1) - .5) * 2 + .5 * noise(P, P, 9, 5, 53), h, w)
    reach = 13 + 15 * facet + 6 * (clouds - .5)
    inner = .115 + .05 * tiled(fractal(P, P, 3, 6, 14), h, w) + .05 * (np.abs(d - reach - 3) < 1.5)
    fade = np.clip((d - reach) / 9, 0, 1) ** .7
    v = v * (1 - fade) + inner * fade
    v = np.where(d > 34, .12, v)
    out = np.where(m, dither(np.clip(v, 0, 1), 1, 13, .45), 0).astype(np.uint8)

    # icicles in loose groups, none two alike within a stretch of 64 pixels
    free = ~m | (bottom <= 4)
    under = np.zeros((h, w), bool)
    under[1:] = m[:-1] & ~m[1:]
    group = [(4, 3, 11), (12, 5, 27), (20, 2, 8), (25, 3, 15), (43, 4, 20), (50, 2, 7), (60, 2, 5)]
    for y0, x0 in zip(*np.nonzero(under)):
        for gx, half, tall in group:
            if x0 % 64 == gx and mask[max(y0 - 8, 0), x0]:
                spike(out, x0, y0, half, tall, free)
    # each falling icicle grows from a thick root with small ones around it
    for kind, ex, ey, *_ in room.enemies:
        if kind == "icicle":
            x0, y0 = int(ex * 16), int(ey * 16) - 16
            while y0 > 0 and not m[y0 - 1, x0]:
                y0 -= 1
            out[y0:y0 + 40, x0 - 16:x0 + 16] = np.where(m[y0:y0 + 40, x0 - 16:x0 + 16], out[y0:y0 + 40, x0 - 16:x0 + 16], 0)
            for dx, half, tall in ((-13, 2, 9), (12, 2, 12), (-8, 3, 15), (8, 3, 11)):
                spike(out, x0 + dx, y0, half, tall, free)
            spike(out, x0, y0, 10, 9, free)
    return shrines(out, room, crystal)


def crystal(out, x, y):
    """Ice crystals around an item. x, y: middle of the item's foot."""
    im = Image.new("L", (out.shape[1], out.shape[0]))
    d = ImageDraw.Draw(im)
    for foot, tip, up, half in ((-15, -21, 17, 3), (15, 22, 14, 3), (-11, -14, 25, 4), (11, 13, 21, 4), (-19, -27, 8, 2), (19, 27, 8, 2)):
        p, f = (x + tip, y - up), y + min(abs(foot) - 6, 16)     # they stand on the slopes of a mound
        d.polygon([(x + foot - half, f), p, (x + foot, f)], fill=12)
        d.polygon([(x + foot, f), p, (x + foot + half, f)], fill=7)
        d.line([(x + foot - half, f), p], fill=13)
        d.line([(x + foot + half, f), p], fill=4)
    a = np.array(im)
    return np.where((a > 0) & (out == 0), a, out)


def shrines(out, room, draw):
    for x, y, _ in room.items:
        out = draw(out, x * 16 + 8, y * 16 + 16)
    for x, y, _ in room.items:                          # the item itself is drawn by the game
        out[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = 0
    return out.astype(np.uint8)


def hollow(w, h, cx, cy, rx, ry, seed):
    x = (np.arange(w) - cx + w / 2) % w - w / 2
    y = (np.arange(h) - cy + h / 2) % h - h / 2
    r = (np.abs(x[None] / rx) ** 2.6 + np.abs(y[:, None] / ry) ** 2.6) ** (1 / 2.6)
    return r + .55 * (fractal(w, h, w // 32, h // 24, seed, 4) - .5)


def cave():
    """The background, 512 x 256 and seamless: pale streaked rock with dark hollows."""
    w, h = 512, 256
    P = 128
    warp = (fractal(P, P, 4, 4, 33) * 22).astype(int)
    y, x = np.mgrid[:P, :P]
    streak = fractal(P, P, 3, 9, 31, 4)[(y + warp) % P, x]
    cloud = fractal(P, P, 2, 3, 41, 3)[(y + warp) % P, x]
    lit = np.clip((streak - np.roll(streak, (2, 1), (0, 1))) * 3, -.12, .16)      # light from above on each ridge
    pale = np.round((.18 + .75 * (.5 * streak + .5 * cloud) + lit) * 9) / 9
    d = 64
    craggy = np.abs(fractal(d, d, 4, 6, 51, 3) - .5) * 2
    dark = np.round((.02 + .42 * craggy) * 12) / 12
    pale, dark = tiled(pale, h, w), tiled(dark, h, w)
    v = pale
    for cx, cy, rx, ry, s in ((330, 150, 104, 54, 61), (95, 60, 74, 24, 71)):
        r = hollow(w, h, cx, cy, rx, ry, s)
        rim = np.clip((r - .62) / .36, 0, 1)
        v = np.where(r < 1, dark * (.45 + .75 * rim) + .10 * rim, v)
        v = np.where((r >= 1) & (r < 1.07), v * .7, v)
    return dither(np.clip(v, 0, 1), 1, 13, .55)


def paint(rows, legend):
    return np.array([[legend[c] for c in r] for r in rows], np.uint8)


def rock(room):
    """The foreground of the lava cave: heaped boulders lit by the fire, around black rock."""
    mask = room.mask()
    h, w = mask.shape
    P = 64
    m = natural(mask, .75, 15, 6)
    rng = np.random.default_rng(3)
    d = depth(m, 30)
    y, x = np.mgrid[:h, :w]
    light, crack = np.zeros((h, w)), np.zeros((h, w), bool)
    # stones in rings, the inner ones first, so that the outer ones lie on top
    stones = []
    for _ in range(900):
        px, py, r = rng.integers(P), rng.integers(P), rng.choice([4, 5, 6, 7, 9, 11], p=[.2, .24, .22, .16, .12, .06])
        if all(np.hypot((px - qx + 32) % P - 32, (py - qy + 32) % P - 32) > (r + q) * .56 for qx, qy, q, *_ in stones):
            stones.append((px, py, r, rng.uniform(.75, 1.25), rng.uniform(-.5, .5), rng.uniform(-.12, .12)))
    chips = tiled(fractal(P, P, 9, 9, 44, 2), h, w) - .5
    for ring in (3, 2, 1, 0):
        for sx, sy, r, squash, turn, tone in stones:
            for cy in range(sy - P, h + P, P):
                for cx in range(sx - P, w + P, P):
                    if not (0 <= cx < w and 0 <= cy < h) or not m[cy, cx] or min(d[cy, cx] // 7, 3) != ring or d[cy, cx] > 26:
                        continue
                    s = r + 4
                    box = np.s_[max(cy - s, 0):cy + s + 1, max(cx - s, 0):cx + s + 1]
                    X, Y = (x[box] - cx) / r, (y[box] - cy) / r
                    u, v = (X * np.cos(turn) + Y * np.sin(turn)) * squash, (Y * np.cos(turn) - X * np.sin(turn)) / squash
                    q = np.hypot(u, v) + chips[box] * .5
                    z = np.sqrt(np.clip(1 - q * q, 0, 1))
                    lit = .34 - .5 * X - .55 * Y + .42 * z + chips[box] * .5 + tone
                    lit = np.round(lit * 7) / 7                             # flat facets
                    fade = (1, .62, .3, .13)[ring]
                    on = q < 1
                    light[box] = np.where(on, np.clip(lit, .1, 1) * fade, light[box])
                    crack[box] = np.where(on, q > 1 - 1.3 / r, crack[box])
    v = np.where(crack, light * .25, light)
    v = np.maximum(v, .05 + .16 * np.clip(chips + .5, 0, 1) * np.clip(1.3 - d / 14, 0, 1))
    out = dither(np.clip(v, 0, 1), 1, 13, .4)
    # the outline is made of the stones themselves
    shape = (light > 0) & (soft(mask, 2) > .06) | m
    shape |= mask & (soft(mask, 3) > .97)
    return shrines(np.where(shape, out, 0).astype(np.uint8), room, horns)


def horns(out, x, y):
    """Curved stone horns around an item."""
    im = Image.new("L", (out.shape[1], out.shape[0]))
    d = ImageDraw.Draw(im)
    for s in (-1, 1):
        for foot, out_, up, half in ((14, 5, 25, 4), (20, 6, 13, 3)):
            last = None
            for i in range(9):
                t = i / 8
                cx, cy, r = x + s * (foot + out_ * np.sin(t * 2.6)), y + foot - 5 - (up + foot - 5) * t, half * (1 - t) + .4
                if last:
                    d.polygon([(last[0] - last[2], last[1]), (cx - r, cy), (cx + r, cy), (last[0] + last[2], last[1])], fill=9)
                    d.line([(last[0] - last[2], last[1]), (cx - r, cy)], fill=13)
                    d.line([(last[0] + last[2], last[1]), (cx + r, cy)], fill=4)
                last = cx, cy, r
    a = np.array(im)
    return np.where((a > 0) & (out == 0), a, out)


def glow():
    """The background of the lava cave: firelight from below, night blue above, dark peaks between."""
    w, h = 512, 256
    x, y = np.arange(w), np.arange(h)[:, None]
    smoke = tiled(fractal(128, 128, 2, 3, 61, 3), h, w)
    # the lowest rows continue into the first ones out of sight, behind the status bar
    heat = np.clip((y - 70) / 165., 0, 1) ** 1.25 * (.72 + .56 * smoke)
    warm = dither(np.clip(heat, 0, 1), 1, 11, .9)
    blue = dither(np.clip((smoke - .42) * 2.4, 0, 1), 12, 14, 1.0)
    sky = (heat + .22 * (smoke - .5)) < .07
    out = np.where(sky, np.where(smoke > .5, blue, 1), warm)

    def ridge(cells, seed, base, tall):
        n = fractal(w, 1, cells, 1, seed, 5)[0]
        return base - tall * np.abs(n - .5) * 2.6
    far = y > ridge(5, 71, 226, 150)
    near = y > ridge(4, 82, 246, 120)
    out = np.where(far, np.where(out >= 12, 1, np.maximum(1, np.minimum(out, 12) * 5 // 11)), out)
    out = np.where(near, 1, out)
    return out.astype(np.uint8)


def arm():
    """Samus's left forearm and hand reaching up to a ledge on the left. Colours of her own palette."""
    rows = ["................",
            "................",
            "..33333.........",
            ".32222a3........",
            ".3a2b2ab3.......",
            "..3b3bab3.......",
            "...3.3a2b3......",
            "......3a2b3.....",
            "......3ca2b3....",
            ".......3ca2b3...",
            ".......3bc2a3...",
            "........3bca23..",
            ".........3bcaa3.",
            "..........3bbc3.",
            "...........3333.",
            "................"]
    return paint(rows, {".": 0, "3": 3, "2": 2, "a": 10, "b": 11, "c": 12})


def skier(deep):
    """Samus's legs braced across the direction of travel, 32 x 32, sliding right. Colours of her own palette."""
    k = 8
    sheen = [3, 11, 11, 10, 10, 2, 2, 6]                 # outline, dark to bright yellow
    out = np.zeros((32, 32), np.uint8)
    y, x = (np.mgrid[:32 * k, :32 * k] + .5) / k
    drop = 3 if deep else 0

    def limb(parts, dim):
        """Rounded pieces, each (x0, y0, x1, y1, radius at both ends), lit from the upper left."""
        tone = np.full(x.shape, -1.)
        for x0, y0, x1, y1, r0, r1 in parts:
            dx, dy = x1 - x0, y1 - y0
            t = np.clip(((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy), 0, 1)
            ox, oy, r = x - x0 - t * dx, y - y0 - t * dy, r0 + t * (r1 - r0)
            d = np.hypot(ox, oy) / r
            lit = .62 - .42 * ox / r - .34 * oy / r - .25 * d - dim
            tone = np.where(d < 1, np.where(d > 1 - 1.15 / r, 0, np.clip(lit, .12, .99)), tone)
        small = tone.reshape(32, k, 32, k)
        cover = (small >= 0).mean((1, 3)) > .5
        dark = ((small >= 0) & (small < .05)).mean((1, 3)) > .4
        mean = np.where(small > .05, small, 0).sum((1, 3)) / np.maximum((small > .05).sum((1, 3)), 1)
        c = np.array(sheen)[np.clip((mean * 8).astype(int), 1, 7)]
        out[cover] = np.where(dark, 3, c)[cover]
    s = 1 + drop
    # the far leg reaches ahead, the near one is bent under her; both boots point the same way
    limb([(17, s + 2, 23, s + 9, 4.2, 3.6), (23, s + 9, 25, 20, 3.4, 2.7), (24, 24, 29, 25.2, 2.4, 2.2),
          (25, 20, 25, 23.5, 3.2, 3)], .22)
    limb([(13, s + 2, 10, s + 10, 4.8, 4), (10, s + 10, 8, 20, 3.9, 2.9), (7, 24, 13, 25.2, 2.6, 2.3),
          (8, 20, 7.5, 23.5, 3.5, 3.2)], 0)
    limb([(12, s, 17, s, 3.3, 3)], .3)
    return out


LEG_PLACES = [(-14, -6), (2, -6), (-14, 10), (2, 10)]    # of the four 16 x 16 parts, from Samus's middle


def snow():
    """Chips of ice thrown up by her boots, 8 x 8 each. Colours of the icicles."""
    rows = ["................................",
            "................................",
            "..86.............6..............",
            ".886......8.....86........6.....",
            "..6......86..........6..........",
            "....................8......8....",
            "................................",
            "................................"]
    return paint(rows, {".": 0, "8": 13, "6": 10})


def chips(t):
    """Where the six chips are in step t of 16: x and y from Samus's middle when she slides right, and picture."""
    out = []
    for i, (x, up, away) in enumerate(((19, 1.7, 1.1), (16, 2.3, .3), (22, 1.2, .5), (-5, 1.5, -1.2), (-8, 2.1, -1.7), (17, 1.3, -.8))):
        a = (t + i * 7) % 16
        out.append((round(x + away * a), min(round(16 - up * a + .13 * a * a), 16), a // 4 if a < 15 else 3))
    return out


def icicle():
    """Sheet of 128 x 16 pixels: icicle (upper, lower half), a stump, shards. Its colours are the room's."""
    a = np.zeros((36, 16), np.uint8)
    spike(a, 7, 4, 6, 32, np.ones(a.shape, bool))
    a = a[4:]
    sheet = np.zeros((16, 128), np.uint8)
    sheet[:, 0:16], sheet[:, 16:32] = a[:16], a[16:]
    sheet[0:8, 32:40] = a[16:24, 4:12]                      # stump while it grows back
    shapes = [[(1, 6), (3, 0), (6, 5)], [(0, 2), (7, 1), (4, 7)], [(2, 1), (6, 3), (3, 7)],
              [(1, 5), (4, 1), (6, 6)], [(2, 2), (5, 3), (3, 5)], [(3, 2), (5, 4), (2, 5)]]
    for i, p in enumerate(shapes):
        im = Image.new("P", (8, 8))
        q = ImageDraw.Draw(im)
        q.polygon(p, fill=9, outline=6)
        q.point([p[0], tuple(np.mean(p, 0).astype(int))], fill=13)
        x, y = [(40, 0), (48, 0), (56, 0), (32, 8), (40, 8), (48, 8)][i]
        sheet[y:y + 8, x:x + 8] = np.array(im)
    return sheet


def plant():
    """A wall plant with a red eye, looking right: shut and open, 16 x 16 each."""
    sheet = np.zeros((16, 32), np.uint8)
    for i, gape in enumerate((1, 4)):
        im = Image.new("P", (16, 16))
        d = ImageDraw.Draw(im)
        d.polygon([(0, 15), (1, 9), (4, 10), (7, 15)], fill=3, outline=1)             # leaves at the wall
        d.polygon([(0, 0), (1, 6), (4, 5), (5, 0)], fill=3, outline=1)
        d.line([(2, 14), (3, 11)], fill=5)
        d.line([(1, 1), (2, 4)], fill=5)
        d.polygon([(2, 7), (6, 7 + gape // 2), (15, 7 + gape), (9, 11 + gape // 2), (4, 12)], fill=4, outline=1)   # lower beak
        d.polygon([(2, 8), (3, 3), (8, 2), (15, 7 - gape), (7, 8 - gape // 2)], fill=5, outline=1)                 # upper beak
        d.line([(8, 3), (13, 6 - gape // 2)], fill=6)
        d.ellipse([3, 3, 8, 8], fill=8, outline=1)
        d.point([(5, 4), (6, 4), (5, 5)], fill=9)
        if gape > 2:
            d.line([(8, 8), (11, 8)], fill=10)
        sheet[:, i * 16:i * 16 + 16] = np.array(im)
    return np.pad(sheet, ((0, 0), (0, 96)))


def fire():
    """Two frames of a flying flame, 32 x 16 each, and three of it bursting. Flies right."""
    sheet = np.zeros((16, 128), np.uint8)
    y, x = np.mgrid[:16, :32] + .5
    for i in range(2):
        n = fractal(32, 16, 8, 4, 90 + i, 2)
        u = (x - 23) / np.where(x > 23, 8, 23)
        half = np.where(x > 23, 7, 7 * (1 - np.abs(u) ** 1.3) + .5)
        r = np.hypot(u, (y - 8) / half)
        v = 1.08 - r + .55 * (n - .5)
        sheet[:, i * 32:i * 32 + 32] = np.where(v > .08, np.clip((v * 10).astype(int) + 1, 1, 9), 0)
    y, x = np.mgrid[:16, :16] + .5
    for i, (a, b) in enumerate(((0, 6), (2, 7.5), (5, 8))):
        n = fractal(16, 16, 4, 4, 95 + i, 2)
        r = np.hypot(x - 8, y - 8) + 4 * (n - .5)
        sheet[:, 64 + i * 16:80 + i * 16] = np.where((r < b) & (r >= a), np.clip(9 - (r * 1.1).astype(int) - i, 1, 9), 0)
    return sheet


def watcher(flap, closed):
    """One frame of the one-eyed flyer, 96 x 96. flap: 0 wings up, 1 wings down. closed: claws together."""
    k = 4                                               # drawn large, then averaged
    light = Image.new("L", (96 * k, 96 * k))            # brightness, 20 for each step of the palette
    d = ImageDraw.Draw(light)

    def shape(pts, c, line=1):
        """The right half and its mirror image. Coordinates from the middle of the eye."""
        for s in (1, -1):
            q = [((48 + s * x) * k, (36 + y) * k) for x, y in pts]
            d.polygon(q, fill=c * 20)
            if line:
                d.line(q + q[:1], fill=20 * line, width=k + 1, joint="curve")
    up = -5 if flap == 0 else 6
    # wings: a leathery fan between two spars
    shape([(8, -4), (20, -15 + up), (29, -18 + up), (35, -13 + up), (37, -2 + up), (33, 4 + up), (35, 11 + up), (27, 9 + up), (24, 14), (12, 9)], 6)
    shape([(12, -3), (28, -15 + up), (31, -4 + up), (24, 4), (14, 5)], 7, 0)
    shape([(10, 2), (31, -13 + up), (32, -11 + up), (12, 5)], 4, 0)
    shape([(10, 5), (30, 5 + up), (30, 7 + up), (12, 8)], 4, 0)
    shape([(33, -15 + up), (42, -20 + up), (36, -11 + up)], 8)
    # arms: shoulder, forearm, claw; the inner pair is thinner
    if closed:
        shape([(10, 14), (17, 20), (15, 29), (6, 38), (12, 28), (12, 21)], 4)
        shape([(15, 6), (25, 8), (31, 18), (28, 26), (22, 24), (22, 14)], 6)
        shape([(22, 23), (30, 25), (26, 38), (8, 52), (18, 38)], 7)
        shape([(8, 52), (16, 47), (14, 43)], 9, 0)
    else:
        shape([(10, 14), (19, 18), (21, 27), (15, 38), (16, 27), (13, 21)], 4)
        shape([(15, 6), (27, 6), (35, 16), (33, 25), (27, 23), (25, 13)], 6)
        shape([(26, 22), (35, 24), (37, 36), (30, 51), (30, 36)], 7)
        shape([(30, 51), (36, 41), (32, 39)], 9, 0)
    # body and head
    shape([(0, 8), (13, 8), (17, 16), (13, 24), (7, 27), (0, 27)], 6)
    shape([(0, 14), (9, 14), (8, 17), (0, 17)], 8, 0)
    shape([(0, 20), (8, 20), (7, 22), (0, 22)], 3, 0)
    shape([(0, -21), (8, -17), (14, -9), (16, 1), (0, 4)], 6)
    shape([(0, -19), (6, -15), (9, -9), (0, -9)], 8, 0)
    shape([(0, -27), (2, -20), (0, -20)], 9)
    shape([(12, -4), (25, -6), (13, 4)], 8)             # horns beside the eye
    d.ellipse([(48 - 14) * k, (36 - 13) * k, (48 + 14) * k, (36 + 15) * k], fill=8 * 20, outline=20, width=k + 1)
    d.ellipse([(48 - 11) * k, (36 - 10) * k, (48 + 11) * k, (36 + 12) * k], fill=2 * 20)
    v = np.array(light, float).reshape(96, k, 96, k)
    cover = (v > 0).mean((1, 3))
    tone = v.sum((1, 3)) / np.maximum((v > 0).sum((1, 3)), 1) / 20
    y, x = np.mgrid[:96, :96]
    tone = tone + np.where(tone > 2.5, np.clip((40 - y) / 45 + (22 - np.abs(x - 47.5)) / 60, -1.4, 1.2), 0) + (tone > 3) * np.hstack([tiled(BAYER, 96, 48), tiled(BAYER, 96, 48)[:, ::-1]]) * .7
    out = np.where(cover > .45, np.clip(np.rint(tone), 1, 9), 0).astype(np.uint8)
    out[:, 48:] = out[:, 47::-1]                         # both halves share their pictures
    # the eye: dark glass, a red pupil, a reflection
    r = np.hypot(x - 47.5, y - 36.5)
    out[r < 10.5] = 1
    out[(r < 10.5) & (r > 8.5) & (y > 38)] = 10
    p = np.hypot(x - 48.5, y - 38.5)
    out[p < 6] = 11
    out[p < 4.2] = 12
    out[p < 2.2] = 13
    out[np.hypot(x - 43.5, y - 31.5) < 2.7] = 9
    out[np.hypot(x - 52, y - 31) < 1.2] = 14
    return out


def orb():
    """A ball of energy: two frames, then three of it going out."""
    sheet = np.zeros((16, 128), np.uint8)
    y, x = np.mgrid[:16, :16] + .5
    r = np.hypot(x - 8, y - 8)
    for i, size in enumerate((5.2, 6.6)):
        sheet[:, i * 16:i * 16 + 16] = np.where(r < size, np.clip(9 - (r * 9 / size).astype(int), 1, 9), 0)
    for i, (a, b) in enumerate(((2, 6.5), (4.5, 7.5), (6.5, 8))):
        sheet[:, 32 + i * 16:48 + i * 16] = np.where((r >= a) & (r < b) & ((x.astype(int) + y.astype(int)) % (i + 1) == 0), 7 - i * 2, 0)
    return sheet


def hatch():
    """One leaf of the chamber's hatch, 16 x 32: ribs of metal and a bright edge. Laid out as two 16 x 16 parts."""
    y, x = np.mgrid[:32, :16]
    curve = np.array([1, 3, 5, 6, 7, 8, 8, 9, 9, 8, 8, 7, 6, 5, 3, 1])
    v = np.where(y % 8 < 2, 2, curve[x] - (y % 8 > 5) * 2)
    v = np.where((y % 16 > 9) & (y % 16 < 13) & (np.abs(x - 7.5) < 3), 12, v)
    v = np.where(y > 28, np.maximum(curve[x], 5), v)
    v = np.where((x == 0) | (x == 15) | (y == 31), 1, np.clip(v, 1, 9)
                 * (v < 12) + 12 * (v == 12)).astype(np.uint8)
    return np.hstack([v[:16], v[16:], np.zeros((16, 96), np.uint8)])


def slices(frames):
    """Cut pictures into 16 x 16 sprites, each stored once. Returns a sheet and (x, y, tile, flips) lists."""
    cells, known, maps = [], {}, []
    for f in frames:
        m = []
        for y in range(0, f.shape[0], 16):
            for x in range(0, f.shape[1], 16):
                a = f[y:y + 16, x:x + 16]
                if not a.any():
                    continue
                if a.tobytes() not in known:
                    n = len(cells)
                    cells.append(a)
                    for bits, b in ((0, a), (0x4000, a[:, ::-1]), (0x8000, a[::-1]), (0xC000, a[::-1, ::-1])):
                        known.setdefault(b.tobytes(), (n // 8 * 32 + n % 8 * 2, bits))
                m.append((x - f.shape[1] // 2, y, *known[a.tobytes()]))
        maps.append(m)
    sheet = np.zeros((-(-len(cells) // 8) * 16, 128), np.uint8)
    for n, a in enumerate(cells):
        sheet[n // 8 * 16:n // 8 * 16 + 16, n % 8 * 16:n % 8 * 16 + 16] = a
    return sheet, maps


WATCHER_FRAMES = [(0, False), (1, False), (0, True), (1, True)]


def watcher_sheet():
    return slices([watcher(*f) for f in WATCHER_FRAMES])[0]


def watcher_maps():
    """Assembly source of the sprite maps. The enemy's position is a little below its eye."""
    out = []
    for i, m in enumerate(slices([watcher(*f) for f in WATCHER_FRAMES])[1]):
        out.append(f"m_watch{i}: .word {len(m)}")
        out += [f"        .word ${0x8000 | x & 0x1FF:04X}\n        .byte ${(y - 44) & 255:02X}\n        .word ${0x2100 | t | f:04X}"
                for x, y, t, f in m]
    return "\n".join(out) + "\n"


def plates(room):
    """The foreground of the chamber: bright double rims around dark metal plates."""
    mask = room.mask()
    h, w = mask.shape
    # distance to the open space, corners included
    d = np.where(mask, 40, 0)
    pad = np.pad(mask, 12, constant_values=True)
    for r in range(12, 0, -1):
        near = np.zeros_like(mask)
        for a in range(0, 360, 15):
            dx, dy = int(round(r * np.cos(np.radians(a)))), int(round(r * np.sin(np.radians(a))))
            near |= ~pad[12 + dy:12 + dy + h, 12 + dx:12 + dx + w]
        d = np.where(mask & near, r, d)
    y, x = np.mgrid[:h, :w]
    seam = (x % 16 == 0) | (y % 16 == 0)
    plate = np.where(seam, 1, np.where((x % 16 == 1) | (y % 16 == 1), 4, 2 + ((x // 4 + y // 4) % 2)))
    plate = np.where(np.hypot(x % 16 - 8, y % 16 - 8) < 2, 5, plate)
    rim = np.select([d <= 1, d <= 2, d <= 3, d <= 4, d <= 5, d <= 7, d <= 8, d <= 9], [11, 13, 12, 9, 2, 6, 8, 2], plate)
    rim = np.where((d > 5) & (d <= 8) & ((x + y) % 16 < 2), 2, rim)
    return np.where(mask, rim, 0).astype(np.uint8)


def machinery():
    """The background of the chamber: ducts and lamps, barely lit."""
    w, h = 512, 256
    y, x = np.mgrid[:h, :w]
    v = np.full((h, w), 1)
    for cx, half in ((40, 14), (88, 6), (150, 20), (206, 8)):
        u = (x % 256 - cx) / half
        v = np.where(np.abs(u) < 1, 2 + np.rint(3 * np.sqrt(np.clip(1 - (u + .3) ** 2, 0, 1))), v)
        v = np.where((np.abs(u) < 1.15) & (y % 64 < 7), np.where(y % 64 < 2, 6, 3), v)
    grid = (x % 256 > 104) & (x % 256 < 126)
    v = np.where(grid & (y % 8 < 3), 3, v)
    lamp = (np.abs(x % 256 - 230) < 5) & (y % 64 > 30) & (y % 64 < 34) & (x % 3 > 0)
    return np.where(lamp, 9, v).astype(np.uint8)


def alarm(pal, step):
    """Colours under the red alarm light, step 0 (none) to 3 (full)."""
    p, s = pal.astype(float), step / 3
    grey = p @ (.35, .45, .2)
    red = np.stack([np.minimum(255, grey * 1.05 + 12), grey * .16, grey * .14], 1)
    red[0] = 0
    return np.clip(p * (1 - s) + red * s, 0, 255).astype(np.uint8)


def to_4bpp(tile):
    b = bytearray(32)
    for y in range(8):
        for p in range(4):
            v = 0
            for x in range(8):
                v = v << 1 | (int(tile[y, x]) >> p & 1)
            b[y * 2 + (p & 1) + (16 if p > 1 else 0)] = v
    return bytes(b)


def sheet_4bpp(a):
    return b"".join(to_4bpp(a[y:y + 8, x:x + 8]) for y in range(0, a.shape[0], 8) for x in range(0, a.shape[1], 8))


def bgr15(pal):
    return b"".join(int((int(r) >> 3) | (int(g) >> 3) << 5 | (int(b) >> 3) << 10).to_bytes(2, "little") for r, g, b in pal)


# look: (foreground, its colours, background, its colours)
LOOKS = {"ice": (ice, ICE, cave, ROCK), "lava": (rock, STONE, glow, GLOW),
         "metal": (plates, METAL, machinery, DUCTS)}
