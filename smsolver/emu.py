"""ctypes binding to engine/build/libsmcore.so. One emulator per process."""
import ctypes as C
import os

import numpy as np

B, Y, SELECT, START, UP, DOWN, LEFT, RIGHT, A, X, L, R = (0x8000 >> i for i in range(12))
NAMES = dict(B=B, Y=Y, SELECT=SELECT, START=START, UP=UP, DOWN=DOWN, LEFT=LEFT, RIGHT=RIGHT, A=A, X=X, L=L, R=R)

LIB = os.path.join(os.path.dirname(__file__), "..", "engine", "build", "libsmcore.so")


def rom_path():
    p = os.environ.get("SM_ROM")
    if not p:
        raise SystemExit("Set SM_ROM to the path of your Super Metroid ROM (.sfc)")
    return p


class Emu:
    def __init__(self, rom=None, audio=False):
        self.lib = l = C.CDLL(LIB)
        l.sm_wram.restype = l.sm_rom.restype = l.sm_sram.restype = C.c_void_p
        l.sm_snap_size.restype = l.sm_freeze_size.restype = l.sm_audio.restype = C.c_size_t
        l.sm_audio.argtypes = [C.c_void_p, C.c_size_t]
        l.sm_step.argtypes = [C.c_uint16, C.c_int, C.c_int]
        l.sm_save.argtypes = l.sm_load.argtypes = [C.c_void_p]
        l.sm_freeze.argtypes = l.sm_unfreeze.argtypes = [C.c_void_p, C.c_size_t]
        l.sm_frame.restype = C.c_void_p
        rc = l.sm_init((rom or rom_path()).encode())
        if rc:
            raise RuntimeError(f"core init failed ({rc})")
        l.sm_set_audio(int(audio))
        self.ram = np.ctypeslib.as_array((C.c_uint8 * 0x20000).from_address(l.sm_wram()))
        self.rom = np.ctypeslib.as_array((C.c_uint8 * 0x300000).from_address(l.sm_rom()))
        self.pal = bool(l.sm_is_pal())
        self.snap_size = l.sm_snap_size()

    def step(self, buttons=0, n=1, render=False):
        self.lib.sm_step(buttons, n, int(render))

    def audio(self):
        """Stereo int16 samples made since the last call. Call at least once a second."""
        b = np.empty(1 << 17, np.int16)
        return b[: self.lib.sm_audio(b.ctypes.data, b.size)].reshape(-1, 2).copy()

    def save(self):
        b = np.empty(self.snap_size, np.uint8)
        self.lib.sm_save(b.ctypes.data)
        return b

    def load(self, b):
        self.lib.sm_load(b.ctypes.data)

    def freeze(self):
        b = np.empty(self.lib.sm_freeze_size(), np.uint8)
        if self.lib.sm_freeze(b.ctypes.data, b.size):
            raise RuntimeError("freeze failed")
        return b.tobytes()

    def unfreeze(self, data):
        b = np.frombuffer(data, np.uint8)
        if self.lib.sm_unfreeze(b.ctypes.data, b.size):
            raise RuntimeError("unfreeze failed")

    def u8(self, a):
        return int(self.ram[a & 0x1FFFF])

    def u16(self, a):
        a &= 0x1FFFF
        return int(self.ram[a]) | int(self.ram[a + 1]) << 8

    def s16(self, a):
        v = self.u16(a)
        return v - 0x10000 if v & 0x8000 else v

    def frame(self, buttons=0):
        """Advance one rendered frame and return it as an RGBA array."""
        self.lib.sm_refresh_video()
        self.step(buttons, 1, True)
        w, h = C.c_uint(), C.c_uint()
        p = self.lib.sm_frame(C.byref(w), C.byref(h))
        return np.ctypeslib.as_array((C.c_uint8 * (w.value * h.value * 4)).from_address(p)).reshape(h.value, w.value, 4).copy()
