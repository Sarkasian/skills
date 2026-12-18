"""Part `reject`: `row_problem(row)` alone, on rows built as lists, so no file is read."""
import unittest

from ledger.validation import row_problem


def problems(rows):
    return [row_problem(row) for row in rows]


class Reject(unittest.TestCase):
    def test_good_rows_give_none(self):
        for row in (["2024-01-05", "A", "x", "1"], ["2024-12-31", "B", "y", "-2.25"], [" 2024-02-29 ", " Leap ", " x ", " 0.07 "]):
            self.assertIsNone(row_problem(row), row)

    def test_wrong_number_of_fields(self):
        rows = [["2024-01-05", "A", "x", "1", "extra"], ["2024-01-05", "A", "x"], ["onlyone"], []]
        self.assertEqual(problems(rows), ["wrong number of fields"] * 4)

    def test_bad_dates(self):
        bad = ["2024-02-30", "2024-2-3", "2024/02/03", "20240203", "2023-02-29", "2024-13-01", "", "yesterday", "2024-01-05x"]
        self.assertEqual(problems([[d, "A", "x", "1"] for d in bad]), ["bad date"] * len(bad))
        self.assertIsNone(row_problem(["2024-02-29", "A", "x", "1"]))

    def test_missing_description_and_category(self):
        rows = [["2024-01-05", "", "x", "1"], ["2024-01-05", "   ", "x", "1"], ["2024-01-05", "A", "", "1"], ["2024-01-05", "A", "  ", "1"]]
        self.assertEqual(problems(rows), ["missing description"] * 2 + ["missing category"] * 2)

    def test_bad_amounts(self):
        bad = ["abc", "1,000", "1.234", ".5", "+3", "", "1.", "--1", "1e3", "$5", "1 0"]
        good = ["12", "12.5", "-3.00", "0.07", " 4 ", "-0.5", "007", "0", "-0"]
        self.assertEqual(problems([["2024-01-05", "A", "x", a] for a in bad]), ["bad amount"] * len(bad))
        self.assertEqual(problems([["2024-01-05", "A", "x", a] for a in good]), [None] * len(good))

    def test_first_applicable_reason_wins(self):
        rows = [["bad", "", "", ""], ["2024-01-05", "", "", ""], ["2024-01-05", "A", "", "nope"], ["x", "A", "x", "1", "extra"]]
        self.assertEqual(problems(rows), ["bad date", "missing description", "missing category", "wrong number of fields"])

    def test_row_is_not_changed(self):
        row = [" 2024-01-05 ", " A ", " x ", " 1 "]
        row_problem(row)
        self.assertEqual(row, [" 2024-01-05 ", " A ", " x ", " 1 "])


if __name__ == "__main__":
    unittest.main()
