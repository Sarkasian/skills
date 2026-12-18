"""Part `returns`: return_book, return_all, was_late, late_returns. States and loans are built by hand."""
import unittest

from library.returns import late_returns, return_all, return_book, was_late


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def loan(book_id, member_id, returned=None, out="2024-01-01", due="2024-01-15"):
    return {"book": book_id, "member": member_id, "out": out, "due": due, "returned": returned}


class Returns(unittest.TestCase):
    def test_return_book_marks_the_open_loan(self):
        old = loan("b1", "m1", returned="2023-12-01", out="2023-11-01", due="2023-11-15")
        current = loan("b1", "m1")
        s = state(loans=[old, current])
        got = return_book(s, "b1", "m1", "2024-01-10")
        self.assertIs(got, current)
        self.assertEqual(current["returned"], "2024-01-10")
        self.assertEqual(old["returned"], "2023-12-01")

    def test_return_book_refusals(self):
        s = state(loans=[loan("b1", "m1"), loan("b2", "m2", returned="2024-01-05")])
        with self.assertRaises(ValueError):
            return_book(s, "b1", "m2", "2024-01-10")
        with self.assertRaises(ValueError):
            return_book(s, "b2", "m2", "2024-01-10")
        with self.assertRaises(ValueError):
            return_book(s, "b1", "m1", "2023-12-31")
        self.assertIsNone(s["loans"][0]["returned"])
        return_book(s, "b1", "m1", "2024-01-01")  # the day it went out is allowed
        self.assertEqual(s["loans"][0]["returned"], "2024-01-01")

    def test_return_all(self):
        loans = [loan("b1", "m1"), loan("b2", "m2"), loan("b3", "m1"), loan("b4", "m1", returned="2024-01-02")]
        s = state(loans=loans)
        got = return_all(s, "m1", "2024-01-20")
        self.assertEqual(got, [loans[0], loans[2]])
        self.assertEqual([l["returned"] for l in loans], ["2024-01-20", None, "2024-01-20", "2024-01-02"])
        self.assertEqual(return_all(s, "m1", "2024-01-21"), [])
        self.assertEqual(return_all(s, "nobody", "2024-01-21"), [])

    def test_was_late(self):
        self.assertTrue(was_late(loan("b", "m", returned="2024-01-16")))
        self.assertFalse(was_late(loan("b", "m", returned="2024-01-15")))
        self.assertFalse(was_late(loan("b", "m", returned="2024-01-02")))
        self.assertFalse(was_late(loan("b", "m")))

    def test_late_returns_sorted_by_returned_book_member(self):
        loans = [loan("b2", "m1", returned="2024-01-20"), loan("b1", "m2", returned="2024-01-20"), loan("b1", "m1", returned="2024-01-20"),
                 loan("b3", "m1", returned="2024-01-16"), loan("b4", "m1", returned="2024-01-15"), loan("b5", "m2"),
                 loan("b6", "m2", returned="2024-02-01")]
        s = state(loans=loans)
        self.assertEqual([(l["book"], l["member"]) for l in late_returns(s)],
                         [("b3", "m1"), ("b1", "m1"), ("b1", "m2"), ("b2", "m1"), ("b6", "m2")])
        self.assertEqual([l["book"] for l in late_returns(s, "m2")], ["b1", "b6"])
        self.assertEqual(late_returns(state()), [])

    def test_return_changes_nothing_else(self):
        s = state(loans=[loan("b1", "m1")], fines={"m1": 50}, reservations=[{"book": "b1", "member": "m2", "placed": "2024-01-02"}])
        return_book(s, "b1", "m1", "2024-01-20")
        self.assertEqual(s["fines"], {"m1": 50})
        self.assertEqual(len(s["reservations"]), 1)
        self.assertEqual(s["history"], [])
        self.assertEqual(len(s["loans"]), 1)


if __name__ == "__main__":
    unittest.main()
