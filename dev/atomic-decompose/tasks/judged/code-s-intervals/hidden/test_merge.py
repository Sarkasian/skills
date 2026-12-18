"""Part `merge`."""
import unittest

from intervals.merge import merge


def norm(result):
    return [tuple(p) for p in result]


class Merge(unittest.TestCase):
    def test_overlapping_and_unsorted(self):
        self.assertEqual(norm(merge([(5, 7), (1, 3), (2, 4), (7, 7)])), [(1, 4), (5, 7)])

    def test_touching_intervals_become_one(self):
        self.assertEqual(norm(merge([(1, 3), (3, 5)])), [(1, 5)])
        self.assertEqual(norm(merge([(3, 5), (1, 3), (5, 6)])), [(1, 6)])

    def test_contained_and_repeated(self):
        self.assertEqual(norm(merge([(1, 10), (2, 3), (1, 10)])), [(1, 10)])

    def test_empty_intervals_and_empty_list(self):
        self.assertEqual(norm(merge([(2, 2)])), [])
        self.assertEqual(norm(merge([])), [])
        self.assertEqual(norm(merge([(2, 2), (4, 6)])), [(4, 6)])

    def test_disjoint_stay_apart_in_order(self):
        self.assertEqual(norm(merge([(8, 9), (0, 1), (4, 5)])), [(0, 1), (4, 5), (8, 9)])

    def test_floats_and_lists_as_pairs(self):
        self.assertEqual(norm(merge([[0.5, 1.5], [1.0, 2.5]])), [(0.5, 2.5)])

    def test_invalid_pair(self):
        with self.assertRaises(ValueError):
            merge([(1, 2), (5, 4)])

    def test_input_is_not_changed(self):
        given = [(5, 7), (1, 3)]
        merge(given)
        self.assertEqual(given, [(5, 7), (1, 3)])


if __name__ == "__main__":
    unittest.main()
