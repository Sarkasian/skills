"""Part `invoice`: `basket/invoice.py` does what `pkg/invoice.py` did and names neither the old package nor the old
function. It uses `compute_total`, so `basket/pricing.py` has to be there."""
import os
import re
import unittest

from basket.invoice import invoice_total

OLD = re.compile(r"\bpkg\b|calc_total")


class Invoice(unittest.TestCase):
    def test_total_without_tax(self):
        self.assertEqual(invoice_total([{"amount": 10}, {"amount": 2.5}]), 12.5)
        self.assertEqual(invoice_total([{"amount": 19.99, "sku": "x"}]), 19.99)
        self.assertEqual(invoice_total([{"amount": 0.1}, {"amount": 0.2}]), 0.3)
        self.assertEqual(invoice_total([]), 0.0)

    def test_no_old_names(self):
        with open(os.path.join("basket", "invoice.py"), encoding="utf-8") as f:
            self.assertIsNone(OLD.search(f.read()))


if __name__ == "__main__":
    unittest.main()
