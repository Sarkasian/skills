"""Part `cell-names`: column_number, column_letters, parse_name, make_name, is_name."""
import unittest

from sheet.names import column_letters, column_number, is_name, make_name, parse_name

PAIRS = (("A", 1), ("B", 2), ("Z", 26), ("AA", 27), ("AZ", 52), ("BA", 53), ("ZZ", 702), ("AAA", 703), ("XFD", 16384))


class CellNames(unittest.TestCase):
    def test_column_number(self):
        for letters, number in PAIRS:
            self.assertEqual(column_number(letters), number, letters)
        self.assertEqual(column_number("aa"), 27)
        self.assertEqual(column_number("Ba"), 53)

    def test_column_number_refusals(self):
        for bad in ("", "A1", "1", "A B", " A", "-", None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                column_number(bad)

    def test_column_letters(self):
        for letters, number in PAIRS:
            self.assertEqual(column_letters(number), letters, number)
        for bad in (0, -1, 1.0, "A", True):
            with self.assertRaises(ValueError, msg=repr(bad)):
                column_letters(bad)

    def test_parse_name(self):
        self.assertEqual(parse_name("A1"), (1, 1))
        self.assertEqual(parse_name("b12"), (2, 12))
        self.assertEqual(parse_name("ZZ99"), (702, 99))
        self.assertEqual(parse_name("aaa1000"), (703, 1000))
        got = parse_name("C7")
        self.assertIsInstance(got[0], int)
        self.assertIsInstance(got[1], int)

    def test_parse_name_refusals(self):
        for bad in ("A0", "A01", "1A", "A", "AAAA1", "A1 ", " A1", "A 1", "", "A1:B2", "A-1", "A1.5", "$A$1", 7, None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                parse_name(bad)

    def test_make_name(self):
        self.assertEqual(make_name(1, 1), "A1")
        self.assertEqual(make_name(2, 12), "B12")
        self.assertEqual(make_name(702, 99), "ZZ99")
        self.assertEqual(make_name(703, 1000), "AAA1000")
        for col, row in ((0, 1), (1, 0), (-1, 1), (1, -1), (1.0, 1), (1, "1"), (True, 1)):
            with self.assertRaises(ValueError, msg=repr((col, row))):
                make_name(col, row)

    def test_round_trip_and_is_name(self):
        for col in (1, 26, 27, 52, 53, 702, 703, 5000):
            for row in (1, 9, 10, 12345):
                self.assertEqual(parse_name(make_name(col, row)), (col, row))
        for good in ("A1", "zz99", "AAA1000", "Q7"):
            self.assertTrue(is_name(good), good)
        for bad in ("A0", "A", "1", "", "A1 ", "AAAA1", "SUM", None, 3, ("A1",)):
            self.assertFalse(is_name(bad), repr(bad))


if __name__ == "__main__":
    unittest.main()
