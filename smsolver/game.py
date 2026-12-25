"""Super Metroid on top of Emu: RAM meanings, input recording, and room-level searches."""
import re
import ctypes as C
import json
import os
import time

import numpy as np

from .emu import A, B, DOWN, LEFT, RIGHT, START, UP, X, Emu
from .rooms import Rom

ACTS = ["run", "jump", "shoot", "aim", "walljump", "morph", "unmorph", "bomb", "weapon", "idle", "elevator",
        "grapple", "longrun", "rejump", "spark", "fight"]
DEFAULT_ACTS = dict(run=3, jump=4, shoot=2, aim=1, walljump=1, morph=0.5, unmorph=0.4, bomb=1, weapon=0.4, idle=0.4,
                    elevator=0.05, grapple=0.4, longrun=0.5, rejump=0.6, spark=0.1, fight=0.8)
GOAL = dict(door=1, item=2, boss=3, event=4, region=5, state=6, refill=7, kills=8, rise=9, **{"break": 10})


class Params(C.Structure):
    _fields_ = [("goal", C.c_int32), ("goal_arg", C.c_int32), ("rect", C.c_int32 * 4), ("workers", C.c_int32),
                ("max_seconds", C.c_float), ("max_nodes", C.c_int32), ("solutions", C.c_int32),
                ("extra_seconds", C.c_float), ("hurt_seconds", C.c_float), ("seed", C.c_uint64), ("w_hurt", C.c_float), ("w_dist", C.c_float), ("w_visit", C.c_float),
                ("w_damage", C.c_float), ("w_ammo", C.c_float), ("w_frame", C.c_float), ("w_noise", C.c_float),
                ("w_boss", C.c_float), ("w_region", C.c_float), ("w_kill", C.c_float), ("cell_px", C.c_int32), ("fight", C.c_int32), ("weapon_mask", C.c_int32),
                ("act", C.c_float * len(ACTS)), ("enemy_slot", C.c_int32), ("kill", C.c_int32), ("lock_arg", C.c_int32), ("stage", C.c_int32), ("weak", C.c_int32 * 3), ("via", C.c_int32), ("n_via", C.c_int32), ("push", C.c_int32), ("resume", C.c_int32), ("elev", C.c_int32 * 3), ("rush", C.c_int32)]


class Result(C.Structure):
    _fields_ = [("found", C.c_int32), ("nodes", C.c_int32), ("cells", C.c_int32), ("frames_out", C.c_int32),
                ("n_inputs", C.c_int32), ("frames_run", C.c_int64), ("seconds", C.c_float), ("best_h", C.c_float), ("start_h", C.c_float),
                ("best_x", C.c_int32), ("best_y", C.c_int32), ("hp", C.c_int32)]


class Game(Emu):
    def __init__(self, rom=None, arena_mb=7000, max_nodes=600000, **kw):
        super().__init__(rom, **kw)
        self.map = Rom(self.rom.tobytes())
        self.inputs = []  # every frame since power-on
        self.lib.search_run.argtypes = [C.c_void_p, C.c_void_p, C.c_int, C.c_void_p, C.c_int, C.c_void_p]
        self.lib.ledge_path.argtypes = [C.c_int, C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_int]
        self.lib.set_shut.argtypes = self.lib.set_way.argtypes = [C.c_void_p, C.c_int]
        self.lib.set_air.argtypes = [C.c_void_p]
        self.air = {}  # what special air does, once tried
        burnt = re.search(rb"\xad\xc2\x09\xc9(..)\x30\x07\xad\xd0\x0d\xd0", self.rom[0x80000:0x88000].tobytes(), re.S)
        self.spark_end = int.from_bytes(burnt[1], "little") if burnt else 30  # health at which a shinespark ends
        self.lib.search_init.argtypes = [C.c_int64, C.c_int]
        self.max_nodes = max_nodes
        if self.lib.search_init(arena_mb, max_nodes):
            raise RuntimeError("no memory for search arena")
        self.verbose = bool(os.environ.get("SM_VERBOSE"))
        self.seed = 1
        self.locked = 0, []  # room and tiles of the doors in the middle of it that stay closed
        self.shut = {}  # (room, door): tiles that something closed on the way there

    # -- recording ---------------------------------------------------------------------------
    def play(self, buttons=0, n=1):
        self.inputs += [buttons] * n
        self.step(buttons, n)

    def checkpoint(self, path):
        with open(path, "wb") as f:
            np.savez_compressed(f, state=np.frombuffer(self.freeze(), np.uint8), inputs=np.array(self.inputs, np.uint16),
                                wram=self.ram.copy())

    def restore(self, path):
        z = np.load(path)
        self.unfreeze(z["state"].tobytes())
        self.inputs = z["inputs"].tolist()

    AIR = "odd", "up", "down", "left", "right", "heals", "hurts", "kills", "harmless"

    def try_air(self, kinds):
        """Find out what kinds of special air (blocks of type 2, by their second byte) do to Samus, by putting
        them around her in a copy of the present. False if that is not possible now."""
        start, n = self.save(), len(self.inputs)
        self.step(0x80, 12)
        w, h = self.u16(0x7A5), self.u16(0x7A7)
        x, y = min(max(self.x >> 4, 7), w - 8), min(max(self.y >> 4, 4), h - 5)  # away from the edges of the room
        for a, v in (0xAF6, x), (0xB10, x), (0xAFA, y), (0xB14, y):
            self.ram[a:a + 2] = (v * 16 + 8 & 255, v * 16 + 8 >> 8)
        at = [v * w + u for v in range(y - 3, y + 4) for u in range(x - 6, x + 7) if 0 <= u < w and 0 <= v < h]
        for i in at:  # nothing in the way, whatever the room looks like
            self.ram[0x10003 + 2 * i] &= 15
        self.ram[0x9C2:0x9C4] = (max(1, self.u16(0x9C4) - 60) & 255, max(1, self.u16(0x9C4) - 60) >> 8)  # room for more health
        air = self.save()
        ok = len(at) >= 78 and self.gs == 8

        def feel(kind):
            self.load(air)
            if kind is not None:
                for i in at:
                    self.ram[0x10003 + 2 * i] = self.ram[0x10003 + 2 * i] & 15 | 0x20
                    self.ram[0x16402 + i] = kind
            hp, x0, y0 = self.hp, self.x, self.y
            self.step(0, 12)
            y1 = self.y
            self.step(0, 28)
            return self.hp - hp if self.hp < 0x8000 else -hp, self.x - x0, self.y - y0, y1 - y0

        if ok:
            loss, fx, fy, fall = feel(None)
            ok = loss <= 0  # not where the room itself heals her
        if ok:
            table = np.zeros(256, np.uint8)
            for k in kinds:
                hp, dx, dy, soon = feel(k)
                dx, dy, worse = dx - fx, dy - fy, hp - loss
                table[k] = self.AIR.index("kills" if hp < -90 else "hurts" if worse < -30 else "right" if dx > 50 else "left" if dx < -20 else
                                          "up" if dy < -30 else "down" if soon - fall > 12 else "hurts" if worse < 0 else "heals" if hp > 0 else "harmless")
            self.air = {k: self.AIR[table[k]] for k in kinds}
            self.lib.set_air(table.ctypes.data)
        self.load(start)
        assert len(self.inputs) == n
        return ok

    # -- state -------------------------------------------------------------------------------
    gs = property(lambda s: s.u16(0x998))
    room = property(lambda s: s.u16(0x79B))
    x = property(lambda s: s.s16(0xAF6))
    y = property(lambda s: s.s16(0xAFA))
    hp = property(lambda s: s.u16(0x9C2))
    items = property(lambda s: s.u16(0x9A4))
    beams = property(lambda s: s.u16(0x9A8))

    def has_item(self, i):
        return bool(self.u8(0xD870 + (i >> 3)) >> (i & 7) & 1)

    def boss_bits(self, area):
        return self.u8(0xD828 + area)

    def event(self, i):
        return bool(self.u8(0xD820 + (i >> 3)) >> (i & 7) & 1)

    @property
    def countdown(self):
        """Whether the clock of a self-destruction is running."""
        return bool(self.u8(0x943) & 0x7F)

    @property
    def won(self):
        """Whether the ending has begun."""
        return self.gs in (0x26, 0x27)

    def info(self):
        return dict(gs=hex(self.gs), room=hex(self.room), x=self.x, y=self.y, hp=f"{self.hp}/{self.u16(0x9C4)}",
                    mis=f"{self.u16(0x9C6)}/{self.u16(0x9C8)}", sup=f"{self.u16(0x9CA)}/{self.u16(0x9CC)}",
                    pb=f"{self.u16(0x9CE)}/{self.u16(0x9D0)}", items=hex(self.items), beams=hex(self.beams),
                    frame=len(self.inputs))

    def tiles(self):
        w, h = self.u16(0x7A5), self.u16(0x7A7)
        n = w * h
        t = self.ram[0x10002:0x10002 + 2 * n].view(np.uint16).reshape(h, w)
        return t >> 12, self.ram[0x16402:0x16402 + n].reshape(h, w)

    def health(self, slot):
        """What is left of an enemy. A Bang does not lose health but bursts at the ninth hit."""
        hp = self.u16(0xF8C + 64 * slot)
        return 100 * max(1, 10 - self.u16(0x8000 + 64 * slot)) if self.bang(slot) and hp else hp

    def bang(self, slot):
        return self.u16(0xF78 + 64 * slot) in (0xDB3F, 0xDB5F) and self.u16(0x8000 + 64 * slot) < 10  # its other parts count from 10 and 20

    def race(self):
        """Whether there are shutters in this room that close in front of Samus."""
        return any(self.u16(0xF78 + 64 * k) == 0xD51F for k in range(32))

    def runways(self, shortest=16):
        """Long stretches of floor in this room, longest first: (tiles, way to run, [(x, y) of each tile, start
        first], blocks to break first). Blocks that a boosted run breaks by itself do not count.
        Small pits on the way are hopped over: self.pits has the (way, x) where they begin. In a race against
        shutters no time is lost on hops over blocks that carry her as long as they are whole."""
        t, bts = (v.copy() for v in self.tiles())
        h, w = t.shape
        for _ in range(3):  # the other parts of a larger block refer to its first tile
            for y, x in np.argwhere((t == 5) | (t == 0xD)):
                off = int(bts[y, x]) - 256 * (bts[y, x] > 127)
                v, u = (y, x + off) if t[y, x] == 5 else (y + off, x)
                if off and 0 <= v < h and 0 <= u < w:
                    t[y, x], bts[y, x] = t[v, u], bts[v, u]
        boosted = (t == 0xB) & ((bts & 0xF) >= 0xE)
        blocks = (t == 0xC) & (bts < 0x40) | (t == 0xF)
        free = (t <= 7) & (t != 1) | boosted | blocks
        slope = t == 1
        stand = np.zeros((h, w), bool)  # room for Samus with her feet in this tile
        stand[2:-1] = (free | slope)[2:-1] & free[1:-2] & (free | slope)[:-3] & (~free[3:] | slope[2:-1] | blocks[3:] & self.race())
        out, self.pits = [], set()
        clear = free | slope
        for way in (1, -1):
            length = np.zeros((h, w), int)
            follow, hops = np.zeros((h, w), int), {}
            for x in range(w - 2, -1, -1) if way > 0 else range(1, w):
                for y in np.nonzero(stand[:, x])[0]:
                    near = [(length[v, x + way] + 1, v) for v in (y, y - 1, y + 1) if 0 <= v < h and stand[v, x + way]]
                    if not near:
                        for k in range(3, 7):
                            u = x + k * way
                            land = [v for v in (y, y - 1, y + 1) if 0 <= u < w and 0 <= v < h and stand[v, u]]
                            if land and length[land[0], u] > 1 and all(clear[y - 4:y + 1, x + j * way].all() for j in range(k + 1)):
                                hops[y, x] = k, land[0]
                                near = [(length[land[0], u] + k, y)]
                                break
                    length[y, x], follow[y, x] = max(near, key=lambda n: n[0]) if near else (1, y)
            for y, x in zip(*np.nonzero(length >= shortest)):
                if any(0 <= v < h and 0 <= x - way < w and stand[v, x - way] and follow[v, x - way] == y for v in (y - 1, y, y + 1)):
                    continue  # part of a longer one
                path, v, u = [], y, x
                while len(path) < length[y, x]:
                    path.append((int(u), int(v)))
                    if (v, u) in hops:
                        k, to = hops[v, u]
                        self.pits.add((way, int(u)))
                        path += [(int(u + j * way), int(v)) for j in range(1, k)]
                        v, u = to, u + k * way
                    else:
                        v, u = follow[v, u], u + way
                solid = [(u, v - k) for u, v in path for k in range(3) if blocks[v - k, u]]
                out.append((len(path), way, path, solid))
        return sorted(out, key=lambda r: -r[0])

    def shutters(self, x, y, reach=48):
        """Tiles that a solid object next to (x, y) closes, from floor to ceiling: gates that come down when
        Samus gets near are no part of the map."""
        t, out = self.tiles(), set()
        t = t[0]
        for k in range(32):
            at = 0xF78 + 64 * k
            ex, ey, wide = self.s16(at + 2), self.s16(at + 6), self.u16(at + 10)
            if not self.u16(at) or not self.u16(at + 14) & 0x8000 or abs(ex - x) > reach + wide or abs(ey - y) > 100:
                continue
            for u in range(ex - wide >> 4, (ex + wide - 1 >> 4) + 1):
                for way in (-1, 1):
                    v = min(max(y >> 4, 0), t.shape[0] - 1)
                    while 0 <= u < t.shape[1] and 0 <= v < t.shape[0] and t[v, u] in (0, 1):
                        out.add(v * t.shape[1] + u)
                        v += way
        return sorted(out)

    def ledges(self, targets, rise=4):
        """Places to land on the easiest way to the targets, where the next leap is worth stopping for, as
        [(x, y, the way up to there for run_search)], x and y in tiles. None if there is no way."""
        w, tg, out = self.u16(0x7A5), np.asarray(targets, np.int32), np.empty(6000, np.int32)
        foot = (self.y + self.u16(0xB00) - 1 >> 4) * w + (self.x >> 4)
        for at in (foot, foot - w):
            n = self.lib.ledge_path(at, tg.ctypes.data, tg.size, self.items, self.u16(0x9CA), self.u16(0x9CE), out.ctypes.data, out.size)
            if n:
                break
        else:
            return None
        way = [(int(v & 0xFFFF) % w, int(v & 0xFFFF) // w, int(v) >> 16) for v in out[:n]]
        stops, left, kicks, wide = [], way[0], 0, 0  # left: where she last stood
        for i, ((x0, y0, f0), (x, y, f)) in enumerate(zip(way, way[1:])):
            wide = max(wide, abs(x - left[0]))
            kicks += f >> 1
            if f & 1 and not f0 & 1 and (left[1] - y >= rise or wide >= 6 or kicks) and y <= left[1] + 2:
                stops.append((x, y, out[:min(n, i + 4)].copy()))
            if f & 1:
                left, wide, kicks = (x, y), 0, 0
        return stops

    def leap(self, x, y, goal, *a, seconds=20, **kw):
        """A running jump off the ledge Samus stands on, however short it is, towards tile (x, y)."""
        w, me, foot = self.u16(0x7A5), self.x >> 4, self.y + self.u16(0xB00) - 1 >> 4
        way, start, n = 1 if x > me else -1, self.save(), len(self.inputs)
        r = Result()
        for _, _, path, _ in [q for q in self.runways(3) if q[1] == way and any(abs(u - me) < 2 and abs(v - foot) < 2 for u, v in q[2])][:1]:
            u, v = path[0]
            r = self.attempts("region", 1, rect=(16 * u, 16 * v - 40, 16 * u + 24, 16 * v + 16), targets=[v * w + u], seconds=4, tries=1)
            if not r.found:
                self.load(start)
                del self.inputs[n:]
            r = self.long_jump(way, path, goal, *a, seconds=seconds, until=time.time() + 2 * seconds, **kw)
            if self.verbose:
                print("      leap from", path[0], path[-1], describe(r), flush=True)
            if not r.found:
                self.load(start)
                del self.inputs[n:]
        return r

    def by_ledges(self, goal, *a, seconds=20, most=3, **kw):
        """Like attempts(), but go from ledge to ledge the way a person would, one leap at a time."""
        start, n, w = self.save(), len(self.inputs), self.u16(0x7A5)
        tries, step = 0, 0
        r = Result()
        while step < 12:
            way = self.ledges(kw["targets"])
            if not way:
                break
            x, y, lead = way[0]
            r = self.attempts("region", 1, rect=(16 * x - 16, 16 * y - 40, 16 * x + 32, 16 * y + 8), targets=[y * w + x], seconds=seconds, tries=most, way=lead,
                              **{k: v for k, v in kw.items() if k in ("weapons", "w_ammo")})
            if self.verbose:
                print("      ledge", (x, y), "of", [v[:2] for v in way], describe(r), flush=True)
            if not r.found and most > 1 and abs(16 * x - self.x) > 100:  # too wide: take a run from the far end of this ledge
                r = self.leap(x, y, "region", 1, rect=(16 * x - 16, 16 * y - 40, 16 * x + 32, 16 * y + 8), targets=[y * w + x], seconds=seconds)
            if not r.found:
                self.load(start)
                del self.inputs[n:]
                return r
            step += 1
        if step:
            r = self.attempts(goal, *a, seconds=seconds, tries=most, **kw)
            if not r.found:
                self.load(start)
                del self.inputs[n:]
        return r

    def swings(self, targets):
        """Grapple blocks to pass one after the other on the way across the room to the targets, as (x, y)."""
        t, w = self.tiles()[0], self.u16(0x7A5)
        x, to = self.x >> 4, int(np.mean([int(k) % w for k in targets]))
        way = 1 if to > x else -1
        blocks, out = [(int(u), int(v)) for v, u in np.argwhere(t == 0xE) if (to - u) * way > 0], []
        while ahead := [b for b in blocks if (b[0] - x) * way > 5]:
            near = [b for b in ahead if (b[0] - x) * way <= 12] or [min(ahead, key=lambda b: (b[0] - x) * way)]
            out.append(min(near, key=lambda b: (b[1], -abs(b[0] - x))))  # the highest one, then the furthest
            x = out[-1][0]
        return out

    def by_swings(self, goal, *a, seconds=20, tries=0, **kw):
        """Cross a gap from grapple block to grapple block, taking the last step again when the next one fails."""
        start, n, began = self.save(), len(self.inputs), time.time()
        stops, w = self.swings(kw["targets"]), self.u16(0x7A5)
        acts = dict(kw.pop("acts", {}), weapon=2.0)
        trail, r, misses = [(start, n)], Result(), 0
        while stops and misses < 3 and time.time() - began < 2 * seconds:
            i = len(trail) - 1
            if i < len(stops):
                x, y = stops[i]
                rect = [16 * x - 24, 16 * y - 8, 16 * x + 40, 16 * y + 24]
                r = self.run_search("region", 4, rect=rect, seconds=4, solutions=8, extra=1.0, acts=acts, **dict(kw, targets=[(y + 4) * w + x]))
            else:
                r = self.run_search(goal, *a, seconds=6, acts=acts, **kw)
            if self.verbose:
                print("      swing", i, "of", len(stops), stops[i] if i < len(stops) else goal, describe(r), "now at", self.x, self.y, flush=True)
            if r.found and i == len(stops):
                return r
            if r.found:
                trail.append((self.save(), len(self.inputs)))
            else:
                if len(trail) > 1:
                    trail.pop()
                else:  # not even the first one
                    misses += 1
                self.load(trail[-1][0])
                del self.inputs[trail[-1][1]:]
        self.load(start)
        del self.inputs[n:]
        r.found = 0
        return r

    def hops(self, targets, blocks, high=6, wide=11):
        """The blocks that come and go on the way up to the targets, in order; none if there is no such way or no need for one."""
        w = self.u16(0x7A5)
        x, y, feet = self.x >> 4, self.y >> 4, self.s16(0xAFA) + self.u16(0xB00) >> 4
        u, v = min(((int(t) % w, int(t) // w) for t in targets), key=lambda p: abs(p[0] - x) + abs(p[1] - y))
        while not self.tiles()[0][v, u] in (1, 8) and v < self.u16(0x7A7) - 1:
            v += 1
        t, way = self.tiles()[0], 1 if x > u else -1
        while 0 < u + way < w - 1 and u != x and t[v, u + way] in (1, 8) and t[v - 1, u + way] not in (1, 8):
            u += way  # the near end of the floor there
        if feet - v <= high:
            return []
        best, todo = {}, [(abs(bx - x) // 4 + 2 * (feet - by), (bx, by), None) for bx, by in blocks if 0 < feet - by <= high]
        while todo:  # the start can be walked up to
            todo.sort(key=lambda o: o[0])
            c, at, prev = todo.pop(0)
            if at in best:
                continue
            best[at] = prev
            if at == (u, v):
                out = []
                while prev:
                    out.append(prev)
                    prev = best[prev]
                return out[::-1]
            for to in [*blocks, (u, v)]:
                if to not in best and at[1] - to[1] <= high and abs(to[0] - at[0]) + max(0, at[1] - to[1]) <= wide:
                    todo.append((c + 6 + abs(to[0] - at[0]) + 2 * max(0, at[1] - to[1]), to, at))
        return []

    def by_hops(self, goal, *a, blocks=(), seconds=20, tries=0, **kw):
        """Up by blocks that come and go: one at a time, and back to the one before when the next hop fails."""
        start, n, began = self.save(), len(self.inputs), time.time()
        stops, w = self.hops(kw["targets"], blocks), self.u16(0x7A5)
        acts = dict(kw.pop("acts", {}), idle=2.0)
        trail, r = [(start, n)], Result()
        while stops and time.time() - began < 2 * seconds:
            i = len(trail) - 1
            if i < len(stops):
                x, y = stops[i]
                r = self.run_search("region", 1, rect=[16 * x - 12, 16 * y - 40, 16 * x + 28, 16 * y + 2], seconds=5, solutions=4, extra=0.5, acts=acts,
                                    **dict(kw, targets=[(y - 1) * w + x]))
            else:
                r = self.run_search(goal, *a, seconds=6, acts=acts, **kw)
            if self.verbose:
                print("      hop", i, "of", len(stops), stops[i] if i < len(stops) else goal, describe(r), "now at", self.x, self.y, flush=True)
            if r.found and i == len(stops):
                return r
            if r.found:
                trail.append((self.save(), len(self.inputs)))
            else:
                if len(trail) > 1:
                    trail.pop()
                self.load(trail[-1][0])
                del self.inputs[trail[-1][1]:]
        self.load(start)
        del self.inputs[n:]
        r.found = 0
        return r

    def break_block(self, x, y, seconds=20, **kw):
        """Change the block at (x, y), whatever it takes. Several short tries, for halfway she often hangs in the air."""
        t, _ = self.tiles()
        at = y * t.shape[1] + x
        for _ in range(6):
            r = self.run_search("break", at, targets=[at], stage=int(t[y, x]), **dict(kw, seconds=seconds / 4))
            if r.found:
                return r
        return self.attempts("break", at, targets=[at], stage=int(t[y, x]), seconds=seconds, **kw)

    def run_up(self, goal, *a, seconds=20, tries=3, weapons=0, **kw):
        """Like attempts(), but first clear a runway that leads towards the targets and go to its start."""
        start, n = self.save(), len(self.inputs)
        w = self.u16(0x7A5)
        middle = np.mean([int(t) % w for t in kw["targets"]])
        ways = [r for r in self.runways() if (middle - r[2][-1][0]) * r[1] > 0]
        r = Result()
        t, bts = self.tiles()
        fast = (t == 0xB) & ((bts & 0xF) >= 0xE)
        hard = ((t == 0xC) & ((bts & 0xFE) == 8)).any()  # blocks for power bombs beyond the runway
        options = []
        for length, way, path, solid in ways:  # blocks that need the boost cut off the first part of a runway
            cuts = [0] + [k + 1 for k in range(length - 1) for x, y in [path[k]] if fast[y - 2:y + 1, x].any()
                          and not fast[path[k + 1][1] - 2:path[k + 1][1] + 1, path[k + 1][0]].any()]
            options += [(way, path[k:], [b for b in solid if (b[0] - path[k][0]) * way >= 0])
                        for k in cuts if length - k >= 16]
        slow = lambda path: any(fast[y - 2:y + 1, x].any() for x, y in path[:17])  # it would stop her before the boost
        options = [o for o in options if not slow(o[1])] or options
        began = time.time()
        # The boost itself takes less than 20 tiles, so for blocks that need it the nearest runway will do.
        near = lambda o: abs(o[1][0][0] - (self.x >> 4)) + abs(o[1][0][1] - (self.y >> 4))
        for way, path, solid in sorted(options, key=lambda o: (len(o[1]) < 20, near(o)) if self.boost_needed(o[0], o[1]) else (True, -len(o[1])))[:tries]:
            if time.time() - began > 2 * seconds:
                break
            if any(self.in_lane(path)):
                self.clear_lane(path, weapons)
            r = Result()
            for x, y in solid + path[:1]:
                if time.time() - began > 2 * seconds:
                    r.found = 0
                    break
                if (x, y) in solid and self.tiles()[0][y, x] in (0, 1):
                    continue  # gone together with another one
                last = (x, y) == path[0]
                box = (x - 1, y - 2, x + 2, y + 1) if last else (x, y - 2, x + 1, y + 3)  # in its place, so it has to go
                r = self.attempts("region", int(last), rect=[16 * v for v in box], targets=[y * w + x], seconds=seconds / 2,
                                  tries=2, weapons=weapons, w_ammo=10.0, acts=dict(weapon=1.5, shoot=4))
                if self.verbose:
                    print("      runway", path[0], path[-1], "at", (x, y), describe(r), flush=True)
                if not r.found:
                    break
            if r.found:
                r = self.long_jump(way, path, goal, *a, seconds=seconds, until=began + 2 * seconds, weapons=weapons if hard else weapons & ~8, **kw)
                if r.found:
                    return r
            self.load(start)
            del self.inputs[n:]
        return r

    def spark_up(self, exits, seconds=20, weapons=0):
        """Shinespark through a door in the ceiling and as far as that goes beyond it. exits: the tiles of the door."""
        w, room = self.u16(0x7A5), self.room
        cols, top = sorted({int(t) % w for t in exits}), min(int(t) // w for t in exits)
        start, n, middle = self.save(), len(self.inputs), 8 * (cols[0] + cols[-1] + 1)
        ways = []
        for length, way, path, solid in self.runways():
            under = [k for k, (x, _) in enumerate(path) if x == middle >> 4]
            if not solid and under and under[0] >= 16:
                ways.append((way, path[max(0, under[0] - 40):], path[under[0]][1]))
        for way, path, floor in sorted(ways, key=lambda o: abs(o[1][0][0] - (self.x >> 4)))[:3]:
            for spot, act in ([(middle >> 4, floor), "open"], [path[0], "run"]):  # the door first, it stays open
                x, y = spot
                r = self.attempts("region", 1, rect=[16 * v for v in (x - 1, y - 2, x + 2, y + 1)], targets=[y * w + x], seconds=seconds / 2, tries=2, weapons=weapons)
                if self.verbose:
                    print("      spark:", act, spot, describe(r), flush=True)
                if not r.found:
                    break
                if act == "open":
                    for _ in range(3):
                        self.play(0, 12)
                        self.play(UP, 6)
                        self.play(UP | X, 3)
                        self.play(UP, 40)
            if r.found:
                ready, m = self.save(), len(self.inputs)
                for brake in (20, 45, 0, 70):
                    self.load(ready)
                    del self.inputs[m:]
                    if self._spark(way, middle, brake, room):
                        return True
            self.load(start)
            del self.inputs[n:]
        return False

    def lifts(self, dist, hp=None):
        """Where a shinespark from the end of a runway gets her far up on the way: (what is left of the way, tile where
        it ends, column, runway up to there, blocks to shoot first). It costs 6 health per tile.
        dist: tile distances to where she wants to go."""
        t, bts = self.tiles()
        h, w = t.shape
        dist, out = np.asarray(dist).astype(int), {}
        here = dist[self.y // 16 * w + self.x // 16]
        for _, way, path, solid in self.runways(20):
            for k, (x, floor) in enumerate(path):
                if k < 16 or any(u in [p[0] for p in path[max(0, k - 40):k + 1]] for u, _ in solid):
                    continue
                y, shoot = floor - 3, []
                while y > 0:
                    v, u = y, x
                    for _ in range(4):  # the other parts of a larger block refer to its first tile
                        off = int(bts[v, u]) - 256 * (bts[v, u] > 127)
                        if t[v, u] not in (5, 0xD) or not off:
                            break
                        v, u = (v, u + off) if t[v, u] == 5 else (v + off, u)
                        if not (0 <= v < h and 0 <= u < w):
                            break
                    else:
                        break
                    if not (0 <= v < h and 0 <= u < w):
                        break
                    if t[v, u] == 0xC and 4 <= bts[v, u] < 8:  # stays open once shot
                        shoot.append((u, v)) if (u, v) not in shoot else None
                    elif not (t[v, u] in (0, 2, 3, 4, 6, 7) or t[v, u] == 0xF or t[v, u] == 0xB and bts[v, u] & 0xF >= 0xE):
                        break
                    y -= 1
                top = y + 2
                if floor - top < 14 or (hp or self.hp) < 6 * (floor - top) + self.spark_end or dist[top * w + x] + 10 >= here:
                    continue
                lift = int(dist[top * w + x]) + 4 * len(shoot), top, x, way, path[max(0, k - 40):k + 1], shoot
                if x // 2 not in out or lift[0] < out[x // 2][0]:
                    out[x // 2] = lift
        return sorted(out.values(), key=lambda o: o[0])

    def by_lift(self, goal, *a, dist=(), seconds=20, weapons=0, **kw):
        """Shinespark straight up a high shaft inside the room and go on from its top."""
        start, n, room, w, r = self.save(), len(self.inputs), self.room, self.u16(0x7A5), Result()
        there = {k: v for k, v in kw.items() if k != "targets"}
        for left, top, x, way, path, shoot in self.lifts(dist)[:2]:
            floor, ok = path[-1][1], True
            for u, v in shoot:
                ok = ok and (self.tiles()[0][v, u] != 0xC or self.break_block(u, v, seconds=seconds / 2, weapons=weapons, **there).found)
            if ok and shoot and dist[self.y // 16 * w + self.x // 16] < left + 20:  # already up there
                r = self.attempts(goal, *a, seconds=seconds / 2, tries=2, weapons=weapons, **kw)
                if r.found:
                    return r
            if ok and shoot:
                now = [o for o in self.lifts(dist) if not o[5]]  # that may have cost health she needs to get up all the way
                ok = bool(now)
                if ok:
                    left, top, x, way, path, _ = now[0]
                    floor = path[-1][1]
            if ok:
                u, v = path[0]
                r = self.attempts("region", 1, rect=[16 * q for q in (u - 1, v - 2, u + 2, v + 1)], targets=[v * w + u], seconds=seconds / 2, tries=2, weapons=weapons, **there)
                ok = r.found
            if self.verbose:
                print("      lift at", x, "from", floor, "to", top, "ready" if ok else "not reached", flush=True)
            if ok:
                ready, m = self.save(), len(self.inputs)
                for brake in (20, 45, 0, 70):
                    self._spark(way, 16 * x + 8, brake, room)
                    if self.verbose:
                        print("      spark ends at", self.x >> 4, self.y >> 4, flush=True)
                    if self.room == room and self.alive() and self.y >> 4 < top + 6:
                        r = self.attempts(goal, *a, seconds=seconds, tries=2, weapons=weapons, **kw)
                        if r.found:
                            return r
                    self.load(ready)
                    del self.inputs[m:]
            self.load(start)
            del self.inputs[n:]
        r.found = 0
        return r

    def _spark(self, way, middle, brake, room):
        run = RIGHT if way > 0 else LEFT
        still = lambda: (self.x, self.y)
        at, waits = still(), 0
        for _ in range(500):  # the boost only grows at some moments, until then she had better be slow
            if (middle - self.x) * way <= brake or waits > 20:
                break
            fast = self.u8(0xB3F) & 7 >= 4 or self.u16(0xA96) == 9 and self.u16(0xA94) <= 2
            self.play(run | (B if fast else 0))
            waits, at = waits + 1 if still() == at else 0, still()
        if self.u8(0xB3F) & 7 < 4:
            return False
        self.play(DOWN, 6)
        self.play(0, 4)
        for _ in range(60):
            if abs(self.x - middle) < 6:
                break
            self.play(RIGHT if self.x < middle else LEFT)
        self.play(0, 6)
        self.play(A, 4)
        waits, up = 0, False
        for _ in range(900):
            self.play(A | UP)
            if self.gs == 8 and up and self.u8(0xA1F) != 0x1B:
                break  # against a ceiling
            up = self.u8(0xA1F) == 0x1B
            waits, at = waits + 1 if still() == at and self.gs == 8 else 0, still()
            if waits > 40:
                break
        return self.room != room

    def in_lane(self, path):
        """Numbers of the enemies that can be killed and would get in the way of a run along the path."""
        rows = dict(path)
        for k in range(32):
            at = 0xF78 + 64 * k
            x, y = self.s16(at + 2) >> 4, self.s16(at + 6)
            if self.u16(at) and 0 < self.u16(at + 0x14) < 1000 and not self.u16(at + 14) & 0x400 and x in rows and abs(16 * rows[x] - 8 - y) < 40:
                yield k + 1

    def clear_lane(self, path, weapons, tries=5):
        """Kill what would stop a run along the path, as far as that is quickly done."""
        w = self.u16(0x7A5)
        for _ in range(tries):
            foes = list(self.in_lane(path))
            if not foes:
                break
            x, y = min(((self.s16(0xF3A + 64 * k), self.s16(0xF3E + 64 * k)) for k in foes), key=lambda p: abs(p[0] - self.x))
            r = self.run_search("kills", self.u16(0xE50) + 1, kill=1, targets=[(y >> 4) * w + (x >> 4)], seconds=4, solutions=4, extra=0.5,
                                weapons=weapons & 3, acts=dict(fight=3, shoot=3))
            if self.verbose:
                print("      clearing the runway of", len(foes), describe(r), flush=True)
            if not r.found:
                break

    def boost_needed(self, way, path):
        """Whether blocks on a runway or just behind its end need the speed boost, rather than a high speed."""
        t, bts = self.tiles()
        fast = (t == 0xB) & ((bts & 0xF) >= 0xE)
        ahead = [(path[-1][0] + k * way, path[-1][1]) for k in range(1, 13)]
        return bool(self.items & 0x2000) and any(fast[max(0, y - 3):y + 2, x].any() for x, y in [*path, *ahead] if 0 <= x < t.shape[1])

    def long_jump(self, way, path, goal, *a, seconds=20, until=None, **kw):
        """Run down a runway and jump off at different places; search on from each jump."""
        start, n = self.save(), len(self.inputs)
        run, room, tries = 0x8000 | (0x100 if way > 0 else 0x200), self.room, []
        spots = [x for x, _ in path[len(path) // 3:]]
        far = [path[-1][0] + 2 * way]
        short = self.boost_needed(way, path)
        for take_off, hold in [(x, 250) for x in far + spots[::-max(2, len(spots) // 12)][::-1]] + [(x, h) for x in far + spots[-1:-9:-4] for h in (12, 0)]:
            if until and tries and time.time() > until:
                break
            hop = 0
            for k in range(600):
                if self.gs != 8 or self.room != room or (self.x - 16 * take_off) * way >= 0:
                    break
                was = self.x
                if (not short or self.u8(0xB3F) & 7 >= 4) and (way, self.x >> 4) in self.pits and not self.u16(0xB36):
                    hop = 10
                press = run | 0x80 * (hop > 0)
                if short and self.u8(0xB3F) & 7 < 4 and not (self.u16(0xA96) == 9 and self.u16(0xA94) <= 2):
                    press &= ~0x8000  # the boost only grows at these moments, and until then she had better be slow
                self.play(press)
                hop -= 1
                if self.x == was and k > 30:
                    break  # stopped by something
            for t in range(250):  # until she lands or bumps into something
                if self.gs != 8 or self.room != room or t > 5 and (not self.u16(0xB2E) and not self.u16(0xB2C) or not self.u16(0xB42)):
                    break
                self.play(run | (0x80 if t < hold and self.u16(0xB36) != 2 else 0))
            if self.gs == 8 and self.room == room:
                state, m = self.save(), len(self.inputs)
                r = self.run_search(goal, *a, seconds=1.0, extra=0.3, **kw)
                if r.found:
                    return r
                tries.append((r.best_h, state, self.inputs[n:m]))
            self.load(start)
            del self.inputs[n:]
        r = Result()
        for _, state, inputs in sorted(tries, key=lambda t: t[0])[:4]:
            if until and time.time() > until + seconds / 2:
                break
            self.load(state)
            self.inputs += inputs
            r = self.attempts(goal, *a, seconds=seconds / 2, tries=1, **kw)
            if r.found:
                break
            self.load(start)
            del self.inputs[n:]
        return r

    def ascii(self):
        t, _ = self.tiles()
        rows = [["%x" % v if v else "." for v in r] for r in t]
        yy, xx = self.y >> 4, self.x >> 4
        if 0 <= yy < len(rows) and 0 <= xx < len(rows[0]):
            rows[yy][xx] = "@"
        return "\n".join("".join(r) for r in rows)

    # -- waiting -----------------------------------------------------------------------------
    def alive(self):
        """The game goes on, or stands still for a moment while the reserve tanks fill Samus up."""
        return self.gs in (8, 0x1B)

    def in_control(self):
        """True if the game runs normally and Samus reacts to left/right."""
        if self.gs != 8 or self.u16(0x797):
            return False
        s, seen = self.save(), []
        for b in (LEFT, RIGHT):
            self.step(b, 14)
            seen.append((self.x, self.u16(0xA1C), self.gs))
            self.load(s)
        return seen[0] != seen[1] and seen[0][2] == 8

    def settle(self, limit=3000, mash=True):
        """Let transitions, fanfares and message boxes finish."""
        for i in range(0, limit, 4):
            if self.in_control():
                return True
            self.play(A if mash and self.gs == 8 and i % 32 == 0 else 0, 4)
        return False

    def boot(self):
        """Power-on to the first moment of control, through the menus."""
        f = 0
        while not (self.gs == 8 and f > 3000):
            self.play(START if (f // 5) % 16 == 0 else 0, 5)
            f += 5
            if f > 60000:
                raise RuntimeError("boot stuck")
        self.settle()

    # -- search ------------------------------------------------------------------------------
    def door_targets(self, index):
        t, bts = self.tiles()
        ys, xs = np.nonzero((t == 9) & ((bts & 0x7F) == index))
        return ys * t.shape[1] + xs

    def run_search(self, goal, arg=0, rect=(0, 0, 0, 0), targets=(), seconds=60, solutions=6, extra=2.0, acts=None,
                   workers=None, w_dist=1.0, w_visit=1.0, w_damage=6.0, w_ammo=4.0, w_frame=0.01, w_noise=2.0,
                   w_boss=0.05, w_region=0.03, w_kill=0.02, cell_px=16, fight=0, weapons=0, enemy_slot=0, elev=(0, 0, 0), kill=0, lock_arg=-1, stage=0, weak=(0, 0, 0), w_hurt=0.5, hurt_seconds=8.0, commit=True, partial=False, via=0, n_via=0, push=0,
                   resume=False, way=(), shut=(), rush=0):
        p = Params()
        p.goal, p.goal_arg = GOAL[goal], arg
        p.rect[:] = rect
        p.workers = workers or os.cpu_count()
        p.max_seconds, p.max_nodes, p.solutions, p.extra_seconds = seconds, self.max_nodes, solutions, extra
        self.seed += 1
        p.seed = self.seed
        p.w_dist, p.w_visit, p.w_damage, p.w_ammo = w_dist, w_visit, w_damage, w_ammo
        p.w_frame, p.w_noise, p.w_boss, p.w_region = w_frame, w_noise, w_boss, w_region
        p.cell_px, p.fight, p.weapon_mask, p.enemy_slot = cell_px, fight, weapons, enemy_slot
        p.hurt_seconds = hurt_seconds
        p.w_kill = w_kill
        p.elev[:] = elev
        p.weak[:] = weak
        p.via, p.n_via, p.push, p.resume, p.rush = via, n_via, push, int(resume), rush
        p.kill, p.lock_arg, p.w_hurt, p.stage = kill, lock_arg, w_hurt, stage
        a = dict(DEFAULT_ACTS, **(acts or {}))
        p.act[:] = [a[k] for k in ACTS]
        tg = np.asarray(targets, np.int32)
        out = np.zeros(200000, np.uint16)
        r = Result()
        lead = np.asarray(way, np.int32)
        self.lib.set_way(lead.ctypes.data, lead.size)
        closed = np.asarray([*shut, *(self.locked[1] if self.locked[0] == self.room else ())], np.int32)
        self.lib.set_shut(closed.ctypes.data, closed.size)
        self.lib.search_run(C.byref(p), tg.ctypes.data, tg.size, out.ctypes.data, out.size, C.byref(r))
        self.emulated += r.frames_run
        if r.n_inputs and commit and (r.found or partial or goal == "refill"):
            for b in out[:r.n_inputs].tolist():
                self.play(b)
        return r

    def hitboxes(self, slot):
        """Parts of a large enemy: (left, top, right, bottom relative to its position, routine run when shot)."""
        at = 0xF78 + 64 * slot
        bank = (self.u16(at + 0x2E) & 0x7F) << 15
        word = lambda a: int(self.rom[bank | a & 0x7FFF]) | int(self.rom[bank | a + 1 & 0x7FFF]) << 8
        signed = lambda a: (word(a) ^ 0x8000) - 0x8000
        out, parts = [], self.u16(at + 0x16)
        if not self.u16(at + 0x10) & 4 or parts < 0x8000:
            return out
        for p in range(parts + 2, parts + 2 + 8 * min(word(parts), 32), 8):
            x, y, boxes = signed(p), signed(p + 2), word(p + 6)
            for b in range(boxes + 2, boxes + 2 + 12 * min(word(boxes), 16), 12):
                out.append((x + signed(b), y + signed(b + 2), x + signed(b + 4), y + signed(b + 6), word(b + 10)))
        return out

    def weak_spot(self, since, n_inputs, slot):
        """Replay the inputs after n_inputs from snapshot `since`; where the enemy was hit, as Params.weak."""
        now, at, hits = self.save(), 0xF78 + 64 * slot, []
        seen, touched = {}, []  # how often each part was there, parts with a shot in them: (frame, weak spot)
        self.load(since)
        for t, b in enumerate(self.inputs[n_inputs:]):
            hp, x0 = self.u16(at + 0x14), self.s16(at + 2)
            shots = [(self.s16(0xB64 + 2 * i), self.s16(0xB78 + 2 * i)) for i in range(5) if self.u16(0xC2C + 2 * i)]
            self.step(b, 1)
            x, y = self.s16(at + 2), self.s16(at + 6)
            if hp <= 30000:
                if self.u16(at + 0x14) < hp and shots:
                    hits.append(min(((sx - x, sy - y, 1) for sx, sy in shots), key=lambda d: abs(d[0]) + abs(d[1])))
                continue
            boxes = self.hitboxes(slot)
            for routine in {b[4] for b in boxes}:
                seen[routine] = seen.get(routine, 0) + 1
            for l, top, r, bottom, routine in boxes:  # below 8100: routines shared by all enemies
                if routine >= 0x8100 and any(l - 8 <= sx - x <= r + 8 and top - 8 <= sy - y <= bottom + 8 for sx, sy in shots):
                    side = l if self.x < x else r
                    touched.append((t, (side, (top + bottom) // 2, routine)))
            if x != x0:  # it flinches a little after the shot; the part that is seldom there is the one that counts
                recent = [h for h in touched if h[0] > t - 60]
                if recent:
                    hits.append(min(recent, key=lambda h: seen[h[1][2]])[1])
        self.load(now)
        return hits[-1] if hits else (0, 0, 0)

    BALL = dict(morph=2, bomb=3, run=1, shoot=0.3, aim=0.2, walljump=0.3, fight=0.1)  # what gets her through a wall of bomb blocks

    def attempts(self, *a, seconds=20, tries=3, first=0, bombs=False, **kw):
        """Restart the search a few times: run times vary a lot, so short tries beat one long one.

        A try that ends well on the way is kept and the next ones go on from there; if they all fail,
        Samus is back where she started. first: skip that many of the shorter ones; bombs: they have to open the way."""
        start, n, total, i = self.save(), len(self.inputs), 0.0, first
        key = self.room, a[1] if a[0] == "door" else None
        known = shut = self.shut.get(key, ())  # what came down in front of her on the way there before
        kept = None  # (what the kept part looked like, state before it, its input count)
        while True:
            before, n_before = self.save(), len(self.inputs)
            closed = shut if i % 2 != bool(known) else ()
            boost = dict(self.BALL, **kw.get("acts", {})) if bombs and (i - first) % 2 == 0 else \
                dict(dict(longrun=2.0), **kw.get("acts", {})) if i % 2 and self.items & 0x2000 else kw.get("acts")
            more = {}
            if closed and kw.get("weapons"):  # the way round may want any weapon she has
                more = dict(weapons=kw["weapons"] | 4 * (self.u16(0x9CA) > 0) | 8 * (self.u16(0x9CE) > 0), w_ammo=min(10.0, kw.get("w_ammo", 4.0)))
            r = self.run_search(*a, seconds=seconds * (0.5, 0.5, 1.0, 3.5)[min(i, 3)], partial=True, resume=total > 0, shut=closed,
                                **dict(dict(w_visit=(1.0, 2.0, 0.5)[i % 3], cell_px=(16, 16, 8)[i % 3]), **dict(kw, acts=boost) | more))
            total += r.seconds
            if self.verbose:
                print(f"      try {i} from {r.start_h:.0f}:", describe(r), f"now at {self.x},{self.y}", flush=True)
            if r.found:
                break
            if not shut:  # something came down in front of her: every other try looks for a way round it
                shut = self.shutters(r.best_x, r.best_y)
                if shut and key[1]:
                    self.shut[key] = shut
            if kept and (r.start_h > kept[0] + 15 or r.nodes < 3):  # that part only looked good: her speed is gone, or she is about to die
                self.load(kept[1])
                del self.inputs[kept[2]:]
                kept, i = None, i + 1
                if i < tries:
                    continue
            elif r.start_h - r.best_h > max(20, 0.4 * r.start_h) and total < 6 * seconds:
                kept = r.best_h, before, n_before
                continue  # got far enough to carry on from here
            else:
                i += 1
                self.load(before)
                del self.inputs[n_before:]
            if i >= tries:
                self.load(start)
                del self.inputs[n:]
                break
        r.seconds = total
        return r

    def goto_door(self, door, by=None, **kw):
        room = self.map.room(self.room)
        idx = [d.ptr for d in room.doors].index(door)
        targets = self.door_targets(idx)
        pads = [t for k, d in enumerate(room.doors) if not d.dest and len(t := self.door_targets(k))]
        if room.doors[idx].elevator and pads:
            pad = pads[0]
            w = room.w * 16
            kw["elev"] = (int(pad[0]) % w * 16 + 16, int(pad[0]) // w * 16 - 24, UP if room.doors[idx].direction & 3 == 3 else DOWN)
            targets = pad - w
        r = (by or self.attempts)("door", door, targets=targets, **kw)
        if r.found:
            old = self.room
            for _ in range(800):
                if self.gs == 8 and self.room != old and not self.u16(0xE18):
                    break
                self.play(0, 4)
            self.settle(mash=False)
        return r

    def png(self, path):
        from PIL import Image
        s = self.save()
        im = Image.fromarray(self.frame()[:, :, :3])
        self.load(s)
        im.save(path)


def describe(r):
    return (f"found={r.found} {r.seconds:.1f}s nodes={r.nodes} cells={r.cells} frames_run={r.frames_run} "
            f"solution={r.frames_out}f best_h={r.best_h:.0f} at ({r.best_x},{r.best_y})")
