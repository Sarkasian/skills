"""Part `error-values`: CODES, error, is_error, code_of, first_error, to_number, to_text, format_value, parse_literal."""
import unittest

from sheet.errors import CODES, code_of, error, first_error, format_value, is_error, parse_literal, to_number, to_text


class ErrorValues(unittest.TestCase):
    def test_codes_and_error(self):
        self.assertEqual(tuple(CODES), ("#DIV/0!", "#VALUE!", "#NAME?", "#CYCLE!", "#PARSE!"))
        for code in CODES:
            self.assertEqual(error(code), (code,))
            self.assertIsInstance(error(code), tuple)
        for bad in ("#REF!", "DIV/0!", "", "#value!"):
            with self.assertRaises(ValueError, msg=bad):
                error(bad)

    def test_is_error_and_code_of(self):
        self.assertTrue(is_error(("#DIV/0!",)))
        self.assertTrue(is_error(("#CYCLE!",)))
        for other in (None, 0.0, "", "#DIV/0!", 1.0, [], ["#DIV/0!"]):
            self.assertFalse(is_error(other), repr(other))
        self.assertEqual(code_of(("#NAME?",)), "#NAME?")
        for other in (None, "#NAME?", 1.0):
            with self.assertRaises(ValueError, msg=repr(other)):
                code_of(other)

    def test_first_error(self):
        self.assertEqual(first_error([1.0, ("#DIV/0!",), ("#VALUE!",)]), ("#DIV/0!",))
        self.assertEqual(first_error([None, "x", ("#VALUE!",)]), ("#VALUE!",))
        self.assertIsNone(first_error([1.0, "x", None]))
        self.assertIsNone(first_error([]))

    def test_to_number(self):
        self.assertEqual(to_number(2.5), 2.5)
        self.assertEqual(to_number(None), 0.0)
        self.assertEqual(to_number("3"), 3.0)
        self.assertEqual(to_number(" -1.5 "), -1.5)
        self.assertEqual(to_number("1e3"), 1000.0)
        for text in ("abc", "", "  ", "1,5", "1 2"):
            self.assertEqual(to_number(text), ("#VALUE!",), repr(text))
        self.assertEqual(to_number(("#DIV/0!",)), ("#DIV/0!",))
        self.assertIsInstance(to_number("3"), float)
        self.assertIsInstance(to_number(None), float)

    def test_to_text(self):
        self.assertEqual(to_text("abc"), "abc")
        self.assertEqual(to_text(None), "")
        self.assertEqual(to_text(3.0), "3")
        self.assertEqual(to_text(-2.0), "-2")
        self.assertEqual(to_text(0.0), "0")
        self.assertEqual(to_text(2.5), "2.5")
        self.assertEqual(to_text(0.1), "0.1")
        self.assertEqual(to_text(1e21), "1000000000000000000000")
        self.assertEqual(to_text(("#NAME?",)), ("#NAME?",))

    def test_format_value(self):
        self.assertEqual(format_value(None), "")
        self.assertEqual(format_value("x"), "x")
        self.assertEqual(format_value(3.0), "3")
        self.assertEqual(format_value(2.5), "2.5")
        self.assertEqual(format_value(("#DIV/0!",)), "#DIV/0!")
        self.assertEqual(format_value(("#CYCLE!",)), "#CYCLE!")

    def test_parse_literal(self):
        self.assertIsNone(parse_literal(""))
        self.assertEqual(parse_literal("12"), 12.0)
        self.assertEqual(parse_literal(" 2.5 "), 2.5)
        self.assertEqual(parse_literal("-3"), -3.0)
        self.assertEqual(parse_literal("hello"), "hello")
        self.assertEqual(parse_literal(" hello "), " hello ")
        self.assertEqual(parse_literal("   "), "   ")
        self.assertEqual(parse_literal("#DIV/0!"), "#DIV/0!")
        self.assertEqual(parse_literal("1,5"), "1,5")
        self.assertIsInstance(parse_literal("12"), float)


if __name__ == "__main__":
    unittest.main()
