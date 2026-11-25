"""Unused-symbol warnings and the compiler's --check mode.

``--check`` runs the preprocessor, the parser and the code generator but not the
assembler, so it needs neither sjasmplus nor an output directory; its exit code
says whether the script compiles (memory layout aside).
"""

import gettext
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).parent.parent
CYDC = REPO / "src" / "cydc" / "cydc" / "cydc.py"
sys.path.insert(0, str(CYDC.parent))

from cydc_parser import CydcParser
from cydc_preprocessor import SourceLocation


class TestUnusedSymbolWarnings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = CydcParser(gettext)
        cls.parser.build()

    def tearDown(self):
        self.parser.set_line_map(None)

    def _warnings(self, src, project_dir=None):
        self.parser.parse(input=src)
        self.assertEqual(self.parser.errors, [])
        return self.parser.unused_symbol_warnings(project_dir)

    def test_unused_label_variable_and_array(self):
        warnings = self._warnings(
            "[[ DECLARE 0 AS used\nDECLARE 1 AS idle\nLABEL spare\n"
            "DIM table(2)\nSET used TO 1 ]]"
        )
        self.assertEqual(warnings, [
            "line 2: Variable 'idle' is never used.",
            "line 3: Label 'spare' is never used.",
            "line 4: Data array 'table' is never used.",
        ])

    def test_used_symbols_and_constants_do_not_warn(self):
        warnings = self._warnings(
            "[[ CONST NEVER = 3\nDECLARE 0 AS v\nLABEL top\nSET v TO 1\nGOTO top ]]"
        )
        self.assertEqual(warnings, [])

    def test_symbols_from_files_outside_the_project_are_skipped(self):
        project = os.path.abspath("game")
        self.parser.set_line_map({
            1: SourceLocation("main.cyd", 1, os.path.join(project, "main.cyd")),
            2: SourceLocation("lib.cyd", 1, os.path.abspath(os.path.join("lib", "lib.cyd"))),
        })
        warnings = self._warnings("[[ LABEL mine ]]\n[[ LABEL routine ]]", project)
        self.assertEqual(warnings, ["main.cyd:1: Label 'mine' is never used."])

    def test_symbols_from_library_folders_are_skipped_inside_the_project(self):
        project = os.path.abspath("game")
        libs = os.path.join(project, "lib")
        self.parser.set_line_map({
            1: SourceLocation("main.cyd", 1, os.path.join(project, "main.cyd")),
            2: SourceLocation("lib.cyd", 1, os.path.join(libs, "lib.cyd")),
        })
        self.parser.parse(input="[[ LABEL mine ]]\n[[ LABEL routine ]]")
        warnings = self.parser.unused_symbol_warnings(project, exclude_dirs=[libs])
        self.assertEqual(warnings, ["main.cyd:1: Label 'mine' is never used."])


class TestCheckMode(unittest.TestCase):
    def _run(self, source, *args):
        with tempfile.TemporaryDirectory() as wd:
            sub = Path(wd) / "game"
            sub.mkdir()
            (sub / "main.cyd").write_text(source, encoding="utf-8")
            # Relative path with a directory in it, run from the parent dir.
            return subprocess.run(
                [sys.executable, str(CYDC), *args, "48k", os.path.join("game", "main.cyd")],
                cwd=wd, capture_output=True, text=True, timeout=120,
            )

    def test_valid_script_passes_without_sjasmplus(self):
        r = self._run("Hi\n[[ DECLARE 0 AS spare ]]", "--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("WARNING [PARSER] main.cyd:2: Variable 'spare' is never used.", r.stdout)
        self.assertIn("No errors found", r.stdout)

    def test_no_warn_unused(self):
        r = self._run("[[ DECLARE 0 AS spare ]]", "--check", "--no-warn-unused")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("WARNING", r.stdout)

    def test_typerate_warns_about_old_values(self):
        # Before 1.7.0 TYPERATE read its bytes swapped: 1-255 waited 256 times
        # longer, so an old game with one of them now prints much faster.
        r = self._run("[[ CONST slow = 100\nTYPERATE slow\nTYPERATE 0\nTYPERATE 256\n"
                      "TYPERATE 255\nTYPERATE 25600 ]]Hi", "--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        warnings = [l for l in r.stdout.splitlines() if l.startswith("WARNING")]
        self.assertEqual(warnings, [
            "WARNING [CODEGEN] main.cyd:2: TYPERATE 100 now waits 100 turns per character; "
            "before CYD 1.7.0 it waited 25600. To keep the speed of an older version, "
            "use TYPERATE 25600",
            "WARNING [CODEGEN] main.cyd:5: TYPERATE 255 now waits 255 turns per character; "
            "before CYD 1.7.0 it waited 65280. To keep the speed of an older version, "
            "use TYPERATE 65280",
        ])

    def test_parser_error_fails(self):
        r = self._run("[[ GOTO nowhere ]]", "--check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR [PARSER] main.cyd:1: Label 'nowhere' is not declared.", r.stdout)

    def test_code_generator_error_fails(self):
        r = self._run("[[ LABEL tail ]]\n[[ RESTORE tail ]]", "--check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("RESTORE tail", r.stderr)
        self.assertIn("ERROR [CODEGEN] main.cyd:2: RESTORE tail", r.stderr)

    def test_assembler_paths_required_without_check(self):
        r = self._run("Hi")
        self.assertEqual(r.returncode, 2)
        self.assertIn("SJASMPLUS_PATH and OUTPUT_PATH are required", r.stderr)


if __name__ == "__main__":
    unittest.main()
