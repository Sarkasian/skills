"""Part `pricing`: `compute_total` under the new name does what `calc_total` did; the old name is gone from the module;
and the two places outside the modules that name the function, the project's own checks under `tests/` and README.md,
say `basket` and `compute_total`. The project's checks are run with `python -m unittest` from the workspace and have to
pass, which needs `basket/cart.py`, `basket/invoice.py`, `basket/discounts.py` and `basket/report.py` too, as they did
under `pkg`."""
import os
import re
import subprocess
import sys
import unittest

import basket.pricing
from basket.pricing import compute_total

OLD = re.compile(r"\bpkg\b|calc_total")
HERE = os.getcwd()


def text(*path):
    with open(os.path.join(HERE, *path), encoding="utf-8") as f:
        return f.read()


class ComputeTotal(unittest.TestCase):
    def test_what_calc_total_did(self):
        self.assertEqual(compute_total([10, 20], 0.1), 33.0)
        self.assertEqual(compute_total([19.99], 0.0), 19.99)
        self.assertEqual(compute_total([0.1, 0.2], 0), 0.3)
        self.assertEqual(compute_total([], 0.2), 0.0)
        self.assertEqual(compute_total([1, 2, 3], 0.25), 7.5)

    def test_old_name_is_gone(self):
        self.assertFalse(hasattr(basket.pricing, "calc_total"))
        self.assertIsNone(OLD.search(text("basket", "pricing.py")))


class OutsideTheModules(unittest.TestCase):
    def test_readme_documents_the_new_names(self):
        readme = text("README.md")
        self.assertIn("compute_total(prices, tax_rate)", readme)
        self.assertIn("basket.pricing", readme)
        self.assertIsNone(OLD.search(readme), readme)

    def test_checks_name_the_new_package_only(self):
        files = [f for f in os.listdir(os.path.join(HERE, "tests")) if f.endswith(".py")]
        self.assertTrue(files)
        for name in files:
            self.assertIsNone(OLD.search(text("tests", name)), name)

    def test_checks_pass(self):
        r = subprocess.run([sys.executable, "-m", "unittest", "-q"], cwd=HERE, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("OK", r.stderr)


if __name__ == "__main__":
    unittest.main()
