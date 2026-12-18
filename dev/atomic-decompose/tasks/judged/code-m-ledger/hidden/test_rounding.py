"""Part `rounding`: round_money, format_money, split_evenly."""
import unittest
from decimal import Decimal

from ledger.money import format_money, round_money, split_evenly


class RoundMoney(unittest.TestCase):
    def test_half_away_from_zero(self):
        for given, want in (("2.345", "2.35"), ("2.344", "2.34"), ("-2.345", "-2.35"), ("-2.344", "-2.34"), ("0.005", "0.01"),
                            ("1.995", "2.00"), ("2.5", "2.50")):
            got = round_money(Decimal(given))
            self.assertEqual(got, Decimal(want), given)
            self.assertEqual(str(got), want, given)

    def test_accepts_int_and_str(self):
        self.assertEqual(str(round_money(7)), "7.00")
        self.assertEqual(str(round_money("3.14159")), "3.14")
        self.assertIsInstance(round_money("1"), Decimal)


class FormatMoney(unittest.TestCase):
    def test_grouping_and_two_decimals(self):
        for given, want in (("1234.5", "1,234.50"), ("-1234567", "-1,234,567.00"), ("0", "0.00"), ("999.999", "1,000.00"),
                            ("100", "100.00"), ("-0.5", "-0.50"), ("12345678.9", "12,345,678.90")):
            self.assertEqual(format_money(Decimal(given)), want, given)

    def test_no_negative_zero(self):
        self.assertEqual(format_money(Decimal("-0.001")), "0.00")
        self.assertEqual(format_money(Decimal("-0")), "0.00")


class SplitEvenly(unittest.TestCase):
    def test_examples(self):
        self.assertEqual(split_evenly("10.00", 3), [Decimal("3.34"), Decimal("3.33"), Decimal("3.33")])
        self.assertEqual(split_evenly("-10.00", 3), [Decimal("-3.33"), Decimal("-3.33"), Decimal("-3.34")])

    def test_shares_add_up_and_differ_by_at_most_a_cent(self):
        for total, n in (("100", 7), ("0.05", 4), ("1", 1), ("12.34", 5), ("-7.77", 6), ("0", 3)):
            shares = split_evenly(total, n)
            self.assertEqual(len(shares), n, total)
            self.assertEqual(sum(shares), round_money(total), total)
            self.assertLessEqual(max(shares) - min(shares), Decimal("0.01"), total)
            self.assertEqual(shares, sorted(shares, reverse=True), total)
            for share in shares:
                self.assertIsInstance(share, Decimal)
                self.assertEqual(str(share), str(round_money(share)), total)

    def test_total_is_rounded_first(self):
        self.assertEqual(sum(split_evenly("10.005", 2)), Decimal("10.01"))

    def test_n_below_one(self):
        for n in (0, -2):
            with self.assertRaises(ValueError):
                split_evenly("10", n)


if __name__ == "__main__":
    unittest.main()
