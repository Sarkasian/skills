import unittest

from basket.cart import cart_total
from basket.pricing import compute_total


class T(unittest.TestCase):
    def test_compute_total(self):
        self.assertEqual(compute_total([10, 20], 0.1), 33.0)

    def test_cart(self):
        self.assertEqual(cart_total([{"price": 5}]), 6.0)


if __name__ == "__main__":
    unittest.main()
