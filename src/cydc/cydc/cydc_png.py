# ==============================================================================
# Choose Your Destiny
#
# Copyright (c) 2026 Sergio Chico (Cronomantic)
#
# Same license as the rest of CYD (see LICENSE).
# ==============================================================================
"""A small PNG reader in pure Python (zlib only), for the pictures of the zxv
target: no Pillow or any other package needed to compile.

Reads non-interlaced PNGs of every colour type and bit depth up to 8 bits per
channel (16-bit channels are reduced to 8). Returns the size and, per pixel,
either a palette index (indexed images) or an (r, g, b) tuple.
"""

import struct
import zlib


class PngError(Exception):
    pass


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def read_png(data):
    """(width, height, pixels, palette): pixels is a list of rows; each pixel is
    a palette index when palette is not None, else an (r, g, b) tuple. Fully
    transparent pixels come as None."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise PngError("not a PNG file")
    pos = 8
    idat = bytearray()
    ihdr = None
    plte = None
    trns = None
    while pos < len(data):
        if pos + 8 > len(data):
            raise PngError("truncated PNG")
        length, ctype = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif ctype == b"PLTE":
            plte = [tuple(body[i : i + 3]) for i in range(0, len(body), 3)]
        elif ctype == b"tRNS":
            trns = body
        elif ctype == b"IDAT":
            idat += body
        elif ctype == b"IEND":
            break
    if ihdr is None:
        raise PngError("PNG without IHDR")
    width, height, depth, ctype, _comp, _filt, interlace = ihdr
    if interlace:
        raise PngError("interlaced PNGs are not supported")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None:
        raise PngError(f"unknown PNG colour type {ctype}")
    if ctype == 3 and plte is None:
        raise PngError("indexed PNG without palette")
    raw = zlib.decompress(bytes(idat))
    bpp_bits = channels * depth
    stride = (width * bpp_bits + 7) // 8
    bpp = max(1, bpp_bits // 8)
    rows = []
    prev = bytearray(stride)
    p = 0
    for _y in range(height):
        f = raw[p]
        line = bytearray(raw[p + 1 : p + 1 + stride])
        p += 1 + stride
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1:
                line[i] = (line[i] + a) & 0xFF
            elif f == 2:
                line[i] = (line[i] + b) & 0xFF
            elif f == 3:
                line[i] = (line[i] + ((a + b) >> 1)) & 0xFF
            elif f == 4:
                line[i] = (line[i] + _paeth(a, b, c)) & 0xFF
            elif f != 0:
                raise PngError(f"bad PNG filter {f}")
        rows.append(line)
        prev = line

    def samples(line):
        if depth == 8:
            return list(line)
        if depth == 16:
            return [line[i] for i in range(0, len(line), 2)]
        out = []
        per = 8 // depth
        mask = (1 << depth) - 1
        for byte in line:
            for k in range(per):
                out.append((byte >> (8 - depth * (k + 1))) & mask)
        return out

    pixels = []
    for line in rows:
        s = samples(line)
        row = []
        for x in range(width):
            v = s[x * channels : (x + 1) * channels]
            if ctype == 3:
                idx = v[0]
                if trns is not None and idx < len(trns) and trns[idx] == 0:
                    row.append(None)
                else:
                    row.append(idx)
                continue
            if depth < 8:
                v = [c * 255 // ((1 << depth) - 1) for c in v]
            if ctype == 0:
                row.append((v[0], v[0], v[0]))
            elif ctype == 4:
                row.append(None if v[1] == 0 else (v[0], v[0], v[0]))
            elif ctype == 2:
                row.append(tuple(v))
            else:
                row.append(None if v[3] == 0 else tuple(v[:3]))
        pixels.append(row)
    return width, height, pixels, (plte if ctype == 3 else None)
