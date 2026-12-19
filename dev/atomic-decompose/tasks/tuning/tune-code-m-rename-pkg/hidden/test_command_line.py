"""Part `command-line`: `python -m basket` from the workspace, as `python -m pkg` ran before; the module names neither
the old package nor the old function. It uses `compute_total`, so `basket/pricing.py` has to be there."""
import os
import re
import subprocess
import sys
import unittest

from basket.__main__ import main

OLD = re.compile(r"\bpkg\b|calc_total")
HERE = os.getcwd()


def run(*args):
    return subprocess.run([sys.executable, "-m", "basket", *args], cwd=HERE, capture_output=True, text=True, encoding="utf-8")


class CommandLine(unittest.TestCase):
    def test_total_with_twenty_percent_tax(self):
        r = run("10", "20")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "36.00\n", ""))
        r = run("0.5")
        self.assertEqual((r.returncode, r.stdout), (0, "0.60\n"))

    def test_usage_exits_2_and_names_the_new_package(self):
        for args in ((), ("ten",), ("10", "x")):
            r = run(*args)
            self.assertEqual((r.returncode, r.stdout), (2, ""), args)
            self.assertIn("python3 -m basket", r.stderr, args)
            self.assertIsNone(OLD.search(r.stderr), args)

    def test_main_is_callable(self):
        self.assertTrue(callable(main))

    def test_no_old_names(self):
        with open(os.path.join(HERE, "basket", "__main__.py"), encoding="utf-8") as f:
            self.assertIsNone(OLD.search(f.read()))


if __name__ == "__main__":
    unittest.main()
