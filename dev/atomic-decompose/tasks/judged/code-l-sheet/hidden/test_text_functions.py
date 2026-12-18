"""Part `text-functions`: text_function and COUNTS; values built here, error values plain one-tuples."""
import unittest

from sheet.text import COUNTS, text_function

DIV = ("#DIV/0!",)
VAL = ("#VALUE!",)
NAME = ("#NAME?",)


class TextFunctions(unittest.TestCase):
    def test_counts_and_unknown(self):
        self.assertEqual(COUNTS, {"LEN": (1, 1), "UPPER": (1, 1), "LOWER": (1, 1), "TRIM": (1, 1), "LEFT": (1, 2), "RIGHT": (1, 2),
                                  "MID": (3, 3), "CONCAT": (0, None), "REPT": (2, 2)})
        self.assertEqual(text_function("PROPER", ["x"]), NAME)
        self.assertEqual(text_function("len", ["x"]), NAME)

    def test_len_upper_lower(self):
        self.assertEqual(text_function("LEN", ["hello"]), 5.0)
        self.assertEqual(text_function("LEN", [""]), 0.0)
        self.assertEqual(text_function("LEN", [None]), 0.0)
        self.assertEqual(text_function("LEN", [12.5]), 4.0)
        self.assertEqual(text_function("LEN", [3.0]), 1.0)
        self.assertIsInstance(text_function("LEN", ["a"]), float)
        self.assertEqual(text_function("UPPER", ["Hi there"]), "HI THERE")
        self.assertEqual(text_function("LOWER", ["Hi There"]), "hi there")
        self.assertEqual(text_function("UPPER", [2.0]), "2")
        self.assertEqual(text_function("LOWER", [None]), "")

    def test_trim(self):
        self.assertEqual(text_function("TRIM", ["  a   b \t c  "]), "a b c")
        self.assertEqual(text_function("TRIM", ["abc"]), "abc")
        self.assertEqual(text_function("TRIM", ["   "]), "")
        self.assertEqual(text_function("TRIM", [None]), "")

    def test_left_right(self):
        self.assertEqual(text_function("LEFT", ["hello"]), "h")
        self.assertEqual(text_function("LEFT", ["hello", 3.0]), "hel")
        self.assertEqual(text_function("LEFT", ["hello", 10.0]), "hello")
        self.assertEqual(text_function("LEFT", ["hello", 0.0]), "")
        self.assertEqual(text_function("LEFT", ["hello", "2"]), "he")
        self.assertEqual(text_function("RIGHT", ["hello"]), "o")
        self.assertEqual(text_function("RIGHT", ["hello", 3.0]), "llo")
        self.assertEqual(text_function("RIGHT", ["hello", 10.0]), "hello")
        self.assertEqual(text_function("RIGHT", ["hello", 0.0]), "")
        self.assertEqual(text_function("LEFT", [12345.0, 2.0]), "12")
        for n in (-1.0, 1.5, "abc"):
            self.assertEqual(text_function("LEFT", ["hello", n]), VAL, n)
            self.assertEqual(text_function("RIGHT", ["hello", n]), VAL, n)

    def test_mid(self):
        self.assertEqual(text_function("MID", ["hello", 2.0, 3.0]), "ell")
        self.assertEqual(text_function("MID", ["hello", 1.0, 1.0]), "h")
        self.assertEqual(text_function("MID", ["hello", 4.0, 10.0]), "lo")
        self.assertEqual(text_function("MID", ["hello", 9.0, 2.0]), "")
        self.assertEqual(text_function("MID", ["hello", 2.0, 0.0]), "")
        self.assertEqual(text_function("MID", ["hello", "2", "2"]), "el")
        self.assertEqual(text_function("MID", ["hello", 0.0, 2.0]), VAL)
        self.assertEqual(text_function("MID", ["hello", 1.5, 2.0]), VAL)
        self.assertEqual(text_function("MID", ["hello", 1.0, -1.0]), VAL)

    def test_concat_and_rept(self):
        self.assertEqual(text_function("CONCAT", ["a", "b", "c"]), "abc")
        self.assertEqual(text_function("CONCAT", []), "")
        self.assertEqual(text_function("CONCAT", ["n=", 3.0, None, 2.5]), "n=32.5")
        self.assertEqual(text_function("REPT", ["ab", 3.0]), "ababab")
        self.assertEqual(text_function("REPT", ["ab", 0.0]), "")
        self.assertEqual(text_function("REPT", [1.0, 2.0]), "11")
        self.assertEqual(text_function("REPT", ["ab", -1.0]), VAL)
        self.assertEqual(text_function("REPT", ["ab", 1.5]), VAL)

    def test_wrong_number_of_arguments(self):
        self.assertEqual(text_function("LEN", []), VAL)
        self.assertEqual(text_function("LEN", ["a", "b"]), VAL)
        self.assertEqual(text_function("LEFT", ["a", 1.0, 2.0]), VAL)
        self.assertEqual(text_function("MID", ["a", 1.0]), VAL)
        self.assertEqual(text_function("REPT", ["a"]), VAL)
        self.assertEqual(text_function("UPPER", [DIV, "x"]), VAL)  # the count is checked before the arguments

    def test_errors_propagate_first_in_order(self):
        self.assertEqual(text_function("LEN", [DIV]), DIV)
        self.assertEqual(text_function("LEFT", ["abc", DIV]), DIV)
        self.assertEqual(text_function("MID", [VAL, DIV, 1.0]), VAL)
        self.assertEqual(text_function("CONCAT", ["a", NAME, DIV]), NAME)
        self.assertEqual(text_function("REPT", ["ab", VAL]), VAL)
        self.assertEqual(text_function("LEFT", ["abc", ("#CYCLE!",)]), ("#CYCLE!",))


if __name__ == "__main__":
    unittest.main()
