"""Part `limits`: can_borrow, loans_left, blocked_members. States are built by hand."""
import unittest

from library.limits import blocked_members, can_borrow, loans_left


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def member(member_id):
    return {"id": member_id, "name": "N", "joined": "2024-01-01"}


def loan(book_id, member_id, due="2024-03-15", returned=None):
    return {"book": book_id, "member": member_id, "out": "2024-03-01", "due": due, "returned": returned}


TODAY = "2024-03-10"


class Limits(unittest.TestCase):
    def test_may_borrow(self):
        s = state(members={"m1": member("m1")}, loans=[loan("b1", "m1"), loan("b2", "m1", due="2024-03-10")], fines={"m1": 500})
        self.assertIsNone(can_borrow(s, "m1", TODAY))

    def test_unknown_member(self):
        s = state(members={"m1": member("m1")})
        self.assertEqual(can_borrow(s, "m2", TODAY), "unknown member")

    def test_owes_too_much(self):
        s = state(members={"m1": member("m1")}, fines={"m1": 501}, loans=[loan("b1", "m1", due="2024-01-01")])
        self.assertEqual(can_borrow(s, "m1", TODAY), "owes too much")
        self.assertEqual(can_borrow(s, "m1", TODAY, max_fine=1000), "has overdue loans")
        s["fines"]["m1"] = 500
        self.assertEqual(can_borrow(s, "m1", TODAY), "has overdue loans")

    def test_overdue_before_too_many(self):
        loans = [loan(f"b{i}", "m1") for i in range(5)] + [loan("b9", "m1", due="2024-03-09")]
        s = state(members={"m1": member("m1")}, loans=loans)
        self.assertEqual(can_borrow(s, "m1", TODAY), "has overdue loans")
        self.assertEqual(can_borrow(s, "m1", "2024-03-09"), "too many loans")  # not yet overdue on its due date
        s["loans"][-1]["returned"] = "2024-03-09"
        self.assertEqual(can_borrow(s, "m1", TODAY), "too many loans")
        self.assertIsNone(can_borrow(s, "m1", TODAY, max_loans=6))
        self.assertEqual(can_borrow(s, "m1", TODAY, max_loans=3), "too many loans")

    def test_returned_loans_do_not_count(self):
        loans = [loan(f"b{i}", "m1", due="2024-01-01", returned="2024-01-02") for i in range(6)]
        s = state(members={"m1": member("m1")}, loans=loans)
        self.assertIsNone(can_borrow(s, "m1", TODAY))
        self.assertEqual(loans_left(s, "m1"), 5)

    def test_loans_left(self):
        s = state(members={"m1": member("m1")}, loans=[loan("b1", "m1"), loan("b2", "m1"), loan("b3", "m2")])
        self.assertEqual(loans_left(s, "m1"), 3)
        self.assertEqual(loans_left(s, "m1", max_loans=2), 0)
        self.assertEqual(loans_left(s, "m1", max_loans=1), 0)
        self.assertEqual(loans_left(s, "m2"), 4)
        self.assertEqual(loans_left(s, "m9"), 5)

    def test_blocked_members(self):
        members = {"m3": member("m3"), "m1": member("m1"), "m2": member("m2"), "m4": member("m4")}
        loans = [loan("b1", "m1", due="2024-03-01")] + [loan(f"b{i}", "m3") for i in range(5)]
        s = state(members=members, loans=loans, fines={"m2": 600, "m9": 600})
        self.assertEqual([tuple(p) for p in blocked_members(s, TODAY)],
                         [("m1", "has overdue loans"), ("m2", "owes too much"), ("m3", "too many loans")])
        self.assertEqual(blocked_members(s, TODAY, max_loans=6, max_fine=600), [("m1", "has overdue loans")])
        self.assertEqual(blocked_members(state(), TODAY), [])


if __name__ == "__main__":
    unittest.main()
