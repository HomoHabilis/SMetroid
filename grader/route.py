"""Can a player get everywhere without special skill? A rough model of Samus on the block grid:
it knows how high she jumps, and optional moves: hang (from ledges), spider (ball on walls), walljump."""
import collections

from graphics import SOLID

ASIDE = 5                                               # blocks she crosses on the way up
NAMES = ["energy tank", "missiles", "supers", "power bombs", "bombs", "charge", "ice", "high jump", "speed booster", "wave",
         "spazer", "spring ball", "varia", "gravity", "x-ray", "plasma", "grapple", "space jump", "screw", "morph ball", "reserve"]


class Grid:
    def __init__(self, art, room, state):
        _, types, bts = art.level(room, state)
        self.h, self.w = types.shape
        solid = SOLID[types]
        self.slope = types == 1
        self.solid = solid & ~self.slope
        for t in (11, 12, 15):                          # gives way to a shot, a step or a bomb
            self.solid &= types != t
        self.holds = {(int(x), int(y)) for y, x in zip(*((types == 0) & (bts == 0x7E)).nonzero())}      # see sr388/asm/hang.s
        self.door = {}
        for y, x in zip(*(types == 9).nonzero()):
            self.door.setdefault(int(bts[y, x]) & 0x7F, []).append((int(x), int(y)))
        self.deep = self.h
        if state.fx >= 0x8000 and art.rom.u8(0x83, state.fx + 9) in (2, 4):
            self.deep = min(self.h, art.rom.u16(0x83, state.fx + 2) // 16)
        self.items = [(NAMES[k // 4 % 21], p.x, p.y) for p in art.rom.plms(state) if 0 <= (k := p.id - 0xEED7) < 252 and k % 4 == 0]

    def free(self, x, y):
        return 0 <= x < self.w and (y < 0 or y < self.h and not self.solid[y, x])

    def ground(self, x, y):
        return y + 1 < self.h and bool(self.solid[y + 1, x] or self.slope[y + 1, x] or self.slope[y, x])


def reach(g, start, jump, moves=()):
    """All tiles her feet can get to. start: tiles, jump: blocks she can rise."""
    tall = lambda x, y: g.free(x, y) and g.free(x, y - 1) and g.free(x, y - 2)
    todo, seen = collections.deque(), set()

    def push(x, y, rise, ball):                         # rise: blocks still to go up * 8 + blocks still to go aside
        if (x, y, rise, ball) not in seen and 0 <= x < g.w and 0 <= y < g.deep and (g.free(x, y) if ball else tall(x, y)):
            seen.add((x, y, rise, ball))
            todo.append((x, y, rise, ball))
    for x, y in start:
        push(x, y, 0, False), push(x, y, 0, True)
    while todo:
        x, y, rise, ball = todo.popleft()
        if g.ground(x, y):
            push(x, y, 0, not ball)
            for d in (-1, 1):
                for up in (0, -1, 1):
                    if up == 0 or g.slope[y, x] or 0 <= x + d < g.w and y + up < g.h and g.slope[y + up, x + d]:
                        push(x + d, y + up, 0, ball)
            if not ball:
                push(x, y, 8 * jump + ASIDE, False)
        if rise >= 8 and not ball:
            push(x, y - 1, rise - 8, False)
        if rise % 8 and not ball:
            push(x - 1, y, rise - 1, False), push(x + 1, y, rise - 1, False)
        if not g.ground(x, y):
            push(x, y + 1, 0, ball)
            for d in (-1, 1):
                if g.free(x + d, y):
                    push(x + d, y + 1, 0, ball)
        if not ball:
            for d in (-1, 1):
                if "hang" in moves and not g.ground(x, y) and 0 <= x + d < g.w and not g.free(x + d, y - 2) and tall(x + d, y - 3):
                    push(x + d, y - 3, 0, False)
                if "hang" in moves and not g.ground(x, y) and (x + d, y - 2) in g.holds:      # a handhold: from there she jumps anew
                    push(x, y, 8 * jump + ASIDE, False)
                if "walljump" in moves and not g.free(x + d, y) and not g.ground(x, y):
                    push(x, y, 8 + ASIDE, False)
        if ball and "spider" in moves:
            near = lambda a, b: any(not g.free(a + i, b + j) or 0 <= b + j < g.h and 0 <= a + i < g.w and g.slope[b + j, a + i]
                                    for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j)
            if near(x, y):
                for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if g.free(x + i, y + j) and near(x + i, y + j):
                        push(x + i, y + j, 0, True)
    return {(x, y) for x, y, *_ in seen}


def explore(art, rooms, first, start, jump, moves):
    """Goes through the doors and picks up items. Returns item -> True or False, and the rooms seen."""
    entries, got, moves = {first: set(start)}, {}, set(moves)
    while True:
        before = len(got), sum(map(len, entries.values())), len(moves)
        for ptr in list(entries):
            room = rooms[ptr]
            g = Grid(art, room, room.states[-1])
            tiles = reach(g, entries[ptr], jump, moves)
            near = lambda x, y: any((x + i, y + j) in tiles for i in (-1, 0, 1) for j in range(0, 3))
            for name, x, y in g.items:
                if near(x, y):
                    got[ptr, name, x, y] = True
                    if name == "spring ball":           # the hack's Spider Ball
                        moves.add("spider")
            for k, spots in g.door.items():
                if k >= len(room.doors) or not any(near(x, y) for x, y in spots) or room.doors[k].dest not in rooms:
                    continue
                dest = room.doors[k].dest
                there = Grid(art, rooms[dest], rooms[dest].states[-1])
                back = [s for j, d in enumerate(rooms[dest].doors) if d.dest == ptr for s in there.door.get(j, [])]
                inside = {(x + i, y) for x, y in back for i in (-2, -1, 1, 2)}
                entries.setdefault(dest, set()).update(inside)
        if before == (len(got), sum(map(len, entries.values())), len(moves)):
            break
    for ptr in rooms:
        for it in Grid(art, rooms[ptr], rooms[ptr].states[-1]).items:
            got.setdefault((ptr, *it), False)
    return got, set(entries)
