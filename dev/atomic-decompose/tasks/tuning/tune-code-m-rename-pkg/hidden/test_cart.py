"""Part `cart`: `basket/cart.py` does what `pkg/cart.py` did and names neither the old package nor the old function.
It imports `compute_total`, so `basket/pricing.py` has to be there."""
import os
import re
import unittest

from basket.cart import cart_total

OLD = re.compile(r"\bpkg\b|calc_total")


class Cart(unittest.TestCase):
    def test_total_with_twenty_percent_tax(self):
        self.assertEqual(cart_total([{"price": 5}]), 6.0)
        self.assertEqual(cart_total([{"price": 10}, {"price": 20}]), 36.0)
        self.assertEqual(cart_total([{"price": 0.5, "name": "gum"}]), 0.6)
        self.assertEqual(cart_total([]), 0.0)

    def test_no_old_names(self):
        with open(os.path.join("basket", "cart.py"), encoding="utf-8") as f:
            self.assertIsNone(OLD.search(f.read()))


if __name__ == "__main__":
    unittest.main()
