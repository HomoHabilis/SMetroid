"""Static map data parsed from the ROM: rooms, state variants, doors, items.

Only the ROM's own tables are read, so a hack that keeps the vanilla formats parses the same way.
"""
import dataclasses as D
import functools

DEFAULT, EVENT, BOSS, DOOR = 0xE5E6, 0xE612, 0xE629, 0xE5EB
COND_ARGS = {0xE612: 1, 0xE629: 1, 0xE5EB: 2, 0xE5FF: 0, 0xE640: 0, 0xE652: 0, 0xE669: 0, 0xE678: 0}


@D.dataclass
class Door:
    ptr: int
    dest: int
    flags: int
    direction: int  # 0 right, 1 left, 2 down, 3 up (+4: door closes behind)
    cap: tuple
    screen: tuple
    dist: int

    @property
    def elevator(self):
        return bool(self.flags & 0x80) and self.dest != 0


@D.dataclass
class State:
    cond: int
    arg: int
    ptr: int
    level: int
    tileset: int
    fx: int
    enemies: int
    enemy_set: int
    scroll: int
    plms: int


@D.dataclass
class Room:
    ptr: int
    index: int
    area: int
    x: int
    y: int
    w: int
    h: int
    doors: list
    states: list

    @property
    def platform(self):
        """Index of the pseudo-door that marks an elevator platform, or None."""
        return next((k for k, d in enumerate(self.doors) if not d.dest), None)


@D.dataclass
class Plm:
    id: int
    x: int
    y: int
    arg: int


@D.dataclass
class Statue(Plm):
    """A thing worn down by missiles and super missiles alone; it can bar the way, and set an event once it breaks."""
    hp: int
    heals: int  # each frame
    event: int  # -1: none
    slot: int  # among the enemies of the room


class Rom:
    def __init__(self, data):
        self.d = bytes(data)
        self.plm_bank = self.u8(0x84, 0x8487)  # hacks move these lists to where there is room

    def off(self, bank, addr):
        return ((bank & 0x7F) << 15) | (addr & 0x7FFF)

    def u8(self, bank, a):
        return self.d[self.off(bank, a)]

    def u16(self, bank, a):
        o = self.off(bank, a)
        return self.d[o] | self.d[o + 1] << 8

    @functools.lru_cache(None)
    def door(self, ptr):
        o = self.off(0x83, ptr)
        b = self.d[o:o + 12]
        return Door(ptr, b[0] | b[1] << 8, b[2], b[3], (b[4], b[5]), (b[6], b[7]), b[8] | b[9] << 8)

    def valid_room(self, ptr):
        if not 0x91F8 <= ptr < 0xE82C:
            return False
        o = self.off(0x8F, ptr)
        b = self.d[o:o + 11]
        return b[1] < 8 and 0 < b[4] <= 16 and 0 < b[5] <= 16 and (b[9] | b[10] << 8) >= 0x8000

    @functools.lru_cache(None)
    def room(self, ptr):
        o = self.off(0x8F, ptr)
        b = self.d[o:o + 11]
        states, a = [], ptr + 11
        while True:
            c = self.u16(0x8F, a)
            a += 2
            if c == DEFAULT:
                states.append(self._state(c, 0, a))
                break
            n = COND_ARGS.get(c)
            if n is None:
                raise ValueError(f"room {ptr:04X}: unknown state condition {c:04X}")
            arg = 0 if n == 0 else self.u8(0x8F, a) if n == 1 else self.u16(0x8F, a)
            states.append(self._state(c, arg, self.u16(0x8F, a + n)))
            a += n + 2
        doors, dl = [], b[9] | b[10] << 8
        while True:
            p = self.u16(0x8F, dl)
            if p < 0x8000:
                break
            d = self.door(p)
            if d.dest and not self.valid_room(d.dest):
                break
            doors.append(d)
            dl += 2
        return Room(ptr, b[0], b[1], b[2], b[3], b[4], b[5], doors, states)

    def _state(self, cond, arg, p):
        w = lambda i: self.u16(0x8F, p + i)
        return State(cond, arg, p, w(0) | self.u8(0x8F, p + 2) << 16, self.u8(0x8F, p + 3), w(6), w(8), w(10), w(14), w(20))

    @functools.lru_cache(None)
    def _plms(self, a):
        out, b = [], self.plm_bank
        while a >= 0x8000 and self.u16(b, a):
            out.append(Plm(self.u16(b, a), self.u8(b, a + 2), self.u8(b, a + 3), self.u16(b, a + 4)))
            a += 6
        return tuple(out)

    def plms(self, state):
        return self._plms(state.plms)

    def enemies(self, state):
        """[(species, x, y)] in pixels."""
        out, a = [], state.enemies
        while (e := self.u16(0xA1, a)) != 0xFFFF and len(out) < 32:
            out.append((e, self.u16(0xA1, a + 2), self.u16(0xA1, a + 4)))
            a += 16
        return out

    def all_rooms(self, start=(0x91F8, 0xDF45)):
        seen, todo = {}, list(start)
        while todo:
            p = todo.pop()
            if p in seen:
                continue
            seen[p] = r = self.room(p)
            todo += [d.dest for d in r.doors if d.dest]
        return seen
