"""Turn text scores into song-set data for Super Metroid's sound engine (N-SPC), and put it in a ROM.

A song is a dict:
  tempo        engine tempo; beats per minute are about 2.44 x tempo
  volume       master volume 0-255
  echo         (channel mask, left, right, delay 0-2, feedback, filter 0-3)
  instruments  {name: Instrument}
  phrases      {name: [track 1, ... track 8]}, each track a text score, '' if silent
  order        [phrase names]; loop is the index in it to go back to

Track text, separated by spaces (a quarter note is 48 ticks):
  C4/24  note and length     r/24  rest     ^/24  tie (longer than 127 is split for you)
  @name  instrument          v200  volume   p10   pan (0 right .. 20 left)
  k15    key velocity 0-15   q7    how much of the length sounds, 0-7
  f48,20 volume fade: ticks, target         V8,20,40 vibrato: delay, rate, depth    V0 off
  >G3,12,24  slide the note before it to G3: delay, ticks
  ( ... )x3  repeat
"""
import re
from dataclasses import dataclass

NOTES = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
SAMPLES_AT, SAMPLES_END = 0xB516, 0x10000   # sample memory a song set may fill
SONG_AT, SONG_END = 0x5828, 0x6C00          # song data
FIRST = 0x18                                # first instrument / sample number that is not shared
POINTER_TABLE = 0x07E7E1                    # file offset of the song-set pointer table ($8F:E7E1)
SETS = 25


@dataclass
class Instrument:
    brr: bytes
    loop: int          # byte offset of the loop block
    cycle: float       # samples per period of the recorded note, when that note is `base`
    attack: int = 15
    decay: int = 7
    sustain: int = 7
    fade: int = 0      # sustain rate, 0 = hold
    base: int = None   # for unpitched sounds: the note that plays at `rate`
    rate: float = None

    def multiplier(self):
        # with multiplier 1 the engine plays C1 ($80) at pitch $85F/32, where $1000 is 32000 Hz
        if self.rate:  # note `base` plays the sample at `rate` Hz
            return self.rate / 32000 * 4096 / (0x85F / 32 * 2 ** ((self.base - 24) / 12))
        return self.cycle * 32.703 / 32000 * 4096 / (0x85F / 32)


def midi(name):
    m = re.fullmatch(r"([A-G])(#?)(-?\d)", name)
    if not m:
        raise ValueError(f"bad note {name}")
    n = NOTES[m[1]] + bool(m[2]) + 12 * (int(m[3]) + 1)
    if not 24 <= n <= 95:
        raise ValueError(f"note {name} is outside C1..B6")
    return n


def _expand(text):
    while True:
        new = re.sub(r"\(([^()]*)\)x(\d+)", lambda m: " ".join([m[1]] * int(m[2])), text)
        if new == text:
            return text.split()
        text = new


def compile_track(text, ins_no):
    """Returns (bytes without the end mark, length in ticks)."""
    out = bytearray()
    ticks = 0
    last = None
    k, q = 15, 7

    def length(n):
        nonlocal last
        if (n, k, q) != last:
            out.extend([n, q << 4 | k])
            last = (n, k, q)

    def play(code, n, tie=0xC8):
        nonlocal ticks
        if n < 1:
            raise ValueError("length must be 1 or more")
        ticks += n
        while n > 0:
            m = n if n <= 127 else min(96, n - 1)
            length(m)
            out.append(code)
            code = tie
            n -= m

    for t in _expand(text):
        c, a = t[0], t[1:]
        if "/" in t:
            name, n = t.split("/")
            n = int(n)
            if name == "r":
                play(0xC9, n, 0xC9)
            elif name == "^":
                play(0xC8, n)
            else:
                play(0x80 + midi(name) - 24, n)
        elif c == "@":
            out += bytes([0xE0, ins_no[a]])
        elif c == "v":
            out += bytes([0xED, int(a)])
        elif c == "p":
            out += bytes([0xE1, int(a)])
        elif c == "k":
            k = int(a)
        elif c == "q":
            q = int(a)
        elif c == "f":
            out += bytes([0xEE, *map(int, a.split(","))])
        elif c == "V":
            out += bytes([0xE4]) if a == "0" else bytes([0xE3, *map(int, a.split(","))])
        elif c == ">":
            n, d, l = a.split(",")
            out += bytes([0xF9, int(d), int(l), 0x80 + midi(n) - 24])
        else:
            raise ValueError(f"cannot read {t!r}")
    return bytes(out), ticks


def song_blocks(song):
    """[(sound-memory address, bytes)] for a song set whose every track number plays this song."""
    names = [n for n in song["instruments"]]
    no = {n: FIRST + i for i, n in enumerate(names)}
    table = bytearray()
    directory = bytearray()
    samples = bytearray()
    placed = {}
    for i, n in enumerate(names):
        s = song["instruments"][n]
        if s.brr not in placed:
            placed[s.brr] = SAMPLES_AT + len(samples)
            samples += s.brr
        at = placed[s.brr]
        directory += at.to_bytes(2, "little") + (at + s.loop).to_bytes(2, "little")
        mult = round(s.multiplier() * 256)
        table += bytes([no[n], 0x80 | s.decay << 4 | s.attack, s.sustain << 5 | s.fade, 0xB8]) + mult.to_bytes(2, "big")
    if SAMPLES_AT + len(samples) > SAMPLES_END:
        raise ValueError(f"samples take {len(samples)} bytes, {SAMPLES_END - SAMPLES_AT} fit")

    # tracker: 32 track pointers, then the phrase list, phrase tables and tracks
    m, l, r, delay, fb, fir = song["echo"]
    setup = bytes([0xE5, song["volume"], 0xE7, song["tempo"], 0xF5, m, l, r, 0xF7, delay, fb & 255, fir])
    order = song["order"]
    data = bytearray()
    listing = SONG_AT + 16
    phrase_at = listing + 2 * len(order) + 6
    used = list(dict.fromkeys(order))
    tracks_at = phrase_at + 16 * (len(used) + 1)
    pool = {}

    def put(b):
        if b not in pool:
            pool[b] = tracks_at + len(data)
            data.extend(b)
        return pool[b]

    tables = {}
    for name in used + ["*first"]:
        tr = song["phrases"][order[0] if name == "*first" else name]
        ptr = []
        total = None
        for i, text in enumerate(tr):
            if not text:
                ptr.append(0)
                continue
            b, ticks = compile_track(text, no)
            if total is not None and ticks != total:
                raise ValueError(f"phrase {name}: track {i + 1} has {ticks} ticks, others {total}")
            total = ticks
            ptr.append(put((setup if name == "*first" and i == 0 else b"") + b + b"\0"))
        if name == "*first" and not tr[0]:
            raise ValueError("track 1 of the first phrase must not be empty")
        tables[name] = ptr
    index = {n: phrase_at + 16 * i for i, n in enumerate(used + ["*first"])}
    words = [index["*first"] if i == 0 else index[n] for i, n in enumerate(order)]
    # after a loop back to 0 the plain copy of phrase 0 would skip the setup, which is harmless to repeat
    words += [0x00FF, listing + 2 * song["loop"], 0]
    head = [listing] * 8 + words + [p for n in used + ["*first"] for p in tables[n]]
    body = b"".join(w.to_bytes(2, "little") for w in head) + bytes(data)
    if SONG_AT + len(body) > SONG_END:
        raise ValueError(f"song data takes {len(body)} bytes, {SONG_END - SONG_AT} fit")
    a = 0x6C00 + 6 * FIRST
    return [(0x6D00 + 4 * FIRST, bytes(directory)), (SAMPLES_AT, bytes(samples)), (a, bytes(table)), (SONG_AT, body)]


def song_set(song):
    """The data block the game uploads to the sound CPU."""
    out = b"".join(len(b).to_bytes(2, "little") + a.to_bytes(2, "little") + b for a, b in song_blocks(song))
    return out + bytes([0, 0, 0x00, 0x15])


def pc(snes):
    return (snes >> 16 & 0x7F) * 0x8000 + (snes & 0x7FFF)


def insert(rom, sets):
    """sets: {song-set number 1-24: block}. Returns the ROM grown to 4 MB with the blocks in banks $E0 and up."""
    rom = bytearray(rom)
    if len(rom) != 0x300000:
        raise ValueError("expected an unheadered 3 MB ROM")
    rom += b"\xff" * 0x100000
    at = 0x300000
    done = {}
    for n, block in sets.items():
        if not 1 <= n < SETS:
            raise ValueError(f"song set {n} does not exist")
        if block not in done:
            if at + len(block) > len(rom):
                raise ValueError("out of space")
            rom[at:at + len(block)] = block
            done[block] = (0x80 | at >> 15) << 16 | 0x8000 | at & 0x7FFF
            at += len(block)
        t = POINTER_TABLE + 3 * n
        rom[t:t + 3] = done[block].to_bytes(3, "little")
    return bytes(rom)


def ips(old, new):
    """An IPS patch from old to new (new may be longer)."""
    out = bytearray(b"PATCH")
    old = old + b"\xff" * (len(new) - len(old)) if len(new) > len(old) else old
    i, n = 0, len(new)
    diff = [k for k in range(0, n, 4096) if new[k:k + 4096] != old[k:k + 4096]]
    for k in diff:
        a = k
        e = min(n, k + 4096)
        while a < e and new[a] == old[a]:
            a += 1
        while e > a and new[e - 1] == old[e - 1]:
            e -= 1
        if a == 0x454F46:
            a -= 1
        out += a.to_bytes(3, "big") + (e - a).to_bytes(2, "big") + new[a:e]
    if new[-1] == 0xFF and (not diff or diff[-1] + 4096 < n):  # make sure the file grows to full size
        out += (n - 1).to_bytes(3, "big") + (1).to_bytes(2, "big") + b"\xff"
    return bytes(out + b"EOF")
