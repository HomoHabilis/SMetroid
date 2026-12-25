"""Room graph and route planner. Works from ROM data plus the live save data in RAM."""
import ctypes as C
import heapq

import numpy as np

from .rooms import Statue, decompress

ITEMS = ["energy", "missile", "super", "pb", "bombs", "charge", "ice", "hijump", "speed", "wave", "spazer",
         "springball", "varia", "gravity", "xray", "plasma", "grapple", "spacejump", "screw", "morph", "reserve"]
EYE_DOORS = (0xDB4E, 0xDB5C, 0xDB48, 0xDB56)  # European, US ROM
ITEM_BASE_PAL = 0xEEDD  # US ROM: 0xEED7
SHIPS = 0xD09F, 0xD07F  # European, US ROM
CHAIN = 0xF060  # Ascent: once the block in its place breaks, a whole row of them follows
CLOCK = 0xF2C0  # Ascent: a block that comes and goes all the time
TRIGGER = 0xF180  # Ascent: a tile that sets an event
STATUES = 0xFCE0, 0xF8F0  # Ascent: statues and force fields
EXTRA_ITEM = 0xEE64  # what sets up an item, also those a hack adds
DOOR_BITS = 0x480  # the bits of opened doors, counted from the first event


class World:
    KILL = 61  # lock_cost of a door that opens once the room's enemies are dead
    HEAT = 12  # how much longer a tile of way feels in a hot room
    LINKED = 4  # ... that opens only together with another door
    STATUES = 5  # kind of grey door that opens once the statues have done their show
    WET = 12 # ... and under water without the Gravity Suit
    BOSS = 400  # ... once the boss in this room is dead

    def __init__(self, game):
        self.g = game
        self.rom = game.map
        self.rooms = self.rom.all_rooms()
        self.opened = {}  # room: tiles that are gone for good
        self.penalty = {}  # (room, entry, exit) -> extra cost learned from failed searches
        self.burning, self.burn_rate, self.burnt = set(), 0.25, {}  # code of such rooms; health per frame; health lost at the nodes of explore()
        self.breath = None  # the most health to be had here, if it is known to be less than full
        self.heat = {}  # room -> whether it was seen to burn Samus
        self._lv, self._inner = {}, {}
        f = game.lib.flood_static
        f.argtypes = [C.c_int, C.c_int, C.c_void_p, C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_int, C.c_int, C.c_void_p]
        self.item_base = ITEM_BASE_PAL if game.pal else 0xEED7
        self._there = {}
        self.loose = False  # count on enemies to break the blocks that only they can
        self.items = self._items()
        self.items.update(self._links())
        self.stations = self._stations()

    # -- static data -------------------------------------------------------------------------
    def state(self, room):
        """Room variant that would load with the current save data."""
        g, eq = self.g, self.g.items
        for s in room.states:
            c = s.cond
            ok = (c == 0xE5E6 or c == 0xE612 and g.event(s.arg) or c == 0xE629 and g.boss_bits(room.area) & s.arg or
                  c == 0xE5FF and g.boss_bits(room.area) & 1 or c == 0xE640 and eq & 4 or
                  c == 0xE652 and eq & 4 and g.u16(0x9C8) or c == 0xE669 and g.u16(0x9D0) or c == 0xE678 and eq & 0x2000 or
                  eq & self.rom.item_test(c))
            if ok:
                return s

    def level(self, room, state):
        k = state.level, state.plms
        if k not in self._lv:
            level = state.level
            d = decompress(self.rom.d, self.rom.off(level >> 16, level & 0xFFFF))
            n = room.w * room.h * 256
            at = 2 + (d[0] | d[1] << 8)  # the block types can be followed by unused ones
            ty, bt = np.frombuffer(d[2:2 + 2 * n], np.uint8).copy(), np.frombuffer(d[at:at + n], np.uint8).copy()
            plms = self.rom.plms(state)
            switches = {(p.x + (1 if p.arg & 2 else -1), p.y) for p in plms if p.id in (0xC836, 0xC83A)}
            for p in plms:
                i = p.y * room.w * 16 + p.x
                if p.id in (0xC82A, 0xC832):  # closed shutter gate, four tiles down or up
                    if not any((p.x + dx, p.y) in switches for dx in (-1, 1)):  # opens only for someone inside its column
                        if p.x % 16 in (1, 2, 13, 14):  # who comes through the door beside it is
                            continue
                        ty[2 * i + 1], bt[i] = 0x80, 0
                    down = room.w * 16 * (1 if p.id == 0xC82A else -1)
                    for j in (i + k * down for k in range(1, 5)):
                        ty[2 * j + 1], bt[j] = 0xC0, 0x10
                elif p.id == 0xB703 and i < n and p.x < room.w * 16:  # moves the screen on: always turns into air
                    ty[2 * i + 1], bt[i] = 0x30, 0x46
                elif p.id in (0xC836, 0xC83A):  # what opens it, on its left or right
                    j = i + (1 if p.arg & 2 else -1)
                    ty[2 * j + 1], bt[j] = 0xC0, 0x46 + p.arg // 2
            for p in plms:
                if p.id == CHAIN and p.x < room.w * 16 and p.y < room.h * 16:
                    for i in self.chain(p, bt, room.w * 16)[1:]:
                        ty[2 * i + 1], bt[i] = 0, 0
            if self.free_hand(state):  # what its hand rests on opens under a ball
                i = self.rom.u8(0xAA, 0xE79E) * room.w * 16 + self.rom.u8(0xAA, 0xE79D)
                ty[2 * i + 1], bt[i] = 0xB0, 0
            self._lv[k] = (ty, bt)
        return self._lv[k]

    def free_hand(self, state):
        """Where Ascent's statue holds out its hand once the block there is gone, or None. Unlike the original's it wants no Space Jump."""
        there = any(e[0] == 0xF0FF and e[7] for e in self.rom.enemies(state, True))
        return (self.rom.u8(0x84, 0xD16B), self.rom.u8(0x84, 0xD160)) if there and self.rom.u16(0x84, 0xD192) == 0xEAEA else None

    @staticmethod
    def chain(p, bt, w):
        """The tiles that break one after the other: length and first direction are given, a block's subtype 1-4 turns the row."""
        i, d, out = p.y * w + p.x, p.arg >> 8, []
        for _ in range(p.arg & 0xFF):
            if not (0 <= i < len(bt) and 1 <= d <= 4):
                break
            out.append(i)
            i += (1, -1, -w, w)[d - 1]
            if 0 <= i < len(bt) and 1 <= bt[i] <= 4:
                d = int(bt[i])
        return out

    def _items(self):
        out = {}
        for r in self.rooms.values():
            for s in r.states:
                for p in self.rom.plms(s):
                    if p.x >= r.w * 16 or p.y >= r.h * 16:  # a stray one
                        continue
                    k = p.id - self.item_base
                    if p.id == TRIGGER:  # sets an event as Samus gets there; counted from the first item bit, events come before
                        i = (p.arg & 0xFF) - 640
                        out.setdefault(self.item_key(i, r.ptr, p.x, p.y), dict(id=i, kind="trigger", form=0, room=r.ptr, x=p.x, y=p.y))
                        continue
                    if self.rom.u16(0x84, p.id) == EXTRA_ITEM:
                        out[p.arg & 0xFF] = dict(id=p.arg & 0xFF, kind="extra", form=0, room=r.ptr, x=p.x, y=p.y)
                    if 0 <= k < 63 * 4 and k % 4 == 0:
                        out[p.arg & 0xFF] = dict(id=p.arg & 0xFF, kind=ITEMS[k // 4 % 21], form=k // 84, room=r.ptr, x=p.x, y=p.y)
                for p, _ in self.statues(s, r.w * 16):
                    if p.event >= 0 and p.x < r.w * 16 and p.y < r.h * 16:
                        out[self.item_key(p.event - 640, r.ptr, p.x, p.y)] = dict(id=p.event - 640, kind="target", form=0, room=r.ptr, x=p.x, y=p.y, plm=p)
        return out

    def statues(self, state, wide):
        """[(Statue, the tiles it bars)] in a room of that width in tiles."""
        out = []
        for slot, (e, x, y) in enumerate(self.rom.enemies(state)):
            if e in STATUES:
                hp, flags, _, heals, event = self.rom.enemies(state, True)[slot][3:]
                rx, ry = (31, 8) if flags & 1 else (8, 31)
                tiles = [r * wide + c for r in range(y - ry >> 4, (y + ry - 1 >> 4) + 1) for c in range(x - rx >> 4, (x + rx - 1 >> 4) + 1)]
                out.append((Statue(e, x >> 4, y >> 4, 0, hp, heals & 0xFF, event - 1, slot), tiles))
        return out

    def present(self, room, it):
        """Whether the item is there in the room as it is now."""
        state = self.state(room)
        if state.ptr not in self._there:
            self._there[state.ptr] = {(p.x, p.y) for p in [*self.rom.plms(state), *(p for p, _ in self.statues(state, room.w * 16))]}
        return (it["x"], it["y"]) in self._there[state.ptr]

    def _links(self):
        """Coloured doors that open grey ones elsewhere, which share their bit and no other way to open."""
        rooms, out = {}, {}
        for r in self.rooms.values():
            for s in r.states:
                for p in self.rom.plms(s):
                    if 0xC842 <= p.id < 0xC8A2 and p.x < r.w * 16 and p.y < r.h * 16:
                        rooms.setdefault(p.arg & 0xFF, []).append((r.ptr, p))
        for bit, doors in rooms.items():
            if any(self.grey(p) and p.arg >> 10 & 31 == self.LINKED for _, p in doors):
                for ptr, p in doors:
                    if not self.grey(p):
                        out[self.item_key(bit + 512, ptr, p.x, p.y, True)] = dict(id=bit + 512, kind="link", form=0, room=ptr, x=p.x, y=p.y, plm=p)
        return out

    @staticmethod
    def item_key(i, room, x, y, shared=False):
        """Number of an item; several places can set the same bit if it is not that of an item."""
        return -(room << 16 | x << 8 | y) if i < 0 or shared else i

    def air_kinds(self):
        """Kinds of special air in the game's rooms."""
        out = set()
        for r in self.rooms.values():
            for s in r.states:
                ty, bt = self.level(r, s)
                out |= set(bt[ty[1::2] >> 4 == 2].tolist())
        return sorted(out)

    def note_air(self):
        """Once it is known what special air does: where it heals, Samus can fill up."""
        good = [k for k, v in self.g.air.items() if v == "heals"]
        for r in self.rooms.values():
            for s in r.states:
                (ty, bt), w = self.level(r, s), r.w * 16
                t = ty[1::2] >> 4
                heals = np.nonzero((t[:-w] == 2) & np.isin(bt[:-w], good) & (t[w:] == 8))[0]
                last = -99
                for i in heals.tolist():  # one place for each stretch of floor
                    if i != last + 1:
                        self.stations[r.ptr, i % w, i // w] = "fog"
                    last = i

    def taken(self, key):
        return self.g.has_item(self.items[key]["id"])

    def _stations(self):
        """Places that refill health or missiles: {(room, x, y): kind}."""
        out = {}
        for r in self.rooms.values():
            for s in r.states:
                for e, x, y in self.rom.enemies(s):
                    if e in SHIPS:
                        out[r.ptr, x >> 4, (y >> 4) - 4] = "ship"
                for p in self.rom.plms(s):
                    if p.id in (0xB6DF, 0xB6EB):
                        out[(r.ptr, p.x, p.y)] = "energy" if p.id == 0xB6DF else "missile"
        return out

    def door_tiles(self, room, idx):
        ty, bt = self.level(room, self.state(room))
        i = np.nonzero((ty[1::2] >> 4 == 9) & ((bt & 0x7F) == idx))[0]
        if not len(i) and room.ptr == self.g.room:  # a way out that was blown open since
            t, bts = self.g.tiles()
            i = np.nonzero((t.ravel() == 9) & ((bts.ravel() & 0x7F) == idx))[0]
        return i

    def platform(self, room):
        """Tiles of the pseudo-door that marks the elevator platform of a room, if it has one."""
        found = (self.door_tiles(room, k) for k, d in enumerate(room.doors) if not d.dest)
        return next((t for t in found if len(t)), np.empty(0, np.int64))

    def exit_tiles(self, room, idx):
        """Where Samus must be to use a door (standing on the platform, for elevators)."""
        way = self.door_tiles(room, idx)  # none: the list runs on into the doors of other rooms
        if len(way) and room.doors[idx].elevator and len(p := self.platform(room)):
            return p - room.w * 16
        return way

    def entry_tiles(self, door):
        """Tiles in door.dest where Samus arrives."""
        room = self.rooms[door.dest]
        w = room.w * 16
        if door.elevator and len(p := self.platform(room)):
            return [int(t) - w for t in p]
        best = []
        for k, d in enumerate(room.doors):
            if not d.dest:
                continue
            t = self.door_tiles(room, k)
            t = [int(v) for v in t if (v % w) // 16 == door.screen[0] and v // w // 16 == door.screen[1]]
            opposite = (d.direction ^ 1) & 3 == door.direction & 3
            if t and opposite:
                best = t
        if best:
            return best
        cx, cy = door.cap
        if cx or cy:
            return [min(cy + 1, room.h * 16 - 1) * w + cx]
        return [(door.screen[1] * 16 + 8) * w + door.screen[0] * 16 + 8]

    def lock(self, room, idx):
        """The closed coloured/grey door PLM guarding a door, or None."""
        w = room.w * 16
        tiles = [int(t) for t in self.door_tiles(room, idx)]
        for p in self.rom.plms(self.state(room)):
            if (0xC842 <= p.id < 0xC8A2 or p.id == 0xBAF4 or p.id in EYE_DOORS) and any(abs(t % w - p.x) <= 5 and abs(t // w - p.y) <= 5 for t in tiles):
                a = p.arg & 0xFF
                return None if self.g.u8(0xD8B0 + (a >> 3)) >> (a & 7) & 1 else p
        return None

    def inner(self, room):
        """Closed doors in the middle of a room that lead to no other room: [(PLM, its tiles)]."""
        state = self.state(room)
        if (room.ptr, state.ptr) not in self._inner:
            w, h, out = room.w * 16, room.h * 16, []
            exits = [(int(t) % w, int(t) // w) for k in range(len(room.doors)) for t in self.door_tiles(room, k)]
            for p in self.rom.plms(state):
                if 0xC842 <= p.id < 0xC8A2 and p.x < w and p.y < h and not any(abs(x - p.x) <= 5 and abs(y - p.y) <= 5 for x, y in exits):
                    across = (p.id - 0xC842) // 6 % 4 > 1
                    out.append((p, [(p.y + k * (not across)) * w + p.x + k * across for k in range(4) if p.y + k < h]))
            self._inner[room.ptr, state.ptr] = out + self.statues(state, w)
        return [(p, t) for p, t in self._inner[room.ptr, state.ptr] if not self.broken(room, p)]

    def broken(self, room, p):
        g = self.g
        if p.id not in STATUES:
            return g.event(DOOR_BITS + (p.arg & 0xFF))
        return p.event >= 0 and g.event(p.event) or room.ptr == g.room and g.gs == 8 and g.u16(0xF78 + 64 * p.slot) != p.id

    def key(self, p, now=False):
        """Whether Samus can open this door, with the ammunition she can carry, or has now."""
        g = self.g
        if self.grey(p):
            kind = p.arg >> 10 & 31
            return kind == 3 or kind < 3 and bool(g.boss_bits(self.rooms[g.room].area) >> kind & 1)
        return any(g.u16(a) >= n > 0 for a, n in zip((0x9C6, 0x9CA, 0x9CE) if now else (0x9C8, 0x9CC, 0x9D0), self.key_cost(p)))

    def boss(self, room):
        """(area << 8 | mask) of the living boss of this room, or None."""
        st, plms = self.state(room), self.rom.plms(self.state(room))
        kinds = {e for e, _, _ in self.rom.enemies(st) if self.rom.u16(0xA0, e + 0x10)}  # what the game itself counts as one
        hp = max((self.rom.u16(0xA0, e + 4) for e in kinds), default=0)
        if hp < 800:
            return None
        if any(p.id == 0xBAF4 for p in plms) and any(it["room"] == room.ptr and it["kind"] not in ("trigger", "link", "target") and not self.taken(k) for k, it in self.items.items()):
            return None  # a statue that wakes up when its item is taken
        masks = [1 << k for k in (p.arg >> 10 & 31 for p in plms if self.grey(p)) if k < 3]
        if hp < 30000:  # room changes once a boss is dead
            masks += [s.arg for s in room.states if s.cond == 0xE629]
        masks = [m for m in masks if not self.g.boss_bits(room.area) & m]
        return room.area << 8 | masks[0] if masks else None

    def statue_room(self, ptr):
        """Whether this is the room of the statues, which open the way once the bosses are dead."""
        return any(self.grey(p) and p.arg >> 10 & 31 == self.STATUES for p in self.rom.plms(self.state(self.rooms[ptr])))

    @staticmethod
    def grey(p):
        return 0xC842 <= p.id < 0xC85A or p.id == 0xBAF4

    def enemy_hp(self, state):
        return [self.rom.u16(0xA0, e[0] + 4) for e in self.rom.enemies(state)]

    def vulnerable(self, species):
        """Whether Samus's beam or bombs hurt this kind of enemy."""
        g, table = self.g, self.rom.u16(0xA0, species + 0x3C) or 0xEC1C
        weapons = [min(g.u16(0x9A6) & 15, 11)] + [19] * bool(g.u16(0x9A6) & 0x1000) + [14] * bool(g.u16(0x9A2) & 0x1000)
        return any(self.rom.u8(0xB4, table + k) & 0x7F not in (0, 0x7F) for k in weapons)

    def boss_needs_ammo(self, room):
        species = [e[0] for e in self.rom.enemies(self.state(room))]
        return not self.vulnerable(max(species, key=lambda e: self.rom.u16(0xA0, e + 4)))

    def drops(self, room):
        """Expected drops from the enemies of a room: [small energy, big energy, missile, nothing, super, power bomb]."""
        out = [0.0] * 6
        for e, *_ in self.rom.enemies(self.state(room)):
            table = self.rom.u16(0xA0, e + 0x3A)
            if table >= 0x8000 and self.rom.u16(0xA0, e + 4) < 400 and self.vulnerable(e):
                out = [v + self.rom.u8(0xB4, table + i) / 255 for i, v in enumerate(out)]
        return out

    def lock_cost(self, room, idx):
        """Extra cost of a closed door, None if it cannot be opened now."""
        g, p = self.g, self.lock(room, idx)
        if not p:
            return 0
        if p.id == 0xBAF4 and not self.boss(room):
            return 0
        if self.grey(p):  # opens on a condition
            kind = p.arg >> 10 & 31
            if kind == 3:
                return self.KILL
            if kind == self.STATUES:
                return 1  # a while after Samus came in
            if kind < 3 and g.boss_bits(room.area) >> kind & 1:
                return 0
            return self.BOSS if self.boss(room) else None
        mis, sup, pb = self.key_cost(p)
        if not (g.u16(0x9C8) >= mis > 0 or g.u16(0x9CC) >= sup > 0 or g.u16(0x9D0) >= pb > 0):
            return None
        enough = g.u16(0x9C6) >= mis > 0 or g.u16(0x9CA) >= sup > 0 or g.u16(0x9CE) >= pb > 0
        return 8 if enough else 500  # 500: ammunition has to be found first

    @staticmethod
    def key_cost(p):
        """(missiles, supers, power bombs) that open a coloured door, any one of them; 0 = does not work."""
        if p.id in EYE_DOORS:
            return 3, 1, 0
        if p.id in STATUES:  # a missile every 10 frames, a super missile every 20
            return *(p.hp // left + 1 if (left := hurt - p.heals * frames) > hurt // 4 else 0 for hurt, frames in ((100, 10), (300, 20))), 0
        return (0, 0, 1) if p.id < 0xC872 else (0, 1, 0) if p.id < 0xC88A else (5, 1, 0)

    def ammo_needed(self, tiles):
        """(supers, power bombs) without which there is no way from Samus to the tiles in this room; 0 or 1 each."""
        g, room = self.g, self.rooms[self.g.room]
        at = [min(max(g.y >> 4, 0), room.h * 16 - 1) * room.w * 16 + min(max(g.x >> 4, 0), room.w * 16 - 1)]
        ok = lambda s, p: self.flood(room, at, True, True, s, p)[tiles].min() < 59000
        s, p = int(g.u16(0x9CC) > 0), int(g.u16(0x9D0) > 0)
        if ok(0, 0) or not ok(s, p):
            return 0, 0
        return (1, 0) if s and ok(s, 0) else (0, 1) if p and ok(0, p) else (1, 1)

    def hot(self, room):
        """Whether the room burns Samus without the Varia Suit: as seen, or guessed from its palette effects."""
        if self.g.u16(0x9A2) & 1:
            return False
        if room.ptr in self.heat:
            return self.heat[room.ptr]
        if self.code(room) in self.burning:
            return True
        fx = self.state(room).fx
        glow = self.rom.u8(0x83, fx + 13) if fx else 0
        return room.area == 2 and (glow & 8 > 0 or glow & 0x82 == 0x82)

    def code(self, room):
        """What the game runs in this room each frame and once at the start: (address, address)."""
        state = self.state(room).ptr
        return self.rom.u16(0x8F, state + 18), self.rom.u16(0x8F, state + 24)

    def water(self, room):
        """Row of tiles where the water of a room begins, if it slows Samus down, else None."""
        fx = self.state(room).fx
        if self.g.u16(0x9A2) & 0x20 or not fx:
            return None
        for _ in range(8):  # one entry for some doors, then one for all others
            if not self.rom.u16(0x83, fx):
                break
            fx += 16
        y = self.rom.u16(0x83, fx + 2)
        return y >> 4 if self.rom.u8(0x83, fx + 9) == 6 and y < room.h * 256 else None

    def lava(self, room, door=None):
        """Row of tiles where lava or acid begins, or ends up, for Samus coming in by a door; else None."""
        g, fx = self.g, self.state(room).fx
        if g.u16(0x9A2) & 0x20 or not fx:
            return None
        if door is None:  # as it is now
            y = min([v for v in (g.s16(0x1962), g.s16(0x197A)) if v > 0], default=room.h * 256)
            return y >> 4 if g.u16(0x196E) in (2, 4) and y < room.h * 256 else None
        for _ in range(8):
            if self.rom.u16(0x83, fx) in (0, door):
                break
            fx += 16
        y, to = self.rom.u16(0x83, fx + 2), self.rom.u16(0x83, fx + 4)
        y = min(y, to) if to < 0x8000 else y
        return y >> 4 if self.rom.u8(0x83, fx + 9) in (2, 4) and y < room.h * 256 else None

    def feel_heat(self):
        """Stand still for a second in a copy of the present to see whether this room is hot."""
        g = self.g
        room = self.rooms[g.room]
        if g.room in self.heat or g.u16(0x9A2) & 1:
            return
        s, lost = g.save(), []
        for k in range(8):
            before = g.hp
            g.step(0, 20)
            lost.append(before - g.hp)
            if k == 2 and not any(lost):
                break
        usual = sorted(lost)[len(lost) // 2]  # enemies may hurt her now and then too
        steady = 3 <= usual <= 16 and sum(abs(v - usual) < 2 for v in lost) > 4
        g.load(s)
        if room.area == 2:
            self.heat[g.room] = 8 <= sum(lost[:3]) <= 20 or steady
        elif steady and not self.air_here():  # a hack: rooms that run the same code will burn her too
            self.heat[g.room] = True
            if self.code(room)[0]:
                self.burning.add(self.code(room))
        if self.heat.get(g.room):
            self.burn_rate = usual / 20

    def air_here(self):
        """Whether Samus is in special air, which may hurt her too."""
        g = self.g
        t, x = g.tiles()[0], min(g.x >> 4, g.u16(0x7A5) - 1)
        return any(t[y, x] == 2 for y in range(max(0, g.y - 20 >> 4), min(t.shape[0], (g.y + 20 >> 4) + 1)))

    # -- planning ----------------------------------------------------------------------------
    @staticmethod
    def detach(ty, bt, tiles, w):
        """Give the tiles that repeat others what those are by themselves, if any of these tiles is among them."""
        inside = set(tiles)
        for i in np.nonzero(((ty[1::2] >> 4 == 5) | (ty[1::2] >> 4 == 0xD)) & (bt != 0))[0]:
            k, met = int(i), False
            for _ in range(8):
                kind = ty[2 * k + 1] >> 4
                if kind not in (5, 0xD) or not bt[k]:
                    break
                j = k + (int(bt[k]) - 256 * (bt[k] > 127)) * (1 if kind == 5 else w)
                if not 0 <= j < len(bt):
                    break
                k, met = j, met or j in inside
            if met and i not in inside:
                ty[2 * i + 1], bt[i] = ty[2 * k + 1] & 0xF0, bt[k]

    def flood(self, room, targets, live=False, strict=True, supers=None, pbs=None, now=False, shut=False, without=0):
        """Tile distances from targets, assuming ammunition is full unless told otherwise.

        now: doors inside the room count as open only if Samus has what opens them; shut: they are all closed;
        without: equipment not to count on."""
        g = self.g
        supers = g.u16(0x9CC) if supers is None else supers
        pbs = g.u16(0x9D0) if pbs is None else pbs
        if live:
            t, b = g.tiles()
            ty, bt = (t.astype(np.uint16) << 12).view(np.uint8), b
        else:
            ty, bt = self.level(room, self.state(room))
            if room.ptr in self.opened:
                ty = ty.copy()
                ty[1::2][self.opened[room.ptr]] = 0
        ty, bt = np.ascontiguousarray(ty), np.ascontiguousarray(bt)
        if clocks := [p.y * room.w * 16 + p.x for p in self.rom.plms(self.state(room)) if p.id == CLOCK and p.x < room.w * 16 and p.y < room.h * 16]:
            ty = ty.copy()  # she waits until they are gone
            ty.ravel()[2 * np.array(clocks) + 1] &= 15
        if doors := self.inner(room):
            ty, bt = ty.copy(), bt.copy()
            for p, tiles in doors:
                if isinstance(p, Statue):
                    self.detach(ty.ravel(), bt.ravel(), tiles, room.w * 16)
                ty.ravel()[2 * np.array(tiles) + 1] = 0xC0 if self.key(p, now) and not shut else 0x80
                bt.ravel()[tiles] = 0
        w, h = room.w * 16, room.h * 16
        tg = np.asarray(targets, np.int32)
        steps = 0x10000 * (g.beams & 2 > 0 and len(self.enemy_hp(self.state(room))) > 2)  # enemies to freeze and stand on
        out = np.empty(w * h, np.uint16)
        g.lib.flood_static(w, h, ty.ctypes.data, bt.ctypes.data, (g.items | steps | 0x20000 * self.loose | 0x40000 * (room.area == 4 and not g.items & 0x20)) & ~without, supers, pbs,
                           tg.ctypes.data, tg.size, int(strict), out.ctypes.data)
        return out

    def secrets(self):
        """Rooms that look different after some event of their own that has not happened: {room: event}."""
        rooms = {}
        for r in self.rooms.values():
            for s in r.states:
                if s.cond == 0xE612:
                    rooms.setdefault(s.arg, set()).add(r.ptr)
        known = {it["id"] + 640 for it in self.items.values() if it["kind"] in ("trigger", "target")}
        return {p: e for e, ps in rooms.items() if len(ps) < 3 and e not in known and not self.g.event(e) for p in ps}

    def here(self, room):
        g = self.g
        return [min(max(g.y >> 4, 0), room.h * 16 - 1) * room.w * 16 + min(max(g.x >> 4, 0), room.w * 16 - 1)]

    def near_entries(self, room, reach=120):
        """Ways into the room Samus is in that end close to her: coming in there again would not help."""
        dist, out = self.flood(room, self.here(room), True), [("at",)]
        for other in self.rooms.values():
            for d in other.doors:
                if d.dest == room.ptr and min((dist[t] for t in self.entry_tiles(d)), default=60000) <= reach:
                    out.append(("door", d.ptr))
        return out

    def note_openings(self):
        """Remember which walls of a boss room came down with the boss."""
        room = self.rooms[self.g.room]
        state = self.state(room)
        if max(self.enemy_hp(state), default=0) >= 800 and self.boss(room) is None:
            was, now = self.level(room, state)[0][1::2] >> 4, self.g.tiles()[0].ravel()
            self.opened[room.ptr] = np.nonzero((was != 0) & (now == 0))[0].tolist()

    def explore(self, max_cost=20000, strict=True, unlocked=False):
        """Cheapest path from Samus to every door and item: {node: (cost, previous node)}.

        unlocked: leave out ways that cost ammunition.
        Nodes are ("at",) for the start, ("door", ptr) for having gone through a door, ("item", id).
        """
        g = self.g
        room0 = self.rooms[g.room]
        start = self.here(room0)
        best, secrets = {("at",): (0, None)}, self.secrets()
        pq = [(0, ("at",))]
        most = (self.breath or g.u16(0x9C4)) + g.u16(0x9D6)  # health to live on
        self.burnt = burnt = {("at",): max(0, most - g.hp - g.u16(0x9D6)) if self.hot(room0) else 0}  # by the heat since the last cool room
        by_room = {}
        for it in self.items.values():
            by_room.setdefault(it["room"], []).append(it)
        dry = g.u16(0x9CC) and not g.u16(0x9CA) or g.u16(0x9D0) and not g.u16(0x9CE) or g.u16(0x9C8) >= 5 > g.u16(0x9C6)
        while pq:
            c, node = heapq.heappop(pq)
            if c > best[node][0] or node[0] in ("item", "boss", "secret") or c > max_cost:
                continue
            if node[0] == "station" and not (self.hot(self.rooms[node[1]]) and self.stations[node[1:]] in ("fog", "energy")):
                continue  # but in burning rooms they are stages on the way
            if node[0] == "at":
                room, src, live = room0, start, True
            elif node[0] == "station":
                room, live = self.rooms[node[1]], False
                src = [(node[3] + dy) * room.w * 16 + node[2] + dx for dy in (0, 1) for dx in (-1, 0, 1)]
            else:
                d = self.rom.door(node[1])
                room, src, live = self.rooms[d.dest], self.entry_tiles(d), False
            dist = self.flood(room, src, live, strict, now=unlocked)
            # Ways that need supers or power bombs Samus has run out of cost a search for more.
            bare = self.flood(room, src, live, strict, g.u16(0x9CA), g.u16(0x9CE), True) if dry else dist

            hot, wet, w = self.hot(room), self.water(room), room.w * 16
            plain = self.flood(room, src, live, strict, now=unlocked, without=0x2000) if hot and g.items & 0x2000 else None
            burns = self.lava(room, node[1] if node[0] == "door" else None)
            # She has to come in at full speed if blocks that only a boosted run breaks close off the way in.
            rush = 1000 * (node[0] == "door" and g.items & 0x2000 > 0 and self.boost_lock(room, src, dist))

            def push(n, tiles, extra):  # uses dist as it is at the time of the call
                tiles = np.asarray(tiles)
                tiles = tiles[(tiles >= 0) & (tiles < dist.size)]
                if not len(tiles):
                    return
                v = int(dist[tiles].min())
                if v >= 59000:
                    return
                # about 5.5 frames for each tile, as measured in Ascent
                loss = (burnt[node] if node[0] != "station" else 0) + v * 5.5 * self.burn_rate if hot else 0
                if plain is not None and plain[tiles].min() > v:  # the run-up and the shinespark take health too
                    loss += 60
                if hot and loss > 0.97 * most:
                    return
                v += v * self.HEAT * hot
                if wet is not None and max(min(src) // w, tiles.min() // w) > wet + 3:
                    v = v * self.WET + 300 + 30 * max(0, int(min(src) // w - tiles.max() // w))  # low jumps
                if burns is not None and max(min(src), tiles.min()) // w > burns + 1:
                    v += 1500
                if dry and bare[tiles].min() >= 59000:
                    if unlocked:
                        return
                    v += 500
                v += c + rush + extra + self.penalty.get((room.ptr, node, n), 0) + self.penalty.get((room.ptr, None, n), 0)
                if n not in best or v < best[n][0]:
                    best[n], burnt[n] = (v, node), loss
                    heapq.heappush(pq, (v, n))

            for k, d in enumerate(room.doors):
                if not d.dest:
                    continue
                lock = self.lock_cost(room, k)
                if lock is not None and not (unlocked and lock in (8, 500)):
                    out = self.exit_tiles(room, k)
                    if live and len(out) and dist[out].min() >= 59000:  # closed for now, or just closing
                        keep, dist = dist, self.flood(room, src, False, strict, now=unlocked)
                        push(("door", d.ptr), out, 12 + lock)
                        dist = keep
                    else:
                        push(("door", d.ptr), out, 12 + lock)
            if self.boss(room):
                k = ("boss", room.ptr)
                if k not in best or c + 100 < best[k][0]:
                    best[k], burnt[k] = (c + 100, node), burnt[node]
            if room.ptr in secrets:
                push(("secret", room.ptr), np.array(src), 30)
            for (rp, x, y), kind in self.stations.items():
                if rp == room.ptr:
                    near = [(y + dy) * room.w * 16 + x + dx for dy in (0, 1) for dx in (-1, 0, 1)]
                    push(("station", rp, x, y), np.array(near), 5)
            for it in by_room.get(room.ptr, ()):
                if not g.has_item(it["id"]) and not ("plm" in it and not self.key(it["plm"])) and self.present(room, it):
                    n = self.item_key(it["id"], room.ptr, it["x"], it["y"], "plm" in it)
                    w = room.w * 16  # the item's own block can be solid until it is shot or touched
                    push(("item", n), np.array([(it["y"] + b) * w + it["x"] + a for a, b in
                                                       ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1))]), 5)
        return best

    def boost_lock(self, room, src, dist):
        """Whether blocks for the Speed Booster leave no room for a run-up between them and the way in."""
        ty, bt = self.level(room, self.state(room))
        fast = np.nonzero((ty[1::2] >> 4 == 0xB) & (bt & 0xF >= 0xE) & (dist < 20))[0] if len(src) else ()
        if not len(fast):
            return False
        slow = self.flood(room, src, without=0x2000)
        return (slow < 59000).sum() < 40 < (dist < 59000).sum()

    def frontiers(self, best):
        """Doors into rooms next to a part of the world no way leads to yet: {node: number of rooms beyond}."""
        dest = lambda d: d.dest if d.dest in self.rooms else None
        known = {self.g.room} | {dest(self.rom.door(n[1])) for n in best if n[0] == "door"}
        size, out = {}, {}
        for n in best:
            if n[0] != "door" or (r := dest(self.rom.door(n[1]))) is None:
                continue
            for d in self.rooms[r].doors:
                if (to := dest(d)) is None or to in known:
                    continue
                if to not in size:
                    beyond, todo = {to}, [to]
                    while todo:
                        for e in self.rooms[todo.pop()].doors:
                            if (k := dest(e)) is not None and k not in known and k not in beyond:
                                beyond.add(k)
                                todo.append(k)
                    size[to] = len(beyond)
                out[n] = max(out.get(n, 0), size[to])
        return out

    @staticmethod
    def path(best, node):
        out = []
        while node is not None and node[0] != "at":
            out.append(node)
            node = best[node][1]
        return out[::-1]
