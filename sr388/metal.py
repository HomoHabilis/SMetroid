"""The flyer's chamber: riveted steel with brass rails, its two-leaved hatch, and a turbine behind it all."""
import numpy as np

from noise import BAYER, fractal, rgb, tiled
from relief import OFF, Relief

# colour 0 is transparent
METAL = rgb("000000", "06070b", "0e1017", "181b25", "242a37", "343c4b", "475160", "5e6976", "7b8690", "9ca5ab", "c0c8ca",
            "eaf0ee", "4a2a1a", "96602e", "e2b060", "e03818")
BACK = rgb("000000", "05060a", "090b12", "0e111b", "141926", "1c2231", "262d3d", "323a4b", "424b5b", "566070", "24140e",
           "442814", "6c4420", "3c0a08", "8c1c10", "e0641c")
STEEL, BRASS, RED, HOLE = 1, 2, 3, 4


def depth_map(m, limit):
    """How far each solid pixel is from open space, counted in steps that make eight-sided corners."""
    air = np.pad(~m, limit + 1, mode="edge")               # wide enough that nothing comes round from the other side
    core = (slice(limit + 1, -limit - 1),) * 2
    d = np.where(m, limit, 0)
    for i in range(1, limit):
        grown = air.copy()
        for a, s in ((0, 1), (0, -1), (1, 1), (1, -1)):
            grown |= np.roll(air, s, a)
        if i % 2 == 0:
            for a in (1, -1):
                for b in (1, -1):
                    grown |= np.roll(air, (a, b), (0, 1))
        d = np.where((grown & ~air)[core] & (d == limit), i, d)
        air = grown
    return d


def colours(v, kind, seed=0, grain=.5):
    """Brightness and material to colour numbers of METAL."""
    b = tiled(BAYER, *v.shape) * grain
    steel = np.clip(np.rint(v * 11.4 + b), 1, 11)
    brass = np.array([1, 2, 12, 12, 13, 13, 14, 14, 11])[np.clip(np.rint(v * 8.4 + b).astype(int), 0, 8)]
    red = np.array([2, 12, 15, 15, 14, 11])[np.clip(np.rint(v * 5.4 + b).astype(int), 0, 5)]
    hole = np.clip(np.rint(v * 4), 1, 3)
    return np.select([kind == BRASS, kind == RED, kind == HOLE], [brass, red, hole], steel).astype(np.uint8)


def lit(z, amount=1.):
    """Brightness of a height map at real pixel size, light from the upper left."""
    up, left = z - np.roll(z, 1, 0), z - np.roll(z, 1, 1)
    down, right = z - np.roll(z, -1, 0), z - np.roll(z, -1, 1)
    return np.clip(up, -2, 2) * .16 * amount + np.clip(left, -2, 2) * .10 * amount \
        - np.clip(down, -2, 2) * .13 * amount - np.clip(right, -2, 2) * .08 * amount


def panels(h, w):
    """What covers the walls behind the frame: plates, vents and pipes, 32 x 32 each. Height and material."""
    y, x = np.mgrid[:h, :w]
    u, v, cu, cv = x % 32, y % 32, x // 32, y // 32
    z, kind = np.full((h, w), 2.), np.full((h, w), STEEL)
    pick = (cu * 3 + cv * 5 + cu * cv) % 4
    rim = (u == 0) | (v == 0)
    # plate with a raised square and rivets
    a = (pick == 0) | (pick == 3)
    e = np.minimum(np.minimum(u, 32 - u), np.minimum(v, 32 - v))
    z = np.where(a, np.where((e > 6) & (e < 9), 1, np.where(e >= 9, 3, 2)), z)
    rivet = np.hypot(np.minimum(u, 32 - u) - 4, np.minimum(v, 32 - v) - 4) < 1.6
    z = np.where(a & rivet, 4, z)
    cross = (pick == 3) & (e > 9) & ((np.abs(u - v) < 2) | (np.abs(u + v - 32) < 2))
    z = np.where(cross, 4.4, z)
    # vent
    a = pick == 1
    slot = a & (u > 5) & (u < 27) & (v > 5) & (v < 27)
    z = np.where(slot, np.array([0, 0, 1.5, 3, 3])[v % 5], z)
    kind = np.where(slot & (v % 5 < 2), HOLE, kind)
    # three pipes with brass collars
    a = pick == 2
    c = (u % 11 - 5) / 5.5
    pipe = a & (u < 33)
    z = np.where(pipe, 1 + 4 * np.sqrt(np.clip(1 - c * c, 0, 1)), z)
    collar = pipe & (v > 12) & (v < 18)
    z, kind = np.where(collar, z + 1, z), np.where(collar, BRASS, kind)
    z = np.where(rim & (pick != 2), 0, z)
    return z, kind


def chamber(room):
    m = room.mask()
    if room.plate:                                      # drawn on its own, see plate()
        x, y = room.plate
        m[y * 16:y * 16 + 16, x * 16:x * 16 + 48] = False
    h, w = m.shape
    d = depth_map(m, 30)
    y, x = np.mgrid[:h, :w]
    p = np.pad(d, 2, mode="edge").astype(float)
    gx = np.abs(p[2:-2, 4:] - p[2:-2, :-4])
    gy = np.abs(p[4:, 2:-2] - p[:-4, 2:-2])
    along = np.where(gx > gy, y, x)
    slope = (gx > 0) & (np.abs(gx - gy) < 1.5) & (d > 0) & (d < 16)
    along = np.where(slope, x, along) % 32
    # a brass rail, a gap, a beam with rivets and joints, a gap, then the panels
    z, kind = panels(h, w)
    v = .34 + lit(z) + (tiled(fractal(32, 32, 4, 4, 4, 2), h, w) - .5) * .20
    v = np.where(kind == BRASS, v + .16, v)
    v *= np.where(depth_map(m, 34) // 8 < 3, .72, .46)                # deeper in the wall it is darker
    beam = np.array([0, .05, .05, .05, .10, .80, .62, .56, .54, .50, .44, .34, .24, .06, .06])[np.minimum(d, 14)]
    joint = (d > 5) & (d < 13)
    beam = np.where(joint & (along == 31), .14, np.where(joint & (along == 0), beam + .18, beam))
    q = np.hypot((along % 16) - 8 + .0, d - 9)
    beam = np.where(joint & (q < 2.3), np.where(q < 1, .92, np.where(d < 9, .72, .28)), beam)
    beam = beam + (tiled(fractal(32, 32, 8, 8, 9, 2), h, w) - .5) * .12 * joint
    v, kind = np.where((d < 15), beam, v), np.where(d < 15, STEEL, kind)
    rail = d < 4
    v = np.where(rail, np.array([0, .74, .98, .46])[np.minimum(d, 3)], v)
    clamp = rail & (along % 32 > 13) & (along % 32 < 18)
    v = np.where(clamp, v * .8, v)
    kind = np.where(rail & ~clamp, BRASS, kind)
    # what faces down is darker
    below = np.zeros((h, w), bool)
    for s in range(1, 14):
        below |= np.roll(~m, -s, 0) & (d < 14)
    above = np.roll(~m, 5, 0) | np.roll(~m, 12, 0)
    v = np.where(below & ~above & (d < 14), v * .74, v)
    out = colours(np.clip(v, 0, 1), kind)
    out = np.where(m, np.maximum(out, 1), 0)
    # small floating blocks get a lamp
    for cx, cy, rx in room.lamps:
        lens = (np.abs(x + .5 - cx) < rx) & (np.abs(y + .5 - cy) < 3)
        core = (np.abs(x + .5 - cx) < rx - 1) & (np.abs(y + .5 - cy) < 2)
        out = np.where(lens, 1, out)
        out = np.where(core, np.where(y < cy - 1, 11, np.where(y < cy, 14, 15)), out)
    # the frame of the hatch: heavy steel lips above and below the opening
    hx, hy = max(room.hatch[0] * 16 - 13, 0), room.hatch[1] * 16
    for cy, way in ((hy, -1), (hy + 64, 1)):
        r = Relief(48, 16, 0, 0)
        r.put(np.where((r.x > 11) & (r.x < 47), 1 + 5 * np.sqrt(np.clip(1 - ((r.y - 8) / 8.6) ** 2, 0, 1)), OFF), STEEL, -.05)
        r.groove((np.abs(r.x - 20.5) < .5) | (np.abs(r.x - 37.5) < .5), 1.2, .2)
        for a in (16, 42):
            r.ball(a, 8, 5, 2.4, 2.4, 3, BRASS)
        r.limb((23, 8), (35, 8), 2.6, 2.6, 5, 5, RED, -.15, (.25, .5, .75))
        t, k, edge, cover = r.light()
        t = np.where(edge > .4, .05, t)
        part = colours(t, k)
        y0 = cy - 16 if way < 0 else cy
        out[y0:y0 + 16, hx:hx + 48] = np.where(cover > .5, part, out[y0:y0 + 16, hx:hx + 48])
    return out.astype(np.uint8)


def leaf(turned, light):
    """The hatch when shut, 32 x 64: two ribbed leaves held by a wheel in the middle."""
    r = Relief(32, 64)
    x, y = r.x, r.y
    e = np.abs(x - 16)
    r.put(np.where(e < 15.6, 3 + 5 * np.sqrt(np.clip(1 - (e / 17) ** 2, 0, 1)), OFF), STEEL, -.10)
    v = np.minimum(y, 64 - y)
    r.groove((v % 8 < 1.2) & (v < 22), 1.6, .20)
    r.groove((np.abs(e - 11.5) < .5) & (v % 8 > 1.2) & (v < 22), 1, .2)
    for c in (4.6, 12.6, 20.6):                          # rivets
        for yy in (c, 64 - c):
            r.ball(16, yy, 7.6, 1.7, 1.7, 1.6, BRASS)
            for xx in (2.6, 29.4):
                r.ball(xx, yy, 4, 1.2, 1.2, 1.5)
    r.groove(np.abs(y - 32) < .8, 2, .5)
    for yy in (27.5, 36.5):
        r.limb((1.5, yy), (30.5, yy), 2.2, 2.2, 5.5, 5.5, BRASS)
    # the wheel
    q = np.hypot(x - 16, y - 32)
    r.put(np.where(q < 12, 8., OFF), HOLE, .1)
    ring = np.sqrt(np.clip(1 - ((q - 10.2) / 2.4) ** 2, 0, 1))
    r.put(np.where(np.abs(q - 10.2) < 2.4, 9 + 3 * ring, OFF), STEEL, .04)
    for s in range(3):
        b = turned + s * np.pi / 3
        c, d = np.cos(b) * 9, np.sin(b) * 9
        r.limb((16 - c, 32 - d), (16 + c, 32 + d), 1.7, 1.7, 9, 9, BRASS)
    r.ball(16, 32, 10, 4.6, 4.6, 4, STEEL)
    r.ball(16, 32, 12.5, 2.9, 2.9, 3, RED if light else HOLE, .25 if light else .1)
    v, kind, edge, cover = r.light()
    v = np.where(edge > .45, .05, v)
    return np.where(cover > .4, np.maximum(colours(v, kind), 1), 0).astype(np.uint8)


def hatch():
    """The steps of the hatch closing, 32 x 64 each."""
    shut = leaf(0, False)
    steps = []
    for e in (6, 14, 22, 28):
        a = np.zeros_like(shut)
        a[:e], a[64 - e:] = shut[32 - e:32], shut[32:32 + e]
        steps.append(a)
    return steps + [shut, leaf(.35, False), leaf(.7, True), leaf(np.pi / 3, True)]


def plate(step):
    """The plate that Samus or her echo can hold down, 48 x 32: a ribbed pad that sinks in a housing in the floor
    (step 0: up, 2: down). Its three lamps go from a dull red to a bright light."""
    r = Relief(48, 32)
    x, y = r.x, r.y
    e = np.minimum(x, 48 - x)                           # how far from the nearer end
    top = 10 + (0, 3, 5)[step]
    # the pad: a bright edge, ribs across it, a brass skirt that vanishes in the housing
    on = (y > top + np.clip(4 - e, 0, 4) * (1 - step / 3)) & (y < 17) & (e > 1.5)
    r.put(np.where(on, 6 - .5 * (y - top), OFF), STEEL, .22)
    r.put(np.where(on & (y > top + 2), 5.6, OFF), BRASS, .12)
    r.groove(on & (y > top + 2) & (x % 6 < 1.4), 1.4, .30)
    # the housing: a heavy steel frame, bolted down at both ends
    body = (y >= 16) & (y < 31)
    r.put(np.where(body, 7 + 1.5 * np.sqrt(np.clip(1 - ((y - 23.5) / 8) ** 2, 0, 1)), OFF), STEEL, -.12)
    r.groove(body & (np.abs(y - 18.5) < .5), 1.2, .28)
    r.groove(body & (np.abs(y - 28.5) < .5), 1.2, .28)
    r.groove(body & (np.abs(e - 9.5) < .5), 1.4, .3)
    for cx in (5, 43):
        r.ball(cx, 23.5, 8, 2.9, 2.9, 3, BRASS)
        r.groove((np.abs(y - 23.5) < .5) & (np.abs(x - cx) < 2), .8, .3)
    # the lamps
    for cx in (15.5, 24, 32.5):
        q = np.maximum(np.abs(x - cx) - 1.6, 0) ** 2 + (y - 23.5) ** 2
        r.put(np.where(q < 3.3 ** 2, 9, OFF), HOLE, .05)
    v, kind, edge, cover = r.light()
    v = np.where(edge > .45, .05, v)
    out = np.where(cover > .4, np.maximum(colours(np.clip(v, 0, 1), kind), 1), 0).astype(np.uint8)
    # outline, darkest colour of the room, so that the pad stands out from what is behind it
    solid = out > 0
    ring = np.zeros_like(solid)
    ring[:-1] |= solid[1:]
    out[ring & ~solid] = 1
    py, px = np.mgrid[:32, :48]
    glow = ((12, 15, 15), (15, 14, 14), (14, 11, 11))[step]
    for cx in (15.5, 24, 32.5):
        q = np.maximum(np.abs(px + .5 - cx) - 1.6, 0) ** 2 + (py + .5 - 23.5) ** 2
        out[q < 2.5 ** 2] = glow[0]
        out[q < 1.5 ** 2] = glow[1]
        if step:
            out[(q < 1) & (py < 24)] = 11
    return out


def machine():
    """The background, 512 x 256 (the right half repeats the left): a turbine between pipes. It is the same in all
    four directions from its middle, so that a quarter of it is enough."""
    w = h = 256
    y, x = np.mgrid[:h, :w] + .5
    cx, cy = 136, 128
    u, v = np.abs(x - cx), np.abs(y - cy)
    q, a = np.hypot(u, v), np.arctan2(v, u)
    grain = fractal(64, 64, 8, 8, 3, 3)
    grain = np.vstack([np.hstack([grain, grain[:, ::-1]]), np.hstack([grain, grain[:, ::-1]])[::-1]])
    grain = np.roll(np.tile(grain, (2, 2)), (cy, cx), (0, 1)) - .5
    val, kind = np.full((h, w), .13), np.zeros((h, w), int)             # kinds: 0 steel, 1 brass, 2 glow
    # wall plates with rivets
    s, t = u % 32, v % 32
    val += np.where((s < 1) | (t < 1), -.09, np.where((s < 2) | (t < 2), .10, 0))
    val += np.where(np.hypot(np.minimum(s, 32 - s) - 5, np.minimum(t, 32 - t) - 5) < 1.7, .16, 0)
    # upright pipes at both sides, held by collars
    for c, half, brass in ((86, 9, 0), (70, 5, 1), (104, 6, 1), (118, 6, 0)):
        k = (u - c) / half
        on = np.abs(k) < 1
        body = .10 + .50 * np.sqrt(np.clip(1 - (k + .25) ** 2, 0, 1)) ** 1.5
        val, kind = np.where(on, body, np.where(np.abs(k) < 1 + 2 / half, .03, val)), np.where(on, brass, kind)
        ring = (np.abs(k) < 1.2) & (np.abs(v % 40 - 20) < 4)
        val = np.where(ring, body * 1.25 - .10 * (np.abs(v % 40 - 20) > 2.6) + .04, val)
        kind = np.where(ring, 1 - brass, kind)
    # the housing
    on = q < 66
    val, kind = np.where(on, .04, val), np.where(on, 0, kind)
    k = (q - 57) / 8
    tor = np.abs(k) < 1
    val = np.where(tor, .16 + .42 * np.sqrt(np.clip(1 - (k - .2) ** 2, 0, 1)) - .10 * (np.abs((a * 24 / np.pi) % 2 - 1) > .85), val)
    bolt = np.hypot(q - 57, ((a * 8 / np.pi + .5) % 1 - .5) * np.pi / 8 * q)
    val, kind = np.where(bolt < 3.2, np.where(bolt < 1.7, .74, .28), val), np.where(bolt < 3.2, 1, kind)
    # light escapes behind the vanes
    glow = (q > 20) & (q < 48)
    vane = np.abs((a * 16 / np.pi + .5) % 2 - 1)
    val = np.where(glow, .22 + .50 * (1 - (q - 20) / 28), val)
    kind = np.where(glow, 2, kind)
    blade = glow & (vane < .74)
    val, kind = np.where(blade, .10 + .38 * vane + .10 * (q / 48), val), np.where(blade, 0, kind)
    hub = q < 21
    val = np.where(hub, .16 + .40 * np.sqrt(np.clip(1 - (q / 22) ** 2, 0, 1)) - .16 * ((q > 13) & (q < 15)), val)
    kind = np.where(hub, np.where((q > 15) & (q < 19), 1, 0), kind)
    val, kind = np.where(q < 8, .95 - q / 14, val), np.where(q < 8, 2, kind)
    val = np.where((q >= 8) & (q < 9.5), .02, val)
    val = np.clip(val + grain * .16 * (kind != 2), 0, 1)
    b = tiled(BAYER, 16, 16)
    b = np.vstack([np.hstack([b, b[:, ::-1]]), np.hstack([b, b[:, ::-1]])[::-1]])
    b = np.roll(np.tile(b, (8, 8)), (cy, cx), (0, 1)) * .6
    steel = np.clip(np.rint(val * 11 + b), 1, 9)
    brass = np.array([1, 2, 10, 11, 11, 12, 12])[np.clip(np.rint(val * 7 + b).astype(int), 0, 6)]
    red = np.array([2, 13, 13, 14, 14, 15])[np.clip(np.rint(val * 5.2 + b).astype(int), 0, 5)]
    out = np.select([kind == 1, kind == 2], [brass, red], steel).astype(np.uint8)
    return np.hstack([out, out])
