"""Engine bugs fixed in 1.7.1, each one checked where it showed.

In the emulator:
- OPTION and OPTION VALUE without the bullet (MENUCONFIG ...,0) stored a
  leftover register as the option's place: the first scroll gave error 8.
- DISPLAY before any PICTURE filled 64 KB of memory and hung the game.
- FADEOUT didn't keep its area inside the screen, and FADEOUT and FILLATTR
  with a width or height of 0 did 256: both wrote past the attributes.
- SFX with an expression (SFX @v + 1) always played effect 1.
- LASTPOS on strict mld lost the bytecode pointer.
- WINDOW and CHARSET didn't recompute where BACKSPACE goes back to.
- LOAD accepted the saved game of another game whose name started with the
  same letter: only the first byte of the game's id was compared.
- SAVE and LOAD on MLD left the Spectrum ROM mapped instead of the script,
  and used fixed sectors instead of the ones the ROM generator gives.
- BACKSPACE back to the line above, right after a new page (AT, CLEAR,
  WAITKEY...), took the count of lines of the page from 0 to 255.

In the compiler:
- A text with more than 126 characters without a space overflowed the
  interpreter's text buffer: now it doesn't compile.
- The game id of a name of 16 characters or more took 15 bytes.
- With -trim, the code of CLEAROPTIONS was kept when unused (wrong guard).
- A picture of fewer lines (-il, num_lines) kept the lines left out in its
  bitmap, so it took nearly as much as a whole screen; it must still show
  the same.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from emu_harness import (  # noqa: E402
    CYDC, _parse_flags_addr, _parse_label_addr, emulator_available, find_sjasmplus,
    run_cyd, run_cyd_ex, run_in_zesarux,
)

sys.path.insert(0, str(CYDC.parent))
import cyd  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SFX = REPO / "examples" / "CYD_presents" / "SFX.asm"
SPIN = "\nLABEL spin\nGOTO spin ]]"


def scrolled_menu(option):
    """Options on rows 8 and 9 of a window of rows 0-9; one more line scrolls
    them to 7 and 8, still inside. FLAGS[1] = 42 if no system error stopped it."""
    return ("[[ MENUCONFIG 0, 1, 0, 0 : MARGINS 0, 0, 24, 10 : PAGEPAUSE 0 : CLEAR"
            " : SET 0 TO 42 ]]" + "x\n" * 8
            + f"[[ {option} a ]]A\n[[ {option} b ]]B\n"
            + "[[ SET 1 TO 42\nLABEL spin\nGOTO spin\nLABEL a\nLABEL b\nGOTO spin ]]")


def backspace_limit(min_x, max_x, width):
    """MAX_X_BACKSPACE as SET_BACKSPACE_MARGINS_WIDTH computes it."""
    a = min_x
    while a < max_x:
        a += width
        if a > 255:
            a -= 256
            break
    return (a - width) & 0xFF


@unittest.skipUnless(emulator_available(), "sjasmplus/ZEsarUX not available under tools/")
class TestRuntimeFixes(unittest.TestCase):
    def test_option_without_bullet(self):
        for option in ("OPTION GOTO", "OPTION VALUE(7) GOTO"):
            with self.subTest(option):
                flags, (table,) = run_cyd_ex(scrolled_menu(option), model="48k", n_bytes=2,
                                             reads=[("OPTIONS_TABLE", 0, 16)])
                self.assertEqual(list(flags), [42, 42], "system error after the scroll")
                self.assertEqual((table[1], table[9]), (7, 8), "option rows")
                # Each option is where the cursor was: at the start of its line.
                self.assertEqual((table[0], table[8]), (0, 0), "option columns, in pixels")

    def test_display_without_picture(self):
        # One per screen manager: tape (48k, 128k, mld), disk (+3), esxdos.
        src = "[[ SET 0 TO 42\nDISPLAY 1\nSET 1 TO 42" + SPIN
        for model in ("48k", "plus3", "esxdos"):
            with self.subTest(model):
                self.assertEqual(list(run_cyd(src, model=model, n_bytes=2)), [42, 42])

    def test_attribute_areas_stay_on_screen(self):
        # FLAGS sits at $5D00, the attributes of "row" 40: an area that goes
        # down past row 23, or 256 rows of a height 0, reaches it.
        sets = "\n".join(f"SET {k} TO 9" for k in range(2, 16))
        src = (f"[[ {sets}\nSET 0 TO 42\nSET 200 TO 0\n"
               "FADEOUT 0, 20, 32, 30\nFADEOUT 0, 0, 0, 5\nFADEOUT 0, 0, 5, 0\n"
               "FILLATTR 0, 0, 1, @200, 7\nFILLATTR 0, 0, @200, 1, 7\n"
               "FILLATTR 30, 20, 10, 30, 7\nSET 1 TO 42" + SPIN)
        flags = run_cyd_ex(src, model="48k", n_bytes=16)
        self.assertEqual(list(flags), [42, 42] + [9] * 14)

    def test_sfx_expression(self):
        for expr, effect in (("3", 3), ("@200", 2), ("@200 + 1", 3)):
            with self.subTest(expr):
                src = f"[[ SET 200 TO 2\nSFX {expr}\nSET 0 TO 42" + SPIN
                flags, (sfx_id,) = run_cyd_ex(src, model="48k", n_bytes=1,
                                              reads=[("BEEPFX", 1, 1)],
                                              extra_args=["-sfx", str(SFX)])
                self.assertEqual(flags[0], 42, "program did not finish")
                self.assertEqual(sfx_id[0], effect)

    def test_lastpos_on_mld(self):
        src = "[[ DIM a(5)\nSET 1 TO LASTPOS(a)\nSET 2 TO 42\nSET 0 TO 42" + SPIN
        for model in ("mld", "48k"):
            with self.subTest(model):
                self.assertEqual(list(run_cyd(src, model=model, n_bytes=3)), [42, 4, 42])

    def test_backspace_limit_follows_window_and_charset(self):
        reads = [("MIN_X", 0, 1), ("MAX_X", 0, 1), ("WIDTH_BACKSPACE", 0, 1),
                 ("MAX_X_BACKSPACE", 0, 1)]
        cases = {
            # The narrow margins of window 1 must not stay after going back to 0.
            "WINDOW": "CHARSET 1\nWINDOW 1\nMARGINS 0, 0, 10, 5\nWINDOW 0",
            # The space of the other charset has another width.
            "CHARSET": "MARGINS 1, 0, 30, 24\nCHARSET 1",
        }
        for name, cmds in cases.items():
            with self.subTest(name):
                flags, values = run_cyd_ex(f"[[ {cmds}\nSET 0 TO 42" + SPIN, model="48k",
                                           n_bytes=1, reads=reads)
                min_x, max_x, width, limit = (v[0] for v in values)
                self.assertEqual(flags[0], 42, "program did not finish")
                self.assertEqual(limit, backspace_limit(min_x, max_x, width),
                                 f"MIN_X={min_x} MAX_X={max_x} width={width}")

    def test_backspace_after_a_new_page(self):
        # AT starts a new page (PRINTED_LINES = 0); going back to the line
        # above must not take it to 255.
        src = "[[ PAGEPAUSE 1\nCLEAR ]]a\nb\n[[ AT 0, 2\nBACKSPACE\nSET 0 TO 42" + SPIN
        flags, values = run_cyd_ex(src, model="48k", n_bytes=1,
                                   reads=[("PRINTED_LINES", 0, 1), ("POS_X", 0, 2)])
        self.assertEqual(flags[0], 42, "program did not finish")
        self.assertEqual(values[1][1], 1, "BACKSPACE did not go back to the line above")
        self.assertEqual(values[0][0], 0)

    def test_picture_of_fewer_lines(self):
        scr = REPO / "examples" / "CYD_presents" / "IMAGES" / "000.scr"
        data = scr.read_bytes()
        src = "[[ CLEAR\nPICTURE 0\nDISPLAY 1\nSET 0 TO 42" + SPIN
        flags, values = run_cyd_ex(src, model="48k", n_bytes=1, images=[str(scr)],
                                   extra_args=["-il", "96"], reads=[(0x4000, 6144)],
                                   max_wait=90)
        self.assertEqual(flags[0], 42, "program did not finish")
        screen = values[0]
        for line in range(192):
            third, row, scan = line >> 6, (line >> 3) & 7, line & 7
            addr = (third << 11) | (scan << 8) | (row << 5)
            want = data[addr:addr + 32] if line < 96 else bytes(32)
            self.assertEqual(bytes(screen[addr:addr + 32]), want, f"line {line}")

    def test_save_and_load_on_mld(self):
        # The game must go on after SAVE and LOAD (the script's slot mapped
        # back), and SAVE must find the sectors the ROM generator gave it.
        # ZEsarUX doesn't emulate writing the flash, so LOAD finds the sector
        # as it was: checksum error (4).
        src = ("[[ SET 1 TO 99\nSAVE 0, 0, 2\nSET 2 TO SAVERESULT()\nLOAD 0"
               "\nSET 3 TO SAVERESULT()\nSET 0 TO 42" + SPIN)
        for model in ("mld", "mld128"):
            with self.subTest(model):
                self.assertEqual(list(run_cyd(src, model=model, n_bytes=4, max_wait=40)),
                                 [42, 99, 0, 4])

    def test_saved_game_of_another_game(self):
        # Two games whose names start with the same letter, on the same SD card:
        # the second one must not load the first one's game (SAVERESULT 2).
        save = "[[ SET 1 TO 99\nSAVE 0, 0, 2\nSET 0 TO 42" + SPIN
        load = ("[[ SET 1 TO 5\nLOAD 0\nSET 2 TO SAVERESULT()\nSET 3 TO @1\nSET 0 TO 42"
                + SPIN)
        with tempfile.TemporaryDirectory(prefix="cyd_emu_") as wd:
            for name, src in (("aventura", save), ("abismo", load)):
                (Path(wd) / f"{name}.cyd").write_text(src, encoding="utf-8")
                proc = subprocess.run(
                    [sys.executable, str(CYDC), "-v", "--keep-temp", "esxdos", f"{name}.cyd",
                     find_sjasmplus(), "."],
                    cwd=wd, capture_output=True, text=True, timeout=180)
                self.assertEqual(proc.returncode, 0, proc.stdout[-1500:] + proc.stderr[-1500:])
                flags_addr = _parse_flags_addr(Path(wd) / "cyd_tmp" / "cyd.lst")
                tap = next(p for p in Path(wd).glob("*.tap") if p.stem.lower() == name)
                flags = run_in_zesarux(str(tap), flags_addr, n_bytes=4, machine="128k",
                                       esxdos_root=wd, max_wait=30.0)
                self.assertEqual(flags[0], 42, f"{name} did not finish")
        self.assertEqual(flags[2], 2, "SAVERESULT: the saved game is another game's")
        self.assertEqual(flags[3], 5, "variables loaded from another game")


class TestCompilerFixes(unittest.TestCase):
    def check(self, source):
        with tempfile.TemporaryDirectory() as wd:
            (Path(wd) / "t.cyd").write_text(source, encoding="utf-8")
            r = subprocess.run(
                [sys.executable, str(CYDC), "--check", "48k", "t.cyd", sys.executable, "."],
                cwd=wd, capture_output=True, text=True, timeout=60,
                env={**os.environ, "LANGUAGE": "en"})
        return r.returncode, r.stdout + r.stderr

    def test_long_runs_without_a_space(self):
        ok = {
            "126 before a space": "Hola " + "-" * 126 + " fin\n",
            "127 at the end of the text": "Hola " + "-" * 126 + "\n",
        }
        bad = {
            "127 before a space": "Hola " + "-" * 127 + " fin\n",
            "lines without spaces": "x\n" * 64 + "[[ END ]]",
        }
        for name, text in ok.items():
            with self.subTest(name):
                code, out = self.check(text + "[[ END ]]")
                self.assertEqual(code, 0, out)
        for name, text in bad.items():
            with self.subTest(name):
                code, out = self.check(text)
                self.assertNotEqual(code, 0)
                self.assertIn("characters in a row without a space", out)
                self.assertIn("t.cyd:1:", out)

    def test_game_id_takes_16_bytes(self):
        def id_bytes(name):
            line = cyd.get_game_id(name).strip()
            if line.startswith("DEFS"):
                return bytes(16)
            return bytes(int(b) for b in line[len("DEFB "):].split(","))
        self.assertEqual(id_bytes("aventura"), b"aventura" + bytes(8))
        self.assertEqual(id_bytes("a_very_long_game_name"), b"a_very_long_game")
        self.assertEqual(id_bytes("cañón"), "cañón".encode("utf-8").ljust(16, b"\0"))
        self.assertEqual(id_bytes(""), bytes(16))

    @unittest.skipUnless(find_sjasmplus(), "sjasmplus not available under tools/")
    def test_trim_leaves_out_clear_options(self):
        for src, kept in (("[[ SET 0 TO 1 ]]", False), ("[[ CLEAROPTIONS ]]", True)):
            with self.subTest(kept=kept), tempfile.TemporaryDirectory() as wd:
                (Path(wd) / "t.cyd").write_text(src, encoding="utf-8")
                r = subprocess.run(
                    [sys.executable, str(CYDC), "-v", "--keep-temp", "-trim", "48k", "t.cyd",
                     find_sjasmplus(), "."],
                    cwd=wd, capture_output=True, text=True, timeout=120)
                self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])
                lst = Path(wd) / "cyd_tmp" / "cyd.lst"
                self.assertEqual(_parse_label_addr(lst, "OP_CLEAR_OPTIONS") is not None, kept)


if __name__ == "__main__":
    unittest.main()
