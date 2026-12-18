"""Part `subtract`."""
import unittest

from intervals.subtract import subtract


def norm(result):
    return [tuple(p) for p in result]


class Subtract(unittest.TestCase):
    def test_hole_in_the_middle(self):
        self.assertEqual(norm(subtract([(1, 10)], [(3, 5)])), [(1, 3), (5, 10)])

    def test_everything_removed(self):
        self.assertEqual(norm(subtract([(1, 5)], [(1, 5)])), [])
        self.assertEqual(norm(subtract([(1, 5)], [(0, 9)])), [])

    def test_nothing_removed(self):
        self.assertEqual(norm(subtract([(1, 5)], [])), [(1, 5)])
        self.assertEqual(norm(subtract([(1, 5)], [(5, 7), (0, 1)])), [(1, 5)])

    def test_both_ends_cut(self):
        self.assertEqual(norm(subtract([(1, 5)], [(0, 2), (4, 9)])), [(2, 4)])

    def test_several_pieces_unsorted(self):
        self.assertEqual(norm(subtract([(10, 20), (0, 5)], [(3, 12), (15, 16)])), [(0, 3), (12, 15), (16, 20)])

    def test_empty_a(self):
        self.assertEqual(norm(subtract([], [(0, 5)])), [])

    def test_floats(self):
        self.assertEqual(norm(subtract([(0.0, 3.0)], [(1.5, 2.0)])), [(0.0, 1.5), (2.0, 3.0)])

    def test_invalid_pair(self):
        with self.assertRaises(ValueError):
            subtract([(0, 5)], [(4, 2)])


if __name__ == "__main__":
    unittest.main()
