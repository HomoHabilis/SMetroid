"""Grades a hack: python3 grader/grade.py HACK.sfc --original ORIGINAL.sfc [--moves hang] [--json OUT]

Hard checks (each passes or fails), then graphics as a place among the original game's rooms, enemies and
pictures of Samus: 50 is the middle of the original, 10 is worse than nine out of ten of them."""
import argparse
import json
import multiprocessing as mp
import os
import pickle
import tempfile

import graphics
import live
import pictures
import route
import verdicts
BIG = 2000                                              # pixels of an enemy that has forms to shade


def measure(path, only=None):
    """Graphics of all rooms and enemies of a ROM."""
    art = pictures.Art(path)
    rooms, enemies = {}, {}
    for ptr, room in art.rooms().items():
        if only and ptr not in only:
            continue
        state = room.states[-1]
        try:
            m = graphics.surfaces(art, room, state)
        except (IndexError, ValueError):
            continue
        if m:
            rooms[ptr] = m
        for h in art.enemy_set(state):
            if h not in enemies:
                try:
                    sheet, pal, size, health = art.enemy(h)
                    m = graphics.sheet(sheet, pal)
                except (IndexError, ValueError):
                    continue
                if m:
                    enemies[h] = m | dict(size=size)
    return rooms, enemies


def reference(original):
    cache = os.path.join(tempfile.gettempdir(), f"grader_{os.path.getsize(original)}_{int(os.path.getmtime(original))}.pkl")
    if not os.path.exists(cache):
        r = measure(original)
        with open(cache, "wb") as f:
            pickle.dump(r, f)
    with open(cache, "rb") as f:
        return pickle.load(f)


def in_room(job):
    """What has to be played in one room."""
    path, ptr, first, jump, moves = job
    art = pictures.Art(path)
    rooms = art.rooms()
    room, state = rooms[ptr], rooms[ptr].states[-1]
    with tempfile.NamedTemporaryFile(suffix=".sfc") as f:
        f.write(open(path, "rb").read() if ptr == first else live.start_in(open(path, "rb").read(), art, rooms, ptr, first))
        f.flush()
        play = live.Live(f.name)
    play.boot()
    out = {}
    if ptr == first:
        out["mirrored"] = live.mirrored(play)
        out["samus"] = graphics.samus(live.frames_of_samus(play))
        play.e.unfreeze(play.home)
        x, y = play.pos()
        out["start"] = [(x // 16, (y + live.FULL - 1) // 16)]
    grid = route.Grid(art, room, state)
    out["garbled"] = live.garbled(play, art, state)
    floor = [(x, y) for y in range(3, grid.deep) for x in range(2, grid.w - 2) if grid.ground(x, y)
             and not grid.slope[y, x] and all(grid.free(x, y - k) for k in range(3))]
    play.settle(floor)
    out["hanging"] = live.hanging(play, art, room, state)
    play.e.unfreeze(play.home)
    out["random"] = [live.random_play(play, s) for s in range(4)]
    return ptr, out


def grade(path, original, moves=("hang",), only=None, judged=()):
    limit = {m: v for m, (v, _) in verdicts.limits(judged).items()}
    art = pictures.Art(path)
    old = pictures.Art(original).rooms()
    rooms = {p: r for p, r in art.rooms().items() if (p in only if only else p not in old)}
    first = next(p for p in art.start_rooms() if p in rooms)
    ref_rooms, ref_enemies = reference(original)
    with mp.Pool(min(4, len(rooms))) as pool:
        played = dict(pool.map(in_room, [(path, p, first, 5, moves) for p in rooms]))
    faults = []

    for name, (apart, right, left) in played[first]["mirrored"].items():
        if apart > 4:
            faults.append(("moves", f"'{name}' differs by {apart} pixels between right ({right}) and left ({left})"))
    for p, r in played.items():
        blocks, tiles = r["garbled"]
        if blocks or tiles:
            faults.append(("garbled", f"room {p:04X}: {blocks} blocks and {tiles} tiles are not what the ROM says"))
        for h, x, y, gap in r["hanging"]:
            if gap > limit["gap"]:
                faults.append(("detached", f"room {p:04X}: enemy {h:04X} at {x}, {y} stays in place {gap:.0f} pixels away from any surface"))
        lag, stuck = sum(x for x, _ in r["random"]), sum(s for _, s in r["random"])
        if lag > 4:
            faults.append(("slow", f"room {p:04X}: {lag} frames lost in random play"))
        if stuck:
            faults.append(("stuck", f"room {p:04X}: random play got stuck {stuck} times out of {len(r['random'])}"))
        size = sum(art.enemy(h)[2] for h in art.enemy_set(rooms[p].states[-1]))
        if size > 0x2000:
            faults.append(("garbled", f"room {p:04X}: pictures of enemies take {size} bytes, 8192 fit"))

    begin = played[first]["start"]
    got, seen = route.explore(art, rooms, first, begin, 5, moves)
    extra = {m: route.explore(art, rooms, first, begin, 5, (*moves, m))[0] for m in ("walljump", "spider")}
    for k, ok in got.items():
        if not ok:
            ways = [m for m in extra if extra[m][k]]
            faults.append(("route", f"room {k[0]:04X}: {k[1]} at {k[2]}, {k[3]} " + (
                f"only with {' or '.join(ways)}, which nothing before it gives or teaches" if ways else "cannot be reached")))
    for p in set(rooms) - seen:
        faults.append(("route", f"room {p:04X} cannot be reached"))

    looks = {}
    mine_rooms, mine_enemies = measure(path, set(rooms))
    for p, m in mine_rooms.items():
        looks[f"room {p:04X}"] = q = {k: round(graphics.percentile(m[k], [r[k] for r in ref_rooms.values()])) for k in m if k != "pixels"}
        if q["detail"] < limit["detail"]:
            faults.append(("graphics", f"room {p:04X}: surfaces plainer than in {100 - q['detail']}% of the original's rooms"))
    big = [r for r in ref_enemies.values() if r["pixels"] > BIG]
    for h, m in mine_enemies.items():
        looks[f"enemy {h:04X}"] = q = {
            "tones": round(graphics.percentile(m["colours"], [r["colours"] for r in ref_enemies.values()])),
            "size": round(graphics.percentile(m["pixels"], [r["pixels"] for r in ref_enemies.values()]))}
        if q["tones"] < limit["tones"]:
            faults.append(("graphics", f"enemy {h:04X}: fewer shades than {100 - q['tones']}% of the original's enemies"))
        if m["pixels"] > BIG:
            q["shadow"] = round(graphics.percentile(m["dark"], [r["dark"] for r in big]))
            if q["shadow"] < limit["shadow"]:
                faults.append(("graphics", f"enemy {h:04X}: less of it in shadow than {100 - q['shadow']}% of the original's large enemies, looks flat"))
    for p, r in played.items():
        for h in sorted({h for h, *_ in r["hanging"]}):         # what grows on a wall should have its colours
            looks[f"enemy {h:04X}"]["apart"] = far = graphics.apart(art, rooms[p], rooms[p].states[-1], h)
            if far > limit["apart"]:
                faults.append(("graphics", f"room {p:04X}: colours of enemy {h:04X} on the wall are {far:.0f} away from those of the wall, {limit['apart']:.0f} is the limit"))
    s = played[first]["samus"]
    if s:
        looks["samus"] = s
        times = s["clash"] / s["usual_clash"]
        if times > limit["clash"]:
            faults.append(("graphics", f"Samus: colours of the new pictures are {times:.0f} times further from the rest than the game's own poses are"))
        if s["pictures"] < s["usual_pictures"] / 2:
            faults.append(("graphics", f"Samus: the new move has {s['pictures']} pictures, the game's richest pose {s['usual_pictures']}"))
    return dict(faults=faults, looks=looks)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("hack")
    a.add_argument("--original", required=True)
    a.add_argument("--moves", nargs="*", default=["hang"], help="moves of the hack that need no item: hang, spider, walljump")
    a.add_argument("--rooms", nargs="*", type=lambda v: int(v, 16), help="grade these rooms only (default: rooms that are not in the original)")
    a.add_argument("--verdicts", help="what a person said about earlier versions (verdicts.py), to learn the limits from")
    a.add_argument("--json")
    o = a.parse_args()
    r = grade(o.hack, o.original, tuple(o.moves), o.rooms, verdicts.load(o.verdicts))
    for kind, text in r["faults"]:
        print(f"{kind:9} {text}")
    print(f"{len(r['faults'])} faults")
    for k, v in r["looks"].items():
        print(k, {i: round(x, 3) for i, x in v.items()})
    if o.json:
        with open(o.json, "w") as f:
            json.dump(r, f, indent=1)
