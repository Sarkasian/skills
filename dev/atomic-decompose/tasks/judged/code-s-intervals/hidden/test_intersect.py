"""Part `intersect`."""
import unittest

from intervals.intersect import intersect


def norm(result):
    return [tuple(p) for p in result]


class Intersect(unittest.TestCase):
    def test_simple_overlap(self):
        self.assertEqual(norm(intersect([(1, 5)], [(3, 8)])), [(3, 5)])

    def test_touching_is_empty(self):
        self.assertEqual(norm(intersect([(1, 3)], [(3, 5)])), [])

    def test_several_pieces(self):
        self.assertEqual(norm(intersect([(0, 10)], [(1, 2), (4, 6)])), [(1, 2), (4, 6)])
        self.assertEqual(norm(intersect([(1, 2), (4, 6)], [(0, 10)])), [(1, 2), (4, 6)])

    def test_unsorted_and_overlapping_inputs(self):
        self.assertEqual(norm(intersect([(6, 9), (0, 4), (2, 5)], [(3, 7), (8, 8)])), [(3, 5), (6, 7)])

    def test_disjoint_and_empty(self):
        self.assertEqual(norm(intersect([(0, 1)], [(2, 3)])), [])
        self.assertEqual(norm(intersect([], [(2, 3)])), [])
        self.assertEqual(norm(intersect([(2, 3)], [])), [])

    def test_floats(self):
        self.assertEqual(norm(intersect([(0.5, 2.5)], [(1.5, 3.0)])), [(1.5, 2.5)])

    def test_invalid_pair_in_either_argument(self):
        with self.assertRaises(ValueError):
            intersect([(2, 1)], [(0, 5)])
        with self.assertRaises(ValueError):
            intersect([(0, 5)], [(2, 1)])


if __name__ == "__main__":
    unittest.main()
