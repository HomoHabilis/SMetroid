"""Pictures of a ROM's rooms and enemies, read from its own tables, so that hacks with the usual formats work too."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from smsolver.rooms import Rom  # noqa: E402
from smsolver.world import decompress  # noqa: E402

OFF, VOID = 0, -1


def colours(raw):
    c = np.frombuffer(raw[:len(raw) // 2 * 2], "<u2").astype(int)
    c = np.stack([c & 31, c >> 5 & 31, c >> 10 & 31], 1)
    return (c * 255 // 31).astype(np.uint8)


def tiles(raw):
    """4 bits per pixel graphics to an array n x 8 x 8."""
    a = np.frombuffer(raw[:len(raw) // 32 * 32], np.uint8).reshape(-1, 32)
    planes = [a[:, p:p + 16:2] if p < 2 else a[:, 16 + p - 2:32:2] for p in range(4)]
    return sum(np.unpackbits(p, axis=1).reshape(-1, 8, 8) << i for i, p in enumerate(planes))


class Art:
    def __init__(self, path):
        self.rom = Rom(open(path, "rb").read())
        self.cre = decompress(self.rom.d, self.rom.off(0xB9, 0x8000)), decompress(self.rom.d, self.rom.off(0xB9, 0xA09D))
        self.sets = {}

    def long(self, bank, a):
        return self.rom.off(self.rom.u8(bank, a + 2), self.rom.u16(bank, a))

    def tileset(self, n):
        """(tiles, block table, colours) of a tileset."""
        if n not in self.sets:
            r, table = self.rom, 0xE7A7
            if r.u8(0x82, 0xDF02) == 0x20 and n >= 29:              # this hack's own list, see sr388/asm/start.s
                at = r.u16(0x82, 0xDF03)
                table = r.u16(0x82, at + 10) & 0xFFFF
            at = r.u16(0x8F, table + 2 * n & 0xFFFF)
            table, gfx, pal = (decompress(r.d, self.long(0x8F, at + k)) for k in (0, 3, 6))
            g = np.zeros((1024, 8, 8), np.uint8)
            own = tiles(gfx)[:1024]
            g[0x280:0x280 + len(tiles(self.cre[0]))] = tiles(self.cre[0])[:0x180]
            g[:len(own)] = own
            b = np.zeros(4 * 1024, "<u2")
            common, mine = np.frombuffer(self.cre[1], "<u2"), np.frombuffer(table[:len(table) // 2 * 2], "<u2")
            b[:min(len(common), 1024)] = common[:1024]
            b[1024:1024 + len(mine)] = mine[:3072]
            self.sets[n] = g, b.reshape(-1, 4), colours(pal)
        return self.sets[n]

    def start_rooms(self):
        """Rooms of the load stations: a hack's rooms need not be joined to the original ones."""
        out = []
        for area in range(8):
            p = self.rom.u16(0x80, 0xC4B5 + 2 * area)
            for k in range(24):
                room = self.rom.u16(0x80, p + 14 * k)
                if self.rom.valid_room(room) or 0xE82C <= room < 0xFFC0 and self.plausible(room):
                    out.append(room)
        return out

    def plausible(self, ptr):
        b = [self.rom.u8(0x8F, ptr + i) for i in range(13)]
        return b[1] < 8 and 0 < b[4] <= 16 and 0 < b[5] <= 16 and b[10] >= 0x80 and self.rom.u16(0x8F, ptr + 11) == 0xE5E6

    def rooms(self):
        """All rooms that can be reached through doors, however the hack placed them."""
        self.rom.valid_room = lambda p: 0x91F8 <= p < 0xFFC0 and self.any_room(p)
        seen, todo = {}, [0x91F8] + self.start_rooms()
        while todo:
            p = todo.pop()
            if p in seen:
                continue
            try:
                seen[p] = r = self.rom.room(p)
            except (ValueError, IndexError):
                seen[p] = None
                continue
            todo += [d.dest for d in r.doors if d.dest]
        return {k: v for k, v in seen.items() if v}

    def any_room(self, p):
        b = [self.rom.u8(0x8F, p + i) for i in range(11)]
        return b[1] < 8 and 0 < b[4] <= 16 and 0 < b[5] <= 16 and b[10] >= 0x80

    def level(self, room, state):
        d = decompress(self.rom.d, self.rom.off(state.level >> 16, state.level & 0xFFFF))
        n = room.w * room.h * 256
        size = d[0] | d[1] << 8
        w = np.frombuffer(d[2:2 + 2 * n], "<u2").reshape(room.h * 16, room.w * 16)
        bts = np.frombuffer(d[2 + size:2 + size + n].ljust(n, b"\0"), np.uint8).reshape(room.h * 16, room.w * 16)
        return w & 0xFFF, w >> 12, bts

    def draw(self, blocks, tileset):
        """Block numbers (with flips) to colour numbers (palette * 16 + colour, 0 transparent) and tile numbers."""
        g, table, _ = self.tileset(tileset)
        h, w = blocks.shape
        b = table[blocks & 0x3FF].astype(int)                       # h, w, 4
        fx, fy = blocks >> 10 & 1, blocks >> 11 & 1
        out, num = np.zeros((h * 2, w * 2, 8, 8), np.uint8), np.zeros((h * 2, w * 2), int)
        for q in range(4):
            src = q ^ fx ^ (fy << 1)
            e = np.take_along_axis(b, src[..., None], 2)[..., 0]
            e = e ^ (fx << 14) ^ (fy << 15)
            t = g[e & 0x3FF]
            t = np.where((e >> 14 & 1)[..., None, None] == 1, t[..., ::-1], t)
            t = np.where((e >> 15 & 1)[..., None, None] == 1, t[..., ::-1, :], t)
            out[q >> 1::2, q & 1::2] = np.where(t > 0, t + 16 * (e >> 10 & 7)[..., None, None], 0)
            num[q >> 1::2, q & 1::2] = e & 0x3FF
        return out.swapaxes(1, 2).reshape(h * 16, w * 16), num

    def room(self, room, state):
        """Colour numbers, tile numbers, the block types and the colours."""
        blocks, types, bts = self.level(room, state)
        pic, num = self.draw(blocks.astype(int), state.tileset)
        return pic, num, types, bts, self.tileset(state.tileset)[2]

    def enemy_set(self, state):
        """Headers of the enemies whose pictures a room loads."""
        out, a = [], state.enemy_set
        while a >= 0x8000 and self.rom.u16(0xB4, a) != 0xFFFF and len(out) < 6:
            out.append(self.rom.u16(0xB4, a))
            a += 4
        return out

    def enemy(self, header):
        """An enemy's sheet of pictures (colour numbers, 128 wide), its 16 colours, its bytes and its health."""
        u = lambda o: self.rom.u16(0xA0, header + o)
        size = u(0) & 0x7FFF
        at = self.rom.off(self.rom.u8(0xA0, header + 0x38), u(0x36))
        t = tiles(self.rom.d[at:at + size])
        n = len(t) // 16
        sheet = t[:n * 16].reshape(n, 16, 8, 8).swapaxes(1, 2).reshape(n * 8, 128)
        o = self.rom.off(self.rom.u8(0xA0, header + 0x0C), u(2))
        return sheet, colours(self.rom.d[o:o + 32]), size, u(4)
