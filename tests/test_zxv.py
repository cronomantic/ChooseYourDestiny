"""Tests of the zxv target (ZX-V, a RISC-V machine): the packer
(cydc_zxv.py), its PNG reader, and the runtime run on the PC (src/zxv/host),
which also covers its ZX0 decompressor (the engine's .csc pictures).

The end-to-end tests compile a script for zxv and run it with the host build
of the runtime (src/zxv/build/cyd_host.exe, `make host` in src/zxv); they are
skipped if it has not been built. The ZX-V emulator itself is not used here.

test_web.py runs the same end-to-end tests for the web target (its
JavaScript interpreter is a port of this runtime): it loads this file again
with TARGET = "web", and then they compile for web and run the page with
tests/web_host.js in Node.
"""

import math
import os
import random
import shutil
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

# The target the end-to-end tests compile for, and what runs it (see above).
TARGET = globals().get("TARGET", "zxv")
EXT = ".html" if TARGET == "web" else ".zxv"
if TARGET == "web":
    RUNNER = ["node", str(REPO / "tests" / "web_host.js")]
    RUNNER_READY = shutil.which("node") is not None
    RUNNER_MISSING = "Node.js not available"
else:
    RUNNER = [str(HOST)]
    RUNNER_READY = HOST.is_file() and RUNTIME.is_file()
    RUNNER_MISSING = "host runtime not built (make host in src/zxv)"


def run_prog(prog, out, keys=None, **kw):
    """Run a compiled program on the PC; it writes the screen to `out` (and
    OUT.flags, OUT.border, the sound logs) as src/zxv/host/host.c says."""
    kw.setdefault("capture_output", True)
    kw.setdefault("timeout", 120)
    return subprocess.run(RUNNER + [str(prog), str(out)] + ([keys] if keys else []), **kw)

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


def _banks(path):
    """{name: data} of the banks at the end of a .zxv (or in a web page)."""
    raw = Path(path).read_bytes()
    if str(path).endswith(".html"):
        import base64
        import re
        m = re.search(rb'<script id="cyd-game"[^>]*>(.*?)</script>', raw, re.S)
        raw = base64.b64decode(b"".join(m.group(1).split()))
    index_at, index_len = struct.unpack("<II", raw[-8:])
    index = raw[index_at:index_at + index_len]
    out = {}
    for i in range(struct.unpack_from("<I", index)[0]):
        e = index[16 + 48 * i:16 + 48 * (i + 1)]
        off, stored = struct.unpack_from("<II", e, 20)
        data = raw[off:off + stored]
        if e[17] == cydc_zxv.BANK_DEFLATE:
            data = zlib.decompress(data, -15)
        out[e[:16].rstrip(b"\0").decode()] = data
    return out


def _build(source, wd, *extra):
    src = Path(wd) / "t.cyd"
    src.write_text(source, encoding="utf-8")
    r = subprocess.run([sys.executable, str(CYDC), TARGET, str(src), str(src), wd, "-n", "t", *extra],
                       capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise AssertionError(r.stdout[-2000:] + r.stderr[-2000:])
    return os.path.join(wd, "t" + EXT)


def _screen(path):
    """The PPM the host runner writes, as rows of (r, g, b)."""
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n", 3)
    w, h = map(int, parts[1].split())
    px = parts[3]
    return [[tuple(px[(y * w + x) * 3 : (y * w + x) * 3 + 3]) for x in range(w)] for y in range(h)]


@unittest.skipUnless(RUNNER_READY, RUNNER_MISSING)
class TestHostRuntime(unittest.TestCase):
    def run_host(self, source, keys=None, *extra):
        with tempfile.TemporaryDirectory() as wd:
            zxv = _build(source, wd, *extra)
            out = os.path.join(wd, "s.ppm")
            run_prog(zxv, out, keys)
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
            names = _banks(zxv)
            self.assertGreater(sum(1 for nm in names if nm.startswith("c")), 8)
            out = os.path.join(wd, "s.ppm")
            run_prog(zxv, out, "w60000")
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
            self.assertIn("s0", _banks(zxv))                    # the .csc as it is
            out = os.path.join(wd, "s.ppm")
            run_prog(zxv, out)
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
            run_prog(zxv, out, cwd=wd)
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
            r = subprocess.run([sys.executable, str(CYDC), TARGET, str(src), str(sjasm), wd, "-n", "t",
                                "-sfx", str(Path(wd) / "fx.asm")], capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])
            out = os.path.join(wd, "s.ppm")
            run_prog(os.path.join(wd, "t" + EXT), out)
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
            r = subprocess.run([sys.executable, str(CYDC), TARGET, str(src), str(sjasm), wd, "-n", "t",
                                "-trk", str(fixtures), "-wyz"], capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])
            out = os.path.join(wd, "s.ppm")
            run_prog(os.path.join(wd, "t" + EXT), out, f"w{(nsteps + 60) * 20}", timeout=300)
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

    def test_display_covers_only_the_picture(self):
        """DISPLAY paints the picture's own columns: in mode 1 a .scr (32
        columns) or a narrower PNG leaves the rest of the screen as it was."""
        std = cydc_zxv.STD_RGB
        scr = bytearray(6144) + bytearray([0x38] * 768)        # white paper
        for name, data, extra in (("000.scr", bytes(scr), ("--zxv-mode", "1")),
                                  ("000.png", _png(100, 40, [[std[2]] * 100] * 40), ("--zxv-mode", "1")),
                                  ("000.png", _png(100, 40, [[std[2]] * 100] * 40), ())):
            with self.subTest(name, mode=extra), tempfile.TemporaryDirectory() as wd:
                img = Path(wd) / "IMAGES"
                img.mkdir()
                (img / name).write_bytes(data)
                _, out = self.run_flags("[[ PAPER 1 : CLEAR : PICTURE 0 : DISPLAY 1 : WAITKEY ]]", wd,
                                        "-img", str(img), *extra)
                # A .scr: 256 pixels. The PNG: 100 pixels, in 13 cells (104).
                last, cells = (255, 256) if name.endswith(".scr") else (99, 104)
                self.assertEqual(out[5][last], std[7] if name.endswith(".scr") else std[2])
                self.assertEqual(out[5][cells], std[1])           # the screen's paper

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
            run_prog(zxv, out)
            scr = _screen(out)
        # Each pixel its colour, and FILLATTR leaves the native cells alone.
        for x in range(32):
            self.assertEqual(scr[0][x], std[x % 16])

    # -- the native routines of lib/ (src/zxv/natives.c) -------------------

    def run_flags(self, source, wd, *extra):
        zxv = _build(source, wd, *extra)
        out = os.path.join(wd, "s.ppm")
        run_prog(zxv, out, "w300")
        return Path(out + ".flags").read_bytes(), _screen(out)

    def test_math16_32(self):
        """The C core of lib/math16_32.cyd against Python, side effects
        included (what mul and div leave in A, B and C, division by 0)."""
        rnd = random.Random(7)
        lit = lambda v: "{" + ", ".join(str(v >> (8 * i) & 255) for i in range(4)) + "}"
        cases = [(op, rnd.randrange(1 << 32), rnd.randrange(1 << 32))
                 for op in ("add32", "sub32", "add16", "sub16", "mul32", "mul1632", "div32", "cmp32")
                 ]
        cases += [("div32", 123456789, 0), ("div32", 1000, 7), ("cmp16", 0x1234FFFF, 0x9999FFFF),
                  ("shl32", 0x80000001, 0), ("shr16", 0x00010003, 0)]
        lines = ['[[ INCLUDE LIB "math16_32.cyd"'] + [f"DECLARE {i} AS r{i}" for i in range(0, 200, 13)]
        for k, (op, a, b) in enumerate(cases):
            lines.append(f"SET mlA0 TO {lit(a)} : SET mlB0 TO {lit(b)} : GOSUB {op}")
            lines.append(f"SET r{k * 13} TO {{@mlA0, @mlA1, @mlA2, @mlA3, @mlB0, @mlB1, @mlB2, @mlB3,"
                         " @mlC0, @mlC1, @mlC2, @mlC3, @mlCmp}")
        lines.append("SET mlA0 TO {210, 2, 150, 73} : GOSUB print32 : WAITKEY ]]")
        with tempfile.TemporaryDirectory() as wd:
            flags, _ = self.run_flags("\n".join(lines), wd)
        M = 0xFFFFFFFF
        for k, (op, a, b) in enumerate(cases):
            c, cmp = 0, None
            if op == "add32": a = (a + b) & M
            elif op == "sub32": a = (a - b) & M
            elif op == "add16": a = (a & ~0xFFFF) | ((a + b) & 0xFFFF)
            elif op == "sub16": a = (a & ~0xFFFF) | ((a - b) & 0xFFFF)
            elif op == "mul32": a, b, c = 0, 0, (a * b) & M
            elif op == "mul1632": a, b, c = (a & 0xFFFF) << 16, b & ~0xFFFF, (a & 0xFFFF) * (b & 0xFFFF)
            elif op == "div32": a, c = (M, a) if b == 0 else (a // b, a % b)
            elif op == "cmp32": cmp = (a > b) - (a < b) + 1
            elif op == "cmp16": cmp = ((a & 0xFFFF) > (b & 0xFFFF)) - ((a & 0xFFFF) < (b & 0xFFFF)) + 1
            elif op == "shl32": a = (a << 1) & M
            elif op == "shr16": a = (a & ~0xFFFF) | ((a & 0xFFFF) >> 1)
            got = flags[k * 13 : k * 13 + 13]
            want = struct.pack("<III", a, b, c)
            self.assertEqual(got[:4], want[:4], f"{op} A")
            self.assertEqual(got[4:8], want[4:8], f"{op} B")
            if op in ("mul32", "mul1632", "div32"):
                self.assertEqual(got[8:12], want[8:12], f"{op} C")
            if cmp is not None:
                self.assertEqual(got[12], cmp, op)
        # print32 of 1234567890: its digits in 224.., least significant first.
        self.assertEqual(flags[234], 10)
        self.assertEqual(list(flags[224:234]), [0, 9, 8, 7, 6, 5, 4, 3, 2, 1])

    def test_strings(self):
        src = """[[ INCLUDE LIB "strings.cyd"
DECLARE 0 AS s1 : DECLARE 20 AS s2 : DECLARE 100 AS r0 : DECLARE 101 AS r1
DECLARE 102 AS r2 : DECLARE 103 AS r3 : DECLARE 104 AS r4
SET s1 TO {72, 79, 76, 65, 0, 88} : SET stBase TO 0 : SET stLen TO 10
GOSUB strLen : SET r0 TO @stRes
SET stB2 TO 20 : GOSUB strCopy : GOSUB strCmp : SET r1 TO @stRes
SET 22 TO 77 : GOSUB strCmp : SET r2 TO @stRes
SET stBase TO 20 : SET stB2 TO 0 : GOSUB strCmp : SET r3 TO @stRes
SET stLen TO 3 : GOSUB strClear : SET stLen TO 10 : GOSUB strLen : SET r4 TO @stRes
SET stBase TO 0 : GOSUB strPrint : WAITKEY ]]"""
        with tempfile.TemporaryDirectory() as wd:
            flags, scr = self.run_flags(src, wd)
        self.assertEqual(list(flags[100:105]), [4, 1, 0, 2, 0])
        self.assertEqual(list(flags[20:26]), [0, 0, 0, 65, 0, 88])
        self.assertTrue(any(scr[y][x] != scr[0][255] for y in range(8) for x in range(32)))

    def sprite_screens(self, lib, scenarios, *extra):
        """A background (picture 0: paper 7, a stripe of ink every other
        line) and a sheet (picture 1: cell (0,0) a sprite, (0,1) its mask,
        attribute ink 2 paper 1). Compiled once (the pictures' ZX0 takes a
        while in Python); key k runs scenarios[k - 1], key 0 nothing. Gives
        [(flags, screen)] for 0 and each scenario."""
        bg = bytearray(6144) + bytearray([0x38] * 768)
        for y in range(0, 192, 2):
            third, rest = divmod(y, 64)
            crow, prow = divmod(rest, 8)
            for x in range(32):
                bg[third * 2048 + prow * 256 + crow * 32 + x] = 0x0F
        sheet = bytearray(6144) + bytearray([0x0A] * 768)
        for line in range(8):
            sheet[line * 256] = 0x3C                   # the sprite, at (0, 0)
            sheet[line * 256 + 32] = 0x7E              # its mask, at (0, 1)
        src = [f'[[ INCLUDE LIB "{lib}.cyd"', "BORDER 0 : PICTURE 0 : DISPLAY 1 : PICTURE 1",
               "SET sprX TO 0 : SET sprY TO 0 : SET sprW TO 1 : SET sprH TO 1",
               "SET sprMX TO 0 : SET sprMY TO 1 : DECLARE 9 AS key : SET key TO INKEY()"]
        src += [f"IF @key = {49 + k} THEN GOSUB s{k} ENDIF" for k in range(len(scenarios))]
        src.append("LABEL f : WAIT 1 : GOTO f")
        src += [f"LABEL s{k} : {steps} : RETURN" for k, steps in enumerate(scenarios)]
        out = []
        with tempfile.TemporaryDirectory() as wd:
            img = Path(wd) / "IMAGES"
            img.mkdir()
            (img / "000.scr").write_bytes(bytes(bg))
            (img / "001.scr").write_bytes(bytes(sheet))
            zxv = _build("\n".join(src) + " ]]", wd, "-img", str(img), *extra)
            for k in range(len(scenarios) + 1):
                ppm = os.path.join(wd, f"s{k}.ppm")
                run_prog(zxv, ppm, f"{k} w300")
                out.append((Path(ppm + ".flags").read_bytes(), _screen(ppm)))
        return out

    def test_sprites(self):
        (_, plain), (_, drawn), (flags, saved), (_, xored) = self.sprite_screens("sprites", [
            # Draw at (5, 5) + 3 lines, with its colours.
            "SET sprDX TO 5 : SET sprDY TO 5 : SET sprPY TO 3 : SET sprAttr TO 1 : GOSUB sprDraw",
            # Save, draw, restore; slot 4 doesn't exist.
            "SET sprDX TO 30 : SET sprDY TO 22 : SET sprPY TO 5 : SET sprW TO 3 : SET sprAttr TO 1 : "
            "GOSUB sprSave : GOSUB sprDraw : GOSUB sprRestore : SET 0 TO @sprErr : "
            "SET sprSlot TO 4 : GOSUB sprSave : SET 1 TO @sprErr",
            # XOR twice.
            "SET sprDX TO 3 : SET sprDY TO 3 : GOSUB sprXor : GOSUB sprXor"])
        white, black = cydc_zxv.STD_RGB[7], cydc_zxv.STD_RGB[0]
        ink, paper = cydc_zxv.STD_RGB[2], cydc_zxv.STD_RGB[1]
        self.assertEqual(plain[1][0], white)
        self.assertEqual(plain[0][4], black)
        # The cell where most of it falls, row (43 + 4) / 8 = 5, takes ink 2
        # paper 1; mask 7E, sprite 3C.
        self.assertEqual([drawn[43][40 + i] for i in range(8)],
                         [paper, paper, ink, ink, ink, ink, paper, paper])
        # Outside the mask the background stays, in the cell's new colours.
        self.assertEqual(drawn[44][40], paper)
        self.assertEqual(drawn[44][47], ink)
        self.assertEqual(drawn[39][41], plain[39][41])  # the cell above: untouched
        self.assertEqual(saved, plain)
        self.assertEqual((flags[0], flags[1]), (0, 2))
        self.assertEqual(xored, plain)

    def test_sprites_in_mode_1(self):
        """Mode 1 (64x48 characters): sprites beyond the Spectrum's 32x24, and
        clipped at its right and bottom edges; save, draw, restore at the
        corner leaves the screen as it was."""
        (_, plain), (_, far), (flags, corner), (_, saved) = self.sprite_screens("sprites_px", [
            # Cell (50, 40) + 3 lines, with its colours: beyond 32x24.
            "SET sprDX TO 50 : SET sprDY TO 40 : SET sprPY TO 3 : SET sprAttr TO 1 : GOSUB sprDraw",
            # The last column and the last 4 lines, 3 pixels in: clipped.
            "SET sprDX TO 63 : SET sprPX TO 3 : SET sprDY TO 47 : SET sprPY TO 4 : SET sprW TO 2 : "
            "GOSUB sprDraw : SET 0 TO @sprErr",
            "SET sprDX TO 63 : SET sprPX TO 3 : SET sprDY TO 47 : SET sprPY TO 4 : SET sprW TO 2 : "
            "SET sprAttr TO 1 : GOSUB sprSave : GOSUB sprDraw : GOSUB sprRestore"], "--zxv-mode", "1")
        self.assertEqual((len(plain[0]), len(plain)), (512, 384))
        ink, paper = cydc_zxv.STD_RGB[2], cydc_zxv.STD_RGB[1]
        # Mask 7E, sprite 3C at x = 400, line 323, in the sprite's colours.
        self.assertEqual([far[323][400 + i] for i in range(8)],
                         [paper, paper, ink, ink, ink, ink, paper, paper])
        self.assertEqual(far[323][399], plain[323][399])
        # x = 507 (shift 3): the mask covers 508-511, the sprite 509-511, and
        # the rest is cut; lines 380-383. Without sprAttr, the cell's colours:
        # 508 is paper (as before), 509-511 ink.
        for line in (380, 383):
            row = corner[line]
            self.assertEqual(row[507], plain[line][507])
            self.assertEqual(row[508], plain[line][508])
            self.assertEqual(row[509], row[510])
            self.assertEqual(row[510], row[511])
            self.assertNotEqual(row[509], plain[line][509])
        self.assertEqual(corner[379], plain[379])            # above: untouched
        self.assertEqual(flags[0], 0)
        self.assertEqual(saved, plain)

    def test_sprites_px(self):
        """sprites_px: the X to the pixel, the sprite shifted into a column
        more; most of it in the next cell when the shift is 4 or more."""
        (_, plain), (_, drawn), (_, saved) = self.sprite_screens("sprites_px", [
            "SET sprDX TO 5 : SET sprPX TO 5 : SET sprDY TO 5 : SET sprAttr TO 1 : GOSUB sprDraw",
            "SET sprDX TO 31 : SET sprPX TO 3 : SET sprDY TO 1 : SET sprW TO 2 : "
            "GOSUB sprSave : GOSUB sprDraw : GOSUB sprRestore"])
        ink, paper = cydc_zxv.STD_RGB[2], cydc_zxv.STD_RGB[1]
        white, black = cydc_zxv.STD_RGB[7], cydc_zxv.STD_RGB[0]
        # Mask 7E and sprite 3C at x = 45: mask 46..51, sprite 47..50. Cell 5
        # keeps its colours (black on white), cell 6 takes the sprite's.
        self.assertEqual([drawn[41][x] for x in range(44, 52)],
                         [white, white, white, black, ink, ink, ink, paper])
        self.assertEqual(saved, plain)

    def png_sprite_screens(self, lib, scenarios):
        """Picture 0 a blue PNG on screen; picture 1 a PNG sheet: at cell (0,0)
        a sprite of bright green in pixels 2-5 of every line, at (0,1) its
        mask, white in pixels 1-6. Gives the screen of each scenario."""
        std = cydc_zxv.STD_RGB
        out = []
        for steps in scenarios:
            with tempfile.TemporaryDirectory() as wd:
                img = Path(wd) / "IMAGES"
                img.mkdir()
                (img / "000.png").write_bytes(_png(256, 192, [[std[1]] * 256 for _ in range(192)]))
                sheet = [[std[12] if 2 <= x <= 5 else std[0] for x in range(256)] for _ in range(8)]
                sheet += [[std[15] if 1 <= x <= 6 else std[0] for x in range(256)] for _ in range(8)]
                (img / "001.png").write_bytes(_png(256, 16, sheet))
                src = (f'[[ INCLUDE LIB "{lib}.cyd"\nPICTURE 0 : DISPLAY 1 : PICTURE 1\n'
                       "SET sprX TO 0 : SET sprY TO 0 : SET sprW TO 1 : SET sprH TO 1\n"
                       "SET sprMX TO 0 : SET sprMY TO 1\n" + steps + "\nLABEL f : WAIT 1 : GOTO f ]]")
                _, scr = self.run_flags(src, wd, "-img", str(img))
                out.append(scr)
        return out

    def test_sprites_from_a_png_sheet(self):
        """sprites and sprites_px with a PNG sheet: the sprite keeps its colours,
        the mask's outline takes colour 0, the rest keeps the background; XOR
        twice and save, draw, restore leave the screen as it was."""
        std = cydc_zxv.STD_RGB
        blue, black, green = std[1], std[0], std[12]
        plain, drawn, xored, saved = self.png_sprite_screens("sprites", [
            "",
            "SET sprDX TO 5 : SET sprDY TO 5 : GOSUB sprDraw",
            "SET sprDX TO 5 : SET sprDY TO 5 : GOSUB sprXor : GOSUB sprXor",
            "SET sprDX TO 5 : SET sprDY TO 5 : GOSUB sprSave : GOSUB sprDraw : GOSUB sprRestore"])
        self.assertEqual(plain[41][40], blue)
        self.assertEqual([drawn[41][x] for x in range(39, 49)],
                         [blue, blue, black, green, green, green, green, black, blue, blue])
        self.assertEqual(drawn[39][42], blue)        # the line above: untouched
        self.assertEqual(xored, plain)
        self.assertEqual(saved, plain)
        (drawn,) = self.png_sprite_screens("sprites_px", [
            "SET sprDX TO 5 : SET sprPX TO 3 : SET sprDY TO 5 : GOSUB sprDraw"])
        # 3 pixels to the right, across the edge of the cell (x = 48).
        self.assertEqual([drawn[41][x] for x in range(42, 52)],
                         [blue, blue, black, green, green, green, green, black, blue, blue])

    # -- native mode (phase 5) -----------------------------------------------

    def test_ink_paper_0_15(self):
        """INK/PAPER 8-15: a colour of their own for each pixel, bright and
        not bright in the same cell; GETATTR gives the Spectrum's byte."""
        src = ("[[ PAPER 0 : INK 10 : CLEAR ]]AB[[ INK 2 ]]CD[[ PAPER 9 : INK 15 ]]EF"
               "[[ SET 0 TO GETATTR(0, 0) : SET 1 TO GETATTR(2, 0) : WAITKEY ]]")
        with tempfile.TemporaryDirectory() as wd:
            flags, scr = self.run_flags(src, wd)
        std = cydc_zxv.STD_RGB
        first = {scr[y][x] for y in range(8) for x in range(0, 12)}
        self.assertIn(std[10], first)       # A, B: bright red
        colours = {scr[y][x] for y in range(8) for x in range(256)}
        self.assertIn(std[2], colours)      # C, D: red, beside them
        self.assertIn(std[9], colours)      # E, F on bright blue
        self.assertIn(std[15], colours)
        self.assertEqual(flags[0], 0x42)    # ink 2 + bright
        self.assertEqual(flags[1], 0x02)    # C, D: ink 2, no bright

    def test_zxm_and_turbosound_tracks(self):
        """TRACKS: NNN.zxm when there is no NNN.pt3 (the .pt3 first if both);
        a TurboSound module is a .pt3. All go as they are (the SDK's library
        plays them: on the PC they are only packed)."""
        with tempfile.TemporaryDirectory() as wd:
            trk = Path(wd) / "TRACKS"
            trk.mkdir()
            zxm, pt3, ts = b"ZXM-song" * 40, b"PT3-song" * 40, b"TS-song!" * 60
            (trk / "000.zxm").write_bytes(zxm)
            (trk / "001.pt3").write_bytes(pt3)
            (trk / "001.zxm").write_bytes(b"not this one")
            (trk / "002.pt3").write_bytes(ts)
            banks = _banks(_build("[[ TRACK 0 : PLAY 1 : WAITKEY ]]", wd, "-trk", str(trk)))
        self.assertEqual((banks["t0"], banks["t1"], banks["t2"]), (zxm, pt3, ts))

    def test_old_zxm_warns(self):
        """A .zxm the SDK's player can't play (ZXVMUS01, the old format, or
        not a .zxm at all) is packed, with a warning; a ZXVMUS02 one, none."""
        with tempfile.TemporaryDirectory() as wd:
            trk = Path(wd) / "TRACKS"
            trk.mkdir()
            (trk / "000.zxm").write_bytes(b"ZXVMUS01" + bytes(100))
            (trk / "001.zxm").write_bytes(b"ZXVMUS02" + bytes(100))
            src = Path(wd) / "t.cyd"
            src.write_text("[[ TRACK 0 : WAITKEY ]]", encoding="utf-8")
            r = subprocess.run([sys.executable, str(CYDC), TARGET, str(src), str(src), wd, "-n", "t",
                                "-trk", str(trk)], capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        warnings = [ln for ln in r.stdout.splitlines() if "ZXVMUS02" in ln]
        self.assertEqual(len(warnings), 1, r.stdout)
        self.assertIn("000.zxm", warnings[0].lower())

    def test_border_0_15(self):
        """BORDER 8-15 on ZX-V: any of the 16 colours; above 15, nothing."""
        with tempfile.TemporaryDirectory() as wd:
            self.run_flags("[[ BORDER 12 : BORDER 16 : WAITKEY ]]", wd)
            self.assertEqual(Path(wd, "s.ppm.border").read_text().strip(), "12")

    def test_palette_and_fades(self):
        """PALETTE changes a colour at once; FADEOUT n leaves the screen
        black until FADEIN; FADEOUT of 4 values is still the Spectrum's."""
        with tempfile.TemporaryDirectory() as wd:
            _, scr = self.run_flags("[[ PAPER 0 : INK 3 : CLEAR ]]XXXX"
                                    "[[ PALETTE 3, 255, 128, 0 : WAITKEY ]]", wd)
            # 255, 128, 0 in RGB565 (the screen as the host runner shows it).
            self.assertIn((255, 127, 0), {scr[y][x] for y in range(8) for x in range(32)})
            _, scr = self.run_flags("[[ PAPER 7 : INK 2 : CLEAR ]]XXXX[[ FADEOUT 10 : "
                                    "PALETTE 7, 0, 255, 0 : WAITKEY ]]", wd)
            self.assertEqual({px for row in scr for px in row}, {(0, 0, 0)})
            _, scr = self.run_flags("[[ PAPER 7 : INK 2 : CLEAR ]]XXXX[[ FADEOUT 10 : "
                                    "PALETTE 7, 0, 255, 0 : FADEIN 5 : WAITKEY ]]", wd)
            self.assertEqual(scr[100][100], (0, 255, 0))
            self.assertIn(cydc_zxv.STD_RGB[2], {scr[y][x] for y in range(8) for x in range(32)})

    def test_zxv_examples_run(self):
        """The .zxv every zxv example ships (tools/build_example_taps.py)
        starts and draws its first screen."""
        if TARGET != "zxv":
            self.skipTest("the examples ship their .zxv")
        sys.path.insert(0, str(REPO / "tools"))
        import build_example_taps as bet
        examples = [e for e in bet.examples() if bet.model(e) == "zxv"]
        self.assertTrue(examples)
        for example in examples:
            with self.subTest(example.name), tempfile.TemporaryDirectory() as wd:
                out = os.path.join(wd, "s.ppm")
                r = run_prog(bet.tape(example), out, "w1500", text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stderr, "")
                scr = _screen(out)
                self.assertTrue(any(px != (0, 0, 0) for row in scr for px in row))

    def test_zxv_commands_elsewhere(self):
        """PALETTE, FADEIN, FADEOUT of one value, SAMPLE and AYFX are of the
        zxv and web targets."""
        if TARGET != "zxv":
            self.skipTest("the same check for both")
        for cmd, name in (("PALETTE 1, 2, 3, 4", "PALETTE"), ("FADEIN 3", "FADEIN"),
                          ("FADEOUT 3", "FADEOUT n"), ("SAMPLE 1", "SAMPLE"),
                          ("SAMPLE 1, 2, 3", "SAMPLE"), ("AYFX 0", "AYFX")):
            with tempfile.TemporaryDirectory() as wd:
                src = Path(wd) / "t.cyd"
                src.write_text(f"[[ {cmd} ]]", encoding="utf-8")
                r = subprocess.run([sys.executable, str(CYDC), "48k", str(src), str(src), wd, "-n", "t"],
                                   capture_output=True, text=True, timeout=300)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(f"{name} only exists on the zxv and web targets", r.stdout + r.stderr)


    # -- samples and AYFX (phase 6) ------------------------------------------

    def test_sample_and_ayfx(self):
        """SAMPLE n uploads NNN.wav at the start and plays it on a free sample
        channel (from the top) at its pitch; a sample that doesn't exist is
        ignored; AYFX n plays effect n of the bank."""
        import wave
        with tempfile.TemporaryDirectory() as wd:
            smp = Path(wd) / "SAMPLES"
            smp.mkdir()
            for n, rate, frames in ((0, 22050, 3000), (2, 11025, 1000)):
                with wave.open(str(smp / f"{n:03d}.wav"), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(rate)
                    w.writeframes(struct.pack(f"<{frames}h", *[(i * 37) % 2000 - 1000 for i in range(frames)]))
            afb = Path(wd) / "fx.afb"
            afb.write_bytes(bytes(8))
            zxv = _build("[[ SAMPLE 0 : SAMPLE 2, 32, 200 : SAMPLE 1 : AYFX 3 : WAITKEY ]]", wd,
                         "-smp", str(smp), "-afb", str(afb))
            out = os.path.join(wd, "s.ppm")
            run_prog(zxv, out, "w300")
            log = Path(out + ".snd").read_text().splitlines()
        self.assertIn("upload 0 4000 ", " ".join(log[:1]) + " ")   # 3000 + 1000 bytes of PCM8
        self.assertIn("define 0 0 0 3000", log)
        self.assertIn("define 2 3000 0 1000", log)
        self.assertIn("samples 4000 3", log)        # a .zxm's samples go after them
        self.assertIn(f"smp 11 0 {(22050 << 16) // 48000} 64 128 {3000 * 1000000 // 22050 + 1}", log)
        self.assertIn(f"smp 10 2 {(11025 << 16) // 48000} 32 200 {1000 * 1000000 // 11025 + 1}", log)
        self.assertEqual(sum(1 for line in log if line.startswith("smp ")), 2)
        self.assertIn("afx 3", log)


class TestSamples(unittest.TestCase):
    def test_pcm_when_it_fits(self):
        banks = dict(cydc_zxv.sample_banks({1: (8000, [256 * k for k in range(-5, 6)])}))
        fmt, _, slots, total = struct.unpack_from("<BBHI", banks["smp"])
        self.assertEqual((fmt, slots, total), (cydc_zxv.SMP_PCM8, 2, 12))
        self.assertEqual(struct.unpack_from("<III", banks["smp"], 8), (0xFFFFFFFF, 0, 0))
        self.assertEqual(struct.unpack_from("<III", banks["smp"], 20), (0, 11, 8000))
        self.assertEqual(banks["sm0"][:11], bytes(k & 0xFF for k in range(-5, 6)))

    def test_adpcm_when_it_doesnt(self):
        rnd = random.Random(3)
        wave_ = [int(9000 * math.sin(i / 11)) + rnd.randrange(-300, 300) for i in range(120000)]
        banks = dict(cydc_zxv.sample_banks({0: (22050, wave_)}))
        fmt, _, _, total = struct.unpack_from("<BBHI", banks["smp"])
        self.assertEqual(fmt, cydc_zxv.SMP_ADPCM)
        self.assertEqual(total, (120000 + 63) // 64 * 36)
        data = b"".join(banks[f"sm{i}"] for i in range(len(banks) - 1))
        self.assertTrue(all(len(banks[f"sm{i}"]) == cydc_zxv.SMP_BANK for i in range(len(banks) - 2)))
        dec = cydc_zxv.adpcm_decode(data, len(wave_))
        rms = (sum((a - b) ** 2 for a, b in zip(wave_[640:], dec[640:])) / len(dec[640:])) ** 0.5
        self.assertLess(rms, 600)

    def test_too_big(self):
        with self.assertRaises(cydc_zxv.ZxvError):
            cydc_zxv.sample_banks({0: (22050, [0] * 200000)})

    def test_wav_8_bit_stereo(self):
        import wave
        with tempfile.TemporaryDirectory() as wd:
            p = os.path.join(wd, "a.wav")
            with wave.open(p, "wb") as w:
                w.setnchannels(2)
                w.setsampwidth(1)
                w.setframerate(8000)
                w.writeframes(bytes([128 + 64, 128 - 64, 255, 255]))
            self.assertEqual(cydc_zxv.read_wav(p), (8000, [0, 127 << 8]))


if __name__ == "__main__":
    unittest.main()
