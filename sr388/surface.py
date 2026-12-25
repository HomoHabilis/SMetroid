"""The green-sky surface: cliffs in layers under thick moss, and a pale green evening behind them."""
import numpy as np

from metal import depth_map
from noise import dither, fractal, noise, rgb, run_length, tiled
from terrain import cells, outline

# colour 0 is transparent                              rock from shade to light ...
CLIFF = rgb("000000", "080608", "130f12", "20191a", "2f2625", "413530", "55463d", "6c5a4c", "86725e", "a28c72", "c0aa8a",
            "142416", "27431f", "47702c", "7fa03c", "c6d468")
SKY = rgb("000000", "0a1a18", "102823", "17382f", "21493a", "2f5d46", "407353", "578a60", "73a06c", "93b67a", "b5cb8c", "d6dfa4",
          "0c1f1f", "13302c", "1b3f38", "264f45")
P = 64
MOSS = np.array([1, 11, 11, 12, 12, 13, 13, 14])


def strata(w, h, seed):
    """Rock in beds of different thickness, broken by upright cracks. Seamless; returns brightness."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:h, :w] + .5
    wave = 3.2 * (noise(w, 1, 4, 1, seed)[0] - .5) + 1.6 * (noise(w, 1, 11, 1, seed + 1)[0] - .5)
    yy = (y + wave[None]) % h
    beds = [0]
    while beds[-1] < h - 9:
        beds.append(beds[-1] + int(rng.choice([4, 5, 7, 9, 12, 14])))
    beds[-1] = h
    out = np.zeros((h, w))
    grit = fractal(w, h, w // 4, h // 4, seed + 2, 2) - .5
    rough = fractal(w, h, w // 14, h // 8, seed + 3, 3) - .5
    for a, b in zip(beds, beds[1:]):
        tone, hard = rng.uniform(.34, .58), rng.random() < .55
        t = (yy - a) / (b - a)
        on = (yy >= a) & (yy < b)
        n = rng.integers(3, 6) if b - a > 6 else rng.integers(5, 9)
        cuts = np.sort((np.arange(n) + rng.uniform(.15, .85, n)) * w / n)
        lean = rng.uniform(-.35, .35)
        d = np.min([np.abs((x + lean * (yy - a) - c + w / 2) % w - w / 2) for c in cuts], 0)
        k = np.searchsorted(cuts, (x + lean * (yy - a)) % w) % n
        v = tone + rng.uniform(-.09, .09, n)[k] + (.17 if hard else .06) * (1 - t) - .16 * t
        first, last = yy - a < 1.2, b - yy < 1.3
        v = np.where(first, v + .20, np.where(last, v * .42, v))
        right = (x + lean * (yy - a) - cuts[(k - 1) % n]) % w
        v = np.where(d < .8, .12, np.where((d < 2) & (right < 3), v + .12, v))
        out = np.where(on, v, out)
    return np.clip(out + grit * .22 + rough * .28, .03, 1)


def moss(out, m, seed, thick=1.):
    """A mat of moss that hangs over the edges in lobes, with blades and small stalks above and threads below."""
    h, w = m.shape
    top, under = run_length(m, 40), run_length(m[::-1], 40)[::-1]
    lobes = np.abs(np.sin(np.arange(P) * np.pi / 10.667)) ** .7 * 3 + 7 * np.clip(noise(P, 1, 7, 1, seed)[0] - .35, 0, 1) + 2.5
    deep = np.rint(tiled(lobes[None] * thick, 1, w)[0])
    grit = tiled(noise(P, P, 26, 26, seed + 2), h, w)
    tuft = tiled(fractal(P, P, 13, 18, seed + 3, 2), h, w)
    on = m & (top > 0) & (top <= deep[None])
    q = np.clip(1.22 - .95 * top / np.maximum(deep[None], 1) + (grit - .5) * .5 + (tuft - .5) * 1.3, 0, 1)
    out = np.where(on, MOSS[np.clip(np.rint(q * 7), 0, 7).astype(int)], out)
    out = np.where(m & (top > deep[None]) & (top <= deep[None] + 2), 1 + (top - deep[None]), out)
    out = np.where(on & (top == 1) & (grit > .45), 15, out).copy()
    rng = np.random.default_rng(seed + 9)
    tall = np.where(rng.random(P) < .6, rng.integers(1, 5, P), 0)
    tall[[10, 12, 13, 40, 44]] = [7, 9, 6, 8, 5]
    lean = rng.integers(-1, 2, P)
    surface = np.zeros((h, w), bool)
    surface[:-1] = ~m[:-1] & m[1:]
    for y0, x0 in zip(*np.nonzero(surface)):
        n = tall[x0 % P]
        for i in range(n):
            xx = x0 + (lean[x0 % P] if i > n * .5 else 0)
            if y0 - i >= 0 and 0 <= xx < w and not m[y0 - i, xx]:
                out[y0 - i, xx] = 12 if i < n * .4 else 13 if i < n - 1 or n < 4 else 15 if n > 6 else 14
    ledge = np.zeros((h, w), bool)
    ledge[1:] = m[:-1] & ~m[1:]
    long_ = {4: 9, 6: 15, 13: 6, 22: 11, 24: 20, 25: 8, 37: 13, 39: 24, 47: 7, 52: 17, 58: 10}
    for y0, x0 in zip(*np.nonzero(ledge)):
        for i in range(long_.get(x0 % P, 0)):
            xx = x0 + int(np.rint(np.sin(i * .3 + x0 % P) * min(i / 8, 1)))
            if y0 + i >= h or not 0 <= xx < w or m[y0 + i, xx]:
                break
            out[y0 + i, xx] = 11 if i % 6 < 3 else 12
    return out



def cliff(room):
    from decor import standing
    mask = room.mask()
    h, w = mask.shape
    m = outline(mask, .55, 205, 3.2)
    m |= mask & ~np.roll(mask, 3, 0) & np.roll(mask, 5, 1) & np.roll(mask, -5, 1)
    v = tiled(strata(P * 2, P, 205), h, w)
    d = depth_map(m, 62).astype(float)
    top, under = run_length(m, 60), run_length(m[::-1], 60)[::-1]
    left, right = run_length(m.T, 60).T, run_length(m.T[::-1], 60)[::-1].T
    v = v * np.interp(d, [1, 5, 22, 44, 62], [1.25, 1.12, .74, .34, .16])
    v = np.where((left > 0) & (left < 3), v + .16, np.where((right > 0) & (right < 3), v * .66, v))
    v = np.where((under > 0) & (under < 8) & (top > 6), v * (.40 + under * .07), v)
    out = np.where(m, dither(np.clip(v, 0, 1), 1, 10, .5), 0).astype(int)
    out = moss(out, m, 211)
    return standing(out, m, room)


def sky():
    """512 x 256, seamless to the sides: evening light under torn clouds, table mountains one behind the other."""
    w, h = 512, 256
    x, y = np.arange(w), np.arange(h)[:, None]
    bank = fractal(w, h, 3, 9, 221, 4)
    torn = fractal(w, h, 6, 20, 227, 4)
    light = np.interp(y, [0, 30, 110, 168, 215, 255], [.02, .10, .42, .86, .98, .60])
    cloud = np.clip((bank * .6 + torn * .4 - .50) * 5.5, -1, 1)
    edge = np.clip((np.roll(cloud, 2, 0) - cloud) * 1.6, -.2, .25)
    v = light - .16 * np.clip(cloud, 0, 1) * np.clip(light * 2.4, .4, 1) + edge * light
    out = dither(np.clip(v, 0, 1), 1, 11, .75).astype(int)
    # a pale moon behind the haze
    q = np.hypot(x - 356, y - 74) / 27
    crater = tiled(fractal(64, 64, 6, 6, 233, 3), h, w)
    disc = np.clip(.62 + .30 * (crater - .5) * 2 - .5 * np.clip(np.hypot(x - 366, y - 80) / 30 - .5, 0, 1), 0, 1)
    out = np.where((q < 1) & (cloud < .35), np.maximum(out, dither(tiled(disc, h, w), 5, 11, .7)), out)

    def mesa(seed, base, tall, n, soft):
        rng = np.random.default_rng(seed)
        top = np.full(w, float(base))
        for _ in range(n):
            c, half, up = rng.integers(w), rng.uniform(16, 52), rng.uniform(.35, 1) * tall
            u = np.abs((x - c + w / 2) % w - w / 2)
            top = np.minimum(top, base - up + np.clip(u - half, 0, 999) * soft + 2 * (noise(w, 1, 40, 1, seed)[0] - .5))
        return top + 2.5 * (noise(w, 1, 90, 1, seed + 1)[0] - .5)
    face = tiled(strata(P * 2, P, 241), h, w)
    for seed, base, tall, n, soft, lo, hi in ((251, 214, 66, 7, 2.2, 14, 15), (257, 232, 62, 6, 2.8, 13, 14), (263, 250, 50, 5, 3.4, 12, 13)):
        t = mesa(seed, base, tall, n, soft)
        on = y >= t
        rows = y - t
        body = np.where(face * np.interp(rows, [0, 40], [1.35, .8]) + tiled(noise(32, 32, 9, 9, seed), h, w) * .25 > .60, hi, lo)
        out = np.where(on, np.where(rows < 1.6, hi if hi < 15 else 5, body), out)
    return out.astype(np.uint8)
