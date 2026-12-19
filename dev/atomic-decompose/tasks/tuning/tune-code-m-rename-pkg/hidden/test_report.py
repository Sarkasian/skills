"""Part `report`: `basket/report.py` does what `pkg/report.py` did and names neither the old package nor the old
function. It uses `cart_total` and `invoice_total`, so `basket/cart.py`, `basket/invoice.py` and `basket/pricing.py`
have to be there."""
import os
import re
import unittest

from basket.report import summary

OLD = re.compile(r"\bpkg\b|calc_total")


class Report(unittest.TestCase):
    def test_two_lines(self):
        self.assertEqual(summary([{"price": 5}], [{"amount": 3}]), "cart: 6.00\ninvoice: 3.00\n")
        self.assertEqual(summary([{"price": 10}, {"price": 20}], [{"amount": 2.5}, {"amount": 10}]), "cart: 36.00\ninvoice: 12.50\n")
        self.assertEqual(summary([], []), "cart: 0.00\ninvoice: 0.00\n")

    def test_no_old_names(self):
        with open(os.path.join("basket", "report.py"), encoding="utf-8") as f:
            self.assertIsNone(OLD.search(f.read()))


if __name__ == "__main__":
    unittest.main()
