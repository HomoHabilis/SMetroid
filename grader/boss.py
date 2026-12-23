"""How dangerous is a boss? One simple fighter with fixed habits and human reaction time fights every boss the same way,
with the same equipment: faces it, aims, shoots, keeps some distance, jumps away from what comes close."""
import argparse
import multiprocessing as mp
import os
import random
import tempfile

import numpy as np

import live
import pictures
from live import DOWN, JUMP, LEFT, RIGHT, SHOT, UP, L, R

SECONDS, REACT = 90, 12                                 # length of a fight at most; frames until it answers what it sees
AT_START = 0xDF45                                       # first room of a new game of the original
# room, where the fight begins, slot of the enemy whose health counts
BOSSES = {"Bomb Torizo": (0x9804, 70, 180, 0), "Spore Spawn": (0x9DC7, 60, 690, 0), "Kraid": (0xA59F, 60, 440, 0),
          "Botwoon": (0xD95E, 120, 180, 0), "Ridley": (0xB32E, 60, 400, 0)}


def threats(e, x, y):
    """Distance to the nearest edge of anything that hurts, and on which side it is."""
    best, side = 999, 0
    for k in range(32):
        s = 0xF78 + 64 * k
        if e.u16(s) and not e.u16(s + 0xE) & 0x500:
            dx, dy = e.s16(s + 2) - x, e.s16(s + 6) - y
            d = max(abs(dx) - e.u16(s + 0xA) - 8, abs(dy) - e.u16(s + 0xC) - 20)
            if d < best:
                best, side = d, dx
    for k in range(18):
        if e.u16(0x1997 + 2 * k):
            dx, dy = e.s16(0x1A4B + 2 * k) - x, e.s16(0x1A93 + 2 * k) - y
            d = max(abs(dx) - 12, abs(dy) - 24)
            if d < best:
                best, side = d, dx
    return best, side


def fight(l, slot, floor, seed):
    """Returns seconds, energy lost, share of the boss's health taken, won."""
    e, rng, s = l.e, random.Random(seed), 0xF78 + 64 * slot
    full = e.u16(s + 0x14) - floor
    seen, b, hold, hop, lost, hp = [], 0, 0, 0, 0, 999
    for f in range(SECONDS * 60):
        now = e.u16(0x9C2)
        lost += max(0, hp - now)
        l.put(0x9C2, 999)
        hp = 999
        left = max(0, e.u16(s + 0x14) - floor)
        if e.u16(0x998) != 8 or left <= 0 or not e.u16(s):
            return f / 60, lost, 1. if e.u16(0x998) == 8 else 1 - left / full, e.u16(0x998) == 8
        x, y = l.pos()
        seen.append((e.s16(s + 2) - x, e.s16(s + 6) - y, *threats(e, x, y)))
        dx, dy, near, side = seen[max(0, f - REACT)]
        if hold <= 0:
            hold = rng.randrange(6, 16)
            to, away = (RIGHT, LEFT) if dx > 0 else (LEFT, RIGHT)
            up, wide = -dy, abs(dx)
            aim = UP if up > 1.8 * wide else R if up > .45 * wide else L if up < -.6 * wide else 0
            b = aim
            if near < 28 and rng.random() < .75:        # get away from it
                b = LEFT if side > 0 else RIGHT
                hop = rng.randrange(14, 34) if rng.random() < .6 else 0
            elif wide > 100 and rng.random() < .6:
                b |= to
            elif wide < 50 and up < 60 and rng.random() < .5:
                b = away
            elif bool(e.u8(0xA1E) == 8) != (dx > 0):
                b |= to
            if rng.random() < .12:
                hop = rng.randrange(14, 34)
        hold, hop = hold - 1, hop - 1
        e.step(b | (JUMP if hop > 0 else 0) | (SHOT if f % 8 < 3 and not b & DOWN else 0))
    return SECONDS, lost, 1 - left / full, False


def job(a):
    name, data, ptr, x, y, slot, floor, seeds = a
    with tempfile.NamedTemporaryFile(suffix=".sfc") as f:
        f.write(data)
        f.flush()
        l = live.Live(f.name)
    l.boot()
    if l.e.u16(0x79B) != ptr:
        return name, []
    for r, v in {0x9A2: 0x1004, 0x9A4: 0x1004, 0x9A6: 0, 0x9A8: 0, 0x9C2: 999, 0x9C4: 999, 0x9C6: 10, 0x9C8: 10}.items():
        l.put(r, v)
    l.e.step(RIGHT, 6)
    for _ in range(90):
        l.place(x, y)
        l.put(0x9C2, 999)
        l.e.step(0)
    l.put(0x9D2, 1)                                     # missiles first
    home, out = l.e.freeze(), []
    for s in seeds:
        l.e.unfreeze(home)
        l.put(0x9C2, 999)
        l.e.step(0, 1 + s * 29 % 60)
        out.append(fight(l, slot, floor, s))
    return name, out


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("hack")
    a.add_argument("--original", required=True)
    a.add_argument("--room", required=True, type=lambda v: int(v, 16), help="room of the hack's boss")
    a.add_argument("--at", nargs=2, type=int, default=(60, 180), help="where the fight begins, in pixels")
    a.add_argument("--floor", type=int, default=0, help="health at which the hack's boss counts as beaten")
    a.add_argument("--tries", type=int, default=16)
    o = a.parse_args()
    jobs = []
    with open(o.original, "rb") as f:
        old = f.read()
    art = pictures.Art(o.original)
    blocks = [range(k, o.tries, 4) for k in range(4)]
    for n, (p, x, y, slot) in BOSSES.items():
        d = live.start_in(old, art, art.rooms(), p, AT_START)
        jobs += [(n, d, p, x, y, slot, 0, b) for b in blocks]
    new = pictures.Art(o.hack)
    with open(o.hack, "rb") as f:
        d = f.read()
    d = live.start_in(d, new, new.rooms(), o.room, next(p for p in new.start_rooms() if p not in art.rooms()))
    jobs += [("the hack's boss", d, o.room, *o.at, 0, o.floor, b) for b in blocks]
    res = {}
    with mp.Pool(os.cpu_count(), maxtasksperchild=1) as pool:
        for n, r in pool.imap_unordered(job, jobs, chunksize=1):
            res.setdefault(n, []).extend(r)
    print(f"{'':16} energy lost in 10 s | health taken in {SECONDS} s | won | time of a win | won with 1, 2, 3 tanks")
    for n, r in sorted(res.items(), key=lambda q: np.mean([h / t for t, h, *_ in q[1]] or [0])):
        t, h, took, won = map(np.array, zip(*r))
        print(f"{n:16} {(h / t).mean() * 10:6.0f} | {took.mean() * 100:4.0f}% | {won.mean() * 100:4.0f}% | {t[won].mean() if won.any() else float('nan'):5.0f} s | "
              + ", ".join(f"{np.mean(won & (h < n)) * 100:.0f}%" for n in (199, 299, 399)))
