"""Part `arithmetic`: negate and binary on values built here; error values are plain one-tuples."""
import unittest

from sheet.arith import binary, negate

DIV = ("#DIV/0!",)
VAL = ("#VALUE!",)
NAME = ("#NAME?",)


class Arithmetic(unittest.TestCase):
    def test_negate(self):
        self.assertEqual(negate(2.0), -2.0)
        self.assertEqual(negate(-2.5), 2.5)
        self.assertEqual(negate(None), 0.0)
        self.assertEqual(negate(" 3 "), -3.0)
        self.assertEqual(negate("abc"), VAL)
        self.assertEqual(negate(DIV), DIV)
        self.assertIsInstance(negate("3"), float)

    def test_plus_minus_times(self):
        self.assertEqual(binary("+", 1.0, 2.0), 3.0)
        self.assertEqual(binary("-", 1.0, 2.5), -1.5)
        self.assertEqual(binary("*", 1.5, 4.0), 6.0)
        self.assertEqual(binary("+", None, None), 0.0)
        self.assertEqual(binary("+", "2", 3.0), 5.0)
        self.assertEqual(binary("*", " 2 ", "3.5"), 7.0)
        self.assertEqual(binary("-", None, 4.0), -4.0)
        for op in ("+", "-", "*", "/", "^"):
            self.assertIsInstance(binary(op, 2.0, 3.0), float, op)

    def test_divide(self):
        self.assertEqual(binary("/", 7.0, 2.0), 3.5)
        self.assertEqual(binary("/", 1.0, 0.0), DIV)
        self.assertEqual(binary("/", 0.0, 0.0), DIV)
        self.assertEqual(binary("/", 1.0, None), DIV)
        self.assertEqual(binary("/", 1.0, "0"), DIV)
        self.assertEqual(binary("/", None, 5.0), 0.0)

    def test_power(self):
        self.assertEqual(binary("^", 2.0, 3.0), 8.0)
        self.assertEqual(binary("^", 2.0, -1.0), 0.5)
        self.assertEqual(binary("^", 4.0, 0.5), 2.0)
        self.assertEqual(binary("^", 0.0, 0.0), 1.0)
        self.assertEqual(binary("^", -8.0, 0.5), VAL)
        self.assertEqual(binary("^", 10.0, 400.0), VAL)
        self.assertEqual(binary("^", -2.0, 2.0), 4.0)
        self.assertEqual(binary("^", 0.0, -1.0), VAL)

    def test_conversion_errors_left_first(self):
        self.assertEqual(binary("+", "abc", 1.0), VAL)
        self.assertEqual(binary("+", 1.0, "abc"), VAL)
        self.assertEqual(binary("*", "", 1.0), VAL)
        self.assertEqual(binary("/", "x", 0.0), VAL)  # left conversion before the division
        self.assertEqual(binary("+", "1,5", 1.0), VAL)

    def test_errors_propagate_left_first(self):
        self.assertEqual(binary("+", DIV, 1.0), DIV)
        self.assertEqual(binary("+", 1.0, NAME), NAME)
        self.assertEqual(binary("+", DIV, NAME), DIV)
        self.assertEqual(binary("&", DIV, "x"), DIV)
        self.assertEqual(binary("=", "x", VAL), VAL)
        self.assertEqual(binary("/", DIV, 0.0), DIV)

    def test_concatenation(self):
        self.assertEqual(binary("&", "a", "b"), "ab")
        self.assertEqual(binary("&", "n=", 3.0), "n=3")
        self.assertEqual(binary("&", 2.5, None), "2.5")
        self.assertEqual(binary("&", -2.0, 0.1), "-20.1")
        self.assertEqual(binary("&", None, None), "")
        self.assertEqual(binary("&", 1e21, ""), "1000000000000000000000")

    def test_comparisons(self):
        self.assertEqual(binary("<", 1.0, 2.0), 1.0)
        self.assertEqual(binary("<", 2.0, 1.0), 0.0)
        self.assertEqual(binary("=", 2.0, 2.0), 1.0)
        self.assertEqual(binary("<>", 2.0, 2.0), 0.0)
        self.assertEqual(binary("<=", 2.0, 2.0), 1.0)
        self.assertEqual(binary(">=", 1.0, 2.0), 0.0)
        self.assertEqual(binary(">", "3", 2.0), 1.0)  # a text is greater than a number, whatever it says
        self.assertEqual(binary("<", 1.0, "0"), 1.0)
        self.assertEqual(binary("<>", "1", 1.0), 1.0)
        self.assertEqual(binary("=", "1", 1.0), 0.0)
        self.assertEqual(binary("=", None, 0.0), 1.0)
        self.assertEqual(binary("<", None, "a"), 1.0)
        self.assertEqual(binary("=", "Abc", "aBC"), 1.0)
        self.assertEqual(binary("<", "apple", "Banana"), 1.0)
        self.assertEqual(binary(">", "b", "A"), 1.0)
        self.assertEqual(binary("=", "", None), 0.0)
        for op in ("=", "<>", "<", "<=", ">", ">="):
            self.assertIsInstance(binary(op, 1.0, 2.0), float, op)

    def test_unknown_operator(self):
        for op in ("%", "**", "and", ""):
            with self.assertRaises(ValueError, msg=op):
                binary(op, 1.0, 2.0)


if __name__ == "__main__":
    unittest.main()
