"""The same crossings in the original and in the altered game, with the same Samus.

SM_ROM=ORIGINAL.sfc python3 -m alter.compare RUN_DIR LOG ALTERED.sfc [--part 0/4] [--pictures DIR]

RUN_DIR and LOG: a finished run of the original. For every room A it saw for the first time, Samus starts there, goes
on to B and then to C as in that run; the way from B to C is measured. B is loaded from the ROM, so it is the altered one.
"""
import argparse
import glob
import json
import os
import re
import time


def crossings(run, log):
    """[(checkpoint in A, A, B, C)], one for each B."""
    steps = [m.groups() for m in re.finditer(r"  (\w{4}) -> (\w{4}) found=1 ", open(log).read())]
    out, seen = [], set()
    for f in sorted(glob.glob(f"{run}/*_room*.npz")):
        a = f[-8:-4]
        i = next((i for i, s in enumerate(steps) if s[1] == a), None)
        if i is None or i + 2 >= len(steps) or steps[i + 1][0] != a or steps[i + 2][0] != steps[i + 1][1]:
            continue
        b, c = steps[i + 1][1], steps[i + 2][1]
        if b not in seen:
            seen.add(b)
            out.append((f, a, b, c))
    return out


def measure(cases, seconds, pictures):
    from smsolver.campaign import Campaign
    from smsolver.game import Game
    g = Game()
    for f, a, b, c in cases:
        g.restore(f)
        g.shut, g.seed = {}, 1000
        camp = Campaign(g, "/tmp")
        doors = lambda to: [d.ptr for d in camp.w.rooms[g.room].doors if d.dest == int(to, 16)]
        row = dict(a=a, b=b, c=c, there=False, found=False, seconds=0.0, hurt=0, frames=0)
        if g.goto_door(doors(b)[0], seconds=10, weapons=camp.weapons()).found and g.room == int(b, 16):
            if pictures:
                g.png(f"{pictures}/{b}.png")
            t, hp, n = time.time(), g.hp, len(g.inputs)
            r = g.goto_door(doors(c)[0], seconds=seconds, tries=3, weapons=camp.weapons())
            row.update(there=True, found=bool(r.found), seconds=round(time.time() - t, 2), hurt=hp - g.hp, frames=len(g.inputs) - n)
        yield row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("log")
    ap.add_argument("rom")
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--only", help="file with the names of the rooms to measure")
    ap.add_argument("--seconds", type=float, default=8)
    ap.add_argument("--pictures")
    a = ap.parse_args()
    os.environ["SM_ROM"] = a.rom
    k, n = map(int, a.part.split("/"))
    cases = crossings(a.run, a.log)
    if a.only:
        only = set(open(a.only).read().split())
        cases = [c for c in cases if c[2] in only]
    for row in measure(cases[k::n], a.seconds, a.pictures):
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
