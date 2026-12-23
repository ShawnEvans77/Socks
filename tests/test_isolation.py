"""The tests themselves must never open a real database."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.utils import places

ROOT = Path(__file__).resolve().parent.parent


class IsolationTests(unittest.TestCase):
    def test_a_chosen_home_is_never_used_by_tests(self):
        code = (
            "import tests\n"
            "from app import commands\n"
            "from src.utils import places\n"
            "assert commands.run(['employees']) == 0\n"
            "assert places.database().is_file()\n"
            "print(places.database())\n"
        )
        with tempfile.TemporaryDirectory() as chosen:
            for home in (chosen, ""):
                with self.subTest(home=home):
                    result = subprocess.run(
                        [sys.executable, "-B", "-c", code], cwd=ROOT, timeout=60,
                        env={**os.environ, "SOCKS_HOME": home}, capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    used = Path(result.stdout.strip())
                    self.assertFalse(used.is_relative_to(ROOT), used)
                    self.assertFalse(used.is_relative_to(Path(chosen).resolve()), used)
                    self.assertEqual(os.listdir(chosen), [])

    def test_this_run_has_its_own_folder_too(self):
        for path in (places.database(), places.timesheets()):
            self.assertTrue(path.is_relative_to(Path(tempfile.gettempdir()).resolve()), path)
            self.assertFalse(path.is_relative_to(ROOT), path)


if __name__ == "__main__":
    unittest.main()
