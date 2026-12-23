"""The rooms: collision, doors, items and enemies, in blocks of 16 pixels."""
import dataclasses as D

import numpy as np

AIR, SLOPE, SOLID, DOOR = 0, 1, 8, 9
UP, DOWN = 0x12, 0x52              # 45 degree floor rising to the right / falling to the right
G1, G2, G3, G4 = 0x16, 0x17, 0x57, 0x56  # gentle floor: rising over two blocks, then falling
FULL = 0x13                        # full block next to a slope: a plain solid one there stops Samus
FLIP = 0x80                        # the same on the ceiling
ENERGY, MISSILE = 0xEED7, 0xEEDB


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

    def __post_init__(self):
        self.W, self.H = self.w * 16, self.h * 16
        self.t = np.full((self.H, self.W), SOLID, np.uint8)
        self.b = np.zeros((self.H, self.W), np.uint8)

    def air(self, x0, y0, x1, y1):
        self.t[y0:y1, x0:x1] = AIR
        self.b[y0:y1, x0:x1] = 0

    def solid(self, x0, y0, x1, y1):
        self.t[y0:y1, x0:x1] = SOLID
        self.b[y0:y1, x0:x1] = 0

    def slope(self, x, y, *kinds):
        for i, k in enumerate(kinds):
            self.t[y, x + i], self.b[y, x + i] = SLOPE, k

    def open_doors(self):
        """Doorways are the four blocks in the middle of a screen's edge."""
        for i, (_, side, y, *_) in enumerate(self.doors):
            x = 0 if side == "left" else self.W - 1
            self.t[y * 16 + 6:y * 16 + 10, x], self.b[y * 16 + 6:y * 16 + 10, x] = DOOR, i

    def mask(self):
        """Pixels that are solid."""
        m = np.zeros((self.H * 16, self.W * 16), bool)
        for y in range(self.H):
            for x in range(self.W):
                if self.t[y, x] == SOLID:
                    m[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = True
                elif self.t[y, x] == SLOPE:
                    m[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = heights(self.b[y, x])
        return m


def heights(bts):
    """Rows of a slope block that are solid, as a 16x16 mask."""
    k = bts & 0x1F
    x = np.arange(16)
    top = {0x12: 16 - x, 0x16: 16 - x // 2, 0x17: 8 - x // 2, 0x13: x * 0}[k]
    m = np.arange(16)[:, None] >= top[None, :]
    if bts & 0x40:
        m = m[:, ::-1]
    if bts & 0x80:
        m = m[::-1]
    return m


def ice_cave():
    r = Room("ice", "ice", 3, 2, (0x1B, 6), (0, 0),
             items=[(42, 9, ENERGY), (36, 27, MISSILE)],
             enemies=[("icicle", x, y + 1) for x, y in ((11.5, 3), (17, 3), (22.5, 3), (37, 3), (24.5, 14), (35, 14), (39, 14))],
             doors=[("lava", "right", 1, 0, 1)])
    r.air(2, 3, 46, 29)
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
    # each plant is followed by its fireball; parameters: looks left, frames before the first shot
    fire = ("fire", 4, 2)
    r = Room("lava", "lava", 3, 2, (0x15, 5), (4, 0),
             items=[(4, 8, MISSILE), (44, 9, ENERGY)],
             enemies=[("plant", 16.5, 13.5, 1, 0), fire, ("plant", 30.5, 13.5, 0, 60), fire, ("plant", 21.5, 23.5, 1, 100), fire],
             doors=[("ice", "left", 1, 2, 1)], lava=456, scroll=(0x81, 0x11))
    r.air(2, 3, 46, 31)
    r.solid(2, 26, 10, 31)           # inside the doorway
    r.air(0, 22, 2, 26)
    r.solid(2, 9, 8, 12)             # a shelf that only a climber reaches
    # islands in the lava
    r.solid(13, 27, 17, 31)
    r.slope(12, 27, UP)
    r.slope(13, 27, FULL)
    r.slope(16, 27, FULL)
    r.slope(17, 27, DOWN)
    r.solid(12, 28, 18, 31)
    r.solid(22, 22, 25, 31)
    r.solid(30, 27, 34, 31)
    r.slope(29, 27, UP)
    r.slope(30, 27, FULL)
    r.slope(33, 27, FULL)
    r.slope(34, 27, DOWN)
    r.solid(29, 28, 35, 31)
    # a rock hangs in the middle
    r.solid(18, 12, 29, 15)
    r.solid(17, 13, 18, 14)
    r.solid(29, 13, 30, 14)
    r.slope(17, 12, UP)
    r.slope(18, 12, FULL)
    r.slope(28, 12, FULL)
    r.slope(29, 12, DOWN)
    r.slope(17, 14, FLIP | UP)
    r.slope(29, 14, FLIP | DOWN)
    # the right bank: sixteen blocks of sheer wall
    r.solid(38, 26, 46, 31)
    r.solid(42, 10, 46, 31)
    r.slope(2, 3, FLIP | DOWN)
    r.slope(20, 3, FLIP | G1, FLIP | G2, FLIP | FULL, FLIP | FULL, FLIP | G3, FLIP | G4)
    r.slope(45, 3, FLIP | UP)
    r.open_doors()
    return r


ROOMS = [ice_cave, lava_cave]
START = ("ice", 5, 28)              # room, block Samus stands in
