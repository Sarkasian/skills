"""Part `currency`: `currency_code`. The defect: the default for a missing code is the wrong currency."""
import unittest

from shop.currency import currency_code


class CurrencyCode(unittest.TestCase):
    def test_allowed_codes_in_any_case(self):
        self.assertEqual(currency_code({"code": "EUR"}), "EUR")
        self.assertEqual(currency_code({"code": "usd"}), "USD")
        self.assertEqual(currency_code({"code": "Gbp"}), "GBP")

    def test_other_codes_are_refused(self):
        for code in ("CHF", "eur ", "", "E"):
            with self.assertRaises(ValueError, msg=repr(code)):
                currency_code({"code": code})

    def test_missing_code_is_eur(self):
        self.assertEqual(currency_code({}), "EUR")
        self.assertEqual(currency_code({"page": "2"}), "EUR")


if __name__ == "__main__":
    unittest.main()
