"""Walks Samus over every slope of every room, both ways and without jumping: python3 walk.py HACK.sfc LABELS [ROOM ...]

An edge the eye does not see stops her where a plain block follows a slope. Where the drawn ground runs on without a step,
she must be able to walk on too.
"""
import argparse
import multiprocessing as mp
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE, os.path.dirname(HERE) + "/sr388"]
import numpy as np  # noqa: E402

import build  # noqa: E402
import room  # noqa: E402

ROOMS = {f().name: f() for f in room.ROOMS}
RIGHT, LEFT = 1 << 8, 1 << 9


def grounds(r):
    """Stretches of ground without a step that hold a slope: lists of (x, y) in pixels, with room for Samus above."""
    m = r.mask()
    for (x, y), (kind, _) in r.unseen.items():
        if kind == room.SOLID:
            m[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = True
    h, w = m.shape
    top = m & ~np.vstack([np.zeros((1, w), bool), m[:-1]])
    sums = np.vstack([np.zeros((1, w), int), np.cumsum(m, 0)])
    ok = [{int(y) for y in np.flatnonzero(top[:, x]) if y >= 48 and sums[y, x] == sums[y - 46, x]} for x in range(w)]
    out = []
    for x in range(1, w):
        for y in list(ok[x]):
            line = [(x, y)]
            ok[x].discard(y)
            while line[-1][0] + 1 < w:
                a, b = line[-1]
                n = min((c for c in ok[a + 1] if abs(c - b) <= 2), key=lambda c: abs(c - b), default=None)
                if n is None:
                    break
                ok[a + 1].discard(n)
                line.append((a + 1, n))
            if len(line) >= 64 and any(r.t[min(b // 16, r.H - 1), a // 16] == room.SLOPE for a, b in line):
                out.append(line)
    return out


def go(a):
    rom, labels, name, line, way = a
    from live import Live
    start, end = (line[12], line[-13]) if way > 0 else (line[-13], line[12])
    x, y = start[0], start[1] - 24
    d = bytearray(open(rom, "rb").read())
    gate = 3 * 0x8000 + 0x7F00
    d[gate:gate + 12] = build.w(labels["room_" + name]) + bytes([0, 0, 0, 0, x // 256, y // 256]) + build.w(0x8000, 0)
    d[0x44E1:0x44EF] = build.w(labels["room_" + name], 0xFF00, 4, x // 256 * 256, y // 256 * 256, y % 256, x % 256 - 128)
    for ix, iy, item in ROOMS[name].items:      # taking something would stop her
        at, stop = 0xF * 0x8000, 0x10 * 0x8000
        while (at := d.find(build.w(item, ix | iy << 8), at, stop)) >= 0:
            d[at:at + 2] = build.w(0xB62F)
            at += 6
    p = f"/tmp/walk_{os.getpid()}.sfc"
    open(p, "wb").write(d)
    g = Live(p)
    os.remove(p)
    g.boot()
    e = g.e
    for j in range(32):                         # nobody in the way
        g.put(0xF78 + 64 * j, 0)
    e.step(0, 120)
    best, still = 0, 0
    here = e.u16(0x79B)
    while still < 60:
        e.step(RIGHT if way > 0 else LEFT, 1)
        for j in range(32):
            g.put(0xF78 + 64 * j, 0)
        if e.u16(0x79B) != here or e.u8(0x998) != 8:
            return name, way, start, end, True, end
        gone = (e.u16(0xAF6) - x) * way
        still = 0 if gone > best else still + 1
        best = max(best, gone)
        if (end[0] - e.u16(0xAF6)) * way <= 4:
            return name, way, start, end, True, end
    return name, way, start, end, False, (e.u16(0xAF6), e.u16(0xAFA) + 21)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("rom")
    a.add_argument("labels")
    a.add_argument("rooms", nargs="*")
    a = a.parse_args()
    labels = {k: int(v, 16) for v, k in (line.split()[:2] for line in open(a.labels))}
    jobs = [(a.rom, labels, n, g, way) for n in a.rooms or ROOMS for g in grounds(ROOMS[n]) for way in (1, -1)]
    bad = 0
    with mp.Pool() as pool:
        for name, way, start, end, ok, at in pool.imap_unordered(go, jobs):
            if not ok:
                bad += 1
                print(f"{name:9} from {start[0] / 16:.1f} to the {'right' if way > 0 else 'left'}: stops at block {at[0] / 16:.1f}, {at[1] / 16:.1f}, the ground goes on to {end[0] / 16:.1f}", flush=True)
    print(f"{len(jobs)} walks, {bad} stopped")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
