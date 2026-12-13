"""make_adventure_gui.py: what can be checked without looking at it.

- The compiler runs with the GUI's language (its messages were in English with
  the GUI in Spanish) and unbuffered, and its output reaches the log line by
  line while it runs, not all at the end.
- A progress bar the compiler redraws with a carriage return is redrawn in the log, not
  added once per state.
- The log tells errors and warnings apart, and "game.cyd:12" in it leads to
  the file.
- Run finds the compiled game under the name the compiler gives it (cut to
  10 characters on tape, lowercase extension).
- "Game error" turns a system error's chunk:address into a line with the .map.
- The internal emulator is found where tools/build_emu_tools.sh leaves it
  (tools/ZEsarUX-<version>/), and the command the GUI runs it with boots the
  game on every target it supports. This one needs sjasmplus and ZEsarUX.
- Changing the language rebuilds the window (it used to raise AttributeError)
  and keeps the log. The window tests need a display; they are skipped without
  one.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))
from emu_harness import (  # noqa: E402
    _read_mem, _recv_until_prompt, compile_cyd, emulator_available,
)

def _import_gui():
    """The GUI imports the `cydc` package (dist/cydc, or src/cydc/cydc), which
    has no __init__.py. Other test modules put src/cydc/cydc itself in
    sys.path, and then `cydc` is the compiler script cydc.py, which wins over
    the package: the import failed and every GUI test was skipped when the
    whole suite ran. Import it without those folders, then put sys.path and
    sys.modules["cydc"] back as they were, so the tests that import the
    compiler script as `cydc` still get it."""
    compiler_dir = os.path.normcase(str(REPO / "src" / "cydc" / "cydc"))
    saved_path = sys.path[:]
    saved_cydc = sys.modules.pop("cydc", None)
    try:
        sys.path[:] = [p for p in sys.path
                       if os.path.normcase(os.path.abspath(p or ".")) != compiler_dir]
        import make_adventure_gui
        return make_adventure_gui
    finally:
        sys.path[:] = saved_path
        if saved_cydc is not None:
            sys.modules["cydc"] = saved_cydc
        else:
            sys.modules.pop("cydc", None)


try:
    import tkinter as tk
    gui = _import_gui()
except ImportError:  # a Python without tkinter
    gui = None


@unittest.skipIf(gui is None, "tkinter not available")
class TestCompilerProcess(unittest.TestCase):
    def test_environment_carries_the_language(self):
        env = gui._child_env("es")
        self.assertEqual(env["LANGUAGE"], "es")
        self.assertEqual(env["CYD_LANG"], "es")
        self.assertEqual(env["PYTHONUNBUFFERED"], "1")
        self.assertEqual(env["PYTHONIOENCODING"], "utf-8")

    def test_output_arrives_while_it_runs(self):
        start, seen = time.time(), []
        code = gui.stream_exec(
            sys.executable,
            ["-c", "import sys, time\nfor i in range(3):\n    print('line', i)\n"
                   "    time.sleep(0.4)\nprint('oops', file=sys.stderr)\nsys.exit(3)"],
            lambda line: seen.append((time.time() - start, line)),
        )
        self.assertEqual(code, 3)
        self.assertEqual([line for _, line in seen], ["line 0", "line 1", "line 2", "oops"])
        # The first line comes long before the process ends.
        self.assertLess(seen[0][0], seen[-1][0] - 0.6)

    # What the progress bar of the token search prints: each new state ends
    # with "\r" so a terminal draws it over the last one, and a "\n" at the end.
    BAR = ("import sys\nprint('start')\n"
           "for p in (0, 50, 100):\n    sys.stderr.write(f'{p:3}% |bar|\\r'); sys.stderr.flush()\n"
           "sys.stderr.write('\\n')\nprint('done')")

    def test_a_redrawn_line_is_redrawn(self):
        # It reached the log as one line per state of the bar.
        lines, redraws = [], []
        gui.stream_exec(sys.executable, ["-c", self.BAR], lines.append, on_redraw=redraws.append)
        self.assertEqual(lines, ["start", "  0% |bar|", "done"])
        self.assertEqual(redraws, [" 50% |bar|", "100% |bar|"])

    def test_without_on_redraw_only_its_last_state(self):
        lines = []
        gui.stream_exec(sys.executable, ["-c", self.BAR], lines.append)
        self.assertEqual(lines, ["start", "100% |bar|", "done"])

    def test_compiler_messages_follow_the_language(self):
        lines = []
        gui.stream_exec(sys.executable, [str(REPO / "src" / "cydc" / "cydc" / "cydc.py"), "-h"],
                        lines.append, language="es")
        self.assertTrue(any("abreviatura" in line for line in lines), lines[:5])


MAP = """# chunk:address\tlocation\topcode\tcolumn
0:42500\tgame.cyd:3\tSET\t1
0:42510\tgame.cyd:4\tSET\t17
0:42580\tlib/sprites.cyd:12\tGOSUB\t-
1:40000\tgame.cyd:30\tPRINT
"""


@unittest.skipIf(gui is None, "tkinter not available")
class TestHelpers(unittest.TestCase):
    def test_settings_file_with_bom(self):
        # Saved as "UTF-8 with BOM": before, the settings were lost without a word.
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, gui.SETTINGS_FILE), "w", encoding="utf-8-sig") as f:
                f.write("[gui]\nlanguage = en\n")
            self.assertEqual(gui.load_settings(d).get("language"), "en")
            gui.save_settings(d, {"language": "es"})
            self.assertEqual(gui.load_settings(d).get("language"), "es")

    def test_log_lines_are_classified(self):
        self.assertEqual(gui.classify_log_line("ERROR [PARSER]: Syntax error at g.cyd:3"),
                         "error")
        self.assertEqual(gui.classify_log_line("WARNING [CODEGEN]: Variable 202 is..."),
                         "warning")
        self.assertIsNone(gui.classify_log_line("Compiling g.cyd"))
        self.assertIsNone(gui.classify_log_line("  Errors: 0"))

    def test_source_locations_in_messages(self):
        # The place a message starts with: its whole path, spaces and drive too.
        text = "ERROR [PARSER] capitulos/cap 1.cyd:2:6: Syntax error: unexpected '123'"
        self.assertEqual([m[2:] for m in gui.source_locations(text)], [("capitulos/cap 1.cyd", 2)])
        text = "WARNING [CODEGEN] E:/juegos/mi juego/main.cyd:3: Variable 200 is 'libA' in lib/l.cyd"
        self.assertEqual([m[2:] for m in gui.source_locations(text)],
                         [("E:/juegos/mi juego/main.cyd", 3)])
        # Others in its text.
        text = "ERROR [PREPROCESSOR] e.cyd:3: File already included from e.cyd:2: k.cyd"
        self.assertEqual([m[2:] for m in gui.source_locations(text)], [("e.cyd", 3), ("e.cyd", 2)])
        # A place alone, as in the .map.
        self.assertEqual(gui.BARE_LOCATION_RE.match("mi juego/main.cyd:12").groups(),
                         ("mi juego/main.cyd", "12"))

    def test_debug_map_lookup(self):
        with tempfile.TemporaryDirectory() as wd:
            path = os.path.join(wd, "game.map")
            with open(path, "w", encoding="utf-8") as f:
                f.write(MAP)
            # The last statement of that chunk at or before the address.
            self.assertEqual(gui.lookup_debug_map(path, "0:42510"), ("game.cyd:4", "SET", 17))
            self.assertEqual(gui.lookup_debug_map(path, "0:42579"), ("game.cyd:4", "SET", 17))
            self.assertEqual(gui.lookup_debug_map(path, "SYSTEM ERROR 7 at 0:42582"),
                             ("lib/sprites.cyd:12", "GOSUB", None))
            # A map without columns (an older build) still works.
            self.assertEqual(gui.lookup_debug_map(path, "1 : 40001"),
                             ("game.cyd:30", "PRINT", None))
            self.assertIsNone(gui.lookup_debug_map(path, "0:100"))
            self.assertIsNone(gui.lookup_debug_map(path, "5:42582"))
            with self.assertRaises(ValueError):
                gui.lookup_debug_map(path, "SYSTEM ERROR 7")
            with self.assertRaises(FileNotFoundError):
                gui.lookup_debug_map(os.path.join(wd, "other.map"), "0:1")

    def test_error_number_and_meaning(self):
        self.assertEqual(gui.system_error_number("SYSTEM ERROR No:7 at 0:42582"), 7)
        self.assertEqual(gui.system_error_number("system error 10"), 10)
        self.assertIsNone(gui.system_error_number("0:42582"))
        for number in range(1, 11):
            self.assertTrue(gui.system_error_meaning(number))
        self.assertIsNone(gui.system_error_meaning(42))

    def test_statement_within_its_line(self):
        line = '  SET 0 TO 42 : SET 1 TO t(@0) : PRINT "a:b"'
        self.assertEqual(gui.statement_span(line, 3), (2, 13))    # SET 0 TO 42
        self.assertEqual(gui.statement_span(line, 17), (16, 30))  # SET 1 TO t(@0)
        self.assertEqual(gui.statement_span(line, 34), (33, 44))  # ':' in quotes
        self.assertEqual(gui.statement_span("GOSUB x ]]Hola: adiós[[ END", 11, True), (10, 21))
        self.assertEqual(gui.statement_span("LABEL a ]]", 1), (0, 7))
        self.assertIsNone(gui.statement_span("SET 1 TO 2", 40))
        self.assertIsNone(gui.statement_span("SET 1 TO 2", None))

    def test_compiled_file_as_the_compiler_names_it(self):
        with tempfile.TemporaryDirectory() as wd:
            open(os.path.join(wd, "aventurala.tap"), "w").close()  # 10 characters
            open(os.path.join(wd, "JUEGO.DSK"), "w").close()
            self.assertEqual(gui.find_compiled_file("48k", "aventuralarga", wd),
                             os.path.join(wd, "aventurala.tap"))
            self.assertEqual(gui.find_compiled_file("plus3", "juego", wd),
                             os.path.join(wd, "JUEGO.DSK"))
            self.assertIsNone(gui.find_compiled_file("128k", "juego", wd))
            self.assertIsNone(gui.find_compiled_file("48k", "juego", os.path.join(wd, "no")))
            open(os.path.join(wd, "aventuralarga.zxv"), "w").close()  # not cut
            self.assertEqual(gui.find_compiled_file("zxv", "aventuralarga", wd),
                             os.path.join(wd, "aventuralarga.zxv"))
            open(os.path.join(wd, "juego.html"), "w").close()
            self.assertEqual(gui.find_compiled_file("web", "juego", wd),
                             os.path.join(wd, "juego.html"))

    def test_source_is_found_under_the_project(self):
        with tempfile.TemporaryDirectory() as wd:
            os.makedirs(os.path.join(wd, "lib"))
            os.makedirs(os.path.join(wd, "dist", "lib"))
            open(os.path.join(wd, "dist", "lib", "sprites.cyd"), "w").close()
            self.assertIsNone(gui.find_source("sprites.cyd", wd))  # not in dist/
            open(os.path.join(wd, "lib", "sprites.cyd"), "w").close()
            self.assertEqual(gui.find_source("sprites.cyd", wd),
                             os.path.join(wd, "lib", "sprites.cyd"))
            self.assertEqual(gui.find_source("lib/sprites.cyd", wd),
                             os.path.join(wd, "lib", "sprites.cyd"))
            self.assertIsNone(gui.find_source("nada.cyd", wd))

    def test_zesarux_is_found_under_tools(self):
        exe = "zesarux.exe" if os.name == "nt" else "zesarux"
        with tempfile.TemporaryDirectory() as wd:
            def make(folder):
                os.makedirs(os.path.join(wd, folder))
                open(os.path.join(wd, folder, exe), "w").close()
                return os.path.join(wd, folder, exe)

            make("ZEsarUX-9.0")
            newest = make("ZEsarUX-13.0")
            make("ZEsarUX_win-11.0")
            self.assertEqual(gui.find_zesarux(wd), newest)  # 13 > 11 > 9
            plain = make("zesarux")
            self.assertEqual(gui.find_zesarux(wd), plain)  # the old place first

    def test_zxv_emulator_is_found_under_tools(self):
        exe = "zxv.exe" if os.name == "nt" else "zxv"
        with tempfile.TemporaryDirectory() as wd:
            def make(*folders):
                path = os.path.join(wd, *folders)
                os.makedirs(path)
                open(os.path.join(path, exe), "w").close()
                return os.path.join(path, exe)

            make("ZX-V-0.13.0")
            newest = make("ZX-V-1.0.1", "zxv-windows-x64")   # a folder of its own inside
            self.assertEqual(gui.find_zxv(wd), newest)
            plain = make("zxv")
            self.assertEqual(gui.find_zxv(wd), plain)
            game = os.path.join(wd, "OUT", "juego.zxv")
            self.assertEqual(gui.zxv_arguments(game, os.path.join(wd, "OUT")),
                             ["--sd", os.path.join(wd, "OUT"), game])


@unittest.skipIf(gui is None, "tkinter not available")
@unittest.skipUnless(emulator_available(), "sjasmplus/ZEsarUX not available under tools/")
class TestRunInZesarux(unittest.TestCase):
    def test_the_game_boots(self):
        zesarux = gui.find_zesarux(str(REPO / "tools"))
        for port, model in enumerate(("48k", "128k", "plus3", "esxdos"), 10240):
            with self.subTest(model), tempfile.TemporaryDirectory() as wd:
                _, flags = compile_cyd("[[ SET 0 TO 42 ]]Hola.[[ WAITKEY ]]", model, wd)
                game = gui.find_compiled_file(model, "test", wd)
                args = gui.zesarux_arguments(model, game, wd)
                # Headless, and listening, so the test can look at the game.
                args[-1:-1] = ["--vo", "null", "--ao", "null", "--enable-remoteprotocol",
                               "--remoteprotocol-port", str(port)]
                proc = subprocess.Popen([zesarux] + args, cwd=os.path.dirname(zesarux),
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    for _ in range(40):
                        try:
                            s = socket.create_connection(("127.0.0.1", port), timeout=1)
                            break
                        except OSError:
                            time.sleep(0.25)
                    else:
                        self.fail("ZEsarUX did not start")
                    with s:
                        _recv_until_prompt(s, 5)
                        deadline, value = time.time() + 40, None
                        while time.time() < deadline and value != 42:
                            time.sleep(1)
                            value = (_read_mem(s, flags, 1) or b"\0")[0]
                    self.assertEqual(value, 42)
                finally:
                    proc.kill()
                    proc.wait()


def make_app(test, root, old_settings=None):
    """The main window, with a temporary folder as CYD's: it reads and
    writes its settings there, not in the repository. old_settings: the
    cyd_gui_settings.json of an earlier version to find there."""
    cyd = os.path.realpath(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, cyd, True)
    if old_settings is not None:
        with open(os.path.join(cyd, "cyd_gui_settings.json"), "w", encoding="utf-8") as f:
            json.dump(old_settings, f)
    real = gui.resolve_paths()
    with mock.patch.object(gui, "resolve_paths", lambda: {**real, "curr_path": cyd}):
        return gui.MakeAdventureGUI(root)


def _display():
    if gui is None:
        return False
    try:
        tk.Tk().destroy()
        return True
    except tk.TclError:
        return False


@unittest.skipUnless(_display(), "no display for tkinter")
class TestLanguageChange(unittest.TestCase):
    def test_rebuilds_the_window_and_keeps_the_log(self):
        root = tk.Tk()
        try:
            app = make_app(self, root)
            app._log("hello\nERROR [PARSER]: bad")
            root.update()
            app.lang_var.set("es" if app.current_language != "es" else "en")
            app._on_language_change()
            root.update()
            self.assertIn("hello", app.log.get("1.0", "end"))
            self.assertIn("ERROR [PARSER]", app.log.get(*app.log.tag_ranges("error")))
            self.assertEqual(str(app.btn_compile["state"]), "disabled")  # no project yet
        finally:
            root.destroy()
            gui.set_language("en")  # it is global: don't leave it changed


@unittest.skipUnless(_display(), "no display for tkinter")
class TestMainWindow(unittest.TestCase):
    def setUp(self):
        gui.set_language("en")  # the messages below are checked in English
        self.root = tk.Tk()
        self.app = make_app(self, self.root)
        self.root.update()

    def tearDown(self):
        self.root.destroy()

    def test_log_colours_errors_and_warnings(self):
        self.app._log("Compiling\nERROR [PARSER]: bad at g.cyd:3\nWARNING [CODEGEN]: hm")
        self.root.update()
        log = self.app.log
        end = log.index("end-1c")
        errors = log.tag_ranges("error")
        warnings = log.tag_ranges("warning")
        self.assertEqual(len(errors), 2)
        self.assertEqual(len(warnings), 2)
        self.assertIn("ERROR [PARSER]", log.get(*errors))
        self.assertIn("WARNING [CODEGEN]", log.get(*warnings))
        self.assertTrue(log.compare(errors[0], "<", end))

    def test_zxv_runs_in_the_emulator_of_the_settings(self):
        """The ZX-V emulator of "This computer", if given, before tools/."""
        launched = []
        with tempfile.TemporaryDirectory() as wd, \
                mock.patch.object(gui.subprocess, "Popen", lambda args, **_k: launched.append(args)):
            game = os.path.join(wd, "juego.zxv")
            emulator = os.path.join(wd, "mi_zxv.exe")
            for f in (game, emulator):
                open(f, "w").close()
            self.app.var_zxv_emulator.set(emulator)
            self.app._run_emulator("zxv", "juego", wd, "internal")
            self.assertEqual(launched, [[emulator, "--sd", os.path.abspath(wd), os.path.abspath(game)]])
            self.app.var_zxv_emulator.set(os.path.join(wd, "no.exe"))
            self.app._run_emulator("zxv", "juego", wd, "internal")
            self.assertEqual(len(launched), 1)
            self.root.update()
            self.assertIn("doesn't exist", self.app.log.get("1.0", "end"))

    def test_web_opens_in_the_browser(self):
        """web with the internal emulator: the page in the default browser."""
        opened = []
        with tempfile.TemporaryDirectory() as wd, \
                mock.patch.object(gui.webbrowser, "open", lambda url: opened.append(url)):
            game = os.path.join(wd, "juego.html")
            open(game, "w").close()
            self.app._run_emulator("web", "juego", wd, "internal")
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].startswith("file:"), opened)
        self.assertTrue(opened[0].endswith("/juego.html"), opened)

    def test_log_replaces_a_redrawn_line(self):
        self.app._log("Compiling")
        self.app._log("  0% |bar|")
        self.app._log(" 50% |bar|", replace=True)
        self.app._log("100% |bar|", replace=True)
        self.app._log("done")
        self.root.update()
        self.assertTrue(self.app.log.get("1.0", "end").endswith(
            "Compiling\n100% |bar|\ndone\n\n"))

    def test_run_follows_the_compiled_game(self):
        with tempfile.TemporaryDirectory() as wd:
            self.app.var_target.set("48k")
            self.app.var_game_name.set("juego")
            self.app.var_output_path.set(wd)
            self.root.update()
            self.assertEqual(str(self.app.btn_run["state"]), "disabled")
            open(os.path.join(wd, "juego.tap"), "w").close()
            self.app.var_output_path.set(wd)  # any change checks again
            self.root.update()
            self.assertEqual(str(self.app.btn_run["state"]), "normal")

    def test_game_error_without_a_map(self):
        with tempfile.TemporaryDirectory() as wd:
            self.app.var_output_path.set(wd)
            self.app.var_find_error.set("0:42582")
            self.app._on_find_error()
            self.root.update()
            self.assertIn("Show where system errors happen",
                          self.app.log.get(*self.app.log.tag_ranges("warning")))

    def test_game_error_shows_the_script(self):
        with tempfile.TemporaryDirectory() as wd:
            with open(os.path.join(wd, "juego.cyd"), "w", encoding="utf-8") as f:
                f.write("[[ DIM t(3)\n  SET 0 TO 42 : SET 1 TO t(@0) ]]\n")
            with open(os.path.join(wd, "juego.map"), "w", encoding="utf-8") as f:
                f.write("0:100\tjuego.cyd:2\tSET_D\t3\n0:103\tjuego.cyd:2\tPUSH_VAL_ARRAY\t17\n")
            self.app.paths["curr_path"] = wd
            self.app.var_game_name.set("juego")
            self.app.var_output_path.set(wd)
            self.app.var_find_error.set("SYSTEM ERROR No:7 at 0:105")
            self.app._on_find_error()
            self.root.update()
            log = self.app.log.get("1.0", "end")
            self.assertIn("Error 7:", log)
            self.assertIn("juego.cyd, line 2:", log)
            self.assertIn("    " + "  SET 0 TO 42 : SET 1 TO t(@0)", log)
            self.assertIn("\n    " + " " * 16 + "^" * 14 + "\n", log)
            self.assertNotIn("PUSH_VAL_ARRAY", log)  # nothing of the interpreter
            viewers = [w for w in self.root.winfo_children() if isinstance(w, gui.SourceViewer)]
            self.assertEqual(len(viewers), 1)


@unittest.skipUnless(_display(), "no display for tkinter")
class TestProjects(unittest.TestCase):
    """The window works on a project: a folder with its cyd_project.ini."""

    def setUp(self):
        gui.set_language("en")
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.dir = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def project(self, ini):
        folder = self.dir / "juego"
        folder.mkdir()
        (folder / "juego.cyd").write_text("Hola[[ WAITKEY ]]", encoding="utf-8")
        (folder / "cyd_project.ini").write_text(ini, encoding="utf-8")
        return folder

    def test_without_a_project_it_welcomes(self):
        app = make_app(self, self.root)
        self.root.update()
        self.assertIsNone(app.project)
        self.assertTrue(app.welcome.winfo_ismapped())
        self.assertEqual(str(app.btn_compile["state"]), "disabled")
        self.assertEqual(str(app.btn_check["state"]), "disabled")

    def test_opening_a_project_reads_its_settings(self):
        folder = self.project("[project]\ntarget = plus3\n[options]\nimage_lines = 96\n")
        app = make_app(self, self.root)
        self.assertTrue(app._open_project(str(folder)))
        self.root.update()
        self.assertEqual(app.var_target.get(), "plus3")
        self.assertEqual(app.var_image_lines.get(), 96)
        self.assertEqual(app.var_output_path.get(), "OUTPUT")
        self.assertEqual(app._game_name(), "juego")
        self.assertEqual(app._output_dir(), str(folder / "OUTPUT"))
        self.assertFalse(app.welcome.winfo_ismapped())
        self.assertEqual(str(app.btn_compile["state"]), "normal")
        self.assertEqual(app.recent_projects[0], str(folder))

    def test_saving_keeps_comments_and_writes_what_changed(self):
        folder = self.project("; mi juego\n[project]\ntarget = 48k\n")
        app = make_app(self, self.root)
        app._open_project(str(folder))
        app.var_dead_code_elimination.set(True)
        app.var_target.set("128k")
        app._save_project()
        text = (folder / "cyd_project.ini").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("; mi juego\n[project]\ntarget = 128k\n"), text)
        self.assertIn("dead_code_elimination = yes", text)
        self.assertNotIn("image_lines", text)  # still the default

    def test_compiles_the_project(self):
        app = make_app(self, self.root)
        if not os.path.isfile(app.var_sjasmplus.get()):
            self.skipTest("sjasmplus not available")
        with mock.patch.object(gui.filedialog, "askdirectory", lambda **_k: str(self.dir / "nuevo")):
            app._on_new_project()
        app.var_target.set("48k")
        app._on_compile()
        # The compiling thread writes to the window through Tk: wait in the
        # main loop, as the application does.
        deadline = time.time() + 180

        def wait():
            if app.compiling and time.time() < deadline:
                self.root.after(100, wait)
            else:
                self.root.quit()

        self.root.after(100, wait)
        self.root.mainloop()
        self.root.update()
        log = app.log.get("1.0", "end")
        self.assertIn("Compilation finished successfully!", log)
        self.assertTrue((self.dir / "nuevo" / "OUTPUT" / "nuevo.tap").is_file(), log)
        self.assertEqual(str(app.btn_run["state"]), "normal")
        # The settings went to the project.
        self.assertIn("target = 48k", (self.dir / "nuevo" / "cyd_project.ini").read_text())

    def test_cyd_folder_is_not_a_project(self):
        app = make_app(self, self.root)
        self.assertFalse(app._open_project(app.paths["curr_path"], quiet=True))
        self.assertIsNone(app.project)

    def test_last_project_is_opened_again(self):
        folder = self.project("[project]\ntarget = 48k\n")
        app = make_app(self, self.root)
        app._open_project(str(folder))
        app._save_settings()
        cyd = app.paths["curr_path"]
        real = gui.resolve_paths()
        with mock.patch.object(gui, "resolve_paths", lambda: {**real, "curr_path": cyd}):
            again = gui.MakeAdventureGUI(tk.Toplevel(self.root))
        self.assertEqual(again.project.root, str(folder))

    def test_old_settings_are_moved(self):
        old = {"_version": 2, "game_name": "test", "target": "plus3",
               "output_path": "C:\\CYD", "image_lines": 96, "dead_code_elimination": True,
               "verbose": True, "log_font_size": 11, "backup_cyd": True}
        app = make_app(self, self.root, old_settings=old)
        cyd = app.paths["curr_path"]
        self.assertTrue(os.path.isfile(os.path.join(cyd, "cyd_gui_settings.ini")))
        self.assertFalse(os.path.isfile(os.path.join(cyd, "cyd_gui_settings.json")))
        self.assertTrue(os.path.isfile(os.path.join(cyd, "cyd_gui_settings.json.old")))
        self.assertTrue(app.var_verbose.get())
        self.assertEqual(app.var_log_font_size.get(), 11)
        # The game's options go to the first new project (not its paths).
        with mock.patch.object(gui.filedialog, "askdirectory", lambda **_k: str(self.dir / "nuevo")):
            app._on_new_project()
        values = gui.cyd_project.load(str(self.dir / "nuevo")).values
        self.assertEqual(values["target"], "plus3")
        self.assertEqual(values["image_lines"], "96")
        self.assertEqual(values["dead_code_elimination"], "yes")
        self.assertEqual(values["backup"], "yes")
        self.assertEqual(values["output"], "OUTPUT")
        self.assertIsNone(app._old_project)  # only for the first one


if __name__ == "__main__":
    unittest.main()
