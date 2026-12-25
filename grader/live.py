"""Checks that play: a test floor built in the game's memory, mirrored moves, hanging things, random play."""
import random
import re

import numpy as np

import pictures  # noqa: F401  (finds smsolver)
from smsolver.emu import DOWN, LEFT, RIGHT, START, UP, A, B, L, R, X, Emu

JUMP, DASH, SHOT = A, B, X
OTHER = {LEFT: RIGHT, RIGHT: LEFT}
FULL = 21                                               # half of Samus's height


def start_in(data, art, rooms, ptr, first):
    """The ROM with its load stations in room `first` moved to room ptr. first: the room it is in now."""
    d, r = bytearray(data), art.rom
    stations = [a for area in range(8) for k in range(24) if r.u16(0x80, a := r.u16(0x80, 0xC4B5 + 2 * area) + 14 * k) == first]
    door = next(x for q in rooms.values() for x in q.doors if x.dest == ptr)
    sx, sy = door.screen
    carries = max(r.u16(0x80, a + 4) for a in stations)  # our hack keeps there what Samus starts with (sr388/room.py)
    for a in stations:
        o = r.off(0x80, a)
        for i, v in enumerate((ptr, door.ptr, carries, sx * 256, sy * 256, 100, 0)):
            d[o + 2 * i], d[o + 2 * i + 1] = v & 255, v >> 8
    return bytes(d)


class Live:
    def __init__(self, path):
        self.e = Emu(path)

    # -- getting there
    def boot(self):
        e = self.e
        for f in range(12000):
            if e.u16(0x998) == 8 and f > 600:
                break
            e.step(START if f % 40 < 4 and f > 200 else 0)
        else:
            raise SystemExit("the game did not start")
        e.step(0, 300)
        self.home = e.freeze()

    def put(self, a, v):
        self.e.ram[a & 0x1FFFF] = v & 255
        self.e.ram[(a & 0x1FFFF) + 1] = v >> 8 & 255

    def place(self, x, y):
        for a, v in ((0xAF6, x), (0xAFA, y), (0xB10, x), (0xB14, y), (0xAF8, 0), (0xAFC, 0)):
            self.put(a, v)

    def pos(self):
        return self.e.u16(0xAF6), self.e.u16(0xAFA)

    def no_enemies(self):
        for k in range(32):
            self.put(0xF78 + 64 * k, 0)

    def arena(self):
        """Turn the room Samus is in into one long flat floor. Returns the middle and the height of her centre."""
        e = self.e
        w, h = e.u16(0x7A5), e.u16(0x7A7)
        blocks = np.zeros((h, w), "<u2")
        floor = h - 4
        blocks[floor:] = 0x8000
        blocks[:1] = 0x8000
        blocks[:, 0] = blocks[:, -1] = 0x8000
        e.ram[0x10002:0x10002 + 2 * w * h] = np.frombuffer(blocks.tobytes(), np.uint8)
        e.ram[0x16402:0x16402 + w * h] = 0
        self.no_enemies()
        for k in range(40):                             # nor items and other objects of the room
            self.put(0x1C37 + 2 * k, 0)
        self.put(0x1962, 0xFFFF), self.put(0x195E, 0xFFFF)      # no liquid
        return w * 8, floor * 16 - FULL

    def stand(self, x, y, face):
        self.place(x, y - 4)
        e = self.e
        e.step(0, 40)
        e.step(face, 2)
        e.step(0, 40)
        self.place(x, self.pos()[1])
        e.step(0, 4)

    def settle(self, tiles):
        """Put Samus on a floor of the room as it is. tiles: where her feet can be."""
        x, y = sorted(tiles)[len(tiles) // 2]
        self.place(x * 16 + 8, y * 16 + 16 - FULL)
        self.e.step(0, 60)
        self.home = self.e.freeze()

    # -- pictures of sprites
    def vram(self):
        b = self.e.freeze()
        m = re.search(rb"VRA:065536:", b)
        return np.frombuffer(b[m.end():m.end() + 65536], np.uint8)

    def samus(self, vram=None):
        """Colour numbers of what is drawn with Samus's palette, 64 x 64 around her."""
        ram = self.e.ram
        v = self.vram() if vram is None else vram
        t = pictures.tiles(v[0xC000:].tobytes())
        out = np.zeros((64, 64), np.uint8)
        x0, y0 = self.pos()
        x0, y0 = x0 - self.e.u16(0x911) - 32, y0 - self.e.u16(0x915) - 32
        for k in reversed(range(128)):
            x, y, n, at = (int(ram[0x370 + 4 * k + i]) for i in range(4))
            hi = int(ram[0x570 + k // 4]) >> 2 * (k % 4) & 3
            if y >= 0xE0 or at >> 1 & 7 != 2 and at >> 1 & 7 != 4:
                continue
            x -= 256 * (hi & 1)
            size = 2 if hi & 2 else 1
            n |= (at & 1) << 8
            pic = np.vstack([np.hstack([t[(n + r * 16 + c) % len(t)] for c in range(size)]) for r in range(size)])
            pic = pic[:, ::-1] if at & 0x40 else pic
            pic = pic[::-1] if at & 0x80 else pic
            for r in range(8 * size):
                for c in range(8 * size):
                    i, j = y + r - y0, x + c - x0
                    if pic[r, c] and 0 <= i < 64 and 0 <= j < 64:
                        out[i, j] = pic[r, c]
        return out


# script: (frames, buttons); F is the way she faces, K the other way
F, K = "F", "K"
MOVES = {
    "run": [(40, (F,)), (20, ())],
    "run fast, let go": [(50, (F, DASH)), (70, ())],
    "run, press back": [(40, (F,)), (40, (K,))],
    "run fast, let go, press back": [(50, (F, DASH)), (12, ()), (40, (K,))],
    "jump on the spot": [(25, (JUMP,)), (50, ())],
    "jump forward": [(20, (F,)), (25, (F, JUMP)), (50, (F,))],
    "run fast, jump": [(50, (F, DASH)), (30, (F, DASH, JUMP)), (60, ())],
    "crouch, roll": [(12, (DOWN,)), (4, ()), (12, (DOWN,)), (40, (F,)), (30, ())],
    "aim up, run": [(40, (F, R)), (20, ())],
    "aim down, run": [(40, (F, L)), (20, ())],
}


def play(live, script, face, each=None):
    out, x0 = [], live.pos()[0]
    for n, keys in script:
        b = 0
        for k in keys:
            b |= face if k == F else OTHER[face] if k == K else k
        for _ in range(n):
            live.e.step(b)
            x, y = live.pos()
            out.append(((x - x0) * (1 if face == RIGHT else -1), y))
            if each:
                each(b)
    return np.array(out)


def mirrored(live):
    """Every move to the left and to the right. Returns move -> (biggest difference in pixels, ends right, left)."""
    e, out = live.e, {}
    e.unfreeze(live.home)
    x, y = live.arena()
    start = {}
    for face in (RIGHT, LEFT):
        live.stand(x, y, face)
        start[face] = e.freeze()
    for name, script in MOVES.items():
        t = []
        for face in (RIGHT, LEFT):
            e.unfreeze(start[face])
            t.append(play(live, script, face))
        out[name] = int(np.abs(t[0] - t[1]).max()), int(t[0][-1][0]), int(t[1][-1][0])
    return out


def frames_of_samus(live, step=3):
    """Pictures of Samus in every move: pose, whether the hack draws her itself, picture."""
    e, out = live.e, []
    e.unfreeze(live.home)
    x, y = live.arena()
    for face in (RIGHT, LEFT):
        live.stand(x, y, face)
        s = e.freeze()
        for name, script in MOVES.items():
            e.unfreeze(s)
            n = [0]

            def see(b):
                n[0] += 1
                if n[0] % step == 0:
                    out.append((e.u16(0xA1C), e.u16(0xA5C) != 0xEB52, live.samus(), name))
            play(live, script, face, see)
    return out


def hanging(live, art, room, state):
    """Things that stay where they are: how far is their picture from the drawn walls? The room has to be loaded."""
    e = live.e
    pic, _, types, _, _ = art.room(room, state)
    wall = pic > 0
    out = []
    base = e.freeze()
    for k in range(32):
        s = 0xF78 + 64 * k
        e.unfreeze(base)
        if not e.u16(s):
            continue
        ex, ey = e.u16(s + 2), e.u16(s + 6)
        if not (0 < ex < room.w * 256 and 0 < ey < room.h * 256):
            continue
        cx, cy = min(max(ex - 128, 0), room.w * 256 - 256), min(max(ey - 112, 0), room.h * 256 - 256)
        places = set()
        for _ in range(60):
            live.place(min(max(ex + (90 if ex - cx < 128 else -90), 24), room.w * 256 - 24), min(max(ey, 60), room.h * 256 - 40))
            live.put(0x911, cx), live.put(0x915, cy), live.put(0x18A8, 60)
            e.step(0)
            places.add((e.u16(s + 2), e.u16(s + 6)))
        if len(places) > 1 or not e.u16(s) or e.u16(s + 0xE) & 0x100:
            continue
        mask = sprite(live, art, s, e.u16(s))
        if mask is None:
            continue
        ys, xs = mask[0] + ey, mask[1] + ex
        keep = (ys >= 0) & (ys < wall.shape[0]) & (xs >= 0) & (xs < wall.shape[1])
        ys, xs = ys[keep], xs[keep]
        gap = min(side_gap(wall, ys, xs, -1), side_gap(wall, ys, xs, 1), side_gap(wall.T, xs, ys, -1), side_gap(wall.T, xs, ys, 1))
        out.append((e.u16(s), ex, ey, gap))
    e.unfreeze(base)
    return out


def side_gap(wall, ys, xs, way):
    """Empty pixels between the end of a picture (its top for way -1, else its foot) and the wall beyond it."""
    end = ys.min() if way < 0 else ys.max()
    columns = np.unique(xs[np.abs(ys - end) < 3])
    gaps = []
    for x in columns:
        line = wall[end::-1, x] if way < 0 else wall[end:, x]
        gaps.append(int(np.argmax(line)) if line.any() else 99)
    return float(np.median(gaps))


def sprite(live, art, slot, header):
    """Pixels (y, x from the enemy's place) of the picture an enemy shows now."""
    e, r = live.e, art.rom
    at, bank = e.u16(slot + 0x16), r.u8(0xA0, header + 0x0C)
    if at < 0x8000:
        return None
    n = r.u16(bank, at)
    if not 0 < n < 128:
        return None
    sheet = art.enemy(header)[0]
    ys, xs = [], []
    for i in range(n):
        o = at + 2 + 5 * i
        x, y, t = r.u16(bank, o), r.u8(bank, o + 2), r.u16(bank, o + 3)
        size = 16 if x & 0x8000 else 8
        x, y, num = (x & 0x1FF) - (512 if x & 0x100 else 0), y - (256 if y > 127 else 0), t & 0xFF
        cy, cx = num // 16 * 8, num % 16 * 8
        p = sheet[cy:cy + size, cx:cx + size]
        if p.shape != (size, size):
            continue
        p = p[:, ::-1] if t & 0x4000 else p
        p = p[::-1] if t & 0x8000 else p
        a, b = np.nonzero(p)
        ys.append(a + y), xs.append(b + x)
    return (np.concatenate(ys), np.concatenate(xs)) if ys else None


def garbled(live, art, state):
    """Whether what the game holds in memory is what the ROM says: numbers of wrong blocks and tiles."""
    gfx, table, _ = art.tileset(state.tileset)
    e = live.e
    ram = np.frombuffer(e.ram[0xA000:0xA000 + 0x2000].tobytes(), "<u2").reshape(-1, 4)
    used = np.unique(np.frombuffer(e.ram[0x10002:0x10002 + 2 * e.u16(0x7A5) * e.u16(0x7A7)].tobytes(), "<u2") & 0x3FF)
    used = used[used >= 0x100]                          # the common blocks change during play
    bad = int((ram[used] != table[used]).any(1).sum())
    v = pictures.tiles(live.vram()[:0x5000].tobytes())
    num = np.unique(table[used] & 0x3FF)
    num = num[num < len(v)]
    return bad, int((v[num] != gfx[num]).any((1, 2)).sum())


def random_play(live, seed, frames=2400):
    """Random buttons, the way a person mashes them. Returns lag frames, and whether she ended up stuck."""
    e, rng = live.e, random.Random(seed)
    e.unfreeze(live.home)
    lag, run, left, b, seen = 0, 0, 0, 0, []
    for f in range(frames):
        if e.u16(0x998) != 8:
            break
        if left == 0:
            left = rng.choice((4, 10, 25, 50))
            b = rng.choice((LEFT, RIGHT, LEFT, RIGHT, 0, UP, DOWN)) | rng.choice((0, 0, JUMP, DASH, JUMP | DASH, SHOT, L, R, DOWN))
        left -= 1
        c = e.u16(0x5B6)
        live.put(0x9C2, 99)
        e.step(b)
        run = run + 1 if e.u16(0x5B6) == c else 0
        lag += run > 0
        if run == 60:                                   # not slow: the message about an item stops the clock
            lag -= 60
        elif run > 60:
            lag -= 1
        seen.append(live.pos())
    tail = np.array(seen[-600:])
    stuck = len(tail) == 600 and int(np.ptp(tail, 0).max()) < 8 and e.u16(0x998) == 8
    if stuck:                                           # really? try it on purpose
        x, y = live.pos()
        for b in (UP, LEFT, RIGHT, JUMP, LEFT | JUMP, RIGHT | JUMP):
            e.step(0, 10)
            e.step(b, 50)
            stuck &= abs(live.pos()[0] - x) + abs(live.pos()[1] - y) < 12
    return lag, bool(stuck)
