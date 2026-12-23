"""Replay a run from power-on on an unmodified libretro core and compare it with what the solver saw.

python3 -m smsolver.verify run.npz --core .../snes9x_libretro.so     (the core inside the stable-retro wheel will do)
"""
import argparse
import ctypes as C
import time

import numpy as np

from .emu import rom_path

ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
SAMPLE = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
STATE = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


class GameInfo(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t), ("meta", C.c_char_p)]


class Core:
    """The smallest frontend that can run a libretro core with one joypad."""

    def __init__(self, path, rom):
        self.lib, self.buttons, self.picture = C.CDLL(path), 0, None
        self.want_video = False
        self.keep = [ENV(self._env), VIDEO(self._video), SAMPLE(lambda l, r: None), BATCH(lambda d, n: n),
                     POLL(lambda: None), STATE(self._input)]
        for name, cb in zip(("environment", "video_refresh", "audio_sample", "audio_sample_batch", "input_poll", "input_state"), self.keep):
            getattr(self.lib, "retro_set_" + name)(cb)
        self.lib.retro_init()
        self.data = open(rom, "rb").read()
        info = GameInfo(rom.encode(), C.cast(C.c_char_p(self.data), C.c_void_p), len(self.data), None)
        if not self.lib.retro_load_game(C.byref(info)):
            raise RuntimeError("the core does not load this ROM")
        self.lib.retro_get_memory_data.restype = C.c_void_p
        self.ram = np.ctypeslib.as_array((C.c_uint8 * 0x20000).from_address(self.lib.retro_get_memory_data(2)))

    def _env(self, cmd, data):
        if cmd & 0xFFFF == 47:  # audio and video enable
            C.cast(data, C.POINTER(C.c_int))[0] = 3 if self.want_video else 2
            return True
        return cmd == 10  # pixel format

    def _video(self, data, w, h, pitch):
        if data and self.want_video:
            rows = np.ctypeslib.as_array((C.c_uint16 * (pitch // 2 * h)).from_address(data)).reshape(h, pitch // 2)
            self.picture = rows[:, :w].copy()

    def _input(self, port, device, index, key):
        # libretro numbers the buttons in the order of the joypad's bits, highest first
        return self.buttons >> (15 - key) & 1 if port == 0 and device & 0xFF == 1 and key < 12 else 0

    def frame(self, buttons):
        self.buttons = int(buttons)
        self.lib.retro_run()

    def u16(self, a):
        return int(self.ram[a]) | int(self.ram[a + 1]) << 8


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run")
    ap.add_argument("--core", required=True)
    ap.add_argument("--after", type=int, default=0, help="frames to go on for without touching a button")
    ap.add_argument("--picture", help="save the last picture here (.npy)")
    a = ap.parse_args()
    run = np.load(a.run)
    core, t0, room = Core(a.core, rom_path()), time.time(), 0
    for i, b in enumerate(run["inputs"]):
        core.frame(b)
        if core.u16(0x998) == 8 and core.u16(0x79B) != room:
            room = core.u16(0x79B)
            print(f"{i:7d} room {room:04X} health {core.u16(0x9C2)} items {core.u16(0x9A4):04X} beams {core.u16(0x9A8):04X}", flush=True)
    want = run["wram"] if "wram" in run else None
    n = len(run["inputs"])
    print(f"{n} frames in {time.time() - t0:.0f} s; bosses", core.ram[0xD828:0xD830].tolist())
    if want is not None:
        differ = np.nonzero(core.ram != want)[0]
        print("same memory" if not len(differ) else f"{len(differ)} bytes differ: {[hex(v) for v in differ[:20]]}")
    for _ in range(a.after):
        core.frame(0)
    if a.picture:
        core.want_video = True
        for _ in range(3):
            core.frame(0)
        np.save(a.picture, core.picture)
    print(f"game state {core.u16(0x998):#x} (0x27: ending)", "in", time.strftime("%H:%M:%S", time.gmtime(n / 50)), "of PAL time")


if __name__ == "__main__":
    main()
