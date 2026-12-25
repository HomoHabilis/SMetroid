"""Paints the walls of the rooms. Every surface is a strip, 64 pixels long, that follows floors, ceilings and walls:
it can carry a lot of detail and still need few tiles. Nothing here is copied, it all comes out of numbers."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import decor
from noise import dither, fractal, noise, rgb, run_length, tiled

P, DEEP = 64, 48                                        # length and depth of a strip
#          black     deep rock ...               ice from shade to light ...                         snow      blue light
ICE = rgb("000000", "05080f", "0b121c", "142130", "1f3546", "2f4e60", "446b7b", "5d8794", "7aa4ac", "98bfc3", "b7d6d6",
          "d3eae7", "ebf8f5", "ffffff", "2b5a8a", "62a6cc")
STONE = rgb("000000", "050305", "0e080a", "1a0f10", "291717", "3b211d", "512d23", "6a3b2a", "854c33", "a26140", "bd7a52",
            "d69a6e", "ecc096", "ff7a1e", "c43c0c", "6e1c0c")


def cells(w, h, n, seed, stretch=1., top=0):
    """Voronoi cells that repeat every w pixels. Returns cell number, distance to the middle, distance to the next
    cell's border and the offset from the middle."""
    rng = np.random.default_rng(seed)
    pts, tries = [], 0
    gap = np.sqrt(w * h / n) * .72
    while len(pts) < n and tries < 9000:
        tries += 1
        x, y = rng.uniform(0, w), rng.uniform(top, h)
        if all(np.hypot((x - a + w / 2) % w - w / 2, (y - b) / stretch) > gap / np.sqrt(stretch) for a, b in pts):
            pts.append((x, y))
    y, x = np.mgrid[:h, :w] + .5
    dx = np.array([(x - a + w / 2) % w - w / 2 for a, b in pts])
    dy = np.array([(y - b) / stretch for a, b in pts])
    d = np.hypot(dx, dy)
    order = np.argsort(d, 0)
    i, j = order[0], order[1]
    take = lambda a, k: np.take_along_axis(a, k[None], 0)[0]
    f1, f2 = take(d, i), take(d, j)
    mid = np.hypot(take(dx, i) - take(dx, j), take(dy, i) - take(dy, j))
    border = (f2 ** 2 - f1 ** 2) / (2 * np.maximum(mid, .1))
    return i, f1, border, take(dx, i), take(dy, i), len(pts)


def ice_strip(kind):
    """Brightness of a strip of ice; row 0 is the surface. kind: floor, ceiling or wall."""
    seed = {"floor": 3, "ceiling": 14, "wall": 25}[kind]
    rng = np.random.default_rng(seed)
    v, u = np.mgrid[:DEEP, :P]
    fine = fractal(P, 64, 16, 16, seed, 2)[:DEEP] - .5
    i, f1, border, dx, dy, n = cells(P, DEEP, 26, seed, 1.7)
    tilt = rng.uniform(-1, 1, (n, 2))
    base = rng.uniform(-.13, .13, n)
    # each crystal face is one plane, with a light upper left edge and a dark lower right one
    face = .60 + base[i] + (tilt[i, 0] * dx + tilt[i, 1] * dy) * .018 + fine * .10
    side = (dx * .55 + dy * .85) / np.maximum(f1, .5)
    face += np.where(border < 1.1, np.where(side < 0, .30, -.26), 0)
    face += np.where((border >= 1.1) & (border < 2.2) & (side < -.3), .10, 0)
    # hairlines and trapped bubbles
    line = np.abs(fractal(P, 64, 3, 4, seed + 7, 2)[:DEEP] - .5)
    face = np.where(line < .012, face + .16, face)
    for _ in range(12):
        x, y, r = rng.integers(P), rng.integers(9, 26), rng.uniform(.8, 1.7)
        q = np.hypot((u - x + 32) % P - 32, v - y)
        face = np.where(q < r, face + .18, np.where(q < r + .9, face - .09, face))
    # the light comes in through the surface and dies away
    reach = 19 + 11 * (noise(P, 1, 5, 1, seed + 1)[0] - .3)[None]
    t = np.clip((v - reach * .45) / (reach * .85), 0, 1)
    val = face * (1 - .50 * t)
    # rock below: angular blocks with a faint cold edge
    k, g1, b2, ex, ey, m = cells(P, DEEP, 20, seed + 40, .8)
    shade = rng.uniform(.05, .15, m)
    rock = shade[k] + np.where(b2 < 1, np.where(ey < 0, .13, -.06), 0) + fine * .05
    jag = np.clip((border - 3) * .9, -3, 3)
    val = np.where(v > reach + 5 + jag, np.maximum(rock * np.clip(1.2 - (v - 24) / 13, 0, 1), .06), val)
    edge = np.abs(v - reach - 5 - jag)
    val = np.where(edge < .8, .17, val)
    if kind == "floor":                                 # snow with drips over the front
        cap = 4 + 4.5 * noise(P, 1, 6, 1, 5)[0] + 5 * np.clip(noise(P, 1, 11, 1, 6)[0] - .55, 0, 1) * 2
        cap = np.round(cap)[None]
        snow = .97 - .20 * np.clip((v / cap), 0, 1) ** 2.4 + fine * .16
        val = np.where(v < cap, snow, np.where(v < cap + 1, .38, np.where(v < cap + 2, val - .12, val)))
        val = np.where(v == 0, 1.0, val)
    elif kind == "ceiling":                             # shaded below, frost lines
        val = np.where(v < 2, .50 + .2 * fine, np.where(v < 3, .74, val - .05 * np.clip(1 - v / 10, 0, 1)))
    else:
        rime = 2 + 2.6 * noise(P, 1, 9, 1, 8)[0][None]
        val = np.where(v < rime, .86 + fine * .3, np.where(v < rime + 1, .46, val))
        val = np.where(v == 0, .97, val)
    return np.clip(val, 0, 1)


def rock_strip(kind):
    """Volcanic crag: broken slabs at two sizes, hot seams between the deep ones. Returns brightness and heat."""
    seed = {"floor": 103, "ceiling": 114, "wall": 128}[kind]
    rng = np.random.default_rng(seed)
    v, u = np.mgrid[:DEEP, :P]
    fine = fractal(P, 64, 20, 20, seed, 2)[:DEEP] - .5
    rough = fractal(P, 64, 7, 7, seed + 3, 3)[:DEEP] - .5
    i, f1, border, dx, dy, n = cells(P, DEEP, 17, seed, .85)
    size = np.array([f1[i == c].max() if (i == c).any() else 1 for c in range(n)])[i]
    j, g1, b2, ex, ey, m = cells(P, DEEP, 95, seed + 9, .8)
    # big blocks bulge, small ones chip them
    r = np.clip(f1 / size, 0, 1)
    up = {"floor": 1, "ceiling": -1, "wall": .35}[kind]
    # fire light from below on everything that faces down, dull daylight on what faces up
    nx, ny = dx / size, dy / size
    chips = rng.uniform(-.10, .10, m)[j] + np.where(b2 < .8, -.12, 0) + np.where((b2 >= .8) & (b2 < 1.7) & (ey < 0), .09, 0)
    val = .60 - .36 * ny * up - .20 * nx + .10 * (1 - r) + chips * 1.5 + rough * .40 + fine * .30
    val += rng.uniform(-.10, .10, n)[i]
    val = np.where(border < 1.2, .07, np.where(border < 2.2, val * .62, val))
    lip = (border >= 1.6) & (border < 3) & (ny * up < -.25)
    val = np.where(lip, val + .24, val)
    fall = np.clip(1.15 - v / 34, 0, 1) ** 1.1
    val = .045 + val * (.10 + .90 * fall)
    val = np.where(v < 1, np.maximum(val, .62), np.where(v < 2, np.maximum(val, .48), val))
    # seams that glow
    glow = np.clip((v - 9) / 8, 0, 1) * np.clip((41 - v) / 9, 0, 1) * np.clip((fractal(P, 64, 4, 3, seed + 5, 2)[:DEEP] - .5) * 9, 0, 1)
    glow = glow * (.45 + .75 * noise(P, 64, 9, 9, seed + 6)[:DEEP])
    heat = np.where(border < .75, glow * 1.15, np.where(border < 1.6, glow * .5, 0))
    return np.clip(val, 0, 1), heat


def soft(m, radius):
    """Blurred 0..1; what lies outside the map continues its edge."""
    p = 24
    big = np.pad(m, p, mode="edge").astype(np.uint8) * 255
    return np.asarray(Image.fromarray(big).filter(ImageFilter.GaussianBlur(radius)), float)[p:-p, p:-p] / 255


def outline(mask, rough, seed, radius):
    """The mask with rounded corners and an uneven edge. The bumps depend only on the place along the surface."""
    h, w = mask.shape
    along = lambda s: (noise(P, 1, 9, 1, s)[0] - .5) * .7 + (noise(P, 1, 21, 1, s + 1)[0] - .5) * .5
    x, y = np.arange(w) % P, np.arange(h) % P
    bump = along(seed)[x][None] + along(seed + 5)[y][:, None]
    return soft(mask, radius) + np.clip(bump * rough, -.3, .3) > .5


def shift(d, n, axis):
    """np.roll, but the edge goes on instead of the other end of the map coming in."""
    i = np.clip(np.arange(d.shape[axis]) - n, 0, d.shape[axis] - 1)
    return d.take(i, axis)


def reach(d, axis):
    """Straight distances to a surface, also felt a little to its sides, so that inner corners are round."""
    d = np.where(d > 0, d, 99).astype(np.float32)
    best = d.copy()
    for s in range(1, 34):
        for way in (s, -s):
            best = np.minimum(best, np.hypot(shift(d, way, axis), s) + 7)
    return best


def lay(m, strips, seed):
    """Put the strips on the nearest floor, ceiling or wall. strips: name -> arrays to pick from."""
    h, w = m.shape
    top, bottom, left, right = (reach(a, axis) for a, axis in (
        (run_length(m, 64), 1), (run_length(m[::-1], 64)[::-1], 1),
        (run_length(m.T, 64).T, 0), (run_length(m.T[::-1], 64)[::-1].T, 0)))
    y, x = np.mgrid[:h, :w]
    wall = np.minimum(left, right)
    kinds = np.stack([top - 1.5, bottom + 0., wall + 2.5])
    k = kinds.argmin(0)
    depth = np.clip(np.choose(k, [top, bottom, wall]), 1, DEEP).astype(int) - 1
    u = np.where(k == 2, y, x) % P
    out = [np.choose(k, [strips[n][a][depth, u] for n in ("floor", "ceiling", "wall")]) for a in range(len(strips["floor"]))]
    return out, depth, k, (top, bottom, left, right)


def spike(out, x0, y0, half, tall, free):
    """An icicle: a clear core between light edges, rings where it grew, a bright tip. Also the falling ones."""
    for y in range(-5, tall):
        t = max(y, 0) / tall
        width = half * (1 - t) ** .8 * (1.45 - .15 * max(y, 0) if y < 3 else 1) + (.6 if (y * 3 + x0) % 8 < 2 and 3 < y < tall - 5 else 0)
        for x in range(int(-width - 1), int(width + 2)):
            if abs(x) > width or not (0 <= y0 + y < out.shape[0] and 0 <= x0 + x < out.shape[1]) or not free[y0 + y, x0 + x]:
                continue
            q = (x + width) / (2 * width + .01)
            c = 12 if q < .16 else 10 if q < .3 else 7 if q < .45 else 9 if q < .62 else 6 if q < .84 else 4
            if half < 2.6:
                c = 11 if q < .4 else 9 if q < .7 else 6
            if t > .72:
                c = min(c + 2, 13)
            if (y * 3 + x0) % 8 == 2 and 3 < y < tall - 4:
                c = max(c - 2, 4)
            if half > 4 and abs(x - .5) < 1 and 5 < y < tall * .55:
                c = 15
            out[y0 + y, x0 + x] = c


def ceiling_below(m, x, y):
    """The row under the ceiling at x that is nearest to y."""
    edge = np.flatnonzero(m[:-1, x] & ~m[1:, x]) + 1
    return int(edge[np.abs(edge - y).argmin()])


def ice_mask(room):
    mask = room.mask()
    m = outline(mask, .42, 5, 4)
    return m | mask & ~np.roll(mask, 2, 0) & np.roll(mask, 5, 1) & np.roll(mask, -5, 1)      # never below the floor


def roots(room):
    """Where the falling icicles hang: x and the first row under the drawn ceiling."""
    m = ice_mask(room)
    return [(int(ex * 16), ceiling_below(m, int(ex * 16), int(ey * 16) - 16)) for kind, ex, ey, *_ in room.enemies if kind == "icicle"]


def ice(room):
    mask, m = room.mask(), ice_mask(room)
    h, w = mask.shape
    (val,), depth, k, (top, bottom, left, right) = lay(m, {n: (ice_strip(n),) for n in ("floor", "ceiling", "wall")}, 71)
    val = np.where(np.minimum(np.minimum(top, bottom), np.minimum(left, right)) > 44, .06, val)
    out = np.where(m, dither(val, 1, 13, .42), 0).astype(np.uint8)
    # blue light where the ice is thick
    lucent = tiled(noise(P, P, 5, 5, 91), h, w)
    out = np.where(m & (lucent > .60) & (depth > 9) & (depth < 24) & (out == 5), 14, out)
    out = np.where(m & (lucent > .60) & (depth > 6) & (depth < 22) & (out == 8), 15, out)

    free = ~m | (bottom <= 5)
    group = [(3, 2.5, 12), (9, 5, 27), (16, 2, 9), (21, 3, 17), (26, 1.6, 6), (37, 2, 8), (43, 4.4, 22), (49, 2.6, 13),
             (54, 1.6, 7), (61, 2, 5)]
    under = np.zeros((h, w), bool)
    under[1:] = m[:-1] & ~m[1:]
    hazards = roots(room)
    for y0, x0 in zip(*np.nonzero(under)):
        if any(abs(x0 - a) < 20 and abs(y0 - b) < 14 for a, b in hazards):
            continue
        for gx, half, tall in group:
            if x0 % P == gx and mask[max(y0 - 8, 0), x0]:
                spike(out, x0, y0, half, tall, free)
    # a falling icicle hangs from a knob of ice between smaller ones; the knob stays when it falls
    for x0, y0 in hazards:
        for dx, half, tall in ((-15, 2, 8), (14, 2, 9), (-10, 3, 15), (10, 3, 13)):
            spike(out, x0 + dx, y0, half, tall, free)
        for y in range(-3, 7):
            width = 9.5 - max(y, 0) * .55
            for x in range(int(-width), int(width) + 1):
                if free[y0 + y, x0 + x]:
                    q = (x + width) / (2 * width)
                    out[y0 + y, x0 + x] = (12 if q < .2 else 10 if q < .5 else 8 if q < .8 else 5) - (y > 4)
    return decor.gates(shrines(out, room, crystal), room)


def rock(room):
    mask = room.mask()
    h, w = mask.shape
    m = outline(mask, .5, 15, 5)
    m |= mask & ~np.roll(mask, 3, 0) & np.roll(mask, 5, 1) & np.roll(mask, -5, 1)
    (val, heat), depth, k, ds = lay(m, {n: rock_strip(n) for n in ("floor", "ceiling", "wall")}, 72)
    out = dither(val, 1, 12, .5)
    out = np.where(heat > .84, 13, np.where(heat > .5, 14, np.where((heat > .16) & (out < 6), 15, out)))
    return decor.gates(shrines(np.where(m, out, 0).astype(np.uint8), room, horns), room)


def shrines(out, room, draw):
    for x, y, _ in room.items:
        out = draw(out, x * 16 + 8, y * 16 + 16)
    for x, y, _ in room.items:                          # the item itself is drawn by the game
        out[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = 0
    return out.astype(np.uint8)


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


def horns(out, x, y):
    """Curved, ringed stone horns around an item."""
    was, best = out, np.full(out.shape, 9.)
    out = out.copy()
    for s in (-1, 1):
        for foot, out_, up, half in ((14, 5, 26, 4.6), (21, 6, 14, 3.2)):
            for i in range(161):
                t = i / 160
                cx, cy, r = x + s * (foot + out_ * np.sin(t * 2.6)), y + foot - 5 - (up + foot - 5) * t, half * (1 - t) ** .8 + .5
                ring = (i % 20) < 4 and t < .8
                for px in range(int(cx - r - 1), int(cx + r + 2)):
                    q, py = (px + .5 - cx) / r, int(cy)
                    if abs(q) <= 1 and was[py, px] == 0 and abs(q) <= best[py, px]:
                        best[py, px] = abs(q)
                        c = np.interp(q, [-1, -.55, -.1, .5, 1], [8, 12, 10, 7, 4]) - (3 if ring else 0) - 2.5 * (t < .22)
                        out[py, px] = int(np.clip(c + .5, 3, 12))
                        if q > .55 and t < .75:             # the fire shines on the side turned away
                            out[py, px] = 14 if t < .5 else 15
    return out
