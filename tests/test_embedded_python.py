"""The Windows package runs the tools with its embedded Python (dist/python).

Its ._pth file isolates it: the folder of the script being run is not added to
sys.path, so a script that imports a module next to it (gui_icon, dan_romgen...)
has to add its own folder. 1.7.0 and 1.7.1 shipped make_adventure_gui.py
without that, and the GUI did not start from the package.

Each script launched by a .cmd of the package is loaded here with the embedded
Python, from another working folder, without running its main code.
"""

import os
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PYTHON = REPO / "dist" / "python" / "python.exe"

SCRIPTS = [
    "make_adventure.py",
    "make_adventure_gui.py",
    "mld2rom.py",
    "mld2rom_gui.py",
    "dan_romgen.py",
    "dist/cydc_cli.py",
    "dist/cyd_chr_conv.py",
]


# dist/python is in the repo on every system, but only runs on Windows.
@unittest.skipUnless(os.name == "nt" and PYTHON.is_file(),
                     "the embedded Python of the Windows package only runs on Windows")
class TestEmbeddedPythonImports(unittest.TestCase):
    def test_scripts_load(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                code = ("import runpy; runpy.run_path(%r, run_name='not_main')"
                        % str(REPO / script))
                result = subprocess.run(
                    [str(PYTHON), "-c", code], cwd=str(PYTHON.anchor),
                    capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
