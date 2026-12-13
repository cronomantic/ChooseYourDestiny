#!/usr/bin/env python3
"""Generates the assets of the zxv_demo example (Python only, no libraries):

  IMAGES/000.png  a sunset over the sea, 256x144, in the 16 standard colors
                  (a PNG: each pixel its own color, no color clash)
  SAMPLES/000.wav a thunderclap: noise that rumbles away (11025 Hz)
  SAMPLES/001.wav a bell: a few partials that ring and fade (22050 Hz)
  AYFX.afb        an AYFX bank with three effects: a laser, an explosion
                  and a coin

Run it from anywhere: it writes next to itself.
"""

import math
import random
import struct
import wave
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent

# The 16 colors of ZX-V's standard palette, as the compiler takes them.
STD = [(0, 0, 0), (0, 0, 215), (215, 0, 0), (215, 0, 215), (0, 215, 0), (0, 215, 215),
       (215, 215, 0), (215, 215, 215), (0, 0, 0), (0, 0, 255), (255, 0, 0), (255, 0, 255),
       (0, 255, 0), (0, 255, 255), (255, 255, 0), (255, 255, 255)]


# ------------------------------------------------------------------ picture

def write_png(path, width, height, rows):
    """An RGB PNG; rows are lists of color indexes into STD."""
    raw = b"".join(b"\0" + b"".join(bytes(STD[c]) for c in row) for row in rows)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def sunset():
    w, h, horizon = 256, 144, 96
    # Bands of sky, from the top: they mix with a 2x2 pattern where they meet.
    sky = [8, 1, 9, 3, 11, 2, 10, 6, 14]
    sun_x, sun_y, sun_r = 128, horizon - 6, 26
    rng = random.Random(7)
    stars = {(rng.randrange(w), rng.randrange(18)) for _ in range(40)}
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            if y < horizon:
                pos = y / horizon * (len(sky) - 1)
                band, frac = int(pos), pos - int(pos)
                dither = ((x & 1) * 2 + (y & 1)) / 4 + 0.125
                c = sky[min(band + (frac > dither), len(sky) - 1)]
                if (x, y) in stars:
                    c = 15
                d = math.hypot(x - sun_x, (y - sun_y) * 1.1)
                if d < sun_r:
                    c = 15 if d < sun_r - 6 else 14
            else:
                # The sea: dark blue, with the sun's reflection in broken lines.
                depth = (y - horizon) / (h - horizon)
                c = 1 if depth > 0.45 else 9
                half = (1 - depth) * 34 + 4
                wave_ = math.sin(x * 0.35 + y * 1.7) > 0.2
                if abs(x - sun_x) < half and wave_ and (y % 3) != 2:
                    c = 14 if depth < 0.3 else 6
            row.append(c)
        rows.append(row)
    return w, h, rows


# ------------------------------------------------------------------ samples

def write_wav(path, rate, samples):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(struct.pack(f"<{len(samples)}h",
                                  *(max(-32767, min(32767, int(v))) for v in samples)))


def thunder():
    rate, n = 11025, int(11025 * 1.6)
    rng = random.Random(1)
    out, low, low2 = [], 0.0, 0.0
    for i in range(n):
        t = i / rate
        low += (rng.uniform(-1, 1) - low) * 0.08         # brown-ish noise
        low2 += (low - low2) * 0.2
        crack = rng.uniform(-1, 1) * math.exp(-t * 30)  # the first crack
        env = math.exp(-t * 2.2) * (1 + 0.5 * math.sin(t * 9))
        out.append((low2 * 3.2 * env + crack * 0.6) * 26000)
    return rate, out


def bell():
    rate, n = 22050, int(22050 * 1.4)
    partials = [(440, 1.0, 2.0), (880, 0.5, 3.0), (1320 * 1.01, 0.3, 4.5),
                (1760 * 0.99, 0.2, 6.0), (2930, 0.12, 9.0)]
    out = []
    for i in range(n):
        t = i / rate
        v = sum(a * math.exp(-t * k) * math.sin(2 * math.pi * f * t) for f, a, k in partials)
        out.append(v * 14000 * min(1, t * 400))
    return rate, out


# --------------------------------------------------------------------- AYFX

def frame(vol, tone=None, noise=None):
    """One AYFX frame: volume (0-15), tone period (or None: off), noise
    period (or None: off). The flags: bit 4 no tone, bit 5 tone follows,
    bit 6 noise follows, bit 7 no noise."""
    b = vol & 15
    data = b""
    if tone is None:
        b |= 0x10
    else:
        b |= 0x20
        data += struct.pack("<H", tone)
    if noise is None:
        b |= 0x80
    else:
        b |= 0x40
        data += bytes([noise & 31])
    return bytes([b]) + data


END = bytes([0xD0, 0x20])       # a noise of 0x20: the end of the effect


def afb(effects):
    """A bank: the number of effects, then for effect n its offset from the
    second byte of the offset itself, then the effects."""
    head = bytearray([len(effects)])
    body = bytearray()
    start = 1 + 2 * len(effects)
    for n, fx in enumerate(effects):
        offset = start + len(body) - (2 + 2 * n)
        head += struct.pack("<H", offset)
        body += fx
    return bytes(head + body)


def laser():
    return b"".join(frame(15 - k // 2, tone=40 + k * 18) for k in range(20)) + END


def explosion():
    return b"".join(frame(max(0, 15 - k * 15 // 28), noise=4 + k // 2) for k in range(28)) + END


def coin():
    return (b"".join(frame(14, tone=120) for _ in range(4))
            + b"".join(frame(14 - k, tone=80) for k in range(12)) + END)


def main():
    (HERE / "IMAGES").mkdir(exist_ok=True)
    (HERE / "SAMPLES").mkdir(exist_ok=True)
    write_png(HERE / "IMAGES" / "000.png", *sunset())
    write_wav(HERE / "SAMPLES" / "000.wav", *thunder())
    write_wav(HERE / "SAMPLES" / "001.wav", *bell())
    (HERE / "AYFX.afb").write_bytes(afb([laser(), explosion(), coin()]))
    print("IMAGES/000.png, SAMPLES/000.wav, SAMPLES/001.wav and AYFX.afb written")


if __name__ == "__main__":
    main()
