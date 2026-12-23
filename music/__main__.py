"""Put song sets into a Super Metroid (Japan/USA, 3 MB, no header) ROM.

  python -m music game.sfc out.sfc 4=arrival.nspc 14=miniboss.nspc [--ips out.ips]

The numbers are song sets (1-24); the game's room data stores them times three.
"""
import argparse

from .nspc import insert, ips

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("rom")
p.add_argument("out")
p.add_argument("sets", nargs="+", metavar="N=FILE")
p.add_argument("--ips", help="also write an IPS patch here")
a = p.parse_args()
rom = open(a.rom, "rb").read()
new = insert(rom, {int(n): open(f, "rb").read() for n, f in (s.split("=", 1) for s in a.sets)})
open(a.out, "wb").write(new)
if a.ips:
    open(a.ips, "wb").write(ips(rom, new))
