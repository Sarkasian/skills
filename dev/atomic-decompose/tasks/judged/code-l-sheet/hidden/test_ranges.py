"""Part `ranges`: normalize, size, expand, contains, intersect, offset on (column, row) pairs."""
import unittest

from sheet.ranges import contains, expand, intersect, normalize, offset, size


class Ranges(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize((1, 1), (3, 2)), ((1, 1), (3, 2)))
        self.assertEqual(normalize((3, 2), (1, 1)), ((1, 1), (3, 2)))
        self.assertEqual(normalize((1, 5), (4, 2)), ((1, 2), (4, 5)))
        self.assertEqual(normalize((2, 2), (2, 2)), ((2, 2), (2, 2)))

    def test_size(self):
        self.assertEqual(size((1, 1), (3, 2)), (2, 3))
        self.assertEqual(size((3, 2), (1, 1)), (2, 3))
        self.assertEqual(size((2, 2), (2, 2)), (1, 1))
        self.assertEqual(size((1, 1), (1, 10)), (10, 1))

    def test_expand_row_by_row(self):
        self.assertEqual(expand((1, 1), (2, 2)), [(1, 1), (2, 1), (1, 2), (2, 2)])
        self.assertEqual(expand((2, 2), (1, 1)), [(1, 1), (2, 1), (1, 2), (2, 2)])
        self.assertEqual(expand((1, 1), (1, 3)), [(1, 1), (1, 2), (1, 3)])
        self.assertEqual(expand((1, 1), (3, 1)), [(1, 1), (2, 1), (3, 1)])
        self.assertEqual(expand((5, 5), (5, 5)), [(5, 5)])
        self.assertEqual(len(expand((1, 1), (10, 20))), 200)

    def test_contains(self):
        self.assertTrue(contains((1, 1), (3, 3), (2, 2)))
        self.assertTrue(contains((3, 3), (1, 1), (1, 1)))
        self.assertTrue(contains((1, 1), (3, 3), (3, 3)))
        self.assertFalse(contains((1, 1), (3, 3), (4, 2)))
        self.assertFalse(contains((1, 1), (3, 3), (2, 0)))
        self.assertFalse(contains((2, 2), (3, 3), (1, 1)))

    def test_intersect(self):
        self.assertEqual(intersect((1, 1), (3, 3), (2, 2), (5, 5)), ((2, 2), (3, 3)))
        self.assertEqual(intersect((5, 5), (2, 2), (3, 3), (1, 1)), ((2, 2), (3, 3)))
        self.assertEqual(intersect((1, 1), (2, 2), (2, 2), (4, 4)), ((2, 2), (2, 2)))
        self.assertIsNone(intersect((1, 1), (2, 2), (3, 3), (4, 4)))
        self.assertIsNone(intersect((1, 1), (2, 5), (3, 1), (4, 5)))
        self.assertEqual(intersect((1, 1), (5, 5), (2, 2), (3, 3)), ((2, 2), (3, 3)))

    def test_offset(self):
        self.assertEqual(offset((1, 1), (2, 2), 1, 0), ((1, 2), (2, 3)))
        self.assertEqual(offset((1, 1), (2, 2), 0, 3), ((4, 1), (5, 2)))
        self.assertEqual(offset((3, 3), (2, 2), -1, -1), ((1, 1), (2, 2)))
        self.assertEqual(offset((1, 1), (2, 2), 0, 0), ((1, 1), (2, 2)))
        for rows, cols in ((-1, 0), (0, -1), (-5, 2)):
            with self.assertRaises(ValueError, msg=repr((rows, cols))):
                offset((1, 1), (2, 2), rows, cols)


if __name__ == "__main__":
    unittest.main()
