"""Part `loans`: open_loans, copies_available, holds, lend. States are built by hand; nothing else is imported."""
import unittest

from library.loans import copies_available, holds, lend, open_loans


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def book(book_id, copies=1):
    return {"id": book_id, "title": "T", "author": "A", "year": 2000, "copies": copies}


def member(member_id):
    return {"id": member_id, "name": "N", "joined": "2024-01-01"}


def loan(book_id, member_id, returned=None, out="2024-01-01", due="2024-01-15"):
    return {"book": book_id, "member": member_id, "out": out, "due": due, "returned": returned}


class Loans(unittest.TestCase):
    def test_open_loans(self):
        loans = [loan("b1", "m1"), loan("b2", "m1", returned="2024-01-10"), loan("b3", "m2"), loan("b4", "m1")]
        s = state(loans=loans)
        self.assertEqual(open_loans(s), [loans[0], loans[2], loans[3]])
        self.assertEqual(open_loans(s, "m1"), [loans[0], loans[3]])
        self.assertEqual(open_loans(s, "m9"), [])
        self.assertEqual(open_loans(state()), [])

    def test_copies_available(self):
        s = state(books={"b1": book("b1", 3), "b2": book("b2", 1)},
                  loans=[loan("b1", "m1"), loan("b1", "m2", returned="2024-01-05"), loan("b2", "m3")])
        self.assertEqual(copies_available(s, "b1"), 2)
        self.assertEqual(copies_available(s, "b2"), 0)
        with self.assertRaises(KeyError):
            copies_available(s, "b9")

    def test_holds(self):
        s = state(loans=[loan("b1", "m1"), loan("b2", "m1", returned="2024-01-05")])
        self.assertTrue(holds(s, "m1", "b1"))
        self.assertFalse(holds(s, "m1", "b2"))
        self.assertFalse(holds(s, "m2", "b1"))

    def test_lend_appends_and_returns_the_loan(self):
        s = state(books={"b1": book("b1", 2)}, members={"m1": member("m1"), "m2": member("m2")})
        got = lend(s, "b1", "m1", "2024-03-01", "2024-03-15")
        self.assertEqual(got, {"book": "b1", "member": "m1", "out": "2024-03-01", "due": "2024-03-15", "returned": None})
        self.assertIs(s["loans"][0], got)
        lend(s, "b1", "m2", "2024-03-01", "2024-03-15")
        self.assertEqual(len(s["loans"]), 2)
        self.assertEqual(copies_available(s, "b1"), 0)

    def test_lend_unknown_ids(self):
        s = state(books={"b1": book("b1")}, members={"m1": member("m1")})
        with self.assertRaises(KeyError):
            lend(s, "b9", "m1", "2024-03-01", "2024-03-15")
        with self.assertRaises(KeyError):
            lend(s, "b1", "m9", "2024-03-01", "2024-03-15")
        with self.assertRaises(KeyError):
            lend(s, "b9", "m9", "2024-03-01", "2024-03-15")
        self.assertEqual(s["loans"], [])

    def test_lend_due_must_be_after_out(self):
        s = state(books={"b1": book("b1")}, members={"m1": member("m1")})
        for due in ("2024-03-01", "2024-02-28", "2023-12-31"):
            with self.assertRaises(ValueError, msg=due):
                lend(s, "b1", "m1", "2024-03-01", due)
        self.assertEqual(s["loans"], [])

    def test_lend_refuses_a_second_copy_to_the_same_member_and_no_copies(self):
        s = state(books={"b1": book("b1", 2), "b2": book("b2", 1)}, members={"m1": member("m1"), "m2": member("m2")},
                  loans=[loan("b1", "m1"), loan("b2", "m2")])
        with self.assertRaises(ValueError):
            lend(s, "b1", "m1", "2024-03-01", "2024-03-15")
        with self.assertRaises(ValueError):
            lend(s, "b2", "m1", "2024-03-01", "2024-03-15")
        self.assertEqual(len(s["loans"]), 2)
        s["loans"][1]["returned"] = "2024-02-01"
        lend(s, "b2", "m1", "2024-03-01", "2024-03-15")
        self.assertEqual(len(s["loans"]), 3)

    def test_ids_in_the_loan_are_the_ones_given(self):
        s = state(books={"b1": book("b1", 2)}, members={"m1": member("m1")})
        before = {"books": dict(s["books"]), "members": dict(s["members"])}
        lend(s, "b1", "m1", "2024-03-01", "2024-03-15")
        self.assertEqual(s["books"], before["books"])
        self.assertEqual(s["members"], before["members"])
        self.assertEqual((s["reservations"], s["fines"], s["history"]), ([], {}, []))


if __name__ == "__main__":
    unittest.main()
