"""Draws everything the room shows. Nothing here is copied: the pictures come out of noise and shapes."""
import numpy as np
from PIL import Image, ImageDraw


def rgb(*h):
    return np.array([[int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in h], np.uint8)


# colour 0 is transparent (shows black)
ICE = rgb("000000", "05080c", "0c1319", "142029", "1e303a", "2b4650", "3b5f69", "4f7c84", "68999f", "86b5b8",
          "a5cfcf", "c3e4e1", "ddf4f0", "f6fffc", "33404a", "56666c")
ROCK = rgb("000000", "080a10", "0e1118", "161a22", "1f252c", "2a3338", "364347", "435255", "506163", "5d7071",
           "6a7f7f", "788e8d", "879d9b", "97adaa", "a9bfbb", "121820")
SPRITE = rgb("000000", "0a1218", "1d3540", "34606c", "528892", "7ab2b7", "a6d6d6", "d2f2ee", "ffffff", "4a5c64",
             "8aa0a4", "2a4450", "c0e4e4", "e8fcf8", "68999f", "101820")
STONE = rgb("000000", "030102", "0c0304", "180708", "260c0b", "38130e", "4c1b12", "632617", "7c331d", "964325",
            "b0572f", "c66d3d", "da8850", "eba66c", "1a0a10", "f6c890")
GLOW = rgb("000000", "020102", "160404", "2a0705", "400c06", "571307", "6f1c08", "88280a", "a0370d", "b84812",
           "cb5b18", "da7020", "02040f", "050920", "090f30", "0c0608")
PLANT = rgb("000000", "160c04", "2c2408", "5a5a10", "8c8418", "bcb028", "ece468", "701008", "c82018", "ffb0a0", "f08020",
            "f8d060", "304010", "482008", "a09830", "fffff0")
FIRE = rgb("000000", "601008", "902008", "c03808", "e05810", "f88020", "ffa838", "ffd060", "fff0a0", "ffffff", "401008",
           "200804", "b04818", "d87828", "ffc050", "ffe890")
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


def ice(mask):
    """The foreground: snow and ice on every surface, fading into dark rock."""
    h, w = mask.shape
    top = run_length(mask, 64)
    bottom = run_length(mask[::-1], 64)[::-1]
    left = run_length(mask.T, 64).T
    right = run_length(mask.T[::-1], 64)[::-1].T
    P = 32                                               # the pattern repeats every two blocks
    n = tiled(fractal(P, P, 2, 4, 5), h, w)
    fine = tiled(noise(P, P, 16, 16, 9), h, w)
    crack = tiled(np.abs(fractal(P, P, 2, 2, 21) - .5), h, w)

    # floor: bright crust, streaked ice below, then rock
    lip = tiled(5 + 4 * noise(P, 1, 4, 1, 3), h, w)
    v = np.zeros((h, w))
    f = np.clip(1 - (top - 1) / (15 + 8 * n), 0, 1)
    v = np.maximum(v, np.where(top <= lip, .93 + .1 * fine, f * (.62 + .45 * n)))
    # ceiling: hanging points of ice, drawn upwards into the block
    teeth = tiled(np.abs(((np.arange(P) * 3 / P) % 1) - .5)[None] * 2, h, w)
    c = np.clip(1 - (bottom - 1) / (12 + 7 * n), 0, 1)
    v = np.maximum(v, c * (.45 + .55 * (1 - teeth) * (bottom < 14) + .2 * n))
    # walls
    for d in (left, right):
        s = np.clip(1 - (d - 1) / (9 + 6 * n), 0, 1)
        v = np.maximum(v, s * (.55 + .4 * fine))
    v = np.where(crack < .035, v * .6, v)
    rock = .10 + .16 * n
    out = dither(np.clip(np.maximum(v, rock), 0, 1), 1, 13)
    edge = np.minimum(np.minimum(left, right), bottom)
    out = np.where(mask & (edge == 1) & (top > 1), np.maximum(out, 7), out)
    out = np.where(top == 1, 13, out)
    deep = np.minimum(edge, top) > 24
    out = np.where(deep, dither(rock, 1, 4, .5), out)
    out = np.where(mask, out, 0)

    # thin icicles hang from every ceiling, in front of the background
    above = run_length(~mask, 64)
    length = np.zeros(64, int)
    shade = np.zeros(64, int)
    rng = np.random.default_rng(4)
    for x0 in range(0, 64, 5):
        tall = int(rng.choice([4, 6, 9, 13, 15]))
        for i in range(5):
            length[x0 + i if x0 + i < 64 else 63] = max(0, tall - abs(i - 2) * tall // 2 - (i == 4))
            shade[min(x0 + i, 63)] = (12, 11, 9, 7, 5)[i]
    ceiling = np.zeros((h, w), bool)                     # only below solid blocks, not at the top of the map
    ceiling[1:] = ~mask[1:]
    n = np.tile(length, w // 64 + 1)[:w][None]
    s = np.tile(shade, w // 64 + 1)[:w][None]
    drip = ceiling & (above <= n) & (above > 0) & (above < 64)
    return np.where(drip, np.maximum(s - above // 5, 4), out).astype(np.uint8)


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


def pebbles(p, n, seed, radius):
    """Rounded stones on a p x p pattern: brightness 0..1 and distance from each stone's middle."""
    rng = np.random.default_rng(seed)
    c = p / n
    pts = [((i + .5 + rng.uniform(-.3, .3)) * c, (j + .5 + rng.uniform(-.3, .3)) * c, rng.uniform(.8, 1.15))
           for i in range(n) for j in range(n)]
    y, x = np.mgrid[:p, :p] + .5
    best, light = np.full((p, p), 9.), np.zeros((p, p))
    for px, py, size in pts:
        dx, dy = (x - px + p / 2) % p - p / 2, (y - py + p / 2) % p - p / 2
        r = np.hypot(dx, dy) / (radius * size)
        l = np.clip(.62 - .42 * dx / radius - .52 * dy / radius - .3 * r, 0, 1)
        near = r < best
        best, light = np.where(near, r, best), np.where(near, l, light)
    return light, best


def rock(mask):
    """The foreground of the lava cave: a crust of round stones around black rock."""
    h, w = mask.shape
    big = mask
    d = np.minimum.reduce([run_length(big, 64), run_length(big[::-1], 64)[::-1],
                           run_length(big.T, 64).T, run_length(big.T[::-1], 64)[::-1].T])
    P = 32
    light, dist = (tiled(a, h, w) for a in pebbles(P, 4, 12, 5.4))
    n = tiled(fractal(P, P, 4, 4, 14), h, w)
    depth = d - 5 * (n - .5)
    v = np.clip(light * 1.15, 0, 1) * np.clip(1.25 - depth / 13, 0, 1)
    v = np.where(dist > .95, v * .35, v)
    out = dither(v, 1, 13, .5)
    out = np.where((d <= 2) & (dist > 1.0), 0, out)          # gaps between stones make the outline bumpy
    return np.where(mask, out, 0).astype(np.uint8)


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


def icicle():
    """Sheet of 128 x 16 pixels: icicle (upper, lower half), a stump, shards."""
    S = Image.new("P", (16, 32))
    d = ImageDraw.Draw(S)
    for y in range(32):
        half = 7.2 * (1 - y / 32) ** .8 + (.8 if y % 9 < 3 and y < 26 else 0)
        for x in range(16):
            o = x - 7.5
            if abs(o) <= half:
                u = (o + half) / (2 * half + 1e-6)
                c = 2 if u < .12 else 6 if u < .3 else 8 if u < .45 else 6 if u < .62 else 4 if u < .85 else 2
                if y < 3:
                    c = min(c + 1, 8)
                if (x * 3 + y) % 13 == 0 and c > 3:
                    c -= 1
                S.putpixel((x, y), c)
    a = np.array(S)
    sheet = np.zeros((16, 128), np.uint8)
    sheet[:, 0:16], sheet[:, 16:32] = a[:16], a[16:]
    sheet[0:8, 32:40] = a[16:24, 4:12]                      # stump while it grows back
    shapes = [[(1, 6), (3, 0), (6, 5)], [(0, 2), (7, 1), (4, 7)], [(2, 1), (6, 3), (3, 7)],
              [(1, 5), (4, 1), (6, 6)], [(2, 2), (5, 3), (3, 5)], [(3, 2), (5, 4), (2, 5)]]
    for i, p in enumerate(shapes):
        im = Image.new("P", (8, 8))
        q = ImageDraw.Draw(im)
        q.polygon(p, fill=6, outline=4)
        q.point([p[0], tuple(np.mean(p, 0).astype(int))], fill=8)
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
LOOKS = {"ice": (ice, ICE, cave, ROCK), "lava": (rock, STONE, glow, GLOW)}
