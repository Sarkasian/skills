"""Part `report`. The report is built from the totals and format_money, so those parts have to work for its text to
come out; the entries are built here and no file is read."""
import unittest
from decimal import Decimal

from ledger.report import report


def entry(date, category, amount):
    return {"date": date, "description": "d", "category": category, "amount": Decimal(amount)}


class Report(unittest.TestCase):
    def test_example(self):
        entries = [entry("2024-01-09", "rent", "400.00"), entry("2024-01-05", "food", "100.00"),
                   entry("2024-02-10", "rent", "434.50"), entry("2024-02-01", "food", "300.00")]
        self.assertEqual(report(entries),
                         "Entries: 4 (2024-01-05 to 2024-02-10)\n"
                         "Total: 1,234.50\n"
                         "\n"
                         "By category:\n"
                         "  food: 400.00\n"
                         "  rent: 834.50\n"
                         "\n"
                         "By month:\n"
                         "  2024-01: 500.00\n"
                         "  2024-02: 734.50\n")

    def test_one_entry(self):
        self.assertEqual(report([entry("2024-07-04", "misc", "5")]),
                         "Entries: 1 (2024-07-04 to 2024-07-04)\nTotal: 5.00\n\nBy category:\n  misc: 5.00\n\nBy month:\n  2024-07: 5.00\n")

    def test_negative_amounts(self):
        entries = [entry("2024-03-01", "a", "-12.5"), entry("2024-03-02", "a", "2.5")]
        self.assertEqual(report(entries),
                         "Entries: 2 (2024-03-01 to 2024-03-02)\nTotal: -10.00\n\nBy category:\n  a: -10.00\n\nBy month:\n  2024-03: -10.00\n")

    def test_no_entries(self):
        self.assertEqual(report([]), "No entries.\n")


if __name__ == "__main__":
    unittest.main()
