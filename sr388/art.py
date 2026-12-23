"""Draws everything the room shows. Nothing here is copied: the pictures come out of noise and shapes."""
import numpy as np
from PIL import Image, ImageDraw

import flyer
import metal
import terrain
from noise import dither, fractal, rgb, tiled
from metal import METAL
from terrain import ICE, STONE, spike


# colour 0 is transparent (shows black)
ROCK = rgb("000000", "080a10", "0e1118", "161a22", "1f252c", "2a3338", "364347", "435255", "506163", "5d7071",
           "6a7f7f", "788e8d", "879d9b", "97adaa", "a9bfbb", "121820")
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


# Samus on the ice: joints of the far and the near leg from her middle (hip, knee, ankle, tip of the boot),
# how far the upper body moves and leans, when she slides to the right
STANCES = {
    "stand": ((2, -1), (6, 7), (5, 16), (10.5, 18.4), (-3, -1), (-1.5, 8), (-5, 16), (1, 18.4)),
    "glide": ((2, 1), (9.5, 7), (8, 16), (14, 18.4), (-3, 1), (3, 8.5), (-7, 15.5), (-1, 18.4)),
    "carve": ((2, 2), (11, 6), (12, 15.5), (16.6, 17), (-3, 2), (4, 8), (4.5, 16.4), (10, 18.4)),
    "brake": ((-1, 3), (8, 6), (13.2, 14.6), (16.6, 12.8), (-6, 3), (1.5, 9), (6.5, 17), (11.5, 15.6)),
}


def stance(name, other=None, t=0., bob=0.):
    a = np.array(STANCES[name], float)
    if other:
        a += (np.array(STANCES[other], float) - a) * t
    a[[0, 4], 1] += bob                                 # hips and half the knees go down, the boots stay
    a[[1, 5]] += np.array([.6, .5]) * bob
    return a


SLIDE = [stance("stand", "glide", t) for t in (.3, .6, .85)] + [stance("glide", bob=b) for b in (0, .7, 1.2, .7)] \
    + [stance("glide", "carve", .5), stance("carve"), stance("carve", "brake", .35), stance("carve", "brake", .7)] \
    + [stance("brake", bob=b) for b in (0, .8, .3, 1)]

# her upper body over each of them: pose of the game, frame, and by how much it moves
SLIDE_BODY = [(0x4B, 0, 0, 2), (9, 7, 0, 2), (9, 7, 0, 3), (9, 7, 0, 4), (9, 7, 0, 4), (9, 7, 0, 5), (9, 7, 0, 4),
              (0x25, 0, 0, 4), (0x25, 0, 0, 4), (0x53, 0, -1, 4), (0x53, 0, -1, 5),
              (0x53, 0, -2, 6), (0x53, 0, -2, 6), (0x53, 0, -2, 5), (0x53, 0, -2, 6)]


def skier(joints):
    """Samus's armoured legs for one step of the slide, 32 x 32, from (-14, -6). Colours of her own palette."""
    k = 6
    y, x = (np.mgrid[:32 * k, :32 * k] + .5) / k
    x, y = x - 14, y - 6
    tone, line, depth = np.full(x.shape, -1.), np.zeros(x.shape, bool), 0

    def part(x0, y0, x1, y1, r0, r1, base, shine=.5, edge=True, flat=0.):
        """A rounded piece over what is there, lit from the upper left, with a dark line around it."""
        dx, dy = x1 - x0, y1 - y0
        t = np.clip(((x - x0) * dx + (y - y0) * dy) / max(dx * dx + dy * dy, .01), 0, 1)
        ox, oy, r = x - x0 - t * dx, y - y0 - t * dy, r0 + t * (r1 - r0)
        d = np.hypot(ox, oy) / r
        up = np.sqrt(np.clip(1 - d * d, 0, 1))
        lit = base + shine * ((-.58 * ox - .50 * oy) / r + .62 * up - .45) - flat * t
        inside = d < 1
        if edge:
            rim = (d < 1 + 1.0 / r) & ~inside
            tone[rim], line[rim] = 0, True
        tone[inside], line[inside] = np.clip(lit, .02, 1)[inside], False

    for far, (hip, knee, ankle, toe) in ((True, joints[:4]), (False, joints[4:])):
        dim = -.30 if far else 0
        shin = ankle - knee
        mid = knee + shin * .42
        heel = ankle + (ankle - toe) * .28 + np.array([0, 1.2])
        part(*ankle, *(ankle + [0, 1.2]), 1.9, 2.2, .26 + dim / 3, .3)                  # ankle joint
        part(*heel, *(toe - (toe - ankle) * .12), 1.9, 1.25, .60 + dim, .75)            # boot
        part(*(heel + (toe - heel) * .55 + [0, -.6]), *(toe - (toe - ankle) * .2), 1.0, .8, .86 + dim, .4, edge=False)
        part(*hip, *(hip + (knee - hip) * .8), 3.5, 2.8, .60 + dim, .85)                # thigh
        part(*(hip + (knee - hip) * .82), *(knee + shin * .1), 2.3, 2.2, .20 + dim / 3, .3, edge=False)  # joint
        part(*mid, *(ankle - shin * .08), 2.75, 1.7, .56 + dim, .85)                    # shin guard
        part(*(knee + shin * .10), *(knee + shin * .2), 2.5, 2.2, .72 + dim, .8)        # knee cap
        if not far:
            part(*(ankle - shin * .16), *(ankle - shin * .12), 1.9, 1.9, .30, .3, edge=False)
    h0, h1 = joints[0], joints[4]
    part(*(h1 + [1.2, -1.6]), *(h0 + [-1.4, -1.5]), 2.0, 1.9, .20, .45)                  # hips

    small, dark = tone.reshape(32, k, 32, k), line.reshape(32, k, 32, k)
    cover = (small >= 0).mean((1, 3))
    lines = dark.mean((1, 3))
    solid = (small >= 0) & ~dark
    mean = np.where(solid, small, 0).sum((1, 3)) / np.maximum(solid.sum((1, 3)), 1)
    c = np.array([11, 11, 12, 12, 10, 10, 2, 2, 6])[np.clip((mean * 9).astype(int), 0, 8)]
    return np.where(cover < .55, 0, np.where(lines > .5 * cover, 3, c)).astype(np.uint8)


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


def watcher_sheet():
    return slices(list(flyer.layers().values()))[0]


def watcher_maps():
    """Assembly source of the sprite maps: arms over body over wings. The enemy's position is a little below its eye."""
    layers = flyer.layers()
    parts = dict(zip(layers, slices(list(layers.values()))[1]))
    out = []
    for i, (wing, arm) in enumerate(flyer.FRAMES):
        m = parts[arm] + parts["body"] + parts[wing]
        out.append(f"m_watch{i}: .word {len(m)}")
        out += [f"        .word ${0x8000 | x & 0x1FF:04X}\n        .byte ${(y - flyer.EYE[1] - 8) & 255:02X}\n        .word ${0x2100 | t | f:04X}"
                for x, y, t, f in m]
    return "\n".join(out) + "\n"


def alarm(pal, step):
    """Colours under the red alarm light, step 0 (none) to 3 (full)."""
    p, s = pal.astype(float), step / 4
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
LOOKS = {"ice": (terrain.ice, ICE, cave, ROCK), "lava": (terrain.rock, STONE, glow, GLOW),
         "metal": (metal.chamber, METAL, metal.machine, metal.BACK)}
