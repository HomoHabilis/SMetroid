"""Proves that the game in world.py can always be finished: python3 check.py

Walks every order in which powers can be found, with and without the shortcuts, and looks for a state from which the
ending can no longer be reached. Then tells how open the game is, what is seen before its power is found, and how far
each step of the main road goes back through known rooms.
"""
import heapq
import re
import sys

import world as w

BITS = {n: 1 << i for i, n in enumerate(list(w.POWERS) + list(w.CHANGES) + [f[0] for f in w.FIGHTS])}
NAMES = {**w.POWERS, **{f[0]: f"{f[0]} beaten" for f in w.FIGHTS}}


def need(text):
    """A test of a set of bits."""
    if text == "":
        return lambda s: True
    names = set(re.findall(r"\w+", text))
    if names - BITS.keys():
        raise SystemExit(f"unknown in {text!r}: {names - BITS.keys()}")
    code = compile(re.sub(r"(\w+)", lambda m: f"bool(s & {BITS[m[1]]})", text), text, "eval")
    return lambda s: eval(code, {"s": s, "bool": bool})


def graph(skips, trick=None):
    """trick: the number of a way that is open without its need, both ways."""
    out = {p: [] for p in w.PLACES}
    for i, (a, b, go, back, _) in enumerate(w.WAYS):
        out[a].append((b, need("" if i == trick else go)))
        if back is not None or i == trick:
            out[b].append((a, need("" if i == trick else back)))
    for a, b, go, _ in w.SKIPS if skips else ():
        out[a].append((b, need(go)))
    return out


GAINS = {p: [] for p in w.PLACES}
for name, place, text, _ in w.FINDS:
    GAINS[place].append((BITS[name], need(text)))
for name, place, text, change in w.FIGHTS:
    GAINS[place].append((BITS[name] | (BITS[change] if change else 0), need(text)))


def explore(skips, trick=None):
    """All states (place, what Samus has) and how they follow from each other."""
    ways, start = graph(skips, trick), (w.START, 0)
    after, todo = {}, [start]
    while todo:
        n = todo.pop()
        if n in after:
            continue
        place, s = n
        after[n] = [(b, s) for b, ok in ways[place] if ok(s)] + [(place, s | g) for g, ok in GAINS[place] if s & g != g and ok(s)]
        todo += after[n]
    return after


def dead_ends(after):
    before = {n: [] for n in after}
    for n, to in after.items():
        for m in to:
            before[m].append(n)
    good = {n for n in after if n[0] == w.END and n[1] & BITS["queen"]}
    todo = list(good)
    while todo:
        for m in before[todo.pop()]:
            if m not in good:
                good.add(m)
                todo.append(m)
    return [n for n in after if n not in good], len(good)


def names(s):
    return [n for n, b in BITS.items() if s & b]


def reach(ways, place, s):
    """Rooms walked to every place that can be reached."""
    dist, todo = {place: 0}, [(0, place)]
    while todo:
        d, p = heapq.heappop(todo)
        if d > dist[p]:
            continue
        for b, ok in ways[p]:
            if ok(s) and d + w.PLACES[b][2] < dist.get(b, 999):
                dist[b] = d + w.PLACES[b][2]
                heapq.heappush(todo, (dist[b], b))
    return dist


def road():
    """The main road: always to the nearest thing that is new. Gives (thing, place, rooms walked, of them known, open choices)."""
    ways, place, s, seen, out = graph(False), w.START, 0, {w.START}, []
    things = [(BITS[f[0]] | (BITS[f[3]] if f[3] else 0), f[0], f[1], need(f[2])) for f in w.FIGHTS] + \
             [(BITS[f[0]], f[0], f[1], need(f[2])) for f in w.FINDS]
    while not s & BITS["queen"]:
        dist = reach(ways, place, s)
        can = [(dist[p], n, p, g) for g, n, p, ok in things if s & g != g and p in dist and ok(s)]
        if not can:
            raise SystemExit(f"stuck with {names(s)}")
        d, n, p, g = min(can)
        known = reach_path(ways, place, s, p, seen)
        new = {q for q in dist if q == p or q in seen}
        out.append((n, p, d, known, [c[1] for c in can], s))
        seen |= new | set(path(ways, place, s, p))
        place, s = p, s | g
    return out


def path(ways, a, s, b):
    dist = reach(ways, a, s)
    out = [b]
    while out[-1] != a:
        q = out[-1]
        out.append(next(p for p in dist if any(x == q and ok(s) for x, ok in ways[p]) and dist[p] + w.PLACES[q][2] == dist[q]))
    return out[::-1]


def reach_path(ways, a, s, b, seen):
    return sum(w.PLACES[p][2] for p in path(ways, a, s, b)[1:] if p in seen)


def first_seen(steps):
    """For every lock: whether the player can stand before it without its power, on the main road."""
    out = []
    for a, b, go, _, sight in w.WAYS:
        if not go or not sight:
            continue
        ok, visited, at = need(go), {w.START}, None
        for i, (n, p, *_, s) in enumerate(steps):
            visited |= set(reach(graph(False), w.START if i == 0 else steps[i - 1][1], s))
            if a in visited and not ok(s) and at is None:
                at = i
        out.append((sight, go, at is not None))
    return out


def main():
    bad = False
    for skips in (False, True):
        after = explore(skips)
        dead, good = dead_ends(after)
        bad |= bool(dead)
        print(f"{'with' if skips else 'without'} shortcuts: {len(after)} states, {good} lead to the ending, {len(dead)} dead ends")
        for p, s in dead[:5]:
            print("   stuck in", p, "with", names(s))
        if not skips:
            missing = [n for n in w.PLACES if n not in {p for p, _ in after}]
            bad |= bool(missing)
            print("places never reached:", missing or "none")
            all_of = max((s for _, s in after), key=lambda s: bin(s).count("1"))
            left = [n for n in BITS if not all_of & BITS[n]]
            bad |= bool(left)
            print("never found:", left or "none")
            # what is really needed: is there an ending without it?
            for n in w.POWERS:
                free = any(p == w.END and s & BITS["queen"] and not s & BITS[n] for p, s in after)
                if free != (n in w.OPTIONAL):
                    bad = True
                    print("  ", n, "can be left out" if free else "is needed", "- world.py says otherwise")
    tricks = 0
    print("\nif a player finds a trick past one lock:")
    for i, (a, b, go, *_) in enumerate(w.WAYS):
        if go:
            dead, _ = dead_ends(explore(False, i))
            tricks += 1
            if dead:
                bad = True
                p, s = min(dead, key=lambda n: bin(n[1]).count("1"))
                print(f"   {a} to {b} without {go}: can be stuck in {p} with", ", ".join(names(s)) or "nothing")
    print(f"   {tricks} locks tried")
    steps = road()
    print("\nmain road: thing, place, rooms walked (of them known), choices open")
    for n, p, d, k, can, _ in steps:
        print(f"  {n:10} {p:10} {d:3} ({k:2})  {', '.join(can)}")
    walk, known = sum(x[2] for x in steps), sum(x[3] for x in steps)
    print(f"   {walk} rooms walked, {known} of them known: {known / walk:.0%}")
    print("\nlocks met before their key:")
    for sight, go, met in first_seen(steps):
        print("  ", "yes" if met else "NO ", go, "-", sight)
    per = {a: sum(p[2] for p in w.PLACES.values() if p[0] == a) + w.UTILITY[a] for a in w.AREAS}
    print("\nrooms:", per, "together", sum(per.values()))
    size = sum(per.values())
    if size < 261:                                      # as many as the original
        bad = True
        print("   too small")
    for a in w.AREAS:
        here = {f[0] for f in w.FIGHTS if w.PLACES[f[1]][0] == a}
        if len(here & w.MINI) != 1 or len(here - w.MINI) != 1:
            bad = True
            print("   ", a, "needs one mini boss and one great boss, has", here)
    sys.exit(bad)


if __name__ == "__main__":
    main()
