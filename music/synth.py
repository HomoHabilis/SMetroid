"""Small synthesised instruments for the SNES sound chip, each returned as an nspc.Instrument."""
import numpy as np

from .brr import encode
from .nspc import Instrument


def _norm(x, peak=0.95):
    return x / np.abs(x).max() * peak


def _amps(db):
    return 10 ** (np.asarray(db, float) / 20)


def cycle(db, length=64, bright=None, attack=0, seed=1, **env):
    """One looped period with harmonics at the given levels in dB.

    attack: samples (multiple of 16) played once before the loop, in which `bright` dB per harmonic extra fades out."""
    a = _amps(db)[: length // 2 - 1]
    ph = np.random.default_rng(seed).uniform(0, 2 * np.pi, len(a))
    k = np.arange(1, len(a) + 1)
    n = np.arange(attack + length)
    w = np.sin(2 * np.pi * k[:, None] * n / length + ph[:, None])
    g = np.ones((len(a), len(n)))
    if attack:
        g += (_amps((k - 1) * (bright or 0)) - 1)[:, None] * np.clip(1 - n / attack, 0, 1) ** 2
    x = _norm((w * a[:, None] * g).sum(0))
    if attack % length:
        raise ValueError("attack must be a multiple of the period")
    b, l = encode(x, attack)
    return Instrument(b, l, length, **env)


def ensemble(db, length=2048, period=64, width=0.012, seed=2, **env):
    """A looped section sound: every harmonic is a small band of partials that all fit the loop."""
    r = np.random.default_rng(seed)
    f = np.zeros(length // 2 + 1, complex)
    c = length / period
    for k, a in enumerate(_amps(db), 1):
        mid, s = c * k, max(0.45, c * k * width)
        for b in range(int(mid - 4 * s), int(mid + 4 * s) + 1):
            if 0 < b < length // 2:
                f[b] += a / np.sqrt(s) * np.exp(-0.5 * ((b - mid) / s) ** 2) * np.exp(2j * np.pi * r.random())
    b, l = encode(_norm(np.fft.irfft(f, length)), 0)
    return Instrument(b, l, period, **env)


def noise(length=2048, tilt=0.0, rate=32000, base=60, seed=3, **env):
    """Looped noise; tilt in dB per octave."""
    r = np.random.default_rng(seed)
    f = np.fft.rfftfreq(length)
    f[0] = 1
    s = np.exp(2j * np.pi * r.random(len(f))) * _amps(tilt * np.log2(f / 0.1))
    s[:3] = 0
    b, l = encode(_norm(np.fft.irfft(s, length)), 0)
    return Instrument(b, l, None, base=base, rate=rate, **env)


def drum(f0, f1, seconds, drop, hiss=0.1, rate=8000, base=48, seed=4, tone_decay=4.0, **env):
    """A struck drum: a tone falling from f0 to f1 Hz plus a short burst of noise, played once."""
    n = int(rate * seconds) // 16 * 16
    t = np.arange(n) / rate
    f = f1 + (f0 - f1) * np.exp(-t / drop)
    x = np.sin(2 * np.pi * np.cumsum(f) / rate) * np.exp(-t * tone_decay / seconds)
    x += hiss * np.random.default_rng(seed).normal(size=n) * np.exp(-t / 0.02)
    x *= np.clip((n - np.arange(n)) / 64, 0, 1)
    b, l = encode(_norm(x))
    return Instrument(b, l, None, base=base, rate=rate, **env)
