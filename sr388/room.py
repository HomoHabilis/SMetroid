"""The rooms: collision, doors, items and enemies, in blocks of 16 pixels."""
import dataclasses as D

import numpy as np

AIR, SLOPE, SOLID, DOOR, GRAPPLE, BOMB = 0, 1, 8, 9, 14, 15
UP, DOWN = 0x12, 0x52              # 45 degree floor rising to the right / falling to the right
G1, G2, G3, G4 = 0x16, 0x17, 0x57, 0x56  # gentle floor: rising over two blocks, then falling
HOLD = 0x7E                        # marks a block of air as a handhold
FULL = 0x13                        # full block next to a slope: a plain solid one there stops Samus
PAD_END, PAD, PAD_END_LOW, PAD_LOW = 8, 9, 10, 11     # our own shapes: a plate, raised and half way down, see build.py
FLIP = 0x80                        # the same on the ceiling
ENERGY, MISSILE, SPIDER, ECHO, GRAPPLE_BEAM = 0xEED7, 0xEEDB, 0xEF03, 0xEF0F, 0xEF17
CHARGE = 0xEEFB
BOMBS, ICE_BEAM, HIJUMP, FLASH, VARIA, GRIP = 0xEEE7, 0xEEEF, 0xEEF3, 0xEEF7, 0xEF07, 0xEF1B


@D.dataclass
class Room:
    name: str
    look: str                      # which pictures of art.LOOKS it uses
    w: int                         # size in screens
    h: int
    music: tuple                   # sample set, track
    map: tuple                     # place on the map
    items: list                    # x, y, item
    enemies: list                  # kind, x, y (centre), parameters
    doors: list                    # room it leads to, side ("left" or "right"), screen y, screen x and y it leads to
    lava: int | None = None        # height of the surface in pixels
    scroll: tuple = (0x81, 0x41)   # speed of the background
    still: bool = False            # the camera does not move
    slippery: bool = False         # Samus slides, see asm/slide.s
    hatch: tuple = (0, 6)          # metal rooms: block of the hatch's upper left corner
    lamps: tuple = ()              # small lights on metal: x, y in pixels, half width
    fx: str = ""                   # "rain" or "water"; the height of the water is in lava
    still_back: bool = False       # the background does not waver under water: that costs 10 of the 262 lines of a frame
    front: int = 0                 # from this row on the rock hides enemies that are behind it
    station: tuple = ()            # block of a save station, in the row of the floor
    locks: tuple = ()              # red hatches: "left" or "right" (where it faces), block of its upper end
    plate: tuple = ()              # a plate that holds the hatch open: block x and row, three wide. See asm/echo.s

    def __post_init__(self):
        self.W, self.H = self.w * 16, self.h * 16
        self.t = np.full((self.H, self.W), SOLID, np.uint8)
        self.b = np.zeros((self.H, self.W), np.uint8)
        self.anchors, self.columns, self.capitals = [], [], []      # see ruins.py
        self.stumps, self.statues, self.drums, self.roots, self.ferns = [], [], [], [], []
        self.decor, self.bars, self.frozen, self.loose = [], [], [], []     # see decor.py; the last three x0, y0, x1, y1 in blocks
        self.gates = []                 # sealed doors into the greater part of an area: x, y of the upper left block, sign (decor.gate)
        self.unseen = {}                # x, y: block type and shape of what stands in the way without being drawn, such as the ship's hull
        self.holds = []                 # x, y of handholds
        self.care = []                  # x0, y0, x1, y1 in pixels: here the picture matters most
        self.hung = []                  # chains to the ceiling: x in pixels, row

    def air(self, x0, y0, x1, y1):
        self.t[y0:y1, x0:x1] = AIR
        self.b[y0:y1, x0:x1] = 0

    def solid(self, x0, y0, x1, y1):
        self.t[y0:y1, x0:x1] = SOLID
        self.b[y0:y1, x0:x1] = 0

    def slope(self, x, y, *kinds):
        for i, k in enumerate(kinds):
            self.t[y, x + i], self.b[y, x + i] = SLOPE, k

    def hill(self, x, y, way, n):
        """A straight slope of n blocks down from x, y: way 1 falls to the right, -1 to the left."""
        for i in range(n):
            a = x + i * way
            self.slope(a, y + i, DOWN if way > 0 else UP)
            self.slope(a, y + i + 1, FULL)

    def bomb(self, x0, y0, x1, y1):
        """Loose rock: a bomb clears it for good."""
        self.t[y0:y1, x0:x1], self.b[y0:y1, x0:x1] = BOMB, 4
        self.loose.append((x0, y0, x1, y1))

    def hold(self, *places):
        """Something to hang from but not to stand on: it carries only the hand."""
        for x, y in places:
            self.t[y, x], self.b[y, x] = AIR, HOLD
            self.holds.append((x, y))

    def grate(self, x0, y0, x1, y1):
        self.solid(x0, y0, x1, y1)
        self.bars.append((x0, y0, x1, y1))

    def mound(self, x, y):
        """A little hill, one block high, with an item on top. x: its middle, y: the row it takes."""
        self.slope(x - 1, y, UP, FULL, DOWN)

    def anchor(self, x, y):
        """A block for the grapple beam."""
        self.anchors.append((x, y))
        self.t[y, x], self.b[y, x] = GRAPPLE, 0

    def column(self, x, top, foot):
        """A column behind Samus with a capital, three blocks wide, to stand on. x: its middle, foot: the floor's row."""
        self.solid(x - 1, top, x + 2, top + 1)
        self.capitals.append((x + .5, top, foot))
        self.columns.append((x + .5, top + 1, foot))

    def open_doors(self):
        """Doorways are the four blocks in the middle of a screen's edge."""
        for x in range(self.W):                         # an open sky ends at the edge all the same, or Samus climbs out of the room
            if self.t[0, x] != SOLID:
                self.unseen[x, 0] = SOLID, 0
        for y, x in zip(*np.nonzero(self.t == SLOPE)):  # where a slope ends at the top, a plain block would be a step nobody sees
            n = {UP: 1, G2: 1, DOWN: -1, G3: -1}.get(int(self.b[y, x]), 0)
            if n and 0 < x + n < self.W - 1 and self.t[y, x + n] == SOLID and self.t[y - 1, x + n] != SOLID:
                self.unseen[int(x) + n, int(y)] = SLOPE, FULL
        for _, x, y in self.locks:                      # the lower blocks of a hatch point to the upper one, or Samus walks through them
            for i in (1, 2, 3):
                self.unseen[x, y + i] = AIR, 0x100 - i
        for i, (_, side, y, *_) in enumerate(self.doors):
            x = 0 if side == "left" else self.W - 1
            self.t[y * 16 + 6:y * 16 + 10, x], self.b[y * 16 + 6:y * 16 + 10, x] = DOOR, i

    def mask(self):
        """Pixels that are solid."""
        m = np.zeros((self.H * 16, self.W * 16), bool)
        for y in range(self.H):
            for x in range(self.W):
                if self.t[y, x] == SOLID and not any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in self.bars):
                    m[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = True
                elif self.t[y, x] == GRAPPLE:
                    m[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = True
                elif self.t[y, x] == SLOPE:
                    m[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = heights(self.b[y, x])
        return m


# height of the plate over the 16 columns of a block
PADS = {PAD_END: [0, 0, 2, 4] + [6] * 12, PAD: [6] * 16, PAD_END_LOW: [0, 0, 1, 2] + [3] * 12, PAD_LOW: [3] * 16}


def heights(bts):
    """Rows of a slope block that are solid, as a 16x16 mask."""
    k = bts & 0x1F
    x = np.arange(16)
    top = {0x12: 16 - x, 0x16: 16 - x // 2, 0x17: 8 - x // 2, 0x13: x * 0, **{n: 16 - np.array(PADS[n]) for n in PADS}}[k]
    m = np.arange(16)[:, None] >= top[None, :]
    if bts & 0x40:
        m = m[:, ::-1]
    if bts & 0x80:
        m = m[::-1]
    return m


def ice_cave():
    r = Room("ice", "ice", 3, 2, (0x1B, 6), (17, 10),
             items=[(43, 9, ENERGY), (36, 27, MISSILE)],
             enemies=[("icicle", x, y + 1) for x, y in ((11.5, 3), (17, 3), (22.5, 3), (37, 3), (24.5, 14), (35, 14), (39, 14))],
             doors=[("lava", "right", 1, 0, 1), ("den", "right", 0, 0, 0), ("chute", "left", 1, 1, 2)], slippery=True)
    r.air(2, 3, 46, 29)
    r.air(0, 22, 2, 26)             # from the chute
    r.solid(0, 26, 3, 29)
    r.slope(3, 26, DOWN)
    r.slope(3, 27, FULL, DOWN)
    r.slope(3, 28, FULL, FULL, DOWN)
    # the way up: ledges eight blocks apart, one more than a jump reaches
    r.solid(13, 21, 21, 23)
    r.solid(2, 13, 10, 15)
    r.solid(15, 10, 27, 13)
    r.solid(33, 11, 46, 13)
    r.solid(30, 21, 33, 29)         # a wall splits the ground floor
    # ceiling and floor are not flat
    r.slope(2, 3, FLIP | G3, FLIP | G4)
    r.slope(17, 3, FLIP | G1, FLIP | G2, FLIP | G3, FLIP | G4)
    r.slope(37, 3, FLIP | G1, FLIP | G2, FLIP | G3, FLIP | G4)
    r.slope(44, 3, FLIP | G1, FLIP | G2)
    r.slope(9, 28, G1, G2, FULL, FULL, G3, G4)
    r.slope(23, 28, G1, G2, G3, G4)
    r.slope(29, 28, UP)
    r.slope(33, 28, DOWN)
    r.gates.append((0, 9, "bolt"))
    r.mound(43, 10)
    r.mound(36, 28)
    # past the energy tank to the flyer's den
    r.solid(44, 10, 48, 13)
    r.air(46, 6, 48, 10)
    # up to the doorway
    r.slope(39, 28, UP)
    r.slope(40, 27, UP)
    r.slope(41, 26, UP)
    r.slope(40, 28, FULL)
    r.slope(41, 27, FULL)
    r.solid(41, 28, 46, 29)
    r.solid(42, 26, 48, 29)
    r.slope(42, 26, FULL)
    r.air(46, 22, 48, 26)
    r.open_doors()
    return r


def lava_cave():
    """A loop: over the islands to the Spider Ball, up the shaft behind it, back along the rock that
    hangs over the lava, up its column and along the ceiling to the energy tank above the entrance."""
    # each plant is followed by its fireball; parameters: looks left, frames before the first shot
    fire = ("fire", 4, 2)
    r = Room("lava", "lava", 3, 2, (0x15, 5), (21, 10),
             items=[(4, 7, ENERGY), (40, 24, SPIDER), (42, 8, MISSILE)],
             enemies=[("plant", 37, 15.5, 1, 0), fire, ("plant", 21, 26, 1, 60), fire, ("plant", 26, 26, 0, 100), fire],
             doors=[("ice", "left", 1, 2, 1), ("ruins", "right", 0, 0, 1)], lava=456, scroll=(0x81, 0x11))
    r.air(2, 3, 46, 31)
    r.solid(2, 26, 10, 31)           # inside the doorway
    r.air(0, 22, 2, 26)
    # islands in the lava
    for x0, x1 in ((13, 17), (30, 34)):
        r.solid(x0, 27, x1, 31)
        r.slope(x0 - 1, 27, UP, FULL)
        r.slope(x1 - 1, 27, FULL, DOWN)
        r.solid(x0 - 1, 28, x1 + 1, 31)
    r.solid(22, 25, 25, 31)
    for x0, x1 in ((11, 12), (19, 21), (26, 28), (35, 37)):    # low stones, so that a short jump is not a bath in the lava
        r.solid(x0, 28, x1, 31)
    # the right bank: the Spider Ball lies in a chamber, and only a ball fits through the way out
    r.solid(38, 26, 46, 31)
    r.mound(40, 25)
    r.solid(38, 10, 44, 21)
    r.solid(43, 21, 44, 25)
    # up the shaft and out on the left
    r.mound(42, 9)
    r.solid(42, 3, 46, 6)            # a ball that rolls on is led over the missiles
    # a rock hangs over the lava, and a column closes the way along its top
    r.solid(18, 12, 32, 15)
    r.slope(17, 12, UP, FULL)
    r.solid(17, 13, 32, 14)
    r.slope(17, 14, FLIP | UP)
    r.slope(31, 14, FLIP | DOWN)
    r.solid(23, 3, 26, 12)
    # the energy tank stands on a shelf above the entrance, too far to jump
    r.solid(2, 9, 7, 12)
    r.mound(4, 8)
    r.slope(2, 3, FLIP | DOWN)
    r.gates.append((46, 22, "flame"))
    r.air(46, 6, 48, 10)             # past the missiles to the ruins
    r.open_doors()
    return r


def den():
    """The one-eyed flyer's chamber, one screen. The hatch on the left is drawn by build.py."""
    ball = ("orb", 8, 4)
    r = Room("den", "metal", 1, 1, (0x2A, 5), (20, 10), items=[],
             enemies=[("watcher", 8, 4.5), ball, ball, ball],
             doors=[("ice", "left", 0, 2, 0)], still=True, lamps=((136, 152, 3), (192, 136, 9)))
    r.air(3, 3, 14, 13)
    r.air(0, 6, 3, 10)
    r.solid(2, 10, 4, 13)
    r.slope(4, 10, DOWN)
    r.slope(4, 11, FULL, DOWN)
    r.slope(4, 12, FULL, FULL, DOWN)
    r.solid(8, 9, 9, 10)
    r.solid(11, 8, 13, 9)
    r.open_doors()
    return r


def ruins():
    """A temple on a steep bank. Down the great stairs to the Grapple Beam; back up over the capitals, or from lamp to
    lamp; and from the last lamp, once round and let go on the way up, to the slab that hangs on its own.
    The Spider Ball has its own way: up the wall over the entrance."""
    r = Room("ruins", "ruins", 3, 3, (0x12, 5), (24, 9),
             items=[(43, 42, GRAPPLE_BEAM), (28, 6, ENERGY), (5, 43, MISSILE), (4, 9, MISSILE)],
             enemies=[("crab", 19, 35), ("crab", 33, 44), ("crab", 41, 23), ("beetle", 6, 10), ("beetle", 28, 44), ("beetle", 38, 44), ("beetle", 36, 23),
                      ("beetle", 10, 44), ("moth", 18, 14, 0, 3), ("moth", 19, 10, 90, 2), ("moth", 38, 17, 30, 2), ("moth", 39, 13, 140, 3),
                      ("moth", 28, 11, 60, 2), ("moth", 43, 40, 200, 2), ("moth", 6, 7, 10, 2)],
             doors=[("lava", "left", 1, 2, 0)], scroll=(0x81, 0x11))
    r.air(2, 3, 46, 44)
    r.solid(2, 26, 11, 44)
    r.air(0, 22, 2, 26)
    for i in range(5):               # the stairs
        r.solid(11 + 3 * i, 29 + 3 * i, 14 + 3 * i, 44)
    r.air(3, 38, 15, 44)             # a cellar below them, for a ball
    r.air(15, 43, 23, 44)
    r.air(23, 42, 26, 44)
    r.solid(42, 43, 45, 44)          # the altar
    # capitals lead up to the balcony on the right
    for x, top in ((39, 40), (35, 36), (32, 32), (29, 28)):
        r.column(x, top, 44)
    r.solid(34, 23, 46, 26)
    r.columns.append((41, 26, 44))
    # the lamps
    r.anchor(18, 12)
    r.anchor(28, 9)
    r.anchor(38, 15)
    r.solid(25, 7, 31, 9)            # the hanging slab
    r.hung += [(25 * 16 + 7, 7), (31 * 16 - 7, 7)]
    for x0, y0, x1, y1 in ((2, 3, 7, 4), (12, 3, 14, 4), (19, 3, 22, 4), (30, 3, 33, 4), (42, 3, 46, 4), (44, 4, 46, 5),    # fallen and loose stones
                           (9, 25, 11, 26), (43, 22, 46, 23), (44, 21, 46, 22), (2, 12, 4, 13), (45, 26, 46, 28), (44, 26, 45, 27)):
        r.solid(x0, y0, x1, y1)
    r.solid(2, 10, 9, 12)
    r.gates.append((46, 40, "wheel"))
    # what stands behind it all: x in blocks, the row of the ground
    r.columns += [(5.5, 12, 26)]
    r.stumps += [(12.5, 15, 29), (18.5, 23, 35), (24.5, 34, 41), (43, 13, 22)]
    r.statues += [(37, 23), (9, 44), (15.5, 32)]
    r.drums += [(27.5, 44), (22, 38)]
    r.roots += [(152, 48, 118), (248, 48, 70), (416, 144, 70), (560, 48, 118), (696, 64, 70), (56, 192, 70), (640, 416, 70), (184, 608, 60), (104, 608, 60)]
    r.ferns += [(2.5, 26, 22), (8.5, 26, 15), (13.5, 29, 15), (17, 32, 15), (20, 35, 15), (25.5, 41, 15), (26.5, 44, 22), (31, 44, 15), (34.5, 44, 22),
                (38, 44, 15), (45, 44, 22), (35, 23, 15), (39.5, 23, 22), (3.5, 10, 15), (8, 10, 15), (30, 7, 15), (4, 44, 15), (13, 44, 22)]
    r.care += [(int(x * 16) - 24, y * 16 - h, int(x * 16) + 24, y * 16) for group, h in ((r.statues, 96), (r.drums, 32)) for x, y in group]
    r.care += [(x * 16 - 16, y * 16 - 16, x * 16 + 32, y * 16 + 24) for x, y in r.anchors]
    r.care += [(int(x * 16) - 24, y * 16, int(x * 16) + 24, y * 16 + 16) for x, y, _ in r.capitals]
    r.care += [(x - 16, y, x + 16, y + n) for x, y, n in r.roots]
    r.open_doors()
    return r


def trial():
    """Where the Echo Recall is learned. The plate opens the gate only while something stands on it: leave the echo there,
    fetch the energy tank behind the gate, and go on to the ruins; or fall back to the echo at any time."""
    r = Room("trial", "metal", 2, 1, (0x2A, 5), (30, 9), items=[(8, 11, ECHO), (24, 12, ENERGY)], enemies=[],
             doors=[("ruins", "right", 0, 0, 1)], hatch=(16, 9), plate=(3, 12))
    r.air(2, 3, 30, 13)
    r.solid(7, 12, 10, 13)           # the pedestal
    r.solid(16, 3, 18, 9)
    r.air(16, 9, 18, 13)
    r.solid(28, 10, 32, 13)
    r.air(30, 6, 32, 10)
    r.slope(3, 12, PAD_END, PAD, PAD_END | 0x40)
    r.open_doors()
    return r


from opening import OPENING  # noqa: E402  (needs what is above)

ROOMS = [ice_cave, lava_cave, den, ruins, trial] + OPENING
# room, block Samus stands in, what she carries (4: morph ball, 0x200: ledge grip, 0x1000: bombs, and more of everything; 0x800: ten missiles):
# the start of the game, and others that the page (play/) can choose: before the mini boss, before the great boss, and the older rooms
STARTS = [("ship", 27, 24, 4), ("ice", 5, 28, 0x1204), ("ruins", 4, 25, 0x1204), ("trial", 13, 12, 0x1204), ("hub", 37, 41, 0x0804), ("maze", 5, 25, 0x1204)]
