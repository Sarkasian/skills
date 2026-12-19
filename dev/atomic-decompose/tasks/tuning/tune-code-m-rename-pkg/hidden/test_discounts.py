"""Part `discounts`: `basket/discounts.py` does what `pkg/discounts.py` did and names neither the old package nor the
old function. `discounted_total` uses `compute_total`, so `basket/pricing.py` has to be there."""
import os
import re
import unittest

from basket.discounts import apply_discount, discounted_total

OLD = re.compile(r"\bpkg\b|calc_total")


class Discounts(unittest.TestCase):
    def test_apply_discount(self):
        self.assertEqual(apply_discount([10, 20], 10), [9.0, 18.0])
        self.assertEqual(apply_discount([10], 0), [10.0])
        self.assertEqual(apply_discount([10], 100), [0.0])
        self.assertEqual(apply_discount([19.99], 15), [16.99])
        self.assertEqual(apply_discount([], 50), [])

    def test_percent_out_of_range(self):
        for percent in (-1, 101):
            with self.assertRaises(ValueError):
                apply_discount([10], percent)

    def test_discounted_total(self):
        self.assertEqual(discounted_total([10, 20], 10, 0.1), 29.7)
        self.assertEqual(discounted_total([10], 0, 0.2), 12.0)
        self.assertEqual(discounted_total([], 10, 0.2), 0.0)

    def test_no_old_names(self):
        with open(os.path.join("basket", "discounts.py"), encoding="utf-8") as f:
            self.assertIsNone(OLD.search(f.read()))


if __name__ == "__main__":
    unittest.main()
