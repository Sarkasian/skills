"""Part `refunds`: `refund_cents`. The defect: halves are rounded to the even neighbour, not up."""
import unittest

from shop.refunds import refund_cents


class RefundCents(unittest.TestCase):
    def test_whole_results(self):
        self.assertEqual(refund_cents(1000, 10), 100)
        self.assertEqual(refund_cents(1000, 12.5), 125)
        self.assertEqual(refund_cents(0, 50), 0)
        self.assertEqual(refund_cents(999, 0), 0)
        self.assertEqual(refund_cents(999, 100), 999)

    def test_results_are_ints(self):
        self.assertIsInstance(refund_cents(1000, 12.5), int)
        self.assertIsInstance(refund_cents(1000, 10), int)

    def test_halves_round_up(self):
        self.assertEqual(refund_cents(250, 1), 3)
        self.assertEqual(refund_cents(450, 1), 5)
        self.assertEqual(refund_cents(150, 1), 2)
        self.assertEqual(refund_cents(350, 1), 4)
        self.assertEqual(refund_cents(999, 50), 500)
        self.assertEqual(refund_cents(5, 10), 1)

    def test_other_fractions(self):
        self.assertEqual(refund_cents(333, 10), 33)
        self.assertEqual(refund_cents(337, 10), 34)

    def test_refusals(self):
        for amount, percent in ((-1, 10), (10.0, 10), ("10", 10), (True, 10), (100, -1), (100, 101)):
            with self.assertRaises(ValueError, msg=(amount, percent)):
                refund_cents(amount, percent)


if __name__ == "__main__":
    unittest.main()
