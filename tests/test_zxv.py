"""Tests of the zxv target (ZX-V, a RISC-V machine): the packer
(cydc_zxv.py), its PNG reader and ZX0 decompressor, and the runtime run on the
PC (src/zxv/host).

The end-to-end tests compile a script for zxv and run it with the host build
of the runtime (src/zxv/build/cyd_host.exe, `make host` in src/zxv); they are
skipped if it has not been built. The ZX-V emulator itself is not used here.
"""

import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

REPO = Path(__file__).parent.parent
SRC = REPO / "src" / "cydc" / "cydc"
CYDC = SRC / "cydc.py"
HOST = REPO / "src" / "zxv" / "build" / ("cyd_host.exe" if os.name == "nt" else "cyd_host")
RUNTIME = SRC / "zxv" / "cyd_zxv.zxv"
sys.path.insert(0, str(SRC))

import cydc_zxv  # noqa: E402
from cydc_png import read_png  # noqa: E402
from cydc_zx0d import decompress, decompress_at  # noqa: E402
from pyZX0.compress import compress_data  # noqa: E402


def _png(width, height, rows, palette=None):
    """A minimal PNG: indexed 8-bit if palette, else RGB 8-bit."""
    def chunk(t, body):
        return struct.pack(">I", len(body)) + t + body + struct.pack(">I", zlib.crc32(t + body) & 0xFFFFFFFF)

    ctype = 3 if palette else 2
    raw = bytearray()
    for row in rows:
        raw.append(0)
        for p in row:
            raw += bytes([p]) if palette else bytes(p)
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, ctype, 0, 0, 0))
    if palette:
        out += chunk(b"PLTE", b"".join(bytes(c) for c in palette))
    return out + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b"")


class TestZx0Decompress(unittest.TestCase):
    def test_round_trip(self):
        rnd = random.Random(3)
        for size in (1, 5, 300, 2000):
            for kind in range(3):
                if kind == 0:
                    data = bytes(rnd.randrange(256) for _ in range(size))
                elif kind == 1:
                    data = bytes(rnd.choice((0, 0, 0, 255)) for _ in range(size))
                else:
                    data = (b"hola mundo " * 300)[:size]
                packed, _ = compress_data(bytearray(data), False, False, False, False)
                self.assertEqual(decompress(packed), data)

    def test_two_streams(self):
        a, b = b"\x01\x02\x03" * 50, b"\x00" * 768
        pa, _ = compress_data(bytearray(a), False, False, False, False)
        pb, _ = compress_data(bytearray(b), False, False, False, False)
        out, pos = decompress_at(bytes(pa) + bytes(pb), 0)
        self.assertEqual(out, a)
        self.assertEqual(decompress_at(bytes(pa) + bytes(pb), pos)[0], b)


class TestPng(unittest.TestCase):
    def test_rgb(self):
        rows = [[(255, 0, 0), (0, 0, 215)], [(0, 0, 0), (215, 215, 215)]]
        w, h, px, pal = read_png(_png(2, 2, rows))
        self.assertEqual((w, h, pal), (2, 2, None))
        self.assertEqual(px, rows)

    def test_indexed(self):
        palette = [(0, 0, 0), (10, 20, 30), (255, 255, 0)]
        w, h, px, pal = read_png(_png(3, 1, [[0, 1, 2]], palette))
        self.assertEqual(px, [[0, 1, 2]])
        self.assertEqual(pal, palette)

    def test_standard_colours_need_no_palette(self):
        rows = [[(0, 0, 215), (255, 255, 0)] * 4]
        head, body = cydc_zxv.image_from_png(_png(8, 1, rows), 0)
        self.assertEqual(head[0], cydc_zxv.IMG_NATIVE)
        self.assertEqual(head[6] & cydc_zxv.IMG_F_PALETTE, 0)
        self.assertEqual(body[0], 1 | (14 << 4))        # blue, bright yellow

    def test_own_colours_carry_a_palette(self):
        rows = [[(10, 20, 30), (100, 50, 0)] * 4]
        head, _ = cydc_zxv.image_from_png(_png(8, 1, rows), 0)
        self.assertTrue(head[6] & cydc_zxv.IMG_F_PALETTE)

    def test_too_many_colours(self):
        rows = [[(i * 10, 0, 0) for i in range(17)]]
        with self.assertRaises(cydc_zxv.ZxvError):
            cydc_zxv.image_from_png(_png(17, 1, rows), 0)

    def test_too_big(self):
        rows = [[(0, 0, 0)] * 264]
        with self.assertRaises(cydc_zxv.ZxvError):
            cydc_zxv.image_from_png(_png(264, 1, rows), 0)


class TestPacking(unittest.TestCase):
    def test_csc_mirror(self):
        """A mirrored .csc unpacks to the full picture, as IMG_LOAD rebuilds it."""
        pix = bytearray(32 * 192)
        att = bytearray(32 * 24)
        pix[0] = 0x80       # leftmost pixel of line 0
        att[0] = 0x47
        pp, _ = compress_data(pix, False, False, False, False)
        pa, _ = compress_data(att, False, False, False, False)
        csc = [0, 0, 8, 0x80 | 1] + list(pp) + list(pa)
        head, body = cydc_zxv.image_from_csc(csc, 0)
        self.assertEqual(struct.unpack_from("<HH", head, 2), (8, 1))
        self.assertEqual(body[31], 0x01)                  # mirrored to the right
        self.assertEqual(body[32 * 192 + 31], 0x47)

    def test_meta_layout(self):
        meta = cydc_zxv.make_meta(1, 3, ["ab", "c"], [0] * 2048, [6] * 256, 10, 20, "juego", None)
        self.assertEqual(meta[:4], b"CYD1")
        self.assertEqual(struct.unpack_from("<HBBHHII", meta, 4), (1, 1, 0, 3, 2, 10, 20))
        self.assertEqual(meta[20:25], b"juego")
        self.assertEqual(struct.unpack_from("<HH", meta, 36), (0xFFFF, 5))
        self.assertEqual(meta[64 + 2048 + 256 :], b"\x02ab\x01c")

    def test_banks(self):
        items = [("cyd", b"x" * 100), ("c0", bytes(range(256)) * 4)]
        tail = cydc_zxv.pack_banks(items, 1000, 0x1234, 500)
        self.assertEqual(tail[-16:-8], b"ZXVBANK1")
        index_at, index_len = struct.unpack("<II", tail[-8:])
        index = tail[index_at - 1000 : index_at - 1000 + index_len]
        count, crc, size, _ = struct.unpack_from("<IIII", index)
        self.assertEqual((count, crc, size), (2, 0x1234, 500))
        for i, (name, raw) in enumerate(items):
            e = index[16 + 48 * i : 16 + 48 * (i + 1)]
            self.assertEqual(e[:16].rstrip(b"\0").decode(), name)
            off, stored, real, rcrc = struct.unpack_from("<IIII", e, 20)
            data = tail[off - 1000 : off - 1000 + stored]
            if e[17] == cydc_zxv.BANK_DEFLATE:
                data = zlib.decompress(data, -15)
            self.assertEqual((data, real, rcrc), (raw, len(raw), zlib.crc32(raw) & 0xFFFFFFFF))


def _build(source, wd, *extra):
    src = Path(wd) / "t.cyd"
    src.write_text(source, encoding="utf-8")
    r = subprocess.run([sys.executable, str(CYDC), "zxv", str(src), str(src), wd, "-n", "t", *extra],
                       capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise AssertionError(r.stdout[-2000:] + r.stderr[-2000:])
    return os.path.join(wd, "t.zxv")


def _screen(path):
    """The PPM the host runner writes, as rows of (r, g, b)."""
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n", 3)
    w, h = map(int, parts[1].split())
    px = parts[3]
    return [[tuple(px[(y * w + x) * 3 : (y * w + x) * 3 + 3]) for x in range(w)] for y in range(h)]


@unittest.skipUnless(HOST.is_file() and RUNTIME.is_file(), "host runtime not built (make host in src/zxv)")
class TestHostRuntime(unittest.TestCase):
    def run_host(self, source, keys=None, *extra):
        with tempfile.TemporaryDirectory() as wd:
            zxv = _build(source, wd, *extra)
            out = os.path.join(wd, "s.ppm")
            args = [str(HOST), zxv, out] + ([keys] if keys else [])
            subprocess.run(args, capture_output=True, timeout=120)
            return _screen(out)

    def test_variables_arrays_and_chunks(self):
        """A long adventure: more blocks than the cache has slots, GOSUBs
        across them, and an array whose writes must survive the evictions."""
        parts = ["[[ DIM a(3) = {1,2,3}\nSET 10 TO 0\nLET a(1) = 77\n"]
        n = 100     # ~165 KB of text: 12 blocks, more than the 8 slots
        parts += [f"GOSUB s{i}\n" for i in range(n)]
        parts += [f"GOSUB s{i}\n" for i in range(n - 1, n - 31, -1)]
        parts.append("SET 11 TO a(1)\nCLEAR\n]]")
        parts.append("[[ PRINT @10 ]] [[ PRINT @11 ]][[ WAITKEY : END ]]\n")
        filler = "abcdefghij " * 150
        parts += [f"[[ LABEL s{i} : CLEAR ]]{filler}[[ SET 10 TO @10 + 1 : RETURN ]]\n" for i in range(n)]
        with tempfile.TemporaryDirectory() as wd:
            tok = Path(wd) / "notok.json"
            tok.write_text("[]")
            zxv = _build("".join(parts), wd, "-t", str(tok))
            raw = Path(zxv).read_bytes()
            index_at = struct.unpack("<I", raw[-8:-4])[0]
            names = [raw[index_at + 16 + 48 * k : index_at + 32 + 48 * k].rstrip(bytes(1))
                     for k in range(struct.unpack_from("<I", raw, index_at)[0])]
            self.assertGreater(sum(1 for nm in names if nm.startswith(b"c")), 8)
            out = os.path.join(wd, "s.ppm")
            subprocess.run([str(HOST), zxv, out, "w60000"], capture_output=True, timeout=120)
            flags = Path(out + ".flags").read_bytes()
        self.assertEqual(flags[10], 130)    # every visit counted
        self.assertEqual(flags[11], 77)     # the array kept its write

    def test_ink_colours(self):
        scr = self.run_host("[[ PAPER 0 : CLEAR : INK 2 ]]R[[ INK 4 ]]G[[ WAITKEY ]]")
        colours = {scr[y][x] for y in range(8) for x in range(16)}
        self.assertIn((215, 0, 0), colours)
        self.assertIn((0, 215, 0), colours)

    def test_png_without_clash(self):
        with tempfile.TemporaryDirectory() as wd:
            img = Path(wd) / "IMAGES"
            img.mkdir()
            std = cydc_zxv.STD_RGB
            rows = [[std[(x + y) % 16] for x in range(256)] for y in range(8)]
            (img / "000.png").write_bytes(_png(256, 8, rows))
            zxv = _build("[[ PICTURE 0 : DISPLAY 1 : FILLATTR 0, 0, 32, 1, 0 : AT 0, 5 : WAITKEY ]]",
                         wd, "-img", str(img))
            out = os.path.join(wd, "s.ppm")
            subprocess.run([str(HOST), zxv, out], capture_output=True, timeout=120)
            scr = _screen(out)
        # Each pixel its colour, and FILLATTR leaves the native cells alone.
        for x in range(32):
            self.assertEqual(scr[0][x], std[x % 16])


if __name__ == "__main__":
    unittest.main()
