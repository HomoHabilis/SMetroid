"""Builds the SR388 tribute hack from your own ROM: python3 build.py ROM.sfc OUTDIR

Needs the Japan/USA ROM, numpy, pillow and cc65 (ca65, ld65). Writes sr388.sfc, sr388.ips and room.png.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

import art
import lz
import room

HERE = os.path.dirname(os.path.abspath(__file__))
SHA1 = "da957f0d63d14cb441d215462904c4fa8519c613"
STATION, TILESET = 2, 29
EQUIPMENT = 0x1004                                      # morph ball, bombs
FG_PAL, BG_PAL = 4, 5
TILES = 0x280                                           # room for the area's own 8x8 tiles

# name: (bank, address, room for bytes)
SEGMENTS = {
    "HOOK_MOVE": (0x90, 0xA347, 3), "HOOK_NEW": (0x82, 0xEED9, 6), "HOOK_TILESET": (0x82, 0xDF02, 3),
    "BANK82": (0x82, 0xF70F, 0x8F0), "BANK90": (0x90, 0xF63A, 0x9C0), "BANKA3": (0xA3, 0xF311, 0xCE0),
}
# where data tables go
FREE = {0x83: 0xAD66, 0x8F: 0xE99A, 0xA0: 0xF7D3, 0xA1: 0xEBD1, 0xB4: 0xF4B8, 0xE0: 0x8000}


def pc(bank, addr):
    return (bank & 0x7F) << 15 | addr & 0x7FFF


def w(*v):
    return b"".join((x & 0xFFFF).to_bytes(2, "little") for x in v)


def long(bank, addr):
    return w(addr) + bytes([bank])


class Rom:
    def __init__(self, data):
        self.d = bytearray(data) + bytes(0x400000 - len(data))
        self.free = dict(FREE)

    def put(self, bank, addr, data):
        self.d[pc(bank, addr):pc(bank, addr) + len(data)] = data

    def add(self, bank, data):
        a = self.free[bank]
        if a + len(data) > 0x10000:
            raise SystemExit(f"bank {bank:02X} is full")
        assert len(set(self.d[pc(bank, a):pc(bank, a) + len(data)])) <= 1, 'space is in use'
        self.put(bank, a, data)
        self.free[bank] = a + len(data)
        return a


FLIPS = [(0, lambda a: a), (0x4000, lambda a: a[:, ::-1]), (0x8000, lambda a: a[::-1]), (0xC000, lambda a: a[::-1, ::-1])]


class Tiles:
    """8x8 tiles, stored once whatever way they are flipped."""

    def __init__(self):
        self.list, self.known = [], {}

    def get(self, a):
        k = a.tobytes()
        if k not in self.known:
            i = len(self.list)
            self.list.append(a.copy())
            for bits, f in FLIPS:
                self.known.setdefault(f(a).tobytes(), i | bits)
        return self.known[k]


def reduce_tiles(img, pal, budget):
    """Replace 8x8 tiles by similar ones until at most `budget` different ones are left."""
    h, wd = img.shape
    t = img.reshape(h // 8, 8, wd // 8, 8).swapaxes(1, 2).reshape(-1, 8, 8)
    light = pal.astype(np.float32).mean(1)
    uniq, index = np.unique(t.reshape(len(t), 64), axis=0, return_inverse=True)
    index = index.ravel()
    weight = np.bincount(index).astype(np.float32)
    px = light[uniq].reshape(-1, 8, 8)
    # compare slightly blurred tiles, so that the dither pattern does not count
    b = np.pad(px, ((0, 0), (1, 1), (1, 1)), "edge")
    blur = sum(b[:, y:y + 8, x:x + 8] for y in range(3) for x in range(3)) / 9
    f = np.concatenate([blur.reshape(len(px), -1), px.reshape(len(px), -1) * .35], 1)
    d = ((f[:, None] - f[None]) ** 2).sum(-1)
    alive = np.ones(len(f), bool)
    owner = np.arange(len(f))
    np.fill_diagonal(d, np.inf)
    while alive.sum() > budget:
        cost = np.where(alive[:, None] & alive[None], d * np.minimum(weight[:, None], weight[None]), np.inf)
        i, j = np.unravel_index(cost.argmin(), cost.shape)
        if weight[i] > weight[j]:
            i, j = j, i
        alive[i] = False
        owner[owner == i] = j
        weight[j] += weight[i]
    out = uniq[owner[index]].reshape(h // 8, wd // 8, 8, 8).swapaxes(1, 2).reshape(h, wd)
    return out


def assemble(rom, symbols):
    cfg = "MEMORY {\n" + "".join(
        f"{n}: start=${a:04X}, size=${s:X}, file=\"%O.{n}\";\n" for n, (b, a, s) in SEGMENTS.items()) + "}\nSEGMENTS {\n" + \
        "".join(f"{n}: load={n}, type=ro, optional=yes;\n" for n in SEGMENTS) + "}\n"
    with tempfile.TemporaryDirectory() as tmp:
        open(f"{tmp}/arm.bin", "wb").write(art.sheet_4bpp(art.arm()))
        open(f"{tmp}/l.cfg", "w").write(cfg)
        objs = []
        for src in ("hang", "start", "icicle"):
            objs.append(f"{tmp}/{src}.o")
            subprocess.run(["ca65", "-g", "--cpu", "65816", "-I", tmp, "--bin-include-dir", tmp, "-o", objs[-1],
                            *(x for k, v in symbols.items() for x in ("-D", f"{k}={v}")),
                            f"{HERE}/asm/{src}.s"], check=True)
        subprocess.run(["ld65", "-C", f"{tmp}/l.cfg", "-Ln", f"{tmp}/labels", "-o", f"{tmp}/out", *objs], check=True)
        for n, (b, a, s) in SEGMENTS.items():
            code = open(f"{tmp}/out.{n}", "rb").read()
            assert s < 16 or all(x == 0xFF for x in rom.d[pc(b, a):pc(b, a) + len(code)]), n
            rom.put(b, a, code)
        return {l.split()[2].lstrip("."): int(l.split()[1], 16) for l in open(f"{tmp}/labels")}


def draw_room(rom):
    t, bts = room.build()
    m = room.mask(t, bts)
    fg, bg = art.ice(m), art.cave()
    tiles = Tiles()
    tiles.get(np.zeros((8, 8), np.uint8))

    # foreground: 16x16 blocks, numbered from 0x100
    blocks, table = {}, bytearray()
    level = bytearray()
    for y in range(room.H):
        for x in range(room.W):
            a = fg[y * 16:y * 16 + 16, x * 16:x * 16 + 16]
            if not a.any():
                n = 0xFF
            else:
                k = a.tobytes()
                if k not in blocks:
                    blocks[k] = 0x100 + len(blocks)
                    for r in (0, 8):
                        for c in (0, 8):
                            table += w(tiles.get(a[r:r + 8, c:c + 8]) | FG_PAL << 10)
                n = blocks[k]
            level += w(n | int(t[y, x]) << 12)
    level = w(len(level)) + level + bts.tobytes()
    n_fg = len(tiles.list)

    # background: 64 x 32 tiles, simplified to fit the space that is left
    budget = TILES - n_fg
    while True:
        small = reduce_tiles(bg, art.ROCK, budget)
        trial = {s for y in range(0, 256, 8) for x in range(0, 512, 8)
                 for s in [min(f(small[y:y + 8, x:x + 8]).tobytes() for _, f in FLIPS)]}
        if len(trial) <= TILES - n_fg:
            break
        budget -= 8
    maps = [bytearray(), bytearray()]
    for y in range(0, 256, 8):
        for x in range(0, 512, 8):
            maps[x // 256].extend(w(tiles.get(small[y:y + 8, x:x + 8]) | BG_PAL << 10))
    print(f"{n_fg} foreground tiles, {len(tiles.list) - n_fg} background tiles, {len(blocks)} blocks")
    view = np.where((fg > 0)[..., None], art.ICE[fg], np.tile(art.ROCK[small], (2, 2, 1))[:room.H * 16, :room.W * 16])
    return level, b"".join(map(art.to_4bpp, tiles.list)), bytes(table), bytes(maps[0] + maps[1]), view


def build(src):
    if hashlib.sha1(src).hexdigest() != SHA1:
        raise SystemExit("This is not the unheadered Japan/USA ROM of Super Metroid.")
    rom = Rom(src)
    level, gfx, table, bgmap, view = draw_room(rom)

    # tileset: colours of the common blocks and the status bar stay, the rest is ours
    off = pc(0xC2, 0xAD7C)
    pal = bytearray(lz.decompress(src, off))
    pal[FG_PAL * 32:FG_PAL * 32 + 32] = art.bgr15(art.ICE)
    pal[BG_PAL * 32:BG_PAL * 32 + 32] = art.bgr15(art.ROCK)
    at = {k: long(0xE0, rom.add(0xE0, lz.compress(v))) for k, v in
          dict(level=level, gfx=gfx, table=table, map=bgmap, pal=pal).items()}
    ours = rom.add(0x8F, at["table"] + at["gfx"] + at["pal"])
    tilesets = rom.add(0x8F, w(ours))

    labels = assemble(rom, dict(OUR_TILESETS=tilesets, START_STATION=STATION, EQUIPMENT=EQUIPMENT))

    # icicle: graphics, colours, enemy header
    a3 = {"free": 0xF311 + 0x600}
    sheet = art.sheet_4bpp(art.icicle())
    rom.put(0xA3, a3["free"], sheet)
    rom.put(0xA3, a3["free"] + len(sheet), art.bgr15(art.SPRITE))
    head = bytearray(64)
    for o, v in {0: len(sheet), 2: a3["free"] + len(sheet), 4: 10, 6: 15, 8: 5, 10: 14, 12: 0xA3, 14: 0x21,
                 0x12: labels["icicle_init"], 0x14: 1, 0x18: labels["icicle_main"], 0x1A: 0x800A, 0x1C: 0x804C,
                 0x1E: 0x8041, 0x30: 0x8023, 0x32: 0x802D, 0x36: a3["free"], 0x3A: 0xF206, 0x3C: 0xEC1C}.items():
        head[o:o + 2] = w(v)
    head[0x38], head[0x39] = 0xA3, 5
    rom.free[0xA0] = (rom.free[0xA0] + 63) // 64 * 64
    icicle = rom.add(0xA0, head)
    enemies = rom.add(0xA1, b"".join(w(icicle, int(x * 16), int(y * 16) + 16, 0, 0x2800, 0, 0, 0)
                                     for x, y in room.ICICLES) + b"\xff\xff\x00")
    enemy_set = rom.add(0xB4, w(icicle, 1) + b"\xff\xff")

    # the room itself
    plms = rom.add(0x8F, b"".join(w(p, x | y << 8, 0x50 + i) for i, (x, y, p) in enumerate(room.ITEMS)) + w(0))
    scrolls = rom.add(0x8F, bytes([2]) * (room.W // 16 * (room.H // 16)))
    doors = rom.add(0x8F, w(0))
    back = rom.add(0x8F, w(4) + at["map"] + w(0x4000) + w(2) + long(0x7E, 0x4000) + w(0x4800, 0x800)
                   + w(2) + long(0x7E, 0x4800) + w(0x4C00, 0x800) + w(0))
    fx = rom.add(0x83, w(0, -1, -1, 0) + bytes([0, room.FX, 2, room.FX_BLEND, 0, 0, 0, 0]))
    head = bytes([0, 0, 0, 0, room.W // 16, room.H // 16, 0x70, 0xA0, 0]) + w(doors, 0xE5E6)
    state = at["level"] + bytes([TILESET]) + bytes(room.MUSIC) + w(fx, enemies, enemy_set) + bytes([0x81, 0x41]) \
        + w(scrolls, 0, 0, plms, back, 0x91D5)
    here = rom.add(0x8F, head + state)
    door = rom.add(0x83, w(here) + bytes([0, 0, 0, 0, 0, 1]) + w(0x8000, 0))
    x, y = room.START
    rom.put(0x80, 0xC4C5 + 14 * STATION,
            w(here, door, 0, 0, 256, y * 16 + 16 - 24 - 256, x * 16 + 8 - 128))
    print(f"room {here:04X}, {rom.free[0xE0] - 0x8000} bytes in bank E0")
    return rom.d, view, labels


def ips(old, new):
    out, i, n = bytearray(b"PATCH"), 0, len(new)
    old = bytes(old) + b"\0" * (n - len(old))
    diff = np.flatnonzero(np.frombuffer(old, np.uint8) != np.frombuffer(bytes(new), np.uint8))
    groups = np.split(diff, np.flatnonzero(np.diff(diff) > 6) + 1)
    for g in groups:
        a, b = int(g[0]), int(g[-1]) + 1
        while a < b:
            if a == 0x454F46:                            # would read as the end mark
                a -= 1
            k = min(b - a, 0xFFFF)
            part = bytes(new[a:a + k])
            if k > 16 and part == part[:1] * k:
                out += a.to_bytes(3, "big") + b"\0\0" + k.to_bytes(2, "big") + part[:1]
            else:
                out += a.to_bytes(3, "big") + k.to_bytes(2, "big") + part
            a += k
    return bytes(out + b"EOF")


if __name__ == "__main__":
    src = open(sys.argv[1], "rb").read()
    dst = sys.argv[2]
    os.makedirs(dst, exist_ok=True)
    new, view, labels = build(src)
    open(f"{dst}/sr388.sfc", "wb").write(new)
    open(f"{dst}/sr388.ips", "wb").write(ips(src, new))
    Image.fromarray(view.astype(np.uint8)).save(f"{dst}/room.png")
    open(f"{dst}/labels.txt", "w").write("".join(f"{v:04X} {k}\n" for k, v in sorted(labels.items(), key=lambda t: t[1])))
