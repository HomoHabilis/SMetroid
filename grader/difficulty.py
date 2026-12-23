"""How hard is it to cross a room? The movement network (smsolver/policy.py) plays the same kind of crossing, with the same
equipment, in the rooms of a hack and in the original's: how often it arrives, what it loses on the way, how long it takes."""
import argparse
import json
import multiprocessing as mp
import os
import random
import sys
import tempfile

import numpy as np

import live
import pictures
import route
from smsolver.policy import QUANT, Player

ITEMS, BEAMS, AMMO = 0x1004, 0, {0x9C6: 10, 0x9C8: 10}     # morphing ball, bombs and ten missiles, as at the start of our hack
SEARCH = 8                                              # seconds for the search to find a way the player did not
CERES = 0xDF45                                          # where a new game of the original starts
FAR = 12                                                # blocks a crossing is long at least


def crossings(art, ptr, moves=()):
    """Ways through a room that the equipment allows: (start block, name of the goal, its blocks)."""
    room = art.rooms()[ptr]
    g = route.Grid(art, room, room.states[-1])
    _, types, bts = art.level(room, room.states[-1])
    g.solid |= (types == 12) & (bts >= 8) & (bts < 0x40) | (types == 11) & np.isin(bts & 0x7F, (0xE, 0xF))    # no super missiles, no speed
    inside = lambda x: 1 if x < g.w / 2 else -1
    ends = {}
    for k, spots in g.door.items():
        if len({x for x, _ in spots}) > 1 or k >= len(room.doors):       # in the floor or the ceiling
            continue
        x, ys = spots[0][0], [y for _, y in spots]
        zone = [(x + inside(x) * i, y) for i in range(1, 5) for y in ys if g.free(x + inside(x) * i, y)]
        stand = [(a, b) for a, b in zone if g.ground(a, b) and abs(a - x) > 2 and g.free(a, b - 1) and g.free(a, b - 2)]
        if stand:
            ends[f"door {k}"] = (stand[0], zone)
    out = []
    goals = {n: z for n, (_, z) in ends.items()} | {
        f"{n} at {x}, {y}": [(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1) if g.free(x + i, y + j)] for n, x, y in g.items}
    for a, (start, _) in ends.items():
        tiles = route.reach(g, [start], 5, moves)
        for b, zone in goals.items():
            if a != b and min(abs(x - start[0]) + abs(y - start[1]) for x, y in zone) >= FAR and any(t in tiles for t in zone):
                out.append((start, f"{a} to {b}", zone))
    return out


def play(job):
    """All crossings of one room, `tries` times each."""
    path, ptr, first, moves, tries, weights, mode = job
    art = pictures.Art(path)
    todo = crossings(art, ptr, moves)
    if not todo:
        return []
    with open(path, "rb") as f:
        data = f.read()
    if ptr != first:
        data = live.start_in(data, art, art.rooms(), ptr, first)
    with tempfile.NamedTemporaryFile(suffix=".sfc") as f:
        f.write(data)
        f.flush()
        g = Player(f.name, arena_mb=300, max_nodes=20000)
    l = live.Live.__new__(live.Live)
    l.e = g
    l.boot()
    if g.u16(0x79B) != ptr:
        return []
    g.set_net(np.load(weights))
    width, base, out = g.u16(0x7A5), g.freeze(), []
    for start, name, zone in todo:
        g.unfreeze(base)
        for a, v in {0x9A2: ITEMS, 0x9A4: ITEMS, 0x9A6: BEAMS, 0x9A8: BEAMS, 0x9C2: 999, 0x9C4: 999, 0x9D2: 0, **AMMO}.items():
            l.put(a, v)
        px, py = start[0] * 16 + 8, start[1] * 16 - 6
        g.step(live.RIGHT, 6)
        for _ in range(70):                             # the camera has to come along
            l.place(px, py)
            l.put(0x9C2, 999)
            g.step(0)
        g.step(0, 30)
        idle = g.u16(0x9C2)
        g.step(0, 60)
        if abs(l.pos()[0] - px) > 40 or abs(l.pos()[1] - py) > 48 or g.u16(0x998) != 8 or idle - g.u16(0x9C2) > 5:
            continue                                    # not a place to stand, or hot
        l.put(0x9C2, 999)
        home = g.freeze()
        xs, ys = [x for x, _ in zone], [y for _, y in zone]
        rect = (min(xs) * 16, min(ys) * 16 - 8, max(xs) * 16 + 16, max(ys) * 16 + 16)
        aim = lambda: g.aim("region", 0, [y * width + x for x, y in zone], rect)
        aim()
        far, res = float((g.perform("net", 1, full=False)["here"].tolist() or [0])[0]), []
        for s in range(tries if 0 < far < 5000 else 0):
            g.unfreeze(home)
            g.step(0, 1 + s * 37 % 120)                 # enemies are somewhere else every time
            l.put(0x9C2, 999)
            aim()
            r = g.perform(mode, int(min(1500, 120 + far * 6)), seed=s * 7919 + ptr, full=False)
            res.append((int(r["won"] == 1), r["n"] * QUANT / 60, 999 - min(999, g.u16(0x9C2)) if g.u16(0x9C2) < 0x8000 else 999))
        if not res:
            continue
        sought = None
        if not any(ok for ok, *_ in res):               # impossible, or only too hard for this player? The search may rewind
            g.unfreeze(home)
            l.put(0x9C2, 999)
            r = g.run_search("region", 0, rect=rect, targets=[y * width + x for x, y in zone], seconds=SEARCH, solutions=1, extra=0., workers=1,
                             commit=False)
            sought = round(r.seconds, 1) if r.found else -1
        out.append(dict(room=ptr, name=name, far=far, tries=res, sought=sought))
    return out


def hard(c):
    """One number for a crossing: how often she fails or would have died with one energy tank, then damage, then how long the search needed."""
    t = c["tries"]
    alive = np.mean([ok == 1 and hurt < 99 for ok, _, hurt in t])
    return float(1 - alive + .3 * np.mean([min(hurt, 300) for *_, hurt in t]) / 300 + .3 * min(c["sought"] or 0, SEARCH) / SEARCH)


def safe(job):
    try:
        return play(job)
    except (SystemExit, Exception) as e:                # a room that cannot be entered like this
        print(f"room {job[1]:04X}: {e!r}", file=sys.stderr)
        return []


def measure(path, rooms, first, moves, tries, weights, mode="net", procs=None):
    jobs = [(path, p, first, moves, tries, weights, mode) for p in rooms]
    random.Random(1).shuffle(jobs)
    with mp.Pool(procs or os.cpu_count(), maxtasksperchild=1) as pool:      # each room is a ROM of its own, and the core holds one
        return [c for r in pool.imap_unordered(safe, jobs, chunksize=1) for c in r]


def load(path):
    with open(path) as f:
        return [json.loads(line) for line in f]


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("hack")
    a.add_argument("--original", required=True)
    a.add_argument("--weights", required=True, help="the movement network's weights (.npy), see training/")
    a.add_argument("--reference", required=True, help="results in the original's rooms; made when missing, 12 minutes on 4 cores")
    a.add_argument("--moves", nargs="*", default=["hang"])
    a.add_argument("--tries", type=int, default=24)
    o = a.parse_args()
    old = pictures.Art(o.original).rooms()
    if not os.path.exists(o.reference):
        found = measure(o.original, [p for p, r in old.items() if r], CERES, (), 8, o.weights)
        with open(o.reference, "w") as f:
            f.writelines(json.dumps(c) + "\n" for c in found)
    scale = [hard(c) for c in load(o.reference) if c["sought"] != -1]
    art = pictures.Art(o.hack)
    new = [p for p, r in art.rooms().items() if r and p not in old]
    first = next(p for p in art.start_rooms() if p in new)
    for c in sorted(measure(o.hack, new, first, tuple(o.moves), o.tries, o.weights), key=lambda c: (c["room"], c["name"])):
        t = c["tries"]
        print(f"room {c['room']:04X}, {c['name']}: " + ("not solved, not even by the search" if c["sought"] == -1 else
              f"harder than {100 * np.mean(np.array(scale) < hard(c)):.0f}% of {len(scale)} crossings in the original")
              + f"; arrives {100 * np.mean([ok for ok, *_ in t]):.0f}%, loses {np.mean([h for *_, h in t]):.0f} energy"
              + (f", found by the search in {c['sought']} s" if (c["sought"] or 0) > 0 else ""))
