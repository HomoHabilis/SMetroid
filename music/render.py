"""Hear a song set: play it in the game's own title screen on the emulator and save what comes out as WAV.

  a, emu = record("game.sfc", 120); save("out.wav", a)
"""
import wave

import numpy as np

from smsolver.emu import Emu

RATE = 32040


def record(rom_path, seconds, max_silence=60):
    """Boot the ROM, wait for the first sound and record from there.

    The title sequence is frozen once the music runs, or the game would cut to its demo after about two minutes."""
    e = Emu(rom_path, audio=True)
    bank = bytes(e.rom[0x58000:0x60000])  # bank $8B, where the title code lives
    rts = 0x8000 + bank.index(0x60)
    got, n, started = [], 0, False
    silent = 0
    while n < seconds * RATE:
        e.step(0, 1)
        a = e.audio()
        if not started:
            silent += 1
            if silent > max_silence * 60:
                raise RuntimeError("no sound")
            if not np.abs(a).max(initial=0) > 40:
                continue
            started = True
        e.ram[0x1F51], e.ram[0x1F52] = rts & 255, rts >> 8  # the title's current step, called every frame
        got.append(a)
        n += len(a)
    return np.concatenate(got), e


def save(path, a, rate=RATE):
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(a.astype("<i2").tobytes())
