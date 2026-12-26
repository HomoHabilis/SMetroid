"""Plays the game: pick a goal, plan a route, search each room, learn from failures."""
import argparse
import ast
import copy
import itertools
import os
import time
import traceback

import numpy as np

from .emu import A, DOWN, LEFT, R, RIGHT, START
from .game import Game, describe
from .rooms import Statue
from .world import CHAIN, CLOCK, DOOR_BITS, World

# How much detour (in tiles) an item is worth. Anything not listed is only taken when close by.
VALUE = dict(morph=20000, missile=600, bombs=12000, super=1000, pb=1000, charge=4000, ice=6000, hijump=3000, speed=7000,
             wave=1000, spazer=600, varia=9000, gravity=9000, spacejump=7000, plasma=2500, grapple=2500, screw=4000,
             energy=900, reserve=100, springball=1500, xray=-500,
             trigger=-1000, extra=1500, link=1500, target=3000)
FIRST = dict(missile=6000, super=8000, pb=9000)


class Campaign:
    def __init__(self, game, out, log=print):
        self.g, self.w, self.out, self.log = game, World(game), out, log
        self.t0 = time.time()
        self.n = 0
        self.hopeless = {}
        self.far = {}  # how far off she was when she gave up on an item
        self.airs = self.w.air_kinds()  # still to be tried
        self.stocking = False
        self.strained = {}  # doors with a shinespark on the way there: how often she went for health first
        self.seen = set()
        self.far_stock = None
        self.refills = {}  # (room, goal): how often the way there was left for health
        self.prepared = 0
        self.deep = None  # the boss at the end of a long way that Samus has come
        self.last = 0
        self.scenes = 0
        self.losses = []  # of health, room by room
        self.rushed = {}  # tries to go through a door at full speed
        self.failed = {}  # (room, door): failed searches since the last new ability
        self.endured = set()  # doors where a scene has been looked for already
        self.stands = 0
        self.barren = {}  # rooms where hunting for drops gave nothing: how often in a row
        self.brave = False
        self.outside = None  # (room of a boss, door that leads there, state of the game before it, its input count)
        self.lost = set()  # (room of a boss, gear) of the fights given up
        self.home = None  # the room where the game began
        self.patience = 1500  # seconds without any progress before going back to an earlier save
        self.path = []  # (checkpoint, progress when it was made) of the saves that lead here
        self.mark = None, time.time()  # the present progress and when it was reached
        self.crossed = []  # doors to rooms not seen before: (saves until then, room, node)
        self.backs = {}  # progress: how often she has gone back from there

    def say(self, *a):
        self.log(f"[{time.time() - self.t0:6.0f}s]", *a, flush=True)

    def tally(self):
        """Note the seconds, the frames of the game so far, and all frames emulated by this run."""
        with open(os.path.join(self.out, "frames.tsv"), "a") as f:
            f.write(f"{time.time() - self.t0:.0f}\t{len(self.g.inputs)}\t{self.g.emulated}\n")

    def save(self, tag):
        self.tally()
        self.n += 1
        path = os.path.join(self.out, f"{self.n:03d}_{tag}")
        self.g.checkpoint(path + ".npz")
        with open(path + ".learned", "w") as f:  # what failed or hurt so far
            f.write(repr((self.w.penalty, self.hopeless, self.w.opened, (sorted(self.w.burning), self.w.burn_rate), self.far)))
        self.path.append((path, self.progress()))

    def progress(self):
        """What can only ever grow: events, dead bosses and items taken."""
        return bytes(self.g.u8(a) for a in [*range(0xD820, 0xD830), *range(0xD870, 0xD884)])

    def stuck(self):
        """True if nothing has been gained for a long time."""
        p = self.progress()
        if p != self.mark[0]:
            self.mark = p, time.time()
        return time.time() - self.mark[1] > self.patience

    def go_back(self, shut_in=False):
        """Return to the save before the last thing gained, further back each time, and do something else first:
        what she took or how she came here may have shut her in. False if there is nothing to go back to."""
        g, now = self.g, self.progress()
        steps = [i for i in range(1, len(self.path)) if self.path[i][1] != self.path[i - 1][1]]
        if self.path and self.path[-1][1] != now:
            steps.append(len(self.path))
        if shut_in and any(k[0] for k in self.crossed):  # to before a room she had not seen
            steps, now = [k[0] for k in self.crossed if k[0]], len(self.seen)
        if not steps:
            return False
        k = self.backs[now] = self.backs.get(now, 0) + 1
        i = steps[max(0, len(steps) - 2 ** (k - 1))] - 1
        file, then = self.path[i]
        taken = [j for j in self.w.items if self.w.taken(j)]
        g.restore(file + ".npz")
        with open(file + ".learned") as f:
            self.w.opened = ast.literal_eval(f.read())[2]
        for j in taken:
            if not shut_in and not self.w.taken(j):  # leave these for later
                it = self.w.items[j]["id"]
                self.hopeless[it] = self.hopeless.get(it, 0) + 2000
        self.say(f"no progress: back to {os.path.basename(file)}", g.info())
        for at, room, node in self.crossed:  # there is no way back out of one of these rooms
            if at > i and shut_in:
                self.w.penalty[room, None, node] = self.w.penalty.get((room, None, node), 0) + 3000
        self.crossed = [k for k in self.crossed if k[0] <= i]
        self.w.breath = None
        del self.path[i + 1:]
        self.mark = then, time.time()
        self.prepared = self.stands = self.last = 0
        self.refills, self.barren, self.far_stock, self.outside, self.brave, self.deep = {}, {}, None, None, False, None
        return True

    def resume(self, until, tries=10):
        """Run, and go on from the latest save after an error in the planner itself."""
        for k in range(tries):
            try:
                return self.run(until)
            except Exception:
                if k == tries - 1 or not self.path:
                    raise
                traceback.print_exc()
                file = self.path[-1][0]
                self.g.restore(file + ".npz")
                self.stocking = self.brave = False
                self.far_stock = self.outside = self.deep = None
                self.say(f"an error: on from {os.path.basename(file)}", self.g.info())

    def item_value(self, it):
        g, k = self.g, it["kind"]
        v = VALUE.get(k, 0)
        if k == "spazer" and g.u16(0x9A8) & 8:
            v = 0  # cannot be worn together with the stronger Plasma Beam
        if k == "energy":
            v += max(0, 599 - g.u16(0x9C4)) * 4  # health matters most early on
        if k == "target" and not self.w.key(it["plm"]):
            return -10000  # it heals too fast, or holds too much
        cap = dict(missile=0x9C8, super=0x9CC, pb=0x9D0).get(k)
        if cap and not g.u16(cap):
            v += FIRST[k]
        if it["id"] in self.far and it["room"] == g.room and self.way_to([it["y"] * self.w.rooms[g.room].w * 16 + it["x"]]) < 0.3 * self.far[it["id"]]:
            return v
        return v - self.hopeless.get(it["id"], 0)

    def gear(self):
        """What decides which ways are open: worth another look at a dead end once it has changed."""
        g = self.g
        return g.items, g.u16(0x9A8) & 3, sum(g.boss_bits(a) << 8 * a for a in range(7))

    def arms(self):
        """What decides which fights can be won."""
        return *self.gear(), self.g.u16(0x9A8), self.g.u16(0x9C4) // 300

    def choose(self, best):
        """Goal with the best value for its distance; good items close by come first."""
        opts, near = [], []
        if self.g.countdown:  # nothing else matters than to get away
            ships = [(c, n) for n, (c, _) in best.items() if n[0] == "station" and self.w.stations[n[1:]] == "ship"]
            if ships:
                return min(ships)
            if self.home:  # out by the way she came in
                if self.g.room == self.home:
                    best["home",] = 0, ("at",)
                    return 0, ("home",)
                back = [(c, n) for n, (c, _) in best.items() if n[0] == "door" and self.w.rom.door(n[1]).dest == self.home]
                if back:
                    return min(back)

        def safe(n):  # not to be left with too little health in the middle of burning rooms
            cool = n[0] == "door" and not self.w.hot(self.w.rooms[self.w.rom.door(n[1]).dest])
            most = (self.w.breath or self.g.u16(0x9C4)) + self.g.u16(0x9D6)
            if n[0] == "item" and self.w.items[n[1]]["kind"] == "varia":
                return True  # with it on the heat is over
            return self.w.burnt[n] < (0.55 if not cool else 1 if not self.w.hot(self.w.rooms[self.g.room]) else 99) * most

        def boss_value(n):  # the strongest ones last, when she has found more
            hp = max(self.w.enemy_hp(self.w.state(self.w.rooms[n[1]])), default=0)
            early = 6000 * (hp > 3000 and self.g.u16(0x9C4) < 300)
            return 8000 - early - min(hp, 20000) // 4 - self.hopeless.get(n, 0)

        # worth waiting for, even if other things come first now: neither lost against nor out of reach
        bosses = any(n[0] == "boss" and not self.hopeless.get(n) and c < 8000 for n, (c, _) in best.items())
        for n, rooms in self.w.frontiers(best).items():
            room = self.w.rom.door(n[1]).dest
            if bosses and self.w.statue_room(room):
                continue  # they wait for all of them
            v = min(3000, 300 * rooms) - self.hopeless.get(("frontier", room, *self.gear()), 0)
            if v > 0 and room != self.g.room and safe(n):
                opts.append((best[n][0] - v, n))
        for n, (c, _) in best.items():
            if n[0] == "item":
                v = self.item_value(self.w.items[n[1]])
            elif n[0] == "boss":
                v = boss_value(n)
            elif n[0] == "secret" and self.g.u16(0x9CE) > 1:
                v = 5000 - self.hopeless.get(self.as_now(n), 0)
            else:
                continue
            if not safe(n):
                continue
            opts.append((c - v, n))
            if v >= 4 * c:
                near.append((c * (0.4 if n[0] == "boss" else 1), n))
        if not opts:  # nothing to gain in sight: look at rooms not seen yet
            opts = [(c, n) for n, (c, _) in best.items() if n[0] == "door" and self.w.rom.door(n[1]).dest not in self.seen and safe(n)]
        return min(near) if near else min(opts) if opts else None

    def weapons(self, supers=False, pbs=False):
        """HUD items the search may select, as a bit mask (1: beam only). Rare ammunition only on request."""
        g = self.g
        m = 1 | 2 * bool(g.u16(0x9C6)) | 4 * bool(supers and g.u16(0x9CA)) | 8 * bool(pbs and g.u16(0x9CE))
        t, bts = g.tiles()
        ride = any(g.u16(0xF78 + 64 * k) and self.w.rom.u16(0xA0, g.u16(0xF78 + 64 * k) + 0x1A) in (0x8005, 0x8014) for k in range(32))
        m |= 16 * bool(g.items & 0x4000 and (ride or ((t == 0xE) | (t == 0xA) & (bts == 3)).any()))  # something to grapple
        return m

    AMOUNTS = (0x9C2, 0x9C6, 0x9CA, 0x9CE)  # health, missiles, supers, power bombs
    LIMITS = (0x9C4, 0x9C8, 0x9CC, 0x9D0)

    def low(self):
        if self.g.countdown:
            return False
        g = self.g
        if g.hp < max(min(300, 0.45 * g.u16(0x9C4)), min(0.5 * g.u16(0x9C4), 2 * sum(self.losses[-5:]))):  # some regions take much in every room
            return True
        # Nobody turns back for a few missiles in the middle of burning rooms.
        return g.u16(0x9C6) + 5 * g.u16(0x9CA) < min(5, g.u16(0x9C8)) and not self.w.hot(self.w.rooms[g.room])

    def close(self, cost, steps):
        """Whether a goal is so close that turning back for health would cost more than it saves."""
        toll = sum(self.losses[-5:]) / max(1, len(self.losses[-5:]))  # of a room, to be paid there and back
        return self.g.hp > 60 and cost < 100 or self.g.hp > max(90, 2 * steps * toll) and steps <= 3

    def lacking(self, want):
        """The part of want = (health, missiles, supers, power bombs) that Samus could carry but does not have."""
        g = self.g
        want = [min(w, g.u16(m)) for w, m in zip(want, self.LIMITS)]
        return [w if w > g.u16(a) else 0 for w, a in zip(want, self.AMOUNTS)]

    def drops_missing(self, want, room):
        """How many visits' worth of drops of this room are missing, 9 at most per kind."""
        g, d = self.g, self.w.drops(room)
        gain = (0 if self.w.hot(room) else 5 * d[0] + 20 * d[1], 2 * d[2], d[4], d[5])
        return sum(min(9, (w - g.u16(a)) / max(q, 0.01)) for w, a, q in zip(self.lacking(want), self.AMOUNTS, gain) if w)

    def farm(self, want):
        """Kill enemies in this room for what is wanted, one drop at a time. Returns True if it was worth it."""
        g, before, t = self.g, [self.g.u16(a) for a in self.AMOUNTS], time.time()
        while any(lack := self.lacking(want)):
            if not any(g.u16(0xF78 + 64 * k) and 0 < g.u16(0xF8C + 64 * k) < 2000 for k in range(32)):
                break
            full = [m if m > g.u16(a) else 0 for a, m in zip(self.AMOUNTS, map(g.u16, self.LIMITS))]
            for _ in range(2):  # luck decides: short tries beat a long one; any drop is welcome
                r = g.run_search("refill", 1, rect=full, seconds=4, solutions=2, extra=0.3, hurt_seconds=1, w_hurt=0.8, w_damage=20.0, weapons=1,
                                 w_kill=0.05, acts=dict(fight=4, shoot=3))
                if r.found:
                    break
            if r.n_inputs:
                g.settle()  # an item box may be open
            if not r.found:
                break
        got = [g.u16(a) - b for a, b in zip(self.AMOUNTS, before)]
        self.say(f"  FARM in {g.room:04X} for {lack}: got {got} in {time.time() - t:.0f}s, frame {len(g.inputs)}")
        worth = sum(v / w for v, w in zip(got, want) if w) > 0.12
        self.barren[g.room] = 0 if worth else self.barren.get(g.room, 0) + 1
        return worth

    def stock(self, want, limit=240, enough=None, reach=1500, done=None):
        """Collect health and ammunition: here, at stations and in rooms with good drops. True if complete.

        enough: what will do if nothing is close by. reach: how far to go for it.
        done: whether part of it is as good as all."""
        g, w, t = self.g, self.w, time.time()
        if self.stocking or g.countdown:  # the clock does not wait
            return False
        self.stocking, fails = True, {}
        state, n_in, seen, opened, scenes = g.save(), len(g.inputs), set(self.seen), copy.deepcopy(w.opened), self.scenes
        worth = lambda: sum(min(1, g.u16(a) / v) for a, v in zip(self.AMOUNTS, want) if v)
        before = worth()
        try:
            for _ in range(30):
                if self.g.won:
                    return True
                if not any(self.lacking(want)) or done and done():
                    self.save("stocked")
                    return True
                if time.time() - t > limit:
                    break
                kinds = sum(map(bool, self.lacking(want)))
                if fails.get(g.room, 0) < 2 and self.drops_missing(want, w.rooms[g.room]) < 9 * kinds:
                    if not self.farm(want):
                        fails[g.room] = fails.get(g.room, 0) + 1
                    if not any(self.lacking(want)):
                        continue
                if enough and enough():
                    return True
                best, opts = w.explore(max_cost=reach, unlocked=any(self.lacking((0,) + tuple(want[1:])))), []
                lack = self.lacking(want)
                for n, (c, _) in best.items():
                    if n[0] == "station":
                        kind = w.stations[n[1:]]
                        helps = kind == "ship" or kind in ("energy", "fog") and lack[0] or kind == "missile" and lack[1]
                        if helps:
                            opts.append((c + self.hopeless.get(n, 0) + (0 if kind == "ship" else 100 * sum(map(bool, lack)) - 100), n))
                    elif n[0] == "door":
                        room = w.rooms[w.rom.door(n[1]).dest]
                        miss = self.drops_missing(want, room)
                        if fails.get(room.ptr, 0) < 2 and miss < 9 * kinds:
                            opts.append((c + 60 * miss + 200 * fails.get(room.ptr, 0) + 100 * min(self.barren.get(room.ptr, 0), 5), n))
                if not opts or enough and min(opts)[0] > 300:
                    break
                cost, node = min(opts)
                path = w.path(best, node)
                self.say(f" STOCK {lack}: {node[0]} {w.rom.door(node[1]).dest if node[0] == 'door' else node[1]:04X} score {cost:.0f} steps {len(path)}")
                for i, n in enumerate(path):
                    if i and w.boss(w.rooms[g.room]) and self.boss_awake():
                        return False  # nothing to be had before that is beaten
                    step = self.step_station if n[0] == "station" else self.step_door
                    if not self.guarded(step, n, ("at",) if i == 0 else path[i - 1], 20):
                        if n[0] == "door":
                            fails[w.rom.door(node[1]).dest if node[0] == "door" else 0] = 2
                        break
            return not any(self.lacking(want))
        finally:
            self.stocking = False
            if not g.won and worth() < before - 0.05 and self.scenes == scenes:  # it cost more than it brought: undo it
                self.say(f"  STOCK undone: {[g.u16(a) for a in self.AMOUNTS]}")
                g.load(state)
                del g.inputs[n_in:]
                self.seen, w.opened = seen, opened

    def guarded(self, step, node, prev, seconds):
        """Run one step. Undo it if Samus died; try again if it cost most of her health."""
        g = self.g
        before, n_in, hp0 = g.save(), len(g.inputs), g.hp
        best, scenes = None, self.scenes
        for _ in range(3):
            began = time.time()
            ok = step(node, prev, seconds)
            if g.won or ok and self.scenes > scenes:  # a scene costs what it costs
                return True
            dead = g.hp == 0 or not g.alive() and g.gs != 0xC
            if best and not ok:  # an earlier try got through
                break
            if not dead and (not ok or self.w.burnt.get(node) or g.hp > 0.25 * g.u16(0x9C4) or g.hp > 0.6 * hp0):
                return ok
            if ok and not dead and node[0] == "boss" and g.hp > 60:
                return ok  # health is found again faster than a boss is beaten again
            if ok and not dead and g.hp > 60 and time.time() - began > 40:
                return ok  # and faster than this way is found again
            if dead:
                self.say("  died, rewinding", g.info())
            elif best is None or g.hp > best[0]:
                best = (g.hp, g.save(), g.inputs[n_in:])
            g.load(before)
            del g.inputs[n_in:]
        if not best:
            return False
        g.load(best[1])
        g.inputs += best[2]
        return True

    def step_home(self, node, prev, seconds):
        """Leave the way the game began, up the shaft Samus came down, and wait until she has landed elsewhere."""
        g, room = self.g, self.g.room
        w = self.w.rooms[room].w * 16
        y, x = self.start
        r = g.run_search("state", 0x20, targets=[y * w + x + k for k in (-1, 0)], seconds=seconds)
        self.say(f"  LEAVE {room:04X}", describe(r), g.info())
        for _ in range(4000):
            if not r.found or g.gs == 8 and g.room != room and g.in_control():
                break
            g.play(0, 5)
        return bool(r.found)

    def step_station(self, node, prev, seconds):
        g, kind = self.g, self.w.stations[node[1:]]
        room, x, y = self.w.rooms[node[1]], node[2], node[3]
        w = room.w * 16
        if kind == "ship":
            r = g.attempts("region", 1, rect=(x * 16 - 4, y * 16 + 8, x * 16 + 5, y * 16 + 18), targets=[y * w + x], seconds=seconds)
            if r.found:
                g.play(0, 30)
                g.play(DOWN, 12)
                g.play(0, 300)
                g.settle()  # or until the ending has begun
                if g.won:
                    self.say("THE END", g.info())
                    return True
        elif kind == "fog":
            r = g.attempts("region", 0, rect=(x * 16 - 8, y * 16 - 24, x * 16 + 24, y * 16 + 16), targets=[y * w + x], seconds=seconds, weapons=1)
            hp = 0
            while r.found and hp < g.hp < g.u16(0x9C4):
                hp = g.hp
                g.play(0, 60)
        else:
            want = (g.u16(0x9C4), 0) if kind == "energy" else (0, g.u16(0x9C8))
            solid = g.tiles()[0].ravel() == 8  # two machines side by side are open on one side each
            left, right = (not solid[y * w + x + k] for k in (-2, 2))
            r = g.attempts("region", 2, rect=(x * 16 + (-24 if left else 24), y * 16 - 32, x * 16 + (40 if right else -8), y * 16 + 32),
                           targets=[y * w + x + k for k, ok in ((-2, left), (2, right)) if ok or left == right], seconds=seconds)
            if r.found:
                g.play(LEFT if g.x > x * 16 + 8 else RIGHT, 60)
                for i in range(100):  # the refill arrives after a message box
                    if (g.hp >= want[0] if want[0] else g.u16(0x9C6) >= want[1]):
                        break
                    g.play(A if i % 16 == 15 else 0, 4)
                g.settle()
        self.say(f"  REFILL {kind} in {room.ptr:04X}", describe(r), g.info())
        if not r.found or g.hp < g.u16(0x9C4) and kind != "missile":
            self.hopeless[node] = self.hopeless.get(node, 0) + 1500
        else:
            self.save("refill")
        return bool(r.found)

    def boss_awake(self):
        g = self.g
        return any(g.u16(0xF78 + 64 * k) and g.u16(0xF8C + 64 * k) >= 700 for k in range(8))

    def fight(self, bit, slot, limit=400, guard=False, retreat=False):
        """Wear a boss down in stages. Each one keeps the cheapest of several ways to hurt it; a stage
        that finds none rewinds the fight by one stage, later by two, four, and so on. Gives up after limit seconds
        without progress. retreat: also when it costs Samus much more of her health than the boss of its own.
        guard: something that stands still and may be replaced by the next one once dead."""
        g, t = self.g, time.time()
        at = 0xF8C + 64 * slot
        x = g.s16(at - 0x12)
        away = 1 if x > g.x else -1
        push = away * x if g.u16(at) == 0x7FFF else 0  # cannot be killed by shots, only driven back
        left = lambda: (2000 - away * g.s16(at - 0x12) + push if push else
                        0 if guard and g.s16(at - 0x12) != x else g.health(slot))
        if guard:
            self.approach(slot)
        total = 480 if push else left()
        hp0 = g.hp
        trail, fails, weak, lowest, slow = [(g.save(), len(g.inputs))], 0, (0, 0, 0), left(), False
        redone = bursts = 0
        while left() and not g.boss_bits(bit >> 8) & bit & 0xFF:
            losing = retreat and hp0 and not push and g.hp / hp0 < left() / total - 0.3
            if losing and redone < 3 and len(trail) > 1:  # perhaps that was one unlucky stretch
                redone += 1
                trail.pop()
                g.load(trail[-1][0])
                del g.inputs[trail[-1][1]:]
                lowest = left()
                continue
            if time.time() - t > limit or losing:
                g.load(trail[0][0])
                del g.inputs[trail[0][1]:]
                return False
            hp = left()
            scarce = not push and hp / 100 > 0.4 * (g.u16(0x9C6) + 3 * g.u16(0x9CA))  # every missile counts
            bite = total // (12 + 12 * fails)
            slow = slow or scarce and fails > 0
            if slow and not push:  # hit by hit: the beam takes time, and the boss may be in reach only now and then
                bite = min(bite, 90)
            r = g.run_search("boss", bit, fight=1, seconds=20 + 5 * fails, solutions=12, extra=4, hurt_seconds=6,
                             stage=max(0, hp - max(1, bite)), w_boss=80 / max(total, 1), weapons=self.weapons(True), enemy_slot=slot, push=push,
                             w_frame=-0.01, w_ammo=60.0 if scarce and not fails else 20.0, w_damage=40.0, weak=weak, acts=dict(fight=6, shoot=3, morph=0.1, elevator=0))
            self.say(f"  BOSS in {g.room:04X} hp {hp} -> {left()}", describe(r), f"hp={g.hp} mis={g.u16(0x9C6)} sup={g.u16(0x9CA)}")
            if r.found and not left() and bursts < 5 and self.burst():  # keep more of a distance
                bursts += 1
                del trail[max(1, len(trail) - bursts):]
                g.load(trail[-1][0])
                del g.inputs[trail[-1][1]:]
                continue
            if r.found:
                seen = g.weak_spot(*trail[-1], slot)
                if seen[2] and (weak[2] in (0, 1, seen[2]) or fails):  # do not swap a part that works for another
                    weak = seen
                trail.append((g.save(), len(g.inputs)))
                if left() < lowest:
                    lowest, fails, t = left(), 0, time.time()
            elif push and self.dying(bit):
                return True
            else:
                fails += 1
                del trail[max(1, len(trail) - max(1, 2 ** fails // 4)):]  # 1, 1, 2, 4, 8 stages back
                g.load(trail[-1][0])
                del g.inputs[trail[-1][1]:]
        return True

    def burst(self):
        """Whether something that has just died is about to hurt Samus badly."""
        g = self.g
        state, hp = g.save(), g.hp
        g.step(0, 30)
        hurt = hp - g.hp > 0.2 * g.u16(0x9C4) or g.gs == 0x1B
        g.load(state)
        return hurt

    def approach(self, slot, seconds=10):
        """Get within easy range of an enemy without wasting ammunition on the way."""
        g, w = self.g, self.w.rooms[self.g.room].w * 16
        x, y = g.s16(0xF7A + 64 * slot), g.s16(0xF7E + 64 * slot)
        tiles, room = g.tiles()[0], self.w.rooms[g.room]
        at = [min(max(g.y >> 4, 0), tiles.shape[0] - 1) * w + min(max(g.x >> 4, 0), w - 1)]
        dist = self.w.flood(room, at, True)

        def clear(r, c):  # nothing solid between there and a tile or two before the enemy
            n = max(abs(r * 16 + 8 - y), abs(c * 16 + 8 - x)) // 8
            line = [(int(r * 16 + 8 + (y - r * 16 - 8) * k / n) >> 4, int(c * 16 + 8 + (x - c * 16 - 8) * k / n) >> 4) for k in range(max(1, n - 5))]
            return all(tiles[p] in (0, 1, 2, 5) for p in line)

        spots = [(dist[r * w + c], r, c) for r in range(1, tiles.shape[0]) for c in range(w)
                 if tiles[r, c] == 0 and 48 <= max(abs(r * 16 + 8 - y), abs(c * 16 + 8 - x)) <= 150 and
                 min(abs(r * 16 + 8 - y), abs(abs(r * 16 + 8 - y) - abs(c * 16 + 8 - x))) <= 12 and clear(r, c)]
        if not spots or min(spots)[0] >= 59000 or min(spots)[0] < 2:
            return
        _, r, c = min(spots)
        kw = dict(rect=(c * 16 - 8, r * 16 - 16, c * 16 + 24, r * 16 + 24), targets=[r * w + c])
        r = g.attempts("region", 0, **kw, seconds=seconds, tries=2, weapons=1)
        if not r.found and dist[at[0]] < 59000:
            r = g.run_up("region", 0, **kw, weapons=1)
        self.say(f"  approached {x},{y}", describe(r), f"hp={g.hp} mis={g.u16(0x9C6)}")

    def guards(self, main):
        """Slots of the things in the way that have to be shot down, closest first."""
        g = self.g
        return sorted((k for k in range(16) if k not in main and g.u16(0xF78 + 64 * k) and 500 <= g.u16(0xF8C + 64 * k) < 30000),
                      key=lambda k: abs(g.s16(0xF7A + 64 * k) - g.x))

    def clear(self, seconds=6):
        """Kill the room's enemies one at a time, as far as its doors ask for it."""
        g, fails = self.g, 0
        strong = lambda: [k for k in range(32) if g.u16(0xF78 + 64 * k) and 400 <= g.health(k) <= 1000 and not g.u16(0xF86 + 64 * k) & 0x4000]  # others come back
        while (left := g.u16(0xE52) - g.u16(0xE50)) > 0 and fails < 6 and strong():
            r = g.run_search("kills", g.u16(0xE50) + 1, kill=1, seconds=seconds * (1 + fails), solutions=3, extra=1, hurt_seconds=4, w_ammo=10.0,
                             weapons=self.weapons(True, fails > 0), acts=dict(fight=3, shoot=2))
            self.say(f"  KILL in {g.room:04X}, {left} left", describe(r), f"hp={g.hp} mis={g.u16(0x9C6)} sup={g.u16(0x9CA)}")
            fails = 0 if r.found else fails + 1
            if fails and (foes := strong()) and self.fight(0, foes[(fails - 1) % len(foes)], limit=60):  # too much to do at one go
                self.save("kill")
                fails = 0
        return fails < 6

    def formidable(self):
        """Slots of enemies in the room as strong as a last boss, if the game itself counts one of them as a boss."""
        g = self.g
        kinds = {g.u16(0xF78 + 64 * k) for k in range(8)} - {0}
        if g.countdown or not any(self.w.rom.u16(0xA0, e + 0x10) for e in kinds):  # the boss number of its kind
            return []
        main = [k for k in range(8) if g.u16(0xF78 + 64 * k) and 3000 <= g.u16(0xF8C + 64 * k) < 30000]
        return main if sum(g.u16(0xF8C + 64 * k) for k in main) >= 10000 else []

    def last_stand(self):
        """Fight a boss that no lock or save flag tells about: shoot down what stands before it, fetch
        ammunition when it runs short, then beat every form. False if there is none here, or it is too strong."""
        g = self.g
        main = self.formidable()
        if self.w.boss(self.w.rooms[g.room]) or not main or self.stands > 12:
            return False
        state = g.save()
        g.step(0, 60)
        gone = not self.formidable()  # what is left of a boss just beaten
        g.load(state)
        if gone:
            return False
        self.stands += 1
        full = (int(0.78 * g.u16(0x9C4)), int(0.9 * g.u16(0x9C8)), 0, 0)
        while guards := self.guards(main):
            if g.u16(0x9C6) < 15 and self.stock(full, limit=120):
                return True  # come back with more
            if not self.fight(0, guards[0], limit=60, guard=True):
                return bool(self.stock(full, limit=120))
            self.save("guard")
            g.play(0, 20)
        if g.u16(0x9C6) < full[1] - 10 and self.stock(full, limit=120):
            return True
        slot = min(main, key=lambda k: g.u16(0xF8C + 64 * k))  # the part that can die
        start, n = g.save(), len(g.inputs)
        self.approach(slot)
        while self.fight(0, slot, limit=100):
            self.save("form")
            if not self.next_form(slot):
                break
        if g.u16(0xF8C + 64 * slot):
            g.load(start)
            del g.inputs[n:]
            return self.stands < 6  # plan and try again
        if not g.countdown:
            self.watch()
        return True

    def next_form(self, slot, seconds=20):
        """Get to the moment a beaten boss is up again with full health, or is gone: by doing nothing if that
        is survivable, as in a scene, else by staying out of trouble. False if nothing happens."""
        g = self.g
        start, n = g.save(), len(g.inputs)
        back = lambda: g.u16(0xF8C + 64 * slot) >= 1000 and g.u8(0xA1F) != 0x1B  # not held by a scene
        for _ in range(900):
            if back() or not 0 < g.hp < 2000 or not g.alive():
                break
            g.play(0, 10)
            if g.countdown:  # that was the last one
                return False
        idle = back() and g.hp > 0
        if idle and g.hp > 0.3 * g.u16(0x9C4):
            self.say(f"  next form in {g.room:04X} after waiting, hp={g.hp} boss={g.u16(0xF8C + 64 * slot)}")
            return True
        g.load(start)
        del g.inputs[n:]
        r = g.run_search("rise", 1000, fight=1, seconds=seconds, solutions=6, extra=2, hurt_seconds=5, w_boss=0.0, enemy_slot=slot,
                         w_frame=-0.03, w_damage=40.0, w_ammo=20.0, weapons=1, acts=dict(fight=2))
        self.say(f"  next form in {g.room:04X}", describe(r), f"hp={g.hp} boss={g.u16(0xF8C + 64 * slot)}")
        return bool(r.found)

    def dying(self, bit, limit=3000):
        """See whether the boss dies by itself, with Samus waiting or walking to one end of the room (some
        go on only once she comes near). If not, go back in time."""
        g = self.g
        s, n = g.save(), len(g.inputs)
        for way in (0, 0x200, 0x100):
            stop = None  # where walking on hurts
            for _ in range(4):
                hp = g.hp
                for _ in range(limit // 5):
                    there = stop is not None and (g.x <= stop if way == 0x200 else g.x >= stop)
                    g.play(0 if there else way, 5)
                    if g.boss_bits(bit >> 8) & bit & 0xFF:
                        return True
                    if not g.alive() and g.gs != 0xC or g.hp < hp - 5:
                        break
                hurt, x = g.hp < hp - 5, g.x
                g.load(s)
                del g.inputs[n:]
                if not hurt or not way:
                    break
                stop = x + (30 if way == 0x200 else -30)
        return False

    def step_boss(self, node, prev, seconds):
        g, room = self.g, self.w.rooms[self.g.room]
        bit = self.w.boss(room)
        if not bit:
            return True
        for _ in range(60):  # let it appear
            slot = max(range(8), key=lambda k: g.u16(0xF8C + 64 * k) * (g.u16(0xF78 + 64 * k) != 0))
            if g.u16(0xF8C + 64 * slot) >= 200:
                break
            g.play(0, 10)
        self.prepared = 0
        self.save(f"before{room.ptr:04X}")
        way_back = self.outside if self.outside and self.outside[0] == room.ptr else None
        if not self.fight(bit, slot, limit=150 if way_back else 400, retreat=bool(way_back)):
            self.hopeless[node] = self.hopeless.get(node, 0) + 5000
            if way_back:  # too strong for now: back to before its door, and look for something that helps first
                _, door, state, n = way_back
                g.load(state)
                del g.inputs[n:]
                self.hopeless[node] += 3000  # no worse than an item out of reach; forgotten once she has found new equipment
                self.w.penalty[g.room, None, door] = self.w.penalty.get((g.room, None, door), 0) + 5000
                self.outside = None
                self.lost.add((room.ptr, *self.arms()))
                self.say(f"  {room.ptr:04X} is too strong for now, back to {g.room:04X}", g.info())
                self.save("retreat")
            return False
        self.outlast(bit, room.w * 256)
        g.settle()
        if g.hp:
            self.save(f"boss{room.ptr:04X}")
        return bool(g.boss_bits(bit >> 8) & bit & 0xFF)

    def outlast(self, bit, width):
        """A boss without health may still rage for a while. Wait for its end, or hop about if waiting
        costs health, in the part of the room where that costs least."""
        g = self.g
        start, n, best = g.save(), len(g.inputs), None
        for at in (None, 0.5, 0.35, 0.65, 0.2, 0.8):
            g.load(start)
            del g.inputs[n:]
            hp, over = g.hp, False
            for i in range(400):
                over = bool(g.boss_bits(bit >> 8) & bit & 0xFF)
                if over or not g.hp or g.gs not in (8, 0xC, 0x1B):
                    break
                g.play(0 if at is None else (LEFT if g.x > at * width else RIGHT) | (A if i % 12 < 8 else 0), 5)
            if best is None or (over, g.hp) > best[0]:
                best = (over, g.hp), g.save(), g.inputs[n:]
            if over and g.hp > 0.8 * hp:
                break
        g.load(best[1])
        g.inputs[n:] = best[2]

    def ammo_way(self, tiles, kw):
        """Allow supers or power bombs if the way to the tiles needs them. None: out of them, plan again."""
        g, (sup, pb) = self.g, self.w.ammo_needed(tiles)
        if not sup and not pb:
            return kw
        for need, at in ((sup, 0x9CA), (pb, 0x9CE)):
            if need and not g.u16(at):
                return None
        mask = kw.get("weapons", 0) | self.weapons(sup, pb)
        return dict(kw, weapons=mask, w_ammo=min(kw.get("w_ammo", 4.0), 10.0), acts=dict(kw.get("acts", {}), weapon=1.5, shoot=4))

    def shoot_open(self, p, at, seconds):
        """Shoot at a coloured door until it opens. None if there is not enough ammunition to be had."""
        g, w, cost = self.g, self.w, self.w.key_cost(p)
        if isinstance(p, Statue) and w.broken(w.rooms[g.room], p):
            return True
        if not w.key(p, True):
            return None if not self.stock((0,) + cost, done=lambda: w.key(p, True)) else False
        if isinstance(p, Statue):
            ok = self.fight(0, p.slot, limit=60, guard=True)
            g.play(0, 30)
            return ok
        r = g.attempts("event", DOOR_BITS + (p.arg & 0xFF), targets=at, seconds=seconds, lock_arg=p.arg, w_ammo=60.0,
                       weapons=self.weapons(not cost[0] or g.u16(0x9C6) < 5, p.id < 0xC872), acts=dict(weapon=1.5, shoot=4))
        self.say(f"  DOOR at {p.x},{p.y} in {g.room:04X}", describe(r), f"hp={g.hp}")
        if r.found:
            g.play(0, 60)  # it takes a moment to open
            g.settle()
        return bool(r.found)

    def step_link(self, it, near, seconds):
        ok = self.unlock(near, seconds) and self.shoot_open(it["plm"], near, seconds)
        if ok:
            # An open door may help elsewhere, but not where she failed again and again.
            self.w.penalty = {k: v for k, v in self.w.penalty.items() if v < 1000 or self.failed.get((k[0], k[2]), 0) > 3}
            self.save(it["kind"])
        else:
            self.hopeless[it["id"]] = self.hopeless.get(it["id"], 0) + (1000 if ok is False else 3000)
        return bool(ok)

    def unlock(self, tiles, seconds):
        """Open the doors inside this room that bar the easy way to the tiles. False: plan again."""
        g, w, room = self.g, self.w, self.w.rooms[self.g.room]
        for _ in range(6):
            doors = w.inner(room)
            g.locked = room.ptr, [v for _, t in doors for v in t]
            if not doors:
                return True
            near = w.flood(room, w.here(room), True, shut=True)
            hurry = self.stocking or bool(self.barren.get(("inner", room.ptr)))  # no going away for ammunition
            round_, through = (int(d[tiles].min(initial=60000)) for d in (near, w.flood(room, w.here(room), True, now=hurry)))
            if round_ < 59000 and round_ < through + 25:
                return True
            far, wide = w.flood(room, tiles, True), room.w * 16
            beside = lambda d, t: min(int(d[v + k]) for v in t for k in (-1, 1, -wide, wide) if 0 <= v + k < d.size)
            ways = [(beside(near, t) + beside(far, t), k) for k, (p, t) in enumerate(doors) if w.key(p, round_ < 59000 and hurry) and beside(near, t) < 59000]
            if not ways or min(ways)[0] >= 59000:
                return True  # something else is in the way
            p, at = doors[min(ways)[1]]
            g.locked = room.ptr, [v for q, t in doors if q is not p for v in t]
            if w.grey(p):
                if not self.clear():
                    return False
                ok = g.attempts("event", DOOR_BITS + (p.arg & 0xFF), targets=at, seconds=seconds, weapons=self.weapons(), acts=dict(shoot=4)).found
            else:
                ammo, ok = w.key(p, True), self.shoot_open(p, at, seconds)
                if not ammo:
                    if ok is None:
                        self.barren["inner", room.ptr] = True  # the long way round, then, if there is one
                    return False
            if not ok:
                g.locked = room.ptr, [v for _, t in doors for v in t]
                return round_ < 59000
        return True

    def watch(self, limit=90):
        """Wait up to limit seconds of the game for a way to open by itself in this room."""
        g = self.g
        key = ("frontier", g.room, *self.gear())
        self.hopeless[key] = self.hopeless.get(key, 0) + 3000
        if self.w.hot(self.w.rooms[g.room]):
            return
        start, n = g.save(), len(g.inputs)
        look = lambda: g.tiles()[0].copy()
        first = last = look()
        room, quiet, changed = g.room, 0, False
        for _ in range(limit):
            g.play(0, 50)
            if g.countdown:
                self.say(f"  a countdown started in {g.room:04X}", g.info())
                self.save("countdown")
                return
            now = look()
            if g.room != room or now.shape != first.shape:  # she dropped out through a door: that is no way to wait
                changed = False
                break
            quiet, last = 0 if (now != last).any() else quiet + 1, now
            changed = ((first != 0) & (now == 0)).any() and g.hp
            if not g.alive() or (changed and quiet >= 5):
                break
        self.say(f"  waited in {room:04X}:", "it changed" if changed else "nothing happened", g.info())
        if changed:
            self.save(f"changed{room:04X}")
        else:
            g.load(start)
            del g.inputs[n:]

    def endure(self, node, xs, kw, limit=70):
        """Go as near to a door as possible and push on for limit seconds of the game, whatever happens: a
        scene may be holding Samus back. True if she gets through the door after that."""
        g, room = self.g, self.g.room
        start, n = g.save(), len(g.inputs)
        g.goto_door(node[1], by=g.run_search, seconds=5, partial=True, **kw)
        way, hp, x = 0x200 if xs.min() < g.x else 0x100, g.hp, None
        for _ in range(limit):
            if g.alive() and g.room == room and 0 < g.hp < 2000:
                held, x = x is not None and abs(g.x - x) < 8, g.x
                g.play(way | 0x80 * held, 35)  # nothing but a step on the floor may hold her back, too
                g.play(way, 15)
        if g.gs == 8 and g.room == room and 0 < g.hp < 2000:
            r = g.goto_door(node[1], seconds=10, tries=2, **dict(kw, w_hurt=0.1))
            if r.found:
                self.say(f"  endured a scene in {room:04X}, hp {hp} -> {g.hp}")
                self.save(f"endured{room:04X}")
                self.scenes += 1
                return True
        g.load(start)
        del g.inputs[n:]
        return False

    def as_now(self, node):
        """A room together with the state it is in: what failed before some event may work after it."""
        s = self.w.state(self.w.rooms[node[1]])
        return node, s.cond, s.arg

    def step_secret(self, node, prev, seconds):
        """See whether a power bomb brings about what this room is waiting for."""
        g, event = self.g, self.w.secrets()[node[1]]
        g.settle(mash=False)
        key = self.as_now(node)
        self.hopeless[key] = self.hopeless.get(key, 0) + 9000
        start, n = g.save(), len(g.inputs)
        for _ in range(6):
            if g.u16(0x9D2) == 3:
                break
            g.play(0x2000, 3)
            g.play(0, 3)
        for b, frames in ((0, 40), (0x400, 6), (0, 6), (0x400, 6), (0, 12), (0x40, 4), (0, 30)):
            g.play(b, frames)
        for i in range(120):
            if g.event(event):
                break
            g.play(0x80 if i % 3 == 0 else 0, 10)  # some wait for a button
        found = bool(g.event(event))
        self.say(f"  SECRET {event} of {g.room:04X}: {found}", g.info())
        if found:
            g.settle(mash=False)
            self.save("secret")
        else:
            g.load(start)
            del g.inputs[n:]
        return found

    def shut_off(self, tiles):
        """Whether nothing Samus can do by herself leads to the tiles, as the room is now."""
        room = self.w.rooms[self.g.room]
        return self.w.flood(room, self.w.here(room), True)[tiles].min(initial=60000) >= 59000

    def let_go(self, normal):
        """Wait until the statue is done and the buttons move Samus again."""
        for _ in range(300):
            if self.g.u16(0xA42) == normal or self.g.gs != 8:
                break
            self.g.play(0, 10)

    def sit_in_hand(self, seconds):
        """Some statues hold out a hand; once Samus lies in it as a ball they carry her on and open the way."""
        g = self.g
        t, bts = g.tiles()
        normal = g.u16(0xA42)  # what moves Samus while the buttons do
        kind = 8 if self.w.rom.u16(0x94, 0x9149) == 0xD6DA else 0x80  # Ascent has it elsewhere
        hands = np.argwhere((t == 0xB) & (bts == kind))
        free = self.w.free_hand(self.w.state(self.w.rooms[g.room]))
        if free and not len(hands) and g.items & 4 and t[free[1], free[0]]:
            r = g.break_block(*free, seconds=seconds, weapons=self.weapons(), acts=g.BALL)
            self.say(f"  UNCOVER the hand in {g.room:04X} at {free}", describe(r))
            if r.found:
                for _ in range(12):
                    if g.u16(0xA42) == normal:
                        g.play(0, 10)
                t, bts = g.tiles()
                if not t[free[1], free[0]] or g.u16(0xA42) != normal:  # she fell right into it
                    self.let_go(normal)
                    self.save("carried")
                    return True
                hands = np.argwhere((t == 0xB) & (bts == kind))
        if not len(hands) or not g.items & 4:
            return False
        y, x = (int(v) for v in hands[0])
        r = g.attempts("region", 3, rect=[16 * x - 8, 16 * y - 24, 16 * x + 24, 16 * y + 8], targets=[(y - 1) * t.shape[1] + x],
                       seconds=seconds, weapons=self.weapons(), acts=dict(morph=2))
        self.say(f"  HAND in {g.room:04X} at {x},{y}", describe(r))
        if r.found:
            g.play(0, 60)
            for way in (0x100, 0x200) * 3:  # it only takes a ball that has rolled the right way
                if g.gs != 8 or g.tiles()[0][y, x] != 0xB:
                    break
                g.play(way, 3)
                g.play(0, 30)
            still, last = 0, None
            while still < 60 and g.gs == 8:  # until she lies still again
                g.play(0, 10)
                still, last = still + 1 if (g.x, g.y) == last else 0, (g.x, g.y)
            self.let_go(normal)
            self.say("   ", g.info())
            self.save("carried")
        return bool(r.found)

    def set_off(self, seconds):
        """Break the first block of a row that falls to pieces by itself from there on."""
        g, w = self.g, self.w
        room = w.rooms[g.room]
        for p in w.rom.plms(w.state(room)):
            key = "chain", room.ptr, p.x, p.y
            if p.id != CHAIN or p.x >= room.w * 16 or p.y >= room.h * 16 or not g.tiles()[0][p.y, p.x] or self.barren.get(key, 0) > 2:
                continue
            at = [p.y * room.w * 16 + p.x]
            if g.tiles()[0][p.y, p.x] == 0xB or self.shut_off(at):  # nothing here can bring the speed boost to a given block
                continue
            ok = g.break_block(p.x, p.y, seconds=seconds, weapons=self.weapons()).found
            self.say(f"  CHAIN at {p.x},{p.y} in {room.ptr:04X}", "broken" if ok else "stays", g.info())
            if not ok:
                self.barren[key] = self.barren.get(key, 0) + 1
                continue
            last, still = None, 0
            while still < 4 and g.gs == 8 and g.alive():
                g.play(0, 15)
                now = g.tiles()[0].tobytes()
                still, last = still + 1 if now == last else 0, now
            self.save("chain")
            return True
        return False

    def from_below(self, room, idx):
        """A way out in the floor whose other side is a door in the ceiling back to here: (its door, the one back)."""
        w = self.w
        for k, d in enumerate(room.doors):
            tiles = w.exit_tiles(room, k)
            if k == idx or d.dest == room.ptr or not len(tiles) or not len({int(t) // (room.w * 16) for t in tiles}) == 1 or d.elevator:
                continue
            other = w.rooms.get(d.dest)
            for j, back in enumerate(other.doors if other else ()):
                at = w.exit_tiles(other, j)
                if back.dest == room.ptr and len(at) and len({int(t) // (other.w * 16) for t in at}) == 1 and abs(back.cap[0] - int(tiles[0]) % (room.w * 16)) < 4 \
                        and back.cap[1] > int(tiles[0]) // (room.w * 16) - 8:
                    return d.ptr, back.ptr
        return None

    def spark_through(self, down, up, node, seconds, kw):
        """Go down a room and come back in a shinespark, which carries on through the door."""
        g, w, start, n, seen, opened = self.g, self.w, self.g.save(), len(self.g.inputs), set(self.seen), copy.deepcopy(self.w.opened)
        r = g.goto_door(down, seconds=seconds / 2, tries=1, **kw)
        if r.found:
            room = w.rooms[g.room]
            i = next(i for i, d in enumerate(room.doors) if d.ptr == up)
            r.found = g.settle() and g.spark_up(w.exit_tiles(room, i), seconds, self.weapons(False, True)) and g.settle()
            if r.found:
                r = g.goto_door(node[1], seconds=seconds, tries=2, **kw)
        if not r.found:
            g.load(start)
            del g.inputs[n:]
            self.seen, w.opened = seen, opened
        return r

    def step_door(self, node, prev, seconds):
        g, w = self.g, self.w
        w.note_openings()
        room = w.rooms[g.room]
        idx = next((i for i, d in enumerate(room.doors) if d.ptr == node[1]), None)
        if idx is None:  # carried on to another room, as in the tube of Maridia
            return False
        lock, plm, kw = w.lock_cost(room, idx), w.lock(room, idx), dict(weapons=self.weapons(), w_ammo=60.0)
        if lock == w.KILL:
            if not self.clear():
                w.penalty[room.ptr, None, node] = w.penalty.get((room.ptr, None, node), 0) + 1000
                return False
            foes = [k for k in range(8) if g.u16(0xF78 + 64 * k) and 900 < g.u16(0xF8C + 64 * k) < 30000 and g.u16(0xE52) > g.u16(0xE50)]
            for slot in foes:  # tough guards are fought like bosses, one by one
                if not self.fight(0, slot, limit=150):
                    w.penalty[room.ptr, None, node] = w.penalty.get((room.ptr, None, node), 0) + 1000
                    return False
            kw = dict(kw, kill=1, acts=dict(fight=4))
        elif plm and w.grey(plm) and plm.arg >> 10 & 31 == w.STATUES:
            for _ in range(12):
                if g.goto_door(node[1], seconds=2, tries=1, weapons=1).found:
                    return True
                g.play(0, 240)
            w.penalty[room.ptr, None, node] = w.penalty.get((room.ptr, None, node), 0) + 1000
            return False
        elif plm and not w.grey(plm):
            if lock == 500:
                if self.stock((0,) + w.key_cost(plm), done=lambda: any(0 < k <= g.u16(a) for k, a in zip(w.key_cost(plm), self.AMOUNTS[1:]))):
                    return False  # plan again from here
                w.penalty[room.ptr, None, node] = w.penalty.get((room.ptr, None, node), 0) + 1000
                return False
            mis = w.key_cost(plm)[0]
            kw = dict(kw, lock_arg=plm.arg, weapons=self.weapons(not mis or g.u16(0x9C6) < 5, plm.id < 0xC872),
                      acts=dict(weapon=1.5, shoot=4))
        kw = self.ammo_way(w.exit_tiles(room, idx), kw)
        if kw is None:
            if self.stock((0, 0) + w.ammo_needed(w.exit_tiles(room, idx))):
                return False
            w.penalty[room.ptr, None, node] = w.penalty.get((room.ptr, None, node), 0) + 1000
            return False
        if self.shut_off(w.exit_tiles(room, idx)) and (self.sit_in_hand(seconds) or self.set_off(seconds)):
            return False
        if not self.unlock(w.exit_tiles(room, idx), seconds):
            w.penalty[room.ptr, None, node] = w.penalty.get((room.ptr, None, node), 0) + 1000
            return False
        if w.hot(room):
            seconds *= 0.5  # there is no health for long ways anyhow
        hp = g.hp
        alike = {(room.ptr, e, node) for e in [prev, *w.near_entries(room)]}  # no use to come in there instead
        fails = max(w.penalty.get((room.ptr, at, node), 0) for at in (None, prev)) // 1000
        if fails or g.u16(0x9CE) > 1 and (g.tiles()[0] == 0xF).any():
            # the way that needs no ammunition may be too hard, and bombs only reach so far
            kw = dict(kw, weapons=kw["weapons"] | self.weapons(True, True), w_ammo=min(kw["w_ammo"], 10.0))
        blasts = self.needs_bombs(w.exit_tiles(room, idx))
        walk = lambda: g.goto_door(node[1], bombs=blasts, seconds=seconds, tries=3 + (fails > 0), first=3 * (fails > 0), **kw)
        run = lambda: g.goto_door(node[1], by=g.run_up, seconds=seconds, **dict(kw, weapons=kw["weapons"] | self.weapons(False, True)))
        ways = [walk]
        if g.items & 0x2000 and not room.doors[idx].elevator:
            t, bts = g.tiles()  # blocks in the way that only a boosted run breaks?
            brief = lambda: g.goto_door(node[1], seconds=seconds / 2, tries=2, **kw)  # they may not be in the way at all
            below = self.from_below(room, idx)
            spark = lambda: self.spark_through(*below, node, seconds, kw)
            dist = w.flood(room, w.exit_tiles(room, idx), True)
            lifts = g.lifts(dist, 9999) if not g.items & 0x200 else []
            if lifts and not g.race() and not self.stocking and self.strained.get(node, 0) < 2:  # shinesparks cost health
                left, top, _, _, path, shoot = lifts[0]
                need = min(6 * (path[-1][1] - top) * (1 + bool(shoot)) + g.spark_end, int(0.9 * g.u16(0x9C4)))
                if g.hp < need:
                    self.strained[node], n = self.strained.get(node, 0) + 1, len(g.inputs)
                    self.stock((need, 0, 0, 0))
                    if len(g.inputs) != n:
                        return False  # plan again from here
            lift = [lambda: g.goto_door(node[1], by=g.by_lift, dist=dist, seconds=seconds, **kw)] if lifts and g.lifts(dist) else []
            ways = [brief, run, *[spark] * bool(below), walk] if g.race() or ((t == 0xB) & ((bts & 0xF) >= 0xE)).any() else [*[brief] * bool(lift), *lift, walk, run]
        if g.items & 0x4200 == 0x4000 and len(g.swings(w.exit_tiles(room, idx))) > 2:  # a gap to cross with the grapple beam, not yet in flight
            brief = lambda: g.goto_door(node[1], seconds=seconds / 2, tries=1, **kw)
            ways = [brief, lambda: g.goto_door(node[1], by=g.by_swings, seconds=1.5 * seconds, **kw), *ways]
        clocks = sorted({(p.x, p.y) for p in w.rom.plms(w.state(room)) if p.id == CLOCK})
        if clocks and g.hops(w.exit_tiles(room, idx), clocks):
            ways.insert(0, lambda: g.goto_door(node[1], by=g.by_hops, blocks=clocks, seconds=seconds, **kw))
        first = ways[0]
        if not room.doors[idx].elevator and len(g.ledges(w.exit_tiles(room, idx)) or ()) > 1:
            ways.append(lambda: g.goto_door(node[1], by=g.by_ledges, seconds=seconds / 2, **kw))
            if ways[0] is walk and not fails:  # a short try of both before a long one of either
                ways[:1] = [lambda: g.goto_door(node[1], seconds=seconds / 2, tries=1, **kw),
                            lambda: g.goto_door(node[1], by=g.by_ledges, seconds=seconds / 2, most=1, **kw), walk]
        start, n = g.save(), len(g.inputs)
        d = room.doors[idx]
        beyond, into = w.rooms[d.dest], w.entry_tiles(d)
        if g.items & 0x2000 and self.rushed.get(node, 0) < 2 and w.boost_lock(beyond, into, w.flood(beyond, into)):
            self.rushed[node] = self.rushed.get(node, 0) + 1
            # Blocks for the Speed Booster right behind the door: come in at full speed.
            r = g.goto_door(node[1], seconds=seconds, tries=4, rush=1, **kw)
            self.say(f"  {room.ptr:04X} -> {d.dest:04X} at full speed", describe(r), f"hp={g.hp}")
            if r.found:
                return True
        r, began = None, time.time()
        twins = [e for k, d in enumerate(room.doors) if d.dest == room.doors[idx].dest and k != idx and len(e := w.exit_tiles(room, k))]
        if twins and fails < 12 and not g.items & 0x200 and g.ledges(w.exit_tiles(room, idx)) is None and any(g.ledges(e) is not None for e in twins):
            self.say(f"  no way on foot to this door of {room.ptr:04X}, but to another one into the same room")
            for k in alike:
                w.penalty[k] = 2 * w.penalty.get(k, 0) + 4000
            return False
        twin = bool(twins)
        patience = (2 if twin else 5) if not fails else 16 if 2 <= fails <= 4 else 8  # another door into the same room may be easier
        for way in ways:
            if r and time.time() - began > patience * seconds:
                break  # other goals first, there is more patience the next time
            q = way()
            if q.found or not r:
                r = q
            if r.found:
                break
            if way is first and node not in self.endured and not w.hot(room):  # quicker to rule out than the other ways
                self.endured.add(node)
                if self.endure(node, w.exit_tiles(room, idx) % (room.w * 16) * 16, kw):
                    return True
        took = time.time() - began
        for _ in range(2):  # too costly: see whether another try gets hurt less
            if not r.found or took > seconds or hp - g.hp < 0.15 * g.u16(0x9C4):
                break
            best, moves, left = g.save(), g.inputs[n:], g.hp
            g.load(start)
            del g.inputs[n:]
            again = way()
            if again.found and g.hp > left:
                r = again
            else:
                g.load(best)
                g.inputs[n:] = moves
        self.say(f"  {room.ptr:04X} -> {w.rom.door(node[1]).dest:04X}", describe(r), f"hp={g.hp}")
        if not r.found and self.endure(node, w.exit_tiles(room, idx) % (room.w * 16) * 16, kw):
            return True
        if r.found and g.room not in self.seen:
            self.crossed.append((len(self.path), room.ptr, node))
        if r.found:
            self.losses.append(max(0, hp - g.hp))
        k = (room.ptr, prev, node)
        if not r.found:
            self.failed[room.ptr, node] = self.failed.get((room.ptr, node), 0) + 1
            for k in alike:
                w.penalty[k] = 2 * w.penalty.get(k, 0) + (4000 if twin else 2000)  # after a few long tries anything else is better
            k = room.ptr, None, node  # it may well be easier from another side of the room
            w.penalty[k] = 2 * w.penalty.get(k, 0) + 600
        else:
            for k in (*alike, (room.ptr, None, node)):  # it can be done after all
                w.penalty[k] = min(w.penalty.get(k, 0), 300)
        if r.found and g.hp < hp and not w.hot(room):  # remember which ways hurt
            for k in alike:
                w.penalty[k] = max(w.penalty.get(k, 0), 5 * (hp - g.hp))
        return bool(r.found)

    def wear_plasma(self):
        """Taking the Spazer turns the stronger Plasma Beam off: turn it on again in the equipment menu."""
        g = self.g
        if not g.u16(0x9A8) & 8 or g.u16(0x9A6) & 8 or g.gs != 8:
            return
        start, n = g.save(), len(g.inputs)

        def press(button, until, tries=12):  # the game overlooks a button now and then, just after an item for one
            for _ in range(tries):
                g.play(button, 8)
                for _ in range(24):
                    g.play(0, 5)
                    if until():
                        return True
            return False

        steps = [(START, lambda: g.gs == 0xF), (R, lambda: g.u16(0x727) == 1)]  # the map, and over to the equipment
        done = all(press(b, u) for b, u in steps)
        for _ in range(8):  # down to the fifth line of the beams
            if done and g.u16(0x755) != 0x401:
                was = g.u16(0x755)
                done = press(DOWN, lambda: g.u16(0x755) != was, 3)
        done = done and press(A, lambda: g.u16(0x9A6) & 8, 1) and press(START, lambda: g.gs == 8)
        self.say("  Plasma Beam", "turned on again" if done else "could not be turned on")
        if done:
            g.settle()
        else:
            g.load(start)
            del g.inputs[n:]

    def give_up(self, it, near, cost):
        """Leave an item alone for some time, unless she gets much closer to it by another way in."""
        self.hopeless[it["id"]] = self.hopeless.get(it["id"], 0) + cost
        self.far[it["id"]] = self.way_to(near)

    def way_to(self, tiles, **kw):
        room = self.w.rooms[self.g.room]
        return int(self.w.flood(room, self.w.here(room), True, **kw)[tiles].min())

    def needs_bombs(self, tiles):
        return bool(self.g.items & 0x1000) and self.way_to(tiles, without=0x1000, pbs=0) > self.way_to(tiles) + 30

    def step_item(self, node, prev, seconds):
        g, w = self.g, self.w
        it, room = w.items[node[1]], w.rooms[g.room]
        i = it["y"] * room.w * 16 + it["x"]
        near = np.array([i, i - 1, i + 1])
        if it["kind"] in ("link", "target"):
            return self.step_link(it, near, seconds)
        kw = self.ammo_way(near, dict(weapons=self.weapons()))
        if kw is None:
            if self.stock((0, 0) + w.ammo_needed(near)):
                return False
            self.give_up(it, near, 1000)
            return False
        if self.shut_off(near) and (self.sit_in_hand(seconds) or self.set_off(seconds)):
            return False
        if not self.unlock(near, seconds):
            self.give_up(it, near, 1000)
            return False
        gear, arms, had = self.gear(), self.arms(), [g.u16(at) or it["kind"] != k for k, at in (("missile", 0x9C8), ("super", 0x9CC), ("pb", 0x9D0))]
        if it["kind"] in ("varia", "gravity"):
            kw = dict(kw, stage=1)  # only with Samus on the screen
        r = g.attempts("event" if it["kind"] == "trigger" else "item", it["id"] + 640 * (it["kind"] == "trigger"), targets=[i], bombs=self.needs_bombs(near), seconds=seconds,
                       tries=min(8, 5 + self.hopeless.get(it["id"], 0) // 1500) if VALUE.get(it["kind"], 0) >= 4000
                       else 3 + self.hopeless.get(it["id"], 0) // 4000 if self.item_value(it) > 1500 else 1, **kw)
        self.say(f"  ITEM {it['kind']} #{it['id']} in {room.ptr:04X}", describe(r))
        if r.found:
            g.settle()
            self.wear_plasma()
            self.say("   ", g.info())
            if self.gear() != gear or not all(had):  # new abilities, new chances
                self.w.penalty = {k: v for k, v in self.w.penalty.items() if v < 1000}
                self.hopeless = {}
                self.failed = {}
            elif self.arms() != arms:  # no new ways, but lost fights may go better now
                lost = {n for n in self.hopeless if isinstance(n, tuple) and n[0] == "boss"}
                self.hopeless = {k: v for k, v in self.hopeless.items() if k not in lost}
                self.w.penalty = {k: v for k, v in self.w.penalty.items() if v < 1000 or k[2][0] != "door" or
                                  ("boss", w.rom.door(k[2][1]).dest) not in lost}
            self.save(f"{it['kind']}{it['id']}")
        else:
            # New ways depend on the best items: try those again soon, for longer each time, if she came close.
            best = VALUE.get(it["kind"], 0) >= 4000 and r.best_h < 100
            self.give_up(it, near, 1500 if best else max(4000, self.item_value(it)))
        return bool(r.found)

    def run(self, until, seconds=30):
        came, g = ("at",), self.g
        self.wear_plasma()
        while time.time() - self.t0 < until and not g.won:
            if self.stuck() and self.go_back():
                came = ("at",)
            if self.w.boss(self.w.rooms[g.room]) and self.boss_awake():
                self.step_boss(("boss", g.room), None, seconds)
            if self.last_stand():
                came = ("at",)
                continue
            if g.room not in self.seen:
                self.seen.add(g.room)
                self.save(f"room{g.room:04X}")
            self.w.feel_heat()
            if self.w.breath and g.hp > self.w.breath + 30:
                self.w.breath = None
            self.tally()
            if self.airs and g.try_air(self.airs):
                self.say(f"special air: {g.air}")
                self.doubts = getattr(self, "doubts", 4) - 1  # deadly air: something else may have hurt her, look again elsewhere
                self.airs = self.airs if self.doubts > 0 and "kills" in g.air.values() else []
                self.w.note_air()
            best = self.w.explore()
            c = self.choose(best)
            if self.low() and c and self.refills.get((g.room, c[1]), 0) >= 2 and g.hp > 90:
                self.brave = True  # going back for health has cost as much as it brought, twice
            if self.low() and not self.brave and not (c and self.close(best[c[1]][0], len(self.w.path(best, c[1])))):  # unless the goal is close
                if c:
                    self.refills[g.room, c[1]] = self.refills.get((g.room, c[1]), 0) + 1
                want = min(max(500, int(2.5 * sum(self.losses[-5:]))), int(0.7 * g.u16(0x9C4))), 10, 1, 0
                if not self.stock(want, enough=lambda: not self.low()) and self.low():
                    self.stock(want)  # further away, then
                self.brave = self.low()  # nothing to be had: go on without
                self.far_stock = None  # the way there costs more than she had
                came = ("at",)
                best = self.w.explore()
                c = self.choose(best)
            if not c and (self.sit_in_hand(seconds) or self.set_off(seconds)):
                came = ("at",)
                continue
            if not c or len(best) < 6:  # shut in, but for blocks that enemies may break
                self.w.loose = True
                more = self.w.explore()
                self.w.loose = False
                if d := self.choose(more):
                    exits = [(v, n) for n, (v, _) in best.items() if n[0] == "door" and best[n][1] == ("at",)]
                    if g.u16(0xE50) and exits and d[1] not in best:  # she has killed some: out and in again, and they are back
                        self.say(f"  others have to break the way free: out and in again")
                        if self.guarded(self.step_door, min(exits)[1], ("at",), seconds):
                            came = min(exits)[1]
                            continue
                    best, c = more, d
            if not c:
                self.say("nothing reachable", g.info())
                if not self.go_back(True):
                    return
                came = ("at",)
                continue
            path = self.w.path(best, c[1])
            if self.w.breath and c[0] > 2000:  # too little health for the good ways, and the others have failed
                self.say(f"shut in: {c}")
                if self.go_back(True):
                    came = ("at",)
                    continue
            goal = self.w.items[c[1][1]] if c[1][0] == "item" else c[1]
            self.say(f"goal {goal} score {c[0]} steps {len(path)}")
            need = max(self.w.burnt.get(n, 0) for n in path)
            if g.hp < min(need + 50, 0.95 * g.u16(0x9C4)) and not self.w.hot(self.w.rooms[g.room]):  # through burning rooms: with enough health or not at all
                n = len(g.inputs)
                if not self.stock((min(int(need) + 80, int(0.95 * g.u16(0x9C4))), 0, 0, 0)) and g.hp < need:
                    self.say(f"  {need:.0f} health needed on the way, no more than {g.hp} to be had")
                    self.w.breath = g.hp
                if len(g.inputs) != n or g.hp < need:
                    came = ("at",)
                    continue
            steps = dict(door=self.step_door, item=self.step_item, station=self.step_station, boss=self.step_boss, secret=self.step_secret, home=self.step_home)
            fights = [r for n in path if n[0] == "door" and self.w.boss(r := self.w.rooms[self.w.rom.door(n[1]).dest])]
            if fights and len(path) < 5 and self.prepared < 3:
                self.prepared += 1
                n, ammo = len(g.inputs), self.w.boss_needs_ammo(fights[0]) or max(self.w.enemy_hp(self.w.state(fights[0]))) > 3000
                short_of = any(self.lacking((int(0.75 * g.u16(0x9C4)), 24 * ammo, 7 * ammo, 0)))
                if self.prepared < 2 or short_of:  # she has stocked up for it before: do not turn back for one missile
                    self.stock((int(0.85 * g.u16(0x9C4)), 30 * ammo, 10 * ammo, 0), reach=300 if self.deep == fights[0].ptr else 500)  # not all the way back
                if len(g.inputs) != n:
                    came = ("at",)
                    continue
            ahead = fights[0].ptr if fights and len(path) >= 8 else g.room if c[1][0] == "door" and c[0] < -2500 else None
            short = g.hp < 0.6 * g.u16(0x9C4) or fights and (g.hp < 0.75 * g.u16(0x9C4) or g.u16(0x9C6) < 0.15 * g.u16(0x9C8) or g.u16(0x9CE) < 2 < g.u16(0x9D0))
            if ahead and short and not g.countdown and self.far_stock != (ahead if fights else c[1]):
                self.far_stock = ahead if fights else c[1]  # supplies are easier to find before the last stretch
                self.stock((int(0.85 * g.u16(0x9C4)), min(40, g.u16(0x9C8) // 2) if fights else 0, 0, 3 if fights else 0))
                came = ("at",)
                continue
            if self.last < 3 and any(n[0] == "door" and self.w.statue_room(self.w.rom.door(n[1]).dest) for n in path):
                self.last += 1  # the last part of the game begins behind them, with little to pick up
                n = len(g.inputs)
                self.stock((int(0.85 * g.u16(0x9C4)), int(0.8 * g.u16(0x9C8)), int(0.8 * g.u16(0x9CC)), 0))
                if len(g.inputs) != n:
                    came = ("at",)
                    continue
            burnt, calm = dict(self.w.burnt), not g.countdown
            for i, node in enumerate(path):
                if i and node[0] != "boss" and self.w.boss(self.w.rooms[g.room]) and self.boss_awake():
                    break  # it stands in the way: beat it first
                if i and not self.w.hot(self.w.rooms[g.room]):
                    chain = itertools.takewhile(lambda n: burnt.get(n, 0) > 0, path[i + 1:])  # the burning rooms behind this door
                    if g.hp < min(max((burnt.get(n, 0) for n in chain), default=0) + 50, 0.95 * g.u16(0x9C4)):
                        break  # see to that first
                if node[0] == "door" and self.w.boss(ahead := self.w.rooms[self.w.rom.door(node[1]).dest]):
                    known = (ahead.ptr, *self.arms()) in self.lost  # nothing else helps, so fight it out this time
                    self.outside = None if known else (ahead.ptr, node, g.save(), len(g.inputs))
                ok = self.guarded(steps[node[0]], node, came if i == 0 else path[i - 1], seconds)
                if not ok:
                    came, self.brave = ("at",), False
                    break
                if g.won:
                    return
                came = node
                if calm and g.countdown:
                    break  # nothing but the way out matters now
                if self.g.room not in self.seen:
                    self.seen.add(self.g.room)
                    self.save(f"room{self.g.room:04X}")
                    burning = len(self.w.burning)
                    self.w.feel_heat()
                    if len(self.w.burning) > burning:
                        break  # the first room of this kind: that may change the plan
                if fights and len(path) >= 5 and len(path) - 1 - i == 3 and self.prepared < 3:
                    self.deep = fights[0].ptr
                    break  # think again: what the way here cost may be found again before the fight
                if self.low() and not self.brave and not self.close(1000, len(path) - 1 - i):
                    break  # restock first
            else:
                self.brave = False
                if c[1][0] == "door" and not self.formidable() and not g.countdown:
                    invincible = any(g.u16(0xF78 + 64 * k) and g.u16(0xF8C + 64 * k) == 0x7FFF for k in range(8))
                    self.watch(240 if invincible else 90)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", help="checkpoint to resume")
    ap.add_argument("--out", default="data/run")
    ap.add_argument("--time", type=float, default=100)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--patience", type=float, default=1500, help="seconds without progress before going back to an earlier save")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    g = Game()
    g.seed = a.seed * 1000
    if a.start:
        g.restore(a.start)
    else:
        g.boot()
    c = Campaign(g, a.out)
    c.patience = a.patience
    if not a.start:
        c.home, c.start = g.room, (g.y >> 4, g.x >> 4)
    learned = (a.start or "").replace(".npz", ".learned")
    if os.path.exists(learned):
        known = ast.literal_eval(open(learned).read())
        c.w.penalty, c.hopeless, c.w.opened = (*known, {})[:3]
        if len(known) > 3:
            c.w.burning, c.w.burn_rate = {tuple(k) for k in known[3][0]}, known[3][1]
        if len(known) > 4:
            c.far = known[4]
    c.resume(a.time)
    c.save("end")


if __name__ == "__main__":
    main()
