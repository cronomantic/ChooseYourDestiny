"""Tests of the web target: a page with the CYD interpreter in JavaScript
(src/cydc/cydc/web, cydc_web.py).

The interpreter is a port of the ZX-V runtime, so it must do what that one
does: the end-to-end tests of test_zxv.py run here again, compiled for web and
run with tests/web_host.js in Node (the twin of the runtime's host runner).
test_zxv.py is loaded a second time, as another module, with TARGET = "web".
Then, a few of the page's own, and the same programs on both runners, pixel
by pixel.
"""

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).parent.parent
SRC = REPO / "src" / "cydc" / "cydc"
CYDC = SRC / "cydc.py"
WEB_HOST = REPO / "tests" / "web_host.js"
HOST = REPO / "src" / "zxv" / "build" / ("cyd_host.exe" if os.name == "nt" else "cyd_host")
RUNTIME = SRC / "zxv" / "cyd_zxv.zxv"
NODE = shutil.which("node")


def _zxv_tests_for(target):
    spec = importlib.util.spec_from_file_location(f"test_zxv_{target}", REPO / "tests" / "test_zxv.py")
    mod = importlib.util.module_from_spec(spec)
    mod.TARGET = target
    spec.loader.exec_module(mod)
    return mod


_web = _zxv_tests_for("web")


class TestWebRuntime(_web.TestHostRuntime):
    """test_zxv's end-to-end tests, on the web interpreter."""


def _build(source, wd, model, *extra):
    src = Path(wd) / "t.cyd"
    src.write_text(source, encoding="utf-8")
    r = subprocess.run([sys.executable, str(CYDC), model, str(src), str(src), wd, "-n", "t", *extra],
                       capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise AssertionError(r.stdout[-2000:] + r.stderr[-2000:])
    return os.path.join(wd, "t." + ("html" if model == "web" else "zxv"))


@unittest.skipUnless(NODE, "Node.js not available")
class TestPage(unittest.TestCase):
    def test_one_self_contained_page(self):
        """One .html: the interpreter and the adventure inside, nothing loaded
        from elsewhere; the title is the adventure's name."""
        with tempfile.TemporaryDirectory() as wd:
            page = Path(_build("Hola.[[ WAITKEY ]]", wd, "web")).read_text(encoding="utf-8")
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("<title>t</title>", page)
        self.assertIn('<script id="cyd-game"', page)
        self.assertIn("function cyd_engine(PLAT)", page)
        self.assertNotRegex(page, r'<script[^>]+src=|<link[^>]+href=|https?://')

    def test_the_interpreter_parses(self):
        """Every file of the interpreter, together, is valid JavaScript."""
        sys.path.insert(0, str(SRC))
        import cydc_web
        with tempfile.TemporaryDirectory() as wd:
            js = Path(wd) / "engine.js"
            js.write_text(cydc_web.runtime_js(), encoding="utf-8")
            r = subprocess.run([NODE, "--check", str(js)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_zxv_options_for_web(self):
        """--zxv-mode, -smp and -afb are also for web; the commands of ZX-V
        compile for it."""
        with tempfile.TemporaryDirectory() as wd:
            _build("[[ PALETTE 1, 2, 3, 4 : FADEIN 3 : SAMPLE 1 : AYFX 0 : WAITKEY ]]", wd, "web",
                   "--zxv-mode", "1")


@unittest.skipUnless(NODE, "Node.js not available")
class TestTouch(unittest.TestCase):
    """A touch (or a click) on a menu's option, as the page gives it
    (web_host.js: optN)."""

    def flags(self, source, keys):
        with tempfile.TemporaryDirectory() as wd:
            page = _build(source, wd, "web")
            out = os.path.join(wd, "s.ppm")
            subprocess.run([NODE, str(WEB_HOST), page, out, keys], capture_output=True, timeout=120)
            return Path(out + ".flags").read_bytes()

    def test_choose(self):
        """CHOOSE: the option touched is chosen, also in a CHOOSE IF WAIT."""
        menu = ("[[ OPTION GOTO a ]]Una [[ OPTION GOTO b ]]Dos [[ OPTION GOTO c ]]Tres\n{choose}\n"
                "[[ LABEL a : SET 1 TO 1 : WAITKEY : END ]][[ LABEL b : SET 1 TO 2 : WAITKEY : END ]]"
                "[[ LABEL c : SET 1 TO 3 : SET 2 TO OPTIONVAL() : WAITKEY : END ]]"
                "[[ LABEL t : SET 1 TO 9 : WAITKEY : END ]]")
        f = self.flags(menu.format(choose="[[ CHOOSE ]]"), "w300 opt2")
        self.assertEqual((f[1], f[2]), (3, 2))
        f = self.flags(menu.format(choose="[[ CHOOSE IF WAIT 250 THEN GOTO t ]]"), "w300 opt1")
        self.assertEqual(f[1], 2)
        f = self.flags(menu.format(choose="[[ CHOOSE ]]"), "opt9 w300 opt0")   # none: ignored
        self.assertEqual(f[1], 1)

    def test_choose_if_changed(self):
        """CHOOSE IF CHANGED: the selection moves to the option touched (its
        subroutine runs, as with the keys) and then it is chosen."""
        f = self.flags("[[ SET 9 TO 0 ]][[ OPTION GOTO x ]]X [[ OPTION GOTO y ]]Y [[ OPTION GOTO z ]]Z\n"
                       "[[ CHOOSE IF CHANGED THEN GOSUB cambio ]]\n"
                       "[[ LABEL cambio : SET 9 TO @9 + 1 : SET 8 TO OPTIONSEL() : RETURN ]]"
                       "[[ LABEL x : SET 1 TO 1 : WAITKEY : END ]][[ LABEL y : SET 1 TO 2 : WAITKEY : END ]]"
                       "[[ LABEL z : SET 1 TO 3 : WAITKEY : END ]]", "w300 opt2")
        self.assertEqual((f[1], f[9], f[8]), (3, 2, 2))


@unittest.skipUnless(NODE and HOST.is_file() and RUNTIME.is_file(),
                     "Node.js or the zxv host runtime missing")
class TestSameAsZxv(unittest.TestCase):
    """The same program on the C runtime and on the web interpreter: the same
    screen, the same variables, the same border."""

    def same(self, source, keys=None, *extra):
        with tempfile.TemporaryDirectory() as wd:
            res = []
            for model, runner in (("zxv", [str(HOST)]), ("web", [NODE, str(WEB_HOST)])):
                prog = _build(source, wd, model, *extra)
                out = os.path.join(wd, model + ".ppm")
                subprocess.run(runner + [prog, out] + ([keys] if keys else []),
                               capture_output=True, timeout=120, cwd=wd)
                res.append((Path(out).read_bytes(), Path(out + ".flags").read_bytes(),
                            Path(out + ".border").read_text().strip()))
        self.assertEqual(res[0][1], res[1][1], "variables")
        self.assertEqual(res[0][2], res[1][2], "border")
        self.assertTrue(res[0][0] == res[1][0], "screen")

    def test_text_windows_and_menus(self):
        self.same("""[[ BORDER 3 : PAPER 1 : INK 6 : CLEAR : WINDOW 1 : MARGINS 2, 2, 20, 6 : PAPER 2 : CLEAR ]]
Un texto bastante largo para que la ventana tenga que partir las lineas y hacer scroll
cuando se llena, con palabras que no caben al final de la linea.
[[ WINDOW 0 : AT 0, 12 : INK 7 ]]Elige:
[[ OPTION GOTO a ]]Primera [[ OPTION GOTO b ]]Segunda
[[ CHOOSE ]]
[[ LABEL a : SET 1 TO 1 : GOTO f ]]
[[ LABEL b : SET 1 TO 2 ]]
[[ LABEL f : SET 2 TO GETATTR(3, 3) : SET 3 TO OPTIONSEL() : BACKSPACE 3 : PRINT @1 : WAITKEY : END ]]
""", "w500 DOWN w200 ENTER w500 ENTER")

    def test_attributes_and_mode_1(self):
        self.same("""[[ PAPER 0 : INK 7 : CLEAR : BRIGHT 1 ]]Brillo[[ BRIGHT 0 : INK 13 ]] y 13
[[ FILLATTR 0, 5, 10, 3, 0x16 : PUTATTR 0x41, 0x47 AT 1, 1 : INK 9 : PAPER 12 ]]Hi
[[ REPCHAR 65, 70 : TAB 3 : SET 9 TO XPOS() : SET 10 TO YPOS() : WAITKEY ]]""",
                  "w800", "--zxv-mode", "1")

    def test_typerate_and_page_pause(self):
        self.same("""[[ TYPERATE 300 : PAGEPAUSE 1 : MARGINS 0, 0, 12, 4 : CLEAR ]]
una dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince
[[ SET 0 TO 9 : WAITKEY ]]""", "w3000 ENTER w2000 ENTER w2000 ENTER")


if __name__ == "__main__":
    unittest.main()
