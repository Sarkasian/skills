"""Part `months`: totals_by_month and largest_month on entries built here, so no file is read."""
import unittest
from decimal import Decimal

from ledger.months import largest_month, totals_by_month


def entry(date, amount, category="x"):
    return {"date": date, "description": "d", "category": category, "amount": Decimal(amount)}


ENTRIES = [entry("2024-03-05", "10.00"), entry("2024-01-09", "950.00"), entry("2023-12-15", "23.5"),
           entry("2024-01-03", "-34.99"), entry("2024-03-10", "5.25")]


class Months(unittest.TestCase):
    def test_totals_in_ascending_order(self):
        totals = totals_by_month(ENTRIES)
        self.assertEqual(list(totals), ["2023-12", "2024-01", "2024-03"])
        self.assertEqual(totals, {"2023-12": Decimal("23.5"), "2024-01": Decimal("915.01"), "2024-03": Decimal("15.25")})

    def test_sums_are_decimals(self):
        totals = totals_by_month([entry("2024-05-01", "0.10"), entry("2024-05-31", "0.20")])
        self.assertIsInstance(totals["2024-05"], Decimal)
        self.assertEqual(totals["2024-05"], Decimal("0.30"))

    def test_empty(self):
        self.assertEqual(totals_by_month([]), {})
        self.assertIsNone(largest_month([]))

    def test_largest(self):
        self.assertEqual(tuple(largest_month(ENTRIES)), ("2024-01", Decimal("915.01")))

    def test_largest_tie_goes_to_the_earliest(self):
        tied = [entry("2024-06-01", "5"), entry("2024-02-01", "5"), entry("2024-04-01", "4")]
        self.assertEqual(tuple(largest_month(tied)), ("2024-02", Decimal("5")))


if __name__ == "__main__":
    unittest.main()
