"""BRR (SNES sample) encoder. 16 samples become 9 bytes."""
import numpy as np

# predictor weights for the previous and the one before, as the DSP applies them
_F = np.array([[0, 0], [15 / 16, 0], [61 / 32, -15 / 16], [115 / 64, -13 / 16]])
_FILT = np.repeat(np.arange(4), 13)
_SHIFT = np.tile(np.arange(13), 4)
_A, _B = _F[_FILT].T
_STEP = 2.0 ** (_SHIFT - 1)


def _block(x, p1, p2, only0):
    """Try every filter/shift on 16 samples, return (error-best header parts, nibbles, new p1, new p2)."""
    a = np.full(52, p1, float)
    b = np.full(52, p2, float)
    err = np.zeros(52)
    nib = np.empty((16, 52), int)
    for i, s in enumerate(x):
        pred = a * _A + b * _B
        q = np.clip(np.round((s - pred) / _STEP), -8, 7)
        nib[i] = q
        v = pred + np.floor(q * _STEP)
        err += (v - s) ** 2 + 1e12 * (np.abs(v) > 16383)  # the DSP clamps and wraps: stay clear of both
        a, b = v, a
    if only0:
        err[13:] = np.inf
    k = int(err.argmin())
    return _FILT[k], _SHIFT[k], nib[:, k], a[k], b[k]


def encode(x, loop=None):
    """x: floats in -1..1. loop: first sample of the loop (multiple of 16) or None. Returns (bytes, loop offset)."""
    x = np.asarray(x, float) * 14000 / 1.0
    if loop is not None and (loop % 16 or len(x) % 16):
        raise ValueError("loop start and length must be multiples of 16")
    x = np.pad(x, (0, -len(x) % 16))
    n = len(x) // 16
    out = bytearray()
    p1 = p2 = 0.0
    for i in range(n):
        first = i == 0 or (loop is not None and i == loop // 16)
        f, s, nib, p1, p2 = _block(x[16 * i:16 * i + 16], p1, p2, first)
        end = 0 if i < n - 1 else (1 if loop is None else 3)
        out.append(s << 4 | f << 2 | end)
        out += bytes(((nib[j] & 15) << 4) | (nib[j + 1] & 15) for j in range(0, 16, 2))
    return bytes(out), (n - 1 if loop is None else loop // 16) * 9
