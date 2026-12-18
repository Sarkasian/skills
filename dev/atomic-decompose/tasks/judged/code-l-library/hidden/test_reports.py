"""Part `reports`: summary, overdue_report, member_statement. The reports are built from the state alone, which is built
by hand here, so no other module is needed."""
import unittest

from library.reports import member_statement, overdue_report, summary


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def book(book_id, copies):
    return {"id": book_id, "title": "T", "author": "A", "year": 2000, "copies": copies}


def member(member_id, name):
    return {"id": member_id, "name": name, "joined": "2024-01-01"}


def loan(book_id, member_id, due, returned=None):
    return {"book": book_id, "member": member_id, "out": "2024-01-01", "due": due, "returned": returned}


TODAY = "2024-03-01"
FULL = state(books={"b1": book("b1", 3), "b2": book("b2", 2), "b7": book("b7", 2)},
             members={"m1": member("m1", "Ann Lee"), "m2": member("m2", "Bo"), "m3": member("m3", "Cy"), "m4": member("m4", "Di")},
             loans=[loan("b1", "m1", "2024-03-10"), loan("b2", "m1", "2024-02-20"), loan("b7", "m3", "2024-02-28"),
                    loan("b2", "m2", "2024-01-15", returned="2024-01-20")],
             reservations=[{"book": "b3", "member": "m1", "placed": "2024-02-01"}, {"book": "b1", "member": "m2", "placed": "2024-02-02"}],
             fines={"m1": 150, "m2": 175})


class Reports(unittest.TestCase):
    def test_summary(self):
        self.assertEqual(summary(FULL, TODAY), "Books: 3 titles, 7 copies, 3 on loan\nMembers: 4\nOverdue loans: 2\nReservations: 2\nFines owed: 3.25\n")

    def test_summary_of_empty_state(self):
        self.assertEqual(summary(state(), TODAY), "Books: 0 titles, 0 copies, 0 on loan\nMembers: 0\nOverdue loans: 0\nReservations: 0\nFines owed: 0.00\n")

    def test_overdue_report(self):
        self.assertEqual(overdue_report(FULL, TODAY), "Overdue on 2024-03-01:\n  b2 m1 due 2024-02-20 (10 days late)\n  b7 m3 due 2024-02-28 (2 days late)\n")

    def test_overdue_report_order_and_one_day(self):
        s = state(loans=[loan("b2", "m1", "2024-02-29"), loan("b1", "m2", "2024-02-10"), loan("b1", "m1", "2024-02-10"),
                         loan("b0", "m1", "2024-03-01"), loan("b9", "m9", "2024-01-01", returned="2024-02-01")])
        self.assertEqual(overdue_report(s, TODAY), "Overdue on 2024-03-01:\n  b1 m1 due 2024-02-10 (20 days late)\n"
                                                   "  b1 m2 due 2024-02-10 (20 days late)\n  b2 m1 due 2024-02-29 (1 days late)\n")

    def test_no_overdue_loans(self):
        self.assertEqual(overdue_report(state(), TODAY), "No overdue loans.\n")
        self.assertEqual(overdue_report(FULL, "2024-02-20"), "No overdue loans.\n")

    def test_member_statement(self):
        self.assertEqual(member_statement(FULL, "m1", TODAY),
                         "Member: Ann Lee (m1)\nLoans out: 2\n  b1 due 2024-03-10\n  b2 due 2024-02-20 (10 days late)\nReservations: 1\n  b3\nFines owed: 1.50\n")
        self.assertEqual(member_statement(FULL, "m4", TODAY), "Member: Di (m4)\nLoans out: 0\nReservations: 0\nFines owed: 0.00\n")
        self.assertEqual(member_statement(FULL, "m2", TODAY), "Member: Bo (m2)\nLoans out: 0\nReservations: 1\n  b1\nFines owed: 1.75\n")

    def test_member_statement_unknown_member(self):
        with self.assertRaises(KeyError):
            member_statement(FULL, "m9", TODAY)


if __name__ == "__main__":
    unittest.main()
