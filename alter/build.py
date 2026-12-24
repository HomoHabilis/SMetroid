"""Make an altered version of the original game, to see how the solver does in rooms nobody tuned it on.

python3 -m alter.build ORIGINAL.sfc ALTERED.sfc --seed 1 [--density 1.0]

Three kinds of change, all drawn from the seed:
- terrain: steps, pits, ledges and hanging rocks are added to ordinary rooms and small floating ledges taken away.
  A change stays only if, by the planner's own model of what Samus can jump, every way through the room and to its
  items that was open with some set of items still is and has not become much harder;
- ammunition and energy tanks change places among themselves;
- a few larger items change places in pairs that cannot shut Samus in.
Bosses, the first and the last area, one-screen rooms and rooms with speed blocks (they need their run-up) keep
their terrain. The altered ROM holds the original's data: never commit it.
"""
import argparse
import os
import random
import re

import numpy as np

from .lz import compress

AIR, SOLID = 0, 8
ESCAPE = 0xB8AC  # the object that makes the lava rise once the Speed Booster is taken
SHUTTER = 0xD51F  # an enemy that drops as soon as Samus comes near
GATES = range(0xC826, 0xC840)
KINDS = ("step",) * 4 + ("rock",) * 3 + ("pit",) * 3 + ("ledge", "gone")  # ledges find a place almost anywhere
KITS = (0x0004, 0x1004, 0x1105, 0x3105, 0x7325)  # morph; bombs; high jump and Varia; speed; all but screw attack
PAIRS = (("varia", "hijump"), ("ice", "wave"), ("spazer", "plasma"))
FIXED = {28, 34, 14}  # the first missiles and super missiles: the way out of the start needs them


class Terrain:
    """The blocks of one room layout: words (graphics and type) and block parameters."""

    def __init__(self, raw, room):
        n = room.w * room.h * 256
        self.raw, self.n, self.w, self.h = raw, n, room.w * 16, room.h * 16
        self.at = 2 + (raw[0] | raw[1] << 8)
        self.words = np.frombuffer(raw[2:2 + 2 * n], "<u2").reshape(self.h, self.w).copy()
        self.params = np.frombuffer(raw[self.at:self.at + n], np.uint8).reshape(self.h, self.w).copy()

    @property
    def types(self):
        return self.words >> 12

    def bytes(self):
        out = bytearray(self.raw)
        out[2:2 + 2 * self.n] = self.words.astype("<u2").tobytes()
        out[self.at:self.at + self.n] = self.params.tobytes()
        return bytes(out)


class Checker:
    """Costs of all ways through a room, for several sets of items."""

    def __init__(self, world, room, states):
        self.w, self.room = world, room
        width = room.w * 16
        self.starts = []
        for r in world.rooms.values():
            for d in r.doors:
                if d.dest == room.ptr:
                    self.starts.append([int(t) for t in world.entry_tiles(d)])
        self.starts = [list(s) for s in sorted({tuple(s) for s in self.starts if s})]
        self.goals = [[int(t) for t in world.exit_tiles(room, i)] for i, d in enumerate(room.doors) if d.dest]
        self.goals += [[p.y * width + p.x] for s in states for p in world.rom.plms(s) if is_item(world, p.id)]
        self.goals = [g for g in self.goals if g]

    def costs(self, t):
        ty, bt, out = t.words.astype("<u2").tobytes(), t.params.tobytes(), np.empty(t.n, np.uint16)
        a, b, res = np.frombuffer(ty, np.uint8), np.frombuffer(bt, np.uint8), []
        for kit in KITS:
            for s in self.starts + self.goals:  # from the items one has to get back
                at = np.asarray(s, np.int32)
                self.w.g.lib.flood_static(t.w, t.h, a.ctypes.data, b.ctypes.data, kit, 5, 5 * (kit > 4), at.ctypes.data, at.size, 1, out.ctypes.data)
                res += [int(out[g].min()) for g in self.goals]
        return np.array(res)


def is_item(world, plm):
    return 0 <= plm - world.item_base < 63 * 4 and (plm - world.item_base) % 4 == 0


def chased(world, room, states):
    """Whether lava or acid rises or shutters come down in the room. The way through is then a race, and Checker
    knows nothing about time."""
    for s in states:
        if any(p.id == ESCAPE for p in world.rom.plms(s)):
            return True
        a = s.enemies
        while a >= 0x8000 and world.rom.u16(0xA1, a) != 0xFFFF:
            if world.rom.u16(0xA1, a) == SHUTTER:
                return True
            a += 16
        fx = s.fx
        while fx and world.rom.u16(0x83, fx) != 0xFFFF:
            at, to, speed = (world.rom.u16(0x83, fx + k) for k in (2, 4, 6))
            if world.rom.u8(0x83, fx + 9) in (2, 4) and speed >= 0x8000 and to < min(at, room.h * 256):
                return True
            if not world.rom.u16(0x83, fx):
                break
            fx += 16
    return False


def protected(world, room, states, t):
    """Tiles to leave alone: near doors, special blocks, machinery and where enemies start."""
    keep = np.zeros((t.h, t.w), bool)

    def around(y, x, r):
        keep[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1] = True

    for y, x in zip(*np.nonzero(~np.isin(t.types, (AIR, SOLID, 1)))):
        around(y, x, 4 if t.types[y, x] == 9 else 1)
    for s in states:
        for p in world.rom.plms(s):
            around(p.y, p.x, 3)
            if p.id in GATES:  # it hangs four blocks down; nothing may lead around it
                around(p.y + 5, p.x, 3)
        a = s.enemies
        while a >= 0x8000 and world.rom.u16(0xA1, a) != 0xFFFF:
            around(world.rom.u16(0xA1, a + 4) >> 4, world.rom.u16(0xA1, a + 2) >> 4, 3)
            a += 16
    for s in Checker(world, room, states).starts:
        for i in s:
            around(i // t.w, i % t.w, 5)
    keep[:2], keep[-2:], keep[:, :2], keep[:, -2:] = True, True, True, True
    return keep


def looks(t):
    """The commonest graphics of a block with air above, of one without, and of air."""
    top, inner = t.types == SOLID, t.types == SOLID
    up = np.roll(t.types, 1, 0)
    pick = lambda m, other: int(np.bincount(t.words[m]).argmax()) if m.any() else other
    any_solid = pick(top, 0x8000)
    return pick(top & (up == AIR), any_solid), pick(inner & (up == SOLID), any_solid), pick((t.types == AIR) & (t.params == 0), 0)


def change(t, keep, rng, kind, surface, inner, air):
    """One random change in place, or None if the spot drawn does not suit it."""
    y, x = rng.randrange(3, t.h - 3), rng.randrange(3, t.w - 3)
    ty = t.types
    width, height = rng.randint(1, 4), rng.randint(1, 2)

    def free(y0, y1, x0, x1, what):
        return (0 <= y0 and y1 <= t.h and 0 <= x0 and x1 <= t.w and (ty[y0:y1, x0:x1] == what).all() and
                not (what == AIR and t.params[y0:y1, x0:x1].any()))

    def put(y0, y1, x0, x1, solid):
        if keep[y0:y1, x0:x1].any():
            return None
        t.words[y0:y1, x0:x1], t.params[y0:y1, x0:x1] = inner if solid else air, 0
        if solid:
            t.words[y0, x0:x1] = surface
        return kind, x0, y0, x1 - x0, y1 - y0

    if kind == "step" and free(y, y + 1, x, x + width, SOLID) and free(y - height - 4, y, x - 1, x + width + 1, AIR):
        return put(y - height, y, x, x + width, True)
    if kind == "ledge" and free(y - 4, y + 5, x - 2, x + width + 3, AIR):
        return put(y, y + 1, x, x + width + 1, True)
    if kind == "rock" and free(y, y + 1, x, x + width, SOLID) and free(y + 1, y + height + 5, x - 1, x + width + 1, AIR):
        return put(y + 1, y + 1 + height, x, x + width, True)
    if kind == "pit" and free(y, y + height + 2, x - 1, x + width + 2, SOLID) and free(y - 4, y, x - 1, x + width + 2, AIR):
        return put(y, y + height, x, x + width + 1, False)
    if kind == "gone" and ty[y, x] == SOLID:
        blob, todo = {(y, x)}, [(y, x)]
        while todo and len(blob) <= 12:
            v, u = todo.pop()
            for b, a in ((v - 1, u), (v + 1, u), (v, u - 1), (v, u + 1)):
                if not (0 <= b < t.h and 0 <= a < t.w) or ty[b, a] not in (AIR, SOLID):
                    return None  # it hangs on something else
                if ty[b, a] == SOLID and (b, a) not in blob:
                    blob.add((b, a))
                    todo.append((b, a))
        ys, xs = [b[0] for b in blob], [b[1] for b in blob]
        if len(blob) <= 12 and not any(keep[b] for b in blob):
            for b in blob:
                t.words[b], t.params[b] = air, 0
            return kind, min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
    return None


class Space:
    """Stretches of unused bytes at the end of banks."""

    def __init__(self, rom, banks=(0xB8, 0xCE, 0xDE, 0xDF)):
        self.free = []
        for bank in banks:
            lo = (bank & 0x7F) << 15
            m = re.search(rb"\xff+$", bytes(rom[lo:lo + 0x8000]))
            if m:
                self.free.append([lo + m.start() + 16, lo + 0x7FF0])

    def take(self, n):
        for f in self.free:
            if f[1] - f[0] >= n:
                f[0] += n
                return f[0] - n
        return None


def terrain(rom, world, rng, density):
    space, made = Space(rom), {}
    layouts = {}
    for r in world.rooms.values():
        for s in r.states:
            layouts.setdefault(s.level, {}).setdefault(r.ptr, []).append(s)
    for level, users in sorted(layouts.items()):
        rooms = [world.rooms[p] for p in users]
        room = rooms[0]
        if len(rooms) > 1 or room.w * room.h < 2 or room.area >= 5 or world.boss(room) or world.statues(room.ptr):
            continue
        at, size = world.rom.off(level >> 16, level & 0xFFFF), packed_size(rom, world.rom.off(level >> 16, level & 0xFFFF))
        t = Terrain(world_decompress(rom, at), room)
        if ((t.types == 0xB) & np.isin(t.params, (0xE, 0xF))).any():
            continue
        states = users[room.ptr]
        keep, check, art = protected(world, room, states, t), Checker(world, room, states), looks(t)
        base, done, kind = check.costs(t), [], None
        for i in range(int(600 * room.w * room.h)):
            if i % 60 == 0 or kind is None:  # some kinds find a place far more easily than others
                kind = rng.choice(KINDS)
            if len(done) >= max(1, round(density * 1.5 * room.w * room.h)):
                break
            words, params = t.words.copy(), t.params.copy()
            c = change(t, keep, rng, kind, *art)
            if c is None:
                continue
            new = check.costs(t)
            if ((base < 59000) & (new > 1.25 * base + 25)).any():
                t.words, t.params = words, params
                continue
            done.append(c)
            _, x, y, wide, high = c
            keep[y - 1:y + high + 1, x - 1:x + wide + 1], kind = True, None  # not to be undone by the next one
        if not done or any(chased(world, r, states) for r in rooms):
            continue
        packed = compress(t.bytes())
        to = at if len(packed) <= size else space.take(len(packed))
        if to is None:
            print(f"room {room.ptr:04X}: no space left, unchanged")
            continue
        rom[to:to + len(packed)] = packed
        for s in states:
            o = world.rom.off(0x8F, s.ptr)
            rom[o:o + 3] = bytes((to & 0xFF, to >> 8 & 0x7F | 0x80, to >> 15 | 0x80))
        made[room.ptr] = done
    return made


def world_decompress(rom, at):
    from smsolver.world import decompress
    return decompress(rom, at)


def packed_size(d, o):
    """How many bytes the packed data at o takes."""
    start = o
    while d[o] != 0xFF:
        c, n = d[o] >> 5, (d[o] & 31) + 1
        if c == 7:
            c, n = d[o] >> 2 & 7, ((d[o] & 3) << 8 | d[o + 1]) + 1
            o += 1
        o += 1 + (n if c == 0 else 2 if c in (2, 4, 5) else 1)
    return o + 1 - start


def items(rom, world, rng):
    """Shuffle the items. Returns {id: (kind before, kind now)}."""
    from smsolver.world import ITEMS
    now = {k: v["kind"] for k, v in world.items.items()}
    small = [k for k in sorted(now) if now[k] in ("missile", "super", "pb", "energy") and k not in FIXED
             and world.rooms[world.items[k]["room"]].area < 5]
    first_pb = min((k for k in small if now[k] == "pb" and world.items[k]["room"] == 0xA3AE), default=None)
    small = [k for k in small if k != first_pb]  # power bombs open much of the game
    kinds = [now[k] for k in small]
    rng.shuffle(kinds)
    new = {**now, **dict(zip(small, kinds))}
    where = {v: k for k, v in now.items() if v != "reserve"}
    for a, b in PAIRS:
        new[where[a]], new[where[b]] = b, a
    for r in world.rooms.values():
        for s in r.states:
            a = s.plms
            while a >= 0x8000 and world.rom.u16(0x8F, a):
                k, o = world.rom.u16(0x8F, a + 4) & 0xFF, world.rom.off(0x8F, a)
                if is_item(world, world.rom.u16(0x8F, a)) and new[k] != now[k]:
                    form = (world.rom.u16(0x8F, a) - world.item_base) // 84
                    rom[o:o + 2] = (world.item_base + 84 * form + 4 * ITEMS.index(new[k])).to_bytes(2, "little")
                a += 6
    return {k: (now[k], new[k]) for k in now if now[k] != new[k]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("original")
    ap.add_argument("altered")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--density", type=float, default=1.0, help="1: three changes in two screens")
    ap.add_argument("--no-items", action="store_true")
    a = ap.parse_args()
    os.environ["SM_ROM"] = a.original
    from smsolver.game import Game
    from smsolver.world import World
    game = Game(arena_mb=10, max_nodes=1000)
    world, rom, rng = World(game), bytearray(open(a.original, "rb").read()), random.Random(a.seed)
    made = terrain(rom, world, rng, a.density)
    moved = {} if a.no_items else items(rom, world, rng)
    rom[0x7FDC:0x7FE0] = b"\xff\xff\0\0"
    total = sum(rom) & 0xFFFF
    rom[0x7FDC:0x7FE0] = (total ^ 0xFFFF).to_bytes(2, "little") + total.to_bytes(2, "little")
    open(a.altered, "wb").write(rom)
    for ptr, done in made.items():
        print(f"room {ptr:04X}:", ", ".join(f"{k} {w}x{h} at {x},{y}" for k, x, y, w, h in done))
    for k, (old, new) in moved.items():
        print(f"item {k} in {world.items[k]['room']:04X}: {old} -> {new}")
    print(len(made), "rooms and", len(moved), "items changed,", sum(map(len, made.values())), "changes of terrain")


if __name__ == "__main__":
    main()
