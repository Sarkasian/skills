"""Part `fines`: fine_for, owed, charge, pay, waive, format_cents, debtors. States and loans are built by hand."""
import unittest

from library.fines import charge, debtors, fine_for, format_cents, owed, pay, waive


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def loan(due, returned=None):
    return {"book": "b1", "member": "m1", "out": "2024-01-01", "due": due, "returned": returned}


class Fines(unittest.TestCase):
    def test_fine_for_open_loan_counts_to_today(self):
        self.assertEqual(fine_for(loan("2024-01-15"), "2024-01-15"), 0)
        self.assertEqual(fine_for(loan("2024-01-15"), "2024-01-10"), 0)
        self.assertEqual(fine_for(loan("2024-01-15"), "2024-01-16"), 25)
        self.assertEqual(fine_for(loan("2024-01-15"), "2024-01-25"), 250)
        self.assertEqual(fine_for(loan("2024-01-15"), "2024-01-25", rate=10), 100)

    def test_fine_for_returned_loan_counts_to_the_return(self):
        self.assertEqual(fine_for(loan("2024-01-15", returned="2024-01-18"), "2024-06-01"), 75)
        self.assertEqual(fine_for(loan("2024-01-15", returned="2024-01-15"), "2024-06-01"), 0)
        self.assertEqual(fine_for(loan("2024-01-15", returned="2024-01-03"), "2024-06-01"), 0)

    def test_fine_is_capped(self):
        self.assertEqual(fine_for(loan("2024-01-15"), "2024-06-01"), 1000)
        self.assertEqual(fine_for(loan("2024-01-15"), "2024-06-01", cap=300), 300)
        self.assertEqual(fine_for(loan("2024-01-15"), "2024-02-24"), 1000)  # exactly 40 days
        self.assertEqual(fine_for(loan("2024-01-15"), "2024-02-23"), 975)

    def test_owed_and_charge(self):
        s = state()
        self.assertEqual(owed(s, "m1"), 0)
        self.assertEqual(charge(s, "m1", 25), 25)
        self.assertEqual(charge(s, "m1", 100), 125)
        self.assertEqual(s["fines"], {"m1": 125})
        self.assertEqual(owed(s, "m1"), 125)
        for cents in (0, -5, "25", 2.5, True):
            with self.assertRaises(ValueError, msg=repr(cents)):
                charge(s, "m1", cents)
        self.assertEqual(s["fines"], {"m1": 125})

    def test_pay(self):
        s = state(fines={"m1": 125, "m2": 50})
        self.assertEqual(pay(s, "m1", 25), 100)
        self.assertEqual(s["fines"]["m1"], 100)
        with self.assertRaises(ValueError):
            pay(s, "m1", 101)
        with self.assertRaises(ValueError):
            pay(s, "m3", 1)
        for cents in (0, -5, "25", 2.5):
            with self.assertRaises(ValueError, msg=repr(cents)):
                pay(s, "m1", cents)
        self.assertEqual(pay(s, "m1", 100), 0)
        self.assertEqual(s["fines"], {"m2": 50})

    def test_waive(self):
        s = state(fines={"m1": 125, "m2": 50})
        self.assertEqual(waive(s, "m1"), 125)
        self.assertEqual(waive(s, "m1"), 0)
        self.assertEqual(waive(s, "m9"), 0)
        self.assertEqual(s["fines"], {"m2": 50})

    def test_format_cents(self):
        for cents, want in ((25, "0.25"), (1250, "12.50"), (0, "0.00"), (-5, "-0.05"), (5, "0.05"), (100, "1.00"),
                            (123456789, "1234567.89"), (-1250, "-12.50")):
            self.assertEqual(format_cents(cents), want, cents)

    def test_debtors(self):
        s = state(fines={"m2": 50, "m1": 125, "m3": 125, "m0": 1})
        self.assertEqual([tuple(p) for p in debtors(s)], [("m1", 125), ("m3", 125), ("m2", 50), ("m0", 1)])
        self.assertEqual(debtors(state()), [])


if __name__ == "__main__":
    unittest.main()
