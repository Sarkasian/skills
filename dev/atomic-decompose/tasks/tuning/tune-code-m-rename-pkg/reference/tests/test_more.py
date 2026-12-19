import unittest

from basket.discounts import apply_discount, discounted_total
from basket.invoice import invoice_total
from basket.report import summary


class More(unittest.TestCase):
    def test_invoice(self):
        self.assertEqual(invoice_total([{"amount": 10}, {"amount": 2.5}]), 12.5)

    def test_discounts(self):
        self.assertEqual(apply_discount([10, 20], 10), [9.0, 18.0])
        self.assertEqual(discounted_total([10, 20], 10, 0.1), 29.7)

    def test_summary(self):
        self.assertEqual(summary([{"price": 5}], [{"amount": 3}]), "cart: 6.00\ninvoice: 3.00\n")


if __name__ == "__main__":
    unittest.main()
