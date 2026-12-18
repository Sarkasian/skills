"""Part `due-dates`: due_date, days_late, overdue_loans, renew. States and loans are built by hand."""
import unittest

from library.due import days_late, due_date, overdue_loans, renew


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def loan(book_id, member_id, due, returned=None, out="2024-01-01"):
    return {"book": book_id, "member": member_id, "out": out, "due": due, "returned": returned}


class DueDates(unittest.TestCase):
    def test_due_date_adds_days(self):
        self.assertEqual(due_date("2024-03-04"), "2024-03-18")  # Monday + 14 = Monday
        self.assertEqual(due_date("2024-03-04", 1), "2024-03-05")
        self.assertEqual(due_date("2024-12-24", 10), "2025-01-03")  # crosses the year, lands on a Friday

    def test_due_date_skips_weekends(self):
        self.assertEqual(due_date("2024-03-02"), "2024-03-18")  # Saturday + 14 = Saturday -> Monday
        self.assertEqual(due_date("2024-03-03"), "2024-03-18")  # Sunday + 14 = Sunday -> Monday
        self.assertEqual(due_date("2024-03-01", 1), "2024-03-04")  # Friday + 1 = Saturday -> Monday

    def test_due_date_skips_closed_days(self):
        self.assertEqual(due_date("2024-03-04", 14, closed=["2024-03-18"]), "2024-03-19")
        self.assertEqual(due_date("2024-03-04", 14, closed=("2024-03-18", "2024-03-19")), "2024-03-20")
        self.assertEqual(due_date("2024-03-01", 14, closed={"2024-03-15", "2024-03-18"}), "2024-03-19")  # Fri closed, Sat, Sun, Mon closed
        self.assertEqual(due_date("2024-03-04", 14, closed=["2024-03-20"]), "2024-03-18")

    def test_due_date_days_must_be_a_positive_int(self):
        for days in (0, -3, 1.5, "14", True):
            with self.assertRaises(ValueError, msg=repr(days)):
                due_date("2024-03-04", days)

    def test_days_late(self):
        self.assertEqual(days_late("2024-03-01", "2024-03-11"), 10)
        self.assertEqual(days_late("2024-03-01", "2024-03-02"), 1)
        self.assertEqual(days_late("2024-03-01", "2024-03-01"), 0)
        self.assertEqual(days_late("2024-03-01", "2024-02-01"), 0)
        self.assertEqual(days_late("2024-02-28", "2024-03-01"), 2)  # leap year

    def test_overdue_loans_sorted_by_due_book_member(self):
        loans = [loan("b3", "m1", "2024-02-20"), loan("b1", "m2", "2024-02-10"), loan("b2", "m1", "2024-02-10"),
                 loan("b1", "m1", "2024-02-10"), loan("b4", "m1", "2024-03-01"), loan("b5", "m1", "2024-01-01", returned="2024-02-01"),
                 loan("b6", "m1", "2024-02-29")]
        s = state(loans=loans)
        got = overdue_loans(s, "2024-03-01")
        self.assertEqual([(l["book"], l["member"]) for l in got], [("b1", "m1"), ("b1", "m2"), ("b2", "m1"), ("b3", "m1"), ("b6", "m1")])
        self.assertEqual(overdue_loans(s, "2024-02-10"), [])
        self.assertEqual(overdue_loans(state(), "2024-03-01"), [])

    def test_renew_sets_a_new_due_date(self):
        current = loan("b1", "m1", "2024-03-10")
        s = state(loans=[current])
        self.assertIs(renew(s, current, "2024-03-04"), current)
        self.assertEqual(current["due"], "2024-03-18")
        renew(s, current, "2024-03-18", days=3, closed=["2024-03-21"])
        self.assertEqual(current["due"], "2024-03-22")
        renew(s, current, "2024-03-22", days=7)  # due on the due date itself is not overdue
        self.assertEqual(current["due"], "2024-03-29")

    def test_renew_refusals(self):
        returned = loan("b1", "m1", "2024-03-10", returned="2024-03-05")
        overdue = loan("b2", "m1", "2024-03-01")
        reserved = loan("b3", "m1", "2024-03-10")
        s = state(loans=[returned, overdue, reserved], reservations=[{"book": "b3", "member": "m2", "placed": "2024-03-01"}])
        for l in (returned, overdue, reserved):
            with self.assertRaises(ValueError, msg=l["book"]):
                renew(s, l, "2024-03-04")
        self.assertEqual([l["due"] for l in s["loans"]], ["2024-03-10", "2024-03-01", "2024-03-10"])


if __name__ == "__main__":
    unittest.main()
