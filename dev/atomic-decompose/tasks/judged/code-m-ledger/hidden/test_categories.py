"""Part `categories`: totals_by_category and largest_category on entries built here, so no file is read."""
import unittest
from decimal import Decimal

from ledger.categories import largest_category, totals_by_category


def entry(date, category, amount, description="x"):
    return {"date": date, "description": description, "category": category, "amount": Decimal(amount)}


ENTRIES = [entry("2024-01-05", "food", "82.40"), entry("2024-01-09", "rent", "950.00"), entry("2024-01-15", "travel", "23.5"),
           entry("2024-02-03", "food", "-34.99"), entry("2024-02-10", "rent", "950.00"), entry("2024-02-11", "food", "0.10")]


class Categories(unittest.TestCase):
    def test_totals_in_alphabetical_order(self):
        totals = totals_by_category(ENTRIES)
        self.assertEqual(list(totals), ["food", "rent", "travel"])
        self.assertEqual(totals, {"food": Decimal("47.51"), "rent": Decimal("1900.00"), "travel": Decimal("23.5")})

    def test_sums_are_decimals(self):
        totals = totals_by_category([entry("2024-01-01", "a", "0.10"), entry("2024-01-01", "a", "0.20")])
        self.assertIsInstance(totals["a"], Decimal)
        self.assertEqual(totals["a"], Decimal("0.30"))

    def test_plain_string_sort(self):
        totals = totals_by_category([entry("2024-01-01", "b", "1"), entry("2024-01-01", "B", "1"), entry("2024-01-01", "a", "1")])
        self.assertEqual(list(totals), ["B", "a", "b"])

    def test_empty(self):
        self.assertEqual(totals_by_category([]), {})
        self.assertIsNone(largest_category([]))

    def test_largest(self):
        self.assertEqual(tuple(largest_category(ENTRIES)), ("rent", Decimal("1900.00")))

    def test_largest_tie_goes_to_the_alphabetically_first(self):
        tied = [entry("2024-01-01", "zoo", "5"), entry("2024-01-01", "bar", "5"), entry("2024-01-01", "foo", "4")]
        self.assertEqual(tuple(largest_category(tied)), ("bar", Decimal("5")))


if __name__ == "__main__":
    unittest.main()
