"""Builds the SR388 tribute hack from your own ROM: python3 build.py ROM.sfc OUTDIR

Needs the Japan/USA ROM, numpy, pillow and cc65 (ca65, ld65). Writes sr388.sfc, sr388.ips and a picture of each room.
"""
import hashlib
from functools import partial
import multiprocessing
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

import art
import terrain
import lz
import room

HERE = os.path.dirname(os.path.abspath(__file__))
SHA1 = "da957f0d63d14cb441d215462904c4fa8519c613"
STATION, FIRST_TILESET = 2, 29
SWING_PUSH = 0x10                                       # force of a push on the grapple swing, 5 in the original
FG_PAL, BG_PAL = 4, 5
TILES = 0x280                                           # room for the area's own 8x8 tiles
BLOCKS = 760                                            # 16x16 blocks of one tileset, 768 at most
FG_TILES = {"ice": 370, "lava": 390, "metal": 440, "ruins": 480, "surface": 440, "rain": 460}        # as many as that for the foreground

# name: (bank, address, room for bytes)
SEGMENTS = {
    "HOOK_MOVE": (0x90, 0xA347, 3), "HOOK_NEW": (0x82, 0xEED9, 6), "HOOK_TILESET": (0x82, 0xDF02, 3),
    "BANK82": (0x82, 0xF70F, 0x8F0), "BANK90": (0x90, 0xF63A, 0x9C0), "BANKA2": (0xA2, 0xF498, 0xA80), "BANKA3": (0xA3, 0xF311, 0xCC0), "BANKA4": (0xA4, 0xF6C0, 0x900), "BANKAC": (0xAC, 0xEE00, 0x11C0), "BANKAF": (0xAF, 0xEC00, 0x13C0), "BANKB3": (0xB3, 0xED77, 0x11C0), "BANKEF": (0xEF, 0x8000, 0x8000), "HOOK_DRAW": (0x90, 0xEB3E, 4),
    "HOOK_LETGO": (0x9B, 0xCB92, 3), "BANK9B": (0x9B, 0xCBFB, 0x100),
}
# where data tables go
FREE = {0x83: 0xAD66, 0x84: 0xEFD3, 0x85: 0x9643, 0x89: 0xAEFD, 0x8F: 0xE99A, 0x92: 0xEDF4, 0xA0: 0xF7D3, 0xA1: 0xEBD1, 0xB4: 0xF4B8, 0xB8: 0x8000, **{b: 0x8000 for b in range(0xE0, 0xEF)}}       # bank EF is for code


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

    def far(self, data):
        """Put data in any bank of the extension, return its three byte address."""
        bank = next(b for b in range(0xE0, 0xEF) if self.free[b] + len(data) <= 0x10000)
        return long(bank, self.add(bank, data))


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


def distinct(img):
    """How many 8x8 tiles a picture needs when they may be flipped."""
    return len({min(f(img[y:y + 8, x:x + 8]).tobytes() for _, f in FLIPS)
                for y in range(0, img.shape[0], 8) for x in range(0, img.shape[1], 8)})


def reduce_tiles(img, light, budget, care=None, n=8):
    """Replace tiles of n x n pixels by similar ones (light: red, green and blue of each colour) until at most `budget` different ones are left.
    care: the tiles under this mask are the last to be replaced."""
    h, wd = img.shape
    t = img.reshape(h // n, n, wd // n, n).swapaxes(1, 2).reshape(-1, n * n)
    uniq, index = np.unique(t, axis=0, return_inverse=True)
    if len(uniq) <= budget:
        return img
    index = index.ravel()
    weight = np.bincount(index).astype(np.float32)
    if care is not None:
        dear = care.reshape(h // n, n, wd // n, n).any((1, 3)).ravel()
        np.add.at(weight, index[dear], 12)
    px = light[uniq].reshape(-1, n, n, 3)
    # compare slightly blurred tiles, so that the dither pattern does not count
    b = np.pad(px, ((0, 0), (1, 1), (1, 1), (0, 0)), "edge")
    blur = sum(b[:, y:y + n, x:x + n] for y in range(3) for x in range(3)) / 9
    f = np.concatenate([blur.reshape(len(px), -1), px.reshape(len(px), -1) * .35], 1)
    f = f.astype(np.float32)
    own = (f ** 2).sum(1)
    d = np.maximum(own[:, None] + own[None] - 2 * (f @ f.T), 0)
    owner = np.arange(len(f))
    np.fill_diagonal(d, np.inf)
    # the best partner of each tile is kept, so that a step only looks again where that partner has changed
    price = lambda i: d[i] * np.minimum(weight[i], weight)
    best = np.empty(len(f), int)
    for a in range(0, len(f), 512):
        best[a:a + 512] = (d[a:a + 512] * np.minimum(weight[a:a + 512, None], weight[None])).argmin(1)
    cost = d[np.arange(len(f)), best] * np.minimum(weight, weight[best])
    for _ in range(len(f) - budget):
        i = int(cost.argmin())
        j = int(best[i])
        if weight[i] > weight[j]:
            i, j = j, i
        owner[owner == i] = j
        weight[j] += weight[i]
        d[i] = d[:, i] = cost[i] = np.inf
        for k in np.flatnonzero((best == i) | (best == j)):
            if cost[k] < np.inf:
                row = price(k)
                best[k] = row.argmin()
                cost[k] = row[best[k]]
        row = price(j)
        best[j] = row.argmin()
        cost[j] = row[best[j]]
    out = uniq[owner[index]].reshape(h // n, wd // n, n, n).swapaxes(1, 2).reshape(h, wd)
    return out


def assemble(rom, symbols):
    cfg = "MEMORY {\n" + "".join(
        f"{n}: start=${a:04X}, size=${s:X}, file=\"%O.{n}\";\n" for n, (b, a, s) in SEGMENTS.items()) + "}\nSEGMENTS {\n" + \
        "".join(f"{n}: load={n}, type=ro, optional=yes;\n" for n in SEGMENTS) + "}\n"
    with tempfile.TemporaryDirectory() as tmp:
        open(f"{tmp}/l.cfg", "w").write(cfg)
        open(f"{tmp}/watcher.inc", "w").write(art.watcher_maps())
        open(f"{tmp}/plant.inc", "w").write(art.plant_maps())
        open(f"{tmp}/creatures.inc", "w").write(art.creature_maps())
        open(f"{tmp}/listener.inc", "w").write(art.listener.maps())
        open(f"{tmp}/undertow.inc", "w").write(art.undertow.maps())
        open(f"{tmp}/wild.inc", "w").write(art.creature_maps(art.wild.KINDS))
        objs = []
        for src in ("hang", "spider", "slide", "swing", "echo", "start", "icicle", "plant", "creatures", "wild", "listener", "undertow", "watcher"):
            objs.append(f"{tmp}/{src}.o")
            subprocess.run(["ca65", "-g", "--cpu", "65816", "-I", tmp, "--bin-include-dir", tmp, "-o", objs[-1],
                            *(x for k, v in symbols.items() for x in ("-D", f"{k}={v}")),
                            f"{HERE}/asm/{src}.s"], check=True)
        subprocess.run(["ld65", "-C", f"{tmp}/l.cfg", "-Ln", f"{tmp}/labels", "-o", f"{tmp}/out", *objs], check=True)
        for n, (b, a, s) in SEGMENTS.items():
            code = open(f"{tmp}/out.{n}", "rb").read()
            assert s < 16 or all(x == (0 if b >= 0xE0 else 0xFF) for x in rom.d[pc(b, a):pc(b, a) + len(code)]), n
            rom.put(b, a, code)
        return {l.split()[2].lstrip("."): int(l.split()[1], 16) for l in open(f"{tmp}/labels")}


def draw_look(rooms):
    """All rooms of one look share their tiles and blocks. Returns the tiles, the blocks and the background, and for each
    room its blocks, a picture and the numbers of further blocks."""
    look = rooms[0].look
    draw_fg, fg_pal, draw_bg, bg_pal = art.LOOKS[look]
    bg = draw_bg()
    parts, cares = [], []
    for r in rooms:
        fg = draw_fg(r)
        if look == "metal":                             # further pictures, drawn by blocks that change
            extra = [np.hstack(art.metal.hatch())]
            if r.plate:
                steps = [art.metal.plate(n) for n in range(3)]
                x, y = r.plate[0] * 16, r.plate[1] * 16
                fg[y:y + 32, x:x + 48] = steps[0]
                extra.append(np.hstack(steps))
            fg = np.vstack([fg] + [np.pad(e, ((0, 0), (0, fg.shape[1] - e.shape[1]))) for e in extra])
        care = np.zeros(fg.shape, bool)
        for x0, y0, x1, y1 in r.care:
            care[y0:y1, x0:x1] = True
        if r.name == "listener":                        # loose rock that shuts the way in, in three steps
            stone = art.decor.loose(look)
            steps = np.zeros((64, 96), fg.dtype)
            for n, high in enumerate((16, 32, 64)):
                steps[64 - high:, n * 32:n * 32 + 32] = 1
            steps = np.where(steps > 0, np.tile(stone, (4, 6)), 0)
            fg = np.vstack([fg, np.pad(steps, ((0, 0), (0, fg.shape[1] - steps.shape[1])))])
            care = np.pad(care, ((0, 64), (0, 0)), constant_values=True)
        parts.append(fg)
        cares.append(care)
    wide = max(p.shape[1] for p in parts)
    fg, care = (np.vstack([np.pad(a, ((0, 0), (0, wide - a.shape[1]))) for a in group]) for group in (parts, cares))
    light = fg_pal.astype(np.float32)
    light[0] = -150                                     # outlines matter most
    fg = reduce_tiles(fg, light, BLOCKS, care, 16)
    most = budget = FG_TILES[look]
    while True:
        few = reduce_tiles(fg, light, budget, care)
        if distinct(few) <= most:
            fg = few
            break
        budget += most - distinct(few)
    tiles = Tiles()
    tiles.get(np.zeros((8, 8), np.uint8))

    # foreground: 16x16 blocks, numbered from 0x100
    blocks, table, levels, extras, views = {}, bytearray(), [], [], []
    row = 0
    for r, part in zip(rooms, parts):
        level, more = bytearray(), []
        for y in range(part.shape[0] // 16):
            for x in range(r.W):
                a = fg[(row + y) * 16:(row + y) * 16 + 16, x * 16:x * 16 + 16]
                if not a.any():
                    n = 0xFF
                else:
                    before = 0x2000 if r.front and r.front <= y < r.H else 0        # hides what is behind it
                    k = a.tobytes(), before
                    if k not in blocks:
                        blocks[k] = 0x100 + len(blocks)
                        for q in (0, 8):
                            for c in (0, 8):
                                table += w(tiles.get(a[q:q + 8, c:c + 8]) | FG_PAL << 10 | before)
                    n = blocks[k]
                if y < r.H:
                    level += w(n | r.unseen.get((x, y), (int(r.t[y, x]),))[0] << 12)
                else:
                    more.append(n)
        extras.append(np.array(more, int).reshape(-1, r.W))
        for (x, y), (_, shape) in r.unseen.items():
            r.b[y, x] = shape
        levels.append(w(len(level)) + level + r.b.tobytes())
        views.append(fg[row * 16:(row + r.H) * 16, :r.W * 16])
        row += part.shape[0] // 16
    n_fg = len(tiles.list)
    assert len(blocks) <= 0x300, (look, n_fg, len(blocks))

    # background: 64 x 32 tiles, simplified to fit the space that is left
    budget = TILES - n_fg
    while True:
        small = reduce_tiles(bg, bg_pal.astype(np.float32), budget)
        if distinct(small) <= TILES - n_fg:
            break
        budget -= 8
    maps = [bytearray(), bytearray()]
    for y in range(0, 256, 8):
        for x in range(0, 512, 8):
            maps[x // 256].extend(w(tiles.get(small[y:y + 8, x:x + 8]) | BG_PAL << 10))
    print(f"{look}: {n_fg} foreground tiles, {len(tiles.list) - n_fg} background tiles, {len(blocks)} blocks")
    views = [np.where((v > 0)[..., None], fg_pal[v], np.tile(bg_pal[small], (-(-v.shape[0] // 256), -(-v.shape[1] // 512), 1))[:v.shape[0], :v.shape[1]]) for v in views]
    return b"".join(map(art.to_4bpp, tiles.list)), bytes(table), bytes(maps[0] + maps[1]), levels, views, extras


BANKS = {"watch_init": 0xB3, "orb_init": 0xB3, "crab_init": 0xA2, "beetle_init": 0xA2, "moth_init": 0xA2, "hopper_init": 0xA4, "toad_init": 0xA4, "skimmer_init": 0xA4, "leech_init": 0xA4, "listen_init": 0xAF, "stone_init": 0xAF, "under_init": 0xAC, "clot_init": 0xAC}      # the code of the others is in bank $A3
# kind: picture, colours, health, damage, half width, half height, sound when hurt, properties, header entries for the code
ENEMIES = {
    "icicle": (art.icicle, art.ICE, 10, 15, 5, 14, 0x21, 0x2800, "icicle_init", "icicle_main", 0x802D),
    "plant": (art.plant_sheet, art.PLANT, 40, 15, 12, 11, 0x21, 0x2000, "plant_init", "plant_main", 0x802D),
    "fire": (art.fire, art.FIRE, 20, 20, 6, 5, 0x21, 0x2D00, "fire_init", "fire_main", 0x804C),
    "watcher": (art.watcher_sheet, art.WATCHER, 11000, 20, 20, 22, 0x59, 0x2800, "watch_init", "watch_main", 0x802D, "watch_touch"),
    "orb": (art.orb, art.ORB, 20, 15, 5, 5, 0x21, 0x2D00, "orb_init", "orb_main", "orb_shot"),
    "crab": (partial(art.creature_sheet, "crab"), art.ruins.RUIN, 60, 15, 14, 12, 0x21, 0x2000, "crab_init", "crab_main", 0x802D),
    "beetle": (partial(art.creature_sheet, "beetle"), art.ruins.RUIN, 20, 8, 12, 7, 0x21, 0x2000, "beetle_init", "beetle_main", 0x802D),
    "moth": (partial(art.creature_sheet, "moth"), art.ruins.RUIN, 10, 0, 6, 6, 0x21, 0x2400, "moth_init", "moth_main", 0x804C),
    "hopper": (partial(art.creature_sheet, "hopper"), art.surface.CLIFF, 40, 12, 14, 10, 0x21, 0x2000, "hopper_init", "leap_main", 0x802D),
    "skimmer": (partial(art.creature_sheet, "skimmer"), art.surface.CLIFF, 30, 12, 14, 8, 0x21, 0x2000, "skimmer_init", "skimmer_main", 0x802D),
    "snail": (partial(art.dressed_sheet, "beetle", "surface"), art.surface.CLIFF, 20, 8, 12, 7, 0x21, 0x2000, "beetle_init", "beetle_main", 0x802D),
    "dusk": (partial(art.dressed_sheet, "moth", "surface"), art.surface.CLIFF, 10, 0, 6, 6, 0x21, 0x2400, "moth_init", "moth_main", 0x804C),
    "toad": (partial(art.creature_sheet, "toad"), art.rain.SLATE, 50, 15, 11, 11, 0x21, 0x2000, "toad_init", "leap_main", 0x802D),
    "leech": (partial(art.creature_sheet, "leech"), art.rain.SLATE, 20, 12, 5, 15, 0x21, 0x2000, "leech_init", "leech_main", 0x802D),
    "louse": (partial(art.dressed_sheet, "beetle", "rain"), art.rain.SLATE, 20, 8, 12, 7, 0x21, 0x2000, "beetle_init", "beetle_main", 0x802D),
    "listener": (art.listener.sheet, art.listener.COLOURS, 10800, 20, 34, 25, 0x2D, 0x2800, "listen_init", "listen_main", "listen_shot", "listen_touch"),
    "stone": (art.listener.stone_sheet, art.listener.COLOURS, 100, 10, 12, 13, 0x21, 0x2800, "stone_init", "stone_main", "stone_shot"),
    "undertow": (art.undertow.sheet, art.undertow.COLOURS, 10900, 20, 36, 22, 0x2D, 0x2800, "under_init", "under_main", "under_shot", "under_touch"),
    "clot": (art.undertow.sheet, art.undertow.COLOURS, 20, 12, 5, 5, 0x21, 0x2D00, "clot_init", "clot_main", "clot_shot"),
    "glim": (partial(art.dressed_sheet, "moth", "rain"), art.rain.SLATE, 10, 0, 6, 6, 0x21, 0x2400, "moth_init", "moth_main", 0x804C),
}


BORROW = {"clot": "undertow"}      # it uses another enemy's pictures and colours


def add_enemies(rom, labels):
    ids, known = {}, {}
    common = {0xAF: labels["af_common"], 0xAC: labels["ac_common"]}         # these banks have none of their own
    for bank, a in common.items():
        rom.put(bank, a, bytes(rom.d[pc(0xA2, 0x8000):pc(0xA2, 0x8050)]))
    tough = bytearray(rom.d[pc(0xB4, 0xEC1C):pc(0xB4, 0xEC1C) + 22])
    tough[12] = 1                                       # missiles do half as much to the flyer
    tough = rom.add(0xB4, tough)
    at_end = {0xA2: 0xFFFF & ~31, 0xA3: 0xFFD0, 0xA4: 0xFFFF & ~31, 0xAC: 0xFFFF & ~31, 0xAF: 0xFFFF & ~31, 0xB3: 0xFFFF & ~31}         # colours go behind the code, they have to be in its bank
    rom.free[0xA0] = (rom.free[0xA0] + 63) // 64 * 64
    for kind, (pic, pal, health, damage, wide, high, cry, _, init, main, shot, *touch) in ENEMIES.items():
        sheet = art.sheet_4bpp(pic())
        shelf = next(b for b in (0xB8, 0x85, 0x89) if rom.free[b] + len(sheet) <= 0x10000)      # the loader needs a bank that shows the RAM too
        at = ids[BORROW[kind], "sheet"] if kind in BORROW else long(shelf, rom.add(shelf, sheet))
        ids[kind, "sheet"] = at
        bank = BANKS.get(init, 0xA3)
        colours = art.bgr15(pal)
        if (bank, colours) not in known:
            at_end[bank] -= 32
            rom.put(bank, at_end[bank], colours)
            known[bank, colours] = at_end[bank]
        head = bytearray(64)
        for o, v in {0: len(sheet), 2: known[bank, colours], 4: health, 6: damage, 8: wide, 10: high, 12: bank, 14: cry,
                     0x12: labels[init], 0x14: 1, 0x18: labels[main], 0x1A: 0x800A, 0x1C: 0x804C,
                     0x1E: 0x8041, 0x30: labels[touch[0]] if touch else 0x8023, 0x32: labels.get(shot, shot), 0x3A: 0xF206, 0x3C: tough if kind == "watcher" else 0xEC1C}.items():
            if bank in common and 0x8000 <= v < 0x8050 and o in (0x1A, 0x1C, 0x1E, 0x30, 0x32):
                v += common[bank] - 0x8000
            head[o:o + 2] = w(v)
        head[0x36:0x3A] = at + bytes([5])
        ids[kind] = rom.add(0xA0, head)
    return ids


# red hatches: seen from the room they face left or right
HATCHES, HATCH_BITS = {"left": 0xC88A, "right": 0xC890}, 0x70
SAVES = {"save": 1}                                     # rooms with a save station; 0 is the ship, from STATION on come the STARTS


# tiles of the map screen: which edges they show (left, right, top, bottom; how they are drawn unflipped), with an item's dot or without
MAP_TILES = {(0, 0, 0, 0, 0): 0x1B, (1, 1, 1, 1, 0): 0x20, (1, 0, 1, 1, 0): 0x21, (0, 0, 1, 1, 0): 0x22, (1, 1, 0, 0, 0): 0x23, (1, 1, 1, 0, 0): 0x24,
             (1, 0, 1, 0, 0): 0x25, (0, 0, 1, 0, 0): 0x26, (0, 1, 0, 0, 0): 0x27, (1, 1, 1, 0, 1): 0x6E, (1, 1, 1, 1, 1): 0x6F, (0, 0, 1, 0, 1): 0x76,
             (1, 0, 0, 0, 1): 0x77, (1, 0, 1, 0, 1): 0x8E, (1, 0, 1, 1, 1): 0x8F, (0, 0, 1, 1, 1): 0x5E}


def add_map(rom, rooms):
    """The map screen of the area: one tile for each screen of a room, walls round the room, dots for its items, save stations."""
    grid = np.full((32, 64), 0x0C1F)
    for r in rooms:
        for y in range(r.h):
            for x in range(r.w):
                dot = any(ix // 16 == x and iy // 16 == y for ix, iy, _ in r.items)
                edges = x == 0, x == r.w - 1, y == 0, y == r.h - 1
                found = None
                for want in (dot, 0):
                    for bits, look in ((0, edges), (0x4000, (edges[1], edges[0], *edges[2:])), (0x8000, (*edges[:2], edges[3], edges[2])),
                                       (0xC000, (edges[1], edges[0], edges[3], edges[2]))):
                        if found is None and (key := (*map(int, look), int(want))) in MAP_TILES:
                            found = MAP_TILES[key] | bits
                at = r.map[1] + y + 1, r.map[0] + x         # the map's first row is out of sight
                assert grid[at] == 0x0C1F, f"{r.name} lies over another room on the map"
                grid[at] = 0x0C00 | found
    rom.put(0xB5, 0x9000, np.concatenate([grid[:, :32].ravel(), grid[:, 32:].ravel()]).astype("<u2").tobytes())
    rom.put(0x82, 0x966F, w(*(0x2801 if c == " " else 0x3830 + ord(c) - 65 for c in " SURFACE    ")))
    marks = {0: ("ship", 2, 1), **{n: (k, 0, 0) for k, n in SAVES.items()}}
    place = {r.name: r.map for r in rooms}
    icons = [((place[marks[n][0]][0] + marks[n][1]) * 8, (place[marks[n][0]][1] + marks[n][2] + 1) * 8) if n in marks else (-2, -2) for n in range(8)]
    rom.put(0x82, 0xC853, b"".join(w(*i) for i in icons))
    rom.put(0x82, 0xC873, w(*[-2] * 20))                # elevators
    rom.put(0x82, 0xC83B, w(*[-2] * 8, -1))             # bosses, map station
    rom.put(0x82, 0xC84D, w(-2, -2, -1))


def ship_parts(r):
    """The ship of the original: hull, and twice its lower part."""
    return [(k, int(x * 16), int(y * 16), 0, 0x2400, 0, p, 0) for kind, x, y in (e[:3] for e in r.enemies) if kind == "ship"
            for k, p in ((0xD07F, 0), (0xD0BF, 0), (0xD0BF, 1))]


WALKERS = "crab", "beetle", "snail", "louse", "hopper", "toad", "leech", "skimmer"


def on_ground(r, kind, x, y, *_):
    """Stand a walker on the floor whose row was given. Its parameters: how far it can go to the left and to the right."""
    column, row = x // 16, y // 16
    ends = []
    for step in (-1, 1):
        c = column
        while (kind == "skimmer" or r.t[row, c + step] == room.SOLID) and 0 < c < r.W - 1 and r.t[row - (kind != "skimmer"), c + step] == room.AIR:
            c += step
        ends.append(c)
    wide, high = ENEMIES[kind][4:6]
    if kind == "leech":                                 # it hangs from the ceiling whose row was given
        return kind, x, row * 16 + 14
    if kind == "skimmer":
        return kind, x, y, ends[0] * 16 + 26, ends[1] * 16 - 10
    if kind in ("hopper", "toad"):
        return kind, x, row * 16 - high
    return kind, x, row * 16 - high, ends[0] * 16 + wide, ends[1] * 16 + 16 - wide


def add_hatch(rom, blocks, shutting=(3, 3, 3, 3, 14, 4, 4, 1), opening=(4, 4, 4, 14, 4, 4, 4, 4, 1)):
    """The hatch of the flyer's chamber: two objects of the room (one shuts it, one opens it) that draw 2 x 4 blocks
    in steps. blocks: numbers of the blocks of all steps side by side."""
    def step(n, solid):
        b = blocks[:, n * 2:n * 2 + 2] if n >= 0 else np.full((4, 2), 0xFF)
        kind = 0x8000 if solid else 0
        return rom.add(0x84, w(0x8004, *(int(v) | kind for v in b[:, 0])) + bytes([1, 0]) + w(0x8004, *(int(v) | kind for v in b[:, 1])) + w(0))
    draw = [step(n, True) for n in range(blocks.shape[1] // 2)]
    air = step(-1, False)
    out = []
    for steps, times in ((draw, shutting), (draw[::-1] + [air], opening)):
        steps = rom.add(0x84, b"".join(w(t, d) for t, d in zip(times, steps)) + w(0x86BC))
        out.append(rom.add(0x84, w(rts(rom), steps)))
    return out


def add_plate(rom, blocks):
    """The plate's three steps down: objects that draw 3 x 2 blocks once. The upper ones are slopes until it is down."""
    out = []
    for n in range(3):
        b = blocks[:, n * 3:n * 3 + 3]
        kind = 0x1000 if n < 2 else 0
        draw = rom.add(0x84, w(3, *(int(v) | kind for v in b[0])) + bytes([0, 1]) + w(3, *(int(v) | 0x8000 for v in b[1])) + w(0))
        out.append(rom.add(0x84, w(rts(rom), rom.add(0x84, w(1, draw, 0x86BC)))))
    return out


def rts(rom):
    return rom.add(0x84, b"\x60")


def add_moves(rom):
    """Pictures and arrangement of the arm on a ledge and of the ice slide, see asm/hang.s and slide.s."""
    steps = b""
    for joints, body in zip(art.SLIDE, art.SLIDE_BODY):
        a = art.skier(joints)
        steps += rom.far(art.sheet_4bpp(np.hstack([a[:16], a[16:]]))) + w(0x100, 0x100) + w(*(v & 0xFFFF for v in body)) + b"\0"

    def sprite(x, y, tile, big=0):
        return w(big | x & 0x1FF) + bytes([y & 0xFF]) + w(tile)
    arm = [(-15, -20), (-7, -20), (-15, -12), (-7, -12)]
    arm_maps = w(4) + b"".join(sprite(x, y, 0x2820 + i) for i, (x, y) in enumerate(arm)) \
        + w(4) + b"".join(sprite(-x - 8, y, 0x6820 + i) for i, (x, y) in enumerate(arm))
    leg_maps = w(4) + b"".join(sprite(x, y, 0x2808 + 2 * i, 0x8000) for i, (x, y) in enumerate(art.LEG_PLACES)) \
        + w(4) + b"".join(sprite(-x - 16, y, 0x6808 + 2 * i, 0x8000) for i, (x, y) in enumerate(art.LEG_PLACES))
    chip_maps = b""
    for side in (1, -1):
        for t in range(16):
            chip_maps += w(6)
            for x, y, picture in art.chips(t):
                chip_maps += sprite(x - 4 if side == 1 else -x - 4, y, 0x2020 + picture + (0x4000 if side < 0 else 0))
    # walls, background and flyer under four strengths of the red light
    alarm = b"".join(art.bgr15(art.alarm(p, step)) for step in range(4) for p in (art.METAL, art.metal.BACK, art.WATCHER))
    return {k: rom.add(0x92, v) for k, v in dict(ALARM=alarm, ARM_TILES=art.sheet_4bpp(art.arm()), ARM_MAPS=arm_maps, SLIDE_STEPS=steps, LEG_MAPS=leg_maps, CHIP_MAPS=chip_maps,
                                                 CHIP_TILES=art.sheet_4bpp(art.snow())).items()}


def build(src):
    if hashlib.sha1(src).hexdigest() != SHA1:
        raise SystemExit("This is not the unheadered Japan/USA ROM of Super Metroid.")
    rom = Rom(src)
    rooms = {r.name: r for r in (f() for f in room.ROOMS)}
    common = lz.decompress(src, pc(0xC2, 0xAD7C))       # colours of the common blocks and the status bar stay

    views, data, tilesets = {}, {}, []
    looks = {}
    for r in rooms.values():
        looks.setdefault(r.look, []).append(r)
    with multiprocessing.Pool() as pool:
        drawn = pool.map(draw_look, sorted(looks.values(), key=lambda g: -sum(r.w * r.h for r in g)), 1)
    drawn = {g[0].look: d for g, d in zip(sorted(looks.values(), key=lambda g: -sum(r.w * r.h for r in g)), drawn)}
    for look, group in looks.items():
        gfx, table, bgmap, levels, pictures, extras = drawn[look]
        pal = bytearray(common)
        pal[FG_PAL * 32:FG_PAL * 32 + 32] = art.bgr15(art.LOOKS[look][1])
        pal[BG_PAL * 32:BG_PAL * 32 + 32] = art.bgr15(art.LOOKS[look][3])
        at = {k: rom.far(lz.compress(v)) for k, v in dict(gfx=gfx, table=table, map=bgmap, pal=pal).items()}
        for r, level, views[r.name], r.extra in zip(group, levels, pictures, extras):
            data[r.name] = dict(at, level=rom.far(lz.compress(level)), tileset=FIRST_TILESET + len(tilesets))
        tilesets.append(rom.add(0x8F, at["table"] + at["gfx"] + at["pal"]))
    shut, opened = add_hatch(rom, rooms["den"].extra)
    gate_shut, gate_opened = add_hatch(rom, rooms["trial"].extra[:4, :16])
    rocks_shut, rocks_open = add_hatch(rom, rooms["listener"].extra[:, :6], (5, 5, 1), (5, 5, 5, 1))
    # the Spring Ball becomes the Spider Ball, see asm/spider.s
    text = "SPIDERBALL HOLD AIM"
    rom.put(0x85, 0x8CFF + 2 * 6, w(*(0x28E0 + ord(c) - 65 if c != " " else 0x284E for c in text)))
    # Samus in blue light: her own shades, darker or brighter
    suit = np.frombuffer(src[pc(0x9B, 0x9400):pc(0x9B, 0x9400) + 32], "<u2")
    grey = sum(k * (suit >> s & 31) for k, s in ((.35, 0), (.5, 5), (.15, 10))) / 31
    ghost = [tuple(int(255 * min(1, g * k + c)) for k, c in ((.9, 0), (1.25, .08), (1.3, .26))) for g in grey]
    light_at = rom.far(art.bgr15(np.array(ghost)))
    for n, high in room.PADS.items():                   # unused shapes of slope blocks
        rom.put(0x94, 0x8B2B + 16 * n, bytes(16 - h for h in high))
    # the X-Ray Scope becomes the Echo Recall, see asm/echo.s
    rom.put(0x85, 0x8BD5, w(*(0x28E0 + ord(c) - 65 if c != " " else 0x284E for c in "ECHO RECALL")))
    # the Space Jump becomes the Ledge Grip, see asm/hang.s; nothing else asks for it any more
    rom.put(0x85, 0x8E13, w(*(0x28E0 + ord(c) - 65 if c != " " else 0x284E for c in "LEDGE GRIP")))
    for bank, a in ((0x90, 0x844D), (0x90, 0xA471), (0x91, 0xE7B0), (0x91, 0xE7BF), (0x91, 0xE89C), (0x91, 0xF6BA), (0x91, 0xF71B)):
        assert rom.d[pc(bank, a):pc(bank, a) + 3] == b"\x89\x00\x02"
        rom.put(bank, a + 1, w(0))
    t = rooms["trial"]
    labels = assemble(rom, dict(HOLD=room.HOLD, LIGHT_AT=int.from_bytes(light_at, "little"), TRIAL=list(rooms).index("trial"), GATE_SHUT=gate_shut, GATE_OPEN=gate_opened, GATE_X=t.hatch[0], GATE_Y=t.hatch[1],
                                PLATE_X=t.plate[0], PLATE_Y=t.plate[1], ROOM_W=t.W, **{f"PLATE_{n}": v for n, v in enumerate(add_plate(rom, t.extra[4:]))}, OUR_TILESETS=rom.add(0x8F, w(*tilesets)), START_STATION=STATION, STATIONS=0xC4C5,
                                ROCKS_SHUT=rocks_shut, ROCKS_OPEN=rocks_open, HATCH_SHUT=shut, HATCH_OPEN=opened, ICE_ROOMS=sum(1 << n for n, r in enumerate(rooms.values()) if r.slippery), **add_moves(rom)))
    rom.put(0x9B, 0xC11A, w(SWING_PUSH))
    for a in (0xEBC2, 0xEBD9, 0xEBED):                  # was the drawing of the beam
        rom.put(0x90, a, b"\x22" + long(0xB3, labels["swing_trail"]))
    rom.put(0x90, 0xDDD4, long(0xEF, labels["echo_nothing"]))      # was the X-Ray Scope
    kinds = add_enemies(rom, labels)

    # rooms and doors point at each other: fix the places first
    where, entry = {}, {}
    for r in rooms.values():
        r.door_list = rom.add(0x8F, bytes(2 * len(r.doors) or 2))
        where[r.name] = rom.add(0x8F, bytes(9 + 2 + 2 + 26))
    first_item = 0x50
    hatches = [(r.name, x, y) for r in rooms.values() for _, x, y in r.locks]
    for r in rooms.values():
        for _, x, y in r.locks:
            assert (r.t[y:y + 4, x] == room.AIR).all(), (r.name, "hatch")
    for n, r in enumerate(rooms.values()):
        doors = [rom.add(0x83, w(where[to]) + bytes([0, side == "left", 0x2E if side == "left" else 1, ty * 16 + 6, tx, ty])
                         + w(0x8000, 0)) for to, side, _, tx, ty in r.doors]
        rom.put(0x8F, r.door_list, w(*doors))
        spots = [(k, int(x * 16), int(y * 16), *p) for k, x, y, *p in r.enemies]
        if r.look == "ice":                             # the falling icicles grow out of the drawn ceiling
            rows = iter(terrain.roots(r))
            spots = [(k, *(lambda a: (a[0], a[1] + 21))(next(rows)), *p) if k == "icicle" else (k, x, y, *p) for k, x, y, *p in spots]
        spots = [on_ground(r, *s) if s[0] in WALKERS else s for s in spots]
        spots = [s for s in spots if s[0] != "ship"]
        mobs = [w(*m) for m in ship_parts(r)] + [w(*m) for m in [(kinds[k], x, y, 0, ENEMIES[k][7], 0, *(tuple(p) + (0, 0))[:2]) for k, x, y, *p in spots]]
        enemies = rom.add(0xA1, b"".join(mobs) + b"\xff\xff\x00")
        used = list(dict.fromkeys(k for k, *_ in r.enemies if k != "ship" and k not in BORROW))
        assert sum(len(art.sheet_4bpp(ENEMIES[k][0]())) for k in used) <= 0x2000, "too many pictures of enemies"
        enemy_set = rom.add(0xB4, b"".join(w(kinds[k], i + 1) for i, k in enumerate(used)) + (w(0xD07F, 2, 0xD0BF, 7) if ship_parts(r) else b"") + b"\xff\xff")
        plms = rom.add(0x8F, b"".join(w(p, x | y << 8, first_item + i) for i, (x, y, p) in enumerate(r.items))
                       + b"".join(w(HATCHES[side], x | y << 8, HATCH_BITS + hatches.index((r.name, x, y))) for side, x, y in r.locks)
                       + (w(0xB76F, r.station[0] | r.station[1] << 8, SAVES[r.name]) if r.station else b"") + w(0))
        first_item += len(r.items)
        scrolls = rom.add(0x8F, bytes([1 if r.still else 2]) * (r.w * r.h))
        back = rom.add(0x8F, w(4) + data[r.name]["map"] + w(0x4000) + w(2) + long(0x7E, 0x4000) + w(0x4800, 0x800)
                       + w(2) + long(0x7E, 0x4800) + w(0x4C00, 0x800) + w(0))
        fx = rom.add(0x83, {"": w(0, -1, -1, 0) + bytes([0, 0, 2, 2, 0, 0, 0, 0]),
                            "lava": w(0, r.lava or 0, -1, 0) + bytes([0, 2, 2, 0x1E, 0x0B, 0, 0, 2]),
                            "water": w(0, r.lava or 0, -1, 0) + bytes([0, 6, 2, 0x18, 1 if r.still_back else 3, 0, 0, 0x48]),
                            "rain": w(0, -1, -1, 0) + bytes([0, 0x0A, 2, 0x0E, 0, 0, 0, 0x22])}[r.fx or ("lava" if r.lava else "")])
        head = bytes([n, 0, *r.map, r.w, r.h, 0x70, 0xA0, 0]) + w(r.door_list, 0xE5E6)
        state = data[r.name]["level"] + bytes([data[r.name]["tileset"], *r.music]) + w(fx, enemies, enemy_set) \
            + bytes(r.scroll) + w(scrolls, 0, 0, plms, back, 0x91D5)
        rom.put(0x8F, where[r.name], head + state)
    for n, name, x, y, carries in [(STATION + n, *s) for n, s in enumerate(room.STARTS)] + [(0, *room.STARTS[0])] \
            + [(n, k, rooms[k].station[0] + 1, rooms[k].station[1] - 1, 0) for k, n in SAVES.items()]:
        door = rom.add(0x83, w(where[name]) + bytes([0, 0, 0, 0, x // 16, y // 16]) + w(0x8000, 0))
        rom.put(0x80, 0xC4C5 + 14 * n, w(where[name], door, carries, x // 16 * 256, y // 16 * 256,        # what she carries: see asm/start.s
                                         y % 16 * 16 + 16 - 24, x % 16 * 16 + 8 - 128))
    add_map(rom, rooms.values())
    labels.update({f"room_{k}": v for k, v in where.items()})
    return rom.d, views, labels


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
    new, views, labels = build(src)
    open(f"{dst}/sr388.sfc", "wb").write(new)
    open(f"{dst}/sr388.ips", "wb").write(ips(src, new))
    for name, view in views.items():
        Image.fromarray(view.astype(np.uint8)).save(f"{dst}/{name}.png")
    open(f"{dst}/labels.txt", "w").write("".join(f"{v:04X} {k}\n" for k, v in sorted(labels.items(), key=lambda t: t[1])))
