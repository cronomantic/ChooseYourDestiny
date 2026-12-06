"""Tests of the zxv target (ZX-V, a RISC-V machine): the packer
(cydc_zxv.py), its PNG reader, and the runtime run on the PC (src/zxv/host),
which also covers its ZX0 decompressor (the engine's .csc pictures).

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

    def picture(self, scr, cyd, json=None):
        """Screen of `cyd` with `scr` as picture 0 (.scr bytes)."""
        with tempfile.TemporaryDirectory() as wd:
            img = Path(wd) / "IMAGES"
            img.mkdir()
            (img / "000.scr").write_bytes(bytes(scr))
            if json:
                (img / "images.json").write_text(json)
            zxv = _build(cyd, wd, "-img", str(img))
            self.assertIn(b"s0" + bytes(1), Path(zxv).read_bytes())   # the .csc as it is
            out = os.path.join(wd, "s.ppm")
            subprocess.run([str(HOST), zxv, out], capture_output=True, timeout=120)
            return _screen(out)

    @staticmethod
    def scr_pixel(scr, x, y):
        third, rest = divmod(y, 64)
        crow, prow = divmod(rest, 8)
        b = scr[third * 2048 + prow * 256 + crow * 32 + x // 8]
        a = scr[6144 + (y // 8) * 32 + x // 8]
        br = 8 if a & 0x40 else 0
        c = (a & 7) | br if b & (0x80 >> (x % 8)) else ((a >> 3) & 7) | br
        return cydc_zxv.STD_RGB[c]

    def test_csc_picture(self):
        """A .scr goes as the engine's .csc and the runtime's ZX0 unpacks it:
        DISPLAY shows it as it is."""
        rnd = random.Random(5)
        scr = bytearray(rnd.randrange(256) for _ in range(6144))
        scr += bytes((rnd.randrange(8) << 3) | rnd.randrange(8) | (rnd.randrange(2) << 6) for _ in range(768))
        screen = self.picture(scr, "[[ PICTURE 0 : DISPLAY 1 : AT 31, 23 : SET 0 TO 1 : WAITKEY ]]")
        for y in range(0, 184, 7):
            for x in range(0, 248, 5):
                self.assertEqual(screen[y][x], self.scr_pixel(scr, x, y), (x, y))

    def test_csc_mirror(self):
        """A forced mirror keeps the left half and rebuilds the right one, as
        IMG_LOAD does."""
        rnd = random.Random(6)
        scr = bytearray(rnd.randrange(256) for _ in range(6144)) + bytes([0x07] * 768)
        json = '[{"id": 0, "num_lines": 192, "force_mirror": true}]'
        screen = self.picture(scr, "[[ PICTURE 0 : DISPLAY 1 : AT 0, 23 : SET 0 TO 1 : WAITKEY ]]", json)
        for y in range(0, 184, 3):
            for x in range(0, 128):
                self.assertEqual(screen[y][x], self.scr_pixel(scr, x, y))
                self.assertEqual(screen[y][255 - x], screen[y][x])

    def test_save_and_load(self):
        """SAVE/LOAD as savegame_esxdos.asm: NNN.SAV of 277 bytes, results
        0 (done) and 1 (no such file); RAMSAVE/RAMLOAD in memory."""
        src = ("[[ SET 5 TO 42 : SAVE 3, 5, 1 : SET 6 TO SAVERESULT() : SET 5 TO 0\n"
               "LOAD 3 : SET 7 TO SAVERESULT() : LOAD 9 : SET 8 TO SAVERESULT()\n"
               "SET 20 TO 99 : RAMSAVE 20, 1 : SET 20 TO 1 : RAMLOAD 20, 1 : WAITKEY ]]")
        with tempfile.TemporaryDirectory() as wd:
            zxv = _build(src, wd)
            out = os.path.join(wd, "s.ppm")
            subprocess.run([str(HOST), zxv, out], capture_output=True, timeout=120, cwd=wd)
            flags = Path(out + ".flags").read_bytes()
            sav = (Path(wd) / "003.SAV").read_bytes()
        self.assertEqual((flags[5], flags[6], flags[7], flags[8], flags[20]), (42, 0, 0, 1, 99))
        self.assertEqual(len(sav), 277)
        self.assertEqual(sav[:2], b"t" + bytes(1))                 # the game id
        self.assertEqual((sav[16], sav[17], sav[18], sav[19 + 5]), (3, 1, 5, 42))

    def test_beepfx_timing(self):
        """The BeepFx tone of 100 x 100 passes of 88 T (plus 174 T per outer
        pass) lasts what it lasts on the Spectrum at 3.5 MHz."""
        player = (REPO / "examples" / "CYD_presents" / "SFX.asm").read_text(encoding="latin1")
        player = player[: player.index("sfxData:")]
        data = ("sfxData:\n\tdefw Fx0\nFx0:\n\tdefb 1\n\tdefw 100,100,2000,0\n\tdefb 128,0\n\tdefb 0\n")
        sjasm = REPO / "tools" / ("sjasmplus.exe" if os.name == "nt" else "sjasmplus")
        if not sjasm.is_file():
            self.skipTest("sjasmplus not available")
        with tempfile.TemporaryDirectory() as wd:
            (Path(wd) / "fx.asm").write_text(player + data, encoding="latin1")
            src = Path(wd) / "t.cyd"
            src.write_text("[[ SFX 0 : WAITKEY ]]")
            r = subprocess.run([sys.executable, str(CYDC), "zxv", str(src), str(sjasm), wd, "-n", "t",
                                "-sfx", str(Path(wd) / "fx.asm")], capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])
            out = os.path.join(wd, "s.ppm")
            subprocess.run([str(HOST), os.path.join(wd, "t.zxv"), out], capture_output=True, timeout=120)
            events = [tuple(map(int, line.split())) for line in Path(out + ".beeper").read_text().split("\n") if line]
        span = events[-1][0] - events[0][0]
        expected = 100 * (36 + 100 * 88 + 138) / 3.5
        self.assertLess(abs(span - expected), 300)
        half = events[2][0] - events[1][0]          # ~412 us: 1214 Hz
        self.assertLess(abs(half - 412), 30)

    def test_wyz_against_the_z80_player(self):
        """The C WyzTracker player (src/zxv/wyz.c) against the engine's own
        Z80 player, run in tests/z80mini.py on the bank the compiler
        assembles: the AY registers of every interrupt step, the same."""
        sjasm = REPO / "tools" / ("sjasmplus.exe" if os.name == "nt" else "sjasmplus")
        if not sjasm.is_file():
            self.skipTest("sjasmplus not available")
        sys.path.insert(0, str(REPO / "tests"))
        from z80mini import Z80
        from cydc_music import create_wyz_player_bank, compress_track_data

        fixtures = REPO / "tests" / "fixtures" / "wyz"
        nsteps = 800
        with tempfile.TemporaryDirectory() as wd:
            song = compress_track_data(list((fixtures / "000.mus").read_bytes()))[0]
            instr = (fixtures / "instruments.asm").read_text(encoding="latin1")
            _res, image = create_wyz_player_bank(wd, str(sjasm), tracks={0: song}, instruments=instr)
            mem = bytearray(65536)
            mem[0xC000 : 0xC000 + len(image)] = bytes(image)
            cpu = Z80(mem)

            def wyz_call(a, b=0):
                cpu.a, cpu.b, cpu.out = a, b, []
                cpu.call(0xC000)
                regs, sel = {}, None
                for port, v in cpu.out:
                    if port & 0xFF == 0xFD:
                        if port >> 8 == 0xFF:
                            sel = v
                        else:
                            regs[sel] = v
                return regs

            wyz_call(0xFF)
            wyz_call(1, 0)
            wyz_call(2, 1)
            ref, state = [], [0] * 14
            for _ in range(nsteps):
                w = wyz_call(0)
                for r, v in w.items():
                    state[r] = v
                ref.append(tuple(state[:13]) + (w.get(13, 0),))

            src = Path(wd) / "t.cyd"
            src.write_text("[[ TRACK 0 : PLAY 1 : WAITKEY ]]")
            r = subprocess.run([sys.executable, str(CYDC), "zxv", str(src), str(sjasm), wd, "-n", "t",
                                "-trk", str(fixtures), "-wyz"], capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])
            out = os.path.join(wd, "s.ppm")
            subprocess.run([str(HOST), os.path.join(wd, "t.zxv"), out, f"w{(nsteps + 60) * 20}"],
                           capture_output=True, timeout=300)
            steps = {}
            for line in Path(out + ".ay").read_text().split("\n"):
                if line:
                    t, reg, v = map(int, line.split())
                    steps.setdefault(t, {})[reg] = v
        port, state = [], [0] * 14
        t, end = min(steps), max(steps)
        while t <= end:                 # a step without changes writes nothing
            for r, v in steps.get(t, {}).items():
                state[r] = v
            port.append(tuple(state[:13]) + (steps.get(t, {}).get(13, 0),))
            t += 20000

        def first_sound(seq):
            return next(i for i, row in enumerate(seq) if any(row[8:11]))

        a, b = first_sound(ref), first_sound(port)
        n = min(len(ref) - a, len(port) - b)
        self.assertGreater(n, 600)
        for k in range(n):
            self.assertEqual(port[b + k], ref[a + k], f"step {k}")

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
