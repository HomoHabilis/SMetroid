"""Plays the game: pick a goal, plan a route, search each room, learn from failures."""
import argparse
import ast
import os
import time

from .emu import DOWN
from .game import Game, describe
from .world import World

# How much detour (in tiles) an item is worth. Anything not listed is only taken when close by.
VALUE = dict(morph=20000, missile=600, bombs=12000, super=1000, pb=1000, charge=4000, ice=4000, hijump=3000, speed=5000,
             wave=1000, spazer=600, varia=9000, gravity=9000, spacejump=5000, plasma=2500, grapple=2500, screw=4000,
             energy=900, reserve=100, springball=0, xray=-500)
FIRST = dict(missile=6000, super=8000, pb=9000)


class Campaign:
    def __init__(self, game, out, log=print):
        self.g, self.w, self.out, self.log = game, World(game), out, log
        self.t0 = time.time()
        self.n = 0
        self.hopeless = {}
        self.farms = {}
        self.prepared = 0

    def say(self, *a):
        self.log(f"[{time.time() - self.t0:6.0f}s]", *a, flush=True)

    def save(self, tag):
        self.n += 1
        path = os.path.join(self.out, f"{self.n:03d}_{tag}")
        self.g.checkpoint(path + ".npz")
        with open(path + ".learned", "w") as f:  # what failed or hurt so far
            f.write(repr((self.w.penalty, self.hopeless)))

    def item_value(self, it):
        g, k = self.g, it["kind"]
        v = VALUE.get(k, 0)
        if k == "energy":
            v += max(0, 599 - g.u16(0x9C4)) * 4  # health matters most early on
        cap = dict(missile=0x9C8, super=0x9CC, pb=0x9D0).get(k)
        if cap and not g.u16(cap):
            v += FIRST[k]
        return v - self.hopeless.get(it["id"], 0)

    def choose(self, best):
        """Goal with the best value for its distance; good items close by come first."""
        opts, near = [], []
        for n, (c, _) in best.items():
            if n[0] == "item":
                v = self.item_value(self.w.items[n[1]])
            elif n[0] == "boss":
                v = 8000 - self.hopeless.get(n, 0)
            else:
                continue
            opts.append((c - v, n))
            if v >= 4 * c:
                near.append((c, n))
        return min(near) if near else min(opts) if opts else None

    def weapons(self, supers=False, pbs=False):
        """HUD items the search may select, as a bit mask (0: nothing). Rare ammunition only on request."""
        g = self.g
        m = 1 | 2 * bool(g.u16(0x9C6)) | 4 * bool(supers and g.u16(0x9CA)) | 8 * bool(pbs and g.u16(0x9CE))
        return m if m != 1 else 0

    def refill_wish(self, best):
        """A refill stop worth making now, as (score, node), or None."""
        g = self.g
        low_hp = g.hp < 0.45 * g.u16(0x9C4)
        low_mis = g.u16(0x9C6) + 5 * g.u16(0x9CA) < min(5, g.u16(0x9C8))
        opts = []
        for n, (c, _) in best.items():
            if n[0] == "station":
                kind = self.w.stations[n[1:]]
                if kind == "ship" and (low_hp or low_mis) or kind == "energy" and low_hp or kind == "missile" and low_mis:
                    opts.append((c + self.hopeless.get(n, 0), n))
        return min(opts) if opts else None

    def low(self):
        g = self.g
        return g.hp < 0.45 * g.u16(0x9C4) or g.u16(0x9C6) + 5 * g.u16(0x9CA) < min(5, g.u16(0x9C8))

    def farm(self, full=False, seconds=10, need=None):
        """Collect drops from the enemies in this room if health or missiles are low.

        full: stock up for a boss. Returns True if the wanted amounts were reached.
        """
        g = self.g
        hp, mis, mx, mm = g.hp, g.u16(0x9C6), g.u16(0x9C4), g.u16(0x9C8)
        a, b = (0.75, 15) if full else (0.45, 5)
        want = (int(mx * (0.85 if full else 0.7)) if hp < a * mx else 0,
                min(mm, max(10, b)) if mis < min(b, mm) else 0, 0, 0)
        if need:
            want = (0,) + tuple(n if n > g.u16(a) else 0 for n, a in zip(need, (0x9C6, 0x9CA, 0x9CE)))
        if not any(want):
            return True
        if not full and not need and (self.farms.get(g.room, 0) < 0 or not self.low()):
            return False
        if not any(g.u16(0xF78 + 64 * k) and 0 < g.u16(0xF8C + 64 * k) < 2000 for k in range(32)):
            return False
        r = g.run_search("refill", rect=want, seconds=seconds, solutions=2, w_hurt=0.1, w_kill=0.02, acts=dict(fight=4, shoot=3))
        self.say(f"  FARM in {g.room:04X} want {want}", describe(r), f"hp={g.hp} mis={g.u16(0x9C6)} sup={g.u16(0x9CA)}")
        if r.found:
            g.settle()  # an item box may be open
        self.farms[g.room] = self.farms.get(g.room, 0) + (1 if r.found else -1)
        return bool(r.found)

    def prepare(self, best):
        """Stock up before a boss, here or in a nearby room where drops were good."""
        if self.farm(True, 25):
            return True
        opts = [(c, n) for n, (c, _) in best.items() if n[0] == "door" and self.farms.get(self.w.rom.door(n[1]).dest, 0) > 0]
        if not opts:
            return False
        for node in self.w.path(best, min(opts)[1]):
            if not self.guarded(self.step_door, node, None, 20):
                return False
        return self.farm(True, 30)

    def guarded(self, step, node, prev, seconds):
        """Run one step; undo it if Samus ended up dead."""
        g = self.g
        before, n_in = g.save(), len(g.inputs)
        ok = step(node, prev, seconds)
        if g.hp == 0 or g.gs not in (8, 0xC):
            self.say("  died, rewinding", g.info())
            g.load(before)
            del g.inputs[n_in:]
            return False
        return ok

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
                g.settle()
        else:
            want = (g.u16(0x9C4), 0, 0, 0) if kind == "energy" else (0, g.u16(0x9C8), 0, 0)
            r = g.attempts("refill", rect=want, targets=[y * w + x - 1, y * w + x + 1], seconds=seconds)
            g.settle()
        self.say(f"  REFILL {kind} in {room.ptr:04X}", describe(r), g.info())
        if not r.found or g.hp < g.u16(0x9C4) and kind != "missile":
            self.hopeless[node] = self.hopeless.get(node, 0) + 1500
        return bool(r.found)

    def boss_awake(self):
        g = self.g
        return any(g.u16(0xF78 + 64 * k) and g.u16(0xF8C + 64 * k) >= 700 for k in range(8))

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
        for i in range(3):
            r = g.run_search("boss", bit, fight=1, seconds=30 + 30 * i, solutions=3, w_boss=80 / max(g.u16(0xF8C + 64 * slot), 1),
                             weapons=self.weapons(True), enemy_slot=slot, w_frame=-0.03, acts=dict(fight=6, shoot=3, morph=0.1, elevator=0))
            self.say(f"  BOSS in {room.ptr:04X} hp {g.u16(0xF8C + 64 * slot)}", describe(r), g.info())
            if r.found:
                break
        else:
            self.hopeless[node] = self.hopeless.get(node, 0) + 5000
            return False
        for _ in range(200):
            if g.boss_bits(bit >> 8) & bit & 0xFF:
                break
            g.play(0, 10)
        g.settle()
        self.save(f"boss{room.ptr:04X}")
        return bool(g.boss_bits(bit >> 8) & bit & 0xFF)

    def step_door(self, node, prev, seconds):
        g, w = self.g, self.w
        room = w.rooms[g.room]
        idx = [d.ptr for d in room.doors].index(node[1])
        lock, plm, kw = w.lock_cost(room, idx), w.lock(room, idx), dict(weapons=self.weapons(), w_ammo=60.0)
        if lock == w.KILL:
            kw = dict(kw, kill=1, acts=dict(fight=4))
        elif plm and not w.grey(plm):
            if lock == 500 and not self.farm(need=w.key_cost(plm), seconds=20):
                w.penalty[room.ptr, None, node] = w.penalty.get((room.ptr, None, node), 0) + 1000
                return False
            mis = w.key_cost(plm)[0]
            kw = dict(kw, lock_arg=plm.arg, weapons=self.weapons(not mis or g.u16(0x9C6) < 5, plm.id < 0xC872),
                      acts=dict(weapon=1.5, shoot=4))
        hp = g.hp
        fails = w.penalty.get((room.ptr, None, node), 0) // 1000
        r = g.goto_door(node[1], seconds=seconds, tries=2 + fails, **kw)
        self.say(f"  {room.ptr:04X} -> {w.rom.door(node[1]).dest:04X}", describe(r), f"hp={g.hp}")
        k = (room.ptr, prev, node)
        if not r.found:
            w.penalty[k] = w.penalty.get(k, 0) + 1000
            w.penalty[k[0], None, node] = w.penalty.get((k[0], None, node), 0) + 1000
        elif g.hp < hp:  # remember which ways hurt
            w.penalty[k] = max(w.penalty.get(k, 0), 5 * (hp - g.hp))
        return bool(r.found)

    def step_item(self, node, prev, seconds):
        g, w = self.g, self.w
        it, room = w.items[node[1]], w.rooms[g.room]
        r = g.attempts("item", it["id"], targets=[it["y"] * room.w * 16 + it["x"]], seconds=seconds,
                       tries=2 + self.hopeless.get(it["id"], 0) // 4000 if self.item_value(it) > 1500 else 1, weapons=self.weapons())
        self.say(f"  ITEM {it['kind']} #{it['id']} in {room.ptr:04X}", describe(r))
        if r.found:
            g.settle()
            self.say("   ", g.info())
            self.save(f"{it['kind']}{it['id']}")
        else:
            self.hopeless[it["id"]] = self.hopeless.get(it["id"], 0) + max(4000, self.item_value(it))
        return bool(r.found)

    def run(self, until, seconds=20):
        came, farmed = ("at",), None
        while time.time() - self.t0 < until:
            if self.w.boss(self.w.rooms[self.g.room]) and self.boss_awake():
                self.step_boss(("boss", self.g.room), None, seconds)
            if self.g.room != farmed:
                self.farm()
                farmed = self.g.room
            best = self.w.explore()
            c = self.choose(best)
            if not c:
                self.say("nothing reachable", self.g.info())
                return
            fill = self.refill_wish(best)
            if fill and fill[0] < (2500 if self.g.hp < 0.45 * self.g.u16(0x9C4) else 200):
                c = fill
            path = self.w.path(best, c[1])
            goal = self.w.items[c[1][1]] if c[1][0] == "item" else c[1]
            self.say(f"goal {goal} score {c[0]} steps {len(path)}")
            steps = dict(door=self.step_door, item=self.step_item, station=self.step_station, boss=self.step_boss)
            if any(n[0] == "door" and self.w.boss(self.w.rooms[self.w.rom.door(n[1]).dest]) for n in path) and len(path) < 5 \
                    and self.prepared < 3:
                self.prepared += 1
                before = self.g.room
                if not self.prepare(best) or self.g.room != before:
                    came = ("at",)
                    continue
            for i, node in enumerate(path):
                ok = self.guarded(steps[node[0]], node, came if i == 0 else path[i - 1], seconds)
                if not ok:
                    came = ("at",)
                    break
                came = node
                if node[0] == "door" and c[1][0] != "station" and self.low():
                    break  # think again: a refill may be close


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", help="checkpoint to resume")
    ap.add_argument("--out", default="data/run")
    ap.add_argument("--time", type=float, default=100)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    g = Game()
    g.seed = a.seed * 1000
    g.restore(a.start)
    c = Campaign(g, a.out)
    learned = a.start.replace(".npz", ".learned")
    if os.path.exists(learned):
        c.w.penalty, c.hopeless = ast.literal_eval(open(learned).read())
    c.run(a.time)
    c.save("end")


if __name__ == "__main__":
    main()
