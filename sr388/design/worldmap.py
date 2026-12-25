"""Draws world.py as an SVG, upright so that it reads on a phone: python3 worldmap.py OUT.svg"""
import re
import sys
from html import escape

import world as w

AT = {"lake": (0, 0), "cliffs": (1, 0), "ship": (2, 0), "chasm": (3, 0), "farbank": (4, 0),
      "lakebed": (0, 1), "shaft": (1, 1), "echoes": (2, 1), "lift": (4, 1),
      "hub": (1, 2), "listener": (2, 2), "falls": (0, 2), "sentinel": (5, 2), "court": (4, 3),
      "lowrain": (1, 3), "undertow": (2, 3), "hall": (3, 3), "inner": (5, 3),
      "drake": (0, 4), "icelake": (1, 5), "icecave": (2, 4), "lavacave": (3, 4), "mirror": (5, 4),
      "glacier": (0, 5), "furnace": (3, 5), "crypt": (5, 5),
      "matron": (0, 6), "warren": (1, 6), "bellows": (2, 6), "lavafloor": (3, 6), "intake": (4, 6), "seal": (5, 6),
      "crystal": (2, 5), "forge": (2, 7), "sluice": (3, 7), "pumps": (4, 7), "descent": (5, 7),
      "slag": (2, 8), "warden": (4, 8), "nest": (5, 8),
      "titan": (2, 9), "leviathan": (3, 9), "turbines": (4, 9), "omega": (5, 9),
      "escape": (3, 10), "queen": (4, 10), "hatchery": (5, 10)}
DX, DY, BW, BH, LEFT, TOP = 236, 158, 154, 96, 40, 110
SHORT = {"missile": "Missiles", "grip": "Grip", "bomb": "Bombs", "spider": "Spider", "grapple": "Grapple", "flash": "Flash", "frost": "Frost",
         "varia": "Varia", "echo": "Echo", "super": "Supers", "ricochet": "Ricochet", "gravity": "Gravity", "icebeam": "Ice Beam",
         "cold": "thaw", "heat": "lava sinks", "water": "drained"}
BOSSES = {f[1] for f in w.FIGHTS}


def mid(p):
    x, y = AT[p]
    return LEFT + x * DX + BW / 2, TOP + y * DY + BH / 2


def pill(x, y, text):
    out, names = [], [SHORT[n] for n in re.findall(r"\w+", text) if n in SHORT]       # (a boss in the way is seen on the map)
    if len(names) > 2 and names[0] == "thaw":
        names = ["3 regulators"]
    elif len(names) > 3:
        names = ["4 powers"]
    for i, n in enumerate(names):
        yy, wide = y + (i - (len(names) - 1) / 2) * 23, 14 + 10.4 * len(n)
        world = n in ("thaw", "lava sinks", "drained", "3 regulators")
        out.append(f'<rect x="{x - wide / 2:.0f}" y="{yy - 11:.0f}" width="{wide:.0f}" height="22" rx="11" fill="{"#f3c94b" if world else "#f4f4f0"}"/>'
                   f'<text x="{x:.0f}" y="{yy + 6:.0f}" class="p">{n}</text>')
    return "".join(out)


def main(path):
    wide, high = LEFT * 2 + 5 * DX + BW, TOP + 10 * DY + BH + 120
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wide} {high}" width="{wide}" height="{high}"><style>'
         'text{font-family:"DejaVu Sans",Arial,sans-serif;text-anchor:middle;fill:#fff}.t{font-size:18px;font-weight:700}'
         '.i{font-size:17px;font-weight:700;fill:#ffe27a}.b{font-size:16px;fill:#ffd0c8;font-weight:700}.p{font-size:16px;fill:#15181d;font-weight:700}'
         '.l{text-anchor:start;font-size:19px}</style><defs><marker id="a" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5" markerHeight="5" orient="auto">'
         f'<path d="M0 0L8 4L0 8z" fill="#c9d1d9"/></marker></defs><rect width="{wide}" height="{high}" fill="#12161c"/>']
    for i, (name, colour) in enumerate(w.AREAS.values()):
        x, y = 40 + i % 4 * 330, 34 + i // 4 * 34
        o.append(f'<rect x="{x}" y="{y - 16}" width="20" height="20" rx="4" fill="{colour}"/><text x="{x + 28}" y="{y + 1}" class="l">{name}</text>')
    pills = []
    for a, b, go, back, _ in w.WAYS:
        (x0, y0), (x1, y1) = mid(a), mid(b)
        arrow = ' marker-end="url(#a)"' if back is None or (a, b) in (("undertow", "icecave"),) else ""
        style = f'fill="none" stroke="#c9d1d9" stroke-width="4"{arrow}'
        if (a, b) == ("leviathan", "lakebed"):              # round the left side
            y, x = y0 + BH / 2 + 28, 20
            o.append(f'<path d="M{x0} {y0}V{y}H{x}V{y1}H{x1}" {style}/>')
            pills.append(pill(x0 - 470, y, go))
        elif (a, b) == ("escape", "ship"):                  # round the right side and over the top
            x, y = wide - 18, TOP - 18
            o.append(f'<path d="M{x0} {y0}V{y0 + BH / 2 + 18}H{x}V{y}H{x1}V{y1 - BH / 2 - 2}" {style} stroke-dasharray="12 8"/>')
        else:
            if arrow:
                k = min(BW / 2 / max(abs(x1 - x0), 1), BH / 2 / max(abs(y1 - y0), 1))
                x1, y1 = x1 - (x1 - x0) * k, y1 - (y1 - y0) * k
            o.append(f'<path d="M{x0} {y0}L{x1:.0f} {y1:.0f}" {style}/>')
            if go:
                (x1, y1) = mid(b)
                pills.append(pill((x0 + x1) / 2, (y0 + y1) / 2, go))
    for p, (area, title, rooms, _) in w.PLACES.items():
        x, y = AT[p]
        x, y = LEFT + x * DX, TOP + y * DY
        found = [w.POWERS[f[0]] for f in w.FINDS if f[1] == p]
        boss = p in BOSSES
        o.append(f'<rect x="{x}" y="{y}" width="{BW}" height="{BH}" rx="10" fill="{w.AREAS[area][1]}" stroke="{"#ff6a55" if boss else "#0b0e12"}" stroke-width="{4 if boss else 2}"/>'
                 + (f'<circle cx="{x + BW - 13}" cy="{y + 13}" r="6" fill="#7fe08a"/>' if p in w.BUILT else ""))
        words, lines = title.split(), [""]
        for word in words:
            if len(lines[-1]) + len(word) > 12 and lines[-1]:
                lines.append("")
            lines[-1] = f"{lines[-1]} {word}".strip()
        rows = [(l, "t") for l in lines] + ([("mini boss" if p in w.MINI else "big boss", "b")] if boss and len(lines) + len(found) < 4 else []) + [(f, "i") for f in found]
        for i, (text, kind) in enumerate(rows):
            o.append(f'<text x="{x + BW / 2}" y="{y + BH / 2 + 6 + (i - (len(rows) - 1) / 2) * 21:.0f}" class="{kind}">{escape(text)}</text>')
    y = high - 62
    o += pills
    o.append(pill(90, y - 6, "bomb") + f'<text x="135" y="{y}" class="l">needed to pass</text>' + pill(390, y - 6, "heat") + f'<text x="455" y="{y}" class="l">passable after a boss changes the world</text>')
    o.append(f'<text x="50" y="{y + 36}" class="l"><tspan fill="#ffe27a" font-weight="700">Yellow name</tspan>: the power found there.  Red frame: boss.  Green dot: built.  Dashed: the final escape.</text></svg>')
    open(path, "w").write("".join(o))


if __name__ == "__main__":
    main(sys.argv[1])
