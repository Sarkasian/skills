"""Part `pagination`: `page`. The defect: page 1 returns the second page."""
import unittest

from shop.pagination import page

ROWS = list(range(1, 11))


class Page(unittest.TestCase):
    def test_pages_are_counted_from_one(self):
        self.assertEqual(page(ROWS, 1, 3), [1, 2, 3])
        self.assertEqual(page(ROWS, 2, 3), [4, 5, 6])
        self.assertEqual(page(ROWS, 4, 3), [10])

    def test_default_size_is_twenty(self):
        self.assertEqual(page(list(range(50)), 1), list(range(20)))
        self.assertEqual(page(list(range(50)), 3), list(range(40, 50)))

    def test_past_the_end_is_empty(self):
        self.assertEqual(page(ROWS, 5, 3), [])
        self.assertEqual(page([], 1), [])

    def test_bad_number_or_size(self):
        for number, size in ((0, 3), (-1, 3), (1, 0), (1, -2)):
            with self.assertRaises(ValueError, msg=(number, size)):
                page(ROWS, number, size)


if __name__ == "__main__":
    unittest.main()
