"""Pictures from height maps: parts are put together by height, then lit from above."""
import numpy as np

OFF = -99.


class Relief:
    """A canvas of w x h pixels, drawn k times larger. Coordinates are pixels from (ox, oy)."""

    def __init__(self, w, h, ox=0, oy=0, k=4):
        self.w, self.h, self.k = w, h, k
        y, x = (np.mgrid[:h * k, :w * k] + .5) / k
        self.x, self.y = x - ox, y - oy
        self.z = np.full(x.shape, OFF)
        self.kind = np.zeros(x.shape, np.uint8)         # material of the part on top
        self.tint = np.zeros(x.shape)                   # brighter or darker than the light alone makes it

    def put(self, z, kind=1, tint=0., where=None):
        on = (z > self.z) & (z > OFF)
        if where is not None:
            on &= where
        self.z = np.where(on, z, self.z)
        self.kind = np.where(on, kind, self.kind).astype(np.uint8)
        self.tint = np.where(on, tint, self.tint)

    def ball(self, cx, cy, cz, rx, ry, rz, kind=1, tint=0.):
        q = ((self.x - cx) / rx) ** 2 + ((self.y - cy) / ry) ** 2
        self.put(np.where(q < 1, cz + rz * np.sqrt(np.clip(1 - q, 0, 1)), OFF), kind, tint)

    def limb(self, a, b, ra, rb, za=0., zb=0., kind=1, tint=0., bands=()):
        """A rounded bar from a to b. bands: places along it (0 to 1) with a groove around it."""
        (ax, ay), (bx, by) = a, b
        dx, dy = bx - ax, by - ay
        n = np.hypot(dx, dy)
        t = np.clip(((self.x - ax) * dx + (self.y - ay) * dy) / n ** 2, 0, 1)
        r = ra + (rb - ra) * t
        d = np.hypot(self.x - ax - t * dx, self.y - ay - t * dy) / r
        z = za + (zb - za) * t + r * np.sqrt(np.clip(1 - d * d, 0, 1))
        shade = np.full(z.shape, tint)
        for s in bands:
            near = np.abs(t - s) * n
            z = np.where(near < .55, z - 1.2, z)
            shade = np.where(near < .55, tint - .32, shade)
        self.put(np.where(d < 1, z, OFF), kind, shade)

    def horn(self, points, r, z=0., kind=1, tint=0.):
        """A curved spike through three points (a bow), r thick at the first one."""
        p = np.array(points, float)
        t = np.linspace(0, 1, 9)[:, None]
        c = (1 - t) ** 2 * p[0] + 2 * t * (1 - t) * p[1] + t * t * p[2]
        for i in range(8):
            self.limb(c[i], c[i + 1], max(r * (1 - i / 8) ** .8, .45), max(r * (1 - (i + 1) / 8) ** .8, .4), z, z, kind, tint)

    def groove(self, near, deep=1.2, dark=.3):
        """Lower the surface where `near` is true."""
        on = near & (self.z > OFF)
        self.z = np.where(on, self.z - deep, self.z)
        self.tint = np.where(on, self.tint - dark, self.tint)

    def light(self, direction=(-.35, -.75, .56), shine=.35, ambient=.30, jump=2.2, diffuse=.62, shadow=.30, gloss=14):
        """Returns brightness 0..1, material and outline (0..1 cover of dark line) in real pixels, and the cover."""
        k = self.k
        z = np.where(self.z > OFF, self.z, -6.)
        gy, gx = np.gradient(z, 1 / k)
        n = np.sqrt(gx * gx + gy * gy + 1)
        d = np.array(direction) / np.linalg.norm(direction)
        lam = np.clip((-gx * d[0] - gy * d[1] + d[2]) / n, 0, 1)
        half = d + [0, 0, 1]
        half /= np.linalg.norm(half)
        spec = np.clip((-gx * half[0] - gy * half[1] + half[2]) / n, 0, 1) ** gloss
        # what lies under something higher is in its shadow
        shade = np.zeros(z.shape)
        for s in range(1, 6):
            up = np.roll(z, (int(s * k * .8), int(s * k * .4)), (0, 1)) - z
            shade = np.maximum(shade, np.clip((up - s * 1.1) / 5, 0, 1))
        v = np.clip(ambient + diffuse * lam + shine * spec + self.tint - shadow * shade, 0, 1)
        lower = np.zeros(z.shape)
        for a, b in ((0, k - 1), (0, 1 - k), (1, k - 1), (1, 1 - k)):
            lower = np.maximum(lower, np.roll(z, b, a) - z)
        edge = (lower > jump) & (self.z > OFF)
        cut = lambda a: a.reshape(self.h, k, self.w, k)
        on = cut(self.z > OFF)
        cover = on.mean((1, 3))
        keep = on & ~cut(edge)
        v = np.where(keep, cut(v), 0).sum((1, 3)) / np.maximum(keep.sum((1, 3)), 1)
        return v, cut(self.kind)[:, k // 2, :, k // 2], cut(edge).mean((1, 3)), cover
