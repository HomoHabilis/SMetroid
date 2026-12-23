"""Measures how rooms and enemies are drawn, to be compared with the original game's."""
import numpy as np

SOLID = np.isin(np.arange(16), (1, 8, 10, 11, 12, 14, 15))
ZONE = 24                                               # a surface is this deep, in pixels


def light(rgb):
    return rgb @ np.array([.299, .587, .114]) / 255


def spread(m, n):
    """Everything within n pixels of m."""
    m = m.copy()
    for a in (0, 1):
        k = np.cumsum(np.pad(m.astype(int), [(n + 1, n) if i == a else (0, 0) for i in (0, 1)]), a)
        lo, hi = [slice(None)] * 2, [slice(None)] * 2
        lo[a], hi[a] = slice(0, m.shape[a]), slice(2 * n + 1, 2 * n + 1 + m.shape[a])
        pad = np.pad(k, [(0, 1) if i == a else (0, 0) for i in (0, 1)], mode="edge")
        m = (pad[tuple(hi)] - pad[tuple(lo)]) > 0
    return m


def box(a, n):
    """Mean over n x n squares."""
    h, w = a.shape[0] // n * n, a.shape[1] // n * n
    return a[:h, :w].reshape(h // n, n, w // n, n).mean((1, 3))


def many(counts):
    """How many different things there are, the rare ones counting less (exponential of the entropy)."""
    p = counts[counts > 0] / counts.sum()
    return float(np.exp(-(p * np.log(p)).sum()))


def texture(idx, rgb, zone):
    """What is measured on any picture. zone: the pixels that count."""
    l = np.where(zone, light(rgb), 0)
    n = zone.sum()
    right, down = zone[:, 1:] & zone[:, :-1], zone[1:] & zone[:-1]
    dx, dy = np.abs(np.diff(l, axis=1))[right], np.abs(np.diff(l, axis=0))[down]
    same = np.concatenate([(idx[:, 1:] == idx[:, :-1])[right], (idx[1:] == idx[:-1])[down]])
    full = box(zone, 4) == 1
    form = []
    for s in (4, 8):
        full, mean = box(zone, s) == 1, box(l, s)
        a, b = full[:, 1:] & full[:, :-1], full[1:] & full[:-1]
        form.append(np.concatenate([np.abs(np.diff(mean, axis=1))[a], np.abs(np.diff(mean, axis=0))[b], [0]]).mean())
    v = l[zone]
    return dict(contrast=float(v.std()), brightness=float(v.mean()), dark=float((v < .25).mean()),
                bright=float((v > .75).mean()), detail=float(np.concatenate([dx, dy]).mean()),
                flat=float(same.mean()), shapes=float(form[0]), masses=float(form[1]),
                colours=many(np.bincount(idx[zone].ravel())), pixels=int(n))


def near_open(art, room, state):
    """A room drawn, its colours, and which of its pixels belong to walls near the open space."""
    pic, num, types, _, pal = art.room(room, state)
    solid = np.repeat(np.repeat(SOLID[types], 16, 0), 16, 1)
    air = np.repeat(np.repeat(np.isin(types, (0, 2, 3)), 16, 0), 16, 1)
    return np.minimum(pic, len(pal) - 1), num, pal, solid & spread(air, ZONE) & (pic > 0)


def surfaces(art, room, state):
    """Measures of the walls, floors and ceilings of a room, near the open space."""
    pic, num, pal, zone = near_open(art, room, state)
    if zone.sum() < 4000:
        return None
    out = texture(pic, pal[pic], zone)
    t = box(zone, 8) > .5
    out["variety"] = many(np.bincount(num[t])) / np.sqrt(t.sum())   # different tiles for the size of the surface
    return out


def sheet(pic, pal):
    """Measures of an enemy's pictures."""
    zone = pic > 0
    return texture(pic, pal[pic], zone) if zone.sum() > 200 else None


def lab(rgb):
    """Colours as the eye spaces them (CIELAB): a distance of 2 is just visible, 20 is another colour."""
    c = rgb / 255.
    c = np.where(c > .04045, ((c + .055) / 1.055) ** 2.4, c / 12.92)
    c = c @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / np.array([.9505, 1, 1.089])
    f = np.where(c > .008856, np.cbrt(np.maximum(c, 1e-9)), 7.787 * c + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def apart(art, room, state, header):
    """How far an enemy's colours are, on average, from the nearest colour of the walls of its room."""
    pic, _, pal, zone = near_open(art, room, state)
    n = np.bincount(pic[zone].ravel(), minlength=len(pal))
    walls = lab(pal[n > .01 * n.sum()].astype(float))
    sheet_, own, _, _ = art.enemy(header)
    use = np.bincount(sheet_[sheet_ > 0].ravel(), minlength=16) / max((sheet_ > 0).sum(), 1)
    far = np.sqrt(((lab(own.astype(float))[:, None] - walls[None]) ** 2).sum(-1)).min(1)
    return float((far * use[:16]).sum())


def percentile(value, reference):
    r = np.sort(reference)
    return float((np.searchsorted(r, value, "left") + np.searchsorted(r, value, "right")) / 2 / len(r) * 100)


def palette_use(pic):
    h = np.bincount(pic[pic > 0].ravel(), minlength=16).astype(float)
    return h / max(h.sum(), 1)


def distance(a, b):
    """Jensen-Shannon distance of two distributions, 0 alike to 1 nothing in common."""
    m = (a + b) / 2
    part = lambda x: (x * np.log2(np.where(x > 0, x, 1) / np.where(m > 0, m, 1))).sum()
    return float(part(a) + part(b)) / 2


def samus(frames):
    """Compares the pictures of Samus that a hack draws itself with the game's own, from the waist down.
    frames: (pose, own, 64 x 64 picture, move). Returns None when all are the game's."""
    groups, seen = {}, {}
    for pose, own, pic, move in frames:
        low = pic[34:]
        if (pic > 0).any(1).sum() < 34 or (low > 0).sum() < 60:         # balls and other small shapes
            continue
        groups.setdefault("own" if own else pose, []).append(palette_use(low))
        seen.setdefault("own" if own else pose, set()).add(trim(low))
    if "own" not in groups:
        return None
    use = {k: np.mean(v, 0) for k, v in groups.items()}
    apart = {k: distance(use[k], np.mean([u for j, u in use.items() if j not in (k, "own")], 0)) for k in use}
    normal = [v for k, v in apart.items() if k != "own"]
    return dict(clash=apart["own"], usual_clash=float(np.percentile(normal, 90)), pictures=len(seen["own"]),
                usual_pictures=max(len(v) for k, v in seen.items() if k != "own"))


def trim(p):
    ys, xs = np.nonzero(p)
    return p[ys.min():ys.max() + 1, xs.min():xs.max() + 1].tobytes()
