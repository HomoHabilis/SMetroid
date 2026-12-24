"""Super Metroid's compression format."""


def compress(d):
    d = bytes(d)
    out, lit, last, i = bytearray(), bytearray(), {}, 0

    def emit(cmd, n, arg):
        n -= 1
        if n < 32:
            out.append(cmd << 5 | n)
        else:
            out.extend((0xE0 | cmd << 2 | n >> 8, n & 255))
        out.extend(arg)

    def flush():
        for k in range(0, len(lit), 1024):
            emit(0, len(lit[k:k + 1024]), lit[k:k + 1024])
        lit.clear()

    def note(a, b):
        for k in range(a, b):
            last.setdefault(d[k:k + 4], []).append(k)

    while i < len(d):
        n = 1
        while n < 1024 and i + n < len(d) and d[i + n] == d[i]:
            n += 1
        best = (n - 1, 1, n, d[i:i + 1])
        n = 2
        while n < 1024 and i + n < len(d) and d[i + n] == d[i + n - 2]:
            n += 1
        if i + 1 < len(d):
            best = max(best, (n - 2, 2, n, d[i:i + 2]), key=lambda t: t[0])
        for j in last.get(d[i:i + 4], ())[-40:]:
            n = 4
            while n < 1024 and i + n < len(d) and d[i + n] == d[j + n]:
                n += 1
            best = max(best, (n - 2, 4, n, j.to_bytes(2, "little")), key=lambda t: t[0])
        gain, cmd, n, arg = best
        if gain < 2:
            lit.append(d[i])
            n = 1
        else:
            flush()
            emit(cmd, n, arg)
        note(i, i + n)
        i += n
    flush()
    out.append(0xFF)
    return bytes(out)


def decompress(d, i=0):
    out = bytearray()
    while d[i] != 0xFF:
        c, n = d[i] >> 5, d[i] & 31
        i += 1
        if c == 7:
            c, n = n >> 2, (n & 3) << 8 | d[i]
            i += 1
        n += 1
        if c == 0:
            out += d[i:i + n]
            i += n
        elif c == 1:
            out += d[i:i + 1] * n
            i += 1
        elif c == 2:
            out += (d[i:i + 2] * (n // 2 + 1))[:n]
            i += 2
        elif c == 3:
            out += bytes((d[i] + k) & 255 for k in range(n))
            i += 1
        else:
            if c < 6:
                j = d[i] | d[i + 1] << 8
                i += 2
            else:
                j = len(out) - d[i]
                i += 1
            for k in range(n):
                out.append(out[j + k] ^ (255 if c & 1 else 0))
    return bytes(out)
