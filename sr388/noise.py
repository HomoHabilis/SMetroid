"""Noise, colours and other small tools for drawing."""
import numpy as np


def rgb(*h):
    return np.array([[int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in h], np.uint8)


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
