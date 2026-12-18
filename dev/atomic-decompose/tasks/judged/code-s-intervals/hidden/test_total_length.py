"""Part `total-length`."""
import unittest

from intervals.length import total_length


class TotalLength(unittest.TestCase):
    def test_overlap_counted_once(self):
        self.assertEqual(total_length([(1, 3), (2, 5)]), 4)
        self.assertEqual(total_length([(0, 1), (0, 1)]), 1)

    def test_disjoint_add_up(self):
        self.assertEqual(total_length([(5, 8), (0, 2)]), 5)

    def test_contained_and_empty_intervals(self):
        self.assertEqual(total_length([(0, 10), (2, 3), (4, 4)]), 10)

    def test_empty_list(self):
        self.assertEqual(total_length([]), 0)

    def test_floats(self):
        self.assertEqual(total_length([(0.5, 2)]), 1.5)
        self.assertAlmostEqual(total_length([(0.25, 1.0), (0.5, 1.75)]), 1.5)

    def test_integers_stay_integers(self):
        self.assertIsInstance(total_length([(1, 4), (6, 7)]), int)

    def test_invalid_pair(self):
        with self.assertRaises(ValueError):
            total_length([(3, 1)])


if __name__ == "__main__":
    unittest.main()
