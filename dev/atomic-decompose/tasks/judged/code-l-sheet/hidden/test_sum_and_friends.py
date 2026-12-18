"""Part `sum-and-friends`: aggregate over flat value lists built here; error values are plain one-tuples."""
import unittest

from sheet.aggregate import NAMES, aggregate

DIV = ("#DIV/0!",)
VAL = ("#VALUE!",)


class SumAndFriends(unittest.TestCase):
    def test_names(self):
        self.assertEqual(tuple(NAMES), ("SUM", "COUNT", "COUNTA", "AVERAGE", "MIN", "MAX", "PRODUCT"))
        self.assertEqual(aggregate("TOTAL", [1.0]), ("#NAME?",))
        self.assertEqual(aggregate("sum", [1.0]), ("#NAME?",))

    def test_sum(self):
        self.assertEqual(aggregate("SUM", [1.0, 2.5, 3.0]), 6.5)
        self.assertEqual(aggregate("SUM", []), 0.0)
        self.assertEqual(aggregate("SUM", [None, "7", "abc", 2.0]), 2.0)  # texts are ignored, not converted
        self.assertIsInstance(aggregate("SUM", []), float)
        self.assertIsInstance(aggregate("SUM", [1.0]), float)

    def test_count_and_counta(self):
        values = [1.0, "x", None, 2.0, "", 0.0]
        self.assertEqual(aggregate("COUNT", values), 3.0)
        self.assertEqual(aggregate("COUNTA", values), 5.0)
        self.assertEqual(aggregate("COUNT", []), 0.0)
        self.assertEqual(aggregate("COUNTA", [None, None]), 0.0)
        self.assertIsInstance(aggregate("COUNT", values), float)

    def test_average(self):
        self.assertEqual(aggregate("AVERAGE", [1.0, 2.0, 6.0]), 3.0)
        self.assertEqual(aggregate("AVERAGE", [1.0, "x", None, 2.0]), 1.5)
        self.assertEqual(aggregate("AVERAGE", []), DIV)
        self.assertEqual(aggregate("AVERAGE", ["1", None]), DIV)

    def test_min_max(self):
        values = [3.0, -1.5, "zzz", None, 2.0]
        self.assertEqual(aggregate("MIN", values), -1.5)
        self.assertEqual(aggregate("MAX", values), 3.0)
        self.assertEqual(aggregate("MIN", []), 0.0)
        self.assertEqual(aggregate("MAX", ["a", None]), 0.0)
        self.assertEqual(aggregate("MIN", [5.0]), 5.0)

    def test_product(self):
        self.assertEqual(aggregate("PRODUCT", [2.0, 3.0, 0.5]), 3.0)
        self.assertEqual(aggregate("PRODUCT", [2.0, "x", None]), 2.0)
        self.assertEqual(aggregate("PRODUCT", []), 0.0)
        self.assertEqual(aggregate("PRODUCT", [None, "3"]), 0.0)
        self.assertEqual(aggregate("PRODUCT", [4.0, 0.0]), 0.0)

    def test_first_error_wins(self):
        for name in NAMES:
            self.assertEqual(aggregate(name, [1.0, DIV, VAL]), DIV, name)
            self.assertEqual(aggregate(name, [VAL, 2.0, DIV]), VAL, name)
            self.assertEqual(aggregate(name, [None, "x", ("#CYCLE!",)]), ("#CYCLE!",), name)


if __name__ == "__main__":
    unittest.main()
