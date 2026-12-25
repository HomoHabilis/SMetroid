"""Looks for places that Samus cannot get out of: python3 trapped.py HACK.sfc LABELS [ROOM ...] [--seconds 12]

Puts her on every floor of every room of the opening and its neighbours, with the least she can carry when she gets there,
and lets the search of smsolver look for a way to any door. Wall jumps and climbing by bombs do not count: nobody has to
know them. With --ways it goes from each door to each other one instead, and tells which rooms close behind her.
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE, os.path.dirname(HERE) + "/sr388"]
import numpy as np  # noqa: E402

import build  # noqa: E402
import room  # noqa: E402

MORPH, SPIDER, GRIP, BOMBS = 4, 2, 0x200, 0x1000
# the least that opens the way into the room. The Ledge Grip is never needed, so it must never be missed
LEAST = {**{r: MORPH for r in "ship chasm cliffs ridge mouth lake shaft save gallery hub alcove listener".split()},
         **{r: MORPH | BOMBS for r in "roots maze cistern chute ice den lava".split()}, "ruins": MORPH | BOMBS | SPIDER}
SEALED = {("hub", 5, 10), ("shaft", 28, 26), ("shaft", 30, 26)}     # closed off until later powers open them: nobody gets in either
ROOMS = {f().name: f() for f in room.ROOMS}


def floors(r):
    """The middle of each floor she can stand on: rows of air above something solid, joined over steps of one block."""
    stand = {}
    for x in range(1, r.W - 1):
        for y in range(3, r.H):
            if r.t[y, x] in (room.SOLID, room.BOMB, room.SLOPE) and (r.t[y - 3:y, x] == room.AIR).all():
                stand[x, y] = None
    out = []
    for p in sorted(stand):
        if stand[p] is None:
            todo, group = [p], []
            stand[p] = len(out)
            while todo:
                q = todo.pop()
                group.append(q)
                for dy in (0, 1, -1):
                    for dx in (1, -1):
                        n = q[0] + dx, q[1] + dy
                        if stand.get(n, 0) is None:
                            stand[n] = len(out)
                            todo.append(n)
            group.sort()
            out.append(group)
            # a long floor can be cut in two by a wall that hangs low: try both ends of it as well
    spots = []
    for g in out:
        spots += list(dict.fromkeys([g[len(g) // 2]] + ([g[1], g[-2]] if len(g) > 12 else [])))
    return spots


def door(r, i):
    to, side, sy, *_ = r.doors[i]
    x0 = 0 if side == "left" else r.W - 2
    ys = [y for y in range(sy * 16, sy * 16 + 16) if r.t[y, 1 if side == "left" else r.W - 2] != room.SOLID]
    return x0, min(ys), x0 + 1, max(ys)


def search(a):
    """Can she get from the block she stands on to the rectangle?"""
    rom, labels, name, (x, y), goal, carry, seconds, tricks = a
    from live import Live
    from smsolver.policy import Player
    d = bytearray(open(rom, "rb").read())
    gate = 3 * 0x8000 + 0x7F00
    d[gate:gate + 12] = build.w(labels["room_" + name]) + bytes([0, 0, 0, 0, x // 16, y // 16]) + build.w(0x8000, 0)
    d[0x44E1:0x44EF] = build.w(labels["room_" + name], 0xFF00, carry, x // 16 * 256, y // 16 * 256, y % 16 * 16 + 16 - 24, x % 16 * 16 + 8 - 128)
    for ix, iy, item in ROOMS[name].items:             # taking something would stop the search
        at, end = 0xF * 0x8000, 0x10 * 0x8000
        while (at := d.find(build.w(item, ix | iy << 8), at, end)) >= 0:
            d[at:at + 2] = build.w(0xB62F)
            at += 6
    seen, at = bytes((0xAF, 0x7E, 0xD8, 0x7E)), 0       # bosses count as beaten: until then they shut their rooms on purpose
    while (at := d.find(seen, at)) >= 0:
        d[at:at + 4] = 0xA9, 0xFF, 0xFF, 0xEA
    p = f"/tmp/trapped_{os.getpid()}.sfc"
    open(p, "wb").write(d)
    g = Player(p, arena_mb=300, max_nodes=20000)
    os.remove(p)
    live = Live.__new__(Live)
    live.e = g
    live.boot()
    g.step(0, 200)
    live.put(0x9C2, 1499)
    live.put(0x9C4, 1499)
    r, w = ROOMS[name], g.u16(0x7A5)
    x0, y0, x1, y1 = goal
    t = [b * w + c for b in range(y0, y1 + 1) for c in range(x0, x1 + 1) if r.t[b, c] != room.SOLID]
    acts = {} if tricks else {"walljump": 0, "bomb": 1 if (r.t == room.BOMB).any() else 0}
    got = g.run_search("region", 0, rect=(x0 * 16, y0 * 16 - 8, x1 * 16 + 16, y1 * 16 + 16), targets=t, seconds=seconds, solutions=1, extra=0., workers=1, commit=False, acts=acts)
    best = got.best_x // 16, got.best_y // 16
    there = x0 <= best[0] <= x1 and y0 <= best[1] <= y1        # (she may have left through the door)
    return bool(got.found) or there, round(got.seconds, 1), best


def spot(a):
    rom, labels, name, at, carry, seconds = a
    r, tried = ROOMS[name], []
    order = sorted(range(len(r.doors)), key=lambda i: abs(door(r, i)[0] - at[0]) + abs(door(r, i)[1] - at[1]))
    for i in order:
        ok, took, best = search((rom, labels, name, (at[0], at[1] - 1), door(r, i), carry, seconds, False))
        tried.append((r.doors[i][0], ok, took, best))
        if ok:
            break
    return name, at, tried


def climb(a):
    """What a wall jump alone gives: from a door to a floor or an item, without and with the trick."""
    rom, labels, name, at, what, goal, carry, seconds = a
    job = rom, labels, name, at, goal, carry, seconds
    if search((*job, False))[0]:
        return name, at, what, "walks"
    ok, took, best = search((*job[:-1], seconds * 2, True))
    return name, at, what, f"wall jump, found in {took} s" if ok else f"closed (comes to {best})"


def climbs(rom, labels, rooms, carry, seconds):
    out = []
    for n in rooms:
        r = ROOMS[n]
        for i in range(len(r.doors))[:1] if len(r.doors) == 1 else range(len(r.doors)):
            x0, _, x1, y = door(r, i)
            at = (x1 + 2 if x0 == 0 else x0 - 2), y
            goals = [(f"item at {x, y}", (max(x - 1, 0), y - 1, x + 1, y + 1)) for x, y, _ in r.items]
            goals += [(f"floor at {s}", (s[0] - 1, s[1] - 3, s[0] + 1, s[1] - 1)) for s in floors(r)] if i == 0 else []
            out += [(rom, labels, n, at, what, g, carry or LEAST[n], seconds) for what, g in goals]
    return out


def way(a):
    rom, labels, name, i, j, carry, seconds = a
    r = ROOMS[name]
    x0, _, _, y = door(r, i)
    return name, i, j, search((rom, labels, name, (x0 + 3 if x0 == 0 else x0 - 2, y), door(r, j), carry, seconds, False))[0]


def hop(a):
    return a[3], a[4], search((*a[:3], (a[3][0], a[3][1] - 1), a[5], a[6], a[7], False))[0]


def on(s):
    """The rectangle over a floor."""
    return s[0] - 1, s[1] - 3, s[0] + 1, s[1] - 1


def by_floors(pool, rom, labels, name, carry, seconds, far=17):
    """The same for all ways through a room at once, in hops from floor to floor: a long climb is too much for one search."""
    r = ROOMS[name]
    spots, start = floors(r), {}
    for i in range(len(r.doors)):
        x0, _, _, y = door(r, i)
        start[i] = x0 + 3 if x0 == 0 else x0 - 2, y + 1
    spots = list(dict.fromkeys(spots + list(start.values())))
    jobs = [(rom, labels, name, a, b, on(b), carry, seconds) for a in spots for b in spots if a != b and max(abs(a[0] - b[0]) / 1.4, abs(a[1] - b[1])) < far * .7]
    jobs += [(rom, labels, name, a, ("door", i), door(r, i), carry, seconds) for i, a in start.items()]
    out = {}
    for a, b, ok in pool.imap_unordered(hop, jobs, 1):
        if ok:
            out.setdefault(a, set()).add(b)
    good = set()
    for i, a in start.items():
        seen, todo = set(), [a]
        while todo:
            n = todo.pop()
            if n not in seen:
                seen.add(n)
                todo += out.get(n, ())
        good |= {(i, n[1]) for n in seen if n[0] == "door" and n[1] != i}
    return good, len(jobs)


def ways(pool, rom, labels, rooms, carry, seconds):
    """The doors as a map with one-way streets. Returns those from which the ship is out of reach, with the ways that fail."""
    jobs = [(rom, labels, n, i, j, LEAST[n] | carry, seconds) for n in rooms for i in range(len(ROOMS[n].doors)) for j in range(len(ROOMS[n].doors)) if i != j]
    out, shut = {}, []
    done = {(n, i, j): ok for n, i, j, ok in pool.imap_unordered(way, jobs, 1)}
    for name in {n for (n, _, _), ok in done.items() if not ok}:
        good, hops = by_floors(pool, rom, labels, name, LEAST[name] | carry, 2.5)
        print(name, hops, "hops", flush=True)
        done.update({(name, i, j): True for i, j in good})
    for (name, i, j), ok in done.items():
        if ok:
            to = ROOMS[name].doors[j][0]
            back = [k for k, x in enumerate(ROOMS[to].doors) if x[0] == name][0]
            out.setdefault((to, back), set()).add((name, i))
        else:
            shut.append(f"{name}: {ROOMS[name].doors[i][0]} to {ROOMS[name].doors[j][0]}")
    home, todo = set(), [("ship", i) for i in range(len(ROOMS["ship"].doors))]
    while todo:
        n = todo.pop()
        if n not in home:
            home.add(n)
            todo += out.get(n, ())
    ends = [(n, 0) for n in LEAST if len(ROOMS[n].doors) == 1]          # rooms with one door: `spot` looks at those
    return [(n, ROOMS[n].doors[i][0]) for n in LEAST for i in range(len(ROOMS[n].doors)) if (n, i) not in home and (n, i) not in ends], sorted(shut)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("rom")
    a.add_argument("labels")
    a.add_argument("rooms", nargs="*")
    a.add_argument("--seconds", type=float, default=12)
    a.add_argument("--climbs", action="store_true", help="tell instead what only wall jumps reach")
    a.add_argument("--ways", action="store_true", help="from door to door")
    a.add_argument("--carry", type=lambda s: int(s, 16))
    a = a.parse_args()
    labels = {q.split()[1]: int(q.split()[0], 16) for q in open(a.labels)}
    jobs = [(a.rom, labels, n, s, a.carry or LEAST[n], a.seconds) for n in a.rooms or LEAST for s in floors(ROOMS[n]) if (n, *s) not in SEALED]
    t = time.time()
    bad = 0
    if a.ways:
        with mp.Pool() as pool:
            lost, shut = ways(pool, a.rom, labels, a.rooms or LEAST, a.carry or 0, a.seconds)
        print("no way:", *shut, sep="\n  ")
        print("the ship is out of reach from:", *(f"{n}, coming from {f}" for n, f in lost), sep="\n  ")
        return
    if a.climbs:
        with mp.Pool() as pool:
            for name, at, what, how in pool.imap_unordered(climb, climbs(a.rom, labels, a.rooms or LEAST, a.carry, a.seconds)):
                if how != "walks":
                    print(f"{name:9} from {at} to {what}: {how}", flush=True)
        return
    with mp.Pool() as pool:
        for name, at, tried in pool.imap_unordered(spot, jobs):
            if not tried[-1][1]:
                bad += 1
                print(f"{name:9} {at}: no way to " + ", ".join(f"{to} (comes to {best})" for to, _, _, best in tried), flush=True)
    print(len(jobs), "floors tried,", bad, "without a way out,", round(time.time() - t), "s")


if __name__ == "__main__":
    main()
