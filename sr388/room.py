"""The ice cave room: collision, items and icicles, in blocks of 16 pixels."""
import numpy as np

W, H = 48, 32                      # 3 x 2 screens
AIR, SLOPE, SOLID = 0, 1, 8
UP, DOWN = 0x12, 0x52              # 45 degree floor rising to the right / falling to the right
G1, G2, G3, G4 = 0x16, 0x17, 0x57, 0x56  # gentle floor: rising over two blocks, then falling
FULL = 0x13                        # full block next to a slope: a plain solid one there stops Samus
FLIP = 0x80                        # the same on the ceiling

ITEMS = [(42, 9, 0xEED7), (44, 27, 0xEEDB)]                 # energy tank, missiles
ICICLES = [(11.5, 3.0), (17.0, 3.0), (22.5, 3.0), (37.0, 3.0), (24.5, 14.0), (35.5, 14.0), (40.0, 14.0)]
START = (5, 28)                    # block Samus stands in
FX, FX_BLEND = 0, 2                # layer 3 effect: none
MUSIC = (0x1B, 6)


def build():
    t = np.full((H, W), SOLID, np.uint8)
    b = np.zeros((H, W), np.uint8)

    def air(x0, y0, x1, y1):
        t[y0:y1, x0:x1] = AIR

    def solid(x0, y0, x1, y1):
        t[y0:y1, x0:x1] = SOLID
        b[y0:y1, x0:x1] = 0

    def slope(x, y, *kinds):
        for i, k in enumerate(kinds):
            t[y, x + i], b[y, x + i] = SLOPE, k

    air(2, 3, 46, 29)
    # the way up: ledges eight blocks apart, one more than a jump reaches
    solid(13, 21, 21, 23)
    solid(2, 13, 10, 15)
    solid(15, 10, 27, 13)
    solid(33, 11, 46, 13)
    # a wall splits the ground floor
    solid(30, 21, 33, 29)
    # ceiling and floor are not flat
    slope(2, 3, FLIP | G3, FLIP | G4)
    slope(17, 3, FLIP | G1, FLIP | G2, FLIP | G3, FLIP | G4)
    slope(37, 3, FLIP | G1, FLIP | G2, FLIP | G3, FLIP | G4)
    slope(44, 3, FLIP | G1, FLIP | G2)
    slope(9, 28, G1, G2)
    slope(11, 28, FULL, FULL)
    slope(13, 28, G3, G4)
    slope(23, 28, G1, G2, G3, G4)
    slope(36, 28, UP)
    slope(37, 28, FULL, FULL, FULL)
    slope(40, 28, DOWN)
    slope(29, 28, UP)
    slope(33, 28, DOWN)
    return t, b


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


def mask(t, b):
    m = np.zeros((H * 16, W * 16), bool)
    for y in range(H):
        for x in range(W):
            if t[y, x] == SOLID:
                m[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = True
            elif t[y, x] == SLOPE:
                m[y * 16:y * 16 + 16, x * 16:x * 16 + 16] = heights(b[y, x])
    return m
